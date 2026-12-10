"""Persona and bot-policy tests.

The calibration test is the important one here. A bot whose hands look
reasonable but whose measured VPIP is double its configured value would poison
every downstream model trained against it, and nothing else in the suite would
notice.
"""
import sys, os, random, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from game.state import Action, ActionType, Hand, Player

from game import personas
from game.bots import RuleBot, _soft
from game.personas import ARCHETYPES, Persona, sample
from game.state import ActionType, Hand, Player
from game.strength import (draw_value, effective_strength, hand_class,
                           preflop_percentile, showdown_strength)
from game.table import make_session
from engine.cards import cards


# ------------------------------------------------------------ personas

def test_sampled_personas_stay_in_range():
    rng = random.Random(1)
    for _ in range(200):
        p = sample(rng)
        for name, v in zip(Persona.parameter_names(), p.vector()):
            assert 0.0 <= v <= 1.0, f"{name} out of range: {v}"


def test_sampling_varies_within_an_archetype():
    """Two maniacs must not be identical, or the space is really four points."""
    rng = random.Random(2)
    draws = [sample(rng, "maniac").vpip for _ in range(30)]
    assert len(set(draws)) > 25


def test_archetypes_are_ordered_by_looseness():
    order = ["nit", "tag", "lag", "station", "maniac"]
    vpips = [ARCHETYPES[a].vpip for a in order]
    assert vpips == sorted(vpips)


def test_tilt_loosens_a_player():
    calm = ARCHETYPES["tag"]
    steamed = calm.tilted(1.0)
    assert steamed.vpip > calm.vpip
    assert steamed.aggression > calm.aggression
    assert steamed.fold_to_cbet < calm.fold_to_cbet


def test_soft_threshold_is_symmetric():
    """Symmetry is what keeps the measured frequency on target."""
    assert _soft(0.5, 0.5) == pytest.approx(0.5)
    for d in (0.02, 0.05, 0.2):
        assert _soft(0.5 + d, 0.5) + _soft(0.5 - d, 0.5) == pytest.approx(1.0)


# ------------------------------------------------------------ strength

def test_hand_class_naming():
    assert hand_class(cards("As Ah")) == "AA"
    assert hand_class(cards("As Ks")) == "AKs"
    assert hand_class(cards("Kd As")) == "AKo"


def test_preflop_percentile_orders_the_obvious_cases():
    assert preflop_percentile(cards("As Ah")) == 1.0
    assert preflop_percentile(cards("As Ks")) > preflop_percentile(cards("As Kd"))
    assert preflop_percentile(cards("7s 2d")) < 0.15


def test_showdown_strength_is_a_fraction_and_ranks_correctly():
    board = cards("Qh 7s 2c")
    nuts = showdown_strength(cards("Qs Qd"), board)      # top set
    weak = showdown_strength(cards("3d 4h"), board)      # nothing
    assert 0.0 <= weak < nuts <= 1.0
    assert nuts > 0.95


def test_draws_are_detected():
    assert draw_value(cards("As Ks"), cards("7s 2s 9h")) > 0.4   # nut flush draw
    assert draw_value(cards("Jh Th"), cards("9c 8d 2s")) > 0.4   # open-ended
    assert draw_value(cards("Ah Kd"), cards("7c 2d 9s")) == 0.0  # nothing


def test_effective_strength_lifts_a_draw_above_its_made_hand():
    hole, board = cards("As Ks"), cards("7s 2s 9h")
    assert effective_strength(hole, board) > showdown_strength(hole, board)


# ------------------------------------------------------------ policy

def _bot(archetype: str, seed: int = 0) -> RuleBot:
    return RuleBot(ARCHETYPES[archetype], random.Random(seed))


def test_policy_is_a_distribution_over_legal_actions_only():
    rng = random.Random(3)
    bot = _bot("tag")
    for i in range(100):
        h = Hand([Player("A", 200), Player("B", 200), Player("C", 200)],
                 button=i % 3, rng=rng)
        while not h.finished:
            me = h.actor()
            probs = bot.action_probabilities(h, me)
            # any size within the raise bounds is legal, not just the two
            # sizes legal_actions lists
            assert probs, "bot produced no policy"
            assert all(h.is_legal(a, me) for a in probs), probs
            assert sum(probs.values()) == pytest.approx(1.0)
            h.act(bot.act(h, me))


