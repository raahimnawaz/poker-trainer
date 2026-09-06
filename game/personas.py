"""Player personas as points in a continuous parameter space.

A persona is a vector, not a label. The named archetypes below are *regions*
of that space, and a bot samples its parameters by jittering around one of
them, so no two maniacs play identically.

Two reasons this matters beyond flavour:

  * A model trained against four fixed opponents learns four-way
    classification. Trained against a continuum, it has to learn the actual
    relationship between parameters and behaviour.
  * Parameter regions can be held out. Train everywhere except, say, high
    aggression combined with high fold-to-cbet, then test there. That measures
    generalisation, which discrete personas cannot.

Because we generate these, the true vector is known ground truth for any
opponent-modelling work built on top.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, fields


@dataclass(frozen=True)
class Persona:
    """How a player behaves. Every field is a fraction in [0, 1]."""

    name: str = "custom"

    vpip: float = 0.24            # how often they put money in preflop
    pfr: float = 0.18             # how often they raise rather than call
    aggression: float = 0.45      # postflop tendency to bet and raise
    bluff_freq: float = 0.20      # how often they barrel with nothing
    fold_to_cbet: float = 0.45    # how easily they give up postflop
    allin_threshold: float = 0.90 # hand strength at which they are willing to jam
    tilt_factor: float = 0.10     # how much a lost pot moves the above

    def vector(self) -> list[float]:
        """The numeric parameters only, in a stable order, for modelling."""
        return [getattr(self, f.name) for f in fields(self)
                if f.name != "name"]

    @staticmethod
    def parameter_names() -> list[str]:
        return [f.name for f in fields(Persona) if f.name != "name"]

    def tilted(self, severity: float) -> "Persona":
        """A looser, more aggressive version of this player after losing a pot.

        Stationarity is the assumption every opponent model makes and the one
        real players break. This is the knob that breaks it on purpose, so the
        modelling work has to cope with it rather than being flattered.
        """
        k = self.tilt_factor * severity
        return Persona(
            name=self.name,
            vpip=_clip(self.vpip + 0.35 * k),
            pfr=_clip(self.pfr + 0.30 * k),
            aggression=_clip(self.aggression + 0.40 * k),
            bluff_freq=_clip(self.bluff_freq + 0.45 * k),
            fold_to_cbet=_clip(self.fold_to_cbet - 0.30 * k),
            allin_threshold=_clip(self.allin_threshold - 0.25 * k),
            tilt_factor=self.tilt_factor,
        )

    def describe(self) -> str:
        return (f"{self.name}: vpip {self.vpip:.0%}, pfr {self.pfr:.0%}, "
                f"aggr {self.aggression:.0%}, bluff {self.bluff_freq:.0%}, "
                f"folds {self.fold_to_cbet:.0%}")

    def as_dict(self) -> dict:
        return asdict(self)


def _clip(x: float, lo: float = 0.02, hi: float = 0.98) -> float:
    return max(lo, min(hi, x))


#: Centroids of the named regions. Bots sample around these, not at them.
ARCHETYPES: dict[str, Persona] = {
    "nit": Persona("nit", vpip=0.12, pfr=0.09, aggression=0.30,
                   bluff_freq=0.06, fold_to_cbet=0.65,
                   allin_threshold=0.95, tilt_factor=0.05),
    "tag": Persona("tag", vpip=0.22, pfr=0.18, aggression=0.55,
                   bluff_freq=0.22, fold_to_cbet=0.45,
                   allin_threshold=0.88, tilt_factor=0.10),
    "lag": Persona("lag", vpip=0.38, pfr=0.30, aggression=0.70,
                   bluff_freq=0.35, fold_to_cbet=0.35,
                   allin_threshold=0.80, tilt_factor=0.18),
    "station": Persona("station", vpip=0.45, pfr=0.08, aggression=0.20,
                       bluff_freq=0.05, fold_to_cbet=0.15,
                       allin_threshold=0.93, tilt_factor=0.12),
    "maniac": Persona("maniac", vpip=0.62, pfr=0.48, aggression=0.85,
                      bluff_freq=0.55, fold_to_cbet=0.22,
                      allin_threshold=0.62, tilt_factor=0.30),
}


def sample(rng: random.Random, archetype: str | None = None,
           jitter: float = 0.06) -> Persona:
    """Draw a persona: an archetype centroid plus Gaussian noise.

    Passing no archetype picks one uniformly, which is what a fresh table does.
    """
    if archetype is None:
        archetype = rng.choice(list(ARCHETYPES))
    base = ARCHETYPES[archetype]
    return Persona(
        name=archetype,
        **{k: _clip(v + rng.gauss(0, jitter))
           for k, v in base.as_dict().items() if k != "name"},
    )


def table(rng: random.Random, n: int, archetypes: list[str] | None = None
          ) -> list[Persona]:
    """Personas for a full table, one sampled per seat."""
    if archetypes:
        return [sample(rng, archetypes[i % len(archetypes)]) for i in range(n)]
    return [sample(rng) for _ in range(n)]
