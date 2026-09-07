"""Generating labelled decisions at scale.

A human session yields a few hundred decisions, which is thin for fitting
anything. Self-play yields as many as you like, and every one is labelled by
the same scorer the trainer uses, so the model is learning the same target the
player sees.

**Read this before trusting a model fit on this data.** Every label here is the
EV gap against *these bots*, using their own policy for fold equity. That makes
it an honest measure of where a player leaks against this pool, and it is not
the same thing as where they would leak against people. The bots are known to
be exploitable; a model fit here inherits that exactly.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass

from engine.ranges import Range
from game.bots import RuleBot
from game.decisions import DecisionLog, DecisionRecord, score
from game.personas import ARCHETYPES, sample as sample_persona
from game.range_inference import RangeTracker
from game.state import Hand, Player

HERO = 0


def subsample(rng_range: Range, n: int, rnd: random.Random) -> Range:
    """Thin a range to at most `n` combos, keeping the weight distribution.

    A uniform subset rather than the top-weighted combos: taking the heaviest
    would systematically strengthen the range and quietly bias every fold
    frequency computed against it.
    """
    combos = rng_range.weighted_combos()
    if len(combos) <= n:
        return rng_range
    picked = rnd.sample(combos, n)
    return Range(dict(picked), label=rng_range.label)


@dataclass
class GenerationStats:
    hands: int = 0
    decisions: int = 0
    seconds: float = 0.0

    def __str__(self) -> str:
        rate = self.decisions / self.seconds if self.seconds else 0
        return (f"{self.decisions} decisions from {self.hands} hands "
                f"in {self.seconds:.0f}s ({rate:.1f}/s)")


def generate(hands: int = 400, seed: int = 0, hero_persona: str | None = None,
             villain_persona: str | None = None, stack: int = 200,
             max_combos: int = 220, full_scoring: bool = True,
             log: DecisionLog | None = None) -> tuple[DecisionLog, GenerationStats]:
    """Play hands with a bot in the hero seat, scoring every decision it makes.

    `hero_persona` None means a fresh persona sampled per hand, which spreads
    the decisions across the whole behaviour space instead of profiling one
    style. `max_combos` caps the range used for fold-equity work; the full
    posterior is often over a thousand combos and the sweep is the dominant
    cost.
    """
    rnd = random.Random(seed)
    out = log if log is not None else DecisionLog()
    stats = GenerationStats()
    started = time.perf_counter()

    for i in range(hands):
        hero_kind = hero_persona or rnd.choice(list(ARCHETYPES))
        vill_kind = villain_persona or rnd.choice(list(ARCHETYPES))
        bots = [
            RuleBot(sample_persona(rnd, hero_kind), random.Random(rnd.randrange(1 << 30))),
            RuleBot(sample_persona(rnd, vill_kind), random.Random(rnd.randrange(1 << 30))),
        ]
        players = [Player("hero", stack), Player("villain", stack)]
        h = Hand(players, button=i % 2, small_blind=1, big_blind=2, rng=rnd)
        tracker = RangeTracker.uniform(dead=players[HERO].hole)

        guard = 0
        while not h.finished:
            seat = h.to_act
            action = bots[seat].act(h, h.players[seat])

            if seat == HERO:
                villain_range = subsample(tracker.to_range(), max_combos, rnd)
                if len(villain_range):
                    sc = score(h, HERO, villain_range,
                               villain_seat=1 if full_scoring else None,
                               villain_bot=bots[1] if full_scoring else None,
                               chosen=action)
                    out.add(i, h, HERO, sc, tracker.confidence)
                    stats.decisions += 1
            else:
                tracker.observe(h, seat, action, bots[seat])

            h.act(action)
            if h.board:
                tracker.remove(h.board)
            guard += 1
            if guard > 300:
                raise RuntimeError("hand failed to terminate")

        stats.hands += 1

    stats.seconds = time.perf_counter() - started
    return out, stats


def to_matrix(records: list[DecisionRecord]) -> tuple[list[list[float]], list[float], list[str]]:
    """Feature matrix, labels, and column names -- in a stable column order."""
    if not records:
        return [], [], []
    names = sorted(records[0].features)
    expected = set(names)

    X = []
    for i, r in enumerate(records):
        if set(r.features) != expected:
            missing = sorted(expected - set(r.features))
            extra = sorted(set(r.features) - expected)
            raise ValueError(
                f"decision {i} (hand {r.hand_id}) has a different feature "
                f"vector to the first row: missing {missing}, extra {extra}. "
                f"A ragged matrix means the dataset was built by more than one "
                f"version of features_of; regenerate it rather than dropping "
                f"columns, which would silently change what the model sees.")
        X.append([r.features[n] for n in names])
    y = [r.ev_gap for r in records]
    return X, y, names