def test_a_nit_folds_more_than_a_maniac():
    rng = random.Random(11)
    ps = [ARCHETYPES["nit"], ARCHETYPES["maniac"]]
    s = make_session(rng, ps).run(600)
    # Heads-up both play wider than their six-handed VPIP (12% and 62%), the
    # nit most of all relative to it, so the gap is asserted rather than the
    # old "less than half" ratio, which only held while ranges ignored
    # table size.
    assert s.stats[0].vpip < s.stats[1].vpip - 0.20


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_measured_vpip_tracks_the_configured_value(archetype):
    """Configured behaviour must show up in observed behaviour.

    Persona VPIP is a six-handed number, so it is measured six-handed, as the
    share of all hands entered -- the tracker statistic. Short-handed and
    heads-up the same persona plays wider (see the test below).
    """
    # crc32, not hash(): str hashes are randomised per process, which made
    # this test draw different hands every run and fail now and then
    rng = random.Random(zlib.crc32(archetype.encode()))
    ps = [ARCHETYPES[archetype]] + [ARCHETYPES["tag"]] * 5
    s = make_session(rng, ps).run(1500)
    want = ARCHETYPES[archetype].vpip
    got = s.stats[0].vpip
    assert abs(got - want) < 0.05, f"{archetype}: configured {want:.0%}, played {got:.0%}"


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_fewer_opponents_widen_the_range(archetype):
    """Heads-up a player must defend far wider than at a full table.

    Using six-handed thresholds heads-up made every persona but the maniac
    fold more than half its big blinds to a min-raise, so raising any two
    cards was profitable against them.
    """
    bot = RuleBot(ARCHETYPES[archetype], random.Random(1))
    rng = random.Random(3)
    folds = 0
    for _ in range(1500):
        h = Hand([Player("A", 200), Player("B", 200)], button=0, rng=rng)
        h.act(Action(ActionType.RAISE, 4))
        folds += bot.act(h, h.players[1]).type is ActionType.FOLD
    rate = folds / 1500
    # far wider than the same persona six-handed, where it folds 1 - vpip
    assert rate < (1 - ARCHETYPES[archetype].vpip) - 0.10, (
        f"{archetype} folds {rate:.0%} heads-up, barely wider than six-handed")
    # a min-raise risks 3 to win 3: folding over half lets any two cards
    # profit. A nit is allowed to be that exploitable; the tag sits on the line.
    if archetype in ("lag", "station", "maniac"):
        assert rate < 0.5, f"{archetype} folds {rate:.0%} to a min-raise heads-up"


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_flop_folds_to_a_bet_are_realistic(archetype):
    """After calling preflop and checking the flop, a half-pot bet gets folds.

    The bots used to compare their hand against a random hand rather than the
    bettor's range and folded only 3-8% here; real players fold ~40-50%.
    """
    bot = RuleBot(ARCHETYPES[archetype], random.Random(5))
    rng = random.Random(6)
    folds = n = 0
    while n < 1500:
        h = Hand([Player("A", 200), Player("B", 200)], button=0, rng=rng)
        h.act(Action(ActionType.RAISE, 5))
        a = bot.act(h, h.players[1])
        if a.type is not ActionType.CALL:
            continue
        h.act(a)
        a = bot.act(h, h.players[1])
        if a.type is not ActionType.CHECK:
            continue
        h.act(a)
        h.act(Action(ActionType.BET, h.pot // 2))
        folds += bot.act(h, h.players[1]).type is ActionType.FOLD
        n += 1
    rate = folds / n
    # ordered by persona: a station folds least, a nit most
    lo, hi = {"nit": (0.40, 0.75), "tag": (0.30, 0.60), "lag": (0.25, 0.55),
              "station": (0.10, 0.40), "maniac": (0.15, 0.50)}[archetype]
    assert lo <= rate <= hi, f"{archetype} folds {rate:.0%} to a half-pot flop bet"


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_preflop_folds_rise_with_the_raise_size(archetype):
    """Facing a bigger preflop raise, every persona folds at least as often.

    The bots used to read only hand strength preflop, so a min-raise and a
    shove drew the same response -- and quiz mode, which asks the bots how
    they would answer each size, scored every preflop size on the same fold
    equity.
    """
    from game.state import Action, ActionType
    bot = RuleBot(ARCHETYPES[archetype], random.Random(1))
    for hole in ("Ah Ad", "Kh Qh", "7c 7d", "Ts 9s", "Ah 5c", "Qd 6s", "7h 2c"):
        prev = -1.0
        for to in (4, 6, 9, 14, 25, 60, 200):
            h = Hand([Player("A", 200), Player("B", 200)], button=0,
                     rng=random.Random(2))
            h.act(Action(ActionType.RAISE, to))         # button raises
            me = h.players[1]
            me.hole = cards(hole)
            probs = bot.action_probabilities(h, me)
            fold = sum(v for a, v in probs.items() if a.type is ActionType.FOLD)
            assert fold >= prev - 1e-9, (
                f"{archetype} {hole}: folds {fold:.0%} to a raise to {to}, "
                f"less than {prev:.0%} to a smaller one")
            prev = fold


def test_aces_never_fold_to_a_shove():
    from game.state import Action, ActionType
    for archetype in ARCHETYPES:
        bot = RuleBot(ARCHETYPES[archetype], random.Random(1))
        h = Hand([Player("A", 200), Player("B", 200)], button=0, rng=random.Random(2))
        h.act(Action(ActionType.RAISE, 200))
        me = h.players[1]
        me.hole = cards("Ah Ad")
        probs = bot.action_probabilities(h, me)
        fold = sum(v for a, v in probs.items() if a.type is ActionType.FOLD)
        assert fold < 0.01, f"{archetype} folds aces to a shove {fold:.0%} of the time"


def test_preflop_all_ins_are_rare():
    """Five-handed at 100bb, preflop all-ins are a few percent of hands.

    With only min-raise and all-in to choose from, and the same hands raising
    at every level, 63% of hands at this table saw a preflop all-in.
    """
    names = ["tag", "nit", "lag", "station", "maniac"]
    rng = random.Random(1)
    bots = [RuleBot(ARCHETYPES[n], random.Random(10 + i)) for i, n in enumerate(names)]
    allins = 0
    n = 800
    for k in range(n):
        h = Hand([Player(f"{x}{i}", 200) for i, x in enumerate(names)],
                 button=k % 5, rng=rng)
        while not h.finished and not h.board:
            s = h.to_act
            a = bots[s].act(h, h.players[s])
            if (a.type in (ActionType.RAISE, ActionType.BET)
                    and a.amount >= h.players[s].committed + h.players[s].stack):
                allins += 1
                h.act(a)
                break
            h.act(a)
    assert allins / n < 0.10, f"{allins / n:.0%} of hands had a preflop all-in"


def test_open_is_a_real_size_not_a_min_raise():
    """First in, a bot raises to 2.5bb plus half a blind per extra player."""
    from game.bots import raise_menu
    h = Hand([Player("A", 200), Player("B", 200), Player("C", 200)], button=0,
             rng=random.Random(4))
    me = h.actor()
    menu = raise_menu(h, me, ARCHETYPES["tag"])
    assert menu.standard is not None and menu.standard.amount == 6   # 2bb * 3.0
    assert menu.jam.amount == me.committed + me.stack


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_position_widens_the_range(archetype):
    """First in, the button plays more hands than the first seat six-handed.

    Bots used to ignore position, so a heads-up button folded as often as the
    big blind and 61% of heads-up hands ended before the flop.
    """
    def first_in(n_players, seat_of):
        bot = RuleBot(ARCHETYPES[archetype], random.Random(7))
        rng = random.Random(8)
        played = 0
        for _ in range(1500):
            h = Hand([Player(f"p{i}", 200) for i in range(n_players)], button=0, rng=rng)
            while h.to_act != seat_of(h):
                h.act(Action(ActionType.FOLD))
            played += bot.act(h, h.actor()).type is not ActionType.FOLD
        return played / 1500
    button = first_in(6, lambda h: h.button)              # folded to the button
    early = first_in(6, lambda h: (h.button + 3) % 6)     # first to act
    assert button > early + 0.05, f"{archetype}: button {button:.0%}, first seat {early:.0%}"


def test_in_position_is_the_button_heads_up():
    h = Hand([Player("A", 200), Player("B", 200)], button=0, rng=random.Random(1))
    assert h.in_position(0) and not h.in_position(1)
    assert h.bb_seat == 1


# ------------------------------------------------------------ postflop lines

def _flop_after_open(flop: str, seed: int):
    """Button raised to 5, big blind called; returns the hand on `flop`."""
    rng = random.Random(seed)
    while True:
        h = Hand([Player("btn", 200), Player("bb", 200)], button=0, rng=rng)
        fl = cards(flop)
        if any(str(c) in {str(x) for x in fl} for p in h.players for c in p.hole):
            continue
        h.act(Action(ActionType.RAISE, 5))
        h.act(Action(ActionType.CALL, 5))
        h.board[:] = fl
        return h


def test_wetness_orders_boards():
    from game.strength import wetness
    assert wetness(cards("Kc 7d 2h")) < wetness(cards("Qh 5s 2c")) < wetness(cards("Jh Th 9c"))
    assert wetness(cards("Ah Kh Qh")) == 1.0
    assert wetness(cards("Ks Kd 4c")) == 0.0


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_the_raiser_cbets_and_the_caller_rarely_leads(archetype):
    """Before, raiser and caller bet the flop equally often (9-33%)."""
    bot = RuleBot(ARCHETYPES[archetype], random.Random(1))
    cbets = leads = 0
    for i in range(400):
        h = _flop_after_open(["Kc 7d 2h", "Jh Th 9c"][i % 2], seed=i)
        leads += bot.act(h, h.players[1]).type is ActionType.BET
        h.act(Action(ActionType.CHECK))
        cbets += bot.act(h, h.players[0]).type is ActionType.BET
    assert cbets / 400 > 0.35, f"{archetype} c-bets {cbets / 400:.0%}"
    assert leads < cbets / 2, f"{archetype} leads {leads} vs c-bets {cbets}"


def test_bets_are_smaller_on_dry_boards():
    from game.bots import raise_menu
    dry = _flop_after_open("Kc 7d 2h", 1)
    wet = _flop_after_open("Jh Th 9c", 1)
    for h in (dry, wet):
        h.act(Action(ActionType.CHECK))
    d = raise_menu(dry, dry.players[0], ARCHETYPES["tag"]).standard.amount
    w = raise_menu(wet, wet.players[0], ARCHETYPES["tag"]).standard.amount
    assert d < w
