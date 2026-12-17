"""Input adapters: CSV and JSONL ticket files."""
from __future__ import annotations

import csv
import json
from collections.abc import Iterator
from pathlib import Path

from .models import Ticket


def read_tickets(path: str | Path) -> Iterator[Ticket]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(newline="", encoding="utf-8-sig") as f:
            for i, row in enumerate(csv.DictReader(f), start=1):
                row = {k.strip(): v for k, v in row.items() if k}
                row.setdefault("id", str(i))
                yield Ticket.model_validate(row)
    elif suffix in (".jsonl", ".ndjson"):
        with path.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield Ticket.model_validate(json.loads(line))
    else:
        raise ValueError(f"Unsupported input format {suffix!r}; use .csv or .jsonl")
