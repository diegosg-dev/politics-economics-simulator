"""FastAPI transport for the integrated political-economy campaign.

The Campaign orchestrator owns simulation ordering. This module only validates
requests, applies player commands and serializes Hard/Soft Layer snapshots.
"""

from __future__ import annotations
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
import math
import threading
from typing import Any, Dict, List, Literal, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.i18n import COUNTRIES, ByCountry, set_country, tr
from src.hard_layer import (
    CohortId,
    SectorId,
    ClampedPolicyPayload,
    DiagnosticChannel,
    ImpactTier,
    LagArchetype,
    TargetVariable,
    MacroState,
    BUDGET_SPENDING_KEYS,
    BUDGET_TAX_KEYS,
)
from src.game import Campaign, save
from src.game.decisions import Desk
from src.soft_layer.engine import PRIORITIES
from src.soft_layer.state import ConversationTurn
from src.soft_layer import BILL_CATALOG, MemoryEntry
from src.web.data_catalog import CATALOG, catalog_payload, resolve_value
from src.dmaster.dialogue import POSITIONS
from src.dmaster import (
    ConversationalDialogueEngine,
    DialogueMessage,
    DraftedBillAnalysis,
    GatingRouter,
    LegislativeDraftingDesk,
)
from src.game.scenarios import apply_scenario
from src.game.translator import translate
from src.web.desk_api import build_router


@asynccontextmanager
async def _open_app(_: FastAPI):
    resume_saved_game()
    yield


app = FastAPI(title="Mandate - Political Economy Campaign", lifespan=_open_app)
STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Under prorogation or a Troika programme the executive may not alter the
# ordinary appropriations or statutory tax schedule through the sandbox.
LOCKED_FISCAL_LEVERS = (
    set(BUDGET_SPENDING_KEYS)
    | set(BUDGET_TAX_KEYS)
    | {
        "corporate_rd_tax_credit_bn",
        "payroll_tax_employee_share",
        "minimum_wage_smi_k",
        "firing_cost_indef_months",
    }
)
LOCKED_COHORT_TAX_LEVERS = {
    "irpf_youth",
    "irpf_prime_working",
    "irpf_high_skill",
    "irpf_capitalists",
    "irpf_retirees",
}


