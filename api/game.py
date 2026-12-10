"""Playable table endpoints.

The point of routing the game through the same analysis the dashboard uses is
that band 1 stops being something you fill in by hand. Villain's range comes
from `RangeTracker`, which inverts the bot's own policy, so the grid narrows as
they act and you can watch a read form rather than assert one.

Sessions live in memory. This is a local trainer, not a service; persistence
would be the wrong complexity to carry right now, and the decision log is
exportable on its own.
"""
from __future__ import annotations

import random
import threading
import time
import uuid
from dataclasses import dataclass, field

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engine.analysis import breakdown
from engine.equity import equity_vs_range
from engine.evaluator import best_five, describe
from engine.ranges import Range
from game import personas as personas_mod
from game.bots import RuleBot
from game.decisions import DecisionLog, _response, pot_fraction, score
from game.personas import ARCHETYPES, Persona
from game.range_inference import RangeTracker
from game.table import Stats, tally
from game.state import (Action, ActionType, Hand, InvalidAction,
                        Player, Street)

router = APIRouter(prefix="/api/game", tags=["game"])

HERO = 0

#: Sessions are in memory and nothing ever ends them, so without a cap the
#: process grows for the life of the server. Each table holds a ~1300-entry
#: posterior plus a full decision log.
MAX_TABLES = 64


