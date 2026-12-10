"""Persona and bot-policy tests.

The calibration test is the important one here. A bot whose hands look
reasonable but whose measured VPIP is double its configured value would poison
every downstream model trained against it, and nothing else in the suite would
notice.
"""
import sys, os, random, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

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
            legal = set(h.legal_actions(me))
            assert probs, "bot produced no policy"
            assert set(probs) <= legal
            assert sum(probs.values()) == pytest.approx(1.0)
            h.act(bot.act(h, me))


def test_a_nit_folds_more_than_a_maniac():
    rng = random.Random(11)
    ps = [ARCHETYPES["nit"], ARCHETYPES["maniac"]]
    s = make_session(rng, ps).run(600)
    assert s.stats[0].vpip < s.stats[1].vpip / 2


@pytest.mark.parametrize("archetype", ["nit", "tag", "lag", "station", "maniac"])
def test_measured_vpip_tracks_the_configured_value(archetype):
    """Configured behaviour must show up in observed behaviour.

    This is the property that makes the personas usable as ground truth for
    opponent modelling later. Tolerance is wide enough for 1500 hands of noise
    and narrow enough to catch the systematic inflation an earlier hard
    threshold produced (a 16% nit measured at 32%).
    """
    # crc32, not hash(): str hashes are randomised per process, which made
    # this test draw different hands every run and fail now and then
    rng = random.Random(zlib.crc32(archetype.encode()))
    ps = [ARCHETYPES[archetype]] + [ARCHETYPES["tag"]] * 2
    s = make_session(rng, ps).run(1500)
    want = ARCHETYPES[archetype].vpip
    got = s.stats[0].standard_entry_rate
    assert s.stats[0].std_chances > 300, "too few standard-price spots to measure"
    assert abs(got - want) < 0.07, f"{archetype}: configured {want:.0%}, entered {got:.0%}"
    # bigger raises can only tighten play, never loosen it
    assert s.stats[0].entry_rate <= got + 0.02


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
