"""Knowledge base: markdown files split into chunks, retrieved with BM25 (no external deps)."""
from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

STOP = set(
    "a an the and or but if of to in on for with at by from is are was be been it this that i you we my our your "
    "me can do does did not no please have has had as so will would could should how what when where why which "
    "de la el en y que un una los las para por con se mi su es o do da dos das um uma os as no na em para com".split()
)


def tokenize(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    out = []
    for w in re.findall(r"[a-z0-9]+", text):
        if w in STOP or len(w) < 2:
            continue
        for suf in ("ing", "ed", "es", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


@dataclass(frozen=True)
class Chunk:
    id: str
    title: str
    text: str
    source: str


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def load_chunks(directory: Path) -> list[Chunk]:
    """Split every .md file under directory on '## ' headings. Id = '<file-stem>#<heading-slug>'."""
    chunks: list[Chunk] = []
    for path in sorted(Path(directory).glob("*.md")):
        parts = re.split(r"^## +", path.read_text(encoding="utf-8"), flags=re.M)
        for part in parts[1:]:
            head, _, body = part.partition("\n")
            chunks.append(Chunk(f"{path.stem}#{_slug(head)}", head.strip(), body.strip(), path.name))
    return chunks


class KnowledgeBase:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self._docs = [Counter(tokenize(c.title + " " + c.title + " " + c.text)) for c in chunks]
        self._len = [sum(d.values()) for d in self._docs]
        self._avg = (sum(self._len) / len(self._len)) if self._len else 0.0
        df: Counter[str] = Counter()
        for d in self._docs:
            df.update(d.keys())
        n = len(chunks)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    @classmethod
    def from_dir(cls, directory: Path) -> "KnowledgeBase":
        return cls(load_chunks(Path(directory) / "articles"))

    def get(self, chunk_id: str) -> Chunk | None:
        return next((c for c in self.chunks if c.id == chunk_id), None)

    def search(self, query: str, k: int = 4, min_score: float = 0.5) -> list[Hit]:
        q = tokenize(query)
        hits: list[Hit] = []
        for chunk, doc, dl in zip(self.chunks, self._docs, self._len):
            score = 0.0
            for t in set(q):
                f = doc.get(t, 0)
                if not f:
                    continue
                score += self._idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self._avg or 1)))
            if score >= min_score:
                hits.append(Hit(chunk, score))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]


def load_core(directory: Path) -> str:
    """Always-in-prompt policy files (triage policy, reply style)."""
    return "\n\n".join(p.read_text(encoding="utf-8").strip() for p in sorted((Path(directory) / "core").glob("*.md")))
