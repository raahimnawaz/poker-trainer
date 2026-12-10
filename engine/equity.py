"""Equity: the number every other dashboard statistic is derived from.

Two paths, and the caller always learns which one ran:

  exact    full enumeration of every remaining runout. No error.
  sampled  uniform Monte Carlo with a 95% confidence interval.

Performance notes, because the hot loop runs on every dashboard update:

  * Card conflicts are tested with 52-bit masks, not set intersections.
  * Villain combos are drawn with bisect over precomputed cumulative weights;
    random.choices re-accumulates its weight list on every call and cost more
    than the hand evaluation itself.
  * The exact path evaluates hero once per runout rather than once per
    (runout, combo) pair, since the board is shared across every combo that
    does not conflict with it.
"""
from __future__ import annotations

import bisect
import itertools
import math
import random
from dataclasses import dataclass

from .cards import DECK
from .evaluator import rank7

#: Bit position per card, for O(1) conflict tests.
_BIT = {c: 1 << i for i, c in enumerate(DECK)}

#: Max (runouts x combos) pairs before falling back to sampling. Measured on
#: this machine: 400k pairs is ~280ms, and at that size exact enumeration is
#: actually *cheaper* than a 50k-sample Monte Carlo while carrying no error, so
#: the threshold sits above the typical flop workload. Preflop is far beyond it
#: (1.7M runouts) and always samples.
EXACT_BUDGET = 400_000
DEFAULT_SAMPLES = 50_000


def mask(cards) -> int:
    m = 0
    for c in cards:
        m |= _BIT[c]
    return m


@dataclass(frozen=True)
class EquityResult:
    """Hero's share of the pot at showdown, as a fraction of 1.0."""

    equity: float
    win: float
    tie: float
    method: str          # "exact" | "sampled"
    trials: int
    ci: float = 0.0      # +/- half-width of the 95% interval; 0.0 when exact

    @property
    def lose(self) -> float:
        return 1.0 - self.win - self.tie

    @property
    def ci_low(self) -> float:
        return max(0.0, self.equity - self.ci)

    @property
    def ci_high(self) -> float:
        return min(1.0, self.equity + self.ci)

    def __str__(self) -> str:
        if self.method == "exact":
            return f"{self.equity:.2%} (exact, {self.trials:,} runouts)"
        return f"{self.equity:.2%} +/- {self.ci:.2%} (sampled, n={self.trials:,})"


def equity_vs_hand(hero, villain, board=()) -> EquityResult:
    """Exact equity against one known villain holding."""
    hero, villain, board = list(hero), list(villain), list(board)
    dead = mask(hero) | mask(villain) | mask(board)
    pool = [c for c in DECK if not (_BIT[c] & dead)]
    need = 5 - len(board)

    win = tie = n = 0
    for extra in itertools.combinations(pool, need):
        full = board + list(extra)
        h, v = rank7(hero + full), rank7(villain + full)
        if h > v:
            win += 1
        elif h == v:
            tie += 1
        n += 1
    return EquityResult((win + tie / 2) / n, win / n, tie / n, "exact", n)


def _exact_vs_range(hero, combos, board) -> EquityResult:
    """Enumerate every runout once, scoring all non-conflicting combos against it."""
    hero, board = list(hero), list(board)
    dead = mask(hero) | mask(board)
    pool = [c for c in DECK if not (_BIT[c] & dead)]
    need = 5 - len(board)

    win = tie = total = 0.0
    pairs = 0
    for extra in itertools.combinations(pool, need):
        full = board + list(extra)
        drawn = mask(extra)
        hero_rank = rank7(hero + full)
        for cards_, weight, cmask in combos:
            if drawn & cmask:
                continue        # villain cannot hold a card that came off the deck
            v = rank7(cards_ + full)
            if hero_rank > v:
                win += weight
            elif hero_rank == v:
                tie += weight
            total += weight
            pairs += 1
    if total == 0:
        raise ValueError("no legal villain combos remain on this board")
    w, t = win / total, tie / total
    return EquityResult(w + t / 2, w, t, "exact", pairs)


