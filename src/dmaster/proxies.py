"""
The 3 Monthly Batch Proxy LLM Engines.

Implements Section 5.2 of the Master Architecture Specification:
1. Proxy_World_Pulse: Updates background stakeholders & drafts Correspondence Inbox.
2. Proxy_Routine_Polity: Synthesizes the 4 ideological newspapers & background state.
3. Proxy_Collective_Psyche: Evaluates narrative credibility vs CPI/unemployment.
"""

from __future__ import annotations
from typing import Dict, List, Optional
from pydantic import BaseModel, Field

from src.i18n import language_note, tr
from src.dmaster.llm_client import CLIENT
from src.hard_layer.state import MacroState
from src.soft_layer.state import Correspondence, NewsStory, PoliticalState, StakeholderState


class StakeholderInboxItem(BaseModel):
    stakeholder_id: str
    kind: str  # "INQUIRY", "EARLY_ANXIETY", "PARTNERSHIP_PITCH", "WARNING", "ULTIMATUM"
    subject: str
    body: str


class WorldPulseOutput(BaseModel):
    inbox_items: List[StakeholderInboxItem] = Field(default_factory=list)
    satisfaction_deltas: Dict[str, float] = Field(default_factory=dict)
    summary_memo: str = ""


class MediaStoryItem(BaseModel):
    outlet: str
    headline: str
    body: str
    sentiment: str = "NEUTRAL"


class RoutinePolityOutput(BaseModel):
    news_stories: List[MediaStoryItem] = Field(default_factory=list)
    briefing_alerts: List[str] = Field(default_factory=list)
    minor_ministerial_regulation: Optional[str] = None


class CollectivePsycheOutput(BaseModel):
    expected_inflation_nudge: float = 0.0
    expected_deficit_nudge: float = 0.0
    approval_shift_points: float = 0.0
    public_mood_summary: str = ""