@dataclass
class Table:
    """One seat at one table, plus everything learned so far."""

    id: str
    bots: list[RuleBot]
    names: list[str]
    starting_stack: int
    small_blind: int
    big_blind: int
    rng: random.Random
    quiz: bool = False
    hand: Hand | None = None
    hand_id: int = 0
    button: int = 0
    trackers: dict[int, RangeTracker] = field(default_factory=dict)
    log: DecisionLog = field(default_factory=DecisionLog)
    events: list[str] = field(default_factory=list)
    last_score: dict | None = None
    revealed: dict[str, list[str]] = field(default_factory=dict)
    #: Every state the hand passed through, for the replayer. Each frame keeps
    #: villain's posterior as it stood, so equity can be recomputed per step.
    frames: list[dict] = field(default_factory=list)
    replay_cache: dict | None = None
    #: Per-seat tracking stats across the session: the numbers a HUD shows.
    stats: list[Stats] = field(default_factory=list)
    seen_preflop: set[int] = field(default_factory=set)
    raised_preflop: set[int] = field(default_factory=set)
    showdown: dict | None = None
    touched: float = field(default_factory=time.monotonic)
    #: FastAPI runs sync endpoints in a threadpool, so two requests for the
    #: same table genuinely run at once. Every mutation below is a
    #: read-modify-write on shared state, and `score` and `RangeTracker.observe`
    #: additionally mutate `hand.current_bet` and `player.hole` in place and
    #: restore them in a finally -- an interleaved reader lands mid-mutation.
    #: Without this, four concurrent acts produced one success and three
    #: InvalidAction escapes surfacing as 500s.
    lock: threading.RLock = field(default_factory=threading.RLock,
                                  repr=False, compare=False)

    # ------------------------------------------------------------ hands

    def deal(self) -> None:
        players = [Player(n, self.starting_stack) for n in self.names]
        self.hand = Hand(players, button=self.button,
                         small_blind=self.small_blind,
                         big_blind=self.big_blind, rng=self.rng)
        self.hand_id += 1
        self.button = (self.button + 1) % len(self.names)
        self.events = []
        self.revealed = {}
        self.last_score = None
        self.frames = []
        self.replay_cache = None
        self.showdown = None
        self.seen_preflop, self.raised_preflop = set(), set()
        if not self.stats:
            self.stats = [Stats(n) for n in self.names]
        # one tracker per opponent, blind to hero's cards
        self.trackers = {
            seat: RangeTracker.uniform(dead=players[HERO].hole)
            for seat in range(len(self.names)) if seat != HERO
        }
        self._frame("blinds posted")
        self.run_bots()

    def run_bots(self) -> None:
        """Let every bot act until it is hero's turn or the hand is over."""
        h = self.hand
        guard = 0
        while h and not h.finished and h.to_act != HERO:
            seat = h.to_act
            action = self.bots[seat].act(h, h.players[seat])
            if seat in self.trackers:
                self.trackers[seat].observe(h, seat, action, self.bots[seat])
            street = h.street.name.lower()
            self.events.append(f"{street}: {h.players[seat].name} {action}")
            tally(self.stats[seat], h, seat, h.players[seat], action,
                  self.seen_preflop, self.raised_preflop)
            h.act(action)
            for t in self.trackers.values():
                if h.board:
                    t.remove(h.board)
            self._frame(f"{street}: {h.players[seat].name} {action}", actor=seat)
            guard += 1
            if guard > 200:
                raise RuntimeError("bots failed to yield the action")
        if h and h.finished:
            self._settle()

    def _settle(self) -> None:
        h = self.hand
        for st in self.stats:
            st.hands += 1
        winners = [p.name for p in h.players if p.stack > self.starting_stack]
        if len(h.in_hand) > 1:
            self.revealed = {p.name: [str(c) for c in p.hole] for p in h.in_hand}
            self.showdown = {
                "winners": winners,
                "hands": {
                    p.name: {
                        "name": describe(p.hole + h.board),
                        "best": [str(c) for c in best_five(p.hole + h.board)],
                    }
                    for p in h.in_hand
                },
            }
        else:
            self.showdown = {"winners": winners, "hands": {}}
        self._frame("showdown" if len(h.in_hand) > 1 else "hand over")
        for i, p in enumerate(h.players):
            delta = p.stack - self.starting_stack
            self.bots[i].observe_result(delta > 0, h.pot, self.starting_stack)

    # ------------------------------------------------------------ acting

    def hero_acts(self, action: Action) -> None:
        h = self.hand
        if not h or h.finished:
            raise HTTPException(400, "no hand in progress")
        if h.to_act != HERO:
            raise HTTPException(400, "it is not your turn")
        if not h.is_legal(action, h.players[HERO]):
            legal = h.legal_actions(h.players[HERO])
            bounds = h.raise_bounds(h.players[HERO])
            sized = (f", or any {bounds[0].value} from {bounds[1]} to {bounds[2]}"
                     if bounds else "")
            raise HTTPException(400, f"illegal action; legal: "
                                     f"{[str(a) for a in legal]}{sized}")

        # Score before the state moves on. Only quiz mode pays for the villain
        # policy sweep, which is the expensive half.
        villain = self.villain_seat()
        if villain is not None:
            rng = self.trackers[villain].to_range()
            sc = score(h, HERO, rng,
                       villain_seat=villain,
                       villain_bot=self.bots[villain] if self.quiz else None,
                       chosen=action)
            self.log.add(self.hand_id, h, HERO, sc,
                         self.trackers[villain].confidence)
            self.last_score = {
                "chosen": sc.chosen,
                "best": sc.best.action,
                "ev_gap": round(sc.ev_gap, 2),
                "verdict": sc.verdict,
                "equity": sc.equity,
                "options": [
                    {"action": o.action, "ev": round(o.ev, 2),
                     "fold_equity": o.fold_equity,
                     "equity_when_called": o.equity_when_called,
                     "reraise": o.reraise,
                     "pot_fraction": o.pot_fraction}
                    for o in sorted(sc.options, key=lambda o: -o.ev)
                ],
            }

        street = h.street.name.lower()
        self.events.append(f"{street}: you {action}")
        tally(self.stats[HERO], h, HERO, h.players[HERO], action,
              self.seen_preflop, self.raised_preflop)
        h.act(action)
        for t in self.trackers.values():
            if h.board:
                t.remove(h.board)
        self._frame(f"{street}: you {action}", actor=HERO)
        self.run_bots()

    def villain_seat(self) -> int | None:
        """The opponent hero is playing against right now.

        Everything that reads one villain -- scoring, the dashboard, the size
        hint, the replay -- asks here. It used to take the first opponent
        picked, folded or not: three-handed against a nit and a station, 109
        of 157 hero decisions were scored against a nit who had already
        folded. Now: of the opponents still in the hand, the one with the most
        in this street (the bet hero faces), and on a tie the first in seat
        order. None once every opponent has folded.
        """
        h = self.hand
        live = [s for s in self.trackers if not h.players[s].folded]
        if not live:
            return None
        return max(live, key=lambda s: (h.players[s].committed, -s))

    # ------------------------------------------------------------ replay

    def _frame(self, label: str, actor: int | None = None) -> None:
        """Record the hand as it stands now. Cheap: no equity here."""
        h = self.hand
        seat = self.villain_seat()
        tracker = self.trackers.get(seat) if seat is not None else None
        self.frames.append({
            "label": label,
            "actor": actor,
            "street": h.street.name,
            "board": [str(c) for c in h.board],
            "pot": h.pot,
            "to_act": h.to_act if not h.finished else None,
            "seats": [{"stack": p.stack, "committed": p.committed,
                       "folded": p.folded, "all_in": p.all_in}
                      for p in h.players],
            "_range": tracker.to_range() if tracker else None,
            "confidence": tracker.confidence if tracker else 0.0,
        })
        self.replay_cache = None

    def recent_steps(self) -> list[dict]:
        """The frames since hero last acted (hero's own action included).

        One request can carry several bot actions and a new street; the table
        plays these back one at a time instead of jumping to the end.
        """
        start = 0
        for i in range(len(self.frames) - 1, -1, -1):
            if self.frames[i]["actor"] == HERO:
                start = i
                break
        return [{k: v for k, v in f.items() if not k.startswith("_")}
                | {"equity": None} for f in self.frames[start:]]

    def replay(self) -> dict:
        """Every frame of the current hand, with hero's equity at each.

        Equity is computed here rather than as the hand is played, so the
        cost lands only when someone opens the replayer, and once per hand.
        """
        if self.replay_cache is not None:
            return self.replay_cache
        h = self.hand
        hero = h.players[HERO]
        out = []
        for f in self.frames:
            rng = f["_range"]
            eq = None
            if rng is not None:
                live = rng.blocked_by(hero.hole + [c for c in h.board
                                                   if str(c) in f["board"]])
                if len(live):
                    board = [c for c in h.board if str(c) in f["board"]]
                    eq = equity_vs_range(hero.hole, live, board,
                                         samples=4000, seed=17).equity
            out.append({k: v for k, v in f.items() if not k.startswith("_")}
                       | {"equity": eq})
        self.replay_cache = {"hand_id": self.hand_id,
                             "hero": [str(c) for c in hero.hole],
                             "frames": out}
        return self.replay_cache

    def preview(self, amount: int) -> dict:
        """How villain's range would answer a raise to `amount`, without acting."""
        h = self.hand
        if not h or h.finished or h.to_act != HERO:
            raise HTTPException(400, "not your turn")
        hero = h.players[HERO]
        bounds = h.raise_bounds(hero)
        if not bounds or not bounds[1] <= amount <= bounds[2]:
            raise HTTPException(400, "size out of bounds")
        seat = self.villain_seat()
        if seat is None:
            raise HTTPException(400, "no opponent to ask")
        rng = self.trackers[seat].to_range()
        resp = _response(h, hero, h.players[seat], self.bots[seat], amount, rng)
        eq_called = (equity_vs_range(hero.hole, resp.calls, h.board,
                                     samples=4000, seed=17).equity
                     if len(resp.calls) else None)
        return {"amount": amount, "fold": resp.fold, "continue": 1.0 - resp.fold,
                "call": resp.call, "reraise": resp.reraise,
                "equity_when_called": eq_called,
                "pot_fraction": pot_fraction(h, hero, amount)}

    # ------------------------------------------------------------ readout

    def villain_range(self) -> tuple[Range, float, int]:
        seat = self.villain_seat()
        if seat is None:
            return Range.full(), 0.0, 0
        t = self.trackers[seat]
        return t.to_range(), t.confidence, t.observations

    def analysis(self) -> dict | None:
        """The four bands, computed against the *inferred* range.

        This is what makes the grid something you watch rather than something
        you fill in: it is villain's own policy, inverted. Only computed on
        hero's turn with a board out, which is the only moment it is read and
        keeps the cost off every bot action.
        """
        h = self.hand
        if h is None or h.finished or h.to_act != HERO or not h.board:
            return None
        rng, confidence, seen = self.villain_range()
        if not len(rng):
            return None

        hero = h.players[HERO]
        bd = breakdown(hero.hole, rng, h.board)
        # No blocker panel here, deliberately. The tracker's prior already
        # excludes hero's cards, so their blocking effect is baked into the
        # posterior; reporting it again would double-count it. Blockers stay
        # meaningful on /api/analyze, where the user supplies a range that does
        # not know hero's cards.
        return {
            "equity": {
                "value": bd.aggregate.equity,
                "method": bd.aggregate.method,
                "ci": bd.aggregate.ci,
                "trials": bd.aggregate.trials,
            },
            "categories": bd.category_counts(),
            "crushing": bd.crushing(),
            "crushed_by": bd.crushed_by(),
            "grid": rng.to_grid(),
            "survival": rng.survival_grid(hero.hole + h.board),
            "combos_after": float(len(rng)),
            "distribution": [
                {"combo": c.label, "equity": c.equity, "weight": c.weight,
                 "villain_hand": c.villain_hand}
                for c in bd.sorted_curve
            ],
            "confidence": confidence,
            "observations": seen,
        }

    def snapshot(self) -> dict:
        h = self.hand
        if h is None:
            raise HTTPException(400, "no hand dealt yet")
        hero = h.players[HERO]
        rng, confidence, seen = self.villain_range()
        return {
            "table_id": self.id,
            "hand_id": self.hand_id,
            "quiz": self.quiz,
            "street": h.street.name,
            "finished": h.finished,
            "your_turn": (not h.finished) and h.to_act == HERO,
            "hero": [str(c) for c in hero.hole],
            "board": [str(c) for c in h.board],
            "pot": h.pot,
            "to_call": max(0, h.current_bet - hero.committed),
            "button": h.button,
            "blinds": [self.small_blind, self.big_blind],
            "seats": [
                {
                    "name": p.name,
                    "stack": p.stack,
                    "committed": p.committed,
                    "folded": p.folded,
                    "all_in": p.all_in,
                    "is_hero": i == HERO,
                    "persona": self.bots[i].persona.name if i != HERO else None,
                    "to_act": (not h.finished) and h.to_act == i,
                    "hud": _hud(self.stats[i]) if self.stats else None,
                }
                for i, p in enumerate(h.players)
            ],
            "raise_bounds": (
                (lambda b: {"type": b[0].value, "min": b[1], "max": b[2]})(
                    h.raise_bounds(hero))
                if not h.finished and h.to_act == HERO
                and h.raise_bounds(hero) else None),
            "legal": [
                {"type": a.type.value, "amount": a.amount, "label": str(a)}
                for a in (h.legal_actions(hero) if not h.finished
                          and h.to_act == HERO else [])
            ],
            "events": self.events[-12:],
            "revealed": self.revealed,
            "showdown": self.showdown if h.finished else None,
            "steps": self.recent_steps(),
            "range": {
                "text": f"inferred from {seen} action(s)",
                "seat": (h.players[v].name if (v := self.villain_seat()) is not None
                         else None),
                "confidence": confidence,
                "observations": seen,
                "combos": len(rng),
            },
            "analysis": self.analysis(),
            "last_score": self.last_score,
            "session": {
                "decisions": len(self.log.records),
                "chips_lost": round(self.log.total_lost, 1),
                "verdicts": self.log.by_verdict(),
            },
        }


