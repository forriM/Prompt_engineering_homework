from __future__ import annotations

import ast
import re
import shutil
from pathlib import Path

from .constants import MAX_FILE_SIZE_BYTES
from .filesystem import collect_source_files, generate_target_directory
from .llm import invoke_with_retry_detailed
from .models import JobConfig
from .prompts import build_prompt
from .filesystem import clean_llm_output


def copy_source_tree(source_dir: Path) -> Path:
    target_dir = generate_target_directory(source_dir)
    shutil.copytree(source_dir, target_dir)
    return target_dir


def gather_files(target_dir: Path) -> list[Path]:
    return collect_source_files(target_dir)


def _append_debug_log(debug_log_path: Path, text: str) -> None:
    debug_log_path.parent.mkdir(parents=True, exist_ok=True)
    with debug_log_path.open("a", encoding="utf-8") as f:
        f.write(text)


def _strip_python_docstrings(tree: ast.AST) -> None:
    """Remove docstrings in-place so AST equality ignores docstring content."""

    def is_docstring_expr(node: ast.AST) -> bool:
        return (
            isinstance(node, ast.Expr)
            and isinstance(getattr(node, "value", None), ast.Constant)
            and isinstance(getattr(getattr(node, "value", None), "value", None), str)
        )

    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body, list) and body and is_docstring_expr(body[0]):
                node.body = body[1:]


def _python_semantics_equal(original: str, generated: str) -> tuple[bool, str]:
    try:
        original_tree = ast.parse(original)
        generated_tree = ast.parse(generated)
    except SyntaxError as exc:
        return False, f"Python szintaxis hiba a generált kódban: {exc}"

    _strip_python_docstrings(original_tree)
    _strip_python_docstrings(generated_tree)

    original_dump = ast.dump(original_tree, include_attributes=False)
    generated_dump = ast.dump(generated_tree, include_attributes=False)
    if original_dump != generated_dump:
        return False, "A generált Python kód szerkezete/viselkedése eltér (valószínű refaktor vagy logika-módosítás)."
    return True, ""


def _strip_c_like_comments(text: str) -> str:
    """Strip // and /* */ comments.

    Note: this is used only for equivalence checking (comment-only changes).
    It's intentionally simple (may treat comment markers in string literals as comments).
    """

    without_block = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    without_line = re.sub(r"//.*$", "", without_block, flags=re.MULTILINE)
    return without_line


def _log_prompt(*, debug_log_path: Path | None, file_path: Path, prompt: str) -> None:
    if debug_log_path is None:
        return

    _append_debug_log(
        debug_log_path,
        (
            "\n" + "=" * 110 + "\n"
            f"FILE: {file_path}\n"
            f"EXT: {file_path.suffix.lower()}\n"
            "COMMENT LANGUAGE: English (fixed)\n"
            "----- PROMPT (FULL) -----\n"
            f"{prompt}\n"
        ),
    )


def _log_llm_response(*, debug_log_path: Path | None, header: str, raw_text: str, extracted_text: str) -> None:
    if debug_log_path is None:
        return

    _append_debug_log(
        debug_log_path,
        (
            f"\n----- {header} (RAW) -----\n"
            f"{raw_text}\n"
            f"\n----- {header} (EXTRACTED) -----\n"
            f"{extracted_text}\n"
        ),
    )


def _invoke_cleaned_code(
    *, llm: object, prompt: str, debug_log_path: Path | None, response_header: str
) -> str:
    invocation = invoke_with_retry_detailed(llm, prompt)
    _log_llm_response(
        debug_log_path=debug_log_path,
        header=response_header,
        raw_text=invocation.raw_text,
        extracted_text=invocation.extracted_text,
    )
    return clean_llm_output(invocation.extracted_text)


def _build_retry_prompt(*, base_prompt: str, violation_reason: str) -> str:
    return (
        base_prompt
        + "\n\n<violation_feedback>\n"
        + "Your previous output violated the rules.\n"
        + f"Violation: {violation_reason}\n"
        + "Regenerate the COMPLETE file with comments only, and output ONLY a <final_code> block.\n"
        + "Do NOT refactor, do NOT summarize, do NOT use Markdown, do NOT use placeholders like '...'.\n"
        + "</violation_feedback>\n"
    )


