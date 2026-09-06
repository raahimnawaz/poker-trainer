"""Band 3 arithmetic. Every value here is checkable on paper, deliberately."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from engine import metrics as m


def test_pot_odds_of_a_quarter_pot_call():
    # villain bet 50 into 100, so hero faces 50 to win 200
    assert m.required_equity(150, 50) == pytest.approx(0.25)
    assert m.pot_odds_ratio(150, 50) == "3.0 : 1"


def test_ev_call_flips_sign_at_the_break_even_point():
    assert m.ev_call(0.25, 150, 50) == pytest.approx(0.0)
    assert m.ev_call(0.30, 150, 50) == pytest.approx(10.0)
    assert m.ev_call(0.20, 150, 50) == pytest.approx(-10.0)


def test_pot_sized_bet_gives_the_textbook_numbers():
    pot, bet = 100, 100
    assert m.mdf(pot, bet) == pytest.approx(0.5)
    assert m.breakeven_fold_frequency(pot, bet) == pytest.approx(0.5)
    assert m.optimal_bluff_fraction(pot, bet) == pytest.approx(1 / 3)
    assert m.bluff_to_value(pot, bet) == "1 : 2.0"


def test_half_pot_bet():
    pot, bet = 100, 50
    assert m.mdf(pot, bet) == pytest.approx(2 / 3)
    assert m.breakeven_fold_frequency(pot, bet) == pytest.approx(1 / 3)
    assert m.optimal_bluff_fraction(pot, bet) == pytest.approx(0.25)
    assert m.bluff_to_value(pot, bet) == "1 : 3.0"


def test_mdf_and_alpha_are_complements():
    for bet in (25, 50, 100, 200):
        assert m.mdf(100, bet) + m.breakeven_fold_frequency(100, bet) == pytest.approx(1.0)


def test_bet_ev_matches_call_ev_when_villain_never_folds():
    """Betting into a villain who always calls is just building a pot."""
    got = m.ev_bet(0.6, 100, 50, fold_frequency=0.0)
    assert got == pytest.approx(0.6 * 200 - 50)


def test_bet_ev_is_pot_when_villain_always_folds():
    assert m.ev_bet(0.0, 100, 50, fold_frequency=1.0) == pytest.approx(100)


def test_decision_recommends_the_profitable_call():
    d = m.decision(equity=0.40, pot=150, to_call=50, effective_stack=500)
    assert d.required == pytest.approx(0.25)
    assert d.best_action == "call"
    assert d.margin == pytest.approx(0.15)
    assert d.spr == pytest.approx(500 / 150)
    # pot includes villain's 50, so MDF is computed against the 100 that preceded it
    assert d.mdf == pytest.approx(2 / 3)


def test_decision_recommends_folding_when_priced_out():
    d = m.decision(equity=0.10, pot=150, to_call=50, effective_stack=500)
    assert d.best_action == "fold"
    assert d.margin < 0
    assert d.ev_call < 0
