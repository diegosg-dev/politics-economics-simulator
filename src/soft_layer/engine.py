"""Deterministic and Generative stakeholder, parliamentary, media and campaign dynamics.

Integrates:
- Real 350-seat December PGE budget votes.
- Smallville-style episodic memory with verifiable commitments.
- Committee amendments and free-form natural language bills.
- Cabinet Reshuffles (Crisis de Gobierno), Ministerial Audits, and Constructive Censure.
- Batch Proxy LLM generation for inbox, news stories, and briefings.
"""

from __future__ import annotations

import math
from statistics import fmean
from typing import Dict, List

import numpy as np

from src.hard_layer import CohortId, HardLayerEngine, MacroState, SectorId
from src.hard_layer.state import BudgetProposal

from src.dmaster.dialogue import (
    VERIFIABLE_COMMITMENT_KEYS,
    ConversationalDialogueEngine,
    DialogueMessage,
    DialogueTurnOutput,
)
from src.dmaster.drafting import DraftedBillAnalysis
from src.dmaster.memory import episodic_view
from src.dmaster.proxies import BatchProxyEngines

from .catalog import BILL_CATALOG, create_initial_political_state, payloads_for_bill
from .state import (
    BillState,
    Correspondence,
    ElectionResult,
    MemoryEntry,
    NewsStory,
    VoteBreakdown,
)


def _clip(value: float, low: float, high: float) -> float:
    return float(max(low, min(high, value)))


def _log_ratio(value: float, baseline: float) -> float:
    return math.log(max(0.05, value) / max(0.05, baseline))


# Generative (LLM) outputs may nudge relationships but never move them by more
# than this per conversational turn: the Soft Layer analogue of the Clamped Bridge.
MAX_DIALOGUE_DELTA = 12.0
MAX_DIALOGUE_BLOC_DELTA = 8.0
# Weight of the n-th conversational turn with the same actor in one month.
DIALOGUE_TURN_WEIGHTS = (1.0, 0.5, 0.25)
MAX_AMENDMENTS_PER_BILL = 3
AMENDMENT_COST = 2.0
BUDGET_WHIP_COST = 8.0
CABINET_FACTIONS = ("Fiscal Technocrats", "Old Guard Labour", "Regional Barons", "Independent Technocrat")
STORY_SENTIMENTS = {"POSITIVE", "NEUTRAL", "WARNING"}
INBOX_KINDS = {"INQUIRY", "EARLY_ANXIETY", "PARTNERSHIP_PITCH", "WARNING", "ULTIMATUM"}


def _majority_probability(support: float, centre: float, width: float) -> float:
    return 1.0 / (1.0 + math.exp(-(support - centre) / width))


