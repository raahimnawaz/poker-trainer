"""Inferring what an opponent can have from how they have played.

This is the piece that makes the game and the dashboard one product rather than
a table with a calculator bolted beside it. Because a bot's policy is a known
function, the range consistent with its observed actions is *computable*, not
guessed: for each possible holding, ask what probability that bot would have
assigned to the action it actually took, and weight the holding by it.

That is plain Bayes over the 1326 combos:

    posterior(hand) proportional to prior(hand) x P(actions observed | hand)

Updates are applied live, one action at a time, so nothing needs replaying and
the weights are always current with the board.

Two honest limits, both surfaced rather than buried:

  * This is exact only for an opponent whose policy we hold. Against a human,
    or a bot whose persona is uncertain, it is a model -- `confidence` reports
    how sharp the posterior has become, and the UI is expected to show it.
  * Strength comes from the bulk table in `strength`, which scores a holding
    against the whole field rather than the field minus its own cards. The
    error is small (mean 0.9 percentage points) and constant across combos, so
    it barely moves the *relative* weights this depends on.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field

from engine.cards import DECK
from engine.equity import _BIT, mask
from engine.ranges import Range

from .state import Action, Hand, Player
from .strength import strength_table


@dataclass
class RangeTracker:
    """A running posterior over one opponent's holding.

    Starts uniform over every combo they could hold and sharpens with each
    action observed. Blocked combos are dropped as cards appear.
    """

    weights: dict[tuple, float] = field(default_factory=dict)
    observations: int = 0
    #: Actions that carried almost no information, e.g. a check for free.
    uninformative: int = 0
    #: Confidence gained per observed action, for showing where a read came from.
    information: list[float] = field(default_factory=list)
    #: The actions themselves, parallel to `information`.
    action_log: list[Action] = field(default_factory=list)
    #: Combos consistent with the *public* cards -- the denominator confidence
    #: is measured against. Updated when board cards remove holdings, never by
    #: an action, so confidence reflects what was learned from play rather than
    #: from cards everyone can see.
    possible: int = 0

    @classmethod
    def uniform(cls, dead=()) -> "RangeTracker":
        dead_mask = mask(dead)
        w = {
            (a, b): 1.0
            for a, b in itertools.combinations(DECK, 2)
            if not ((_BIT[a] | _BIT[b]) & dead_mask)
        }
        return cls(w, possible=len(w))

    # ------------------------------------------------------------ update

    def observe(self, hand: Hand, seat: int, action: Action, bot) -> None:
        """Fold one observed action into the posterior.

        `bot` supplies the likelihood: its own policy, evaluated as if it held
        each candidate holding. Nothing else in the engine knows how the bot
        thinks, which is the point -- swap the bot and the inference follows.
        """
        me = hand.players[seat]
        board = list(hand.board)
        table = strength_table(board) if board else None

        dead = mask(board) | mask([c for p in hand.players
                                   if p is not me for c in p.hole])
        real_hole = me.hole

        likelihood: dict[tuple, float] = {}
        try:
            for combo in list(self.weights):
                if (_BIT[combo[0]] | _BIT[combo[1]]) & dead:
                    likelihood[combo] = 0.0
                    continue
                me.hole = list(combo)
                probs = bot.action_probabilities(hand, me, table=table)
                likelihood[combo] = probs.get(action, 0.0)
        finally:
            me.hole = real_hole

        total = sum(likelihood.values())
        if total <= 0:
            return                      # policy assigns this action nowhere; learn nothing

        before = self.confidence
        for combo, w in list(self.weights.items()):
            self.weights[combo] = w * likelihood[combo]
        self._renormalise()

        self.observations += 1
        gained = self.confidence - before
        self.information.append(gained)
        self.action_log.append(action)
        # Measure how much the posterior actually moved rather than a proxy for
        # it. An earlier version scored the *spread* of the likelihoods, which
        # never fired: checking still varies across holdings even when it
        # barely narrows anything.
        if gained < 0.005:
            self.uninformative += 1

    def remove(self, dead) -> None:
        """Drop combos that new board cards have made impossible."""
        m = mask(dead)
        for combo in [c for c in self.weights
                      if (_BIT[c[0]] | _BIT[c[1]]) & m]:
            del self.weights[combo]
        self.possible = len(self.weights)
        self._renormalise()

    def _renormalise(self) -> None:
        total = sum(self.weights.values())
        if total <= 0:
            return
        n = len(self.weights)
        for combo in self.weights:
            self.weights[combo] = self.weights[combo] / total * n

    # ------------------------------------------------------------ readout

    def to_range(self, threshold: float = 0.02) -> Range:
        """The posterior as a Range the dashboard can consume directly."""
        peak = max(self.weights.values(), default=0.0) or 1.0
        return Range(
            {c: w / peak for c, w in self.weights.items() if w / peak >= threshold},
            label="inferred",
        )

    @property
    def informative_observations(self) -> int:
        return self.observations - self.uninformative

    @property
    def confidence(self) -> float:
        """How much the actions have narrowed the range, in [0, 1].

        One minus the posterior's entropy over the entropy of knowing nothing,
        where "knowing nothing" is a flat distribution across every holding the
        public cards still allow. Reported so the UI can say "probably this,
        twelve hands in" rather than asserting a read it has not earned.

        The denominator is the *prior*, not the number of survivors, and that
        distinction is the whole metric. Normalising by the survivors measures
        only how peaked the posterior is among them, which made this a step
        function: a flat range over 1225 combos and a flat range over four both
        scored 0%, and only a single surviving combo scored anything at all.
        Four equally-likely holdings is very nearly knowing their hand, and now
        reads as 81%.
        """
        vals = [w for w in self.weights.values() if w > 0]
        if not vals:
            # Nothing survives. That is the absence of information, not
            # certainty, and the two were conflated here: `len(vals) <= 1`
            # returned 1.0 for an empty posterior as well as a collapsed one,
            # so a tracker that knew nothing rendered as "a strong read, 100%"
            # beside an empty grid -- the loudest possible lie, told exactly
            # when the model had least to say.
            return 0.0

        prior = max(self.possible, len(vals))
        if prior <= 1:
            return 1.0

        total = sum(vals)
        h = -sum((w / total) * math.log(w / total) for w in vals)
        return max(0.0, min(1.0, 1.0 - h / math.log(prior)))

    @property
    def most_telling(self) -> int:
        """Index of the action that narrowed the range most, or -1."""
        if not self.information:
            return -1
        return max(range(len(self.information)), key=lambda i: self.information[i])

    def describe(self) -> str:
        r = self.to_range()
        return (f"{len(r)} combos, confidence {self.confidence:.0%}, "
                f"{self.informative_observations} informative "
                f"of {self.observations} actions")


def infer_all(hand: Hand, bots, trackers: dict[int, RangeTracker],
              seat: int, action: Action) -> None:
    """Convenience: update the tracker for the seat that just acted."""
    if seat in trackers:
        trackers[seat].observe(hand, seat, action, bots[seat])