class SandboxSession:
    def __init__(self, seed: int = 42, enable_stochastic_shocks: bool = True, country: str = "es") -> None:
        self.seed = seed
        self.enable_stochastic_shocks = enable_stochastic_shocks
        self.campaign = Campaign(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks, story=True, country=country)
        self.fresh = True  # Nobody has chosen a country yet
        self.engine = self.campaign.hard
        self.politics = self.campaign.politics
        self.snapshots: List[Dict[str, Any]] = [self.serialize_state(self.engine.state)]
        self.political_snapshots: List[Dict[str, Any]] = [self.serialize_politics()]

    def reset(self, seed: int = 42, enable_stochastic_shocks: bool = True, scenario: Optional[str] = None,
              story: bool = True, country: Optional[str] = None) -> None:
        country = country or self.campaign.country
        self.fresh = False
        self.seed = seed
        self.enable_stochastic_shocks = enable_stochastic_shocks
        self.campaign = Campaign(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks, story=story and not scenario, country=country)
        if scenario:
            apply_scenario(self.campaign, scenario)
            # The first crisis and the starting point must match the scenario.
            self.campaign.desk = Desk(self.campaign, seed=seed, story=story)
        self.engine = self.campaign.hard
        self.politics = self.campaign.politics
        self.snapshots = [self.serialize_state(self.engine.state)]
        self.political_snapshots = [self.serialize_politics()]

    def saved(self) -> Dict[str, Any]:
        return {name: getattr(self, name) for name in ("seed", "enable_stochastic_shocks", "campaign", "snapshots", "political_snapshots")}

    def resume(self, game: Dict[str, Any]) -> None:
        for name, value in game.items():
            setattr(self, name, value)
        set_country(self.campaign.country)
        self.engine, self.politics, self.fresh = self.campaign.hard, self.campaign.politics, False

    def step(self, months: int = 1, stop_at_term: bool = False, stop_at_crisis: bool = False) -> None:
        for done in range(months):
            if stop_at_term and self.politics.state.campaign_status != "ACTIVE":
                break
            if stop_at_crisis and done and self.campaign.desk.active is not None:
                break
            st, _ = self.campaign.step_month()
            self.snapshots.append(self.serialize_state(st))
            self.political_snapshots.append(self.serialize_politics())

    def serialize_politics(self) -> Dict[str, Any]:
        raw = asdict(self.politics.state)
        for bill in raw["bills"]:
            # Side effects stay unknown until somebody in the country notices them.
            for key in ("hidden_payloads", "replaced_schedules", "lever_changes", "custom_payloads", "strengths", "mood"):
                bill.pop(key, None)
        raw["vote_previews"] = {}
        for bill in self.politics.state.bills:
            if bill.status == "IN_PARLIAMENT":
                vote = self.politics.preview_vote(bill)
                raw["vote_previews"][bill.bill_id] = {**asdict(vote), "passes": vote.passes, **self.politics.odds(vote, bill.territorial_pacts)}
        proposal = self.engine.state.budget.proposal
        if proposal and proposal.status in {"DRAFT", "SUBMITTED"}:
            vote = self.politics.preview_budget_vote(proposal, self.engine.state)
            raw["budget_vote"] = {**asdict(vote), "passes": vote.passes, **self.politics.odds(vote)}
            if COUNTRIES[self.campaign.country].language == "fr":
                lean = {key: vote.bloc_support[key] - bloc.support for key, bloc in self.politics.state.blocs.items()}
                raw["budget_vote"]["censure"] = self.politics.censure_odds(lean, 0.4)
        return raw

    def sync_current(self) -> None:
        self.snapshots[-1] = self.serialize_state(self.engine.state)
        self.political_snapshots[-1] = self.serialize_politics()

    def serialize_state(self, st: MacroState) -> Dict[str, Any]:
        raw = asdict(st)
        raw["cohorts"] = {}
        for k, coh in st.cohorts.items():
            raw["cohorts"][str(int(k))] = asdict(coh)

        raw["sectors"] = {}
        for k, sec in st.sectors.items():
            raw["sectors"][str(int(k))] = {
                **asdict(sec),
                "energy_elasticity": sec.energy_elasticity,
                "formal_labor": sec.formal_labor,
                "total_labor": sec.total_labor,
                "shadow_share": sec.shadow_share,
                "temp_share_formal": sec.temp_share_formal,
            }

        raw["fiscal"]["tau_ss_worker"] = st.fiscal.tau_ss_worker
        raw["fiscal"]["tau_ss_employer"] = st.fiscal.tau_ss_employer
        raw["budget_indexation"] = {
            "rules": [
                {
                    "program": rule.program,
                    "enabled": rule.enabled,
                    "real_driver": rule.real_driver,
                    "driver_cohort": rule.driver_cohort,
                    "real_elasticity": rule.real_elasticity,
                    "cost_inflation_premium": rule.cost_inflation_premium,
                }
                for rule in st.budget.indexation_rules.values()
            ],
            "approved_spending_real_bn": st.budget.approved_spending_real_bn,
            "last_indexed_spending_real_bn": st.budget.last_indexed_spending_real_bn,
            "reference": st.budget.indexation_reference,
            "diagnostics": st.budget.indexation_diagnostics,
        }
        raw["budget"]["policy_locked"] = bool(
            st.budget.prorogued or st.fiscal.troika_memorandum_active
        )
        raw["budget"]["locked_spending_keys"] = list(BUDGET_SPENDING_KEYS)
        raw["budget"]["locked_tax_keys"] = list(BUDGET_TAX_KEYS)
        return raw

    def get_full_payload(self) -> Dict[str, Any]:
        here = COUNTRIES[self.campaign.country]
        current_offsets, _ = self.engine.bridge.compute_clamped_offsets(self.engine.state.month_tick)
        return {
            "country": {"code": here.code, "name": here.name, "language": here.language, "seats": here.seats, "majority": here.majority, "president": here.president},
            "fresh": self.fresh,
            "seed": self.seed,
            "enable_stochastic_shocks": self.enable_stochastic_shocks,
            "current": self.snapshots[-1],
            "budget_indexation": self.snapshots[-1].get("budget_indexation"),
            "history": self.snapshots,
            "politics": self.political_snapshots[-1],
            "political_history": self.political_snapshots,
            "desk": self.campaign.desk.payload(),
            "priorities": dict(PRIORITIES),
            "positions": dict(POSITIONS),
            "bill_catalog": [
                {
                    "definition_id": definition.definition_id,
                    "title": definition.title,
                    "summary": definition.summary,
                    "political_cost": definition.political_cost,
                    "controversy": definition.controversy,
                    "sponsors": list(definition.sponsors),
                    "effects": [
                        {
                            "target": effect.target.value,
                            "tier": effect.tier.value,
                            "lag": effect.lag.value,
                        }
                        for effect in definition.effects
                    ],
                }
                for definition in BILL_CATALOG.values()
            ],
            "active_schedules": [
                {
                    "start_month": s.start_month,
                    "clue_emitted": s.clue_emitted,
                    "payload": s.payload.model_dump(),
                }
                for s in self.engine.bridge.active_schedules
                if s.payload.source_agent not in {"Unseen_Consequence", "How_People_React"}
            ],
            "current_clamped_offsets": {k.value: v for k, v in current_offsets.items()},
            "emitted_clues": [
                {
                    "month": m,
                    "channel": c.channel.value,
                    "source_agent": c.source_agent,
                    "headline_or_memo": c.headline_or_memo,
                }
                for m, c in self.engine.bridge.emitted_clues_history
            ],
            "enums": {
                "target_variables": [e.value for e in TargetVariable],
                "impact_tiers": [e.value for e in ImpactTier],
                "lag_archetypes": [e.value for e in LagArchetype],
                "diagnostic_channels": [e.value for e in DiagnosticChannel],
            },
        }


SESSION = SandboxSession(seed=42, enable_stochastic_shocks=True)
# FastAPI runs these handlers in several threads, and a forecast copies the game.
SESSION_LOCK = threading.RLock()


def resume_saved_game() -> None:
    path = save.save_file()
    game = save.read(path) if path else None
    if game:
        with SESSION_LOCK:
            SESSION.resume(game)


@app.middleware("http")
async def keep_game(request: Request, call_next):
    """Save after every request that may have changed the game."""
    response = await call_next(request)
    path = request.url.path
    if request.method == "POST" and response.status_code < 400 and not path.startswith(NOT_SAVED):
        await run_in_threadpool(_keep)
    return response


NOT_SAVED = ("/api/ai", "/api/data/", "/api/desk/draft", "/api/desk/envision", "/api/desk/imagine", "/api/desk/dilemma/envision")


def _keep() -> None:
    path = save.save_file()
    if path is None:
        return
    try:
        with SESSION_LOCK:
            save.write(path, SESSION.saved())
    except OSError:
        pass  # A full or read-only disk must not stop the game.
app.include_router(build_router(lambda: SESSION, SESSION_LOCK))


class StepRequest(BaseModel):
    months: int = 1
    stop_at_term: bool = False
    stop_at_crisis: bool = False


class ResetRequest(BaseModel):
    seed: int = 42
    enable_stochastic_shocks: bool = True
    scenario: Optional[str] = None
    country: Optional[Literal["es", "fr", "fr-president"]] = None  # None keeps the country being played
    story: bool = True  # False plays the economy without crises on the desk


class CustomBillRequest(BaseModel):
    title: str
    text: str
    route: str = "ordinary"


class BillAmendRequest(BaseModel):
    bill_id: str
    amendment_text: str


class CabinetReshuffleRequest(BaseModel):
    portfolio: str
    new_minister_faction: str


class ConversationalMeetingRequest(BaseModel):
    stakeholder_id: str
    message: str = Field(min_length=1, max_length=1200)
    history: List[Dict[str, str]] = Field(default_factory=list)