class PoliticalEngine:
    """Soft Layer and Political Orchestrator."""

    def __init__(self, seed: int = 42) -> None:
        self.state = create_initial_political_state()
        self.rng = np.random.default_rng(seed + 7919)
        self._bill_sequence = 0

    @property
    def is_active(self) -> bool:
        return self.state.campaign_status == "ACTIVE"

    def _require_active(self) -> None:
        if not self.is_active:
            raise ValueError("The presidential term has ended; start a new campaign to keep governing.")

    def _log(self, text: str) -> None:
        self.state.action_log.append(f"M{self.state.month_tick}: {text}")
        del self.state.action_log[:-100]

    def _news(self, outlet: str, headline: str, body: str, sentiment: str = "NEUTRAL") -> None:
        self.state.news.append(NewsStory(self.state.month_tick, outlet, headline, body, sentiment))
        del self.state.news[:-120]

    def prepare_month(self, next_month: int, macro: MacroState, hard: HardLayerEngine) -> None:
        """Resolve due institutions and December budget votes, then publish bounded inputs."""
        self.state.month_tick = next_month
        self._process_due_legislation(macro, hard)
        self._process_annual_budget_vote(macro, next_month)
        self._apply_routine_institutional_inputs(macro)

    def finalize_month(self, macro: MacroState, previous: MacroState) -> None:
        """Read the completed economic tick and update people, press, commitments and campaign."""
        s = self.state
        self._update_stakeholders(macro)
        self._update_parliament(macro)
        self._update_promises(macro)
        self._generate_correspondence(macro)
        self._generate_press(macro, previous)
        self._update_briefing(macro)
        self._check_constructive_censure(macro)
        if not self.is_active:
            self._update_briefing(macro)
            return

        # Capital regenerates from a united, legitimate and popular government;
        # an unpopular one has little left to spend.
        capital_recovery = (
            0.4 + 0.008 * s.government_cohesion + 0.006 * s.institutional_legitimacy + 0.012 * s.government_approval
        )
        s.political_capital = _clip(s.political_capital + capital_recovery, 0.0, 100.0)
        if macro.month_tick >= s.election_month and s.election is None:
            self._resolve_election(macro)
        self._update_briefing(macro)

    def _apply_routine_institutional_inputs(self, macro: MacroState) -> None:
        s = self.state
        unions = [s.stakeholders["industrial_unions"], s.stakeholders["service_unions"]]
        union_alienation = -fmean(actor.ideological_satisfaction for actor in unions)
        youth = macro.cohorts[CohortId.YOUTH_PRECARIAT]
        prime = macro.cohorts[CohortId.PRIME_WORKING]
        real_income_loss = fmean([
            max(0.0, 100.0 - youth.per_capita_real_disposable_index),
            max(0.0, 100.0 - prime.per_capita_real_disposable_index),
        ])
        unrest = _clip(
            0.06 + union_alienation / 115.0
            + max(0.0, macro.headline_cpi_annual - 0.025) * 4.0
            + real_income_loss / 180.0,
            0.0,
            1.0,
        )
        disruption = 0.20 * unrest * unrest
        macro.sectors[SectorId.HEAVY_INDUSTRY_AUTO].strike_disruption = disruption
        macro.sectors[SectorId.TOURISM_HOSPITALITY].strike_disruption = 0.85 * disruption
        macro.sectors[SectorId.PUBLIC_SECTOR].strike_disruption = 0.65 * disruption

        regional_pressure = 0.025 * s.stakeholders["regional_baron"].ideological_satisfaction / 100.0
        macro.fiscal.regional_execution_multiplier = _clip(
            macro.fiscal.regional_execution_multiplier + regional_pressure, 0.65, 1.15
        )

        credibility_target = _clip(
            0.25 + 0.50 * s.institutional_legitimacy / 100.0
            + 0.10 * s.government_cohesion / 100.0
            - 0.012 * max(0, s.decrees_issued - 3),
            0.15,
            0.95,
        )
        macro.expectations.institutional_credibility = _clip(
            0.88 * macro.expectations.institutional_credibility + 0.12 * credibility_target,
            0.10,
            0.98,
        )
        business_target = _clip(
            50.0 + 0.22 * s.stakeholders["employers"].ideological_satisfaction
            + 0.12 * s.stakeholders["tech_ceo"].ideological_satisfaction
            - 0.025 * max(0.0, macro.fiscal.sovereign_spread_bps - 100.0),
            15.0,
            85.0,
        )
        macro.expectations.business_confidence_index = _clip(
            0.82 * macro.expectations.business_confidence_index + 0.18 * business_target,
            0.0,
            100.0,
        )

    def introduce_bill(
        self,
        definition_id: str,
        route: str,
        macro: MacroState,
        hard: HardLayerEngine,
        urgent_necessity: bool = False,
    ) -> BillState:
        """Table a measure from the fixed ``BILL_CATALOG``."""
        self._require_active()
        if definition_id not in BILL_CATALOG:
            raise ValueError("Unknown legislation definition.")
        if any(b.definition_id == definition_id and b.status in {"IN_PARLIAMENT", "ENACTED"} for b in self.state.bills):
            raise ValueError("An active or enacted version of this measure already exists.")
        definition = BILL_CATALOG[definition_id]
        return self._table_bill(
            definition_id=definition_id,
            title=definition.title,
            route=route,
            cost=definition.political_cost * (1.15 if route == "decree" else 1.0),
            controversy=definition.controversy,
            urgent_necessity=urgent_necessity,
            court_challenge=route == "decree" and not urgent_necessity,
            custom_payloads=None,
            summary=None,
            alignment=None,
            macro=macro,
            hard=hard,
        )

    def introduce_drafted_bill(
        self,
        analysis: DraftedBillAnalysis,
        macro: MacroState,
        hard: HardLayerEngine,
    ) -> BillState:
        """Table a free-text bill already mapped to payloads by the DMaster drafting desk.

        ``analysis`` must already be sanitized (``Campaign.analyze_bill_text`` does it).
        """
        self._require_active()
        return self._table_bill(
            definition_id="custom_bill",
            title=analysis.title,
            route=analysis.route,
            cost=analysis.political_cost,
            controversy=analysis.controversy,
            urgent_necessity=analysis.is_urgent_necessity,
            court_challenge=analysis.route == "decree" and analysis.constitutional_challenge_risk in {"HIGH", "MODERATE"}
            and not (analysis.is_urgent_necessity and analysis.constitutional_challenge_risk == "MODERATE"),
            custom_payloads=analysis.payloads,
            summary=analysis.summary,
            alignment=dict(analysis.bloc_alignment),
            macro=macro,
            hard=hard,
        )

    def _table_bill(
        self,
        *,
        definition_id: str,
        title: str,
        route: str,
        cost: float,
        controversy: float,
        urgent_necessity: bool,
        court_challenge: bool,
        custom_payloads,
        summary,
        alignment,
        macro: MacroState,
        hard: HardLayerEngine,
    ) -> BillState:
        """Single entry point for every bill: validation, costs, decrees and press."""
        s = self.state
        if s.campaign_status != "ACTIVE":
            raise ValueError("The presidential term has ended.")
        if route not in {"ordinary", "decree"}:
            raise ValueError("Route must be ordinary or decree.")
        if s.political_capital < cost:
            raise ValueError(f"Insufficient political capital: {cost:.1f} required.")

        self._bill_sequence += 1
        bill_id = f"bill-{macro.month_tick + 1}-{self._bill_sequence}"
        if custom_payloads:
            # Bridge revocation (e.g. a Constitutional Court annulment) matches
            # on the ``bill_id:`` prefix, so every payload must carry it.
            custom_payloads = [
                payload.model_copy(update={"policy_id": f"{bill_id}:{payload.policy_id.split(':')[-1]}"})
                for payload in custom_payloads
            ]
        bill = BillState(
            bill_id=bill_id,
            definition_id=definition_id,
            title=title,
            route=route,
            introduced_month=macro.month_tick,
            vote_month=macro.month_tick + (1 if route == "decree" else 3),
            status="ENACTED" if route == "decree" else "IN_PARLIAMENT",
            political_cost=cost,
            controversy=controversy,
            urgent_necessity=urgent_necessity,
            court_challenge_month=macro.month_tick + 7 if court_challenge else None,
            custom_payloads=custom_payloads,
            alignment=dict(alignment or {}),
            summary=summary,
        )
        s.bills.append(bill)
        s.political_capital = _clip(s.political_capital - cost, 0.0, 100.0)
        s.government_cohesion = _clip(s.government_cohesion - 1.5 * controversy, 0.0, 100.0)
        if route == "decree":
            s.decrees_issued += 1
            s.laws_enacted += 1
            s.institutional_legitimacy = _clip(
                s.institutional_legitimacy - (3.0 if urgent_necessity else 7.0), 0.0, 100.0
            )
            for payload in payloads_for_bill(bill):
                hard.bridge.register_payload(payload, current_month=macro.month_tick + 1)
            self._news(
                "The Establishment Center-Left Daily",
                f"Government bypasses committee stage with {title}",
                (f"{summary} " if summary else "") + (
                    "Ministers cite documented extraordinary and urgent necessity."
                    if urgent_necessity
                    else "The decree takes effect immediately; constitutional scrutiny will follow."
                ) + f" Congress must validate it in month {bill.vote_month}.",
                "NEUTRAL" if urgent_necessity else "WARNING",
            )
        else:
            self._news(
                "The Establishment Center-Left Daily",
                f"Government tables {title}",
                f"{summary + ' ' if summary else ''}Congress will vote in month {bill.vote_month}; negotiations are now open.",
            )
        self._log(f"Introduced {title} via {route}; spent {cost:.1f} political capital.")
        return bill

    def whip_bill(self, bill_id: str) -> BillState:
        self._require_active()
        s = self.state
        bill = self._get_bill(bill_id)
        if not self._awaiting_vote(bill):
            raise ValueError("Only bills or decrees awaiting a vote can be whipped.")
        if bill.whip_used:
            raise ValueError("The parliamentary whip has already been used on this bill.")
        if s.political_capital < 8.0:
            raise ValueError("Whipping the vote requires 8 political capital.")
        s.political_capital -= 8.0
        s.government_cohesion = _clip(s.government_cohesion - 3.0 * bill.controversy, 0.0, 100.0)
        for bloc in s.blocs.values():
            bloc.lobbying_bonus = _clip(bloc.lobbying_bonus + (12.0 if bloc.government else 4.0), 0.0, 30.0)
        bill.whip_used = True
        self._log(f"Whipped the vote on {bill.title}; faction goodwill was spent.")
        return bill

    @staticmethod
    def _awaiting_vote(bill: BillState) -> bool:
        """An ordinary bill before its vote, or a decree-law awaiting convalidation."""
        if bill.status == "IN_PARLIAMENT":
            return True
        return bill.route == "decree" and bill.status == "ENACTED" and bill.convalidated is None

    def preview_vote(self, bill: BillState) -> VoteBreakdown:
        definition = BILL_CATALOG.get(bill.definition_id)
        alignments = bill.alignment or (definition.alignment if definition else {})
        result = VoteBreakdown()
        for bloc_id, bloc in self.state.blocs.items():
            amendment_boost = len(bill.amendments) * (2.0 if bloc.government else 1.0)
            support = _clip(
                bloc.support + alignments.get(bloc_id, 0.0) + bloc.lobbying_bonus + amendment_boost,
                0.0,
                100.0,
            )
            yes_probability = _majority_probability(support, 45.0, 11.0)
            disciplined_yes = bloc.discipline * yes_probability + (1.0 - bloc.discipline) * 0.5
            ayes = int(round(bloc.seats * _clip(disciplined_yes, 0.0, 0.995)))
            abstentions = int(round((bloc.seats - ayes) * 0.12))
            nays = bloc.seats - ayes - abstentions
            result.bloc_ayes[bloc_id] = ayes
            result.bloc_support[bloc_id] = support
            result.ayes += ayes
            result.nays += nays
            result.abstentions += abstentions
        return result

    def preview_budget_vote(self, proposal: BudgetProposal, macro: MacroState) -> VoteBreakdown:
        """350-seat whip count for the annual PGE.

        Each bloc compares the proposal with the baseline it would otherwise get
        (the prorogued baseline), so the player's spending and tax levers are
        what wins or loses partners.
        """
        result = VoteBreakdown()
        s = self.state
        base = macro.budget.baseline_spending_real_bn or {}
        base_tax = macro.budget.baseline_tax_parameters or {}

        def change(key: str, default: float) -> float:
            """Relative change of an appropriation versus the fallback baseline."""
            reference = float(base.get(key, default)) or default
            return float(proposal.spending_real_bn.get(key, reference)) / reference - 1.0

        def tax_change(key: str, default: float) -> float:
            return float(proposal.tax_parameters.get(key, default)) - float(base_tax.get(key, default))

        regional = change("spend_regional_transfers_bn", 6.6)
        infra = change("spend_infrastructure_bn", 2.5)
        welfare = 0.5 * change("spend_healthcare_bn", 8.1) + 0.3 * change("spend_basic_ed_bn", 3.7) + 0.2 * change("spend_youth_hiring_bn", 0.3)
        total_base = sum(float(v) for v in base.values()) or 1.0
        total_change = sum(float(proposal.spending_real_bn.get(k, v)) for k, v in base.items()) / total_base - 1.0
        corp_tax = tax_change("corporate_tax_rate", 0.23)
        wealth_tax = tax_change("wealth_tax_rate", 0.0)
        deficit_gap = macro.annualized_deficit_to_gdp - 0.03

        bloc_evals = {
            # The governing party votes its own budget close to party-line;
            # only a collapsing government loses its backbenchers.
            "government_core": 75.0 + 0.30 * (s.government_approval - 50.0) + 0.35 * (s.government_cohesion - 50.0),
            "regional_allies": 50.0 + 120.0 * regional + 40.0 * infra
            + 0.25 * s.stakeholders["regional_baron"].ideological_satisfaction,
            "left_opposition": 38.0 + 120.0 * welfare + 150.0 * corp_tax + 120.0 * wealth_tax
            + 0.15 * s.stakeholders["industrial_unions"].ideological_satisfaction,
            "liberal_opposition": 36.0 - 200.0 * corp_tax - 80.0 * max(0.0, total_change) - 250.0 * max(0.0, deficit_gap)
            + 0.20 * s.stakeholders["employers"].ideological_satisfaction,
            "conservative_opposition": 18.0 - 0.20 * (s.government_approval - 50.0) - 150.0 * corp_tax,
        }

        for bloc_id, bloc in s.blocs.items():
            support = _clip(bloc_evals.get(bloc_id, 40.0) + bloc.lobbying_bonus, 0.0, 100.0)
            yes_probability = _majority_probability(support, 45.0, 10.0)
            disciplined_yes = bloc.discipline * yes_probability + (1.0 - bloc.discipline) * 0.5
            ayes = int(round(bloc.seats * _clip(disciplined_yes, 0.0, 0.995)))
            abstentions = int(round((bloc.seats - ayes) * 0.12))
            nays = bloc.seats - ayes - abstentions
            result.bloc_ayes[bloc_id] = ayes
            result.bloc_support[bloc_id] = support
            result.ayes += ayes
            result.nays += nays
            result.abstentions += abstentions

        return result

    @staticmethod
    def open_budget_proposal(macro: MacroState):
        proposal = macro.budget.proposal
        if proposal is not None and proposal.status in {"DRAFT", "SUBMITTED"}:
            return proposal
        return None

    def whip_budget(self, macro: MacroState) -> None:
        """Spend capital to whip the PGE vote (once per budget)."""
        self._require_active()
        s = self.state
        proposal = self.open_budget_proposal(macro)
        if proposal is None:
            raise ValueError("There is no PGE on the order paper to whip.")
        if s.budget_whip_year == proposal.proposed_year:
            raise ValueError("The whip has already been deployed on this budget.")
        if s.political_capital < BUDGET_WHIP_COST:
            raise ValueError(f"Whipping the budget vote requires {BUDGET_WHIP_COST:.0f} political capital.")
        s.political_capital -= BUDGET_WHIP_COST
        s.government_cohesion = _clip(s.government_cohesion - 2.0, 0.0, 100.0)
        for bloc in s.blocs.values():
            bloc.lobbying_bonus = _clip(bloc.lobbying_bonus + (12.0 if bloc.government else 4.0), 0.0, 30.0)
        s.budget_whip_year = proposal.proposed_year
        self._log(f"Whipped the Year {proposal.proposed_year} budget vote.")

    def _process_annual_budget_vote(self, macro: MacroState, next_month: int) -> None:
        """Congress votes the PGE during the December tick.

        This runs before the Hard Layer's own December step, so the
        parliamentary result (not the sandbox auto-approval) decides whether
        January activates the new budget or prorogues the old one.
        """
        calendar_month = ((next_month - 1) % 12) + 1
        budget = macro.budget
        if calendar_month != 12 or not budget.enabled or macro.fiscal.troika_memorandum_active:
            return
        proposal = self.open_budget_proposal(macro)
        if proposal is None:
            return
        s = self.state
        vote_res = self.preview_budget_vote(proposal, macro)
        passes = vote_res.passes
        proposal.status = "APPROVED" if passes else "REJECTED"
        proposal.vote_month = next_month
        proposal.note = f"Congress vote {vote_res.ayes}-{vote_res.nays}"
        budget.last_outcome = (
            f"Year {proposal.proposed_year} budget {'approved' if passes else 'rejected'} by Congress "
            f"({vote_res.ayes}–{vote_res.nays})"
        )
        s.budget_votes.append({
            "year": proposal.proposed_year,
            "month": next_month,
            "ayes": vote_res.ayes,
            "nays": vote_res.nays,
            "abstentions": vote_res.abstentions,
            "passed": passes,
        })
        del s.budget_votes[:-8]
        if passes:
            s.government_cohesion = _clip(s.government_cohesion + 3.0, 0.0, 100.0)
            self._news(
                "The Parliamentary Wire",
                f"Congress approves Year {proposal.proposed_year} State Budget ({vote_res.ayes} Ayes)",
                "The government coalition passes the PGE with support from parliamentary partners.",
                "POSITIVE",
            )
            self._log(f"Year {proposal.proposed_year} PGE approved {vote_res.ayes}–{vote_res.nays}.")
        else:
            s.political_capital = _clip(s.political_capital - 8.0, 0.0, 100.0)
            s.government_cohesion = _clip(s.government_cohesion - 6.0, 0.0, 100.0)
            s.government_approval = _clip(s.government_approval - 2.0, 0.0, 100.0)
            self._news(
                "The Parliamentary Wire",
                f"Year {proposal.proposed_year} Budget defeated in Congress ({vote_res.ayes} Ayes / 176 required)",
                "Failure to pass the budget triggers Constitutional Prorogation in January: last year's accounts roll over.",
                "WARNING",
            )
            self._log(f"Year {proposal.proposed_year} PGE defeated {vote_res.ayes}–{vote_res.nays}; prorogation follows.")

    def _process_due_legislation(self, macro: MacroState, hard: HardLayerEngine) -> None:
        for bill in self.state.bills:
            if bill.status == "IN_PARLIAMENT" and bill.vote_month <= self.state.month_tick:
                self._hold_ordinary_vote(bill, hard)
            elif self._awaiting_vote(bill) and bill.vote_month <= self.state.month_tick:
                self._hold_convalidation_vote(bill, macro, hard)
            if (
                bill.route == "decree"
                and bill.status == "ENACTED"
                and bill.court_challenge_month is not None
                and bill.court_challenge_month <= self.state.month_tick
            ):
                bill.status = "ANNULLED"
                hard.bridge.revoke_policy(bill.bill_id)
                self.state.laws_enacted = max(0, self.state.laws_enacted - 1)
                self.state.institutional_legitimacy = _clip(self.state.institutional_legitimacy - 10.0, 0.0, 100.0)
                macro.expectations.institutional_credibility = _clip(
                    macro.expectations.institutional_credibility - 0.08, 0.10, 0.98
                )
                self._news(
                    "The Establishment Center-Left Daily",
                    f"Constitutional Court annuls {bill.title}",
                    "The Court finds no extraordinary and urgent necessity; all bridge schedules are withdrawn.",
                    "WARNING",
                )
                self._log(f"{bill.title} annulled by the Constitutional Court.")

    def _hold_ordinary_vote(self, bill: BillState, hard: HardLayerEngine) -> None:
        result = self.preview_vote(bill)
        bill.result = result
        if result.passes:
            bill.status = "ENACTED"
            self.state.laws_enacted += 1
            for payload in payloads_for_bill(bill):
                hard.apply_clamped_policy(payload)
            self.state.government_cohesion = _clip(
                self.state.government_cohesion - 2.0 * bill.controversy, 0.0, 100.0
            )
            self._news(
                "The Parliamentary Wire",
                f"{bill.title} passes Congress, {result.ayes}–{result.nays}",
                f"The measure enters the Clamped Bridge with {result.abstentions} abstentions.",
                "POSITIVE",
            )
            self._log(f"{bill.title} approved {result.ayes}–{result.nays}.")
        else:
            bill.status = "REJECTED"
            self.state.laws_rejected += 1
            self.state.political_capital = _clip(self.state.political_capital - 5.0, 0.0, 100.0)
            self.state.government_cohesion = _clip(self.state.government_cohesion - 4.0, 0.0, 100.0)
            self._news(
                "The Parliamentary Wire",
                f"Government defeated on {bill.title}",
                f"The motion secured only {result.ayes} votes; 176 were required.",
                "WARNING",
            )
            self._log(f"{bill.title} rejected {result.ayes}–{result.nays}.")

    def _hold_convalidation_vote(self, bill: BillState, macro: MacroState, hard: HardLayerEngine) -> None:
        """Article 86: Congress must validate a decree-law shortly after it is issued.

        A decree takes effect immediately, but it still needs a majority. If the
        convalidation fails the decree is repealed and its bridge schedules
        are withdrawn, exactly as a court annulment would.
        """
        result = self.preview_vote(bill)
        bill.result = result
        bill.convalidated = result.passes
        if result.passes:
            self._news(
                "The Parliamentary Wire",
                f"Congress validates the decree-law on {bill.title}, {result.ayes}–{result.nays}",
                "The decree stays in force; constitutional scrutiny remains open."
                if bill.court_challenge_month is not None
                else "The decree stays in force.",
                "NEUTRAL",
            )
            self._log(f"Decree {bill.title} validated {result.ayes}–{result.nays}.")
            return
        bill.status = "DEROGATED"
        bill.court_challenge_month = None
        hard.bridge.revoke_policy(bill.bill_id)
        self.state.laws_enacted = max(0, self.state.laws_enacted - 1)
        self.state.laws_rejected += 1
        self.state.political_capital = _clip(self.state.political_capital - 6.0, 0.0, 100.0)
        self.state.government_cohesion = _clip(self.state.government_cohesion - 5.0, 0.0, 100.0)
        self.state.institutional_legitimacy = _clip(self.state.institutional_legitimacy - 3.0, 0.0, 100.0)
        macro.expectations.institutional_credibility = _clip(
            macro.expectations.institutional_credibility - 0.03, 0.10, 0.98
        )
        self._news(
            "The Parliamentary Wire",
            f"Congress overturns the decree-law on {bill.title}",
            f"Only {result.ayes} deputies voted to validate it; the measure is repealed and its effects withdrawn.",
            "WARNING",
        )
        self._log(f"Decree {bill.title} failed convalidation {result.ayes}–{result.nays} and was repealed.")

    def amend_bill(self, bill_id: str, amendment_text: str) -> BillState:
        self._require_active()
        bill = self._get_bill(bill_id)
        if bill.status != "IN_PARLIAMENT":
            raise ValueError("Only bills awaiting a vote can be amended in committee.")
        amendment_text = (amendment_text or "").strip()
        if len(amendment_text) < 5:
            raise ValueError("Describe the amendment (at least a few words).")
        if len(bill.amendments) >= MAX_AMENDMENTS_PER_BILL:
            raise ValueError(f"Committee accepts at most {MAX_AMENDMENTS_PER_BILL} amendments per bill.")
        if self.state.political_capital < AMENDMENT_COST:
            raise ValueError(f"A committee amendment requires {AMENDMENT_COST:.0f} political capital.")
        bill.amendments.append(amendment_text[:300])
        self.state.political_capital = _clip(self.state.political_capital - AMENDMENT_COST, 0.0, 100.0)
        self._log(f"Adopted committee amendment on {bill.title}: '{amendment_text[:40]}...'.")
        return bill

    def reshuffle_cabinet(self, portfolio: str, new_minister_faction: str) -> None:
        """Executes a Crisis de Gobierno, replacing a minister."""
        self._require_active()
        if new_minister_faction not in CABINET_FACTIONS:
            raise ValueError(f"Faction must be one of: {', '.join(CABINET_FACTIONS)}.")
        s = self.state
        ministers = [m for m in s.stakeholders.values() if m.is_minister and m.ministry_portfolio == portfolio]
        if not ministers:
            raise ValueError(f"No minister found for portfolio {portfolio}.")
        old_minister = ministers[0]

        if old_minister.faction == new_minister_faction:
            raise ValueError(f"The {portfolio} ministry is already held by the {new_minister_faction} wing.")
        if s.political_capital < 10.0:
            raise ValueError("A Cabinet Reshuffle requires 10 political capital.")

        s.political_capital -= 10.0
        # The outgoing wing resents losing the portfolio; the incoming wing is placated.
        barons = {"Fiscal Technocrats": "technocrat_baron", "Old Guard Labour": "oldguard_baron", "Regional Barons": "regional_baron"}
        losing = s.stakeholders.get(barons.get(old_minister.faction, ""))
        gaining = s.stakeholders.get(barons.get(new_minister_faction, ""))
        if losing is not None:
            losing.ideological_satisfaction = _clip(losing.ideological_satisfaction - 12.0, -100.0, 100.0)
            losing.memory.append(MemoryEntry(s.month_tick, "PRESSURE", f"The executive removed our wing from the {portfolio} ministry."))
        if gaining is not None:
            gaining.ideological_satisfaction = _clip(gaining.ideological_satisfaction + 10.0, -100.0, 100.0)
        old_minister.faction = new_minister_faction
        old_minister.ideological_satisfaction = 20.0
        old_minister.trust_score = 15.0
        old_minister.leak_propensity = 0.05
        s.government_cohesion = _clip(s.government_cohesion - 4.0, 0.0, 100.0)

        self._news(
            "The Establishment Center-Left Daily",
            f"Prime Minister executes Cabinet Reshuffle in {portfolio.title()}",
            f"The appointment realigns the ministry with the {new_minister_faction} wing.",
            "NEUTRAL",
        )
        self._log(f"Reshuffled cabinet: {old_minister.name} appointed to {portfolio} ({new_minister_faction}).")

    def meet_stakeholder(self, stakeholder_id: str, approach: str) -> None:
        self._require_active()
        s = self.state
        actor = self._get_actor(stakeholder_id)
        costs = {"listen": 3.0, "conciliate": 6.0, "pressure": 9.0}
        if approach not in costs:
            raise ValueError("Approach must be listen, conciliate or pressure.")
        cost = costs[approach]
        if s.political_capital < cost:
            raise ValueError(f"This meeting requires {cost:.0f} political capital.")
        s.political_capital -= cost
        actor.last_contacted_month = s.month_tick
        if approach == "listen":
            actor.trust_score = _clip(actor.trust_score + 4.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 4.0, -100.0, 100.0)
            actor.memory.append(MemoryEntry(s.month_tick, "CONSULTATION", "The executive listened to stated red lines before drafting."))
        elif approach == "conciliate":
            actor.trust_score = _clip(actor.trust_score + 8.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 10.0, -100.0, 100.0)
            actor.memory.append(MemoryEntry(
                s.month_tick,
                "PROMISE",
                "Private assurance: consult this actor before the next measure affecting their red lines.",
                due_month=s.month_tick + 6,
            ))
            if actor.linked_bloc:
                bloc = s.blocs[actor.linked_bloc]
                bloc.support = _clip(bloc.support + 3.0, 0.0, 100.0)
        else:
            actor.trust_score = _clip(actor.trust_score - 8.0, -100.0, 100.0)
            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction - 12.0, -100.0, 100.0)
            s.government_cohesion = _clip(s.government_cohesion - 2.0, 0.0, 100.0)
            if actor.linked_bloc:
                bloc = s.blocs[actor.linked_bloc]
                bloc.support = _clip(bloc.support + 7.0, 0.0, 100.0)
            actor.memory.append(MemoryEntry(s.month_tick, "PRESSURE", "The executive demanded compliance despite stated objections."))
            leak_probability = _clip(actor.leak_propensity * (1.0 - actor.ideological_satisfaction / 150.0), 0.0, 0.75)
            if self.rng.uniform() < leak_probability:
                s.government_approval = _clip(s.government_approval - 2.0, 0.0, 100.0)
                s.institutional_legitimacy = _clip(s.institutional_legitimacy - 1.0, 0.0, 100.0)
                self._news(
                    "The Conservative & Business Daily",
                    f"Leaked account describes pressure on {actor.name}",
                    "A private negotiating account reaches the press within hours of the meeting.",
                    "WARNING",
                )
        del actor.memory[:-30]
        self._log(f"Met {actor.name} using a {approach} approach; cost {cost:.0f} capital.")

    def converse(
        self,
        stakeholder_id: str,
        message: str,
        history: List[DialogueMessage],
        macro: MacroState,
    ) -> DialogueTurnOutput:
        """One free-text conversational turn with a stakeholder (DMaster dialogue).

        The generated deltas are clamped before touching political state, and any
        extracted commitment enters the same memory ledger as scripted promises,
        so ``_update_promises`` verifies it when it falls due.
        """
        self._require_active()
        s = self.state
        actor = self._get_actor(stakeholder_id)
        message = (message or "").strip()[:1200]
        if not message:
            raise ValueError("Say something to open the conversation.")
        if actor.dialogue_month != s.month_tick:
            actor.dialogue_month = s.month_tick
            actor.dialogue_turns = 0
        weight = DIALOGUE_TURN_WEIGHTS[actor.dialogue_turns] if actor.dialogue_turns < len(DIALOGUE_TURN_WEIGHTS) else 0.0
        turn = ConversationalDialogueEngine.converse(
            stakeholder=actor,
            player_message=message,
            dialogue_history=history,
            macro=macro,
            politics=s,
            episodic_memories=episodic_view(actor.memory, stakeholder_id),
        )
        actor.last_contacted_month = s.month_tick
        actor.dialogue_turns += 1

        def scaled(delta: float, bound: float) -> float:
            # Bad news always lands in full; goodwill fades with repetition.
            delta = _clip(delta, -bound, bound)
            return delta if delta < 0 else delta * weight

        actor.trust_score = _clip(actor.trust_score + scaled(turn.trust_delta, MAX_DIALOGUE_DELTA), -100.0, 100.0)
        actor.ideological_satisfaction = _clip(
            actor.ideological_satisfaction + scaled(turn.satisfaction_delta, MAX_DIALOGUE_DELTA),
            -100.0,
            100.0,
        )
        # Parliamentary goodwill only moves on the first conversation of the month.
        if actor.linked_bloc and turn.bloc_support_delta and (actor.dialogue_turns == 1 or turn.bloc_support_delta < 0):
            bloc = s.blocs.get(actor.linked_bloc)
            if bloc is not None:
                bloc.support = _clip(
                    bloc.support + _clip(turn.bloc_support_delta, -MAX_DIALOGUE_BLOC_DELTA, MAX_DIALOGUE_BLOC_DELTA),
                    0.0,
                    100.0,
                )
        if turn.extracted_commitment:
            self._record_commitment(actor, turn, macro)
        if turn.leak_triggered:
            self._news(
                "The Conservative & Business Daily",
                f"Leaked transcript reveals tense negotiations with {actor.name}",
                turn.leak_story or "Confidential meeting logs reach reporters following heated closed-door exchanges.",
                "WARNING",
            )
        self._log(f"Held a private conversation with {actor.name}.")
        return turn

    def _record_commitment(self, actor, turn: DialogueTurnOutput, macro: MacroState) -> None:
        """Store a conversational commitment after validating whatever the DMaster produced.

        Only whitelisted fiscal parameters are verifiable, the threshold must be
        a plausible move from today's value and the deadline is bounded. An open
        promise on the same parameter is replaced rather than stacked.
        """
        s = self.state
        key = turn.commitment_key if turn.commitment_key in VERIFIABLE_COMMITMENT_KEYS else None
        threshold = None
        comparison = "at_most" if turn.commitment_direction == "at_most" else "at_least"
        if key is not None:
            current = getattr(macro.fiscal, key, None)
            if not isinstance(current, (int, float)) or isinstance(current, bool) or turn.commitment_threshold is None:
                key = None
            else:
                span = max(abs(float(current)) * 0.5, 0.05)
                threshold = _clip(float(turn.commitment_threshold), float(current) - span, float(current) + span)
        due = turn.commitment_due_month if turn.commitment_due_month is not None else s.month_tick + 6
        due = int(_clip(due, s.month_tick + 2, s.month_tick + 18))
        if key is not None:
            for entry in actor.memory:
                if entry.kind == "PROMISE" and not entry.resolved and entry.verifiable_key == key:
                    entry.resolved = True
        actor.memory.append(MemoryEntry(
            month=s.month_tick,
            kind="PROMISE",
            text=str(turn.extracted_commitment)[:240],
            due_month=due,
            verifiable_key=key,
            target_threshold=threshold,
            comparison=comparison,
        ))
        del actor.memory[:-30]

    def honor_promise(self, stakeholder_id: str) -> None:
        """Follow through on an open *informal* assurance (consultation, access).

        Promises tied to a fiscal parameter cannot be bought off with capital:
        they are judged against the data when they fall due.
        """
        self._require_active()
        actor = self._get_actor(stakeholder_id)
        promise = next((m for m in actor.memory if m.kind == "PROMISE" and not m.resolved and not m.verifiable_key), None)
        if promise is None:
            if any(m.kind == "PROMISE" and not m.resolved for m in actor.memory):
                raise ValueError("This commitment is tied to a policy target; deliver the policy before it falls due.")
            raise ValueError("No open promise exists for this stakeholder.")
        if self.state.political_capital < 3.0:
            raise ValueError("Honouring the commitment requires 3 political capital.")
        self.state.political_capital -= 3.0
        promise.resolved = True
        actor.memory.append(MemoryEntry(self.state.month_tick, "PROMISE_KEPT", "The executive honoured its earlier private assurance."))
        actor.trust_score = _clip(actor.trust_score + 10.0, -100.0, 100.0)
        actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 4.0, -100.0, 100.0)
        self._log(f"Honoured a promise to {actor.name}; trust increased.")

    def respond_correspondence(self, correspondence_id: str, response: str) -> None:
        self._require_active()
        item = next((c for c in self.state.correspondence if c.correspondence_id == correspondence_id), None)
        if item is None:
            raise ValueError("Correspondence not found.")
        if item.status != "UNREAD":
            raise ValueError("This correspondence has already been handled.")
        actor = self._get_actor(item.sender_id)
        if response == "delegate":
            if self.state.political_capital < 1.0:
                raise ValueError("A delegated reply requires 1 political capital.")
            self.state.political_capital -= 1.0
            actor.trust_score = _clip(actor.trust_score + 2.0, -100.0, 100.0)
            item.status = "REPLIED"
        elif response == "meeting":
            self.meet_stakeholder(item.sender_id, "listen")
            item.status = "MEETING_HELD"
        elif response == "dismiss":
            actor.trust_score = _clip(actor.trust_score - 3.0, -100.0, 100.0)
            item.status = "DISMISSED"
        else:
            raise ValueError("Response must be delegate, meeting or dismiss.")

    def _update_stakeholders(self, macro: MacroState) -> None:
        s = self.state
        f = macro.fiscal
        youth = macro.cohorts[CohortId.YOUTH_PRECARIAT]
        prime = macro.cohorts[CohortId.PRIME_WORKING]
        retirees = macro.cohorts[CohortId.RETIREES]
        real_income = fmean([youth.per_capita_real_disposable_index, prime.per_capita_real_disposable_index])
        social_target = _clip(
            1.3 * (real_income - 100.0)
            - 100.0 * (macro.unemployment_rate - 0.115)
            - 70.0 * (macro.headline_cpi_annual - 0.020)
            + 12.0 * _log_ratio(f.spend_healthcare_bn, f.baseline_spend_healthcare_bn),
            -75.0,
            75.0,
        )
        fiscal_target = _clip(
            120.0 * (0.035 - macro.annualized_deficit_to_gdp)
            - 0.055 * (f.sovereign_spread_bps - 65.0),
            -75.0,
            75.0,
        )
        business_target = _clip(
            90.0 * (macro.real_gdp_growth_annual - 0.015)
            - 90.0 * (f.corporate_tax_rate - 0.23)
            - 0.025 * (f.sovereign_spread_bps - 65.0),
            -75.0,
            75.0,
        )
        for actor in s.stakeholders.values():
            sid = actor.stakeholder_id
            target = 0.45 * (s.government_approval - 50.0)
            if sid in {"economy_minister", "technocrat_baron", "brussels", "bank_chair", "core_envoy"}:
                target = fiscal_target
            elif sid in {"industrial_unions", "service_unions", "labour_minister", "oldguard_baron", "welfare_minister"}:
                target = social_target
            elif sid == "pensioners":
                target = _clip(1.8 * (retirees.per_capita_real_disposable_index - 100.0) + social_target * 0.45, -75.0, 75.0)
            elif sid == "housing_movement":
                target = _clip(-2.0 * (macro.market_rent_index - 100.0) + 1.2 * (youth.per_capita_real_disposable_index - 100.0), -75.0, 75.0)
            elif sid == "regional_baron":
                target = _clip(45.0 * _log_ratio(f.spend_regional_transfers_bn, 6.6) + 80.0 * (f.regional_execution_multiplier - 0.95), -75.0, 75.0)
            elif sid in {"employers", "infra_ceo", "retail_ceo", "tech_ceo"}:
                target = business_target
            elif sid == "central_banker":
                target = _clip(-100.0 * (macro.headline_cpi_annual - 0.020), -75.0, 75.0)
            elif sid in {"court_president", "interior_minister"}:
                target = _clip(1.5 * (s.institutional_legitimacy - 80.0) - 2.0 * s.decrees_issued, -75.0, 75.0)
            elif sid == "opposition_leader":
                target = _clip(45.0 - s.government_approval, -75.0, 75.0)
            actor.ideological_satisfaction = _clip(
                0.84 * actor.ideological_satisfaction + 0.16 * target, -100.0, 100.0
            )
            if s.month_tick - actor.last_contacted_month > 6:
                actor.trust_score = _clip(0.995 * actor.trust_score + 0.005 * 10.0, -100.0, 100.0)

    def _update_parliament(self, macro: MacroState) -> None:
        s = self.state
        government_satisfaction = fmean(
            a.ideological_satisfaction for a in s.stakeholders.values() if a.linked_bloc == "government_core"
        )
        cohort_approval = fmean(c.approval_rating for c in macro.cohorts.values())
        targets = {
            "government_core": 50.0 + 0.45 * (s.government_approval - 50.0) + 0.20 * (s.government_cohesion - 50.0) + 0.20 * government_satisfaction,
            "regional_allies": 45.0 + 0.25 * (s.government_approval - 50.0) + 0.35 * s.stakeholders["regional_baron"].ideological_satisfaction,
            "left_opposition": 40.0 + 0.20 * s.stakeholders["industrial_unions"].ideological_satisfaction + 0.10 * (macro.cohorts[CohortId.YOUTH_PRECARIAT].approval_rating - 50.0),
            "liberal_opposition": 35.0 + 0.20 * s.stakeholders["employers"].ideological_satisfaction,
            "conservative_opposition": 25.0 - 0.20 * (s.government_approval - 50.0),
        }
        for bloc_id, bloc in s.blocs.items():
            bloc.support = _clip(0.90 * bloc.support + 0.10 * targets[bloc_id], 0.0, 100.0)
            bloc.lobbying_bonus *= 0.72
        cohesion_target = _clip(
            45.0 + 0.20 * government_satisfaction + 0.20 * s.political_capital + 0.15 * s.institutional_legitimacy,
            0.0,
            100.0,
        )
        s.government_cohesion = _clip(0.90 * s.government_cohesion + 0.10 * cohesion_target, 0.0, 100.0)
        approval_target = 0.85 * cohort_approval + 0.15 * (0.60 * s.institutional_legitimacy)
        s.government_approval = _clip(0.88 * s.government_approval + 0.12 * approval_target, 0.0, 100.0)
        s.institutional_legitimacy = _clip(s.institutional_legitimacy + 0.08, 0.0, 100.0)

    def _update_promises(self, macro: MacroState) -> None:
        for actor in self.state.stakeholders.values():
            for memory in actor.memory:
                if memory.kind == "PROMISE" and not memory.resolved and memory.due_month is not None and memory.due_month < self.state.month_tick:
                    memory.resolved = True
                    # Check verifiable condition if present
                    if memory.verifiable_key and memory.target_threshold is not None:
                        val = getattr(macro.fiscal, memory.verifiable_key, None)
                        tolerance = 1e-6 * max(1.0, abs(memory.target_threshold))
                        kept = val is not None and (
                            val <= memory.target_threshold + tolerance
                            if memory.comparison == "at_most"
                            else val >= memory.target_threshold - tolerance
                        )
                        if kept:
                            actor.memory.append(MemoryEntry(self.state.month_tick, "PROMISE_KEPT", f"The executive kept its commitment on {memory.verifiable_key}."))
                            actor.trust_score = _clip(actor.trust_score + 12.0, -100.0, 100.0)
                            actor.ideological_satisfaction = _clip(actor.ideological_satisfaction + 8.0, -100.0, 100.0)
                            self._log(f"Kept commitment on {memory.verifiable_key} to {actor.name}; trust surged.")
                            continue

                    memory.is_broken = True
                    actor.memory.append(MemoryEntry(
                        self.state.month_tick,
                        "PROMISE_BROKEN",
                        f"The executive broke its word: {memory.text}" if memory.verifiable_key
                        else "A private assurance expired without executive follow-through.",
                    ))
                    actor.trust_score = _clip(actor.trust_score - 10.0, -100.0, 100.0)
                    actor.ideological_satisfaction = _clip(actor.ideological_satisfaction - 6.0, -100.0, 100.0)
                    self._log(f"An expired promise damaged trust with {actor.name}.")

    def _generate_correspondence(self, macro: MacroState) -> None:
        s = self.state
        # Letters left unanswered for three months are filed away, and the
        # sender notices: ignoring the inbox is a choice with a (small) cost.
        for item in s.correspondence:
            if item.status == "UNREAD" and s.month_tick - item.month >= 3:
                item.status = "IGNORED"
                sender = s.stakeholders.get(item.sender_id)
                if sender is not None:
                    penalty = 4.0 if item.kind in {"WARNING", "ULTIMATUM"} else 1.5
                    sender.trust_score = _clip(sender.trust_score - penalty, -100.0, 100.0)

        pulse = BatchProxyEngines.run_world_pulse(macro, s)
        waiting = {c.sender_id for c in s.correspondence if c.status == "UNREAD"}
        accepted = 0
        for item in pulse.inbox_items:
            # Generated letters must come from a real actor, and one open letter
            # per sender is enough: the next one waits until this is handled.
            if item.stakeholder_id not in s.stakeholders or item.stakeholder_id in waiting:
                continue
            waiting.add(item.stakeholder_id)
            s.correspondence.append(Correspondence(
                correspondence_id=f"corr-{s.month_tick}-{item.stakeholder_id}",
                month=s.month_tick,
                sender_id=item.stakeholder_id,
                kind=item.kind if item.kind in INBOX_KINDS else "INQUIRY",
                subject=str(item.subject)[:160],
                body=str(item.body)[:1200],
            ))
            accepted += 1
            if accepted >= 3:
                break
        unread = [c for c in s.correspondence if c.status == "UNREAD"]
        if len(unread) > 18:
            for itm in unread[:-18]:
                itm.status = "ARCHIVED"
        del s.correspondence[:-80]

    def _generate_press(self, macro: MacroState, previous: MacroState) -> None:
        polity = BatchProxyEngines.run_routine_polity(macro, previous, self.state)
        for story in polity.news_stories[:4]:
            self._news(
                str(story.outlet)[:80],
                str(story.headline)[:200],
                str(story.body)[:1200],
                story.sentiment if story.sentiment in STORY_SENTIMENTS else "NEUTRAL",
            )

    def _update_briefing(self, macro: MacroState) -> None:
        s = self.state
        alerts: List[str] = []
        if macro.fiscal.sovereign_spread_bps > 200.0:
            alerts.append(f"MARKET RISK — sovereign spread at {macro.fiscal.sovereign_spread_bps:.0f} bp.")
        if macro.headline_cpi_annual > 0.04:
            alerts.append(f"COST OF LIVING — headline inflation reached {100.0 * macro.headline_cpi_annual:.1f}%.")
        if macro.unemployment_rate > 0.14:
            alerts.append(f"LABOUR — unemployment is {100.0 * macro.unemployment_rate:.1f}%; union patience is finite.")
        if macro.fiscal.pension_reserve_fund_bn < 5.0:
            alerts.append("PENSIONS — La Hucha is close to depletion; general-budget transfers will follow.")
        due = [b for b in s.bills if self._awaiting_vote(b)]
        for bill in due[:2]:
            preview = self.preview_vote(bill)
            label = "convalidation" if bill.route == "decree" else "vote"
            alerts.append(f"CONGRESS — {bill.title}: {label} M{bill.vote_month}, current whip count {preview.ayes}/176.")
        proposal = self.open_budget_proposal(macro)
        if proposal is not None and s.election is None:
            budget_preview = self.preview_budget_vote(proposal, macro)
            alerts.append(
                f"PGE — Year {proposal.proposed_year} budget faces Congress in December: whip count {budget_preview.ayes}/176."
            )
        if s.censure_risk > 0.40:
            alerts.append(f"POLITICAL CRISIS — Constructive Censure Risk elevated ({100.0 * s.censure_risk:.0f}%).")
        if s.political_capital < 20.0:
            alerts.append("CHIEF OF STAFF — political capital is low; defer new fights and rebuild consent.")
        if s.election is None:
            alerts.append(f"TERM — {max(0, s.election_month - macro.month_tick)} months remain before the general election.")
        alerts.append(
            f"FLASH — growth {100.0 * macro.real_gdp_growth_annual:.1f}%, CPI {100.0 * macro.headline_cpi_annual:.1f}%, cohesion {s.government_cohesion:.0f}, capital {s.political_capital:.0f}."
        )
        if s.campaign_status == "OUSTED_BY_CENSURE":
            alerts.insert(0, "GAME OVER — the government fell to a constructive motion of no confidence.")
        elif s.election is not None:
            alerts.insert(0, f"TERM COMPLETE — election result: {s.election.outcome.replace('_', ' ').title()}.")
        s.briefing = alerts[:8]

    def _check_constructive_censure(self, macro: MacroState) -> None:
        s = self.state
        alienated_barons = 0
        for bid in ["technocrat_baron", "oldguard_baron", "regional_baron"]:
            if s.stakeholders[bid].ideological_satisfaction < -30.0:
                alienated_barons += 1

        if alienated_barons >= 2 and s.government_approval < 32.0:
            s.censure_risk = min(1.0, s.censure_risk + 0.25)
            if s.censure_risk >= 1.0:
                s.campaign_status = "OUSTED_BY_CENSURE"
                s.legacy = self._compute_legacy(macro)
                self._news(
                    "The Parliamentary Wire",
                    "Government falls in Constructive Vote of No Confidence",
                    "A cross-party motion in Congress unseats the Prime Minister following coalition collapse.",
                    "WARNING",
                )
                self._log("The government fell in a Constructive Vote of No Confidence (Moción de Censura).")
        else:
            s.censure_risk = max(0.0, s.censure_risk - 0.15)

    def _resolve_election(self, macro: MacroState) -> None:
        s = self.state
        gov_vote = _clip(macro.headline_voting_intention_gov, 8.0, 48.0)
        raw_votes = {
            "government_core": gov_vote,
            "regional_allies": _clip(10.0 + 0.05 * s.stakeholders["regional_baron"].ideological_satisfaction, 4.0, 16.0),
            "left_opposition": _clip(13.0 + 0.04 * (50.0 - macro.cohorts[CohortId.YOUTH_PRECARIAT].approval_rating), 5.0, 22.0),
            "liberal_opposition": _clip(11.0 + 0.03 * s.stakeholders["employers"].ideological_satisfaction, 4.0, 20.0),
            "conservative_opposition": _clip(29.0 + 0.10 * (50.0 - s.government_approval), 15.0, 43.0),
        }
        total = sum(raw_votes.values())
        shares = {key: 100.0 * value / total for key, value in raw_votes.items()}
        quotients = sorted(
            ((votes / divisor, bloc_id) for bloc_id, votes in raw_votes.items() for divisor in range(1, 351)),
            key=lambda item: (-item[0], item[1]),
        )
        seats = {bloc_id: 0 for bloc_id in raw_votes}
        for _, bloc_id in quotients[:350]:
            seats[bloc_id] += 1
        coalition_seats = seats["government_core"] + seats["regional_allies"]
        if coalition_seats >= 176:
            outcome = "RE_ELECTED"
        elif coalition_seats + seats["left_opposition"] >= 176:
            outcome = "COALITION_REQUIRED"
        else:
            outcome = "DEFEATED"
        s.election = ElectionResult(macro.month_tick, shares, seats, coalition_seats, outcome)
        s.campaign_status = "TERM_COMPLETE"
        s.legacy = self._compute_legacy(macro)
        self._news(
            "The Parliamentary Wire",
            f"Election night: {outcome.replace('_', ' ').title()}",
            f"The outgoing government and regional allies control {coalition_seats} of 350 seats.",
            "POSITIVE" if outcome == "RE_ELECTED" else "WARNING",
        )
        self._log(f"The 48-month term ended: {outcome}; legacy assessment published.")

    def _compute_legacy(self, macro: MacroState) -> Dict[str, float]:
        s = self.state
        prosperity = _clip(
            55.0 + 500.0 * (macro.real_gdp_growth_annual - 0.015)
            - 220.0 * (macro.unemployment_rate - 0.115)
            - 100.0 * max(0.0, macro.net_wealth_gini - 0.585),
            0.0,
            100.0,
        )
        stability = _clip(
            90.0 - 500.0 * abs(macro.headline_cpi_annual - 0.020)
            - 0.05 * max(0.0, macro.fiscal.sovereign_spread_bps - 65.0)
            - 150.0 * max(0.0, macro.annualized_deficit_to_gdp - 0.03),
            0.0,
            100.0,
        )
        institutions = _clip(
            0.45 * s.institutional_legitimacy + 45.0 * macro.expectations.institutional_credibility
            - 8.0 * macro.budget.years_prorogued - (15.0 if macro.fiscal.troika_memorandum_active else 0.0),
            0.0,
            100.0,
        )
        future = _clip(
            50.0 + 80.0 * (macro.active_human_capital_h - 1.0)
            + 60.0 * (macro.green_energy_share - 0.42)
            + 0.08 * (macro.public_infra_grid_rail_bn - 780.0),
            0.0,
            100.0,
        )
        mandate = _clip(0.55 * s.government_approval + 0.45 * s.government_cohesion, 0.0, 100.0)
        overall = 0.25 * prosperity + 0.25 * stability + 0.20 * institutions + 0.20 * future + 0.10 * mandate
        return {
            "shared_prosperity": prosperity,
            "economic_stability": stability,
            "institutional_strength": institutions,
            "future_foundations": future,
            "political_mandate": mandate,
            "historical_legacy": overall,
        }

    def _get_actor(self, stakeholder_id: str):
        try:
            return self.state.stakeholders[stakeholder_id]
        except KeyError as exc:
            raise ValueError("Unknown stakeholder.") from exc

    def _get_bill(self, bill_id: str) -> BillState:
        bill = next((b for b in self.state.bills if b.bill_id == bill_id), None)
        if bill is None:
            raise ValueError("Bill not found.")
        return bill
