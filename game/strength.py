"""Fast hand-strength estimates for bot decisions.

Deliberately *not* the equity engine. Bots need a decision in well under a
millisecond so a self-play run can produce millions of hands; the dashboard
needs an exact answer and can afford 200ms. Mixing the two would make one of
them wrong.

`showdown_strength` is exact for the current board -- the true fraction of
possible opposing holdings hero beats right now. What it ignores is the
future, so draws are handled separately and blended in.
"""
from __future__ import annotations

import functools
import itertools
import json
import os
from collections import Counter

from engine.cards import DECK, RANKS, card
from engine.equity import _BIT, mask
from engine.evaluator import rank7
from engine.ranges import GRID_RANKS

_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "data", "preflop_equity.json")


@functools.lru_cache(maxsize=1)
def _preflop() -> dict:
    with open(_DATA, encoding="utf-8") as fh:
        return json.load(fh)


def hand_class(hole) -> str:
    """Canonical name of a two-card holding: 'AA', 'AKs', 'AKo'."""
    a, b = hole
    ra, rb = str(a)[0], str(b)[0]
    if GRID_RANKS.index(ra) > GRID_RANKS.index(rb):
        ra, rb = rb, ra
    if ra == rb:
        return ra + rb
    return f"{ra}{rb}{'s' if str(a)[1] == str(b)[1] else 'o'}"


def preflop_percentile(hole) -> float:
    """Where this holding sits among all 169 classes. 1.0 is aces."""
    return _preflop()["percentile"][hand_class(hole)]


def preflop_vs_open(hole) -> float:
    """Equity against a typical opening range (see build_preflop_vs_open.py)."""
    return _preflop()["vs_open"][hand_class(hole)]


def preflop_equity(hole) -> float:
    """Equity against a uniformly random hand."""
    return _preflop()["equity"][hand_class(hole)]


def showdown_strength(hole, board) -> float:
    """Fraction of possible opposing holdings hero currently beats.

    Exact, and about 0.6ms on a flop. Ignores the future entirely -- a nut
    flush draw scores as the ace-high it presently is.
    """
    hole, board = list(hole), list(board)
    dead = mask(hole) | mask(board)
    pool = [c for c in DECK if not (_BIT[c] & dead)]
    mine = rank7(hole + board)

    ahead = tied = total = 0
    for a, b in itertools.combinations(pool, 2):
        r = rank7([a, b] + board)
        if mine > r:
            ahead += 1
        elif mine == r:
            tied += 1
        total += 1
    return (ahead + tied / 2) / total if total else 0.0


@functools.lru_cache(maxsize=64)
def _strength_table(board_key: tuple[str, ...]) -> dict[tuple, float]:
    """Showdown strength of *every* possible holding on a board, in one pass.

    Range inference asks this question 1326 times per observed action, and
    calling `showdown_strength` that often would be O(n^2) in the number of
    holdings. Sorting once and walking the ranks is O(n log n) and answers all
    of them.

    Slight approximation, and worth stating: a holding is scored against the
    whole pool rather than against the pool minus its own two cards, which is
    about 8% of the field. `showdown_strength` stays exact for single queries;
    `test_strength_table_agrees_with_the_exact_calculation` pins how far apart
    they are allowed to drift.
    """
    board = [card(c) for c in board_key]
    dead = mask(board)
    pool = [c for c in DECK if not (_BIT[c] & dead)]

    scored = []
    for i, a in enumerate(pool):
        for b in pool[i + 1:]:
            scored.append((rank7([a, b] + board), (a, b)))
    scored.sort(key=lambda x: x[0])

    total = len(scored)
    out: dict[tuple, float] = {}
    i = 0
    while i < total:
        j = i
        while j < total and scored[j][0] == scored[i][0]:
            j += 1
        # everything below this rank is beaten; everything at it chops
        s = (i + (j - i) / 2) / total
        for k in range(i, j):
            out[scored[k][1]] = s
        i = j
    return out