class BatchProxyEngines:
    """Orchestrates the 3 monthly LLM calls or deterministic fallback generators."""

    @staticmethod
    def run_world_pulse(macro: MacroState, politics: PoliticalState) -> WorldPulseOutput:
        """
        Proxy 1: Ingests macro state & stakeholder disposition to draft Correspondence Inbox.
        """
        def deterministic_fallback() -> WorldPulseOutput:
            items = []
            f = macro.fiscal
            youth = macro.cohorts[2]

            # Financial/European concerns
            if f.sovereign_spread_bps > 150.0 or macro.annualized_deficit_to_gdp > 0.038:
                items.append(
                    StakeholderInboxItem(
                        stakeholder_id="brussels",
                        kind="WARNING",
                        subject=tr("Fiscal consolidation trajectory and Stability Pact compliance"),
                        body=tr("Deficit is tracking at {annualized_deficit_to_gdp:.1f}% with bond spreads at {sovereign_spread_bps:.0f} bps. The Commission requests an updated medium-term fiscal adjustment plan before the next European semester deadline.", annualized_deficit_to_gdp=100.0 * macro.annualized_deficit_to_gdp, sovereign_spread_bps=f.sovereign_spread_bps),
                    )
                )

            # Housing / Youth concerns
            if macro.market_rent_index > 105.0 or youth.per_capita_real_disposable_index < 98.0:
                items.append(
                    StakeholderInboxItem(
                        stakeholder_id="housing_movement",
                        kind="EARLY_ANXIETY",
                        subject=tr("Rental cost pressure on young households"),
                        body=tr("Market rents have risen to index {market_rent_index:.1f} while youth purchasing power lags. Tenant assemblies are preparing mobilization calendars unless supply or protection measures advance.", market_rent_index=macro.market_rent_index),
                    )
                )

            # Industrial Union dialogue
            if macro.headline_cpi_annual > 0.035 or macro.sectors[3].strike_disruption > 0.05:
                items.append(
                    StakeholderInboxItem(
                        stakeholder_id="industrial_unions",
                        kind="INQUIRY",
                        subject=tr("Purchasing power and industrial peace in manufacturing"),
                        body=tr("Headline CPI stands at {headline_cpi_annual:.1f}%. Real wage erosion is heightening rank-and-file friction. We request an executive round table on collective bargaining guarantees.", headline_cpi_annual=100.0 * macro.headline_cpi_annual),
                    )
                )

            # A different delegation writes each month. Follow through on the player's deals.
            regional = [b for b in politics.blocs.values() if b.territory]
            party = regional[(macro.month_tick - 1) % len(regional)]
            actor = politics.stakeholders[party.negotiator]
            bill = next((b for b in politics.bills if b.status == "IN_PARLIAMENT"), None)
            pledge = next((m for m in actor.memory if m.kind == "PROMISE" and not m.resolved), None)
            if pledge:
                subject = tr("{short_name} wants a date for the consultation", short_name=party.short_name)
                body = tr("We have until month {due_month}. This is what we agreed to in Madrid. {value}", due_month=pledge.due_month, value=pledge.text)
            elif bill and party.bloc_id in bill.territorial_pacts:
                subject = tr("{short_name} reports back on {title}", short_name=party.short_name, title=bill.title)
                body = tr("Thank you for hearing us out. I’ll report to the group before the vote in month {vote_month}. Our agreement covers this bill alone.", vote_month=bill.vote_month)
            elif bill:
                subject = tr("{short_name} sets terms for {title}", short_name=party.short_name, title=bill.title)
                body = tr("Our {seats} deputies meet before the vote in month {vote_month}. {demand}. That gives me a case to take back to the group.", seats=party.seats, vote_month=bill.vote_month, demand=party.demand)
            else:
                subject = f"{party.territory} · {actor.red_lines[0]}"
                body = tr("Before you bring the next proposal to Congress, please meet our delegation. {demand}. We want to see that in writing.", demand=party.demand)
            items.insert(0, StakeholderInboxItem(
                stakeholder_id=actor.stakeholder_id, kind="PARTNERSHIP_PITCH", subject=subject, body=body,
            ))

            return WorldPulseOutput(
                inbox_items=items[:3],
                summary_memo=tr("Month {month_tick}: Stakeholder correspondence prioritized based on market and cost-of-living indicators.", month_tick=macro.month_tick),
            )

        prompt = f"""
        Current Month: {macro.month_tick}
        Real GDP Annual Growth: {100.0 * macro.real_gdp_growth_annual:.2f}%
        Headline CPI Annual: {100.0 * macro.headline_cpi_annual:.2f}%
        Unemployment Rate: {100.0 * macro.unemployment_rate:.2f}%
        Sovereign Bond Spread: {macro.fiscal.sovereign_spread_bps:.1f} bps
        Annualized Deficit/GDP: {100.0 * macro.annualized_deficit_to_gdp:.2f}%
        Rent Index: {macro.market_rent_index:.1f}
        Institutional Credibility: {100.0 * macro.expectations.institutional_credibility:.0f}%

        Select the 3 most agitated or opportunistic stakeholders from these contacts: {", ".join(politics.stakeholders)}.
        Write an authentic, in-character correspondence letter for each, referencing specific numbers.
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=WorldPulseOutput,
            system_instruction="You are Proxy_World_Pulse. Output authentic in-character letters for the Prime Minister's inbox. " + language_note(),
            fallback_fn=deterministic_fallback,
        )

    @staticmethod
    def run_routine_polity(macro: MacroState, previous: MacroState, politics: PoliticalState) -> RoutinePolityOutput:
        """
        Proxy 2: Generates 4 ideological newspaper front pages and executive briefing alerts.
        """
        def deterministic_fallback() -> RoutinePolityOutput:
            spread = macro.fiscal.sovereign_spread_bps
            cpi = 100.0 * macro.headline_cpi_annual
            gdp_growth = 100.0 * macro.real_gdp_growth_annual
            unemp = 100.0 * macro.unemployment_rate
            deficit = 100.0 * macro.annualized_deficit_to_gdp

            stories = [
                MediaStoryItem(
                    outlet="The Financial & Market Daily",
                    headline=tr("Bonos yield {spread:.0f} bp over Bunds as markets assess fiscal deficit of {deficit:.1f}%", spread=spread, deficit=deficit),
                    body=tr("Institutional credibility index is at {institutional_credibility:.0f}%. Analysts watch the Treasury cash reserve buffer and upcoming debt rollover auctions.", institutional_credibility=100.0 * macro.expectations.institutional_credibility),
                    sentiment="WARNING" if spread > 160 else "NEUTRAL",
                ),
                MediaStoryItem(
                    outlet="The Establishment Center-Left Daily",
                    headline=tr("Government balances public services amidst {cpi:.1f}% inflation pressures", cpi=cpi),
                    body=tr("Healthcare allocation stands at €{spend_healthcare_bn:.2f}bn. Regional execution multiplier is calibrated at {regional_execution_multiplier:.0f}%.", spend_healthcare_bn=macro.fiscal.spend_healthcare_bn, regional_execution_multiplier=100.0 * macro.fiscal.regional_execution_multiplier),
                    sentiment="NEUTRAL",
                ),
                MediaStoryItem(
                    outlet="The Conservative & Business Daily",
                    headline=tr("Business confidence records {business_confidence_index:.1f} points under current corporate tax regime", business_confidence_index=macro.expectations.business_confidence_index),
                    body=tr("Real annualized GDP growth stands at {gdp_growth:.1f}%. Industry associations call for labor flexibility and energy cost relief.", gdp_growth=gdp_growth),
                    sentiment="POSITIVE" if macro.expectations.business_confidence_index >= 52.0 else "WARNING",
                ),
                MediaStoryItem(
                    outlet="The Populist Broadcast & Social Feed",
                    headline=tr("Voters face {cpi:.1f}% cost-of-living and {unemp:.1f}% joblessness on the streets", cpi=cpi, unemp=unemp),
                    body=tr("Youth unemployment touches {youth_unemployment_rate:.1f}%. Rent pressure mounts as tenancy associations demand government intervention.", youth_unemployment_rate=100.0 * macro.youth_unemployment_rate),
                    sentiment="WARNING" if cpi > 3.8 or unemp > 13.0 else "NEUTRAL",
                ),
            ]

            alerts = [
                tr("FLASH — Real GDP Growth: {gdp_growth:.1f}%, CPI: {cpi:.1f}%, Deficit: {deficit:.1f}%, Spread: {spread:.0f} bps.", gdp_growth=gdp_growth, cpi=cpi, deficit=deficit, spread=spread),
                tr("PARLIAMENT — Government Cohesion: {government_cohesion:.0f}/100, Political Capital: {political_capital:.0f}/100.", government_cohesion=politics.government_cohesion, political_capital=politics.political_capital),
            ]
            if spread > 200:
                alerts.append(tr("MARKET RISK — Sovereign bond spread elevated at {spread:.0f} bps.", spread=spread))
            if cpi > 4.0:
                alerts.append(tr("INFLATION RISK — Annualized CPI accelerating at {cpi:.1f}%.", cpi=cpi))

            return RoutinePolityOutput(
                news_stories=stories,
                briefing_alerts=alerts,
                minor_ministerial_regulation=tr("Decree on simplified administrative certification for energy efficiency audits."),
            )

        prompt = f"""
        Generate the 4 newspaper front pages and Chief of Staff executive briefing for Month {macro.month_tick}:
        GDP Growth: {100.0 * macro.real_gdp_growth_annual:.2f}%
        Inflation (CPI): {100.0 * macro.headline_cpi_annual:.2f}%
        Unemployment: {100.0 * macro.unemployment_rate:.2f}%
        Sovereign Spread: {macro.fiscal.sovereign_spread_bps:.0f} bps
        Deficit/GDP: {100.0 * macro.annualized_deficit_to_gdp:.2f}%
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=RoutinePolityOutput,
            system_instruction="You are Proxy_Routine_Polity. Generate 4 sharp, distinct ideological news stories and the Chief of Staff briefing. " + language_note(),
            fallback_fn=deterministic_fallback,
        )

    @staticmethod
    def run_collective_psyche(macro: MacroState, politics: PoliticalState) -> CollectivePsycheOutput:
        """
        Proxy 3: Evaluates public expectations and Barómetro CIS polling.
        """
        def deterministic_fallback() -> CollectivePsycheOutput:
            gap = macro.headline_cpi_annual - 0.02
            inf_nudge = max(-0.015, min(0.015, gap * 0.15))
            def_gap = macro.annualized_deficit_to_gdp - 0.03
            def_nudge = max(-0.015, min(0.015, def_gap * 0.20))

            return CollectivePsycheOutput(
                expected_inflation_nudge=inf_nudge,
                expected_deficit_nudge=def_nudge,
                approval_shift_points=0.0,
                public_mood_summary=tr("Public expectations anchored to recent inflation trajectory and employment stability."),
            )

        prompt = f"""
        Evaluate expectations:
        CPI: {100.0 * macro.headline_cpi_annual:.2f}%
        Deficit: {100.0 * macro.annualized_deficit_to_gdp:.2f}%
        Credibility: {100.0 * macro.expectations.institutional_credibility:.0f}%
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=CollectivePsycheOutput,
            system_instruction="You are Proxy_Collective_Psyche. Output expectations nudges.",
            fallback_fn=deterministic_fallback,
        )
