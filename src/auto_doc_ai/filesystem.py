from __future__ import annotations

import os
import re
from pathlib import Path

from .constants import SKIP_DIRECTORIES, SUPPORTED_EXTENSIONS


def generate_target_directory(source_dir: Path) -> Path:
    base_name = f"{source_dir.name}_annotated"
    candidate = source_dir.parent / base_name
    index = 1

    while candidate.exists():
        candidate = source_dir.parent / f"{base_name}_{index}"
        index += 1

    return candidate


def collect_source_files(root_dir: Path) -> list[Path]:
    files: list[Path] = []

    for current_root, dirs, filenames in os.walk(root_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRECTORIES]

        current_root_path = Path(current_root)
        for filename in filenames:
            path = current_root_path / filename
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                files.append(path)

    return files


def clean_llm_output(response_text: str) -> str:
    # Prefer fenced code blocks if present anywhere in the response.
    # Models often prepend/append prose; we want to avoid writing that into files.
    fenced_blocks = re.findall(
        r"```[^\n]*\n(.*?)\n```",
        response_text,
        flags=re.DOTALL,
    )
    if fenced_blocks:
        return max(fenced_blocks, key=len).strip()

    lines = response_text.strip().splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()
