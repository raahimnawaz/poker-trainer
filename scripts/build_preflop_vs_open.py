"""Add each starting hand's equity against a typical opening range.

The bots' preflop entry decision reads percentile against a *random* hand,
which says nothing about price. Facing a raise, what matters is whether a hand
has the equity to pay for the call against the hands that raise. This adds
that number, `vs_open`, to data/preflop_equity.json: each class's equity
against the top OPEN_SHARE of starting hands, weighted by combos.

It extends the existing table rather than rebuilding it. The original script
seeds by hash(label), which Python randomises per process, so a rebuild would
nudge every percentile and with it every bot threshold. Seeds here are fixed.

    python scripts/build_preflop_vs_open.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.equity import equity_vs_range          # noqa: E402
from engine.ranges import Range, cell_combos, cell_label  # noqa: E402

SAMPLES = 20_000
OPEN_SHARE = 0.20     # a typical open: about the top fifth of hands
PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "data", "preflop_equity.json")


def _cells() -> dict[str, tuple[int, int]]:
    out = {}
    for r in range(13):
        for c in range(13):
            out.setdefault(cell_label(r, c), (r, c))
    return out


def opening_range(ranked: list[str]) -> tuple[Range, list[str]]:
    """The strongest classes, by equity vs random, up to OPEN_SHARE of combos."""
    cells = _cells()
    picked, combos = [], {}
    for label in ranked:
        cs = cell_combos(*cells[label])
        picked.append(label)
        for c in cs:
            combos[c] = 1.0
        if len(combos) >= OPEN_SHARE * 1326:
            break
    return Range(combos, label=f"top {OPEN_SHARE:.0%}"), picked


def main() -> None:
    with open(PATH, encoding="utf-8") as fh:
        table = json.load(fh)
    opener, picked = opening_range(table["ranked"])
    cells = _cells()

    started = time.perf_counter()
    vs_open: dict[str, float] = {}
    for label in table["ranked"]:
        hero = list(cell_combos(*cells[label])[0])
        res = equity_vs_range(hero, opener, [], samples=SAMPLES,
                              seed=zlib.crc32(label.encode()) & 0xFFFF)
        vs_open[label] = round(res.equity, 5)

    table["vs_open"] = vs_open
    table["vs_open_method"] = (
        f"monte carlo vs the top {OPEN_SHARE:.0%} of hands by combos "
        f"({len(opener)} combos: {', '.join(picked)}), {SAMPLES} samples")
    with open(PATH, "w", encoding="utf-8") as fh:
        json.dump(table, fh, indent=1)

    print(f"wrote vs_open for {len(vs_open)} classes in "
          f"{time.perf_counter() - started:.1f}s; opening range {len(opener)} combos")
    for k in ("AA", "KK", "QQ", "AKs", "AKo", "TT", "77", "AJo", "KQo", "22", "T9s", "72o"):
        print(f"  {k:<4} {vs_open[k]:.3f}")


if __name__ == "__main__":
    main()
