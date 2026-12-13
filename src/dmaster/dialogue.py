"""
Multi-Turn Conversational Stakeholder Dialogue & Interview Engine.

Implements Section 4.1, 4.2, 4.5, and 6.2 of the Master Architecture Specification:
1. Hydrates dormant stakeholders with personas, red lines, real-time macro indicators,
   and retrieved Smallville episodic memories.
2. Evaluates player conversational turns, shifting trust and satisfaction.
3. Extracts commitments and evaluates leak propensities.
4. Agent_Hypocrisy_Inquisitor: Cross-checks public statements against private transcripts.
"""

from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel

from src.dmaster.llm_client import CLIENT
from src.dmaster.memory import EpisodicMemoryNode, MemoryRetriever
from src.hard_layer.state import BUDGET_SPENDING_KEYS, BUDGET_TAX_KEYS, MacroState
from src.soft_layer.state import PoliticalState, StakeholderState


# Fiscal parameters a conversational commitment may be verified against.
VERIFIABLE_COMMITMENT_KEYS = frozenset(BUDGET_SPENDING_KEYS) | frozenset(BUDGET_TAX_KEYS) | {
    "minimum_wage_smi_k",
    "monthly_pension_per_retiree_k",
    "min_pension_per_retiree_k",
    "monthly_unemp_benefit_k",
    "retirement_age",
}


class DialogueMessage(BaseModel):
    role: str  # "player" or "stakeholder"
    content: str


class DialogueTurnOutput(BaseModel):
    spoken_reply: str
    inner_monologue: str = ""
    trust_delta: float = 0.0
    satisfaction_delta: float = 0.0
    bloc_support_delta: float = 0.0
    extracted_commitment: Optional[str] = None
    commitment_key: Optional[str] = None
    commitment_threshold: Optional[float] = None
    # "at_least" (default) or "at_most": how the fiscal value is judged at the due month.
    commitment_direction: Optional[str] = None
    commitment_due_month: Optional[int] = None
    leak_triggered: bool = False
    leak_story: Optional[str] = None


class HypocrisyCheckOutput(BaseModel):
    has_hypocrisy: bool = False
    contradiction_summary: str = ""
    leak_headline: Optional[str] = None
    leak_body: Optional[str] = None
    credibility_penalty: float = 0.0


