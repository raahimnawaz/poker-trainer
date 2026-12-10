"""Rule-based bots driven by a persona vector.

Every threshold below is a function of the persona's parameters, so behaviour
varies continuously rather than switching between four scripts. That matters
downstream: an opponent model trained against these has to learn the mapping
from parameters to actions, not memorise a handful of fixed opponents.

The policy is deliberately *inspectable*. `action_probabilities` returns the
full distribution the bot sampled from, which is what makes exact range
inference possible -- the dashboard can ask "which holdings would have taken
this action?" and get a real answer rather than a guess.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .personas import Persona
from .state import Action, ActionType, Hand, Player, Street
from .strength import (effective_strength, preflop_equity, preflop_vs_open,
                       strength_table, wetness)


#: The price of the usual preflop spot: completing the small blind, or
#: defending the big blind heads-up against a min-raise, both cost a quarter
#: of the pot after calling. VPIP and PFR are calibrated at this price, so the
#: price gate below only ever tightens play above it.
STANDARD_PRICE = 0.25


#: Persona VPIP and PFR are six-handed numbers, as tracking sites quote them.
#: A range is widened or narrowed for the opponents actually still in the
#: hand: a hand at percentile s beats k random hands about s**k of the time,
#: so keeping that chance fixed moves the threshold t to t ** (K_REF / k).
#: K_REF is the average number of opponents a six-handed player faces at
#: their first preflop decision, fitted so a six-max table measures the
#: configured VPIP (see test_measured_vpip_tracks_the_configured_value).
K_REF = 2.4

#: Facing a bet postflop, the bettor's range is stronger than a random hand.
#: It is modelled as the better of RANGE_K random hands, so a hand that beats
#: a share s of random holdings beats about s**RANGE_K of the betting range.
#: Before this the bots compared against a random hand and folded to a
#: half-pot flop bet only 3-8% of the time; real players fold ~40-50%.
RANGE_K = 2.0


#: Raise sizes. Bots used to have only two raises, the minimum and all-in,
#: because that is what `legal_actions` lists, and a hand above a persona's
#: all-in threshold took the all-in 70% of the time. A maniac's threshold is
#: its top 38%, so it shoved about a third of its hands, and at five-handed
#: tables 63% of hands saw a preflop all-in.
OPEN_BB = 2.5            # first raise preflop, in big blinds (+0.5 per extra player)
RERAISE_X = 3.0          # a 3-bet is to 3x the bet it raises
LATER_X = 2.3            # a 4-bet or later is to 2.3x
RERAISE_SHARE = 0.4      # each re-raise level uses this share of the last one's range
#: Postflop bet as a share of the pot: 0.33 + 0.2 * aggression + 0.3 * wetness,
#: so ~0.4 pot on a dry board and ~0.6-0.75 on a draw-heavy one. Value and
#: bluffs use the same size.
#: A raise that would put this much of the stack in goes all in instead.
COMMIT = 0.40
#: All-in for value is only on the table in a raising war (facing a 3-bet or
#: more preflop) or postflop with a stack-to-pot ratio below this.
JAM_SPR = 2.5


@dataclass(frozen=True)
class RaiseMenu:
    """The raise this bot would make here, and the all-in. Public state only.

    Sizes depend on the board, the pot, the stacks and the persona, never on
    the bot's cards, so range inference can match the size it saw.
    """

    standard: Action | None
    jam: Action | None
    jam_ok: bool            # deep enough in a raising war to stack off for value
    level: int = 0          # raises already made on this street


def raise_menu(hand: Hand, me: Player, p: Persona) -> RaiseMenu:
    bounds = hand.raise_bounds(me)
    if bounds is None:
        return RaiseMenu(None, None, False)
    kind, lo, hi = bounds
    jam = Action(kind, hi)
    stack_total = me.committed + me.stack
    level = sum(1 for street, _, text, _ in hand.log
                if street is hand.street and text.startswith(("raise", "bet")))
    bb = hand.bb
    if not hand.board:
        if level == 0:
            live = len(hand.in_hand)
            target = round(bb * (OPEN_BB + 0.5 * max(0, live - 2)))
        elif level == 1:
            target = round(hand.current_bet * RERAISE_X)
        else:
            target = round(hand.current_bet * LATER_X)
        jam_ok = level >= 2
    else:
        owed = hand.current_bet - me.committed
        if hand.current_bet == 0:
            # small on dry boards, bigger on draw-heavy ones
            target = round((0.33 + 0.2 * p.aggression + 0.3 * wetness(hand.board))
                           * hand.pot)
        else:
            target = round(hand.current_bet * RERAISE_X)
        behind = min(me.stack, max((q.stack for q in hand.in_hand if q is not me), default=0))
        jam_ok = behind <= JAM_SPR * (hand.pot + owed)
    target = max(lo, min(hi, target))
    if target >= hi or target - me.committed >= COMMIT * stack_total:
        return RaiseMenu(None, jam, True, level)
    return RaiseMenu(Action(kind, target), jam, jam_ok, level)


#: Position. A player who acts last after the flop realises more of their
#: equity, so they can play hands that lose money from out of position. In
#: the strength model that reads as facing fewer opponents: in position,
#: `opponents` counts at this share. Without it a heads-up button folded as
#: often as the big blind, and 61% of heads-up hands ended before the flop.
IP_SHARE = 0.5
#: Postflop play. The preflop raiser continuation-bets: on the flop its bet
#: weight gains CBET * (0.4 + aggression) * (1 - 0.45 * wetness), and half of
#: that on the turn -- about 50-65% of flops on a dry board, less on a wet
#: one. A player who did not raise preflop and is out of position rarely
#: leads into the raiser (LEAD_SHARE of its usual bet weight); checked to in
#: position, it bluffs more (STAB). Facing a bet, being out of position costs
#: equity it cannot realise, so its margin moves by POS_MARGIN.
CBET = 1.5
LEAD_SHARE = 0.35
STAB = 1.4
POS_MARGIN = 0.03

#: The big blind has a blind in already, so calling a raise costs it less
#: than anyone else and it defends wider than any other seat. Facing a raise
#: in the big blind, `opponents` counts at this share.
BB_SHARE = 0.7


def _width(threshold: float, opponents: float) -> float:
    """A six-handed percentile threshold, moved to `opponents` opponents."""
    return threshold ** (K_REF / max(0.25, opponents))


def _margin(p: Persona) -> float:
    """How far from the break-even price a persona will stray when facing a bet.

    Negative for a station (continues getting a worse price than the hand can
    pay for), positive for a nit. One knob for both streets: `fold_to_cbet` is
    named for the postflop case but is the persona's general stickiness.
    """
    return 0.22 - 0.42 * (1.0 - p.fold_to_cbet)


def _soft(strength: float, threshold: float, temperature: float = 0.05) -> float:
    """Probability of clearing a threshold, smoothed.

    Symmetric about `threshold`, so it preserves the intended frequency rather
    than inflating it the way an additive noise term does.
    """
    return 1.0 / (1.0 + math.exp(-(strength - threshold) / temperature))


@dataclass(frozen=True)
class PostflopContext:
    """Public facts about a postflop spot that shape a bot's line."""

    aggressor: bool         # made the last raise before the flop
    in_position: bool       # acts last after the flop
    wet: float              # board wetness, 0-1
    street: Street


