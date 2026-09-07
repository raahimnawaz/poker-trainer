"""Fit the leak detector and report whether it earns its keep.

    python scripts/leak_report.py [data/decisions.json]

Prints the group-by baseline beside the fitted model. If the model does not
beat the baseline, that is the finding, and the script says so rather than
quietly presenting the model's numbers alone.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from game.decisions import DecisionLog                       # noqa: E402
from ml.leaks import fit_and_evaluate, load                  # noqa: E402

DEFAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "decisions.json")


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    records = load(path)
    print(f"{len(records)} decisions from {len({r.hand_id for r in records})} hands\n")

    # the no-model answer first, since it is the thing to beat
    log = DecisionLog(records)
    print("group-by baseline -- chips given up:")
    for key in ("street", "in_position", "facing_bet", "board_paired"):
        rows = log.leaks_by(key)
        top = ", ".join(f"{k} {v:.0f}" for k, v in list(rows.items())[:4])
        print(f"  by {key:<14} {top}")
    print()

    print(fit_and_evaluate(records).summary())


if __name__ == "__main__":
    main()
