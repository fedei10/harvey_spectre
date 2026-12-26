"""JSONL files for the Phase XII loop: gaps and source candidates."""
import json
from pathlib import Path

from app.ai_engineering.legal_rag.improvement import Candidate, Gap, as_dict


class ImprovementRepository:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _read(self, name: str) -> list[dict]:
        path = self.root / name
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def _write(self, name: str, rows: list[dict]) -> None:
        path = self.root / name
        temporary = path.with_suffix(".tmp")
        temporary.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        temporary.replace(path)   # never a half-written registry

    def gaps(self) -> dict[str, Gap]:
        return {row["key"]: Gap(**row) for row in self._read("gaps.jsonl")}

    def save_gaps(self, gaps: dict[str, Gap]) -> None:
        self._write("gaps.jsonl", [as_dict(g) for g in sorted(gaps.values(), key=lambda g: -g.priority)])

    def candidates(self) -> list[Candidate]:
        return [Candidate(**row) for row in self._read("candidates.jsonl")]

    def save_candidates(self, candidates: list[Candidate]) -> None:
        self._write("candidates.jsonl", [as_dict(c) for c in candidates])

    def save_text(self, candidate: Candidate, text: str) -> None:
        """What was checked is what gets published: the page is not fetched again."""
        (self.root / "texts").mkdir(exist_ok=True)
        (self.root / "texts" / f"{candidate.id}.txt").write_text(text, encoding="utf-8")

    def text(self, candidate: Candidate) -> str:
        return (self.root / "texts" / f"{candidate.id}.txt").read_text(encoding="utf-8")

    def cursor(self) -> int:
        path = self.root / "signal_cursor"
        return int(path.read_text()) if path.exists() else 0

    def save_cursor(self, value: int) -> None:
        (self.root / "signal_cursor").write_text(str(value))

    def append_staged(self, segments: list[dict]) -> None:
        with (self.root / "staged.jsonl").open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(s, ensure_ascii=False) + "\n" for s in segments)