def _postflop_context(hand: Hand, me: Player) -> PostflopContext:
    raisers = [name for street, name, text, _ in hand.log
               if street is Street.PREFLOP and text.startswith("raise")]
    return PostflopContext(
        aggressor=bool(raisers) and raisers[-1] == me.name,
        in_position=hand.in_position(hand.players.index(me)),
        wet=wetness(hand.board),
        street=hand.street,
    )


@dataclass
class RuleBot:
    """A seat's policy. One persona, one RNG stream."""

    persona: Persona
    rng: random.Random
    tilt: float = 0.0            # decays toward zero as hands pass

    # ------------------------------------------------------------ policy

    def current_persona(self) -> Persona:
        return self.persona.tilted(self.tilt) if self.tilt > 0 else self.persona

    def action_probabilities(self, hand: Hand, me: Player,
                             table: dict | None = None) -> dict[Action, float]:
        """The distribution this bot would sample from in this spot.

        Exposed rather than kept internal so range inference can invert it:
        pass a precomputed strength `table` and this can be evaluated once per
        candidate holding without recomputing the field each time.
        """
        p = self.current_persona()
        legal = hand.legal_actions(me)
        if not legal:
            return {}

        # The bot and the inference that inverts it MUST score strength the
        # same way, or they are not the same function. They used to differ:
        # act() took the exact showdown_strength while inference passed the
        # fast bulk table, and the table's ~0.03 error was enough to cross the
        # hard threshold at strength < 0.35, so a hand that had genuinely bet
        # was evaluated as pure-check and assigned zero likelihood.
        # strength_table is cached per board, so defaulting to it is also
        # cheaper than the exact path.
        if table is None and hand.board:
            table = strength_table(hand.board)
        strength = effective_strength(me.hole, hand.board, table)
        to_call = hand.current_bet - me.committed
        pot = hand.pot
        price = to_call / (pot + to_call) if to_call > 0 else 0.0

        weights: dict[Action, float] = {a: 0.0 for a in legal}
        by_type: dict[ActionType, list[Action]] = {}
        for a in legal:
            by_type.setdefault(a.type, []).append(a)

        menu = raise_menu(hand, me, p)
        self._menu = menu
        self._ctx = _postflop_context(hand, me) if hand.board else None
        if not hand.board:
            opponents = len(hand.in_hand) - 1
            seat = hand.players.index(me)
            effective = opponents * (IP_SHARE if hand.in_position(seat) else 1.0)
            # still holding only the blind, facing a raise
            big_blind = (seat == hand.bb_seat and me.committed == hand.bb
                         and hand.current_bet > hand.bb)
            if big_blind:
                effective *= BB_SHARE
            # Equity against the raiser. A small raise heads-up comes from a
            # wide range, close to random; a small raise at a full table from
            # a typical opening range; a big raise from a typical opening
            # range or tighter, whatever the table. So the blend toward a
            # random hand shrinks with the opponents left and with the size,
            # and is gone by a raise priced at 45% of the pot (a shove).
            to_pay = hand.current_bet - me.committed
            price_now = to_pay / (hand.pot + to_pay) if to_pay > 0 else 0.0
            wide = max(0.0, min(1.0, 1.0 - (price_now - STANDARD_PRICE) / 0.20))
            vs_open = preflop_vs_open(me.hole)
            vs_raiser = vs_open + (preflop_equity(me.hole) - vs_open) * wide / max(1, opponents)
            self._preflop(weights, by_type, p, strength, to_call, price,
                          vs_raiser, effective)
        else:
            self._postflop(weights, by_type, p, strength, price, to_call)

        total = sum(weights.values())
        if total <= 0:                       # never leave a spot with no policy
            fallback = by_type.get(ActionType.CHECK) or by_type.get(ActionType.FOLD)
            return {fallback[0]: 1.0}
        return {a: w / total for a, w in weights.items() if w > 0}

    def act(self, hand: Hand, me: Player) -> Action:
        probs = self.action_probabilities(hand, me)
        actions = list(probs)
        return self.rng.choices(actions, weights=[probs[a] for a in actions])[0]

    # ------------------------------------------------------------ streets

    def _preflop(self, w, by_type, p: Persona, strength: float,
                 to_call: int, price: float = 0.0, vs_open: float = 1.0,
                 opponents: float = K_REF) -> None:
        """`strength` is the hand's percentile among the 169 classes.

        Thresholds are soft rather than hard. A hard cutoff plus a separate
        "sometimes splash" term can only ever push VPIP *above* the configured
        value, which is exactly what an earlier version did -- a nit set to 16%
        played 32%. A logistic centred on the threshold is symmetric: hands
        just above it sometimes fold, hands just below sometimes play, and the
        two roughly cancel, so the measured frequency tracks the parameter.
        """
        plays = _soft(strength, _width(1.0 - p.vpip, opponents))
        # Each re-raise narrows the raising range: a 3-bet range is ~40% the
        # width of an opening range and a 4-bet ~40% of that. Raising with
        # the same hands at every level turned most raising wars into
        # all-ins.
        level = self._menu.level
        raises = _soft(strength, _width(1.0 - p.pfr * RERAISE_SHARE ** level, opponents))

        # Facing more than the standard price, continue only with the equity
        # to pay for it -- against a typical opening range, not a random hand,
        # since it is the raiser's range the call has to beat. Without this
        # the bots continued just as often against a shove as a min-raise, so
        # preflop fold equity did not depend on bet size at all.
        if to_call > 0 and price > STANDARD_PRICE:
            gate = _soft(vs_open, price + _margin(p), temperature=0.03)
            plays *= gate
            raises *= gate

        calls = max(0.0, plays - raises)
        passes = 1.0 - plays
        # Never fold aces or kings. The soft threshold leaves a tail below it
        # even at the top -- a nit's 12% threshold still folded aces 8% of the
        # time -- which is the preflop twin of postflop's never-fold-the-nuts.
        if strength >= 0.99:
            calls += passes
            passes = 0.0

        self._add_aggression(w, by_type, p, strength, weight=raises)
        self._add(w, by_type, ActionType.CALL, calls)
        if to_call > 0:
            self._add(w, by_type, ActionType.FOLD, passes)
        else:
            # nothing to call: declining to raise just means checking
            self._add(w, by_type, ActionType.CHECK, passes + calls)

    def _postflop(self, w, by_type, p: Persona, strength: float,
                  price: float, to_call: int) -> None:
        if to_call > 0:
            # Continuing is a soft threshold on strength *relative to the
            # price*, so it scales properly with bet size. The previous version
            # added a flat call weight that barely moved with price, which made
            # these bots call a hundred-times-pot overbet about a third of the
            # time -- and a decision engine scoring against them then correctly
            # concluded that jamming 398 into a pot of 4 was the best play.
            # `margin` is how far from the break-even price a persona is willing
            # to stray: negative for a station, positive for a nit.
            ctx: PostflopContext = self._ctx
            margin = _margin(p) + (-POS_MARGIN if ctx.in_position else POS_MARGIN)
            keep_going = _soft(strength ** RANGE_K, price + margin, temperature=0.12)

            if strength > 0.80:
                self._add_aggression(w, by_type, p, strength,
                                     weight=0.35 + 0.6 * p.aggression)
            self._add(w, by_type, ActionType.CALL, keep_going)
            self._add(w, by_type, ActionType.FOLD, 1.0 - keep_going)
            if strength < 0.35:
                # Bluff weight goes into the mixture directly. It used to be
                # gated on self.rng.random(), which broke two things: the
                # policy was not a pure function of the spot, so range
                # inference could evaluate a distribution that assigned zero
                # to the action the bot had actually taken; and inference
                # calling this 1225 times consumed the bot's RNG stream and
                # changed its subsequent play. Randomness belongs in act().
                self._add_aggression(w, by_type, p, strength,
                                     weight=0.5 * p.bluff_freq)
            # never fold the nuts, never call off with nothing for free
            if strength > 0.92:
                w.update({a: 0.0 for a in by_type.get(ActionType.FOLD, [])})
        else:
            ctx = self._ctx
            self._add(w, by_type, ActionType.CHECK, 1.0)
            # Leading into the preflop raiser from out of position is rare;
            # checked to in position, a weak hand takes a stab more often.
            leading = not ctx.aggressor and not ctx.in_position
            value_scale = LEAD_SHARE if leading else 1.0 + 0.4 * ctx.wet  # protect on wet boards
            bluff_scale = (LEAD_SHARE if leading
                           else STAB if ctx.in_position and not ctx.aggressor else 1.0)
            if strength > 0.65:
                self._add_aggression(w, by_type, p, strength,
                                     weight=1.6 * p.aggression * strength * value_scale)
            elif strength < 0.35:
                self._add_aggression(w, by_type, p, strength,
                                     weight=1.4 * p.bluff_freq * bluff_scale)
            if ctx.aggressor and ctx.street in (Street.FLOP, Street.TURN):
                # the continuation bet: the raiser keeps the initiative with
                # much of its range, less on boards that hit the caller
                cbet = CBET * (0.4 + p.aggression) * (1.0 - 0.45 * ctx.wet)
                if ctx.street is Street.TURN:
                    cbet *= 0.5
                self._add_aggression(w, by_type, p, strength, weight=cbet)

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _add(w, by_type, kind: ActionType, weight: float) -> None:
        if weight <= 0:
            return
        for a in by_type.get(kind, []):
            w[a] = w.get(a, 0.0) + weight

    def _add_aggression(self, w, by_type, p: Persona, strength: float,
                        weight: float) -> None:
        """Put raise weight on this spot's standard size, and some on all-in.

        All-in takes 70% of the weight only for a hand at or above the
        persona's `allin_threshold` and only when stacking off makes sense
        (`RaiseMenu.jam_ok`); otherwise the standard size gets it all. When
        the standard size would commit the stack anyway, it is the all-in.
        """
        if weight <= 0:
            return
        menu: RaiseMenu = self._menu
        if menu.standard is None and menu.jam is None:
            # Nothing to raise to -- hero is already all-in, or this player is.
            # A hand that wanted to raise still wants to continue, so the weight
            # goes to calling rather than being dropped. Dropping it silently
            # folded exactly the strongest hands: facing a shove, a premium's
            # weight is nearly all raise weight, so it vanished and the bot
            # folded aces 100% of the time to any all-in.
            self._add(w, by_type, ActionType.CALL, weight)
            self._add(w, by_type, ActionType.CHECK, weight)
            return
        if menu.standard is None:
            w[menu.jam] = w.get(menu.jam, 0.0) + weight
            return
        jam_share = 0.7 if (menu.jam_ok and strength >= p.allin_threshold) else 0.0
        w[menu.standard] = w.get(menu.standard, 0.0) + weight * (1 - jam_share)
        if jam_share:
            w[menu.jam] = w.get(menu.jam, 0.0) + weight * jam_share

    # ------------------------------------------------------------ tilt

    def observe_result(self, won: bool, pot_size: int, stack: int) -> None:
        """Nudge tilt after a hand. Losing a big pot loosens some players."""
        if won or stack <= 0:
            self.tilt = max(0.0, self.tilt - 0.35)
        else:
            self.tilt = min(1.0, self.tilt + min(1.0, pot_size / max(stack, 1)))
