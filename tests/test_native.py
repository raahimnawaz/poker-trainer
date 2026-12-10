"""The Rust equity kernel (native/) against the pure-Python engine."""
import itertools
import random

import pytest

import engine.equity as E
from engine.cards import DECK, cards
from engine.evaluator import rank7

pn = pytest.importorskip("poker_native")


def test_hand_order_matches_eval7():
    rng = random.Random(0)
    for _ in range(50_000):
        a = rng.sample(DECK, 7)
        b = a[:5] + rng.sample([c for c in DECK if c not in a], 2)
        ra, rb = rank7(a), rank7(b)
        na = pn.rank([E._INDEX[c] for c in a])
        nb = pn.rank([E._INDEX[c] for c in b])
        assert (ra > rb) == (na > nb) and (ra == rb) == (na == nb), (a, b)


@pytest.mark.parametrize("board", ["Kc 7d 2h", "Jh Th 9c 2s", "Jh Th 9c 2s 3h"])
def test_postflop_table_is_exact(board):
    hero, b = cards("As Kd"), cards(board)
    pool = [c for c in DECK if c not in hero + b]
    combos = list(itertools.combinations(pool, 2))
    table = E.combo_table(hero, combos, b)
    for c in combos[::53]:
        assert table[c] == pytest.approx(E.equity_vs_hand(hero, c, b).equity, abs=1e-12)


def test_preflop_range_equity_matches_monte_carlo():
    from engine.ranges import Range
    hero = cards("Ah Qh")
    pool = [c for c in DECK if c not in hero]
    rng = Range({c: 1.0 for c in itertools.combinations(pool, 2)})
    table = E.combo_table(hero, list(rng.weights), ())
    mc = E.equity_vs_range(hero, rng, (), samples=200_000, seed=3)
    assert E.range_equity(table, rng) == pytest.approx(mc.equity, abs=mc.ci + 0.003)
