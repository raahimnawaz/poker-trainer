"""Range inference and the bulk strength table.

The load-bearing test here is `test_the_actual_hand_is_never_eliminated`. The
bot demonstrably took the observed action while holding that hand, so any
inference that assigns it zero probability has contradicted an observation and
is simply wrong -- and the failure would otherwise be invisible, because a
confidently narrowed range looks exactly as plausible either way.
"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from engine.cards import cards
from game.bots import RuleBot
from game.personas import ARCHETYPES
from game.range_inference import RangeTracker
from game.state import ActionType, Hand, Player
from game.strength import (showdown_strength, strength_table, table_strength)

AGGRESSIVE = {ActionType.BET, ActionType.RAISE}


def _run(seed, hero="station", villain="lag", watch=1, stack=400):
    """Play one hand, tracking `watch`. Returns tracker, their hole, the hand."""
    rng = random.Random(seed)
    bots = [RuleBot(ARCHETYPES[hero], random.Random(seed + 1)),
            RuleBot(ARCHETYPES[villain], random.Random(seed + 2))]
    players = [Player("hero", stack), Player("villain", stack)]
    h = Hand(players, button=0, rng=rng)
    tr = RangeTracker.uniform(dead=players[0].hole)
    acted = 0
    while not h.finished:
        seat = h.to_act
        a = bots[seat].act(h, h.players[seat])
        if seat == watch:
            tr.observe(h, watch, a, bots[watch])
            acted += 1
        h.act(a)
        if h.board:
            tr.remove(h.board)
    return tr, players[watch].hole, h, acted


# ------------------------------------------------------- strength table

def test_strength_table_covers_every_holding():
    board = cards("Qh 7s 2c")
    t = strength_table(board)
    assert len(t) == 1176            # C(49, 2)
    assert all(0.0 <= v <= 1.0 for v in t.values())


def test_strength_table_agrees_with_the_exact_calculation():
    """The bulk table trades a little accuracy for ~2000x speed. Pin the trade."""
    board = cards("Qh 7s 2c")
    t = strength_table(board)
    rng = random.Random(3)
    errs = [abs(table_strength(k, t) - showdown_strength(list(k), board))
            for k in rng.sample(list(t), 150)]
    assert sum(errs) / len(errs) < 0.02
    assert max(errs) < 0.05


def test_strength_table_lookup_is_order_independent():
    board = cards("Qh 7s 2c")
    t = strength_table(board)
    a, b = cards("As Kd")
    assert table_strength((a, b), t) == table_strength((b, a), t)


def test_strength_table_ranks_the_nuts_top():
    board = cards("Qh 7s 2c")
    t = strength_table(board)
    assert table_strength(tuple(cards("Qs Qd")), t) > 0.97   # top set
    assert table_strength(tuple(cards("3d 4h")), t) < 0.30   # nothing


# ------------------------------------------------------------ purity

def test_action_probabilities_is_a_pure_function():
    """Inference inverts this policy, so it must be deterministic and free of
    side effects.

    It once called self.rng.random() in the bluff branch. That made two
    invocations disagree, so inference could evaluate a distribution assigning
    zero to the action the bot had actually taken -- and it consumed the bot's
    RNG stream 1225 times per observation, silently altering its later play.
    """
    checked = 0
    for seed in range(120):
        # two calling stations reach a flop most of the time
        bots = [RuleBot(ARCHETYPES["station"], random.Random(seed + 9)),
                RuleBot(ARCHETYPES["station"], random.Random(seed + 21))]
        players = [Player("a", 300), Player("b", 300)]
        h = Hand(players, button=0, rng=random.Random(seed))
        while not h.board and not h.finished:
            h.act(bots[h.to_act].act(h, h.actor()))
        if h.finished:
            continue                      # never reached a flop; try another deal

        bot = bots[h.to_act]
        me = h.actor()
        state_before = bot.rng.getstate()
        first = bot.action_probabilities(h, me)
        second = bot.action_probabilities(h, me)
        assert first == second, f"seed {seed}: policy is not deterministic"
        assert bot.rng.getstate() == state_before,             f"seed {seed}: policy consumed the RNG stream"
        checked += 1
        if checked >= 15:
            return
    pytest.fail(f"only {checked} deals reached a postflop decision")


# ------------------------------------------------------------ tracker

def test_uniform_tracker_starts_knowing_nothing():
    tr = RangeTracker.uniform(dead=cards("As Kd"))
    assert len(tr.weights) == 1225           # C(50, 2)
    assert tr.confidence == pytest.approx(0.0, abs=1e-9)


def test_board_cards_remove_combos():
    tr = RangeTracker.uniform(dead=cards("As Kd"))
    before = len(tr.weights)
    tr.remove(cards("Qh 7s 2c"))
    assert len(tr.weights) < before
    assert not any("Qh" in (str(a), str(b)) for a, b in tr.weights)


def test_observing_actions_narrows_the_range():
    for seed in range(50):
        tr, _, _, acted = _run(seed, villain="maniac")
        if acted:
            assert tr.confidence > 0.0
            assert len(tr.to_range()) < 1225
            return
    pytest.fail("no deal produced a villain action")


def test_the_actual_hand_is_never_eliminated():
    """A hand that demonstrably took the action must keep positive weight.

    This is the property that makes the inference sound rather than merely
    plausible-looking, so it is checked over many real hands rather than
    skipped on the deals where the villain happened to fold immediately. An
    earlier parametrised version skipped roughly three quarters of its cases
    and was protecting far less than it appeared to.
    """
    checked = 0
    for seed in range(300):
        tr, hole, _, acted = _run(seed, villain="lag")
        if acted == 0:
            continue
        key = tuple(hole)
        w = tr.weights.get(key, tr.weights.get((key[1], key[0])))
        assert w is not None, f"seed {seed}: the real hand left the posterior"
        assert w > 0.0, f"seed {seed}: the real hand got zero probability"
        checked += 1
        if checked >= 60:
            break
    assert checked >= 60, f"only {checked} hands had any villain action"


def test_the_real_hand_ends_up_well_ranked():
    """Not just surviving -- inference should push it towards the top."""
    ranks = []
    for seed in range(40):
        tr, hole, _, acted = _run(seed, villain="lag")
        if acted < 2:
            continue
        key = tuple(hole)
        w = tr.weights.get(key) or tr.weights.get((key[1], key[0])) or 0.0
        better = sum(1 for x in tr.weights.values() if x > w)
        ranks.append(better / max(1, len(tr.weights)))
    assert ranks, "no hand produced two or more observed actions"
    # the true hand should sit well inside the top half on average
    assert sum(ranks) / len(ranks) < 0.35


def test_aggression_is_more_informative_than_passivity():
    """An aggressive action should narrow the range more than a passive one.

    Measured per action, not per hand. Total confidence is the wrong statistic:
    a station takes many more actions per hand than a maniac, so it accumulates
    a similar total from many nearly worthless observations. What the model
    claims is that each aggressive action carries more, and that is what this
    checks.

    If this ever inverts, the likelihood has stopped tracking the policy.
    """
    passive, aggressive = [], []
    for seed in range(120):
        tr, _, _, acted = _run(seed, hero="station", villain="lag")
        for gain, act in zip(tr.information, tr.action_log):
            (aggressive if act.type in AGGRESSIVE else passive).append(gain)

    assert len(passive) > 20 and len(aggressive) > 20, "not enough of each kind"
    mean_p = sum(passive) / len(passive)
    mean_a = sum(aggressive) / len(aggressive)
    assert mean_a > mean_p * 1.5, (
        f"aggressive {mean_a:.4f} vs passive {mean_p:.4f}")


def test_confidence_is_bounded():
    for seed in range(30):
        tr, _, _, _ = _run(seed, villain="maniac")
        assert 0.0 <= tr.confidence <= 1.0


def test_inferred_range_is_usable_by_the_engine():
    """The posterior must drop straight into the dashboard's Range type."""
    from engine.analysis import breakdown
    for seed in range(60):
        tr, _, hand, acted = _run(seed, villain="lag")
        if acted == 0 or len(hand.board) < 3:
            continue
        rng = tr.to_range()
        assert len(rng) > 0
        bd = breakdown(hand.players[0].hole, rng, hand.board[:3])
        assert 0.0 <= bd.aggregate.equity <= 1.0
        return
    pytest.fail("no deal reached a flop with villain action")