class BookmarkRequest(BaseModel):
    name: str


class BudgetActionRequest(BaseModel):
    action: str
    approve: Optional[bool] = None
    auto_approve: Optional[bool] = None
    enabled: Optional[bool] = None
    note: str = ""


class PriorityRequest(BaseModel):
    month: int
    priority: str


class BillRequest(BaseModel):
    definition_id: str
    route: str = "ordinary"
    urgent_necessity: bool = False


class WhipRequest(BaseModel):
    bill_id: str


class PactRequest(BaseModel):
    bill_id: str
    bloc_id: str


class MeetingRequest(BaseModel):
    stakeholder_id: str
    approach: str = "listen"


class PromiseRequest(BaseModel):
    stakeholder_id: str


class DataSeriesRequest(BaseModel):
    series_ids: List[str] = Field(default_factory=list)
    selectors: Dict[str, List[Any]] = Field(default_factory=dict)
    month_from: Optional[int] = None
    month_to: Optional[int] = None
    transform: str = "LEVEL"


class IndexationRuleRequest(BaseModel):
    program: str
    enabled: Optional[bool] = None
    real_driver: Optional[str] = None
    driver_cohort: Optional[int] = None
    real_elasticity: Optional[float] = None
    cost_inflation_premium: Optional[float] = None


class CorrespondenceRequest(BaseModel):
    correspondence_id: str
    response: str


class LeverUpdateRequest(BaseModel):
    # Bucket 1: Social Security, Pension Actuarial Vintage & ERTE (Sec 3.6 & 3.7.7)
    payroll_tax_rate_ss: Optional[float] = None
    payroll_tax_employee_share: Optional[float] = None
    pension_reserve_fund_bn: Optional[float] = None
    monthly_pension_per_retiree_k: Optional[float] = None
    min_pension_per_retiree_k: Optional[float] = None
    pension_replacement_rate_rho: Optional[float] = None
    pension_sustainability_factor_psi: Optional[float] = None
    monthly_unemp_benefit_k: Optional[float] = None
    retirement_age: Optional[float] = None
    cpi_pension_indexation: Optional[bool] = None
    erte_decree_active: Optional[bool] = None
    enable_intra_year_seasonality: Optional[bool] = None

    # Bucket 2: Taxes, VAT, Inheritance, Bank Windfall & Labor Regulations (Sec 3.4, 3.6, 3.7.5)
    corporate_tax_rate: Optional[float] = None
    corporate_rd_tax_credit_bn: Optional[float] = None
    wealth_tax_rate: Optional[float] = None
    inheritance_tax_rate: Optional[float] = None
    bank_windfall_tax_rate: Optional[float] = None
    vat_general: Optional[float] = None
    vat_reduced: Optional[float] = None
    vat_super_reduced: Optional[float] = None
    minimum_wage_smi_k: Optional[float] = None
    firing_cost_indef_months: Optional[float] = None

    # Cohort IRPF Effective Tax Rates & MPCs (Sec 3.2)
    irpf_youth: Optional[float] = None
    irpf_prime_working: Optional[float] = None
    irpf_high_skill: Optional[float] = None
    irpf_capitalists: Optional[float] = None
    irpf_retirees: Optional[float] = None

    mpc_youth: Optional[float] = None
    mpc_prime_working: Optional[float] = None
    mpc_high_skill: Optional[float] = None
    mpc_capitalists: Optional[float] = None
    mpc_retirees: Optional[float] = None

    # Bucket 2: Monthly Spending Allocations & Water Infrastructure Share (EUR Bn / month) (Sec 3.6 & 3.7.4)
    spend_healthcare_bn: Optional[float] = None
    spend_basic_ed_bn: Optional[float] = None
    spend_higher_ed_fp_bn: Optional[float] = None
    spend_rd_subsidies_bn: Optional[float] = None
    spend_infrastructure_bn: Optional[float] = None
    water_infra_share_theta: Optional[float] = None
    spend_energy_subsidies_bn: Optional[float] = None
    spend_youth_hiring_bn: Optional[float] = None
    spend_public_admin_bn: Optional[float] = None
    spend_regional_transfers_bn: Optional[float] = None

    # Sovereign Debt, Treasury Cash Account (TCA_t), Letras/Bonos & Spread Parameters (Sec 3.6 & 3.7.7)
    sovereign_debt_bn: Optional[float] = None
    sovereign_debt_short_letras_bn: Optional[float] = None
    sovereign_debt_long_bonos_bn: Optional[float] = None
    treasury_cash_account_bn: Optional[float] = None
    treasury_cash_min_buffer_bn: Optional[float] = None
    debt_to_gdp_target_bar: Optional[float] = None
    spread_theta_1: Optional[float] = None
    spread_theta_2: Optional[float] = None
    spread_theta_3: Optional[float] = None
    spread_max_bps: Optional[float] = None
    spread_corp_passthrough_chi: Optional[float] = None
    regional_execution_multiplier: Optional[float] = None
    state_capacity_xi: Optional[float] = None

    # Exogenous World, Ornstein-Uhlenbeck & ECB Taylor Rule Parameters (Sec 3.1)
    enable_stochastic_shocks: Optional[bool] = None
    oil_price: Optional[float] = None
    oil_price_bar: Optional[float] = None
    oil_vartheta: Optional[float] = None
    oil_sigma: Optional[float] = None
    oil_jump_lambda: Optional[float] = None
    ez_output_gap: Optional[float] = None
    ez_inflation_annual: Optional[float] = None
    ez_inflation_target: Optional[float] = None
    climate_drought_index: Optional[float] = None
    ecb_rate: Optional[float] = None
    ecb_rho: Optional[float] = None
    ecb_r_star: Optional[float] = None
    ecb_phi_pi: Optional[float] = None
    ecb_phi_y: Optional[float] = None
    ecb_omega_dom: Optional[float] = None

    # Expectations, Banking CAR/NPL, Public Infra Stocks & Housing Market Overrides (Sec 3.3, 3.5, 3.7.4, 3.7.5)
    expected_inflation_12m: Optional[float] = None
    expected_deficit_gdp_12m: Optional[float] = None
    institutional_credibility: Optional[float] = None
    housing_stock_index: Optional[float] = None
    tourist_rental_share: Optional[float] = None
    market_rent_index: Optional[float] = None
    house_price_index: Optional[float] = None
    green_energy_share: Optional[float] = None
    public_infra_grid_rail_bn: Optional[float] = None
    public_infra_water_bn: Optional[float] = None
    bank_car_ratio: Optional[float] = None
    bank_npl_ratio: Optional[float] = None

    # Sectoral Strike Disruptions d_{strike,j,t} \in [0, 0.35] (Sec 3.7.1.B)
    strike_s1: Optional[float] = None
    strike_s2: Optional[float] = None
    strike_s3: Optional[float] = None
    strike_s4: Optional[float] = None
    strike_s5: Optional[float] = None
    strike_s6: Optional[float] = None
    strike_s7: Optional[float] = None


