"""Generate a labelled decision dataset by self-play.

    python scripts/build_dataset.py [hands] [out.json] [hero_persona]

Every row is one decision, with the feature vector available at decision time
and `ev_gap` -- chips given up versus the best option -- as the label. Fold
equity in that label comes from the opponent's own policy, so the target is
exactly what the trainer shows a player.

The hero persona is held FIXED across the run, and that is deliberate. A leak
detector is a per-player model -- it answers "where does *this* player bleed".
Resampling the hero every hand produces a dataset averaged over five different
playing styles, which washes out exactly the signal the model exists to find.
An earlier version did that and the model could not beat a street mean, which
was the correct result for the data it was given.

The caveat that belongs on anything fitted to this file: the labels measure EV
lost *against these bots*. They are known to be exploitable, and a model fitted
here inherits that. It is an honest measure of leaks against this pool, and not
a claim about play against people.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ml.dataset import generate                              # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "data", "decisions.json")


def main() -> None:
    hands = int(sys.argv[1]) if len(sys.argv) > 1 else 1200
    out = sys.argv[2] if len(sys.argv) > 2 else OUT
    hero = sys.argv[3] if len(sys.argv) > 3 else "station"

    print(f"hero persona: {hero} (fixed -- a leak detector is per-player)",
          flush=True)
    log, stats = generate(hands=hands, seed=20260906, full_scoring=True,
                          hero_persona=hero)
    print(stats, flush=True)

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({
            "generated_by": "scripts/build_dataset.py",
            "hands": stats.hands,
            "hero_persona": hero,
            "note": ("ev_gap is measured against this project's rule-based "
                     "bots, using their own policy for fold equity. They are "
                     "exploitable; a model fitted here inherits that."),
            "records": [r.as_dict() for r in log.records],
        }, fh)

    print(f"wrote {out}: {len(log.records)} decisions", flush=True)
    print("verdicts:", log.by_verdict(), flush=True)
    print("chips given up:", round(log.total_lost, 1), flush=True)


if __name__ == "__main__":
    main()
