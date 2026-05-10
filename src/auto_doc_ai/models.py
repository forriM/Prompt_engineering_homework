from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class JobConfig:
    source_dir: Path
    docblock_enabled: bool
    inline_enabled: bool
    extensive_enabled: bool
    custom_instructions: str