def _page(name: str) -> str:
    """The page, marked with the language of the game so that it opens translated."""
    text = (Path(__file__).parent / name).read_text(encoding="utf-8")
    here = COUNTRIES[SESSION.campaign.country]
    return text.replace('<html lang="en">', f'<html lang="{here.language}"{" data-role=president" if here.president else ""}>', 1)


@app.get("/", response_class=HTMLResponse)
def get_dashboard_ui() -> str:
    return _page("index.html")


@app.get("/explorer", response_class=HTMLResponse)
def get_explorer_ui() -> str:
    return _page("explorer.html")


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    return SESSION.get_full_payload()


@app.post("/api/step")
def step_simulation(req: StepRequest) -> Dict[str, Any]:
    if req.months < 1 or req.months > 240:
        raise HTTPException(status_code=400, detail=tr("Months must be between 1 and 240."))
    with SESSION_LOCK:
        SESSION.step(req.months, stop_at_term=req.stop_at_term, stop_at_crisis=req.stop_at_crisis)
        return SESSION.get_full_payload()


@app.post("/api/reset")
def reset_simulation(req: ResetRequest) -> Dict[str, Any]:
    with SESSION_LOCK:
        SESSION.reset(seed=req.seed, enable_stochastic_shocks=req.enable_stochastic_shocks, scenario=req.scenario, story=req.story,
                      country=req.country)
        return SESSION.get_full_payload()


@app.get("/api/budget")
def get_budget() -> Dict[str, Any]:
    return SESSION.snapshots[-1]["budget"]


@app.post("/api/budget/action")
def budget_action(req: BudgetActionRequest) -> Dict[str, Any]:
    """Advance or configure the annual PGE lifecycle.

    Simulation ticks remain the only source of time advancement. These actions
    let the player table, amend, approve or reject the current proposal.
    """
    engine = SESSION.engine
    st = engine.state
    budget = engine.budget
    action = req.action.strip().lower()

    if action == "propose":
        if st.fiscal.troika_memorandum_active:
            raise HTTPException(
                status_code=409,
                detail=tr("A Troika programme replaces the ordinary PGE process."),
            )
        if budget_proposal := st.budget.proposal:
            if budget_proposal.status in {"DRAFT", "SUBMITTED"}:
                budget.sync_proposal(st)
            else:
                budget.create_proposal(st, note=req.note or tr("Player proposal"))
        else:
            budget.create_proposal(st, note=req.note or tr("Player proposal"))
    elif action == "submit":
        budget.submit_proposal(st)
    elif action == "approve":
        budget.vote(st, True, note=req.note or tr("Approved by parliament"))
    elif action == "reject":
        budget.vote(st, False, note=req.note or tr("Rejected by parliament"))
    elif action == "set_auto_approve":
        st.budget.auto_approve = bool(req.auto_approve)
        st.budget.last_outcome = (
            tr("December parliamentary vote enabled")
            if st.budget.auto_approve
            else tr("December parliamentary vote disabled; explicit vote required")
        )
    elif action == "set_enabled":
        st.budget.enabled = bool(req.enabled)
        st.budget.last_outcome = (
            tr("Automatic budget rules enabled")
            if st.budget.enabled
            else tr("Automatic budget rules disabled (manual PGE only)")
        )
    elif action == "force_prorogation":
        st.budget.prorogued = True
        st.budget.phase = "PROROGUED"
        st.budget.years_prorogued += 1
        st.fiscal.budget_prorogued = True
        st.budget.last_outcome = tr("Executive forced prorogation; previous baseline locked")
    else:
        raise HTTPException(status_code=400, detail=tr("Unknown budget action: {action}", action=req.action))

    SESSION.sync_current()
    return SESSION.get_full_payload()


DATA_CATALOG = ByCountry(catalog_payload(), catalog_payload)


def _selected_series(series_ids: List[str]):
    unknown = [series_id for series_id in series_ids if series_id not in CATALOG]
    if unknown:
        raise HTTPException(status_code=400, detail={"message": tr("Unknown data series."), "unknown_series": unknown[:20]})
    return [CATALOG[series_id] for series_id in series_ids]


