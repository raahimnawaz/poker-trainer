"""HTTP API for the dashboard.

One endpoint does the analysis. `POST /analyze` returns every number the four
bands render in a single payload, so the bands cannot disagree with each other
about equity -- they are all reading one computation.

Every equity figure carries how it was produced (`exact` or `sampled`, with a
confidence interval when sampled). The UI is expected to show that, not hide
it.
"""
from __future__ import annotations

import functools
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, HTTPException                    # noqa: E402
from fastapi.middleware.cors import CORSMiddleware            # noqa: E402
from pydantic import BaseModel, Field                         # noqa: E402

from engine import metrics                                    # noqa: E402
from engine.analysis import blocker_report, breakdown, runout_map  # noqa: E402
from engine.cards import cards                                # noqa: E402
from engine.ranges import Range, cell_label                   # noqa: E402

from .game import router as game_router                       # noqa: E402

app = FastAPI(title="Poker Trainer", version="0.4.0")

# The dev frontend runs on a different port; production serves both from here.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ------------------------------------------------------------ schema

class AnalyzeRequest(BaseModel):
    hero: str = Field(..., description="two cards, e.g. 'As Kd'")
    board: str = Field("", description="three to five cards, empty preflop")
    range: str = Field("22+,A2s+,KTs+,QTs+,JTs,ATo+,KQo",
                       description="villain range in standard notation")
    pot: float = 150.0
    to_call: float = 50.0
    stack: float = 500.0
    runouts: bool = Field(True, description="include the heat map (adds ~200ms)")


class Equity(BaseModel):
    value: float
    win: float
    tie: float
    method: str
    ci: float
    ci_low: float
    ci_high: float
    trials: int


class ComboRow(BaseModel):
    combo: str
    weight: float
    equity: float
    villain_hand: str


class RunoutRow(BaseModel):
    card: str
    equity: float
    delta: float
    is_out: bool
    is_disaster: bool


# ------------------------------------------------------------ cache

@functools.lru_cache(maxsize=256)
def _analyze(hero_s: str, board_s: str, range_s: str, want_runouts: bool):
    """Everything that depends only on cards, cached. Pot sizes are applied
    afterwards, so moving a bet slider does not recompute equity."""
    hero, board = cards(hero_s), cards(board_s)
    if len(hero) != 2:
        raise ValueError("hero needs exactly two cards")
    if len(board) not in (0, 3, 4, 5):
        raise ValueError("board must have 0, 3, 4 or 5 cards")
    dupes = [str(c) for c in hero + board]
    if len(set(dupes)) != len(dupes):
        raise ValueError("the same card appears twice")

    rng = Range.from_string(range_s)

    timings: dict[str, float] = {}
    t = time.perf_counter()
    bd = breakdown(hero, rng, board)
    timings["breakdown"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    bl = blocker_report(hero, rng, board)
    timings["blockers"] = (time.perf_counter() - t) * 1000

    rm = None
    if want_runouts and len(board) < 5:
        t = time.perf_counter()
        rm = runout_map(hero, rng, board)
        timings["runouts"] = (time.perf_counter() - t) * 1000

    return bd, bl, rm, rng, timings


# ------------------------------------------------------------ routes

app.include_router(game_router)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "version": app.version}


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest) -> dict:
    try:
        bd, bl, rm, rng, timings = _analyze(
            req.hero.strip(), req.board.strip(), req.range.strip(), req.runouts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    agg = bd.aggregate
    streets_to_come = max(0, (5 - len(cards(req.board))) if req.board else 2)
    outs = rm.out_count if rm else 0
    d = metrics.decision(agg.equity, req.pot, req.to_call, req.stack)

    pot_before = max(0.0, req.pot - req.to_call)
    return {
        "hero": [str(c) for c in cards(req.hero)],
        "board": [str(c) for c in cards(req.board)],
        "equity": Equity(
            value=agg.equity, win=agg.win, tie=agg.tie, method=agg.method,
            ci=agg.ci, ci_low=agg.ci_low, ci_high=agg.ci_high,
            trials=agg.trials).model_dump(),
        "range": {
            "text": rng.label,
            "grid": rng.to_grid(),
            "survival": rng.survival_grid(cards(req.hero) + cards(req.board)),
            "combos_before": bl.combos_before,
            "combos_after": bl.combos_after,
            "fraction_removed": bl.fraction_removed,
            "categories": bd.category_counts(),
            "crushing": bd.crushing(),
            "crushed_by": bd.crushed_by(),
        },
        "blockers": {
            "per_card": bl.removed,
            "categories": bl.categories,
        },
        "distribution": [
            ComboRow(combo=c.label, weight=c.weight, equity=c.equity,
                     villain_hand=c.villain_hand).model_dump()
            for c in bd.sorted_curve
        ],
        "decision": {
            "required": d.required,
            "pot_odds": d.pot_odds,
            "ev_call": d.ev_call,
            "ev_fold": d.ev_fold,
            "mdf": d.mdf,
            "alpha": d.alpha,
            "spr": d.spr,
            "margin": d.margin,
            "best_action": d.best_action,
            "bluff_to_value": (metrics.bluff_to_value(pot_before, req.to_call)
                               if req.to_call > 0 else None),
            "shortcut": {
                "outs": outs,
                "streets": streets_to_come,
                "estimate": metrics.rule_of_2_and_4(outs, streets_to_come),
                "error": (metrics.rule_of_2_and_4(outs, streets_to_come)
                          - agg.equity),
            },
        },
        "runouts": [
            RunoutRow(card=c.card, equity=c.equity, delta=c.delta,
                      is_out=c.is_out, is_disaster=c.is_disaster).model_dump()
            for c in rm.cards
        ] if rm else [],
        "outs": outs,
        "ahead": (rm.current > 0.5) if rm else (agg.equity > 0.5),
        "timings_ms": {k: round(v, 1) for k, v in timings.items()},
    }


@app.get("/api/grid")
def grid() -> dict:
    """The 13x13 cell labels, so the UI does not reimplement the convention."""
    return {"cells": [[cell_label(r, c) for c in range(13)] for r in range(13)]}


# ------------------------------------------------------------ the UI

# Serve the built frontend from this process so `python run.py` is one command
# on one port. Mounted last so every /api route is matched first, and only when
# a build exists -- in dev the UI is served by Vite on its own port instead.
_DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "web", "dist")
if os.path.isdir(_DIST):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="ui")