TABLES: dict[str, Table] = {}


class NewTable(BaseModel):
    opponents: list[str] = Field(default_factory=lambda: ["tag", "station"])
    starting_stack: int = 200
    small_blind: int = 1
    big_blind: int = 2
    quiz: bool = False
    seed: int | None = None


class ActRequest(BaseModel):
    table_id: str
    type: str
    amount: int = 0


def _table(table_id: str) -> Table:
    t = TABLES.get(table_id)
    if t is None:
        raise HTTPException(404, "unknown table; start a new one")
    t.touched = time.monotonic()
    return t


def _evict() -> None:
    """Drop the least recently touched tables once over the cap."""
    while len(TABLES) > MAX_TABLES:
        oldest = min(TABLES.values(), key=lambda t: t.touched)
        TABLES.pop(oldest.id, None)


@router.post("/new")
def new_table(req: NewTable) -> dict:
    unknown = [o for o in req.opponents if o not in ARCHETYPES]
    if unknown:
        raise HTTPException(400, f"unknown persona(s): {unknown}")
    if not 1 <= len(req.opponents) <= 5:
        raise HTTPException(400, "between one and five opponents")

    rng = random.Random(req.seed)
    # Hero's seat carries a placeholder bot so indices line up; it never acts.
    bots = [RuleBot(ARCHETYPES["tag"], random.Random(rng.randrange(1 << 30)))]
    names = ["you"]
    for i, kind in enumerate(req.opponents):
        # sampled per game, so no two sessions face the same maniac
        bots.append(RuleBot(personas_mod.sample(rng, kind),
                            random.Random(rng.randrange(1 << 30))))
        names.append(f"{kind}-{i + 1}")

    t = Table(id=uuid.uuid4().hex[:12], bots=bots, names=names,
              starting_stack=req.starting_stack, small_blind=req.small_blind,
              big_blind=req.big_blind, rng=rng, quiz=req.quiz)
    TABLES[t.id] = t
    _evict()
    with t.lock:
        t.deal()
        return t.snapshot()


