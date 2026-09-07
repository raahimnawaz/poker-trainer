"""The leak detector's methodology.

The estimator is the least interesting part. What these tests guard is the
evaluation being honest: that the split cannot leak a hand across it, that the
baseline is a real baseline, and that "beats the baseline" cannot be satisfied
by a model which is good at the cheap rows and useless at the expensive ones.
"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from game.decisions import DecisionRecord
from ml.dataset import subsample, to_matrix
from ml.leaks import (LeakReport, StreetMeanBaseline, _mae, _spearman,
                      split_by_hand)


def _rec(hand_id: int, street: float, gap: float, **extra) -> DecisionRecord:
    features = {"street": street, "equity": 0.5, "pot": 10.0, "to_call": 2.0,
                "price": 0.2, "spr": 5.0, "facing_bet": 1.0,
                "in_position": 0.0, "hand_strength": 0.5}
    features.update(extra)
    return DecisionRecord(
        hand_id=hand_id, street="FLOP", seat=0, hole=["As", "Kd"],
        board=["Qh", "7s", "2c"], pot=10.0, to_call=2.0, stack=100.0,
        chosen="call", best="raise to 6", ev_gap=gap, verdict="close",
        equity=0.5, options={"call": 1.0}, features=features)


# ------------------------------------------------------------ splitting

def test_split_keeps_whole_hands_on_one_side():
    """The property that stops the score being inflated.

    Decisions in one hand share a board, a range and a hole card pair. If a
    hand straddles the split, near-duplicates sit on both sides and the model
    is being tested on what it memorised.
    """
    records = [_rec(h, 3.0, 0.0) for h in range(40) for _ in range(3)]
    train, test = split_by_hand(records, test_fraction=0.25, seed=1)
    train_ids = {r.hand_id for r in train}
    test_ids = {r.hand_id for r in test}
    assert train_ids & test_ids == set(), "a hand appeared on both sides"
    assert train_ids | test_ids == {r.hand_id for r in records}


def test_split_is_roughly_the_requested_size():
    records = [_rec(h, 3.0, 0.0) for h in range(100)]
    train, test = split_by_hand(records, test_fraction=0.25, seed=2)
    assert 15 <= len(test) <= 35


def test_split_is_deterministic_for_a_seed():
    records = [_rec(h, 3.0, 0.0) for h in range(50)]
    a, _ = split_by_hand(records, seed=7)
    b, _ = split_by_hand(records, seed=7)
    assert [r.hand_id for r in a] == [r.hand_id for r in b]


# ------------------------------------------------------------ baseline

def test_baseline_predicts_the_street_mean():
    records = [_rec(1, 0.0, 2.0), _rec(2, 0.0, 4.0), _rec(3, 5.0, 10.0)]
    base = StreetMeanBaseline().fit(records)
    assert base.means[0.0] == pytest.approx(3.0)
    assert base.means[5.0] == pytest.approx(10.0)
    assert base.predict([_rec(9, 0.0, 0.0)]) == [pytest.approx(3.0)]


def test_baseline_falls_back_for_an_unseen_street():
    base = StreetMeanBaseline().fit([_rec(1, 0.0, 2.0), _rec(2, 0.0, 4.0)])
    assert base.predict([_rec(9, 4.0, 0.0)]) == [pytest.approx(3.0)]


# ------------------------------------------------------------ metrics

def test_mae_and_spearman_basics():
    assert _mae([1.0, 2.0], [1.0, 2.0]) == 0.0
    assert _mae([1.0, 3.0], [2.0, 2.0]) == pytest.approx(1.0)
    assert _spearman([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)
    assert _spearman([1.0, 2.0, 3.0], [3.0, 2.0, 1.0]) == pytest.approx(-1.0)


def test_spearman_is_rank_based_not_scale_based():
    """Ranking is the thing that matters: which spots are expensive."""
    y = [1.0, 2.0, 3.0, 4.0]
    assert _spearman(y, [10.0, 20.0, 30.0, 40.0]) == pytest.approx(1.0)


# --------------------------------------------------- the honesty gate

def _report(**kw) -> LeakReport:
    base = dict(rows_train=100, rows_test=40, zero_share=0.7,
                baseline_mae=1.0, model_mae=0.9,
                baseline_costly_mae=5.0, model_costly_mae=4.0,
                baseline_spearman=0.1, model_spearman=0.3, importances=[],
                costly_rows=12)
    base.update(kw)
    return LeakReport(**base)


def test_beating_the_baseline_needs_both_error_and_ranking():
    assert _report().beats_baseline

    # better overall MAE but worse on the rows that actually cost chips:
    # a model that predicts near zero everywhere wins overall MAE for free
    assert not _report(model_mae=0.1, model_costly_mae=6.0).beats_baseline

    # better error but no better at ranking which spots are expensive
    assert not _report(model_spearman=0.05).beats_baseline


def test_report_says_so_when_the_model_loses():
    text = _report(model_costly_mae=9.0).summary()
    assert "does NOT beat" in text
    assert "group-by" in text


# ------------------------------------------------------------ dataset

def test_to_matrix_uses_a_stable_column_order():
    rows = [_rec(1, 3.0, 1.0), _rec(2, 4.0, 2.0)]
    X, y, names = to_matrix(rows)
    assert names == sorted(names), "columns must be in a deterministic order"
    assert len(X) == 2 and len(X[0]) == len(names)
    assert y == [1.0, 2.0]
    assert X[0][names.index("street")] == 3.0


def test_to_matrix_handles_no_rows():
    assert to_matrix([]) == ([], [], [])


def test_subsample_preserves_weights_and_never_grows_a_range():
    from engine.ranges import Range
    full = Range.full()
    small = subsample(full, 50, random.Random(0))
    assert len(small) == 50
    assert all(w == 1.0 for w in small.weights.values())
    # asking for more than exists returns the range untouched
    assert subsample(small, 500, random.Random(0)) is small


# ------------------------------------------------- loading robustness

def test_to_matrix_names_the_offending_row_for_a_ragged_vector():
    """A bare KeyError says nothing about which dataset is broken or why."""
    good = _rec(1, 3.0, 1.0)
    bad = _rec(2, 3.0, 1.0)
    del bad.features["equity"]
    with pytest.raises(ValueError) as e:
        to_matrix([good, bad])
    msg = str(e.value)
    assert "equity" in msg and "hand 2" in msg


def test_load_tolerates_extra_fields_but_not_missing_ones(tmp_path):
    """The dataset file carries provenance beside the record fields, and gains
    fields over time; DecisionRecord(**row) broke on the first one added."""
    import json as _json
    from ml.leaks import load
    row = _rec(1, 3.0, 1.0).as_dict()

    ok = tmp_path / "ok.json"
    ok.write_text(_json.dumps({"records": [{**row, "future_field": 7}]}))
    assert len(load(str(ok))) == 1

    bad = tmp_path / "bad.json"
    row.pop("ev_gap")
    bad.write_text(_json.dumps({"records": [row]}))
    with pytest.raises(ValueError, match="ev_gap"):
        load(str(bad))


def test_no_costly_rows_is_no_evidence_not_a_loss():
    """"The model lost" and "there was nothing to measure" are different
    findings and used to render identically."""
    r = _report(costly_rows=0, baseline_costly_mae=0.0, model_costly_mae=0.0)
    assert not r.beats_baseline
    assert "nothing to judge" in r.verdict
    assert "does NOT beat" not in r.summary()
