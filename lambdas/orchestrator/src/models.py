from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass(slots=True)
class ChunkMetadata:
    reconciliation_id: str
    chunk_number: int
    local_path: str
    s3_key: str
    records_count: int


@dataclass(slots=True)
class ReconciliationEvent:
    bucket: str
    key: str


@dataclass
class ChunkingResult:
    chunks: list[Path]
    sha256: str