def _series_rows(series_ids: List[str], selectors: Dict[str, List[Any]], transform: str):
    specs = _selected_series(series_ids)
    if transform not in {"LEVEL", "CHANGE", "PCT_CHANGE", "INDEX_100", "CUMULATIVE"}:
        raise HTTPException(status_code=400, detail=tr("Unknown transform: {transform}", transform=transform))

    hard_snapshots = SESSION.snapshots
    political_snapshots = SESSION.political_snapshots
    if len(hard_snapshots) != len(political_snapshots):
        raise HTTPException(status_code=500, detail=tr("Hard and political histories are misaligned."))

    default_selectors = DATA_CATALOG["selectors"]
    rows = []
    for spec in specs:
        selector_ids = selectors.get(spec.selector or "", [])
        if spec.selector and not selector_ids:
            selector_ids = [item["id"] for item in default_selectors[spec.selector]]
        elif not spec.selector:
            selector_ids = [None]
        selector_names = DATA_CATALOG["selector_names"]
        for selector_id in selector_ids:
            values: List[float] = []
            months: List[int] = []
            for hard_snapshot, politics_snapshot in zip(hard_snapshots, political_snapshots):
                source = hard_snapshot if spec.source == "hard" else politics_snapshot
                try:
                    values.append(resolve_value(source, spec, selector_id))
                    months.append(int(hard_snapshot["month_tick"]))
                except (KeyError, TypeError, ValueError):
                    values.append(float("nan"))
                    months.append(int(hard_snapshot["month_tick"]))

            output_values = values[:]
            first_finite = next((value for value in values if value == value), 0.0)
            if transform == "CHANGE":
                output_values = [values[i] - values[i - 1] if i and values[i] == values[i] and values[i - 1] == values[i - 1] else float("nan") for i in range(len(values))]
                unit = tr("{unit} Δ/month", unit=spec.unit)
            elif transform == "PCT_CHANGE":
                output_values = [
                    100.0 * (values[i] / values[i - 1] - 1.0)
                    if i and values[i] == values[i] and values[i -1] == values[i - 1] and abs(values[i - 1]) > 1e-12
                    else float("nan")
                    for i in range(len(values))
                ]
                unit = tr("% change / month")
            elif transform == "INDEX_100":
                output_values = [100.0 * value / first_finite if value == value and abs(first_finite) > 1e-12 else float("nan") for value in values]
                unit = tr("Index (first = 100)")
            elif transform == "CUMULATIVE":
                running = 0.0
                output_values = []
                for value in values:
                    if value == value:
                        running += value
                    output_values.append(running)
                unit = tr("{unit} cumulative", unit=spec.unit)
            else:
                unit = spec.unit

            points = [
                {"month": month, "value": value}
                for month, value in zip(months, output_values)
                if value == value
            ]
            rows.append({
                "series_id": spec.series_id,
                "label": spec.label,
                "group": spec.group,
                "subgroup": spec.subgroup,
                "unit": unit,
                "unit_kind": spec.unit_kind,
                "value_kind": spec.value_kind,
                "source": spec.source,
                "transform": transform,
                "selector": spec.selector,
                "selector_id": None if selector_id is None else str(selector_id),
                "selector_label": None if selector_id is None else selector_names.get(spec.selector or "", {}).get(str(selector_id), str(selector_id)),
                "description": spec.description,
                "points": points,
            })
    return rows


def _data_csv(rows: List[Dict[str, Any]]) -> str:
    lines = ["series_id,label,selector_id,selector_label,unit,transform,month,value"]
    for row in rows:
        label = str(row["label"]).replace('"', '""')
        selector_label = str(row.get("selector_label") or "").replace('"', '""')
        for point in row["points"]:
            lines.append(
                f'"{row["series_id"]}","{label}","{row.get("selector_id") or ""}","{selector_label}",'
                f'"{row["unit"]}","{row["transform"]}",{point["month"]},{point["value"]:.10g}'
            )
    return "\n".join(lines) + "\n"


@app.get("/api/data/catalog")
def get_data_catalog() -> Dict[str, Any]:
    return {
        **DATA_CATALOG,
        "month_bounds": {
            "first": SESSION.snapshots[0]["month_tick"] if SESSION.snapshots else 0,
            "last": SESSION.snapshots[-1]["month_tick"] if SESSION.snapshots else 0,
        },
    }


@app.post("/api/data/series")
def get_data_series(req: DataSeriesRequest) -> Dict[str, Any]:
    if not req.series_ids:
        raise HTTPException(status_code=400, detail=tr("Select at least one data series."))
    rows = _series_rows(req.series_ids, req.selectors, req.transform.upper())
    month_from = req.month_from if req.month_from is not None else -10**9
    month_to = req.month_to if req.month_to is not None else 10**9
    if month_from > month_to:
        raise HTTPException(status_code=400, detail=tr("month_from must not exceed month_to."))
    for row in rows:
        row["points"] = [point for point in row["points"] if month_from <= point["month"] <= month_to]
    return {"rows": rows, "row_count": len(rows)}


@app.post("/api/data/export", response_class=PlainTextResponse)
def export_data_series(req: DataSeriesRequest) -> PlainTextResponse:
    if not req.series_ids:
        raise HTTPException(status_code=400, detail=tr("Select at least one data series."))
    rows = _series_rows(req.series_ids, req.selectors, req.transform.upper())
    month_from = req.month_from if req.month_from is not None else -10**9
    month_to = req.month_to if req.month_to is not None else 10**9
    for row in rows:
        row["points"] = [point for point in row["points"] if month_from <= point["month"] <= month_to]
    return PlainTextResponse(
        _data_csv(rows),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=constrained-executive-data.csv"},
    )


@app.get("/api/budget/indexation")
def get_budget_indexation() -> Dict[str, Any]:
    budget = SESSION.engine.state.budget
    return {
        "rules": [
            {
                "program": rule.program,
                "enabled": rule.enabled,
                "real_driver": rule.real_driver,
                "driver_cohort": rule.driver_cohort,
                "real_elasticity": rule.real_elasticity,
                "cost_inflation_premium": rule.cost_inflation_premium,
            }
            for rule in budget.indexation_rules.values()
        ],
        "approved_spending_real_bn": budget.approved_spending_real_bn,
        "last_indexed_spending_real_bn": budget.last_indexed_spending_real_bn,
        "reference": budget.indexation_reference,
        "diagnostics": budget.indexation_diagnostics,
        "prorogued": budget.prorogued,
        "phase": budget.phase,
    }


