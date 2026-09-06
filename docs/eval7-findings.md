# eval7: what is safe to use, and what is not

Measured on this machine (Windows 10, Python 3.11.9, eval7 0.1.11, cp311
win_amd64 wheel) while building the engine. Recorded because two of these are
silent correctness traps rather than performance notes.

## Use only `eval7.evaluate`

`evaluate(cards)` is correct and fast, and it is the engine's single dependency
on the library (via `engine/evaluator.py`). `eval7.HandRange` string parsing is
also correct and is used by `engine/ranges.py`. Everything else is avoided.

## Trap 1: `py_hand_vs_range_exact` does not enumerate runouts

It only compares hands on a **complete five-card board**. Given an incomplete
board it silently returns a number anyway:

```
py_hand_vs_range_exact(AsAh, HandRange("KK"), [])   -> 1.0
```

AA against KK preflop is not 100%. With no board it appears to just compare the
two holdings directly, and AA outranks KK, so it reports certainty. On a
complete board it is correct (royal flush -> 1.0, board-plays -> 0.5).

The failure is silent, which is what makes it dangerous.

## Trap 2: `py_hand_vs_range_monte_carlo` is biased, not merely noisy

```
py_hand_vs_range_monte_carlo(AsAh, HandRange("KK"), [], 1_000_000)  -> 0.8333
true value by full enumeration of all 1,712,304 boards               -> 0.8264
```

At one million samples the standard error is about 0.04%, so a 0.7 point gap is
roughly seventeen standard errors out. That is bias, not variance, and more
samples will not fix it. eval7's own source hints at the cause -- a comment in
`py_all_hands_vs_range` notes that opponent hands are iterated in a fixed order
rather than randomised.

The engine therefore implements its own sampling in `engine/equity.py`, and
`tests/test_equity.py` asserts that the resulting confidence intervals actually
cover the exact answer.

## Ground truth established for fixtures

By full enumeration over `eval7.evaluate`:

| Spot | Equity | Boards |
|---|---|---|
| `AsAh` vs `KsKh` preflop | 82.6366% | 1,712,304 |
| `AA` vs `KK`, averaged over all 36 suit pairings | 81.9461% | 36 x 1,712,304 |
| `AA` vs `KK`, range across suit configurations | 81.2555% .. 82.6366% | |
| `AsKs` vs `QhQd` preflop | 46.2145% | 1,712,304 |
| `AsKs` vs `QhQd` on `7s2s9h` | 54.1414% | 990 |

**Suit configuration matters more than people expect.** The familiar "AA vs KK
is about 82%" is the suit-averaged figure. A fixture test that does not pin the
suits is testing nothing, since the true answer moves by 1.4 points across
configurations. Every fixture in the test suite pins them.

## Performance, measured

`evaluate()` alone: **1.83M 7-card evaluations/sec** — not the ~10M sometimes
quoted, because each call crosses the Python/C boundary. The C core is fast;
the per-call overhead dominates.

Engine timings after optimisation (bitmask conflict tests, precomputed
cumulative weights, hero evaluated once per runout):

| Operation | Time |
|---|---|
| River vs 374-combo range, exact | 1 ms |
| Turn vs 374-combo range, exact | 9 ms |
| Flop vs 374-combo range, exact | 195 ms |
| Flop vs 34-combo range, exact | 14 ms |
| Preflop vs 374-combo range, 50k samples | 258 ms |
| Full flop breakdown (per-combo curve + aggregate) | 76 ms |
| Runout heat map on the flop (47 cards) | 225 ms |

Two things mattered far more than expected:

* `random.choices(hands, weights=w)` re-accumulates its weight list on **every
  call** — 417 ms of a 1130 ms Monte Carlo. Precomputed cumulative weights plus
  `bisect` do the same job in 11 ms, a 38x saving.
* Conflict tests written as `set(str(c) for c in ...)` intersections were a
  large share of the exact path. 52-bit masks replaced them.

At 400k (runout x combo) pairs, exact enumeration is *cheaper* than a
50k-sample Monte Carlo and carries no error, so `EXACT_BUDGET` sits above the
typical flop workload rather than below it.
