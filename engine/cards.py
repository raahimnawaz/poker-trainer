"""Card primitives.

Thin layer over eval7.Card so the rest of the engine never imports eval7 directly
except through `evaluator`. Cards are immutable and hashable by their string form.
"""
from __future__ import annotations

import eval7

RANKS = "23456789TJQKA"
SUITS = "cdhs"

#: Canonical 52-card deck, ordered rank-major.
DECK: tuple[eval7.Card, ...] = tuple(
    eval7.Card(r + s) for r in RANKS for s in SUITS
)

_BY_NAME = {str(c): c for c in DECK}


def card(text: str) -> eval7.Card:
    """Parse a single card, e.g. 'As', 'Th'. Case-insensitive on rank."""
    key = text.strip()
    if len(key) != 2:
        raise ValueError(f"bad card {text!r}: expected two characters like 'As'")
    key = key[0].upper() + key[1].lower()
    try:
        return _BY_NAME[key]
    except KeyError:
        raise ValueError(f"bad card {text!r}") from None


def cards(text: str) -> list[eval7.Card]:
    """Parse whitespace- or comma-separated cards: 'As Kd' or 'As,Kd'."""
    if not text or not text.strip():
        return []
    return [card(t) for t in text.replace(",", " ").split()]


def rank_of(c: eval7.Card) -> int:
    """0 = deuce .. 12 = ace."""
    return RANKS.index(str(c)[0])


def suit_of(c: eval7.Card) -> str:
    return str(c)[1]


def remaining(dead) -> list[eval7.Card]:
    """The deck minus every card in `dead` (any iterable of Cards)."""
    seen = {str(c) for c in dead}
    return [c for c in DECK if str(c) not in seen]