@app.post("/api/budget/indexation")
def update_budget_indexation(req: IndexationRuleRequest) -> Dict[str, Any]:
    st = SESSION.engine.state
    if req.program not in BUDGET_SPENDING_KEYS:
        raise HTTPException(status_code=400, detail=tr("Unknown appropriation programme: {program}", program=req.program))
    if SESSION.engine.budget.is_policy_locked(st):
        raise HTTPException(status_code=409, detail=tr("Indexation rules are locked during prorogation or a Troika programme."))
    rule = st.budget.indexation_rules.get(req.program)
    if rule is None:
        raise HTTPException(status_code=400, detail=tr("No indexation rule exists for this programme."))
    allowed_drivers = {"fixed_real", "population", "cohort", "gdp", "gdp_per_capita", "wage"}
    if req.real_driver is not None:
        if req.real_driver not in allowed_drivers:
            raise HTTPException(status_code=400, detail=tr("Real driver must be one of: {value}.", value=', '.join(sorted(allowed_drivers))))
        rule.real_driver = req.real_driver
    if req.enabled is not None:
        rule.enabled = bool(req.enabled)
    if req.driver_cohort is not None:
        if req.driver_cohort not in {1, 2, 3, 4, 5, 6}:
            raise HTTPException(status_code=400, detail=tr("Driver cohort must be between 1 and 6."))
        rule.driver_cohort = int(req.driver_cohort)
    if req.real_elasticity is not None:
        rule.real_elasticity = float(max(0.0, min(1.5, req.real_elasticity)))
    if req.cost_inflation_premium is not None:
        rule.cost_inflation_premium = float(max(0.0, min(0.30, req.cost_inflation_premium)))

    st.budget.last_outcome = tr("Indexation rule updated for {program}", program=req.program)
    SESSION.engine.budget._apply_program_indexation(st)
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/priority")
def set_priority(req: PriorityRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.set_priority(req.month, req.priority)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


class ForceBudgetRequest(BaseModel):
    active: bool


@app.post("/api/politics/force-budget")
def force_budget(req: ForceBudgetRequest) -> Dict[str, Any]:
    """France only: decide before December to use article 49.3 if the budget would fail."""
    if COUNTRIES[SESSION.campaign.country].language != "fr":
        raise HTTPException(status_code=409, detail=tr("The Constitution of this country has no such article."))
    SESSION.politics.state.force_budget = req.active
    SESSION.sync_current()
    return SESSION.get_full_payload()


class AppointRequest(BaseModel):
    person: str = Field(max_length=40)


@app.post("/api/politics/prime-minister")
def appoint_prime_minister(req: AppointRequest) -> Dict[str, Any]:
    """The President names, or replaces, the Prime Minister."""
    return _presidential(lambda: SESSION.politics.appoint(req.person))


@app.post("/api/politics/dissolve")
def dissolve_assembly() -> Dict[str, Any]:
    return _presidential(lambda: SESSION.politics.dissolve())


def _presidential(act) -> Dict[str, Any]:
    with SESSION_LOCK:
        try:
            act()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        SESSION.sync_current()
        return SESSION.get_full_payload()


@app.post("/api/politics/bill")
def introduce_bill(req: BillRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.introduce_bill(
            req.definition_id,
            req.route.strip().lower(),
            SESSION.engine.state,
            SESSION.engine,
            req.urgent_necessity,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/whip")
def whip_bill(req: WhipRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.whip_bill(req.bill_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/pact")
def negotiate_pact(req: PactRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.negotiate_pact(req.bill_id, req.bloc_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/meeting")
def meet_stakeholder(req: MeetingRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.meet_stakeholder(req.stakeholder_id, req.approach.strip().lower())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/promise")
def honor_promise(req: PromiseRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.honor_promise(req.stakeholder_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/correspondence")
def answer_correspondence(req: CorrespondenceRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.respond_correspondence(req.correspondence_id, req.response.strip().lower())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/dmaster/bill/analyze")
def analyze_custom_bill(req: CustomBillRequest) -> Dict[str, Any]:
    analysis = LegislativeDraftingDesk.analyze_bill_text(
        title=req.title,
        text=req.text,
        route=req.route.strip().lower(),
        macro=SESSION.engine.state,
        politics=SESSION.politics.state,
    )
    return analysis.model_dump()


@app.post("/api/dmaster/bill/introduce")
def introduce_custom_bill(req: CustomBillRequest) -> Dict[str, Any]:
    """Older entry point for a written bill. The desk does the work."""
    route = "decree" if req.route.strip().lower() == "decree" else "bill"
    with SESSION_LOCK:
        desk = SESSION.campaign.desk
        try:
            draft = desk.fit(translate(f"{req.title}. {req.text}", desk.macro, desk.politics))
            if req.title.strip() and draft.usable:
                draft.title = req.title.strip()[:90]
            desk.decide(draft, route)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        SESSION.sync_current()
        return SESSION.get_full_payload()


@app.post("/api/politics/bill/amend")
def amend_bill(req: BillAmendRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.amend_bill(req.bill_id, req.amendment_text)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/politics/cabinet/reshuffle")
def reshuffle_cabinet(req: CabinetReshuffleRequest) -> Dict[str, Any]:
    try:
        SESSION.politics.reshuffle_cabinet(req.portfolio, req.new_minister_faction)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/dmaster/meeting/chat")
def chat_with_stakeholder(req: ConversationalMeetingRequest) -> Dict[str, Any]:
    state = SESSION.politics.state
    actor = state.stakeholders.get(req.stakeholder_id)
    if not actor or not req.message.strip():
        raise HTTPException(status_code=422, detail=tr("Choose a contact and enter a message."))
    if state.campaign_status != "ACTIVE":
        raise HTTPException(status_code=409, detail=tr("Your term has ended."))
    month = state.month_tick
    history = []
    for turn in actor.conversation:
        history.extend([DialogueMessage(role="player", content=turn.message),
                        DialogueMessage(role="stakeholder", content=turn.reply)])
    if not history:
        history = [DialogueMessage.model_validate(m) for m in req.history[-16:] if "role" in m and "content" in m]
    memories = SESSION.politics.episodic_memories.get(req.stakeholder_id, [])

    turn_output = ConversationalDialogueEngine.converse(
        stakeholder=actor,
        player_message=req.message,
        dialogue_history=history,
        macro=SESSION.engine.state,
        politics=SESSION.politics.state,
        episodic_memories=memories,
    )

    if state is not SESSION.politics.state or state.month_tick != month:
        raise HTTPException(status_code=409, detail=tr("The campaign changed. Please reopen the conversation."))
    # A model plays the part; the size of what one conversation can change is ours.
    for name, limit in (("trust_delta", 8.0), ("satisfaction_delta", 10.0), ("bloc_support_delta", 8.0)):
        value = getattr(turn_output, name)
        setattr(turn_output, name, max(-limit, min(limit, value)) if math.isfinite(value) else 0.0)
    if turn_output.commitment_due_month is not None:
        turn_output.commitment_due_month = max(month + 1, min(month + 24, turn_output.commitment_due_month))
    # Follow-ups can clarify a position but cannot farm goodwill or votes.
    follow_up = bool(actor.conversation and actor.conversation[-1].month == month)
    if follow_up:
        turn_output.trust_delta = min(0, turn_output.trust_delta)
        turn_output.satisfaction_delta = min(0, turn_output.satisfaction_delta)
        turn_output.bloc_support_delta = min(0, turn_output.bloc_support_delta)
    actor.conversation.append(ConversationTurn(month, req.message.strip(), turn_output.spoken_reply, turn_output.leak_triggered))
    del actor.conversation[:-8]
    actor.last_contacted_month = month
    if not follow_up:
        SESSION.politics._log(tr("Spoke privately with {name}.", name=actor.name))

    # Apply deltas
    actor.trust_score = float(max(-100.0, min(100.0, actor.trust_score + turn_output.trust_delta)))
    actor.ideological_satisfaction = float(max(-100.0, min(100.0, actor.ideological_satisfaction + turn_output.satisfaction_delta)))
    if actor.linked_bloc and turn_output.bloc_support_delta != 0.0:
        bloc = SESSION.politics.state.blocs.get(actor.linked_bloc)
        if bloc:
            bloc.support = float(max(0.0, min(100.0, bloc.support + turn_output.bloc_support_delta)))

    # Record commitment if made
    if turn_output.extracted_commitment and any(
        entry.kind == "PROMISE" and not entry.resolved and entry.text == turn_output.extracted_commitment
        for entry in actor.memory
    ):
        turn_output.extracted_commitment = None
    if turn_output.extracted_commitment:
        fiscal_value = getattr(SESSION.engine.state.fiscal, turn_output.commitment_key or "", None)
        if turn_output.commitment_threshold is None or not isinstance(fiscal_value, (float, int)):
            turn_output.commitment_key = None
        actor.memory.append(MemoryEntry(
            month=SESSION.engine.state.month_tick,
            kind="PROMISE",
            text=turn_output.extracted_commitment,
            due_month=turn_output.commitment_due_month or (SESSION.engine.state.month_tick + 6),
            verifiable_key=turn_output.commitment_key,
            target_threshold=turn_output.commitment_threshold,
        ))

    if turn_output.leak_triggered:
        SESSION.politics._news(
            "The Conservative & Business Daily",
            tr("Leaked transcript reveals tense negotiations with {name}", name=actor.name),
            tr("Confidential meeting logs reach reporters following heated closed-door exchanges."),
            "WARNING",
        )

    SESSION.sync_current()
    return {
        "reply": turn_output.spoken_reply,
        "inner_monologue": turn_output.inner_monologue,
        "trust_score": actor.trust_score,
        "ideological_satisfaction": actor.ideological_satisfaction,
        "extracted_commitment": turn_output.extracted_commitment,
        "leak_triggered": turn_output.leak_triggered,
        "full_state": SESSION.get_full_payload(),
    }


@app.post("/api/campaign/bookmark")
def create_campaign_bookmark(req: BookmarkRequest) -> Dict[str, Any]:
    SESSION.campaign.create_bookmark(req.name)
    return {"message": tr("Bookmark '{name}' created.", name=req.name), "bookmarks": list(SESSION.campaign.bookmarks.keys())}


@app.post("/api/campaign/restore")
def restore_campaign_bookmark(req: BookmarkRequest) -> Dict[str, Any]:
    try:
        SESSION.campaign.restore_bookmark(req.name)
        SESSION.sync_current()
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return SESSION.get_full_payload()


@app.post("/api/levers")
def update_levers(req: LeverUpdateRequest) -> Dict[str, Any]:
    st = SESSION.engine.state
    untouched = st.clone()
    f = st.fiscal
    exo = st.exogenous
    exp = st.expectations

    if SESSION.engine.budget.is_policy_locked(st):
        blocked: List[str] = []
        for fld in LOCKED_FISCAL_LEVERS:
            val = getattr(req, fld, None)
            if val is not None and float(val) != float(getattr(f, fld)):
                blocked.append(fld)
        if req.irpf_youth is not None and float(req.irpf_youth) != float(
            st.cohorts[CohortId.YOUTH_PRECARIAT].irpf_effective_rate
        ):
            blocked.append("irpf_youth")
        if req.irpf_prime_working is not None and float(req.irpf_prime_working) != float(
            st.cohorts[CohortId.PRIME_WORKING].irpf_effective_rate
        ):
            blocked.append("irpf_prime_working")
        if req.irpf_high_skill is not None and float(req.irpf_high_skill) != float(
            st.cohorts[CohortId.HIGH_SKILL].irpf_effective_rate
        ):
            blocked.append("irpf_high_skill")
        if req.irpf_capitalists is not None and float(req.irpf_capitalists) != float(
            st.cohorts[CohortId.CAPITALISTS].irpf_effective_rate
        ):
            blocked.append("irpf_capitalists")
        if req.irpf_retirees is not None and float(req.irpf_retirees) != float(
            st.cohorts[CohortId.RETIREES].irpf_effective_rate
        ):
            blocked.append("irpf_retirees")
        if blocked:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": tr("Ordinary spending and tax levers are locked during prorogation/Troika."),
                    "locked_fields": blocked,
                },
            )

    if req.enable_stochastic_shocks is not None:
        SESSION.enable_stochastic_shocks = req.enable_stochastic_shocks
        SESSION.engine.enable_stochastic_shocks = req.enable_stochastic_shocks

    # Direct attribute mappings on FiscalState
    fiscal_fields = [
        "payroll_tax_rate_ss",
        "payroll_tax_employee_share",
        "pension_reserve_fund_bn",
        "monthly_pension_per_retiree_k",
        "min_pension_per_retiree_k",
        "pension_replacement_rate_rho",
        "pension_sustainability_factor_psi",
        "monthly_unemp_benefit_k",
        "retirement_age",
        "cpi_pension_indexation",
        "erte_decree_active",
        "enable_intra_year_seasonality",
        "corporate_tax_rate",
        "corporate_rd_tax_credit_bn",
        "wealth_tax_rate",
        "inheritance_tax_rate",
        "bank_windfall_tax_rate",
        "vat_general",
        "vat_reduced",
        "vat_super_reduced",
        "minimum_wage_smi_k",
        "firing_cost_indef_months",
        "spend_healthcare_bn",
        "spend_basic_ed_bn",
        "spend_higher_ed_fp_bn",
        "spend_rd_subsidies_bn",
        "spend_infrastructure_bn",
        "water_infra_share_theta",
        "spend_energy_subsidies_bn",
        "spend_youth_hiring_bn",
        "spend_public_admin_bn",
        "spend_regional_transfers_bn",
        "sovereign_debt_bn",
        "sovereign_debt_short_letras_bn",
        "sovereign_debt_long_bonos_bn",
        "treasury_cash_account_bn",
        "treasury_cash_min_buffer_bn",
        "debt_to_gdp_target_bar",
        "spread_theta_1",
        "spread_theta_2",
        "spread_theta_3",
        "spread_max_bps",
        "spread_corp_passthrough_chi",
        "regional_execution_multiplier",
        "state_capacity_xi",
    ]
    for fld in fiscal_fields:
        val = getattr(req, fld)
        if val is not None:
            setattr(f, fld, val)

    # Keep total sovereign_debt_bn synchronized if short/long components were updated
    if req.sovereign_debt_short_letras_bn is not None or req.sovereign_debt_long_bonos_bn is not None:
        f.sovereign_debt_bn = float(f.sovereign_debt_short_letras_bn + f.sovereign_debt_long_bonos_bn)
    elif req.sovereign_debt_bn is not None:
        f.sovereign_debt_long_bonos_bn = float(max(50.0, req.sovereign_debt_bn - f.sovereign_debt_short_letras_bn))

    # Cohort IRPF & MPC updates
    cohort_irpf_map = {
        "irpf_youth": CohortId.YOUTH_PRECARIAT,
        "irpf_prime_working": CohortId.PRIME_WORKING,
        "irpf_high_skill": CohortId.HIGH_SKILL,
        "irpf_capitalists": CohortId.CAPITALISTS,
        "irpf_retirees": CohortId.RETIREES,
    }
    for fld, cid in cohort_irpf_map.items():
        val = getattr(req, fld)
        if val is not None:
            st.cohorts[cid].irpf_effective_rate = val
            st.cohorts[cid].irpf_statutory_base = val

    cohort_mpc_map = {
        "mpc_youth": CohortId.YOUTH_PRECARIAT,
        "mpc_prime_working": CohortId.PRIME_WORKING,
        "mpc_high_skill": CohortId.HIGH_SKILL,
        "mpc_capitalists": CohortId.CAPITALISTS,
        "mpc_retirees": CohortId.RETIREES,
    }
    for fld, cid in cohort_mpc_map.items():
        val = getattr(req, fld)
        if val is not None:
            st.cohorts[cid].mpc = val

    # ExogenousState fields
    exo_fields = [
        "oil_price",
        "oil_price_bar",
        "oil_vartheta",
        "oil_sigma",
        "oil_jump_lambda",
        "ez_output_gap",
        "ez_inflation_annual",
        "ez_inflation_target",
        "climate_drought_index",
        "ecb_rate",
        "ecb_rho",
        "ecb_r_star",
        "ecb_phi_pi",
        "ecb_phi_y",
        "ecb_omega_dom",
    ]
    for fld in exo_fields:
        val = getattr(req, fld)
        if val is not None:
            setattr(exo, fld, val)

    # ExpectationsState fields
    exp_fields = [
        "expected_inflation_12m",
        "expected_deficit_gdp_12m",
        "institutional_credibility",
    ]
    for fld in exp_fields:
        val = getattr(req, fld)
        if val is not None:
            setattr(exp, fld, val)

    # MacroState top-level fields
    macro_fields = [
        "housing_stock_index",
        "tourist_rental_share",
        "market_rent_index",
        "house_price_index",
        "green_energy_share",
        "public_infra_grid_rail_bn",
        "public_infra_water_bn",
        "bank_car_ratio",
        "bank_npl_ratio",
    ]
    for fld in macro_fields:
        val = getattr(req, fld)
        if val is not None:
            setattr(st, fld, val)

    # Sectoral Strike Disruptions d_{strike,j,t}
    strike_map = {
        "strike_s1": SectorId.ENERGY_UTILITIES,
        "strike_s2": SectorId.AGRICULTURE_FOOD,
        "strike_s3": SectorId.HEAVY_INDUSTRY_AUTO,
        "strike_s4": SectorId.TECH_PHARMA_SERVICES,
        "strike_s5": SectorId.REAL_ESTATE_CONSTR,
        "strike_s6": SectorId.TOURISM_HOSPITALITY,
        "strike_s7": SectorId.PUBLIC_SECTOR,
    }
    for fld, sid in strike_map.items():
        val = getattr(req, fld)
        if val is not None:
            st.sectors[sid].strike_disruption = float(max(0.0, min(0.35, val)))

    SESSION.campaign.desk.mirror_edit(untouched)
    # A draft/submitted PGE tabs the changes currently set by the player.
    SESSION.engine.budget.sync_proposal(st)
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/clamped-policy")
def inject_clamped_policy(payload: ClampedPolicyPayload) -> Dict[str, Any]:
    SESSION.engine.apply_clamped_policy(payload)
    return SESSION.get_full_payload()

