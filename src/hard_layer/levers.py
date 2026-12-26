"""Apply and undo policy changes so that they survive the annual budget cycle.

Spending and tax settings exist in several places at once: the live value, the
approved appropriation that indexation starts from, the fallback used if the
budget is prorogued, and any proposal already on the table. A law passed in
November must appear in all of them or January would silently cancel it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

from .state import BUDGET_SPENDING_KEYS, BUDGET_TAX_KEYS, MacroState


@dataclass(frozen=True)
class LeverChange:
    """One change in native model units. ``target`` wins over ``delta`` when set."""

    key: str
    delta: float = 0.0
    target: float | None = None
    low: float = 0.0
    high: float = 1e9


def _cohort_ids(key: str) -> Tuple[int, ...]:
    """``irpf:2,3`` addresses the income-tax rate of cohorts 2 and 3."""
    return tuple(int(part) for part in key.split(":", 1)[1].split(","))


def read_lever(state: MacroState, key: str) -> float:
    if key.startswith("irpf:"):
        return float(state.cohorts[_cohort_ids(key)[0]].irpf_statutory_base)
    return float(getattr(state.fiscal, key))


def apply_lever(state: MacroState, change: LeverChange) -> float:
    """Apply a change within its bounds. Returns the delta that really happened."""
    current = read_lever(state, change.key)
    wanted = change.target if change.target is not None else current + change.delta
    # A value already outside the bounds may move back, never further out.
    low, high = min(change.low, current), max(change.high, current)
    delta = min(high, max(low, float(wanted))) - current
    shift_lever(state, change.key, delta)
    return delta


def shift_lever(state: MacroState, key: str, delta: float) -> None:
    """Move a lever by an exact amount everywhere the budget remembers it."""
    if abs(delta) < 1e-12:
        return
    if key.startswith("irpf:"):
        for cid in _cohort_ids(key):
            cohort = state.cohorts[cid]
            cohort.irpf_statutory_base = max(0.0, cohort.irpf_statutory_base + delta)
            cohort.irpf_effective_rate = max(0.0, cohort.irpf_effective_rate + delta)
        return
    fiscal, budget = state.fiscal, state.budget
    if isinstance(getattr(fiscal, key), bool):
        setattr(fiscal, key, delta > 0)
        return
    old = float(getattr(fiscal, key))
    setattr(fiscal, key, old + delta)
    if key in BUDGET_SPENDING_KEYS:
        approved = budget.approved_spending_real_bn
        index = old / approved[key] if approved.get(key) else 1.0
        if key in approved:
            approved[key] += delta / max(0.05, index)
        for ledger in (budget.last_indexed_spending_real_bn, budget.baseline_spending_real_bn):
            if key in ledger:
                ledger[key] += delta
        shift_proposal(state, key, delta)
    elif key in BUDGET_TAX_KEYS:
        if key in budget.baseline_tax_parameters:
            budget.baseline_tax_parameters[key] += delta
        shift_proposal(state, key, delta)


def shift_proposal(state: MacroState, key: str, delta: float) -> bool:
    """Amend only the budget on the table. Returns whether there was one to amend."""
    proposal = state.budget.proposal
    if proposal is None or proposal.status == "REJECTED":
        return False
    for ledger in (proposal.spending_real_bn, proposal.tax_parameters):
        if key in ledger:
            ledger[key] += delta
            return True
    return False
