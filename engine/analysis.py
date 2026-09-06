"""Range-aware analysis: bands 1, 2 and 4 of the dashboard.

The organising idea is that the aggregate equity and the per-combo equity
distribution are the *same* enumeration. Computing them separately would walk
every (runout, combo) pair twice, so `breakdown` accumulates per-combo results
in one pass and derives the aggregate as their weighted mean.
"""
from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass

from .cards import DECK
from .equity import EquityResult, _BIT, mask
from .evaluator import hand_type, rank7


@dataclass(frozen=True)
class ComboEquity:
    """Hero's equity against one specific villain holding."""

    combo: tuple
    weight: float
    equity: float
    villain_hand: str      # villain's made hand on the current board

    @property
    def label(self) -> str:
        return "".join(str(c) for c in self.combo)


@dataclass
class Breakdown:
    """Bands 1 and 2: what villain can have, and how hero fares against each."""

    aggregate: EquityResult
    combos: list[ComboEquity]

    @property
    def sorted_curve(self) -> list[ComboEquity]:
        """Combos worst-to-best for hero -- the shape band 2 plots."""
        return sorted(self.combos, key=lambda c: c.equity)

    def category_counts(self) -> dict[str, float]:
        """Weighted combo count per villain made-hand class. Band 1's readout."""
        out: Counter = Counter()
        for c in self.combos:
            out[c.villain_hand] += c.weight
        return dict(out.most_common())

    def crushing(self, threshold: float = 0.8) -> float:
        """Weighted share of villain's range hero dominates."""
        tot = sum(c.weight for c in self.combos) or 1.0
        return sum(c.weight for c in self.combos if c.equity >= threshold) / tot

    def crushed_by(self, threshold: float = 0.2) -> float:
        tot = sum(c.weight for c in self.combos) or 1.0
        return sum(c.weight for c in self.combos if c.equity <= threshold) / tot


def breakdown(hero, villain_range, board) -> Breakdown:
    """Per-combo equities plus the aggregate, in a single enumeration pass."""
    hero, board = list(hero), list(board)
    need = 5 - len(board)
    dead = mask(hero) | mask(board)

    combos = [(list(c), w, mask(c))
              for c, w in villain_range.weighted_combos()
              if w > 0 and not (mask(c) & dead)]
    if not combos:
        raise ValueError("villain range is empty after removing blocked combos")

    pool = [c for c in DECK if not (_BIT[c] & dead)]
    n = len(combos)
    win = [0.0] * n
    tie = [0.0] * n
    seen = [0] * n

    runouts = itertools.combinations(pool, need) if need else [()]
    for extra in runouts:
        full = board + list(extra)
        drawn = mask(extra)
        hero_rank = rank7(hero + full)
        for i, (cards_, _w, cmask) in enumerate(combos):
            if drawn & cmask:
                continue
            v = rank7(cards_ + full)
            if hero_rank > v:
                win[i] += 1
            elif hero_rank == v:
                tie[i] += 1
            seen[i] += 1

    out: list[ComboEquity] = []
    num = den = 0.0
    agg_win = agg_tie = 0.0
    for i, (cards_, w, _m) in enumerate(combos):
        if not seen[i]:
            continue
        eq = (win[i] + tie[i] / 2) / seen[i]
        out.append(ComboEquity(tuple(cards_), w, eq, hand_type(cards_ + board)))
        num += w * eq
        den += w
        agg_win += w * win[i] / seen[i]
        agg_tie += w * tie[i] / seen[i]

    aggregate = EquityResult(num / den, agg_win / den, agg_tie / den,
                             "exact", sum(seen))
    return Breakdown(aggregate, out)


# ------------------------------------------------------------ band 4

@dataclass(frozen=True)
class RunoutCard:
    """One cell of the heat map: what this card does to hero's equity."""

    card: str
    equity: float
    delta: float

    @property
    def is_out(self) -> bool:
        """A card that takes hero from behind to in front."""
        return self.equity > 0.5 >= self.equity - self.delta

    @property
    def is_disaster(self) -> bool:
        return self.equity < 0.5 <= self.equity - self.delta


@dataclass
class RunoutMap:
    """Every card that can come next, scored by how it moves hero's equity."""

    current: float
    cards: list[RunoutCard]

    @property
    def outs(self) -> list[RunoutCard]:
        return [c for c in self.cards if c.is_out]

    @property
    def disasters(self) -> list[RunoutCard]:
        return [c for c in self.cards if c.is_disaster]

    @property
    def out_count(self) -> int:
        return len(self.outs)

    def best(self, k: int = 5) -> list[RunoutCard]:
        return sorted(self.cards, key=lambda c: -c.delta)[:k]

    def worst(self, k: int = 5) -> list[RunoutCard]:
        return sorted(self.cards, key=lambda c: c.delta)[:k]


def runout_map(hero, villain_range, board) -> RunoutMap:
    """Equity after each possible next card. Band 4, and the source of outs.

    Outs are not counted separately anywhere: an out is simply a card whose
    resulting equity crosses 50%, which is what `RunoutCard.is_out` tests.
    """
    from .equity import equity_vs_range

    hero, board = list(hero), list(board)
    if len(board) >= 5:
        raise ValueError("no cards left to come")

    current = equity_vs_range(hero, villain_range, board).equity
    dead = mask(hero) | mask(board)

    cells = []
    for c in DECK:
        if _BIT[c] & dead:
            continue
        eq = equity_vs_range(hero, villain_range, board + [c]).equity
        cells.append(RunoutCard(str(c), eq, eq - current))
    return RunoutMap(current, cells)


# ------------------------------------------------------------ blockers

@dataclass
class BlockerReport:
    """How hero's own two cards prune villain's range."""

    removed: dict[str, float]        # hero card -> weighted combos it removes
    categories: dict[str, float]     # made-hand class -> weighted combos removed
    combos_before: float
    combos_after: float

    @property
    def fraction_removed(self) -> float:
        if self.combos_before <= 0:
            return 0.0
        return 1.0 - self.combos_after / self.combos_before


def blocker_report(hero, villain_range, board) -> BlockerReport:
    """Which villain holdings hero's cards make impossible, and of what type."""
    hero, board = list(hero), list(board)
    board_mask = mask(board)

    before = after = 0.0
    per_card: dict[str, float] = {str(c): 0.0 for c in hero}
    per_cat: Counter = Counter()

    for combo, w in villain_range.weighted_combos():
        if w <= 0:
            continue
        cm = mask(combo)
        if cm & board_mask:
            continue                       # already impossible, not hero's doing
        before += w
        blocking = [c for c in hero if _BIT[c] & cm]
        if not blocking:
            after += w
            continue
        for c in blocking:
            per_card[str(c)] += w
        per_cat[hand_type(list(combo) + board)] += w

    return BlockerReport(per_card, dict(per_cat.most_common()), before, after)
