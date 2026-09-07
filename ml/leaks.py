"""The leak detector: predicting where a player gives up EV.

Small, interpretable, and held to a baseline it has to beat. Two decisions here
matter more than the choice of estimator:

**Split by hand, never by decision.** Decisions inside one hand share a board,
a villain range and a hole card pair. A random row split puts near-duplicates
on both sides and reports a score the model has not earned. Every split in this
module groups by `hand_id`.

**Beat the group-by or admit it.** `DecisionLog.leaks_by` already answers "where
do the chips go" with no model at all. That is the baseline, it is reported
alongside every fit, and if the model does not beat it then the honest
conclusion is to use the group-by and skip the model.

The labels are also zero-inflated -- most decisions give up nothing -- so mean
error over all rows flatters any model that predicts near zero everywhere. Errors
are therefore reported separately on the rows that actually cost something.
"""
from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass, field

from game.decisions import DecisionRecord


# ------------------------------------------------------------ loading

#: Fields DecisionRecord actually takes. The dataset file carries provenance
#: alongside them, and gains fields over time; a bare DecisionRecord(**row)
#: breaks on the first one added, which is a poor way to treat a file this
#: project writes itself.
_FIELDS = set(DecisionRecord.__dataclass_fields__)


def load(path: str) -> list[DecisionRecord]:
    with open(path, encoding="utf-8") as fh:
        blob = json.load(fh)
    rows = blob.get("records", [])
    out = []
    for i, row in enumerate(rows):
        missing = _FIELDS - set(row)
        if missing:
            raise ValueError(f"record {i} is missing {sorted(missing)}")
        out.append(DecisionRecord(**{k: v for k, v in row.items()
                                     if k in _FIELDS}))
    return out


def split_by_hand(records: list[DecisionRecord], test_fraction: float = 0.25,
                  seed: int = 0) -> tuple[list[DecisionRecord], list[DecisionRecord]]:
    """Hold out whole hands, so no board appears on both sides of the split."""
    hands = sorted({r.hand_id for r in records})
    rnd = random.Random(seed)
    rnd.shuffle(hands)
    cut = int(len(hands) * (1 - test_fraction))
    train_ids = set(hands[:cut])
    train = [r for r in records if r.hand_id in train_ids]
    test = [r for r in records if r.hand_id not in train_ids]
    return train, test


# ------------------------------------------------------------ baseline

@dataclass
class StreetMeanBaseline:
    """Predict the average loss for the street. No model, no features.

    This is `leaks_by("street")` turned into a predictor, and it is what any
    fitted model has to beat to be worth its complexity.
    """

    means: dict[float, float] = field(default_factory=dict)
    overall: float = 0.0

    def fit(self, records: list[DecisionRecord]) -> "StreetMeanBaseline":
        totals: dict[float, list[float]] = {}
        for r in records:
            totals.setdefault(r.features["street"], []).append(r.ev_gap)
        self.means = {k: sum(v) / len(v) for k, v in totals.items()}
        self.overall = (sum(r.ev_gap for r in records) / len(records)
                        if records else 0.0)
        return self

    def predict(self, records: list[DecisionRecord]) -> list[float]:
        return [self.means.get(r.features["street"], self.overall)
                for r in records]


# ------------------------------------------------------------ metrics

def _mae(y: list[float], pred: list[float]) -> float:
    return sum(abs(a - b) for a, b in zip(y, pred)) / len(y) if y else 0.0


def _spearman(y: list[float], pred: list[float]) -> float:
    """Rank correlation.

    The useful question is not "how many chips exactly" but "which spots are
    the expensive ones", so ranking matters more than absolute error.
    """
    n = len(y)
    if n < 3:
        return 0.0

    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: v[i])
        out = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out

    ry, rp = ranks(y), ranks(pred)
    my, mp = sum(ry) / n, sum(rp) / n
    num = sum((a - my) * (b - mp) for a, b in zip(ry, rp))
    den = math.sqrt(sum((a - my) ** 2 for a in ry)
                    * sum((b - mp) ** 2 for b in rp))
    return num / den if den else 0.0


# ------------------------------------------------------------ the model

