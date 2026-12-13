"""
Automatic fiscal rules and annual PGE lifecycle (Phase 2A).

The automatic budget has two deliberately separate layers:

1. Monthly rules convert real appropriations into nominal cash outlays, account
   for endogenous revenue/transfers/interest and publish a rolling projection.
   Those flows remain in the hard-layer fiscal engine.
2. This module owns the annual appropriation lifecycle: October proposal,
   vote outcome, January activation, constitutional prorogation and a bounded
   Troika regime.

All appropriation and tax values stored here are real t=0 policy parameters.
The nominal cash conversion remains exclusively in the hard layer.
"""

from __future__ import annotations

from statistics import fmean
from typing import Dict, Iterable, List, Optional

import numpy as np

from .state import (
    BUDGET_SPENDING_KEYS,
    BUDGET_TAX_KEYS,
    BudgetProjection,
    BudgetProposal,
    IndexationReference,
    MacroState,
    ProgramIndexationRule,
)

# A Troika programme cuts discretionary real appropriations by 0.5% per month,
# bounded at 15% below the entry baseline. The cut is never applied to
# statutory entitlements (pensions/unemployment), which remain endogenous.
TROIKA_MONTHLY_CUT = 0.995
TROIKA_MAX_CUMULATIVE_CUT = 0.15
TROIKA_EXIT_DEFICIT_GDP = 0.03
TROIKA_EXIT_SPREAD_BPS = 350.0
TROIKA_EXIT_CONSECUTIVE_MONTHS = 3

# Preventive EU-style fiscal stability rule. It is separate from the Troika
# programme: a persistent excess deficit triggers a gradual, bounded revenue
# surcharge before the sovereign spread reaches crisis territory.
FISCAL_RULE_DEFICIT_TRIGGER = 0.035
FISCAL_RULE_DEFICIT_RELEASE = 0.025
FISCAL_RULE_SURCHARGE_STEP_UP = 0.0015
FISCAL_RULE_SURCHARGE_STEP_DOWN = 0.0005
FISCAL_RULE_SURCHARGE_MAX = 0.05

# Tick-0 annual real appropriation rules. Cost inflation is a nominal premium
# on the common government deflator. Real growth is driven by service pressure,
# not by CPI, so the same price increase is never counted twice.
DEFAULT_INDEXATION_RULES: Dict[str, ProgramIndexationRule] = {
    "spend_healthcare_bn": ProgramIndexationRule(
        "spend_healthcare_bn", True, "cohort", 6, 0.55, 0.004
    ),
    "spend_basic_ed_bn": ProgramIndexationRule(
        "spend_basic_ed_bn", True, "cohort", 1, 0.80, 0.000
    ),
    "spend_higher_ed_fp_bn": ProgramIndexationRule(
        "spend_higher_ed_fp_bn", True, "cohort", 2, 0.55, 0.000
    ),
    "spend_rd_subsidies_bn": ProgramIndexationRule(
        "spend_rd_subsidies_bn", True, "gdp", None, 0.70, 0.000
    ),
    "spend_infrastructure_bn": ProgramIndexationRule(
        "spend_infrastructure_bn", True, "gdp", None, 0.85, 0.002
    ),
    "spend_energy_subsidies_bn": ProgramIndexationRule(
        "spend_energy_subsidies_bn", True, "fixed_real", None, 1.0, 0.000
    ),
    "spend_youth_hiring_bn": ProgramIndexationRule(
        "spend_youth_hiring_bn", True, "cohort", 2, 0.45, 0.000
    ),
    "spend_public_admin_bn": ProgramIndexationRule(
        "spend_public_admin_bn", True, "wage", None, 0.65, 0.001
    ),
    "spend_regional_transfers_bn": ProgramIndexationRule(
        "spend_regional_transfers_bn", True, "population", None, 0.85, 0.000
    ),
}


