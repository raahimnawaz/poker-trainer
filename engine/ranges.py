"""Weighted hand ranges and the 13x13 grid the dashboard edits.

Grid convention (the one every poker tool uses): rank order is A..2 on both
axes, the diagonal is pocket pairs, above the diagonal is suited, below is
offsuit. Cell (row, col) therefore names 'AKs' at (0, 1) and 'AKo' at (1, 0).
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field

import eval7

from .cards import DECK, RANKS

#: Grid axis order, ace first, matching how the UI draws it.
GRID_RANKS = "AKQJT98765432"

Combo = tuple  # (Card, Card), always ordered high rank first


def _rank_index(card) -> int:
    return GRID_RANKS.index(str(card)[0])


def _ordered(a, b) -> Combo:
    """Canonical combo ordering: higher rank first, then suit, for stable keys."""
    if (_rank_index(a), str(a)[1]) <= (_rank_index(b), str(b)[1]):
        return (a, b)
    return (b, a)


def cell_label(row: int, col: int) -> str:
    """Name of a grid cell, e.g. (0,0)->'AA', (0,1)->'AKs', (1,0)->'AKo'."""
    hi, lo = GRID_RANKS[min(row, col)], GRID_RANKS[max(row, col)]
    if row == col:
        return hi + hi
    return f"{hi}{lo}{'s' if row < col else 'o'}"


def cell_combos(row: int, col: int) -> list[Combo]:
    """The 4, 6, or 12 concrete card pairs a grid cell expands to."""
    hi, lo = GRID_RANKS[min(row, col)], GRID_RANKS[max(row, col)]
    highs = [c for c in DECK if str(c)[0] == hi]
    lows = [c for c in DECK if str(c)[0] == lo]
    if row == col:
        return [_ordered(a, b) for a, b in itertools.combinations(highs, 2)]
    suited = row < col
    out = []
    for a in highs:
        for b in lows:
            if (str(a)[1] == str(b)[1]) == suited:
                out.append(_ordered(a, b))
    return out


@dataclass
class Range:
    """A villain range: concrete two-card combos, each with a weight in [0, 1]."""

    weights: dict[Combo, float] = field(default_factory=dict)
    label: str = ""

    def __post_init__(self) -> None:
        """Normalise every key to canonical order.

        Combos are looked up by tuple identity all over this module, so a Range
        built with (2c, Ah) and one built with (Ah, 2c) would silently disagree.
        Range inference produced its keys in deck order and this class expects
        rank order, which made `to_grid` miss almost every cell -- a 642-combo
        range lit six of 169 squares. Normalising on construction removes the
        whole class of bug rather than fixing the one caller.
        """
        fixed = {}
        for combo, w in self.weights.items():
            fixed[_ordered(*combo)] = w
        self.weights = fixed

    # -- construction ----------------------------------------------------

    @classmethod
    def from_string(cls, text: str) -> "Range":
        """Parse standard range notation: '22+, AJs+, KQo, AA:0.5'."""
        parsed = eval7.HandRange(text)
        weights: dict[Combo, float] = {}
        for cards_, weight in parsed.hands:
            if weight > 0:
                weights[_ordered(*cards_)] = float(weight)
        return cls(weights, label=text)

    @classmethod
    def from_grid(cls, grid: dict[str, float]) -> "Range":
        """Build from {cell_label: weight}, which is what the UI sends."""
        weights: dict[Combo, float] = {}
        by_label = {
            cell_label(r, c): (r, c)
            for r in range(13) for c in range(13)
        }
        for label, weight in grid.items():
            if weight <= 0:
                continue
            if label not in by_label:
                raise ValueError(f"unknown grid cell {label!r}")
            for combo in cell_combos(*by_label[label]):
                weights[combo] = float(weight)
        return cls(weights)

    @classmethod
    def full(cls) -> "Range":
        """Every possible holding, weight 1.0. 1326 combos."""
        return cls({_ordered(a, b): 1.0
                    for a, b in itertools.combinations(DECK, 2)}, label="random")

    # -- access ----------------------------------------------------------

    def weighted_combos(self) -> list[tuple[Combo, float]]:
        return list(self.weights.items())

    def blocked_by(self, dead) -> "Range":
        """Drop every combo using a card in `dead` (hero's cards, the board)."""
        seen = {str(c) for c in dead}
        return Range(
            {k: v for k, v in self.weights.items()
             if not seen & {str(c) for c in k}},
            label=self.label,
        )

    def to_grid(self) -> dict[str, float]:
        """Average weight per grid cell, for rendering the 13x13."""
        out: dict[str, float] = {}
        for r in range(13):
            for c in range(13):
                combos = cell_combos(r, c)
                total = sum(self.weights.get(k, 0.0) for k in combos)
                if total > 0:
                    out[cell_label(r, c)] = total / len(combos)
        return out

    def survival_grid(self, dead) -> dict[str, float]:
        """Per cell, the fraction of its combos that survive the dead cards.

        Blocking is a matter of degree, not a flag. Holding As Kd leaves three
        of six AA combos and two of four AKs combos, so rendering either cell
        as simply "blocked" overstates what your cards actually remove.
        """
        seen = {str(c) for c in dead}
        out: dict[str, float] = {}
        for r in range(13):
            for c in range(13):
                combos = [k for k in cell_combos(r, c)
                          if self.weights.get(k, 0.0) > 0]
                if not combos:
                    continue
                alive = sum(1 for k in combos
                            if not seen & {str(x) for x in k})
                out[cell_label(r, c)] = alive / len(combos)
        return out

    @property
    def combo_count(self) -> float:
        """Weighted number of combos -- the figure the combo counter shows."""
        return sum(self.weights.values())

    def __len__(self) -> int:
        return len(self.weights)

    def __repr__(self) -> str:
        name = self.label or f"{len(self.weights)} combos"
        return f"Range({name!r}, {self.combo_count:.1f} weighted combos)"
