"""Scoring a decision, and recording it for later.

Two jobs that belong together because they need the same computation:

  * Quiz mode needs to know what each option was worth, so it can tell you how
    much your choice cost.
  * The leak detector needs a feature vector for every decision you ever made,
    labelled with that cost. Capturing it from the first hand rather than
    retrofitting later is the difference between having a dataset and wishing
    you had one.

Fold equity is computed, not guessed. Most tools hand you a slider and ask how
often you think villain folds. Here villain's policy is known, so the answer is
available: evaluate their response across their inferred range and count how
much of it folds. The same pass gives the range that *continues*, which is the
range a raise actually has to beat -- and that is a different, stronger range
than the one villain started with.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

from engine.analysis import breakdown
from engine.equity import combo_table, equity_vs_range, range_equity
from engine.ranges import Range

from .state import Action, ActionType, Hand, Player, Street
from .strength import draw_value, effective_strength, strength_table


@dataclass(frozen=True)
class Option:
    """One action hero could take, and what it is worth in chips."""

    action: str
    ev: float
    fold_equity: float | None = None      # None where the action cannot fold anyone
    equity_when_called: float | None = None
    pot_fraction: float | None = None     # a bet or raise, as a fraction of the pot
    reraise: float | None = None          # share of their range that re-raises

    @property
    def label(self) -> str:
        return self.action


@dataclass
class Scored:
    """Every option in a spot, ranked, plus what it cost to pick one."""

    options: list[Option]
    chosen: str
    equity: float

    @property
    def best(self) -> Option:
        return max(self.options, key=lambda o: o.ev)

    @property
    def taken(self) -> Option:
        """The option chosen. With nothing chosen, the best one.

        A chosen action that was never valued is an error, not the best
        option: falling back silently graded every off-menu raise size as
        optimal.
        """
        if not self.chosen:
            return self.best
        for o in self.options:
            if o.action == self.chosen:
                return o
        raise LookupError(f"{self.chosen!r} was not scored; options: "
                          f"{[o.action for o in self.options]}")

    @property
    def ev_gap(self) -> float:
        """Chips given up versus the best available action. Never negative."""
        return max(0.0, self.best.ev - self.taken.ev)

    @property
    def verdict(self) -> str:
        gap = self.ev_gap
        if gap < 0.5:
            return "optimal"
        if gap < 2.0:
            return "close"
        return "mistake"


@dataclass
class Response:
    """How villain's range answers a raise.

    Shares are of villain's range by weight and sum to 1. `reraises` maps each
    re-raise total villain's policy uses to (its share, the hands that make it).
    """

    fold: float
    call: float
    calls: Range
    reraises: dict[int, tuple[float, Range]] = field(default_factory=dict)

    @property
    def continues(self) -> Range:
        """Every hand that does not fold, calls and re-raises together."""
        out: dict[tuple, float] = dict(self.calls.weights)
        for _, rng in self.reraises.values():
            for c, w in rng.weights.items():
                out[c] = out.get(c, 0.0) + w
        return Range(out, label="continues")

    @property
    def reraise(self) -> float:
        return sum(share for share, _ in self.reraises.values())


def _response(hand: Hand, hero: Player, villain: Player, bot, raise_to: int,
              villain_range: Range) -> Response:
    """How villain's range answers a raise: folds, calls, and re-raises by size.

    Evaluated against the state with hero's raise actually in the pot, so
    villain's policy sees the real price. It used to move only the bet line,
    which left hero's chips out of the pot and made every raise look worse
    value for villain to call than it was -- overstating fold equity, and by
    more the bigger the raise.

    Re-raises used to be lumped in with calls, so a raise was valued as if
    villain never came back over the top. That overrated big raises into
    ranges that re-raise often.
    """
    saved = (hand.current_bet, hand.min_raise, villain.hole, villain.acted,
             hero.committed, hero.total, hero.stack)
    increment = raise_to - hand.current_bet
    added = raise_to - hero.committed
    # A full raise reopens the action, so villain may raise again even if
    # they already acted this street. Leaving `acted` set offered villain
    # only fold or call, which is why the bots never re-raised in scoring:
    # their raise weight fell through to calling. A short all-in does not
    # reopen it, as at the table.
    if increment >= hand.min_raise:
        villain.acted = False
    hand.current_bet = raise_to
    hand.min_raise = max(hand.min_raise, increment)
    hero.committed, hero.total, hero.stack = (
        raise_to, hero.total + added, hero.stack - added)

    table = strength_table(hand.board) if hand.board else None
    folds = 0.0
    total = 0.0
    calls: dict[tuple, float] = {}
    raises: dict[int, dict[tuple, float]] = {}
    try:
        for combo, w in villain_range.weighted_combos():
            if w <= 0:
                continue
            villain.hole = list(combo)
            probs = bot.action_probabilities(hand, villain, table=table)
            total += w
            for a, p in probs.items():
                if p <= 0:
                    continue
                if a.type is ActionType.FOLD:
                    folds += w * p
                elif a.type in (ActionType.RAISE, ActionType.BET):
                    bucket = raises.setdefault(a.amount, {})
                    bucket[combo] = bucket.get(combo, 0.0) + w * p
                else:
                    calls[combo] = calls.get(combo, 0.0) + w * p
    finally:
        (hand.current_bet, hand.min_raise, villain.hole, villain.acted,
         hero.committed, hero.total, hero.stack) = saved

    if total <= 0:
        return Response(0.0, 1.0, villain_range)
    return Response(
        fold=folds / total,
        call=sum(calls.values()) / total,
        calls=Range(calls, label="calls"),
        reraises={amt: (sum(c.values()) / total, Range(c, label=f"re-raises to {amt}"))
                  for amt, c in sorted(raises.items())},
    )


#: One seed for every equity estimate in a scoring pass. When equity is
#: sampled rather than enumerated, independent draws per option made options
#: that are really equal differ by chance; on 40 spots per persona that
#: noise alone changed which option ranked best 2-12 times. Common random
#: numbers make the comparison between options fair.
SEED = 20261210


# Bet sizes offered alongside the minimum and the all-in, as fractions of the
# pot after calling. A raise "to" current_bet + f * (pot + to_call) is the
# usual meaning of an f-pot raise; with nothing to call it is an f-pot bet.
POT_FRACTIONS = (0.33, 0.5, 0.75, 1.0, 1.5)


def size_menu(hand: Hand, me: Player, extra: int | None = None) -> list[int]:
    """Raise totals worth scoring: min, the pot fractions, all-in, and `extra`."""
    bounds = hand.raise_bounds(me)
    if bounds is None:
        return []
    _, lo, hi = bounds
    owed = hand.current_bet - me.committed
    sizes = {lo, hi}
    for f in POT_FRACTIONS:
        to = hand.current_bet + round(f * (hand.pot + owed))
        if lo <= to <= hi:
            sizes.add(to)
    if extra is not None and lo <= extra <= hi:
        sizes.add(extra)
    return sorted(sizes)


def pot_fraction(hand: Hand, me: Player, raise_to: int) -> float:
    owed = hand.current_bet - me.committed
    base = hand.pot + owed
    return (raise_to - hand.current_bet) / base if base > 0 else 0.0


def score(hand: Hand, seat: int, villain_range: Range,
          villain_seat: int | None = None, villain_bot=None,
          chosen: Action | None = None) -> Scored:
    """Value every legal action for `seat` against an assumed villain range.

    Raises are valued at every size in `size_menu`, plus the chosen size if
    hero picked one off the menu, so a free bet size is graded against the
    best size rather than against two.
    """
    me = hand.players[seat]
    pot = float(hand.pot)
    to_call = float(hand.current_bet - me.committed)
    villain = hand.players[villain_seat] if villain_seat is not None else None

    equity = _equity_reader(me.hole, villain_range, hand.board)
    eq = equity(villain_range)
    options: list[Option] = []

    for act in hand.legal_actions(me):
        if act.type is ActionType.FOLD:
            options.append(Option("fold", 0.0))
        elif act.type is ActionType.CHECK:
            # Checking keeps the pot as it is; measured against folding, which
            # is worth nothing, a free look at the next card is worth hero's
            # share of the pot already out there.
            options.append(Option("check", eq * pot))
        elif act.type is ActionType.CALL:
            options.append(Option("call", eq * (pot + to_call) - to_call))

    bounds = hand.raise_bounds(me)
    extra = (chosen.amount if chosen is not None
             and chosen.type in (ActionType.BET, ActionType.RAISE) else None)
    for to in size_menu(hand, me, extra):
        name = f"{bounds[0].value} to {to}"
        # What actually goes in if called: a raise bigger than villain can
        # match is only good for what they can put in; the rest comes back.
        cap = villain.committed + villain.stack if villain is not None else to
        matched = min(to, cap)
        risk = float(matched - me.committed)
        final = pot + risk + float(matched - (villain.committed if villain else me.committed))
        frac = pot_fraction(hand, me, to)
        if villain_bot is not None and villain is not None:
            resp = _response(hand, me, villain, villain_bot, to, villain_range)
            eq_called = equity(resp.calls) if len(resp.calls) else 1.0
            ev = resp.fold * pot + resp.call * (eq_called * final - risk)
            for amt, (share, rng) in resp.reraises.items():
                ev += share * _vs_reraise(hand, me, villain, to, amt, rng, equity)
            options.append(Option(name, ev, resp.fold, eq_called, frac,
                                  reraise=resp.reraise))
        else:
            # No policy to ask: fall back to equity with no fold equity at
            # all, which is the pessimistic bound rather than a guess.
            options.append(Option(name, eq * final - risk, 0.0, eq, frac))

    label = _name(chosen) if chosen is not None else ""
    return Scored(options, label, eq)


def _equity_reader(hole, villain_range: Range, board):
    """Equity against villain_range or any sub-range of it.

    With the native kernel, one per-combo table is built for the decision and
    every sub-range is a weighted mean over it. Without it, each sub-range is
    its own Monte Carlo run, as before (about 15x slower).
    """
    table = combo_table(hole, [c for c, w in villain_range.weighted_combos() if w > 0],
                        board, seed=SEED)
    if table is not None:
        def equity(rng: Range) -> float:
            eq = range_equity(table, rng)
            return eq if eq is not None else equity_vs_range(hole, rng, board, seed=SEED).equity
        return equity
    return lambda rng: equity_vs_range(hole, rng, board, seed=SEED).equity


def _vs_reraise(hand: Hand, me: Player, villain: Player, raised_to: int,
                reraise_to: int, rng: Range, equity=None) -> float:
    """Hero's value after raising to `raised_to` and facing a re-raise.

    Hero then folds or calls, whichever is worth more against the hands that
    re-raise. Measured, like every option here, against folding now: folding
    to the re-raise loses what the raise put in. Calling is valued at equity
    over the final pot, the same showdown approximation a call is valued at,
    and no fourth bet is considered.
    """
    pot = float(hand.pot)
    fold_after = -float(raised_to - me.committed)
    cap = me.committed + me.stack
    matched = min(reraise_to, cap, villain.committed + villain.stack)
    hero_in = float(matched - me.committed)
    final = pot + hero_in + float(matched - villain.committed)
    if not len(rng):
        return fold_after
    eq = (equity or _equity_reader(me.hole, rng, hand.board))(rng)
    return max(fold_after, eq * final - hero_in)


def _name(action: Action) -> str:
    if action.type in (ActionType.BET, ActionType.RAISE):
        return f"{action.type.value} to {action.amount}"
    return action.type.value


# ------------------------------------------------------------ the log

@dataclass
class DecisionRecord:
    """One decision, with everything needed to learn from it later.

    `features` is deliberately flat and numeric: it is the row that goes into
    the leak detector, and `ev_gap` is its label.
    """

    hand_id: int
    street: str
    seat: int
    hole: list[str]
    board: list[str]
    pot: float
    to_call: float
    stack: float
    chosen: str
    best: str
    ev_gap: float
    verdict: str
    equity: float
    options: dict[str, float]
    features: dict[str, float]

    def as_dict(self) -> dict:
        return asdict(self)


def features_of(hand: Hand, seat: int, equity: float,
                confidence: float = 0.0) -> dict[str, float]:
    """The feature vector for one decision.

    Kept to quantities available *at decision time* -- nothing here may depend
    on how the hand turned out, or the leak detector would be learning from
    information the player did not have.
    """
    me = hand.players[seat]
    pot = float(hand.pot)
    to_call = float(hand.current_bet - me.committed)
    board = hand.board
    n = len(hand.in_hand)

    ranks = [str(c)[0] for c in board]
    suits = [str(c)[1] for c in board]

    return {
        "street": float(hand.street.value),
        "equity": equity,
        "pot": pot,
        "to_call": to_call,
        "price": to_call / (pot + to_call) if to_call > 0 else 0.0,
        "bet_fraction_of_pot": to_call / pot if pot > 0 else 0.0,
        "spr": me.stack / pot if pot > 0 else 0.0,
        "stack": float(me.stack),
        "facing_bet": 1.0 if to_call > 0 else 0.0,
        "opponents": float(n - 1),
        "in_position": 1.0 if hand.in_position(seat) else 0.0,
        "hand_strength": effective_strength(me.hole, board) if board else 0.0,
        "draw_value": draw_value(me.hole, board) if board else 0.0,
        "board_paired": 1.0 if len(set(ranks)) < len(ranks) else 0.0,
        "board_suited_max": float(max((suits.count(s) for s in set(suits)),
                                      default=0)),
        "board_high": float(max(("23456789TJQKA".index(r) for r in ranks),
                                default=0)),
        "range_confidence": confidence,
    }


@dataclass
class DecisionLog:
    """Every decision a player has made this session.

    This is the leak detector's training set, so it is captured from the first
    hand rather than reconstructed later.
    """

    records: list[DecisionRecord] = field(default_factory=list)

    def add(self, hand_id: int, hand: Hand, seat: int, scored: Scored,
            confidence: float = 0.0) -> DecisionRecord:
        me = hand.players[seat]
        rec = DecisionRecord(
            hand_id=hand_id,
            street=hand.street.name,
            seat=seat,
            hole=[str(c) for c in me.hole],
            board=[str(c) for c in hand.board],
            pot=float(hand.pot),
            to_call=float(hand.current_bet - me.committed),
            stack=float(me.stack),
            chosen=scored.chosen,
            best=scored.best.action,
            ev_gap=scored.ev_gap,
            verdict=scored.verdict,
            equity=scored.equity,
            options={o.action: round(o.ev, 3) for o in scored.options},
            features=features_of(hand, seat, scored.equity, confidence),
        )
        self.records.append(rec)
        return rec

    # ------------------------------------------------------------ readout

    @property
    def total_lost(self) -> float:
        return sum(r.ev_gap for r in self.records)

    def by_verdict(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in self.records:
            out[r.verdict] = out.get(r.verdict, 0) + 1
        return out

    def worst(self, k: int = 5) -> list[DecisionRecord]:
        return sorted(self.records, key=lambda r: -r.ev_gap)[:k]

    def leaks_by(self, key: str, buckets: int = 0) -> dict[str, float]:
        """Where the EV went, grouped by a feature or a field.

        The crude ancestor of the leak detector: no model, just a group-by. It
        is worth having on its own, and it is the baseline the model has to
        beat to justify itself.
        """
        out: dict[str, float] = {}
        for r in self.records:
            if key in r.features:
                v = r.features[key]
                label = _LABELS.get(key, {}).get(v)
                if label is None:
                    label = (f"{v:.0f}" if not buckets
                             else f"{int(v * buckets) / buckets:.2f}")
            else:
                label = str(getattr(r, key, "?"))
            out[label] = out.get(label, 0.0) + r.ev_gap
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))


#: Readable names for features whose numeric values are codes, not quantities.
#: Without these a leak report reads "5: 167.6", which is the Street enum's
#: value rather than anything a player recognises.
_LABELS: dict[str, dict[float, str]] = {
    "street": {s.value: s.name.lower() for s in Street},
    "in_position": {0.0: "out of position", 1.0: "in position"},
    "facing_bet": {0.0: "no bet to call", 1.0: "facing a bet"},
    "board_paired": {0.0: "unpaired board", 1.0: "paired board"},
}
