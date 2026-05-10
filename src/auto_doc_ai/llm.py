from __future__ import annotations
import re

from dataclasses import dataclass

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from .constants import OLLAMA_BASE_URL, OLLAMA_MODEL


def get_response_text(response: object) -> str:
    if hasattr(response, "content"):
        content = getattr(response, "content")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            chunks: list[str] = []
            for item in content:
                if isinstance(item, str):
                    chunks.append(item)
                elif isinstance(item, dict) and "text" in item:
                    chunks.append(str(item["text"]))
            return "\n".join(chunks)
    return str(response)


@dataclass(frozen=True)
class LlmInvocationResult:
    raw_text: str
    extracted_text: str


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=20),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def invoke_with_retry(llm: object, prompt: str) -> str:
    return invoke_with_retry_detailed(llm, prompt).extracted_text.strip()


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=20),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def invoke_with_retry_detailed(llm: object, prompt: str) -> LlmInvocationResult:
    """Invoke the model and return both raw and extracted text.

    - raw_text: full model output as returned by the client
    - extracted_text: best-effort extraction of the final code (final_code tag or fenced block)
    """

    response = llm.invoke(prompt)
    raw_text = get_response_text(response)
    extracted = raw_text

    # Extract content from <final_code> tags if present
    match = re.search(r"<final_code>(.*?)</final_code>", extracted, re.DOTALL)
    if match:
        extracted = match.group(1)
    else:
        # Fallback: if the model returns prose + ``` fenced code, extract the largest code block.
        fenced_blocks = re.findall(r"```[^\n]*\n(.*?)\n```", extracted, flags=re.DOTALL)
        if fenced_blocks:
            extracted = max(fenced_blocks, key=len)

    # Védőháló: fence-ek eltávolítása, ha a modell mégis visszaadja őket
    extracted = extracted.strip()
    if extracted.startswith("```"):
        first_newline = extracted.find("\n")
        if first_newline != -1:
            extracted = extracted[first_newline + 1 :]
    if extracted.endswith("```"):
        extracted = extracted[:-3]

    return LlmInvocationResult(raw_text=raw_text, extracted_text=extracted.strip())


def build_llm() -> object:
    """Build a local Ollama chat model.

    Defaults:
    - model: configured via OLLAMA_MODEL (see constants.py)
    - base url: configured via OLLAMA_BASE_URL
    """

    from langchain_ollama import ChatOllama

    return ChatOllama(model=OLLAMA_MODEL, base_url=OLLAMA_BASE_URL, temperature=0)
