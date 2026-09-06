"""Betting arithmetic: everything in dashboard band 3.

Pure functions over pot sizes and equity -- no cards, no evaluation. Each one
is small enough to check by hand, which is the point: these are the numbers a
player is supposed to internalise.

Convention used throughout: `pot` is the pot *before* the action under
discussion, and already includes any bet the villain has just made. `to_call`
is what hero must put in to continue.
"""
from __future__ import annotations

from dataclasses import dataclass


# ------------------------------------------------------------ calling

def required_equity(pot: float, to_call: float) -> float:
    """Break-even equity for a call -- the 'pot odds' figure as a fraction.

    Calling `to_call` to win `pot + to_call` needs to be right this often.
    """
    if to_call <= 0:
        return 0.0
    return to_call / (pot + to_call)


def pot_odds_ratio(pot: float, to_call: float) -> str:
    """The same thing quoted the way players say it out loud, e.g. '3.0 : 1'."""
    if to_call <= 0:
        return "free"
    return f"{pot / to_call:.1f} : 1"


def ev_call(equity: float, pot: float, to_call: float) -> float:
    """Chips won or lost by calling, relative to folding."""
    return equity * (pot + to_call) - to_call


def ev_fold() -> float:
    """Folding is the baseline. Money already in the pot is not yours."""
    return 0.0


# ------------------------------------------------------------ betting

def ev_bet(equity_when_called: float, pot: float, bet: float,
           fold_frequency: float) -> float:
    """Chips won or lost by betting, given how often villain folds.

    Villain folds -> hero takes `pot`. Villain calls -> hero's share of a pot
    of `pot + 2*bet`, having invested `bet`.
    """
    called = 1.0 - fold_frequency
    return (fold_frequency * pot
            + called * (equity_when_called * (pot + 2 * bet) - bet))


def breakeven_fold_frequency(pot: float, bet: float) -> float:
    """How often a pure bluff must succeed to break even. Also known as alpha."""
    return bet / (pot + bet)


def mdf(pot: float, bet: float) -> float:
    """Minimum defence frequency: how often villain must continue, or hero can
    profitably bluff any two cards."""
    return pot / (pot + bet)


def optimal_bluff_fraction(pot: float, bet: float) -> float:
    """Share of a balanced betting range that should be bluffs.

    Makes a bluff-catcher exactly indifferent. A pot-sized bet gives 1/3,
    i.e. the familiar one bluff to two value bets.
    """
    return bet / (pot + 2 * bet)


def bluff_to_value(pot: float, bet: float) -> str:
    """The same ratio written the way it is usually quoted, e.g. '1 : 2.0'."""
    f = optimal_bluff_fraction(pot, bet)
    if f <= 0:
        return "0 : 1"
    return f"1 : {(1 - f) / f:.1f}"


# ------------------------------------------------------------ stacks

def spr(effective_stack: float, pot: float) -> float:
    """Stack-to-pot ratio. Low means committed; high means implied odds matter."""
    if pot <= 0:
        return float("inf")
    return effective_stack / pot


# ------------------------------------------------------------ shortcuts

def rule_of_2_and_4(outs: int, streets_to_come: int) -> float:
    """The mental shortcut, so the dashboard can show it beside the truth.

    Two per out with one card to come, four with two. The approximation drifts
    high with many outs, which is exactly what showing it next to the exact
    number teaches.
    """
    if streets_to_come <= 0:
        return 0.0
    return min(1.0, outs * (0.04 if streets_to_come >= 2 else 0.02))


@dataclass(frozen=True)
class Decision:
    """Everything band 3 renders for one spot."""

    equity: float
    pot: float
    to_call: float
    required: float
    ev_call: float
    ev_fold: float
    mdf: float
    alpha: float
    spr: float
    pot_odds: str

    @property
    def best_action(self) -> str:
        if self.to_call <= 0:
            return "check"
        return "call" if self.ev_call > 0 else "fold"

    @property
    def margin(self) -> float:
        """Equity surplus over what the price demands. Negative means fold."""
        return self.equity - self.required


def decision(equity: float, pot: float, to_call: float,
             effective_stack: float) -> Decision:
    """Assemble band 3 from an equity number and the betting state."""
    return Decision(
        equity=equity,
        pot=pot,
        to_call=to_call,
        required=required_equity(pot, to_call),
        ev_call=ev_call(equity, pot, to_call),
        ev_fold=ev_fold(),
        mdf=mdf(pot - to_call, to_call) if to_call > 0 else 1.0,
        alpha=breakeven_fold_frequency(pot - to_call, to_call) if to_call > 0 else 0.0,
        spr=spr(effective_stack, pot),
        pot_odds=pot_odds_ratio(pot, to_call),
    )
