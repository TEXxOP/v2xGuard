"""Append-only evidence store with content hashing.

Auditability requirement from the synopsis: every event is immutable provenance. This
store therefore refuses to rewrite or reopen a closed file and publishes a SHA-256 digest
of exactly the bytes it wrote, so a later claim about a run can be checked against the
artefact rather than trusted.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, Optional

from .. import SOFTWARE_VERSION
from ..schemas import MessageEvent, validate_event


class StoreClosedError(RuntimeError):
    """Raised on any attempt to mutate a finalised run artefact."""


def canonical_json(payload: Any) -> str:
    """Deterministic JSON encoding, so equal configs always hash equally."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def hash_config(payload: Any) -> str:
    """SHA-256 of a configuration object's canonical encoding."""
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


@dataclass
class RunManifest:
    """Everything needed to re-run and to verify a run after the fact."""

    run_id: str
    scenario_id: str
    seed: int
    detector_id: str
    attack_level: str
    disturbance_level: str
    config_hash: str
    software_version: str = SOFTWARE_VERSION
    created_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    n_events: int = 0
    events_sha256: Optional[str] = None
    events_path: Optional[str] = None
    role: str = "evaluation"  # or "calibration"
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EventStore:
    """Append-only JSONL writer for message events."""

    def __init__(self, path: str | os.PathLike, *, validate: bool = True) -> None:
        self.path = Path(path)
        if self.path.exists():
            raise StoreClosedError(
                f"refusing to overwrite existing evidence file: {self.path}"
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("w", encoding="utf-8", newline="\n")
        self._hasher = hashlib.sha256()
        self._closed = False
        self._count = 0
        self._validate = validate

    def append(self, event: MessageEvent) -> None:
        if self._closed:
            raise StoreClosedError(f"{self.path} is closed; evidence is immutable")
        if self._validate:
            validate_event(event)
        line = canonical_json(event.to_dict()) + "\n"
        self._handle.write(line)
        self._hasher.update(line.encode("utf-8"))
        self._count += 1

    def extend(self, events: Iterable[MessageEvent]) -> None:
        for event in events:
            self.append(event)

    @property
    def count(self) -> int:
        return self._count

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> str:
        """Finalise the file and return the SHA-256 of its contents."""
        if not self._closed:
            self._handle.close()
            self._closed = True
        return self._hasher.hexdigest()

    def __enter__(self) -> "EventStore":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


def read_events(path: str | os.PathLike) -> Iterator[MessageEvent]:
    """Stream events back from a JSONL artefact."""
    with Path(path).open("r", encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield MessageEvent.from_dict(json.loads(line))
            except Exception as exc:
                raise ValueError(f"{path}:{lineno}: malformed event: {exc}") from exc


def verify_events(path: str | os.PathLike, expected_sha256: str) -> bool:
    """Recompute the digest of an artefact and compare it with a manifest claim."""
    hasher = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            hasher.update(chunk)
    return hasher.hexdigest() == expected_sha256


def write_manifest(manifest: RunManifest, path: str | os.PathLike) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(manifest.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return target


def write_jsonl(rows: Iterable[Dict[str, Any]], path: str | os.PathLike) -> Path:
    """Generic JSONL writer used for per-step traces and run summaries."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(canonical_json(row) + "\n")
    return target


__all__ = [
    "EventStore",
    "RunManifest",
    "StoreClosedError",
    "canonical_json",
    "hash_config",
    "read_events",
    "verify_events",
    "write_manifest",
    "write_jsonl",
]
