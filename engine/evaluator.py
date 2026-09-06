"""Hand evaluation.

The engine's single point of contact with the underlying evaluator. Everything
else calls `rank7`. Swapping eval7 for another backend means editing this file
and nothing else.

Only `eval7.evaluate` is used. eval7's higher-level equity helpers are avoided
deliberately -- see docs/eval7-findings.md.
"""
from __future__ import annotations

import eval7

#: Ordered worst -> best, matching eval7's hand type strings.
HAND_TYPES = (
    "High Card", "Pair", "Two Pair", "Trips", "Straight",
    "Flush", "Full House", "Quads", "Straight Flush",
)


def rank7(cards) -> int:
    """Strength of the best 5-card hand from 5-7 cards. Higher is better.

    Values are only meaningful in comparison to each other.
    """
    return eval7.evaluate(cards)


def hand_type(cards) -> str:
    """Human-readable category of the best 5-card hand, e.g. 'Two Pair'."""
    return eval7.handtype(eval7.evaluate(cards))
