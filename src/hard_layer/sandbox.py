"""
Phase 1 Benchmark & Headless Sandbox Runner (Section 6.2).
Verifies that a 48-month simulation runs in <0.5 seconds with zero player input
and maintains a realistic, non-exploding baseline equilibrium under stochastic
oil/climate/ECB shocks, as well as demonstrating the Clamped Enum Bridge.
"""

from __future__ import annotations
import time
from typing import List
import numpy as np

from .state import CohortId, SectorId, MacroState
from .engine import HardLayerEngine
from .clamped_bridge import (
    ClampedPolicyPayload,
    DiagnosticChannel,
    DiegeticDiagnosticClue,
    ImpactTier,
    LagArchetype,
    TargetVariable,
)


def print_trajectory_table(title: str, history: List[MacroState], stride: int = 6) -> None:
    print(f"\n{'=' * 108}")
    print(f" {title}")
    print(f"{'=' * 108}")
    header = (
        f"{'Month':>5} | {'Ann.GDP':>8} | {'RealGr%':>7} | {'Unemp%':>6} | "
        f"{'Y.Unemp%':>8} | {'CPI%':>5} | {'YouthCPI%':>9} | {'ECB%':>5} | "
        f"{'Spread':>7} | {'Debt/GDP':>8} | {'Hucha(Bn)':>9} | {'Budget':>9} | "
        f"{'ProjDef%':>8} | {'Poll%':>5}"
    )
    print(header)
    print("-" * 132)
    for st in history:
        if st.month_tick == 1 or st.month_tick % stride == 0 or st.month_tick == len(history):
            youth_cpi = st.cohorts[CohortId.YOUTH_PRECARIAT].cohort_cpi_annual * 100.0
            print(
                f"{st.month_tick:5d} | "
                f"{st.annualized_gdp_bn:7.1f}B | "
                f"{st.real_gdp_growth_annual * 100.0:6.2f}% | "
                f"{st.unemployment_rate * 100.0:5.2f}% | "
                f"{st.youth_unemployment_rate * 100.0:7.2f}% | "
                f"{st.headline_cpi_annual * 100.0:4.2f}% | "
                f"{youth_cpi:8.2f}% | "
                f"{st.exogenous.ecb_rate * 100.0:4.2f}% | "
                f"{st.fiscal.sovereign_spread_bps:5.0f}bp | "
                f"{st.debt_to_gdp_ratio * 100.0:7.1f}% | "
                f"{st.fiscal.pension_reserve_fund_bn:8.2f}B | "
                f"{st.budget.phase:>9} | "
                f"{st.budget.projection.forecast_deficit_gdp * 100.0:7.2f}% | "
                f"{st.headline_voting_intention_gov:4.1f}%"
            )
    print("=" * 132)


