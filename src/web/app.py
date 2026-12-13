"""FastAPI transport for the integrated political-economy campaign.

This module is deliberately thin: it validates requests, forwards player
commands to the ``Campaign`` (or the engines it owns) and serializes
Hard/Soft Layer snapshots. Game rules belong in ``src/game``, ``src/soft_layer``
and ``src/hard_layer``; a rule written here is invisible to tests, scenarios
and future non-web front ends.

State is a single in-process ``SESSION`` (one player per server).
"""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, create_model

from src.dmaster import DialogueMessage
from src.game import Campaign
from src.game.levers import LEVERS, apply_lever_updates, locked_lever_violations
from src.game.scenarios import SCENARIOS, apply_scenario
from src.hard_layer import (
    BUDGET_SPENDING_KEYS,
    BUDGET_TAX_KEYS,
    ClampedPolicyPayload,
    DiagnosticChannel,
    HardLayerEngine,
    ImpactTier,
    LagArchetype,
    MacroState,
    TargetVariable,
)
from src.soft_layer import BILL_CATALOG, PoliticalEngine
from src.soft_layer.engine import CABINET_FACTIONS, MAX_AMENDMENTS_PER_BILL
from src.web.data_catalog import UnknownSeriesError, build_series_rows, catalog_payload, rows_to_csv

WEB_DIR = Path(__file__).parent

app = FastAPI(title="The Constrained Executive - Political Economy Campaign")
app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")


def _indexation_payload(st: MacroState) -> Dict[str, Any]:
    budget = st.budget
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
    }


