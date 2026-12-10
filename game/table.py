"""Running many hands and measuring what actually happened.

The point of the tracked statistics is verification, not decoration: a persona
that claims 62% VPIP should be observed entering about 62% of the hands where
entering cost it something. If the configured parameters and the measured
behaviour disagree, the bot policy is broken regardless of how reasonable its
hands look.

Note the distinction between `vpip` and `entry_rate` on Stats -- the first is
the standard tracker statistic, the second is the one that is comparable to
the persona parameter. See `entry_rate` for why they differ.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .bots import STANDARD_PRICE, RuleBot
from .personas import Persona
from .state import Action, ActionType, Hand, Player, Street


@dataclass
class Stats:
    """Standard poker tracking statistics, measured from observed actions."""

    name: str
    persona: str = ""
    hands: int = 0
    vpip_hands: int = 0          # voluntarily put money in preflop
    vpip_chances: int = 0        # hands where entering actually cost something
    std_hands: int = 0           # entered, when the first decision was at a standard price
    std_chances: int = 0         # first decisions that cost something, at a standard price
    pfr_hands: int = 0           # raised preflop
    postflop_bets: int = 0
    postflop_calls: int = 0
    folds: int = 0
    showdowns: int = 0
    net: int = 0

    @property
    def vpip(self) -> float:
        """The standard tracker statistic: share of all hands entered."""
        return self.vpip_hands / self.hands if self.hands else 0.0

    @property
    def entry_rate(self) -> float:
        """Share of hands entered, counting only hands where entering cost money.

        Standard VPIP excludes checking the big blind for free, which puts a
        structural ceiling on it: a loose player three-handed is in the big
        blind a third of the time and checks its option rather than raising
        marginal hands, so measured VPIP lands below the configured value
        through no fault of the policy. This normalises that away and is the
        number that should track the persona parameter.
        """
        return self.vpip_hands / self.vpip_chances if self.vpip_chances else 0.0

    @property
    def standard_entry_rate(self) -> float:
        """Entry rate counting only spots at or below the standard price.

        The persona's `vpip` is calibrated at the standard price. Facing a
        bigger raise or a shove the bots tighten up, as they should, so the
        overall `entry_rate` sits below the parameter by an amount that depends
        on how hard the table raises. This is the number that should match it.
        """
        return self.std_hands / self.std_chances if self.std_chances else 0.0

    @property
    def pfr(self) -> float:
        return self.pfr_hands / self.hands if self.hands else 0.0

    @property
    def aggression(self) -> float:
        """Bets and raises per call, postflop. The classic AF."""
        return self.postflop_bets / max(1, self.postflop_calls)

    def bb100(self, big_blind: int) -> float:
        if not self.hands:
            return 0.0
        return (self.net / big_blind) / self.hands * 100



def tally(st: Stats, hand: Hand, seat: int, me: Player, action: Action,
          seen_preflop: set[int], raised_preflop: set[int]) -> None:
    """Count one action into a seat's stats. Call before `hand.act(action)`.

    Shared by the simulator below and the live table in api/game.py, so a
    persona's numbers mean the same thing in both. `seen_preflop` and
    `raised_preflop` are per-hand sets owned by the caller.
    """
    if hand.street is Street.PREFLOP:
        entered = action.type in (ActionType.CALL, ActionType.BET,
                                  ActionType.RAISE)
        if seat not in seen_preflop:
            # first preflop decision: did entering cost anything?
            owed = hand.current_bet - me.committed
            if owed > 0:
                st.vpip_chances += 1
                if owed / (hand.pot + owed) <= STANDARD_PRICE + 1e-9:
                    st.std_chances += 1
                    st.std_hands += entered
            if entered:
                st.vpip_hands += 1
            seen_preflop.add(seat)
        if action.type is ActionType.RAISE and seat not in raised_preflop:
            st.pfr_hands += 1
            raised_preflop.add(seat)
    else:
        if action.type in (ActionType.BET, ActionType.RAISE):
            st.postflop_bets += 1
        elif action.type is ActionType.CALL:
            st.postflop_calls += 1
    if action.type is ActionType.FOLD:
        st.folds += 1

@dataclass
class Session:
    """A cash-game session: stacks reset each hand, so stats are comparable."""

    bots: list[RuleBot]
    starting_stack: int = 200
    small_blind: int = 1
    big_blind: int = 2
    rng: random.Random = field(default_factory=random.Random)
    stats: list[Stats] = field(default_factory=list)
    hands_played: int = 0

    def __post_init__(self) -> None:
        if not self.stats:
            self.stats = [Stats(f"P{i}", b.persona.name)
                          for i, b in enumerate(self.bots)]

    def play_hand(self, button: int) -> Hand:
        players = [Player(s.name, self.starting_stack) for s in self.stats]
        hand = Hand(players, button=button, small_blind=self.small_blind,
                    big_blind=self.big_blind, rng=self.rng)

        seen_preflop: set[int] = set()
        raised_preflop: set[int] = set()
        guard = 0
        while not hand.finished:
            seat = hand.to_act
            me = hand.players[seat]
            action = self.bots[seat].act(hand, me)

            tally(self.stats[seat], hand, seat, me, action,
                  seen_preflop, raised_preflop)

            hand.act(action)
            guard += 1
            if guard > 500:
                raise RuntimeError("betting failed to terminate")

        if len(hand.in_hand) > 1:
            for p in hand.in_hand:
                self.stats[hand.players.index(p)].showdowns += 1

        for i, p in enumerate(hand.players):
            self.stats[i].hands += 1
            delta = p.stack - self.starting_stack
            self.stats[i].net += delta
            self.bots[i].observe_result(delta > 0, hand.pot, self.starting_stack)

        self.hands_played += 1
        return hand

    def run(self, hands: int) -> "Session":
        for i in range(hands):
            self.play_hand(button=i % len(self.bots))
        return self

    def report(self) -> str:
        head = (f"{'seat':<6}{'persona':<10}{'VPIP':>7}{'entry':>7}{'(cfg)':>7}"
                f"{'PFR':>7}{'(cfg)':>7}{'AF':>6}{'bb/100':>9}")
        lines = [head, "-" * len(head)]
        for st, bot in zip(self.stats, self.bots):
            p = bot.persona
            lines.append(
                f"{st.name:<6}{st.persona:<10}"
                f"{st.vpip:>6.0%}{st.entry_rate:>7.0%}{p.vpip:>7.0%}"
                f"{st.pfr:>7.0%}{p.pfr:>7.0%}"
                f"{st.aggression:>6.2f}{st.bb100(self.big_blind):>9.1f}")
        return "\n".join(lines)


def make_session(rng: random.Random, personas: list[Persona], **kw) -> Session:
    bots = [RuleBot(p, random.Random(rng.randrange(1 << 30))) for p in personas]
    return Session(bots=bots, rng=rng, **kw)
