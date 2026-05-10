# Auto-Doc AI

Desktop Python app for automatically annotating source code with comments using an LLM.

## Features

- Select a source folder and copy it safely to a new \_annotated folder
- Automatically increments target folder names when conflicts exist
- Process common source code extensions only
- Skip hidden and package folders during processing
- Dynamic prompt generation based on UI settings
- Retry LLM calls with exponential backoff
- Cancelable background processing thread
- Writes `error_log.txt` for skipped or failed files
- Flet-based desktop UI (no tkinter dependency)
- Comment language is fixed to English (no language selector)

## Requirements

- Python 3.10+
- `uv` (recommended)
- Ollama (local)

## Install

```bash
uv sync
```

## Run

First, ensure Ollama is running and the model is available:

```bash
ollama serve
```

```bash
ollama pull qwen2.5-coder:7b
```

Note: the default model name is configured in `src/auto_doc_ai/constants.py` (`OLLAMA_MODEL`).

```bash
uv run auto-doc-ai
```

or

```bash
uv run python main.py
```

or

```bash
uv run python -m auto_doc_ai
```

## Notes

- Source files are always read and written with UTF-8 encoding.
- Large files above the configured threshold are skipped and logged.

## Debugging

To log the final prompt and the model's raw/extracted responses per file, run with:

```bash
AUTO_DOC_AI_DEBUG=1 uv run auto-doc-ai
```

The log is written to `debug_llm_log.txt` inside the generated `_annotated...` output folder.
