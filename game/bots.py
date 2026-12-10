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
from .state import Action, ActionType, Hand, Player
from .strength import (effective_strength, preflop_equity, preflop_vs_open,
                       strength_table)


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
K_REF = 3.2

#: Facing a bet postflop, the bettor's range is stronger than a random hand.
#: It is modelled as the better of RANGE_K random hands, so a hand that beats
#: a share s of random holdings beats about s**RANGE_K of the betting range.
#: Before this the bots compared against a random hand and folded to a
#: half-pot flop bet only 3-8% of the time; real players fold ~40-50%.
RANGE_K = 2.0


def _width(threshold: float, opponents: int) -> float:
    """A six-handed percentile threshold, moved to `opponents` opponents."""
    return threshold ** (K_REF / max(1, opponents))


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

        if not hand.board:
            opponents = len(hand.in_hand) - 1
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
                          vs_raiser, opponents)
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
                 opponents: int = round(K_REF)) -> None:
        """`strength` is the hand's percentile among the 169 classes.

        Thresholds are soft rather than hard. A hard cutoff plus a separate
        "sometimes splash" term can only ever push VPIP *above* the configured
        value, which is exactly what an earlier version did -- a nit set to 16%
        played 32%. A logistic centred on the threshold is symmetric: hands
        just above it sometimes fold, hands just below sometimes play, and the
        two roughly cancel, so the measured frequency tracks the parameter.
        """
        plays = _soft(strength, _width(1.0 - p.vpip, opponents))
        raises = _soft(strength, _width(1.0 - p.pfr, opponents))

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
            keep_going = _soft(strength ** RANGE_K, price + _margin(p), temperature=0.12)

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
            self._add(w, by_type, ActionType.CHECK, 1.0)
            if strength > 0.65:
                self._add_aggression(w, by_type, p, strength,
                                     weight=1.6 * p.aggression * strength)
            elif strength < 0.35:
                self._add_aggression(w, by_type, p, strength,
                                     weight=1.4 * p.bluff_freq)

    # ------------------------------------------------------------ helpers

    @staticmethod
    def _add(w, by_type, kind: ActionType, weight: float) -> None:
        if weight <= 0:
            return
        for a in by_type.get(kind, []):
            w[a] = w.get(a, 0.0) + weight

    def _add_aggression(self, w, by_type, p: Persona, strength: float,
                        weight: float) -> None:
        """Split raise weight between a small raise and a jam.

        `allin_threshold` decides how much of it goes to the shove, which is
        what makes an all-in-happy persona actually shove.
        """
        if weight <= 0:
            return
        raises = by_type.get(ActionType.RAISE) or by_type.get(ActionType.BET) or []
        if not raises:
            # Nothing to raise to -- hero is already all-in, or this player is.
            # A hand that wanted to raise still wants to continue, so the weight
            # goes to calling rather than being dropped. Dropping it silently
            # folded exactly the strongest hands: facing a shove, a premium's
            # weight is nearly all raise weight, so it vanished and the bot
            # folded aces 100% of the time to any all-in.
            self._add(w, by_type, ActionType.CALL, weight)
            self._add(w, by_type, ActionType.CHECK, weight)
            return
        jam_share = 0.0
        if strength >= p.allin_threshold:
            jam_share = 0.7
        elif len(raises) > 1:
            jam_share = 0.05 + 0.35 * max(0.0, p.aggression - 0.5)

        small, big = raises[0], raises[-1]
        if small is big:
            w[small] = w.get(small, 0.0) + weight
        else:
            w[small] = w.get(small, 0.0) + weight * (1 - jam_share)
            w[big] = w.get(big, 0.0) + weight * jam_share

    # ------------------------------------------------------------ tilt

    def observe_result(self, won: bool, pot_size: int, stack: int) -> None:
        """Nudge tilt after a hand. Losing a big pot loosens some players."""
        if won or stack <= 0:
            self.tilt = max(0.0, self.tilt - 0.35)
        else:
            self.tilt = min(1.0, self.tilt + min(1.0, pot_size / max(stack, 1)))