# ------------------------------------------- confidence, degenerate cases

def test_an_empty_posterior_reports_no_confidence_not_total_confidence():
    """The bug this guards is the worst kind: loudest when it knows least.

    `len(vals) <= 1` used to return 1.0, conflating "one holding left, we know
    exactly what they have" with "nothing left, we know nothing". The UI renders
    the latter as "a strong read, 100%" beside an empty grid.
    """
    tr = RangeTracker.uniform(dead=cards("As Kd"))
    for k in tr.weights:
        tr.weights[k] = 0.0
    assert tr.confidence == 0.0
    assert len(tr.to_range()) == 0

    assert RangeTracker(weights={}).confidence == 0.0


def test_a_single_surviving_combo_is_genuine_certainty():
    tr = RangeTracker.uniform(dead=cards("As Kd"))
    keep = next(iter(tr.weights))
    tr.weights = {keep: 1.0}
    assert tr.confidence == 1.0


def test_confidence_rises_as_the_range_narrows():
    """Sanity on the middle of the scale, not just the two endpoints."""
    tr = RangeTracker.uniform(dead=cards("As Kd"))
    wide = tr.confidence
    keys = list(tr.weights)
    tr.weights = {k: 1.0 for k in keys[:40]}
    narrow = tr.confidence
    tr.weights = {k: 1.0 for k in keys[:4]}
    assert wide < narrow < tr.confidence < 1.0
