"""Analysis layer: the per-combo breakdown, blockers, and the runout map."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from engine.cards import cards
from engine.equity import equity_vs_range, equity_vs_hand
from engine.metrics import rule_of_2_and_4
from engine.ranges import Range
from engine.analysis import breakdown, blocker_report, runout_map


HERO = cards("As Kd")
FLOP = cards("Qh 7s 2c")
RANGE = Range.from_string("22+,ATs+,KQs,AQo+,KQo")


def test_breakdown_aggregate_matches_the_standalone_equity_path():
    """Two independent code paths over the same enumeration must agree."""
    b = breakdown(HERO, RANGE, FLOP)
    direct = equity_vs_range(HERO, RANGE, FLOP, force="exact")
    assert b.aggregate.equity == pytest.approx(direct.equity, abs=1e-9)


def test_each_combo_equity_matches_a_direct_head_to_head():
    b = breakdown(HERO, RANGE, FLOP)
    for ce in b.sorted_curve[:4] + b.sorted_curve[-4:]:
        direct = equity_vs_hand(HERO, list(ce.combo), FLOP)
        assert ce.equity == pytest.approx(direct.equity, abs=1e-9), ce.label


def test_curve_is_ordered_and_spans_a_real_range():
    curve = breakdown(HERO, RANGE, FLOP).sorted_curve
    assert curve == sorted(curve, key=lambda c: c.equity)
    # ace-high vs a strong range: crushed by sets, ahead of the unpaired broadways
    assert curve[0].equity < 0.1
    assert curve[-1].equity > 0.8


def test_blockers_account_for_every_removed_combo():
    """As and Kd each remove combos; the totals must reconcile."""
    r = blocker_report(HERO, RANGE, FLOP)
    assert r.combos_after < r.combos_before
    assert r.removed["As"] > 0 and r.removed["Kd"] > 0
    assert sum(r.categories.values()) == pytest.approx(
        r.combos_before - r.combos_after)


def test_hero_blocks_more_aces_than_kings_against_an_ace_heavy_range():
    r = blocker_report(HERO, RANGE, FLOP)
    assert r.removed["As"] > r.removed["Kd"]


def test_runout_map_covers_the_whole_remaining_deck():
    rm = runout_map(HERO, RANGE, FLOP)
    assert len(rm.cards) == 52 - 2 - 3
    assert {c.card for c in rm.cards} & {"As", "Kd", "Qh", "7s", "2c"} == set()


def test_outs_are_the_cards_that_cross_fifty_percent():
    """AK on Q72 vs a strong range: the outs are the three aces and three kings."""
    rm = runout_map(HERO, RANGE, FLOP)
    out_ranks = sorted(c.card[0] for c in rm.outs)
    assert out_ranks == ["A", "A", "A", "K", "K", "K"]
    assert rm.out_count == 6


def test_rule_of_four_overestimates_a_real_draw():
    """The teaching display: the shortcut runs high, and by how much."""
    hero, board = cards("As Ks"), cards("7s 2s 9h")
    exact = equity_vs_hand(hero, cards("Qh Qd"), board).equity
    shortcut = rule_of_2_and_4(15, streets_to_come=2)   # 9 flush + 3 A + 3 K
    assert shortcut > exact                 # 60% claimed vs 54.1% real
    assert shortcut - exact == pytest.approx(0.0586, abs=0.001)
