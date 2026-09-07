# Poker Trainer

A playable No-Limit Hold'em trainer with a live decision dashboard: not just
*what* your equity is, but *why* — which combos you beat, which cards you need,
and what the pot is offering you.

## Status

**Phases 1-4 complete.** 96 tests passing. Playable table with a live dashboard.

| Module | Does |
|---|---|
| `engine/cards.py` | Card primitives, parsing, deck |
| `engine/evaluator.py` | The single point of contact with eval7 |
| `engine/equity.py` | Exact enumeration and unbiased Monte Carlo with a CI |
| `engine/ranges.py` | Weighted ranges, 13x13 grid |
| `engine/metrics.py` | Pot odds, EV, MDF, alpha, SPR, bluff ratios |
| `engine/analysis.py` | Per-combo breakdown, runout map, outs, blockers |
| `engine/analysis.py` | Per-combo breakdown, runout map, outs, blockers |
| `game/state.py` | NLHE state machine: betting, side pots, showdown |
| `game/personas.py` | Persona parameter space and named archetypes |
| `game/strength.py` | Fast hand strength for bot decisions |
| `game/bots.py` | Persona-driven rule-based policy |
| `game/table.py` | Session runner and tracking statistics |
| `dashboard.py` | Terminal rendering of all four bands |
| `api/main.py` | FastAPI: one /analyze endpoint returning every band |
| `game/range_inference.py` | Posterior over villain's holding, from their own policy |
| `game/decisions.py` | EV of every option, plus the decision log |
| `api/game.py` | Playable table endpoints |
| `web/` | Vite + React: play mode, analyse mode, styleguide |

Not yet built: the learned opponent model, the leak detector, CFR.

## The idea

Villain's range is **not something you type**. Their policy is a known
function, so the range consistent with their actions is computable: for each
of the 1326 combos, ask what probability they would have assigned to the action
they took, and weight the holding by it. The grid narrows as they act, and the
confidence readout says how much of a read you have actually earned -- six
passive actions yield about 2%, three aggressive ones nine times that.

Fold equity is computed the same way. Most tools give you a slider and ask how
often you think villain folds; here the answer is available, along with the
range that *continues*, which is what a raise actually has to beat.

## Running it

Two processes. API:

```bash
.venv/Scripts/python -m uvicorn api.main:app --port 8000 --reload
```

Dashboard, from `web/`:

```bash
npm install && npm run dev
```

Then open http://localhost:5173 . The header has a **styleguide** button that
renders every design token on one page.

Self-play, 3000 hands across six seats, ~1.5ms per hand:

```
seat  persona      VPIP  entry  (cfg)    PFR  (cfg)    AF   bb/100
P0    nit          16%    17%    16%     6%     6%  0.64    172.0
P1    tag          21%    22%    23%    18%    22%  0.75    202.2
P2    lag          38%    40%    37%    24%    28%  1.19    233.4
P3    station      43%    45%    43%     9%     7%  0.52   -335.6
P4    maniac       65%    69%    67%    34%    40%  1.24   -351.2
```

Measured behaviour tracks the configured parameters, which is what makes these
personas usable as ground truth for opponent modelling later. The bb/100
figures are large because these bots are highly exploitable against each
other; they are not a realistic win rate.

## Try it

```bash
.venv/Scripts/python dashboard.py "As Kd" "Qh 7s 2c" --range "22+,ATs+,AQo+" --pot 150 --call 50
```

## Design notes

**Every number says how it was produced.** Equity carries `exact` or `sampled`,
and sampled results carry a 95% confidence interval. A dashboard that reports a
noisy estimate as a hard number is the main way a tool like this lies to you.

**Outs are not computed separately.** An out is a card in the runout map whose
resulting equity crosses 50%, so the outs count and the heat map can never
disagree.

**The equity distribution and the aggregate are one enumeration.** `breakdown`
accumulates per-combo results in a single pass and derives the aggregate as
their weighted mean, rather than walking every (runout, combo) pair twice.

**Personas are vectors, not categories.** Named archetypes are regions of a
continuous parameter space, and each bot samples its own point. A model trained
against four fixed opponents would learn four-way classification; against a
continuum it has to learn the mapping from parameters to behaviour. Since we
generate the vector, it is known ground truth.

**Bot policies are inspectable.** `RuleBot.action_probabilities` returns the
full distribution rather than just a sampled action, so range inference can
invert it and ask which holdings would have taken the observed action.

**One request, one source of truth.** `POST /api/analyze` returns every number
the four bands render, so they cannot disagree about equity. Card-dependent work
is cached separately from pot sizes, so moving a bet slider costs 10ms rather
than recomputing equity.

**Chart colour was computed, not chosen.** The diverging scale is blue/red, not
the obvious green/red: measured against this app's surface, green/red scored a
colourblind separation of ΔE 12.0 against blue/red's 27.8. See
`docs/design.md`.

See `docs/eval7-findings.md` for measured performance and two silent
correctness traps in eval7's convenience API that the engine works around, and
`docs/design.md` for the design system.

## Tests

```bash
.venv/Scripts/python -m pytest -q
```
