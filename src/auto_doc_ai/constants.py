SUPPORTED_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".cpp",
    ".java",
    ".cs",
    ".php",
    ".go",
    ".rs",
    ".html",
    ".css",
}

SKIP_DIRECTORIES = {
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
}

MAX_FILE_SIZE_BYTES = 250_000

OLLAMA_MODEL = "qwen2.5-coder:7b"
OLLAMA_BASE_URL = "http://localhost:11434"

# The application always generates English comments (fixed), because
# small local code models are not reliable at consistent language switching.
