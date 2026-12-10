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


# ------------------------------------------------------------ sizing

def _raise_spot(seed: int = 0, villain: str = "lag"):
    """A postflop spot where hero has room to raise to more than one size."""
    for seed in range(seed, seed + 200):
        got = _spot(seed, villain=villain)
        if not got:
            continue
        h, bots, tr, a = got
        b = h.raise_bounds(h.players[0])
        if b and b[2] - b[1] > 4:
            return h, bots, tr, b
    pytest.fail("no spot with a range of raise sizes")


def test_an_off_menu_size_is_scored_not_waved_through():
    """Picking a size nobody valued used to grade as optimal by fallback."""
    from game.decisions import size_menu
    from game.state import Action
    h, bots, tr, (kind, lo, hi) = _raise_spot()
    menu = size_menu(h, h.players[0])
    odd = next(x for x in range(lo + 1, hi) if x not in menu)
    sc = score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1],
               chosen=Action(kind, odd))
    assert sc.taken.action == f"{kind.value} to {odd}"
    assert sc.ev_gap == pytest.approx(sc.best.ev - sc.taken.ev)


def test_an_unscored_choice_is_an_error():
    opts = [Option("fold", 0.0), Option("call", 1.0)]
    with pytest.raises(LookupError):
        Scored(opts, "raise to 37", 0.5).taken


def test_the_menu_spans_min_to_all_in_inside_the_bounds():
    from game.decisions import size_menu
    h, _, _, (_, lo, hi) = _raise_spot()
    menu = size_menu(h, h.players[0])
    assert menu[0] == lo and menu[-1] == hi
    assert menu == sorted(set(menu))
    assert len(menu) > 2, "no pot-fraction sizes fell inside the bounds"


def test_raise_response_restores_the_state():
    """The response sweep puts hero's chips in the pot; it must take them out."""
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    before = (h.pot, h.current_bet, h.min_raise, hero.committed, hero.total,
              hero.stack, list(villain.hole), villain.acted)
    score(h, 0, tr.to_range(), villain_seat=1, villain_bot=bots[1])
    after = (h.pot, h.current_bet, h.min_raise, hero.committed, hero.total,
             hero.stack, list(villain.hole), villain.acted)
    assert after == before


def test_villain_sees_heros_raise_in_the_pot():
    """The price villain faces must count hero's raise as part of the pot.

    Leaving it out makes every call look worse value than it is, so villain
    folds more on paper than they would at the table.
    """
    from game.decisions import _response
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    seen = {}
    real = bots[1].action_probabilities

    def spy(hand, p, table=None):
        seen["pot"], seen["bet"] = hand.pot, hand.current_bet
        return real(hand, p, table=table)

    bots[1].action_probabilities = spy
    pot_before = h.pot
    _response(h, hero, villain, bots[1], hi, tr.to_range())
    assert seen["bet"] == hi
    assert seen["pot"] == pot_before + (hi - hero.committed)


def test_a_raise_villain_cannot_match_only_risks_what_they_can_call():
    """Shoving 400 into someone with 50 behind risks 50, not 400."""
    h, bots, tr, (kind, lo, hi) = _raise_spot()
    hero, villain = h.players
    villain.stack = 5                      # short: can match very little
    sc = score(h, 0, tr.to_range(), villain_seat=1)   # no policy: no fold equity
    shove = next(o for o in sc.options if o.action == f"{kind.value} to {hi}")
    matched = villain.committed + villain.stack
    risk = matched - hero.committed
    final = h.pot + risk + (matched - villain.committed)
    assert shove.ev == pytest.approx(sc.equity * final - risk)


# ------------------------------------------------- re-raises

def test_response_shares_cover_the_whole_range():
    """Fold, call and every re-raise size together account for all of villain."""
    from game.decisions import _response
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    for to in (lo, (lo + hi) // 2):
        r = _response(h, hero, villain, bots[1], to, tr.to_range())
        assert r.fold + r.call + r.reraise == pytest.approx(1.0, abs=1e-9)
        assert all(amt > to for amt in r.reraises)


def test_a_shove_cannot_be_reraised():
    """All-in leaves villain nothing to raise with: call or fold only."""
    from game.decisions import _response
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    hero_all_in = hero.committed + hero.stack
    if hi < hero_all_in:
        pytest.skip("hero's max is capped below all-in here")
    r = _response(h, hero, villain, bots[1], hi, tr.to_range())
    assert r.reraise == 0.0


def test_facing_a_reraise_is_never_worse_than_folding_to_it():
    """Hero picks the better of fold and call, so a re-raise costs at most the raise."""
    from game.decisions import _vs_reraise
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    for amt in (lo * 2, hi):
        v = _vs_reraise(h, hero, villain, lo, amt, tr.to_range())
        assert v >= -(lo - hero.committed) - 1e-9


def test_a_reraise_from_hands_that_crush_you_is_folded_to():
    """Re-raised by only the hands that beat you, the right answer is to fold.

    So the value of facing that re-raise is exactly the raise lost, never a
    hopeful call. (Re-raises can also raise a raise's value: a range that
    re-raises as a bluff pays off a strong hand. That is why the scorer keeps
    both answers rather than assuming one.)
    """
    from game.decisions import _vs_reraise
    from game.strength import effective_strength
    h, bots, tr, (_, lo, hi) = _raise_spot()
    hero, villain = h.players
    mine = effective_strength(hero.hole, h.board)
    nuts = {c: w for c, w in tr.to_range().weighted_combos()
            if effective_strength(list(c), h.board) > max(mine, 0.97)}
    if not nuts:
        pytest.skip("nothing in their range beats hero here")
    v = _vs_reraise(h, hero, villain, lo, hi, Range(nuts))
    assert v == pytest.approx(-(lo - hero.committed))


def test_villain_can_reraise_after_checking():
    """A full raise reopens the action for a player who already checked.

    The scorer left villain's acted flag set, so the rules offered villain
    only fold or call and every bot's raise weight fell through to calling.
    """
    from game.decisions import _response
    for seed in range(0, 400, 7):
        h, bots, tr, (_, lo, hi) = _raise_spot(seed=seed, villain="maniac")
        hero, villain = h.players
        if villain.acted:
            r = _response(h, hero, villain, bots[1], lo, tr.to_range())
            assert r.reraise > 0, "a maniac never re-raises after checking"
            return
    pytest.skip("no spot where villain had already acted")