def _sampled_vs_range(hero, combos, board, samples, seed) -> EquityResult:
    """Uniform Monte Carlo. Villain combo drawn by weight, runout drawn uniformly."""
    rng = random.Random(seed)
    rand = rng.random
    sample = rng.sample
    hero, board = list(hero), list(board)
    need = 5 - len(board)

    dead = mask(hero) | mask(board)
    pool = [c for c in DECK if not (_BIT[c] & dead)]

    hands = [c for c, _, _ in combos]
    masks = [m for _, _, m in combos]
    cum = list(itertools.accumulate(w for _, w, _ in combos))
    total = cum[-1]

    s = s2 = 0.0
    win = tie = 0
    for _ in range(samples):
        i = bisect.bisect(cum, rand() * total)
        if i >= len(hands):                 # float edge case at the top of the range
            i = len(hands) - 1
        villain, vmask = hands[i], masks[i]

        extra = sample(pool, need)
        while mask(extra) & vmask:          # redraw runouts that use villain's cards
            extra = sample(pool, need)

        full = board + extra
        h, v = rank7(hero + full), rank7(villain + full)
        if h > v:
            x = 1.0
            win += 1
        elif h == v:
            x = 0.5
            tie += 1
        else:
            x = 0.0
        s += x
        s2 += x * x

    n = samples
    m = s / n
    var = max(0.0, s2 / n - m * m)
    return EquityResult(m, win / n, tie / n, "sampled", n, 1.96 * math.sqrt(var / n))


def equity_vs_range(
    hero,
    villain_range,
    board=(),
    *,
    samples: int = DEFAULT_SAMPLES,
    seed: int | None = None,
    force: str | None = None,
) -> EquityResult:
    """Hero's equity against a weighted range of villain holdings.

    Picks exact enumeration when the work fits inside EXACT_BUDGET, otherwise
    samples. Pass force="exact" or force="sampled" to override.
    """
    hero, board = list(hero), list(board)
    need = 5 - len(board)
    if need < 0:
        raise ValueError("board has more than five cards")

    dead = mask(hero) | mask(board)
    combos = [
        (list(c), w, mask(c))
        for c, w in villain_range.weighted_combos()
        if w > 0 and not (mask(c) & dead)
    ]
    if not combos:
        raise ValueError("villain range is empty after removing blocked combos")

    runouts = math.comb(len(DECK) - len(hero) - len(board), need) if need else 1
    method = force or ("exact" if runouts * len(combos) <= EXACT_BUDGET else "sampled")
    if method == "exact":
        return _exact_vs_range(hero, combos, board)
    return _sampled_vs_range(hero, combos, board, samples, seed)


# ------------------------------------------------------------ per-combo table

#: Most (runout, combo) evaluations one table may cost. Every flop and turn
#: fits and is exact; preflop samples ~16k runouts shared by every combo
#: (~50 ms on 10 cores).
TABLE_BUDGET = 20_000_000

try:                                    # built from native/ by maturin
    from poker_native import combo_equities as _native_table
except ImportError:                     # pragma: no cover - depends on the build
    _native_table = None

#: Card index used by the native kernel: rank * 4 + suit, deuce = 0.
_INDEX = {c: "23456789TJQKA".index(str(c)[0]) * 4 + "cdhs".index(str(c)[1]) for c in DECK}


def combo_table(hero, combos, board=(), *, seed: int = 0) -> dict[tuple, float] | None:
    """Hero's equity against each villain combo, or None without the native build.

    Every combo meets the same runouts, so the equity against any range over
    these combos is the weighted mean of its entries (`range_equity`). A
    scorer asking about many sub-ranges -- the hands that call this size, the
    hands that re-raise it -- pays for one enumeration instead of one each.
    Combos sharing a card with hero or the board are dropped.
    """
    if _native_table is None:
        return None
    dead = mask(hero) | mask(board)
    keep = [tuple(c) for c in combos if not (mask(c) & dead)]
    if not keep:
        return {}
    eqs = _native_table([_INDEX[c] for c in hero], [_INDEX[c] for c in board],
                        [(_INDEX[a], _INDEX[b]) for a, b in keep], TABLE_BUDGET, seed)
    return dict(zip(keep, eqs))


def range_equity(table: dict[tuple, float], villain_range) -> float | None:
    """Equity against a range, read from a combo table. None if they share no combo."""
    num = den = 0.0
    for c, w in villain_range.weighted_combos():
        eq = table.get(tuple(c))
        if eq is not None and w > 0:
            num += w * eq
            den += w
    return num / den if den > 0 else None
