"""State machine tests, weighted towards the parts that fail silently.

Side pots and min-raise rules get the most attention here because a bug in
either produces a plausible-looking hand that is quietly wrong about money.
"""
import sys, os, random
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from game.state import (Action, ActionType, Hand, InvalidAction, Player,
                        Street, build_pots)


def seats(*stacks) -> list[Player]:
    return [Player(chr(65 + i), s) for i, s in enumerate(stacks)]


def fold(h): h.act(Action(ActionType.FOLD))
def check(h): h.act(Action(ActionType.CHECK))
def call(h): h.act(next(a for a in h.legal_actions()
                        if a.type is ActionType.CALL))
def raise_to(h, n):
    kind = ActionType.RAISE if h.current_bet > 0 else ActionType.BET
    h.act(Action(kind, n))
def shove(h):
    p = h.actor()
    raise_to(h, p.committed + p.stack)


# ------------------------------------------------------------ blinds

def test_blinds_three_handed():
    h = Hand(seats(100, 100, 100), button=0)
    assert h.players[1].total == 1      # small blind
    assert h.players[2].total == 2      # big blind
    assert h.pot == 3
    assert h.actor().name == "A"        # button acts first three-handed


def test_blinds_heads_up_button_posts_small_and_acts_first():
    h = Hand(seats(100, 100), button=0)
    assert h.players[0].total == 1
    assert h.players[1].total == 2
    assert h.actor().name == "A"


# ------------------------------------------------------------ side pots

def test_side_pots_layer_by_contribution():
    a, b, c = seats(100, 50, 100)
    a.total, b.total, c.total = 100, 50, 100
    pots = build_pots([a, b, c])
    assert [(p.amount, sorted(x.name for x in p.eligible)) for p in pots] == [
        (150, ["A", "B", "C"]),      # everyone matched 50
        (100, ["A", "C"]),           # the 50 above that, two players
    ]


def test_folded_players_chips_stay_but_they_cannot_win():
    a, b, c = seats(100, 100, 100)
    a.total, b.total, c.total = 30, 30, 30
    b.folded = True
    pots = build_pots([a, b, c])
    assert pots[0].amount == 90
    assert sorted(p.name for p in pots[0].eligible) == ["A", "C"]


def test_short_stack_cannot_win_the_side_pot():
    """B is all-in for less and loses the side pot even holding the nuts."""
    h = Hand(seats(200, 50, 200), button=0, rng=random.Random(7))
    a, b, c = h.players
    shove(h)                 # A jams for 200
    call(h)                  # B can only call all-in for its 50
    call(h)                  # C calls the full 200
    assert h.finished
    assert sum(p.stack for p in h.players) == 450
    # B can win at most 3x50; anything above that is A vs C only
    assert b.stack in (0, 150)


# ------------------------------------------------------------ raise rules

def test_raise_below_the_minimum_is_rejected():
    h = Hand(seats(100, 100, 100), button=0)
    with pytest.raises(InvalidAction):
        raise_to(h, 3)          # bb is 2, so the minimum raise is to 4


def test_all_in_short_of_a_full_raise_does_not_reopen_betting():
    """A raises to 20, B jams for 25 (a 5 increment, under the 18 minimum),
    C calls. A may only call -- the short jam did not reopen the action."""
    h = Hand(seats(200, 25, 200), button=2)
    # preflop order three-handed with button=2: seat 0 is SB, 1 is BB, 2 acts first
    raise_to(h, 20)             # C, the button
    call(h)                     # A completes
    shove(h)                    # B jams to 25, an increment of only 5
    assert h.min_raise == 18    # unchanged by the short all-in
    kinds = {a.type for a in h.legal_actions()}
    assert ActionType.RAISE not in kinds
    assert kinds == {ActionType.FOLD, ActionType.CALL}


def test_a_full_raise_reopens_betting():
    h = Hand(seats(200, 200, 200), button=2)
    raise_to(h, 20)
    call(h)
    raise_to(h, 60)             # a full re-raise
    assert ActionType.RAISE in {a.type for a in h.legal_actions()}


def test_cannot_check_facing_a_bet():
    h = Hand(seats(100, 100, 100), button=0)
    with pytest.raises(InvalidAction):
        check(h)


# ------------------------------------------------------------ payouts

def test_uncalled_bet_is_returned():
    h = Hand(seats(100, 100), button=0, rng=random.Random(1))
    raise_to(h, 40)             # A makes it 40
    fold(h)                     # B folds
    assert h.finished
    # A risked 40 but only 2 was ever matched, so A wins 2 and gets 38 back
    assert h.players[0].stack == 102
    assert h.players[1].stack == 98


def test_everyone_folds_to_the_big_blind():
    h = Hand(seats(100, 100, 100), button=0, rng=random.Random(2))
    fold(h); fold(h)
    assert h.finished
    assert h.players[2].stack == 101     # bb wins the small blind


# ------------------------------------------------------------ invariants

@pytest.mark.parametrize("n", [2, 3, 6])
def test_chips_are_conserved_over_many_random_hands(n):
    """The invariant that catches almost every state-machine bug."""
    rng = random.Random(4242)
    for i in range(300):
        stacks = [rng.choice([13, 40, 100, 250]) for _ in range(n)]
        players = seats(*stacks)
        start = sum(stacks)
        h = Hand(players, button=i % n, rng=rng)
        guard = 0
        while not h.finished:
            acts = h.legal_actions()
            assert acts, "a live hand offered no legal action"
            h.act(rng.choice(acts))
            guard += 1
            assert guard < 400, "betting did not terminate"
        assert sum(p.stack for p in h.players) == start
        assert all(p.stack >= 0 for p in h.players)


def test_board_is_always_complete_at_a_contested_showdown():
    rng = random.Random(99)
    for i in range(200):
        h = Hand(seats(100, 100, 100), button=i % 3, rng=rng)
        while not h.finished:
            h.act(rng.choice(h.legal_actions()))
        if len(h.in_hand) > 1:
            assert len(h.board) == 5
        assert len(set(map(str, h.board))) == len(h.board)


def test_hole_cards_and_board_never_collide():
    rng = random.Random(5)
    for i in range(200):
        h = Hand(seats(100, 100, 100), button=i % 3, rng=rng)
        while not h.finished:
            h.act(rng.choice(h.legal_actions()))
        dealt = [str(c) for p in h.players for c in p.hole] + \
                [str(c) for c in h.board]
        assert len(dealt) == len(set(dealt))