def run_phase1_verification() -> dict:
    # 1. Single 48-month speed & equilibrium check (warm-up + timed run)
    warmup_engine = HardLayerEngine(seed=101, enable_stochastic_shocks=True)
    warmup_engine.run_simulation(48)

    t0 = time.perf_counter()
    engine = HardLayerEngine(seed=42, enable_stochastic_shocks=True)
    history = engine.run_simulation(48)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    print_trajectory_table(
        f"PHASE 1 BASELINE EQUILIBRIUM (48 Months, Zero Player Input, Seed=42) - Runtime: {elapsed_ms:.2f} ms",
        history,
        stride=6,
    )

    # 2. Multi-seed Monte Carlo Stability Verification (25 seeds x 48 months)
    mc_t0 = time.perf_counter()
    max_spread_seen = 0.0
    min_gdp_seen = 9999.0
    max_gdp_seen = 0.0
    for seed in range(1, 26):
        mc_eng = HardLayerEngine(seed=seed, enable_stochastic_shocks=True)
        mc_hist = mc_eng.run_simulation(48)
        for st in mc_hist:
            max_spread_seen = max(max_spread_seen, st.fiscal.sovereign_spread_bps)
            min_gdp_seen = min(min_gdp_seen, st.annualized_gdp_bn)
            max_gdp_seen = max(max_gdp_seen, st.annualized_gdp_bn)
    mc_elapsed_ms = (time.perf_counter() - mc_t0) * 1000.0
    avg_per_48m_ms = mc_elapsed_ms / 25.0

    print(
        f"\n[Monte Carlo Verification: 25 x 48-month runs]"
        f"\n  - Average 48-month execution time : {avg_per_48m_ms:.2f} ms (Target: < 500.0 ms)"
        f"\n  - Annualized GDP range across runs: [{min_gdp_seen:.1f}B, {max_gdp_seen:.1f}B] EUR"
        f"\n  - Max Sovereign Spread in baseline: {max_spread_seen:.1f} bps (Troika threshold: 550 bps)"
    )

    # 3. Stress Test: Unfunded Populist Spending Spree + Rent Freeze Cobra Effect via Clamped Bridge
    stress_engine = HardLayerEngine(seed=42, enable_stochastic_shocks=True)
    # Simulate an aggressive unfunded spending hike + tax cut + sloppy rent cap at Month 6
    emitted_clues = []
    for m in range(1, 49):
        if m == 6:
            # Player boosts transfers/subsidies and cuts taxes without funding
            stress_engine.state.fiscal.spend_energy_subsidies_bn += 1.5
            stress_engine.state.fiscal.spend_healthcare_bn += 1.2
            stress_engine.state.fiscal.spend_regional_transfers_bn += 1.2
            stress_engine.state.fiscal.corporate_tax_rate -= 0.03

            # DMaster activates Agent_Cobra_Supply_Freeze & Agent_Bond_Vigilante via Clamped Bridge
            stress_engine.apply_clamped_policy(
                ClampedPolicyPayload(
                    source_agent="Agent_Cobra_Supply_Freeze",
                    policy_id="LAW_RENT_CAP_UNet",
                    target_variable=TargetVariable.SECTOR_5_TO_6_TOURIST_DIVERSION,
                    impact_tier=ImpactTier.HIGH_INCREASE,
                    lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                    diegetic_diagnostic_clue=DiegeticDiagnosticClue(
                        channel=DiagnosticChannel.TECHNICAL_MINISTRY_MEMO,
                        source_agent="Agent_Cobra_Supply_Freeze",
                        headline_or_memo=(
                            "Land Registry data shows a 14% drop in long-term lease renewals in Madrid "
                            "and Barcelona, accompanied by a surge in seasonal tourist license applications."
                        ),
                        trigger_delay_months=2,
                    ),
                )
            )
            stress_engine.apply_clamped_policy(
                ClampedPolicyPayload(
                    source_agent="Agent_Bond_Vigilante",
                    policy_id="UNFUNDED_EXPANSION_M6",
                    target_variable=TargetVariable.EXPECTED_DEFICIT_NUDGE,
                    impact_tier=ImpactTier.HIGH_INCREASE,
                    lag_archetype=LagArchetype.PERSISTENT,
                    diegetic_diagnostic_clue=DiegeticDiagnosticClue(
                        channel=DiagnosticChannel.INVESTIGATIVE_PRESS,
                        source_agent="Agent_Bond_Vigilante",
                        headline_or_memo=(
                            "Financial Daily: Primary dealers demand higher risk premium on 10-year Bonos "
                            "as unfunded spending commitments breach Brussels SGP guardrails."
                        ),
                        trigger_delay_months=1,
                    ),
                )
            )
            stress_engine.apply_clamped_policy(
                ClampedPolicyPayload(
                    source_agent="Agent_Bond_Vigilante",
                    policy_id="UNFUNDED_EXPANSION_SPREAD_M6",
                    target_variable=TargetVariable.SOVEREIGN_SPREAD_NUDGE,
                    impact_tier=ImpactTier.HIGH_INCREASE,
                    lag_archetype=LagArchetype.RAMP_UP_3_TO_9M,
                )
            )
        _, clues = stress_engine.step_month()
        for c in clues:
            emitted_clues.append((m, c))

    print_trajectory_table(
        "STRESS TEST: UNFUNDED POPULIST EXPANSION + COBRA RENT FREEZE AT MONTH 6",
        stress_engine.history,
        stride=6,
    )
    print("\n[Diegetic Diagnostic Clues Emitted During Stress Test]:")
    for tick, clue in emitted_clues:
        print(f"  * Month {tick:2d} [{clue.channel.value}] ({clue.source_agent}): {clue.headline_or_memo}")

    return {
        "single_run_ms": elapsed_ms,
        "avg_mc_run_ms": avg_per_48m_ms,
        "baseline_final_state": history[-1],
        "stress_final_state": stress_engine.history[-1],
    }


def run_phase2_budget_verification() -> dict:
    """Headless demonstration of the PGE lifecycle, prorogation and Troika."""
    approved = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
    approved.run_simulation(10)
    approved.budget.vote(approved.state, True, note="Sandbox approval")
    approved.run_simulation(3)

    rejected = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
    rejected.run_simulation(10)
    rejected.budget.vote(rejected.state, False, note="Sandbox rejection")
    rejected.run_simulation(3)

    troika = HardLayerEngine(seed=42, enable_stochastic_shocks=False)
    troika.state.fiscal.troika_memorandum_active = True
    troika.run_simulation(1)

    print("\n[AUTOMATIC BUDGET / PGE LIFECYCLE VERIFICATION]")
    for label, engine in (("approved", approved), ("rejected", rejected), ("troika", troika)):
        st = engine.state
        print(
            f"  - {label:8s}: phase={st.budget.phase:9s} "
            f"active_year={st.budget.active_budget_year} "
            f"prorogued={st.budget.prorogued} "
            f"auto={st.budget.auto_approve} "
            f"cut={100.0 * (1.0 - st.budget.troika_cut_factor):5.1f}%"
        )
    return {
        "approved_phase": approved.state.budget.phase,
        "rejected_phase": rejected.state.budget.phase,
        "troika_phase": troika.state.budget.phase,
    }


if __name__ == "__main__":
    run_phase1_verification()
    run_phase2_budget_verification()