@router.get("/state")
def state(table_id: str) -> dict:
    t = _table(table_id)
    with t.lock:
        return t.snapshot()


@router.post("/act")
def act(req: ActRequest) -> dict:
    t = _table(req.table_id)
    try:
        kind = ActionType(req.type)
    except ValueError:
        raise HTTPException(400, f"unknown action type {req.type!r}") from None
    with t.lock:
        try:
            t.hero_acts(Action(kind, req.amount))
        except InvalidAction as exc:
            # A rejected action is the caller's mistake, not a server fault.
            # These used to escape the handler as 500s when two requests raced.
            raise HTTPException(400, str(exc)) from exc
        return t.snapshot()


@router.post("/next")
def next_hand(table_id: str) -> dict:
    t = _table(table_id)
    with t.lock:
        if t.hand and not t.hand.finished:
            raise HTTPException(400, "finish the current hand first")
        t.deal()
        return t.snapshot()


@router.get("/replay")
def replay(table_id: str) -> dict:
    t = _table(table_id)
    with t.lock:
        if t.hand is None:
            raise HTTPException(400, "no hand dealt yet")
        return t.replay()


class PreviewRequest(BaseModel):
    table_id: str
    amount: int


@router.post("/preview")
def preview(req: PreviewRequest) -> dict:
    t = _table(req.table_id)
    with t.lock:
        return t.preview(req.amount)


def _hud(st: Stats) -> dict:
    """The classic three: how often they play, raise first, and bet vs call."""
    return {
        "hands": st.hands,
        "vpip": st.vpip_hands / st.hands if st.hands else None,
        "pfr": st.pfr_hands / st.hands if st.hands else None,
        "af": (st.postflop_bets / st.postflop_calls
               if st.postflop_calls else None),
    }


@router.get("/log")
def log(table_id: str) -> dict:
    t = _table(table_id)
    with t.lock:
        return _log_payload(t)


def _log_payload(t: Table) -> dict:
    return {
        "decisions": [r.as_dict() for r in t.log.records],
        "chips_lost": round(t.log.total_lost, 2),
        "verdicts": t.log.by_verdict(),
        "worst": [r.as_dict() for r in t.log.worst(5)],
        "by_street": t.log.leaks_by("street"),
        "by_position": t.log.leaks_by("in_position"),
    }
