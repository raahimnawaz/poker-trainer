"""No-Limit Hold'em state machine.

Chips are integers throughout. Floating point money is how a game engine ends
up a cent short at showdown and nobody notices for a month.

The two parts that are easy to get quietly wrong, and are therefore written
out explicitly rather than inlined:

  * `build_pots` layers side pots by contribution level, so a player who is
    all-in for less can only win the part of the pot they matched.
  * `_apply_raise` tracks `min_raise` separately from the current bet, because
    an all-in for less than a full raise does *not* reopen the betting for
    players who have already acted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from engine.cards import DECK
from engine.evaluator import rank7


class Street(Enum):
    PREFLOP = 0
    FLOP = 3
    TURN = 4
    RIVER = 5
    SHOWDOWN = 6

    @property
    def next(self) -> "Street":
        order = [Street.PREFLOP, Street.FLOP, Street.TURN,
                 Street.RIVER, Street.SHOWDOWN]
        return order[order.index(self) + 1]


class ActionType(Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"


@dataclass(frozen=True)
class Action:
    """`amount` is the total this player will have committed on this street."""

    type: ActionType
    amount: int = 0

    def __str__(self) -> str:
        if self.type in (ActionType.BET, ActionType.RAISE):
            return f"{self.type.value} to {self.amount}"
        return self.type.value


@dataclass(eq=False)   # identity, not value: two players with equal stacks
class Player:          # are still different players, and Pot keys on them
    name: str
    stack: int
    hole: list = field(default_factory=list)
    folded: bool = False
    committed: int = 0        # chips in front of them on this street
    total: int = 0            # chips in from this player for the whole hand
    acted: bool = False       # has acted since the last aggressive action

    @property
    def all_in(self) -> bool:
        return self.stack == 0 and not self.folded

    @property
    def live(self) -> bool:
        """Still able to make a decision."""
        return not self.folded and self.stack > 0

    def __repr__(self) -> str:
        tag = "folded" if self.folded else ("all-in" if self.all_in else "")
        return f"<{self.name} {self.stack}{' ' + tag if tag else ''}>"


@dataclass
class Pot:
    amount: int
    eligible: list           # players who can win this layer


class InvalidAction(Exception):
    pass


class Hand:
    """One hand of No-Limit Hold'em, from blinds to payouts."""

    def __init__(self, players: list[Player], button: int = 0,
                 small_blind: int = 1, big_blind: int = 2, rng=None):
        if len(players) < 2:
            raise ValueError("need at least two players")
        self.players = players
        self.button = button
        self.sb = small_blind
        self.bb = big_blind
        self.board: list = []
        self.street = Street.PREFLOP
        self.current_bet = 0
        self.min_raise = big_blind
        self.log: list[tuple] = []
        self.payouts: dict[str, int] = {}

        self._deck = list(DECK)
        if rng is not None:
            rng.shuffle(self._deck)
        self._starting_chips = sum(p.stack for p in players)

        self._deal()
        self._post_blinds()
        self.to_act = self._first_to_act_preflop()

    # ------------------------------------------------------------ setup

    def _deal(self) -> None:
        for p in self.players:
            p.hole = [self._deck.pop(), self._deck.pop()]

    def _post(self, p: Player, amount: int) -> None:
        """Move chips from a stack into the pot, capped by the stack."""
        amount = min(amount, p.stack)
        p.stack -= amount
        p.committed += amount
        p.total += amount

    @property
    def bb_seat(self) -> int:
        """The seat that posts the big blind."""
        n = len(self.players)
        return (self.button + 1) % n if n == 2 else (self.button + 2) % n

    def _post_blinds(self) -> None:
        n = len(self.players)
        # heads-up: the button posts the small blind and acts first preflop
        sb_seat = self.button if n == 2 else (self.button + 1) % n
        bb_seat = self.bb_seat
        self._post(self.players[sb_seat], self.sb)
        self._post(self.players[bb_seat], self.bb)
        self.current_bet = self.bb
        self.min_raise = self.bb

    def _first_to_act_preflop(self) -> int:
        n = len(self.players)
        start = self.button if n == 2 else (self.button + 3) % n
        return self._next_live(start, inclusive=True)

    def _first_to_act_postflop(self) -> int:
        return self._next_live((self.button + 1) % len(self.players),
                               inclusive=True)

    def _next_live(self, start: int, inclusive: bool = False) -> int:
        n = len(self.players)
        for i in range(n):
            seat = (start + i) % n if inclusive else (start + i) % n
            if self.players[seat].live:
                return seat
        return -1

    # ------------------------------------------------------------ queries

    @property
    def pot(self) -> int:
        return sum(p.total for p in self.players)

    @property
    def in_hand(self) -> list[Player]:
        return [p for p in self.players if not p.folded]

    @property
    def finished(self) -> bool:
        return self.street is Street.SHOWDOWN

    def actor(self) -> Player | None:
        if self.to_act < 0 or self.finished:
            return None
        return self.players[self.to_act]

    def to_call(self, p: Player) -> int:
        return min(self.current_bet - p.committed, p.stack)

    def in_position(self, seat: int) -> bool:
        """True when every other live player acts before `seat` after the flop.

        Postflop order starts left of the button, so the button (the small
        blind heads-up) acts last. A player who has not acted yet preflop
        still counts as live, so early seats are out of position until the
        players behind them fold.
        """
        n = len(self.players)
        mine = (seat - self.button - 1) % n
        others = [(i - self.button - 1) % n for i, p in enumerate(self.players)
                  if i != seat and not p.folded]
        return all(mine > o for o in others) if others else True

    def legal_actions(self, p: Player | None = None) -> list[Action]:
        """Every action the player to act may legally take."""
        p = p or self.actor()
        if p is None:
            return []
        owed = self.current_bet - p.committed
        out: list[Action] = []

        if owed > 0:
            out.append(Action(ActionType.FOLD))
            out.append(Action(ActionType.CALL,
                              min(self.current_bet, p.committed + p.stack)))
        else:
            out.append(Action(ActionType.CHECK))

        bounds = self.raise_bounds(p)
        if bounds:
            kind, smallest, max_to = bounds
            out.append(Action(kind, smallest))
            if max_to != smallest:
                out.append(Action(kind, max_to))       # all-in
        return out

    def raise_bounds(self, p: Player | None = None) -> tuple[ActionType, int, int] | None:
        """(bet or raise, smallest legal total, all-in total), or None if closed.

        A raise (or opening bet) needs chips beyond the call, and needs the
        action to be open. `acted` is cleared for everyone by a full raise
        and deliberately left alone by a short all-in, so a player who has
        already acted and faces only a short jam may call or fold, not raise.
        Every whole-chip total between the two bounds is legal.
        """
        p = p or self.actor()
        if p is None:
            return None
        max_to = p.committed + p.stack
        if max_to <= self.current_bet or p.acted:
            return None
        kind = ActionType.RAISE if self.current_bet > 0 else ActionType.BET
        return kind, min(self.current_bet + self.min_raise, max_to), max_to

    def is_legal(self, action: Action, p: Player | None = None) -> bool:
        """Like `action in legal_actions(p)`, but any size within the bounds."""
        if action.type in (ActionType.BET, ActionType.RAISE):
            bounds = self.raise_bounds(p)
            return (bounds is not None and action.type is bounds[0]
                    and bounds[1] <= action.amount <= bounds[2])
        return action in self.legal_actions(p)

    # ------------------------------------------------------------ acting

    def act(self, action: Action) -> None:
        p = self.actor()
        if p is None:
            raise InvalidAction("hand is over")

        if action.type is ActionType.FOLD:
            p.folded = True
        elif action.type is ActionType.CHECK:
            if self.current_bet > p.committed:
                raise InvalidAction(f"{p.name} cannot check facing a bet")
        elif action.type is ActionType.CALL:
            self._post(p, self.current_bet - p.committed)
        elif action.type in (ActionType.BET, ActionType.RAISE):
            self._apply_raise(p, action.amount)
        else:
            raise InvalidAction(f"unknown action {action.type}")

        p.acted = True
        self.log.append((self.street, p.name, str(action), self.pot))
        self._advance()

    def _apply_raise(self, p: Player, to: int) -> None:
        max_to = p.committed + p.stack
        if to > max_to:
            raise InvalidAction(f"{p.name} cannot make it {to}, only has {max_to}")
        if to <= self.current_bet:
            raise InvalidAction(f"raise to {to} does not exceed {self.current_bet}")

        increment = to - self.current_bet
        if increment < self.min_raise and to != max_to:
            raise InvalidAction(
                f"raise to {to} is below the minimum of "
                f"{self.current_bet + self.min_raise}")

        self._post(p, to - p.committed)

        # An all-in short of a full raise does not reopen betting: players who
        # have already acted do not get a fresh chance to re-raise.
        if increment >= self.min_raise:
            self.min_raise = increment
            for other in self.players:
                if other is not p and other.live:
                    other.acted = False
        self.current_bet = to

    # ------------------------------------------------------------ flow

    def _betting_closed(self) -> bool:
        if len(self.in_hand) <= 1:
            return True
        live = [p for p in self.players if p.live]
        if not live:
            return True
        return all(p.acted and p.committed == self.current_bet for p in live)

    def _advance(self) -> None:
        if len(self.in_hand) <= 1:
            self._finish()
            return
        if not self._betting_closed():
            seat = self.to_act
            for _ in range(len(self.players)):
                seat = self._next_live(seat + 1)
                if seat < 0:
                    break
                p = self.players[seat]
                if not (p.acted and p.committed == self.current_bet):
                    self.to_act = seat
                    return
        self._next_street()

    def _next_street(self) -> None:
        for p in self.players:
            p.committed = 0
            p.acted = False
        self.current_bet = 0
        self.min_raise = self.bb

        while True:
            self.street = self.street.next
            if self.street is Street.SHOWDOWN:
                self._finish()
                return
            need = self.street.value - len(self.board)
            self.board += [self._deck.pop() for _ in range(need)]

            # If fewer than two players can still act, deal the rest of the
            # board rather than asking for decisions nobody can make.
            if sum(1 for p in self.players if p.live) >= 2:
                break

        self.to_act = self._first_to_act_postflop()
        if self.to_act < 0:
            self._next_street()

    # ------------------------------------------------------------ payout

    def _refund_uncalled(self) -> None:
        """Return the part of a bet that no opponent could cover."""
        totals = sorted((p.total for p in self.players), reverse=True)
        if len(totals) < 2 or totals[0] == totals[1]:
            return
        top = max(self.players, key=lambda p: p.total)
        excess = totals[0] - totals[1]
        top.stack += excess
        top.total -= excess

    def _finish(self) -> None:
        self.street = Street.SHOWDOWN
        self.to_act = -1
        self._refund_uncalled()

        while len(self.board) < 5 and len(self.in_hand) > 1:
            self.board.append(self._deck.pop())

        for pot in build_pots(self.players):
            self._award(pot)

        self.payouts = {p.name: p.stack for p in self.players}
        end = sum(p.stack for p in self.players)
        if end != self._starting_chips:
            raise AssertionError(
                f"chips leaked: started {self._starting_chips}, ended {end}")

    def _award(self, pot: Pot) -> None:
        if not pot.eligible:
            return
        if len(pot.eligible) == 1:
            pot.eligible[0].stack += pot.amount
            return
        ranked = [(rank7(p.hole + self.board), p) for p in pot.eligible]
        best = max(r for r, _ in ranked)
        winners = [p for r, p in ranked if r == best]
        share, odd = divmod(pot.amount, len(winners))
        for w in winners:
            w.stack += share
        # odd chips go to the first winner left of the button
        n = len(self.players)
        order = sorted(winners,
                       key=lambda p: (self.players.index(p) - self.button - 1) % n)
        for i in range(odd):
            order[i].stack += 1


def build_pots(players: list[Player]) -> list[Pot]:
    """Split contributions into a main pot and any side pots.

    Peels off one contribution level at a time. Folded players' chips stay in
    the pot but they are not eligible to win any layer.
    """
    contrib = {p: p.total for p in players if p.total > 0}
    pots: list[Pot] = []
    while contrib:
        level = min(contrib.values())
        amount = 0
        contributors = []
        for p in list(contrib):
            amount += level
            contrib[p] -= level
            contributors.append(p)
            if contrib[p] == 0:
                del contrib[p]
        eligible = [p for p in contributors if not p.folded]
        if pots and not eligible:
            pots[-1].amount += amount        # nobody can win it; fold it back
        else:
            pots.append(Pot(amount, eligible))
    return pots