@dataclass
class LeakReport:
    rows_train: int
    rows_test: int
    zero_share: float
    baseline_mae: float
    model_mae: float
    baseline_costly_mae: float
    model_costly_mae: float
    baseline_spearman: float
    model_spearman: float
    importances: list[tuple[str, float]]

    #: How many held-out rows actually cost chips. With none, there is nothing
    #: to judge the model on and the verdict is "no evidence", not "it lost".
    costly_rows: int = 0

    @property
    def beats_baseline(self) -> bool:
        """Both the error on costly spots and the ranking must improve.

        Overall MAE alone is not enough: with this many zero-cost decisions, a
        model can win it by predicting nearly zero everywhere while being
        useless at the only rows a player cares about.
        """
        if not self.costly_rows:
            return False
        return (self.model_costly_mae < self.baseline_costly_mae
                and self.model_spearman > self.baseline_spearman)

    @property
    def verdict(self) -> str:
        if not self.costly_rows:
            return ("No held-out decision cost anything, so there is nothing "
                    "to judge the model on. This is not evidence either way -- "
                    "collect more hands.")
        if self.beats_baseline:
            return "The model beats the group-by on both counts."
        return ("The model does NOT beat the group-by. Use the group-by; a "
                "model that cannot beat a mean is complexity with no payoff.")

    def summary(self) -> str:
        lines = [
            f"rows: {self.rows_train} train / {self.rows_test} test",
            f"{self.zero_share:.0%} of decisions gave up nothing "
            f"(the label is heavily zero-inflated)",
            "",
            f"{'':<22}{'baseline':>12}{'model':>12}",
            f"{'MAE, all rows':<22}{self.baseline_mae:>12.3f}{self.model_mae:>12.3f}",
            f"{'MAE, costly rows':<22}{self.baseline_costly_mae:>12.3f}"
            f"{self.model_costly_mae:>12.3f}",
            f"{'rank correlation':<22}{self.baseline_spearman:>12.3f}"
            f"{self.model_spearman:>12.3f}",
            "",
        ]
        lines.append(self.verdict)
        lines += ["", "what drives predicted loss:"]
        for name, imp in self.importances[:8]:
            bar = "#" * int(imp * 60)
            lines.append(f"  {name:<22}{imp:6.3f} {bar}")
        return "\n".join(lines)


def fit_and_evaluate(records: list[DecisionRecord], seed: int = 0,
                     costly_threshold: float = 0.5) -> LeakReport:
    """Fit gradient boosting on the decisions and hold it to the baseline."""
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.inspection import permutation_importance

    from .dataset import to_matrix

    train, test = split_by_hand(records, seed=seed)
    if not train or not test:
        raise ValueError("not enough distinct hands to split")

    Xtr, ytr, names = to_matrix(train)
    Xte, yte, _ = to_matrix(test)

    base = StreetMeanBaseline().fit(train)
    base_pred = base.predict(test)

    model = HistGradientBoostingRegressor(
        max_depth=4, max_iter=250, learning_rate=0.06,
        l2_regularization=1.0, random_state=seed)
    model.fit(Xtr, ytr)
    pred = list(model.predict(Xte))

    costly = [i for i, v in enumerate(yte) if v >= costly_threshold]
    sub = lambda xs: [xs[i] for i in costly]     # noqa: E731

    imp = permutation_importance(model, Xte, yte, n_repeats=8,
                                 random_state=seed, scoring="neg_mean_absolute_error")
    total = sum(max(0.0, v) for v in imp.importances_mean) or 1.0
    ranked = sorted(zip(names, (max(0.0, v) / total for v in imp.importances_mean)),
                    key=lambda kv: -kv[1])

    return LeakReport(
        rows_train=len(train),
        rows_test=len(test),
        zero_share=sum(1 for v in yte if v <= 1e-9) / len(yte),
        baseline_mae=_mae(yte, base_pred),
        model_mae=_mae(yte, pred),
        costly_rows=len(costly),
        baseline_costly_mae=_mae(sub(yte), sub(base_pred)) if costly else 0.0,
        model_costly_mae=_mae(sub(yte), sub(pred)) if costly else 0.0,
        baseline_spearman=_spearman(yte, base_pred),
        model_spearman=_spearman(yte, pred),
        importances=ranked,
    )