def strength_table(board) -> dict[tuple, float]:
    """Cached strength lookup for a board. Keys are (Card, Card) either way round."""
    table = _strength_table(tuple(sorted(str(c) for c in board)))
    return table


def table_strength(hole, table: dict[tuple, float]) -> float:
    """Look a holding up in a strength table, whichever order it is given in."""
    a, b = hole
    return table.get((a, b), table.get((b, a), 0.0))


def draw_value(hole, board) -> float:
    """Rough worth of the draws a hand holds, as a strength-equivalent.

    Detects flush draws and open-ended/gutshot straight draws. Returns 0 when
    there is nothing to draw to, or on the river where draws are worthless.
    """
    hole, board = list(hole), list(board)
    if len(board) >= 5 or not board:
        return 0.0

    cards = hole + board
    best = 0.0

    # flush draw: four of a suit, at least one of them in hand
    suits = Counter(str(c)[1] for c in cards)
    for suit, n in suits.items():
        if n == 4 and any(str(c)[1] == suit for c in hole):
            best = max(best, 0.52)
        elif n == 3 and len(board) == 3 and \
                sum(1 for c in hole if str(c)[1] == suit) == 2:
            best = max(best, 0.20)          # backdoor

    # straight draws: look for four to a run, wheel included
    ranks = {RANKS.index(str(c)[0]) for c in cards}
    if 12 in ranks:
        ranks.add(-1)                        # ace plays low
    for low in range(-1, 9):
        window = {low, low + 1, low + 2, low + 3, low + 4}
        have = len(window & ranks)
        if have == 4:
            # open-ended if the missing card is on either end, else a gutshot
            missing = (window - ranks).pop()
            ends = missing in (low, low + 4)
            best = max(best, 0.48 if ends else 0.30)
    return best


def effective_strength(hole, board, table: dict | None = None) -> float:
    """What a bot acts on: made-hand strength, lifted by any draw it holds.

    Pass `table` (from `strength_table`) to score many holdings on one board
    without recomputing the field each time -- that is the path range inference
    uses.
    """
    if not board:
        return preflop_percentile(hole)
    made = (table_strength(hole, table) if table is not None
            else showdown_strength(hole, board))
    return max(made, draw_value(hole, board) * (1.0 - made) + made * 0.85)


def wetness(board) -> float:
    """Cached by board; see `_wetness`."""
    return _wetness(tuple(str(c) for c in board))


@functools.lru_cache(maxsize=4096)
def _wetness(board: tuple[str, ...]) -> float:
    """How draw-heavy a board is, 0 (dry, e.g. K72 rainbow) to 1 (e.g. JT9 two-tone).

    Two parts, added and capped at 1:

      * flush: two of a suit 0.35, three or more 0.6 (a flush is possible);
      * straight: the most distinct ranks inside any five-rank window
        (ace counted high and low), 2 -> 0.2, 3 -> 0.45, 4+ -> 0.6.

    A paired board scales the total by 0.7: fewer live draws, and the pair
    itself is what hands are built around. Public cards only, so a bot that
    reads it stays a function range inference can invert.
    """
    if not board:
        return 0.0
    suits = [c[1] for c in board]
    ranks = ["23456789TJQKA".index(c[0]) + 2 for c in board]
    top_suit = max(suits.count(s) for s in set(suits))
    flush = 0.6 if top_suit >= 3 else 0.35 if top_suit == 2 else 0.0
    distinct = set(ranks) | ({1} if 14 in ranks else set())
    window = max(sum(1 for r in distinct if lo <= r <= lo + 4) for lo in range(1, 11))
    straight = {0: 0.0, 1: 0.0, 2: 0.2, 3: 0.45}.get(window, 0.6)
    wet = min(1.0, flush + straight)
    if len(set(ranks)) < len(ranks):
        wet *= 0.7
    return wet