class SandboxSession:
    """One running campaign plus the serialized monthly history the UI charts."""

    def __init__(self, seed: int = 42, enable_stochastic_shocks: bool = True) -> None:
        self.reset(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks)

    @property
    def engine(self) -> HardLayerEngine:
        return self.campaign.hard

    @property
    def politics(self) -> PoliticalEngine:
        return self.campaign.politics

    def reset(self, seed: int = 42, enable_stochastic_shocks: bool = True, scenario: Optional[str] = None) -> None:
        campaign = Campaign(seed=seed, enable_stochastic_shocks=enable_stochastic_shocks)
        if scenario:
            apply_scenario(campaign, scenario)  # raises ValueError before the session changes
        self.seed = seed
        self.enable_stochastic_shocks = enable_stochastic_shocks
        self.scenario = scenario or "baseline_consensus"
        self.campaign = campaign
        self.snapshots: List[Dict[str, Any]] = [self.serialize_state(self.engine.state)]
        self.political_snapshots: List[Dict[str, Any]] = [self.serialize_politics()]

    def restore_bookmark(self, name: str) -> None:
        self.campaign.restore_bookmark(name)
        # Drop the abandoned branch's history after the restored month.
        month = self.engine.state.month_tick
        keep = [i for i, snap in enumerate(self.snapshots) if snap["month_tick"] <= month]
        self.snapshots = [self.snapshots[i] for i in keep]
        self.political_snapshots = [self.political_snapshots[i] for i in keep]
        self.sync_current()

    def step(self, months: int = 1) -> int:
        """Advance up to ``months``; stops early when the campaign ends."""
        done = 0
        for _ in range(months):
            if self.campaign.is_over:
                break
            st, _ = self.campaign.step_month()
            self.snapshots.append(self.serialize_state(st))
            self.political_snapshots.append(self.serialize_politics())
            done += 1
        return done

    def serialize_politics(self) -> Dict[str, Any]:
        raw = asdict(self.politics.state)
        raw["vote_previews"] = {}
        for bill in self.politics.state.bills:
            if self.politics._awaiting_vote(bill):
                preview = asdict(self.politics.preview_vote(bill))
                preview["passes"] = preview["ayes"] >= 176
                raw["vote_previews"][bill.bill_id] = preview
        budget_preview = self.campaign.budget_vote_preview()
        proposal = self.politics.open_budget_proposal(self.engine.state)
        raw["budget_vote_preview"] = None
        if budget_preview is not None and proposal is not None:
            raw["budget_vote_preview"] = {
                **asdict(budget_preview),
                "passes": budget_preview.ayes >= 176,
                "proposed_year": proposal.proposed_year,
                "whip_used": self.politics.state.budget_whip_year == proposal.proposed_year,
            }
        raw["campaign_over"] = self.campaign.is_over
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
        raw["budget_indexation"] = _indexation_payload(st)
        raw["budget"]["policy_locked"] = bool(
            st.budget.prorogued or st.fiscal.troika_memorandum_active
        )
        raw["budget"]["locked_spending_keys"] = list(BUDGET_SPENDING_KEYS)
        raw["budget"]["locked_tax_keys"] = list(BUDGET_TAX_KEYS)
        return raw

    def get_full_payload(self) -> Dict[str, Any]:
        current_offsets, _ = self.engine.bridge.compute_clamped_offsets(self.engine.state.month_tick)
        return {
            "seed": self.seed,
            "scenario": self.scenario,
            "scenarios": [{"id": key, **meta} for key, meta in SCENARIOS.items()],
            "bookmarks": [
                {"name": name, "month": hard.state.month_tick}
                for name, (hard, _politics) in self.campaign.bookmarks.items()
            ],
            "cabinet_factions": list(CABINET_FACTIONS),
            "max_amendments": MAX_AMENDMENTS_PER_BILL,
            "enable_stochastic_shocks": self.enable_stochastic_shocks,
            "current": self.snapshots[-1],
            "budget_indexation": self.snapshots[-1].get("budget_indexation"),
            "history": self.snapshots,
            "politics": self.political_snapshots[-1],
            "political_history": self.political_snapshots,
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


class StepRequest(BaseModel):
    months: int = 1


class ResetRequest(BaseModel):
    seed: int = 42
    enable_stochastic_shocks: bool = True
    scenario: Optional[str] = None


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
    message: str
    history: List[Dict[str, str]] = Field(default_factory=list)


class BookmarkRequest(BaseModel):
    name: str


class BudgetActionRequest(BaseModel):
    action: str
    approve: Optional[bool] = None
    auto_approve: Optional[bool] = None
    enabled: Optional[bool] = None
    note: str = ""


class BillRequest(BaseModel):
    definition_id: str
    route: str = "ordinary"
    urgent_necessity: bool = False


class WhipRequest(BaseModel):
    bill_id: str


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


# Generated from the lever registry so the API and the game cannot drift apart.
LeverUpdateRequest = create_model(
    "LeverUpdateRequest",
    enable_stochastic_shocks=(Optional[bool], None),
    **{name: (Optional[lever.kind], None) for name, lever in LEVERS.items()},
)


@app.get("/", response_class=HTMLResponse)
def get_dashboard_ui() -> str:
    return (WEB_DIR / "index.html").read_text(encoding="utf-8")


@app.get("/explorer", response_class=HTMLResponse)
def get_explorer_ui() -> str:
    return (WEB_DIR / "explorer.html").read_text(encoding="utf-8")


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    return SESSION.get_full_payload()


@app.post("/api/step")
def step_simulation(req: StepRequest) -> Dict[str, Any]:
    if req.months < 1 or req.months > 240:
        raise HTTPException(status_code=400, detail="Months must be between 1 and 240.")
    if SESSION.campaign.is_over:
        raise HTTPException(status_code=409, detail="The campaign is over. Start a new campaign to keep playing.")
    SESSION.step(req.months)
    return SESSION.get_full_payload()


@app.post("/api/reset")
def reset_simulation(req: ResetRequest) -> Dict[str, Any]:
    try:
        SESSION.reset(seed=req.seed, enable_stochastic_shocks=req.enable_stochastic_shocks, scenario=req.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return SESSION.get_full_payload()


@app.get("/api/budget")
def get_budget() -> Dict[str, Any]:
    return SESSION.snapshots[-1]["budget"]


@app.post("/api/budget/action")
def budget_action(req: BudgetActionRequest) -> Dict[str, Any]:
    """Advance or configure the annual PGE lifecycle.

    Simulation ticks remain the only source of time advancement. The player
    drafts and tables the PGE, whips it or withdraws it; Congress votes on it
    in December (``PoliticalEngine._process_annual_budget_vote``).
    """
    engine = SESSION.engine
    st = engine.state
    budget = engine.budget
    action = req.action.strip().lower()

    if action in {"whip", "withdraw", "reject"}:
        # "reject" is kept as an alias: in a campaign only the executive can
        # pull its own budget, Congress decides the rest.
        try:
            if action == "whip":
                SESSION.campaign.whip_budget()
            else:
                SESSION.campaign.withdraw_budget()
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
    elif action == "approve":
        raise HTTPException(
            status_code=409,
            detail="Congress votes the PGE in December. Negotiate the proposal or whip the vote instead.",
        )
    elif action == "propose":
        if st.fiscal.troika_memorandum_active:
            raise HTTPException(
                status_code=409,
                detail="A Troika programme replaces the ordinary PGE process.",
            )
        if budget_proposal := st.budget.proposal:
            if budget_proposal.status in {"DRAFT", "SUBMITTED"}:
                budget.sync_proposal(st)
            else:
                budget.create_proposal(st, note=req.note or "Player proposal")
        else:
            budget.create_proposal(st, note=req.note or "Player proposal")
    elif action == "submit":
        budget.submit_proposal(st)
    elif action == "set_auto_approve":
        st.budget.auto_approve = bool(req.auto_approve)
        st.budget.last_outcome = (
            "Automatic December approval enabled"
            if st.budget.auto_approve
            else "Automatic December approval disabled; explicit vote required"
        )
    elif action == "set_enabled":
        st.budget.enabled = bool(req.enabled)
        st.budget.last_outcome = (
            "Automatic budget rules enabled"
            if st.budget.enabled
            else "Automatic budget rules disabled (manual PGE only)"
        )
    elif action == "force_prorogation":
        budget.force_prorogation(st)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown budget action: {req.action}")

    SESSION.sync_current()
    return SESSION.get_full_payload()


DATA_CATALOG = catalog_payload()


def _series_rows(req: DataSeriesRequest) -> List[Dict[str, Any]]:
    if not req.series_ids:
        raise HTTPException(status_code=400, detail="Select at least one data series.")
    try:
        return build_series_rows(
            req.series_ids,
            req.selectors,
            req.transform.upper(),
            SESSION.snapshots,
            SESSION.political_snapshots,
            req.month_from,
            req.month_to,
        )
    except UnknownSeriesError as exc:
        raise HTTPException(
            status_code=400, detail={"message": "Unknown data series.", "unknown_series": exc.series_ids}
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
    rows = _series_rows(req)
    return {"rows": rows, "row_count": len(rows)}


@app.post("/api/data/export", response_class=PlainTextResponse)
def export_data_series(req: DataSeriesRequest) -> PlainTextResponse:
    return PlainTextResponse(
        rows_to_csv(_series_rows(req)),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=constrained-executive-data.csv"},
    )


@app.get("/api/budget/indexation")
def get_budget_indexation() -> Dict[str, Any]:
    budget = SESSION.engine.state.budget
    return {
        **_indexation_payload(SESSION.engine.state),
        "prorogued": budget.prorogued,
        "phase": budget.phase,
    }


@app.post("/api/budget/indexation")
def update_budget_indexation(req: IndexationRuleRequest) -> Dict[str, Any]:
    st = SESSION.engine.state
    if req.program not in BUDGET_SPENDING_KEYS:
        raise HTTPException(status_code=400, detail=f"Unknown appropriation programme: {req.program}")
    if SESSION.engine.budget.is_policy_locked(st):
        raise HTTPException(status_code=409, detail="Indexation rules are locked during prorogation or a Troika programme.")
    rule = st.budget.indexation_rules.get(req.program)
    if rule is None:
        raise HTTPException(status_code=400, detail="No indexation rule exists for this programme.")
    allowed_drivers = {"fixed_real", "population", "cohort", "gdp", "gdp_per_capita", "wage"}
    if req.real_driver is not None:
        if req.real_driver not in allowed_drivers:
            raise HTTPException(status_code=400, detail=f"Real driver must be one of: {', '.join(sorted(allowed_drivers))}.")
        rule.real_driver = req.real_driver
    if req.enabled is not None:
        rule.enabled = bool(req.enabled)
    if req.driver_cohort is not None:
        if req.driver_cohort not in {1, 2, 3, 4, 5, 6}:
            raise HTTPException(status_code=400, detail="Driver cohort must be between 1 and 6.")
        rule.driver_cohort = int(req.driver_cohort)
    if req.real_elasticity is not None:
        rule.real_elasticity = float(max(0.0, min(1.5, req.real_elasticity)))
    if req.cost_inflation_premium is not None:
        rule.cost_inflation_premium = float(max(0.0, min(0.30, req.cost_inflation_premium)))

    st.budget.last_outcome = f"Indexation rule updated for {req.program}"
    SESSION.engine.budget._apply_program_indexation(st)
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
    try:
        analysis = SESSION.campaign.analyze_bill_text(req.title, req.text, req.route.strip().lower())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return analysis.model_dump(mode="json")


@app.post("/api/dmaster/bill/introduce")
def introduce_custom_bill(req: CustomBillRequest) -> Dict[str, Any]:
    try:
        SESSION.campaign.introduce_custom_bill(req.title, req.text, req.route.strip().lower())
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
    if req.stakeholder_id not in SESSION.politics.state.stakeholders:
        raise HTTPException(status_code=404, detail="Unknown stakeholder.")
    history = [
        DialogueMessage(role=str(m.get("role", "player"))[:20], content=str(m.get("content", ""))[:1200])
        for m in req.history[-12:]
    ]
    try:
        turn = SESSION.campaign.converse(req.stakeholder_id, req.message, history)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    actor = SESSION.politics.state.stakeholders[req.stakeholder_id]
    SESSION.sync_current()
    return {
        "reply": turn.spoken_reply,
        "inner_monologue": turn.inner_monologue,
        "trust_score": actor.trust_score,
        "ideological_satisfaction": actor.ideological_satisfaction,
        "extracted_commitment": turn.extracted_commitment,
        "leak_triggered": turn.leak_triggered,
        "full_state": SESSION.get_full_payload(),
    }


@app.post("/api/campaign/bookmark")
def create_campaign_bookmark(req: BookmarkRequest) -> Dict[str, Any]:
    name = req.name.strip()[:60]
    if not name:
        raise HTTPException(status_code=400, detail="Give the bookmark a name.")
    SESSION.campaign.create_bookmark(name)
    return {"message": f"Bookmark '{name}' created.", "bookmarks": list(SESSION.campaign.bookmarks.keys())}


@app.post("/api/campaign/restore")
def restore_campaign_bookmark(req: BookmarkRequest) -> Dict[str, Any]:
    try:
        SESSION.restore_bookmark(req.name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return SESSION.get_full_payload()


@app.post("/api/levers")
def update_levers(req: LeverUpdateRequest) -> Dict[str, Any]:
    st = SESSION.engine.state
    updates = req.model_dump(exclude_none=True)
    stochastic = updates.pop("enable_stochastic_shocks", None)

    if SESSION.engine.budget.is_policy_locked(st):
        blocked = locked_lever_violations(st, updates)
        if blocked:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "Ordinary spending and tax levers are locked during prorogation/Troika.",
                    "locked_fields": blocked,
                },
            )

    if stochastic is not None:
        SESSION.enable_stochastic_shocks = stochastic
        SESSION.engine.enable_stochastic_shocks = stochastic
    apply_lever_updates(st, updates)

    # A draft/submitted PGE tabs the changes currently set by the player.
    SESSION.engine.budget.sync_proposal(st)
    SESSION.sync_current()
    return SESSION.get_full_payload()


@app.post("/api/clamped-policy")
def inject_clamped_policy(payload: ClampedPolicyPayload) -> Dict[str, Any]:
    SESSION.engine.apply_clamped_policy(payload)
    SESSION.sync_current()
    return SESSION.get_full_payload()
