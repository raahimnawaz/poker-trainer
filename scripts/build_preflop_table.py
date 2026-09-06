"""Generate the preflop hand-strength table used by the bots.

Computes each of the 169 starting-hand classes' equity against a uniformly
random opponent hand, then writes both the equity and the resulting percentile
rank to data/preflop_equity.json.

Derived from this project's own engine rather than a published chart or a
heuristic like the Chen formula, so the bots' notion of hand strength and the
dashboard's notion of equity cannot drift apart.

    python scripts/build_preflop_table.py
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.equity import equity_vs_range          # noqa: E402
from engine.ranges import GRID_RANKS, Range, cell_combos, cell_label  # noqa: E402

SAMPLES = 20_000
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "data", "preflop_equity.json")


def main() -> None:
    random_hand = Range.full()
    rows: dict[str, float] = {}

    started = time.perf_counter()
    for r in range(13):
        for c in range(13):
            label = cell_label(r, c)
            if label in rows:
                continue
            # one representative combo per class; suits are interchangeable
            # preflop against a uniformly random opponent
            hero = list(cell_combos(r, c)[0])
            res = equity_vs_range(hero, random_hand, [],
                                  samples=SAMPLES, seed=hash(label) & 0xFFFF)
            rows[label] = round(res.equity, 5)
            print(f"  {label:<4} {res.equity:.3%}", flush=True)

    order = sorted(rows, key=lambda k: -rows[k])
    percentile = {k: round(1.0 - i / (len(order) - 1), 5)
                  for i, k in enumerate(order)}

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump({
            "generated_by": "scripts/build_preflop_table.py",
            "method": f"monte carlo vs a uniformly random hand, {SAMPLES} samples",
            "equity": rows,
            "percentile": percentile,
            "ranked": order,
        }, fh, indent=1)

    took = time.perf_counter() - started
    print(f"\nwrote {OUT} ({len(rows)} classes, {took:.1f}s)")
    print("strongest:", ", ".join(order[:8]))
    print("weakest:  ", ", ".join(order[-8:]))


if __name__ == "__main__":
    main()
