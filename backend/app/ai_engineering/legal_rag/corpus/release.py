"""Reproducible corpus releases and incremental change sets (D15, D16).

A release is a manifest (counts, file checksum, code version) plus a sorted
`chunks.tsv` of `<chunk id>\t<text hash>\t<record hash>`. Two releases diff into the
added, changed and removed chunk ids that incremental ingestion applies.
"""
import hashlib
import json
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ReleaseManifest:
    version: str
    created_at: str
    source_file: str
    source_sha256: str
    records: int
    by_corpus: dict = field(default_factory=dict)
    by_language: dict = field(default_factory=dict)
    code_version: str | None = None
    notes: str = ""

    def write(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "manifest.json"
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n")
        return path

    @classmethod
    def read(cls, directory: Path) -> "ReleaseManifest":
        return cls(**json.loads((directory / "manifest.json").read_text()))


def file_sha256(path: Path, block: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(block):
            digest.update(chunk)
    return digest.hexdigest()


def code_version(repo: Path) -> str | None:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True, timeout=10,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_chunk_hashes(path: Path, whole_record: bool = False) -> dict[str, str]:
    """Text hashes (to follow a judged chunk across releases), or with
    `whole_record` hashes that also change with the title, flags or any other
    field. Releases older than v3 have no record hash: all their chunks then
    count as changed, which re-indexes too much rather than too little."""
    hashes = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            chunk_id, *digests = line.rstrip("\n").split("\t")
            if chunk_id:
                hashes[chunk_id] = digests[-1 if whole_record else 0]
    return hashes


@dataclass(frozen=True)
class ChangeSet:
    added: list[str]
    changed: list[str]
    removed: list[str]

    @property
    def upserts(self) -> set[str]:
        return set(self.added) | set(self.changed)

    def summary(self) -> dict[str, int]:
        return {"added": len(self.added), "changed": len(self.changed), "removed": len(self.removed)}


def diff_releases(old: dict[str, str], new: dict[str, str]) -> ChangeSet:
    return ChangeSet(
        added=sorted(set(new) - set(old)),
        changed=sorted(k for k in set(new) & set(old) if new[k] != old[k]),
        removed=sorted(set(old) - set(new)),
    )
