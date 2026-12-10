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


_RANK_NAMES = {
    14: ("ace", "aces"), 13: ("king", "kings"), 12: ("queen", "queens"),
    11: ("jack", "jacks"), 10: ("ten", "tens"), 9: ("nine", "nines"),
    8: ("eight", "eights"), 7: ("seven", "sevens"), 6: ("six", "sixes"),
    5: ("five", "fives"), 4: ("four", "fours"), 3: ("three", "threes"),
    2: ("deuce", "deuces"),
}


def best_five(cards) -> list:
    """The five cards that make the best hand from 5-7 cards."""
    from itertools import combinations
    cards = list(cards)
    if len(cards) <= 5:
        return cards
    return list(max(combinations(cards, 5), key=rank7))


def describe(cards) -> str:
    """The best hand in words: 'two pair, jacks and sevens', 'sevens full of jacks'."""
    five = best_five(cards)
    kind = hand_type(five)
    ranks = sorted((c.rank + 2 for c in five), reverse=True)   # eval7 rank 0 = deuce
    counts: dict[int, int] = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    by_count = sorted(counts, key=lambda r: (-counts[r], -r))
    one = lambda r: _RANK_NAMES[r][0]
    many = lambda r: _RANK_NAMES[r][1]
    # a wheel (A-2-3-4-5) is five high, not ace high
    top = 5 if set(ranks) == {14, 5, 4, 3, 2} else ranks[0]

    if kind == "Straight Flush":
        return "royal flush" if top == 14 else f"straight flush, {one(top)} high"
    if kind == "Quads":
        return f"four {many(by_count[0])}"
    if kind == "Full House":
        return f"{many(by_count[0])} full of {many(by_count[1])}"
    if kind == "Flush":
        return f"flush, {one(ranks[0])} high"
    if kind == "Straight":
        return f"straight, {one(top)} high"
    if kind == "Trips":
        return f"three {many(by_count[0])}"
    if kind == "Two Pair":
        return f"two pair, {many(by_count[0])} and {many(by_count[1])}"
    if kind == "Pair":
        return f"pair of {many(by_count[0])}"
    return f"{one(ranks[0])} high"