class ConversationalDialogueEngine:
    """Orchestrates live multi-turn dialogue with stakeholders, ministers, and press."""

    @staticmethod
    def converse(
        stakeholder: StakeholderState,
        player_message: str,
        dialogue_history: List[DialogueMessage],
        macro: MacroState,
        politics: PoliticalState,
        episodic_memories: List[EpisodicMemoryNode],
    ) -> DialogueTurnOutput:
        """
        Hydrates the stakeholder and responds to the player's natural language input.
        """
        retrieved = MemoryRetriever.retrieve_top_memories(
            episodic_memories, macro.month_tick, player_message, top_k=4
        )
        memories_text = "\n".join([f"- Month {m.month} [{m.category}]: {m.summary}" for m in retrieved]) or "No prior private memories."
        history_text = "\n".join(f"{m.role}: {m.content}" for m in dialogue_history[-8:]) or "(new conversation)"

        def deterministic_fallback() -> DialogueTurnOutput:
            lower = player_message.lower()
            sid = stakeholder.stakeholder_id
            trust_d = 2.0
            sat_d = 2.0
            bloc_d = 0.0
            commitment = None
            comm_key = None
            comm_val = None
            comm_due = None
            comm_direction = None
            leak = False

            # Faction and role specific logic
            if sid == "regional_baron":
                if any(w in lower for w in ["transfer", "regional", "infrastructure", "funding", "invest"]):
                    reply = "Prime Minister, our territory expects tangible progress. If regional transfers and infrastructure allocations are ring-fenced, our 38 votes in Congress will provide stability for your budget."
                    sat_d = 6.0
                    trust_d = 4.0
                    bloc_d = 8.0
                    commitment = "Guarantee regional transfer and infrastructure allocation"
                    comm_key = "spend_regional_transfers_bn"
                    comm_val = 6.8
                    comm_due = macro.month_tick + 6
                elif any(w in lower for w in ["pressure", "comply", "discipline", "threat"]):
                    reply = "Do not mistake our parliamentary responsibility for subservience. We have governed our territory long before this coalition and will do so long after."
                    sat_d = -10.0
                    trust_d = -6.0
                    leak = stakeholder.leak_propensity > 0.12
                else:
                    reply = "We hear your perspective, but territorial baronies require firm commitments before the next vote."

            elif sid == "economy_minister":
                if any(w in lower for w in ["deficit", "brussels", "consolidation", "fiscal", "spread"]):
                    reply = f"Presidente, the bond spread is at {macro.fiscal.sovereign_spread_bps:.0f} bps. We cannot afford fiscal improvisations before the Treasury debt auction. A steady consolidation trajectory will anchor market confidence."
                    sat_d = 6.0
                    trust_d = 4.0
                else:
                    reply = "Any new expenditure must be paired with credible structural revenue or we risk triggering European scrutiny."

            elif sid in {"industrial_unions", "service_unions"}:
                if any(w in lower for w in ["wage", "pact", "purchasing power", "indexation", "worker", "smi", "minimum"]):
                    reply = "Our rank and file cannot shoulder inflation alone while corporate margins recover. Lift the minimum wage and we will sit at the table on a moderation pact."
                    sat_d = 5.0
                    trust_d = 4.0
                    bloc_d = 5.0
                    commitment = "Raise the minimum wage (SMI) by at least 3%"
                    comm_key = "minimum_wage_smi_k"
                    comm_val = round(macro.fiscal.minimum_wage_smi_k * 1.03, 4)
                    comm_due = macro.month_tick + 9
                else:
                    reply = "Workers expect more than rhetorical assurances; we need to see protective measures on the congressional order paper."

            elif sid in {"employers", "retail_ceo", "tech_ceo", "infra_ceo"} and any(
                w in lower for w in ["tax", "corporate", "invest", "competitiveness", "business"]
            ):
                reply = "Investment follows predictability. Hold the corporate tax rate where it is for the rest of the year and our members will keep their capex plans on schedule."
                sat_d = 5.0
                trust_d = 4.0
                bloc_d = 4.0
                commitment = "Do not raise the corporate tax rate"
                comm_key = "corporate_tax_rate"
                comm_val = macro.fiscal.corporate_tax_rate
                comm_direction = "at_most"
                comm_due = macro.month_tick + 9
            elif sid == "pensioners" and any(w in lower for w in ["pension", "indexation", "cpi", "retire"]):
                reply = "Retirees remember who protected their purchasing power. Keep pensions indexed to prices and we will not march on the Moncloa."
                sat_d = 6.0
                trust_d = 4.0
                bloc_d = 3.0
                commitment = "Keep the monthly pension per retiree at or above today's level"
                comm_key = "monthly_pension_per_retiree_k"
                comm_val = macro.fiscal.monthly_pension_per_retiree_k
                comm_due = macro.month_tick + 12
            elif sid == "welfare_minister" and any(w in lower for w in ["health", "hospital", "education", "school"]):
                reply = "Waiting lists are the first thing voters notice. Give me a real increase in the healthcare appropriation and I will defend the rest of the budget in cabinet."
                sat_d = 5.0
                trust_d = 3.0
                commitment = "Raise real healthcare spending by at least 3%"
                comm_key = "spend_healthcare_bn"
                comm_val = round(macro.fiscal.spend_healthcare_bn * 1.03, 4)
                comm_due = macro.month_tick + 9
            else:
                reply = f"I appreciate the direct consultation, Prime Minister. Our position on {stakeholder.red_lines[0] if stakeholder.red_lines else 'institutional stability'} remains clear."

            return DialogueTurnOutput(
                spoken_reply=reply,
                inner_monologue=f"Assessing executive reliability in Month {macro.month_tick}.",
                trust_delta=trust_d,
                satisfaction_delta=sat_d,
                bloc_support_delta=bloc_d,
                extracted_commitment=commitment,
                commitment_key=comm_key,
                commitment_threshold=comm_val,
                commitment_direction=comm_direction,
                commitment_due_month=comm_due,
                leak_triggered=leak,
            )

        prompt = f"""
        You are roleplaying as {stakeholder.name}, {stakeholder.role} (Faction: {stakeholder.faction}).
        Current Trust in Player: {stakeholder.trust_score:.1f}/100.
        Current Ideological Satisfaction: {stakeholder.ideological_satisfaction:.1f}/100.
        Your Red Lines: {', '.join(stakeholder.red_lines)}.

        Macroeconomic Reality:
        - Real GDP Growth: {100.0 * macro.real_gdp_growth_annual:.2f}%
        - Headline CPI: {100.0 * macro.headline_cpi_annual:.2f}%
        - Sovereign Spread: {macro.fiscal.sovereign_spread_bps:.0f} bps
        - Deficit: {100.0 * macro.annualized_deficit_to_gdp:.2f}%
        - Market Rent Index: {macro.market_rent_index:.1f}

        Your Relevant Memories:
        {memories_text}

        Conversation so far:
        {history_text}

        The Prime Minister says to you:
        "{player_message}"

        Respond in character. Be firm on your red lines, acknowledge past promises or betrayals, and state what you demand or will concede.
        Keep trust/satisfaction deltas between -12 and +12. If the Prime Minister makes a concrete, checkable promise,
        set extracted_commitment and, when it maps to a fiscal parameter, commitment_key (one of: {', '.join(sorted(VERIFIABLE_COMMITMENT_KEYS))}),
        commitment_threshold (in that parameter's units), commitment_direction ("at_least" or "at_most") and commitment_due_month
        (between {macro.month_tick + 2} and {macro.month_tick + 18}).
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=DialogueTurnOutput,
            system_instruction=f"Roleplay as {stakeholder.name}, {stakeholder.role}. Uphold your faction interests and memory.",
            fallback_fn=deterministic_fallback,
        )

    @staticmethod
    def evaluate_public_hypocrisy(
        public_statement: str,
        recent_private_commitments: List[str],
        macro: MacroState,
    ) -> HypocrisyCheckOutput:
        """
        Agent_Hypocrisy_Inquisitor: Evaluates public press/parliamentary rhetoric
        against private commitments made behind closed doors.
        """
        def deterministic_fallback() -> HypocrisyCheckOutput:
            pub_lower = public_statement.lower()
            for comm in recent_private_commitments:
                comm_lower = comm.lower()
                # Check for welfare promise vs fiscal consolidation public rhetoric
                if "protect" in comm_lower and ("cut" in pub_lower or "austerity" in pub_lower or "curb" in pub_lower):
                    return HypocrisyCheckOutput(
                        has_hypocrisy=True,
                        contradiction_summary=f"Publicly signaling austerity while privately promising: {comm}",
                        leak_headline="Investigative leak reveals contradictory pledges on public expenditure",
                        leak_body="Documents show private assurances to protect spending lines despite public commitments to European fiscal consolidation.",
                        credibility_penalty=0.06,
                    )
            return HypocrisyCheckOutput(has_hypocrisy=False)

        prompt = f"""
        Check for hypocrisy and contradictions:
        Public Statement by Prime Minister:
        "{public_statement}"

        Recent Private Commitments to Stakeholders:
        {chr(10).join(recent_private_commitments) if recent_private_commitments else "None."}
        """

        return CLIENT.generate_structured(
            prompt=prompt,
            response_model=HypocrisyCheckOutput,
            system_instruction="You are Agent_Hypocrisy_Inquisitor. Expose contradictions between public rhetoric and backroom commitments.",
            fallback_fn=deterministic_fallback,
        )
