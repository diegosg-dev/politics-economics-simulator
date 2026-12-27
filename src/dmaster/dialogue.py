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
import re
from typing import List, Optional
from pydantic import BaseModel, Field

from src.dmaster.llm_client import CLIENT
from src.i18n import ByCountry, inner, is_french, language_note, tr
from src.dmaster.memory import EpisodicMemoryNode, MemoryRetriever
from src.hard_layer.state import MacroState
from src.soft_layer.state import PoliticalState, StakeholderState


# Offline positions are keyed to the cast, independent of the current country.
def _french_positions():
    from src.french.politics import POSITIONS as french
    return french


SPANISH_POSITIONS = {
    "chief_staff": "Let me bring the ministers together before we announce anything. I want one timetable everyone can defend.",
    "economy_minister": "Show me which revenue will cover the second year of spending, not just the first.",
    "labour_minister": "Can you protect pension indexation and keep employers from replacing permanent jobs with temporary ones?",
    "welfare_minister": "A flat budget buys fewer appointments every year. Protect the purchasing power of schools and clinics.",
    "interior_minister": "Who will administer the new rules? My regional offices need staff and a clear legal mandate.",
    "technocrat_baron": "Give me a costed plan before committee. I won’t ask my colleagues to sign a blank cheque.",
    "oldguard_baron": "Our mayors promised stable pensions and lower payroll costs. Give them something to take home.",
    "regional_baron": "The Basque treasury collects its own taxes. Let our officials check the cost before you ask for our votes.",
    "horizon_whip": "The last time Madrid promised a better Rodalies service, commuters got a new timetable and the same delays. Who runs it this time?",
    "catalan_whip": "Horitzó speaks for its own deputies. I need a separate timetable agreed with the Generalitat.",
    "basque_left_whip": "The mayors I spoke to in Navarra need homes they can rent to families. Give councils a say in how the money is spent.",
    "galicia_whip": "Your cost estimates assume a bus every ten minutes. Come to inland Galicia and try getting to a clinic without a car.",
    "islands_whip": "Our hospitals ship supplies by sea. Show me where your figures account for the crossing.",
    "national_whip": "We put you in office. We didn’t sign a blank cheque for separate deals with every regional government.",
    "south_whip": "The harvest ends in a few weeks. What happens to families between contracts in Jaén?",
    "levant_whip": "The councils along the coast need a water plan before they can issue more building permits.",
    "navarre_whip": "One seat still carries a vote. Let Pamplona review the wording on tax powers.",
    "common_whip": "Write collective bargaining into the bill. A press conference with employers won’t convince our caucus.",
    "neighbours_whip": "A tenant facing eviction on Friday cannot wait for next year’s construction programme.",
    "industrial_unions": "I need a wage floor that keeps pace with prices and a path to permanent contracts.",
    "service_unions": "What good is a new job if the rent takes half the pay? Start with young workers.",
    "employers": "Give firms a full hiring cycle to plan for changes in labour costs.",
    "infra_ceo": "Publish a schedule for tenders and permits. Otherwise my crews and suppliers will move on.",
    "retail_ceo": "Our shops depend on household spending. I want to see the effect on prices before you add a levy.",
    "bank_chair": "If bond prices fall, lending gets harder. Tell me how the treasury plans to refinance.",
    "tech_ceo": "We can open a research centre here if we can recruit specialists and count on stable research credits.",
    "brussels": "Send me a credible deficit path and dates for the reforms. I can argue for flexibility on timing.",
    "central_banker": "My responsibility is price stability. I can discuss the outlook, but I won’t bargain over interest rates.",
    "us_envoy": "Our delegation wants separate talks on digital taxes and defence procurement.",
    "core_envoy": "Our manufacturers need reliable parts deliveries. Can your transport plans protect that route?",
    "china_envoy": "We’re interested in port investment. What access will operators have once construction ends?",
    "south_envoy": "We can discuss seasonal migration if agricultural exporters get a fair hearing too.",
    "court_president": "I cannot advise you on a pending case. An emergency decree must explain why ordinary legislation cannot wait.",
    "pensioners": "Medicine and groceries cost more every year. Will pensions keep up with prices?",
    "housing_movement": "My members need long leases they can afford. How many homes will actually return to the rental market?",
    "opposition_leader": "Our deputies can give you a way around Raíz Nacional. Let the unions see the draft before committee.",
}