class AutomaticBudgetEngine:
    """Deterministic fiscal-regime and PGE state machine."""

    def __init__(self, state: MacroState) -> None:
        self.initialize(state)

    @staticmethod
    def budget_year(month_tick: int) -> int:
        return max(1, ((max(1, month_tick) - 1) // 12) + 1)

    @staticmethod
    def _snapshot_spending(state: MacroState) -> Dict[str, float]:
        return {key: float(getattr(state.fiscal, key)) for key in BUDGET_SPENDING_KEYS}

    @staticmethod
    def _snapshot_taxes(state: MacroState) -> Dict[str, float]:
        return {key: float(getattr(state.fiscal, key)) for key in BUDGET_TAX_KEYS}

    @staticmethod
    def _restore(state: MacroState, spending: Dict[str, float], taxes: Dict[str, float]) -> None:
        for key, value in spending.items():
            if hasattr(state.fiscal, key):
                setattr(state.fiscal, key, float(value))
        for key, value in taxes.items():
            if hasattr(state.fiscal, key):
                setattr(state.fiscal, key, float(value))

    def initialize(self, state: MacroState) -> None:
        budget = state.budget
        budget.enabled = bool(budget.enabled)
        budget.current_year = self.budget_year(max(1, state.month_tick))
        budget.active_budget_year = budget.current_year
        budget.phase = "ACTIVE"
        budget.prorogued = False
        budget.indexation_rules = {
            key: ProgramIndexationRule(**vars(rule))
            if False
            else ProgramIndexationRule(
                rule.program,
                rule.enabled,
                rule.real_driver,
                rule.driver_cohort,
                rule.real_elasticity,
                rule.cost_inflation_premium,
            )
            for key, rule in DEFAULT_INDEXATION_RULES.items()
        }
        budget.baseline_spending_real_bn = self._snapshot_spending(state)
        budget.baseline_tax_parameters = self._snapshot_taxes(state)
        budget.approved_spending_real_bn = dict(budget.baseline_spending_real_bn)
        budget.last_indexed_spending_real_bn = dict(budget.baseline_spending_real_bn)
        self._capture_reference(state, budget.current_year)
        budget.proposal = None
        self._reset_ytd(budget)
        self._publish_projection(state)

    def _capture_reference(self, state: MacroState, fiscal_year: int) -> None:
        budget = state.budget
        cohorts = state.cohorts
        budget.indexation_reference = IndexationReference(
            month_tick=max(0, state.month_tick),
            fiscal_year=fiscal_year,
            total_population_millions=float(state.total_population_millions or sum(c.population_millions for c in cohorts.values())),
            real_gdp_bn=float(state.annualized_gdp_bn),
            prime_wage_per_capita_monthly_eur=float(
                cohorts[3].per_capita_wage_monthly_eur
                or cohorts[3].gross_wage_income / max(0.01, cohorts[3].population_millions)
            ),
            cohort_population_millions={int(cid): float(coh.population_millions) for cid, coh in cohorts.items()},
        )

    def _capture_approved_baseline(self, state: MacroState, fiscal_year: int) -> None:
        budget = state.budget
        budget.approved_spending_real_bn = self._snapshot_spending(state)
        budget.last_indexed_spending_real_bn = dict(budget.approved_spending_real_bn)
        self._capture_reference(state, fiscal_year)

    def _driver_ratio(
        self,
        state: MacroState,
        rule: ProgramIndexationRule,
        reference: IndexationReference,
    ) -> float:
        if rule.real_driver == "population":
            current = state.total_population_millions
            base = reference.total_population_millions
        elif rule.real_driver == "cohort":
            cid = int(rule.driver_cohort or 3)
            current = state.cohorts[cid].population_millions
            base = reference.cohort_population_millions.get(cid, current)
        elif rule.real_driver == "gdp":
            current = state.annualized_gdp_bn
            base = reference.real_gdp_bn
        elif rule.real_driver == "gdp_per_capita":
            current = state.annualized_gdp_bn / max(0.1, state.total_population_millions)
            base = reference.real_gdp_bn / max(0.1, reference.total_population_millions)
        elif rule.real_driver == "wage":
            c3 = state.cohorts[3]
            current = c3.per_capita_wage_monthly_eur or c3.gross_wage_income / max(0.01, c3.population_millions)
            base = reference.prime_wage_per_capita_monthly_eur
        else:
            return 1.0
        return max(0.35, current / max(0.10, base))

    def _apply_program_indexation(self, state: MacroState) -> None:
        """Replace appropriations with their explicit indexed real targets.

        Under prorogation the statutory baseline is frozen. Under Troika the
        external cut factor is applied afterwards, so indexation cannot undo
        the adjustment path.
        """
        budget = state.budget
        if budget.prorogued or budget.phase == "TROIKA":
            budget.last_indexed_spending_real_bn = dict(budget.approved_spending_real_bn)
            return
        # A current value that differs from last month's indexed target is a
        # deliberate executive amendment unless it is only a draft-PGE edit.
        # Draft/submitted edits must not silently rewrite the approved baseline.
        proposal_open = budget.proposal is not None and budget.proposal.status in {"DRAFT", "SUBMITTED"}
        if not proposal_open and budget.last_indexed_spending_real_bn:
            for key in BUDGET_SPENDING_KEYS:
                current = float(getattr(state.fiscal, key))
                expected = float(budget.last_indexed_spending_real_bn.get(key, current))
                if abs(current - expected) > 1e-9:
                    budget.approved_spending_real_bn[key] = current
        reference = budget.indexation_reference
        diagnostics: List[Dict[str, float]] = []
        for key in BUDGET_SPENDING_KEYS:
            rule = budget.indexation_rules.get(key)
            if rule is None or not rule.enabled:
                target = float(budget.approved_spending_real_bn.get(key, getattr(state.fiscal, key)))
                diagnostics.append({
                    "program": key,
                    "driver_ratio": 1.0,
                    "real_index": 1.0,
                    "approved_real_bn": target,
                    "program_monthly_real_bn": target,
                    "cost_inflation_premium": 0.0,
                })
                setattr(state.fiscal, key, target)
                continue
            ratio = self._driver_ratio(state, rule, reference)
            real_index = max(0.35, ratio ** float(np.clip(rule.real_elasticity, 0.0, 1.5)))
            target = float(budget.approved_spending_real_bn.get(key, getattr(state.fiscal, key))) * real_index
            setattr(state.fiscal, key, target)
            diagnostics.append({
                "program": key,
                "driver_ratio": 1.0 if rule.real_driver == "fixed_real" else ratio,
                "real_index": real_index,
                "approved_real_bn": budget.approved_spending_real_bn.get(key, target),
                "program_monthly_real_bn": target,
                "cost_inflation_premium": rule.cost_inflation_premium,
            })
        budget.last_indexed_spending_real_bn = {
            key: float(getattr(state.fiscal, key)) for key in BUDGET_SPENDING_KEYS
        }
        budget.indexation_diagnostics = diagnostics[-9:]
        # Cost premiums update a weighted program deflator. The fiscal engine
        # converts this single effective deflator explicitly, preserving the
        # existing nominal accounting identity.
        real_total = sum(float(getattr(state.fiscal, key)) for key in BUDGET_SPENDING_KEYS)
        weighted_cost = sum(
            float(getattr(state.fiscal, key)) * (1.0 + float(rule.cost_inflation_premium if rule else 0.0))
            for key, rule in budget.indexation_rules.items()
        )
        if real_total > 1e-6 and state.gdp_price_deflator > 0:
            effective_deflator = state.gdp_price_deflator * (weighted_cost / real_total)
            state.fiscal.government_expenditure_deflator = float(
                max(0.25, effective_deflator)
            )

    def snapshot_baseline(self, state: MacroState) -> None:
        state.budget.baseline_spending_real_bn = self._snapshot_spending(state)
        state.budget.baseline_tax_parameters = self._snapshot_taxes(state)

    def create_proposal(self, state: MacroState, note: str = "") -> BudgetProposal:
        """Snapshot the current policy settings into the next annual proposal."""
        budget = state.budget
        # The October constitutional fallback baseline is the indexed
        # appropriation level in force when the PGE is tabled.
        self.snapshot_baseline(state)
        year = self.budget_year(max(1, state.month_tick))
        proposal = BudgetProposal(
            proposed_year=year + 1,
            created_month=state.month_tick,
            status="DRAFT",
            spending_real_bn=self._snapshot_spending(state),
            tax_parameters=self._snapshot_taxes(state),
            note=note,
        )
        budget.proposal = proposal
        return proposal

    def sync_proposal(self, state: MacroState) -> None:
        """Keep a draft/submitted proposal aligned with sandbox lever edits."""
        proposal = state.budget.proposal
        if proposal is None or proposal.status not in {"DRAFT", "SUBMITTED"}:
            return
        proposal.spending_real_bn = self._snapshot_spending(state)
        proposal.tax_parameters = self._snapshot_taxes(state)

    def submit_proposal(self, state: MacroState) -> BudgetProposal:
        proposal = state.budget.proposal
        if proposal is None:
            proposal = self.create_proposal(state)
        if proposal.status == "DRAFT":
            proposal.status = "SUBMITTED"
        return proposal

    def vote(self, state: MacroState, approve: bool, note: str = "") -> BudgetProposal:
        proposal = state.budget.proposal
        if proposal is None:
            proposal = self.create_proposal(state)
        if proposal.status in {"APPROVED", "REJECTED"}:
            return proposal
        proposal.status = "APPROVED" if approve else "REJECTED"
        proposal.vote_month = state.month_tick
        proposal.note = note or ("Approved" if approve else "Rejected")
        state.budget.last_outcome = f"Year {proposal.proposed_year} budget {proposal.status.lower()}"
        return proposal

    def on_month_start(self, state: MacroState) -> None:
        if not state.budget.enabled:
            self._publish_projection(state)
            return

        budget = state.budget
        month = max(1, state.month_tick)
        calendar_month = ((month - 1) % 12) + 1
        year = self.budget_year(month)
        budget.current_year = year

        self._update_troika_regime(state)
        self._update_fiscal_stability_rule(state)

        if calendar_month == 1:
            # A Troika programme replaces the ordinary annual PGE process:
            # do not reactivate or prorogue the national baseline mid-programme.
            if budget.phase != "TROIKA":
                if year == 1:
                    budget.active_budget_year = 1
                    self.snapshot_baseline(state)
                else:
                    self._activate_year(state, year)
            self._reset_ytd(budget)

        if budget.phase == "TROIKA":
            self._apply_troika_cuts(state)
        elif calendar_month == 10:
            if budget.proposal is None or budget.proposal.proposed_year != year + 1:
                self.create_proposal(state, note="October baseline proposal")
        elif calendar_month == 12:
            proposal = budget.proposal
            if (
                proposal is not None
                and proposal.proposed_year == year + 1
                and proposal.status in {"DRAFT", "SUBMITTED"}
                and budget.auto_approve
            ):
                self.vote(state, True, note="Automatically approved after parliamentary reading")

        budget.phase = "TROIKA" if state.fiscal.troika_memorandum_active else (
            "PROROGUED" if budget.prorogued else "ACTIVE"
        )
        self._apply_program_indexation(state)
        if (
            calendar_month == 10
            and not budget.prorogued
            and budget.proposal is not None
            and budget.proposal.proposed_year == year + 1
        ):
            # Preserve the indexed October level as the constitutional
            # fallback before later draft-PGE amendments are considered.
            self.snapshot_baseline(state)
        self._publish_projection(state)

    def on_month_end(self, state: MacroState) -> None:
        if not state.budget.enabled:
            return
        budget = state.budget
        revenue = float(state.fiscal.total_tax_revenue_bn)
        spending = float(state.fiscal.primary_expenditure_bn)
        interest = float(state.fiscal.debt_interest_service_bn)

        budget.ytd_revenue_bn += revenue
        budget.ytd_primary_expenditure_bn += spending
        budget.ytd_interest_bn += interest
        budget.ytd_balance_bn = (
            budget.ytd_revenue_bn
            - budget.ytd_primary_expenditure_bn
            - budget.ytd_interest_bn
        )

        self._append_recent(budget.recent_revenue_bn, revenue)
        self._append_recent(budget.recent_primary_expenditure_bn, spending)
        self._append_recent(budget.recent_interest_bn, interest)
        self._publish_projection(state)

    @staticmethod
    def _append_recent(series: list[float], value: float) -> None:
        series.append(float(value))
        if len(series) > 12:
            del series[:-12]

    @staticmethod
    def _reset_ytd(budget) -> None:
        budget.ytd_revenue_bn = 0.0
        budget.ytd_primary_expenditure_bn = 0.0
        budget.ytd_interest_bn = 0.0
        budget.ytd_balance_bn = 0.0

    def _activate_year(self, state: MacroState, year: int) -> None:
        budget = state.budget
        proposal = budget.proposal

        if proposal is not None and proposal.proposed_year == year and proposal.status == "APPROVED":
            self._restore(state, proposal.spending_real_bn, proposal.tax_parameters)
            budget.active_budget_year = year
            budget.prorogued = False
            budget.years_prorogued = 0
            budget.last_outcome = f"Year {year} budget activated"
            self._capture_approved_baseline(state, year)
        else:
            # Constitutional prorogation: the last approved real baseline and
            # statutory tax parameters roll over unchanged. Indexation is also
            # frozen because no new appropriation act authorises service growth.
            self._restore(
                state,
                budget.baseline_spending_real_bn,
                budget.baseline_tax_parameters,
            )
            budget.active_budget_year = max(1, budget.active_budget_year)
            budget.prorogued = True
            budget.years_prorogued += 1
            budget.last_outcome = f"Year {year} budget prorogued; previous baseline rolled over"

        state.fiscal.budget_prorogued = budget.prorogued
        budget.proposal = None
        budget.phase = "PROROGUED" if budget.prorogued else "ACTIVE"
        self.snapshot_baseline(state)

    def _update_fiscal_stability_rule(self, state: MacroState) -> None:
        """Gradual preventive consolidation when the 3% deficit ceiling is breached.

        The rule operates through an explicit revenue surcharge (annual % of
        GDP), not through opaque cash clipping. It is suspended during a Troika
        programme, where the external adjustment path takes precedence.
        """
        if state.budget.phase == "TROIKA":
            return
        fiscal = state.fiscal
        current = float(fiscal.automatic_fiscal_surcharge_gdp)
        deficit = float(state.annualized_deficit_to_gdp)
        if deficit > FISCAL_RULE_DEFICIT_TRIGGER:
            target = min(
                FISCAL_RULE_SURCHARGE_MAX,
                max(0.0, 0.9 * (deficit - 0.030)),
            )
        elif deficit < FISCAL_RULE_DEFICIT_RELEASE:
            target = 0.0
        else:
            target = current

        change = float(np.clip(target - current, -FISCAL_RULE_SURCHARGE_STEP_DOWN, FISCAL_RULE_SURCHARGE_STEP_UP))
        new_value = float(np.clip(current + change, 0.0, FISCAL_RULE_SURCHARGE_MAX))
        if new_value > 1e-9 and current <= 1e-9:
            state.budget.last_outcome = (
                "Automatic fiscal stability rule activated: temporary revenue surcharge"
            )
        fiscal.automatic_fiscal_surcharge_gdp = new_value

    def _update_troika_regime(self, state: MacroState) -> None:
        budget = state.budget
        active = bool(state.fiscal.troika_memorandum_active)

        if active and budget.phase != "TROIKA":
            budget.phase = "TROIKA"
            budget.troika_started_month = state.month_tick
            budget.troika_months_active = 0
            budget.troika_cut_factor = 1.0
            budget.troika_recovery_months = 0
            budget.troika_entry_spending = self._snapshot_spending(state)
            budget.last_outcome = (
                "Troika programme activated: discretionary real spending capped with a bounded adjustment path"
            )
            state.fiscal.budget_prorogued = False
            budget.prorogued = False
            return

        if active and budget.phase == "TROIKA":
            budget.troika_months_active += 1
            if (
                state.fiscal.sovereign_spread_bps < TROIKA_EXIT_SPREAD_BPS
                and state.annualized_deficit_to_gdp <= TROIKA_EXIT_DEFICIT_GDP
            ):
                budget.troika_recovery_months += 1
            else:
                budget.troika_recovery_months = 0

            if budget.troika_recovery_months >= TROIKA_EXIT_CONSECUTIVE_MONTHS:
                state.fiscal.troika_memorandum_active = False
                state.fiscal.consecutive_months_above_550bps = 0
                budget.phase = "ACTIVE"
                budget.last_outcome = "Troika programme completed; austere baseline retained"
                self.snapshot_baseline(state)
            return

        if not active and budget.phase == "TROIKA":
            budget.phase = "PROROGUED" if budget.prorogued else "ACTIVE"

    def _apply_troika_cuts(self, state: MacroState) -> None:
        budget = state.budget
        budget.troika_cut_factor = max(
            1.0 - TROIKA_MAX_CUMULATIVE_CUT,
            budget.troika_cut_factor * TROIKA_MONTHLY_CUT,
        )
        entry = budget.troika_entry_spending or self._snapshot_spending(state)
        for key in BUDGET_SPENDING_KEYS:
            baseline = float(entry.get(key, getattr(state.fiscal, key)))
            setattr(state.fiscal, key, baseline * budget.troika_cut_factor)

    def _publish_projection(self, state: MacroState) -> float:
        budget = state.budget
        month = max(0, state.month_tick)
        year = self.budget_year(max(1, month))
        elapsed = ((month - 1) % 12) + 1 if month > 0 else 0
        elapsed = min(12, max(0, elapsed))
        remaining = 12 - elapsed
        budget.projection = self.project(state, year, elapsed, remaining)
        return budget.projection.forecast_balance_bn

    @staticmethod
    def _forecast_average(
        recent: Iterable[float],
        fallback: float,
        current_ytd: float,
        elapsed: int,
    ) -> float:
        values = list(recent)
        if values:
            return float(fmean(values))
        if elapsed > 0:
            return float(current_ytd / elapsed)
        return float(fallback)

    def project(
        self,
        state: MacroState,
        year: Optional[int] = None,
        elapsed: Optional[int] = None,
        remaining: Optional[int] = None,
    ) -> BudgetProjection:
        budget = state.budget
        month = max(0, state.month_tick)
        year = year or self.budget_year(max(1, month))
        if elapsed is None:
            elapsed = min(12, max(0, ((month - 1) % 12) + 1 if month > 0 else 0))
        if remaining is None:
            remaining = 12 - elapsed

        avg_revenue = self._forecast_average(
            budget.recent_revenue_bn,
            state.fiscal.total_tax_revenue_bn,
            budget.ytd_revenue_bn,
            elapsed,
        )
        avg_spending = self._forecast_average(
            budget.recent_primary_expenditure_bn,
            state.fiscal.primary_expenditure_bn,
            budget.ytd_primary_expenditure_bn,
            elapsed,
        )
        avg_interest = self._forecast_average(
            budget.recent_interest_bn,
            state.fiscal.debt_interest_service_bn,
            budget.ytd_interest_bn,
            elapsed,
        )

        forecast_revenue = budget.ytd_revenue_bn + remaining * avg_revenue
        forecast_spending = budget.ytd_primary_expenditure_bn + remaining * avg_spending
        forecast_interest = budget.ytd_interest_bn + remaining * avg_interest
        forecast_balance = forecast_revenue - forecast_spending - forecast_interest
        forecast_debt = state.fiscal.sovereign_debt_bn + (forecast_balance - budget.ytd_balance_bn)
        nominal_gdp = max(1.0, state.nominal_gdp_bn)

        return BudgetProjection(
            current_year=year,
            as_of_month=month,
            months_elapsed=elapsed,
            months_remaining=remaining,
            ytd_revenue_bn=budget.ytd_revenue_bn,
            ytd_primary_expenditure_bn=budget.ytd_primary_expenditure_bn,
            ytd_interest_bn=budget.ytd_interest_bn,
            ytd_balance_bn=budget.ytd_balance_bn,
            forecast_revenue_bn=forecast_revenue,
            forecast_primary_expenditure_bn=forecast_spending,
            forecast_interest_bn=forecast_interest,
            forecast_balance_bn=forecast_balance,
            forecast_deficit_gdp=-forecast_balance / nominal_gdp,
            forecast_debt_gdp=forecast_debt / nominal_gdp,
            forecast_debt_bn=forecast_debt,
        )

    @staticmethod
    def force_prorogation(state: MacroState) -> None:
        """Executive choice to roll over the previous budget instead of a new PGE."""
        state.budget.prorogued = True
        state.budget.phase = "PROROGUED"
        state.budget.years_prorogued += 1
        state.fiscal.budget_prorogued = True
        state.budget.last_outcome = "Executive forced prorogation; previous baseline locked"

    @staticmethod
    def is_policy_locked(state: MacroState) -> bool:
        return bool(state.budget.prorogued or state.fiscal.troika_memorandum_active)
