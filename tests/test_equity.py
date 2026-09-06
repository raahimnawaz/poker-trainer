"""Fixture and property tests for the equity engine.

The absolute values below were established by independent brute-force
enumeration over eval7.evaluate (see docs/eval7-findings.md) and cross-checked
against published equities. Suit configurations are pinned deliberately: AA vs
KK ranges from 81.26% to 82.64% depending on suits, so an unpinned fixture
would be meaningless.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from engine.cards import cards
from engine.equity import equity_vs_hand, equity_vs_range
from engine.ranges import Range


# ---------------------------------------------------------------- fixtures

def test_aa_vs_kk_pinned_suits():
    """AsAh vs KsKh: both hands share both suits, AA's best case."""
    r = equity_vs_hand(cards("As Ah"), cards("Ks Kh"))
    assert r.method == "exact"
    assert r.trials == 1_712_304
    assert r.equity == pytest.approx(0.826366, abs=1e-5)


def test_aks_vs_qq():
    r = equity_vs_hand(cards("As Ks"), cards("Qh Qd"))
    assert r.equity == pytest.approx(0.462145, abs=1e-5)


def test_flop_to_river_nut_flush_draw():
    """AsKs on 7s2s9h vs QQ: nut flush draw plus two overcards."""
    r = equity_vs_hand(cards("As Ks"), cards("Qh Qd"), cards("7s 2s 9h"))
    assert r.trials == 990
    assert r.equity == pytest.approx(0.541414, abs=1e-5)


def test_royal_flush_on_complete_board_is_certain():
    r = equity_vs_range(cards("As Ks"), Range.from_string("22+"),
                        cards("Qs Js Ts 2h 3d"))
    assert r.equity == 1.0


def test_board_plays_is_a_chop():
    """Royal on the board: nobody can improve, everyone chops."""
    r = equity_vs_hand(cards("2c 3d"), cards("7h 8h"), cards("As Ks Qs Js Ts"))
    assert r.equity == 0.5
    assert r.tie == 1.0


# -------------------------------------------------------------- properties

def test_components_are_a_partition():
    r = equity_vs_hand(cards("As Kd"), cards("Qh Qs"), cards("Jc 7d 2h"))
    assert r.win + r.tie + r.lose == pytest.approx(1.0)
    assert r.equity == pytest.approx(r.win + r.tie / 2)


def test_zero_sum_between_two_hands():
    """Hero's equity plus villain's must be exactly one."""
    a, b, board = cards("As Kd"), cards("Qh Qs"), cards("Jc 7d 2h")
    assert (equity_vs_hand(a, b, board).equity
            + equity_vs_hand(b, a, board).equity) == pytest.approx(1.0)


def test_range_of_one_hand_equals_hand_vs_hand():
    """The range path and the single-hand path must agree exactly."""
    hero, board = cards("As Kd"), cards("Jc 7d 2h")
    direct = equity_vs_hand(hero, cards("Qh Qs"), board)
    viaRange = equity_vs_range(hero, Range.from_string("QhQs"), board)
    assert viaRange.method == "exact"
    assert viaRange.equity == pytest.approx(direct.equity, abs=1e-12)


def test_sampled_interval_contains_the_exact_answer():
    """The headline honesty guarantee: the CI must actually cover the truth."""
    hero, board = cards("As Kd"), cards("Jc 7d 2h")
    rng = Range.from_string("22+,ATs+,KQs,AQo+")
    exact = equity_vs_range(hero, rng, board, force="exact")
    misses = 0
    for seed in range(20):
        s = equity_vs_range(hero, rng, board, force="sampled",
                            samples=20_000, seed=seed)
        if not (s.ci_low <= exact.equity <= s.ci_high):
            misses += 1
    # 95% intervals over 20 trials: 0-2 misses is expected, 5+ means broken.
    assert misses <= 3, f"{misses}/20 intervals missed {exact.equity:.4f}"


def test_blocked_combos_are_removed():
    """Hero holding both black aces leaves only 1 combo of AA for villain."""
    hero = cards("As Ac")
    rng = Range.from_string("AA").blocked_by(hero)
    assert len(rng) == 1
