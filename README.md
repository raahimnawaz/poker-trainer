# Poker Trainer

A playable No-Limit Hold'em trainer with a live decision dashboard: not just
*what* your equity is, but *why* — which combos you beat, which cards you need,
and what the pot is offering you.

## Status

**Phase 1 (engine core) complete.** 27 tests passing.

| Module | Does |
|---|---|
| `engine/cards.py` | Card primitives, parsing, deck |
| `engine/evaluator.py` | The single point of contact with eval7 |
| `engine/equity.py` | Exact enumeration and unbiased Monte Carlo with a CI |
| `engine/ranges.py` | Weighted ranges, 13x13 grid |
| `engine/metrics.py` | Pot odds, EV, MDF, alpha, SPR, bluff ratios |
| `engine/analysis.py` | Per-combo breakdown, runout map, outs, blockers |
| `dashboard.py` | Terminal rendering of all four bands |

Not yet built: game state machine, bots, web UI, player modelling, CFR.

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

See `docs/eval7-findings.md` for measured performance and two silent
correctness traps in eval7's convenience API that the engine works around.

## Tests

```bash
.venv/Scripts/python -m pytest -q
```