def _generate_validated_code(
    *,
    llm: object,
    prompt: str,
    original_code: str,
    file_extension: str,
    debug_log_path: Path | None,
) -> tuple[str | None, str | None]:
    cleaned_code = _invoke_cleaned_code(
        llm=llm,
        prompt=prompt,
        debug_log_path=debug_log_path,
        response_header="MODEL RESPONSE",
    )
    if not cleaned_code.strip():
        return None, "Üres LLM válasz"

    ok, reason = _validate_only_comments_added(
        original=original_code,
        generated=cleaned_code,
        file_extension=file_extension,
    )
    if ok:
        return cleaned_code, None

    if debug_log_path is not None:
        _append_debug_log(debug_log_path, ("\n----- VALIDATION FAILED -----\n" f"{reason}\n"))

    retry_prompt = _build_retry_prompt(base_prompt=prompt, violation_reason=reason)
    if debug_log_path is not None:
        _append_debug_log(debug_log_path, ("\n----- RETRY PROMPT (FULL) -----\n" f"{retry_prompt}\n"))

    cleaned_retry_code = _invoke_cleaned_code(
        llm=llm,
        prompt=retry_prompt,
        debug_log_path=debug_log_path,
        response_header="RETRY RESPONSE",
    )
    if not cleaned_retry_code.strip():
        return None, "Üres LLM válasz (újrapróbálkozás után)"

    ok2, reason2 = _validate_only_comments_added(
        original=original_code,
        generated=cleaned_retry_code,
        file_extension=file_extension,
    )
    if ok2:
        return cleaned_retry_code, None

    if debug_log_path is not None:
        _append_debug_log(debug_log_path, ("\n----- RETRY VALIDATION FAILED -----\n" f"{reason2}\n"))
    return None, reason2


def _c_like_equivalent(original: str, generated: str) -> tuple[bool, str]:
    original_norm = "".join(_strip_c_like_comments(original).split())
    generated_norm = "".join(_strip_c_like_comments(generated).split())
    if original_norm != generated_norm:
        return False, "A generált kód nem csak kommentekben tér el (valószínű refaktor vagy módosítás)."
    return True, ""


def _validate_only_comments_added(
    *, original: str, generated: str, file_extension: str
) -> tuple[bool, str]:
    ext = (file_extension or "").lower()
    if ext == ".py":
        return _python_semantics_equal(original, generated)

    c_like_exts = {".java", ".js", ".ts", ".cpp", ".cs", ".php", ".go", ".rs", ".css"}
    if ext in c_like_exts:
        return _c_like_equivalent(original, generated)

    # For other formats, skip strict validation for now.
    return True, ""


def process_single_file(
    *,
    llm: object,
    file_path: Path,
    config: JobConfig,
    debug_log_path: Path | None = None,
) -> str | None:
    if file_path.stat().st_size > MAX_FILE_SIZE_BYTES:
        return "Túl nagy fájl, átugorva"

    try:
        source_code = file_path.read_text(encoding="utf-8")
    except Exception as exc:
        return f"Beolvasási hiba: {exc}"

    try:
        prompt = build_prompt(
            source_code=source_code,
            file_extension=file_path.suffix.lower() or "unknown",
            docblock_enabled=config.docblock_enabled,
            inline_enabled=config.inline_enabled,
            extensive_enabled=config.extensive_enabled,
            custom_instructions=config.custom_instructions,
        )

        _log_prompt(
            debug_log_path=debug_log_path,
            file_path=file_path,
            prompt=prompt,
        )

        final_code, error_reason = _generate_validated_code(
            llm=llm,
            prompt=prompt,
            original_code=source_code,
            file_extension=file_path.suffix.lower(),
            debug_log_path=debug_log_path,
        )
        if error_reason is not None or final_code is None:
            return error_reason or "Ismeretlen hiba"

        file_path.write_text(final_code, encoding="utf-8")
        return None
    except Exception as exc:
        return f"LLM vagy írási hiba: {exc}"


def write_error_log(*, target_dir: Path, failures: list[tuple[str, str]]) -> None:
    if not failures:
        return

    lines = ["Sikertelen vagy kihagyott fájlok:", ""]
    for path, reason in failures:
        lines.append(f"{path} :: {reason}")

    (target_dir / "error_log.txt").write_text("\n".join(lines), encoding="utf-8")