POSITIONS = ByCountry(SPANISH_POSITIONS, _french_positions)


# What the offline cast listens for when the game is played in French.
_FRENCH_WORDS = {
    "threaten": ("menac",), "comply": ("obéi", "obtempér"), "or else": ("sinon", "ou alors"), "pressure you": ("sous pression", "vous forcer"),
    "promise": ("promis", "promesse", "promett"), "commitment": ("engagement",),
    "deal": ("marché",), "agreement": ("accord",), "negotiate": ("négoci", "negoci"), "support": ("soutien", "souten", "appui", "compter sur"),
    "vote": ("vote", "voix", "voter"), "transfer": ("dotation", "transfert"), "regional": ("région", "collectivité", "corse"),
    "infrastructure": ("infrastructure", "travaux"), "funding": ("financement", "moyens"),
    "wage": ("salaire", "smic"), "worker": ("travailleur", "salarié", "ouvrier"), "pact": ("pacte",),
}
_FRENCH_OFFER = re.compile(
    r"\b(?:je|nous|on|le gouvernement) (?:(?:vous )?(?:promets|promettons|garantis|garantissons|garantit)|m'engage|nous engageons|"
    r"(?:vais|allons|va) (?:protéger|maintenir|garantir|augmenter|financer|fournir)|"
    r"(?:protég|maintiend|garanti|augmente|finance|fourni)\w*r(?:ai|ons|a)\b)|\b(?:je m'engage|nous nous engageons)\b")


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

        recent = "\n".join(f"{line.role}: {line.content}" for line in dialogue_history[-12:])
        promises = [entry for entry in stakeholder.memory if entry.kind == "PROMISE" and not entry.resolved]
        notes = "\n".join(entry.text for entry in stakeholder.memory[-6:])

        def deterministic_fallback() -> DialogueTurnOutput:
            lower = player_message.lower().replace("’", "'")
            sid = stakeholder.stakeholder_id
            # A little above what the regions receive at the start.
            floor = round(6.8 / 6.6 * macro.base.regional_bn, 1)

            def said(*words: str) -> bool:
                return any(w in lower for word in words for w in ((word,) if not is_french() else _FRENCH_WORDS[word]))

            bloc = politics.blocs.get(stakeholder.linked_bloc)
            issue = stakeholder.red_lines[0] if stakeholder.red_lines else tr("institutional stability")
            opening = POSITIONS.get(sid, tr("My first concern is {issue}.", issue=inner(issue)))
            if said("threaten", "comply", "or else", "pressure you"):
                return DialogueTurnOutput(
                    spoken_reply=tr("That sounds like a threat. I’ll defend our position on {issue} in public if necessary.", issue=inner(issue)),
                    trust_delta=-6, satisfaction_delta=-10, leak_triggered=stakeholder.leak_propensity > 0.12,
                )
            offer = re.search(
                r"\b(?:we|i) (?:will (?:protect|maintain|guarantee|increase|fund|provide)|"
                r"promise|pledge|guarantee)\b", lower,
            ) and "?" not in lower and " not " not in lower
            if is_french():
                offer = _FRENCH_OFFER.search(lower) and "?" not in lower and " pas " not in lower
            if not offer and said("promise", "commitment"):
                if promises:
                    first = promises[0]
                    return DialogueTurnOutput(spoken_reply=tr("You gave me your word. {value} I expect that by month {due_month}.", value=first.text, due_month=first.due_month))
                return DialogueTurnOutput(spoken_reply=tr("We have no outstanding agreement. {opening}", opening=opening))
            if bloc and bloc.territory and said("deal", "agreement", "negotiate", "support", "vote"):
                bill = next((b for b in politics.bills if b.status == "IN_PARLIAMENT"), None)
                if bill and bloc.bloc_id in bill.territorial_pacts:
                    return DialogueTurnOutput(spoken_reply=tr("We already agreed on {title}. I expect you to follow through by month {vote_month}.", title=bill.title, vote_month=bill.vote_month))
                return DialogueTurnOutput(spoken_reply=tr("{opening} {demand}, and I’ll take it to our {seats} deputies.", opening=opening, demand=bloc.demand, seats=bloc.seats))
            if not offer and said("vote", "support"):
                if not bloc:
                    return DialogueTurnOutput(spoken_reply=tr("I don’t control any seats. {opening}", opening=opening))
                bill = next((bill for bill in politics.bills if bill.status == "IN_PARLIAMENT"), None)
                timing = tr(" Talk to us before the vote on {title} in month {vote_month}.", title=bill.title, vote_month=bill.vote_month) if bill else ""
                return DialogueTurnOutput(
                    spoken_reply=tr("{name} holds {seats} seats. {opening}{timing}", name=bloc.name, seats=bloc.seats, opening=opening, timing=timing), trust_delta=1,
                )
            if sid == "regional_baron" and said("transfer", "regional", "infrastructure", "funding"):
                if offer:
                    if any(m.verifiable_key == "spend_regional_transfers_bn" for m in promises):
                        return DialogueTurnOutput(spoken_reply=tr("We already agreed on transfers. I’ll wait for the budget figures."))
                    return DialogueTurnOutput(
                        spoken_reply=tr("I’ll take that to our delegation. We’ll check the transfer budget in six months."),
                        trust_delta=4, satisfaction_delta=6, bloc_support_delta=8,
                        extracted_commitment=tr("Maintain regional transfers of at least €{floor:.1f}bn per month.", floor=floor),
                        commitment_key="spend_regional_transfers_bn", commitment_threshold=floor,
                        commitment_due_month=macro.month_tick + 6,
                    )
                return DialogueTurnOutput(spoken_reply=tr("Can you guarantee €{floor:.1f}bn in monthly transfers within six months? Our councils need time to plan.", floor=floor))
            if sid == "economy_minister":
                opening = tr("The sovereign spread is {sovereign_spread_bps:.0f} basis points. {opening}", sovereign_spread_bps=macro.fiscal.sovereign_spread_bps, opening=opening)
            if sid in {"industrial_unions", "service_unions"} and said("wage", "worker", "pact"):
                return DialogueTurnOutput(spoken_reply=tr("Inflation is running at {headline_cpi_annual:.1%}. {opening}", headline_cpi_annual=macro.headline_cpi_annual, opening=opening),
                                          trust_delta=4, satisfaction_delta=5, bloc_support_delta=5)
            if dialogue_history and dialogue_history[-1].content == opening:
                detail = stakeholder.red_lines[-1] if stakeholder.red_lines else issue
                opening = tr("Then tell me what changes for {detail} in your next proposal. Who will be responsible?", detail=inner(detail))
            elif stakeholder.trust_score < 0:
                opening = tr("After our last disagreement, I need that in writing. {opening}", opening=opening)
            return DialogueTurnOutput(spoken_reply=opening, trust_delta=2, satisfaction_delta=2)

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
        {notes}
        Recent conversation:
        {recent}
        Only record commitments explicitly offered in the newest message. Questions are not commitments.

        The Prime Minister says to you:
        "{player_message}"

        Respond in character. Be firm on your red lines, acknowledge past promises or betrayals, and state what you demand or will concede.
        {language_note()}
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
                        contradiction_summary=tr("Publicly signaling austerity while privately promising: {comm}", comm=comm),
                        leak_headline=tr("Investigative leak reveals contradictory pledges on public expenditure"),
                        leak_body=tr("Documents show private assurances to protect spending lines despite public commitments to European fiscal consolidation."),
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
