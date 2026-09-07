"""Decision scoring and the decision log.

The property worth guarding here is that a raise's `equity_when_called` is not
allowed to be as good as its equity against the whole range. Villain only
continues with the top of their range, so hero's equity against the callers
must be *worse*. If that ever inverts, the fold-equity machinery has stopped
distinguishing the range that continues from the range that folds, and every
raise EV in the app becomes optimistic.
"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from engine.metrics import ev_call
from engine.ranges import Range
from game.bots import RuleBot
from game.decisions import DecisionLog, Option, Scored, features_of, score
from game.personas import ARCHETYPES
from game.range_inference import RangeTracker
from game.state import Hand, Player


def _spot(seed, hero="station", villain="lag", stack=400):
    """Play until hero faces a postflop decision. Returns everything needed."""
    rng = random.Random(seed)
    bots = [RuleBot(ARCHETYPES[hero], random.Random(seed + 1)),
            RuleBot(ARCHETYPES[villain], random.Random(seed + 2))]
    players = [Player("hero", stack), Player("villain", stack)]
    h = Hand(players, button=0, rng=rng)
    tr = RangeTracker.uniform(dead=players[0].hole)
    while not h.finished:
        seat = h.to_act
        a = bots[seat].act(h, h.players[seat])
        if seat == 0 and h.board:
            return h, bots, tr, a
        if seat == 1:
            tr.observe(h, 1, a, bots[1])
        h.act(a)
        if h.board:
            tr.remove(h.board)
    return None


def _any_spot(start=0, limit=200, **kw):
    for seed in range(start, limit):
        got = _spot(seed, **kw)
        if got:
            return got
    pytest.fail("no postflop hero decision found")


# ------------------------------------------------------------ scoring

def test_folding_is_always_worth_nothing():
    h, bots, tr, a = _any_spot()
    sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1], chosen=a)
    for o in sc.options:
        if o.action == "fold":
            assert o.ev == 0.0


def test_call_ev_matches_the_closed_form():
    """Search for a spot where hero is actually facing a bet, rather than
    skipping the check on the deals where they are not."""
    for seed in range(200):
        got = _spot(seed)
        if not got:
            continue
        h, bots, tr, a = got
        to_call = h.current_bet - h.players[0].committed
        if to_call <= 0:
            continue
        sc = score(h, 0, tr.to_range(), villain_seat=1,
                   villain_bot=bots[1], chosen=a)
        call = next(o for o in sc.options if o.action == "call")
        assert call.ev == pytest.approx(ev_call(sc.equity, h.pot, to_call))
        return
    pytest.fail("no spot found where hero faced a bet")


def test_ev_gap_is_never_negative_and_zero_for_the_best_action():
    h, bots, tr, _ = _any_spot()
    rng = tr.to_range()
    sc = score(h, 0, rng, villain_seat=1, villain_bot=bots[1])
    best = max(sc.options, key=lambda o: o.ev)
    scored_best = Scored(sc.options, best.action, sc.equity)
    assert scored_best.ev_gap == 0.0
    for o in sc.options:
        assert Scored(sc.options, o.action, sc.equity).ev_gap >= 0.0


def test_the_calling_range_is_stronger_than_the_whole_range():
    """A raise gets called by the top of villain's range, not all of it.

    Checked over several spots because a single hand can be an edge case where
    villain continues with everything.
    """
    seen = 0
    for seed in range(120):
        got = _spot(seed)
        if not got:
            continue
        h, bots, tr, _ = got
        sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1])
        raises = [o for o in sc.options
                  if o.equity_when_called is not None and o.fold_equity]
        for o in raises:
            if o.fold_equity > 0.25:      # villain is genuinely folding some
                assert o.equity_when_called <= sc.equity + 1e-9, (
                    f"seed {seed} {o.action}: equity vs callers "
                    f"{o.equity_when_called:.3f} exceeds equity vs range "
                    f"{sc.equity:.3f}")
                seen += 1
        if seen >= 20:
            return
    assert seen >= 20, f"only {seen} raise options had real fold equity"


def test_fold_equity_is_a_probability():
    h, bots, tr, _ = _any_spot()
    sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1])
    for o in sc.options:
        if o.fold_equity is not None:
            assert 0.0 <= o.fold_equity <= 1.0


def test_bigger_bets_fold_out_more():
    """Fold equity must rise with bet size, or the price is being ignored.

    This is what an earlier bot missed: its call weight barely moved with
    price, so it called a hundred-times-pot overbet a third of the time.
    """
    for seed in range(120):
        got = _spot(seed)
        if not got:
            continue
        h, bots, tr, _ = got
        sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1])
        raises = sorted(
            [o for o in sc.options if o.fold_equity is not None],
            key=lambda o: float(o.action.rsplit(" ", 1)[1]))
        if len(raises) >= 2 and raises[-1].action != raises[0].action:
            assert raises[-1].fold_equity >= raises[0].fold_equity, (
                f"seed {seed}: {raises[0].action} folds "
                f"{raises[0].fold_equity:.0%} but {raises[-1].action} only "
                f"{raises[-1].fold_equity:.0%}")
            return
    pytest.fail("no spot offered two different raise sizes")


def test_scoring_without_a_villain_policy_is_pessimistic():
    """With no policy to ask, assume no fold equity rather than guessing."""
    h, _, tr, _ = _any_spot()
    sc = score(h, 0, tr.to_range())
    for o in sc.options:
        if o.fold_equity is not None:
            assert o.fold_equity == 0.0


def test_verdict_thresholds():
    opts = [Option("fold", 0.0), Option("call", 10.0)]
    assert Scored(opts, "call", 0.5).verdict == "optimal"
    assert Scored([Option("a", 0.0), Option("b", 1.0)], "a", 0.5).verdict == "close"
    assert Scored(opts, "fold", 0.5).verdict == "mistake"


# ------------------------------------------------------------ the log

def test_features_are_present_and_finite():
    h, bots, tr, _ = _any_spot()
    f = features_of(h, 0, 0.5, tr.confidence)
    assert f, "no features produced"
    for k, v in f.items():
        assert isinstance(v, float), f"{k} is not a float"
        assert v == v and abs(v) != float("inf"), f"{k} is not finite: {v}"


def test_features_never_leak_the_result():
    """Every feature must be knowable at decision time.

    A leak detector trained on the outcome would score beautifully and teach
    nothing, so the guard is that the vector never gains a field naming one.
    """
    h, bots, tr, _ = _any_spot()
    f = features_of(h, 0, 0.5, tr.confidence)
    banned = {"won", "result", "showdown", "payout", "villain_hole", "winner"}
    assert not (set(f) & banned)


def test_log_accumulates_and_ranks_losses():
    log = DecisionLog()
    h, bots, tr, a = _any_spot()
    rng = tr.to_range()
    for i in range(3):
        sc = score(h, 0, rng, villain_seat=1, villain_bot=bots[1], chosen=a)
        log.add(i, h, 0, sc, tr.confidence)
    assert len(log.records) == 3
    assert log.total_lost >= 0.0
    assert sum(log.by_verdict().values()) == 3
    assert len(log.worst(2)) == 2
    assert log.worst(3)[0].ev_gap >= log.worst(3)[-1].ev_gap


def test_leaks_group_by_a_feature():
    log = DecisionLog()
    h, bots, tr, a = _any_spot()
    sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1], chosen=a)
    log.add(0, h, 0, sc, tr.confidence)
    by_street = log.leaks_by("street")
    assert by_street
    assert all(v >= 0.0 for v in by_street.values())
