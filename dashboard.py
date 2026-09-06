"""Terminal rendering of the four dashboard bands.

This is the reference implementation of what the web UI will show. Keeping a
text version means the engine can be checked end to end without a browser, and
it forces every number to be explainable in one line.

    python dashboard.py "As Kd" "Qh 7s 2c" --range "22+,ATs+,AQo+" --pot 150 --call 50
"""
from __future__ import annotations

import argparse
import sys

# Windows consoles default to cp1252, which cannot encode the box-drawing and
# block characters the bands are built from. Ask for UTF-8 and fall back to
# plain ASCII if the terminal refuses.
try:
    sys.stdout.reconfigure(encoding="utf-8")
    UNICODE_OK = True
except (AttributeError, OSError):       # pragma: no cover - depends on terminal
    UNICODE_OK = False

from engine import metrics
from engine.analysis import blocker_report, breakdown, runout_map
from engine.cards import cards
from engine.ranges import GRID_RANKS, Range, cell_label

NL = chr(10)
WIDTH = 74
HLINE = "─" if UNICODE_OK else "-"
SHADES = ("█", "▓", "▒", "░") if UNICODE_OK else ("#", "+", ":", ".")


def rule(title: str = "") -> None:
    if title:
        print(NL + HLINE * 2 + f" {title} "
              + HLINE * (WIDTH - len(title) - 4))
    else:
        print(HLINE * WIDTH)


def band1(rng: Range, bd, bl) -> None:
    rule("1. WHO THEY ARE")
    print(f"   range      {rng.label or 'custom'}")
    print(f"   combos     {bl.combos_before:.0f} possible "
          f"-> {bl.combos_after:.0f} after your blockers "
          f"({bl.fraction_removed:.0%} removed)")
    cats = bd.category_counts()
    line = "   holdings   " + "  ".join(
        f"{k} {v:.0f}" for k, v in list(cats.items())[:6])
    print(line)
    print("   blockers   " + ", ".join(
        f"{c} kills {n:.0f} combos" for c, n in bl.removed.items() if n))


def band2(bd) -> None:
    rule("2. HOW YOU COMPARE")
    agg = bd.aggregate
    eq = agg.equity
    print(f"\n        {eq:>6.1%}   equity        [{agg.method}"
          + (f", +/-{agg.ci:.2%}]" if agg.method == "sampled" else "]"))
    print(f"                 crushing {bd.crushing():.0%} of their range,"
          f" crushed by {bd.crushed_by():.0%}\n")

    curve = bd.sorted_curve
    print("   equity vs each combo, worst to best:")
    buckets = 30
    step = max(1, len(curve) // buckets)
    line = ""
    for i in range(0, len(curve), step):
        v = curve[i].equity
        line += (SHADES[0] if v > 0.75 else SHADES[1] if v > 0.5
                 else SHADES[2] if v > 0.25 else SHADES[3])
    print("   " + line)
    print(f"   worst: {curve[0].label} ({curve[0].villain_hand}, {curve[0].equity:.0%})"
          f"   best: {curve[-1].label} ({curve[-1].villain_hand}, {curve[-1].equity:.0%})")


def band3(eq: float, pot: float, to_call: float, stack: float, outs: int,
          streets: int) -> None:
    rule("3. WHAT TO DO")
    d = metrics.decision(eq, pot, to_call, stack)
    verdict = "CALL" if d.best_action == "call" else d.best_action.upper()
    print(f"   pot odds   {d.pot_odds}  -> need {d.required:.1%}, "
          f"you have {d.equity:.1%}   -> {verdict} ({d.margin:+.1%})")
    print(f"   EV         call {d.ev_call:+.1f} chips     fold 0.0")
    print(f"   MDF        {d.mdf:.1%} of their range must continue "
          f"(alpha {d.alpha:.1%})")
    if to_call > 0:
        pot_before = pot - to_call
        print(f"   balance    a bet this size wants "
              f"{metrics.bluff_to_value(pot_before, to_call)} bluffs to value")
    print(f"   SPR        {d.spr:.1f}")
    approx = metrics.rule_of_2_and_4(outs, streets)
    if outs:
        print(f"   shortcut   rule of {'4' if streets >= 2 else '2'}: "
              f"{outs} outs -> {approx:.0%}   (exact {eq:.1%}, "
              f"off by {approx - eq:+.1%})")


def band4(rm) -> None:
    rule("4. WHAT YOU'RE HOPING FOR")
    # An out is a card that crosses 50%. When hero is already ahead there are
    # none by definition, which is correct but reads as a bug -- so say why.
    if rm.current > 0.5:
        print(f"   already ahead at {rm.current:.0%} — no outs needed, "
              f"{len(rm.disasters)} cards put you behind")
    else:
        print(f"   {rm.out_count} outs — cards that take you from behind "
              f"to in front")
    print()
    by_rank: dict[str, list] = {}
    for c in rm.cards:
        by_rank.setdefault(c.card[0], []).append(c)
    for r in GRID_RANKS:
        if r not in by_rank:
            continue
        cells = []
        for c in sorted(by_rank[r], key=lambda x: x.card[1]):
            d = c.delta
            g = "*" if c.is_out else ("!" if c.is_disaster else " ")
            cells.append(f"{c.card}{g}{d:+7.1%}")
        print("   " + "  ".join(cells))
    print()
    print("   best   " + ", ".join(f"{c.card} {c.delta:+.0%}" for c in rm.best(5)))
    print("   worst  " + ", ".join(f"{c.card} {c.delta:+.0%}" for c in rm.worst(5)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("hero", help="two cards, e.g. 'As Kd'")
    ap.add_argument("board", nargs="?", default="", help="three to five cards")
    ap.add_argument("--range", default="22+,A2s+,KTs+,QTs+,JTs,ATo+,KQo",
                    dest="rng", help="villain range in standard notation")
    ap.add_argument("--pot", type=float, default=150.0)
    ap.add_argument("--call", type=float, default=50.0, dest="to_call")
    ap.add_argument("--stack", type=float, default=500.0)
    a = ap.parse_args()

    hero, board = cards(a.hero), cards(a.board)
    rng = Range.from_string(a.rng)

    bd = breakdown(hero, rng, board)
    bl = blocker_report(hero, rng, board)
    rm = runout_map(hero, rng, board) if len(board) < 5 else None

    print()
    rule()
    hand = " ".join(str(c) for c in hero)
    brd = " ".join(str(c) for c in board) or "(preflop)"
    print(f"   YOU {hand}   BOARD {brd}   POT {a.pot:.0f}   TO CALL {a.to_call:.0f}")
    rule()

    band1(rng, bd, bl)
    band2(bd)
    band3(bd.aggregate.equity, a.pot, a.to_call, a.stack,
          rm.out_count if rm else 0, max(0, 5 - len(board)) if board else 2)
    if rm:
        band4(rm)
    print()


if __name__ == "__main__":
    main()
