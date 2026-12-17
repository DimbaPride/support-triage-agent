"""PII redaction applied before text reaches the LLM and before anything is logged."""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
CARD_RE = re.compile(r"(?<![\w.+])(?:\d[ \-]?){12,18}\d(?!\w)")
PHONE_RE = re.compile(r"(?<![\w.])(?:\+|\()?\d[\d\s().\-]{7,}\d(?!\w)")


def _digits(s: str) -> int:
    return sum(c.isdigit() for c in s)


class Redactor:
    """Replaces emails, card-like numbers and phone numbers with stable placeholders.

    One instance per ticket, so [EMAIL_1] means the same thing in subject and body.
    `restore()` puts the originals back into the LLM's draft for the human agent;
    logs always keep the redacted form.
    """

    def __init__(self) -> None:
        self._map: dict[str, str] = {}
        self._rev: dict[str, str] = {}
        self.counts: dict[str, int] = {}

    def _token(self, kind: str, original: str) -> str:
        if original in self._rev:
            return self._rev[original]
        n = self.counts.get(kind, 0) + 1
        self.counts[kind] = n
        token = f"[{kind}_{n}]"
        self._map[token] = original
        self._rev[original] = token
        return token

    def redact(self, text: str) -> str:
        if not text:
            return text
        text = EMAIL_RE.sub(lambda m: self._token("EMAIL", m.group(0)), text)

        def card(m: re.Match[str]) -> str:
            n = _digits(m.group(0))
            return self._token("CARD", m.group(0)) if 13 <= n <= 19 else m.group(0)

        text = CARD_RE.sub(card, text)

        def phone(m: re.Match[str]) -> str:
            raw = m.group(0)
            n = _digits(raw)
            has_sep = bool(re.search(r"[\s().\-]", raw)) or raw.startswith("+")
            if 9 <= n <= 15 and (has_sep or n >= 10):
                return self._token("PHONE", raw)
            return raw

        return PHONE_RE.sub(phone, text)

    def restore(self, text: str) -> str:
        for token, original in self._map.items():
            text = text.replace(token, original)
        return text
