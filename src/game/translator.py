"""Turn what the player says into changes the country can feel.

Two readers share one gate. A connected AI model reads the text with judgement;
the built-in reader uses rules and works offline. Both may only name instruments
and amounts, and ``_resolve`` applies the same limits to either. Whatever could
not be translated is reported back in plain words instead of being replaced by
some other policy.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
import re
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from src.i18n import ByCountry, country, is_french, is_president, language_note, tr
from src.dmaster.llm_client import CLIENT, LLMClient
from src.hard_layer import MacroState
from src.hard_layer.state import BUDGET_SPENDING_KEYS
from src.soft_layer.state import PoliticalState

from .instruments import GOALS, INSTRUMENTS, OUTSIDE_POWER, PATTERNS, Effect, Instrument, describe_reach, reform_effects

MAX_TEXT = 1200
MAX_CHANGES = 5

# Where each party stands on the same left-right scale as Instrument.lean.
PARTY_POSITION = {
    "neighbours": -1.0, "common": -0.9, "basque_left": -0.8, "levant": -0.6, "social": -0.5,
    "south": -0.5, "galicia": -0.5, "horizon": -0.45, "islands": 0.05, "basque": 0.3,
    "catalan": 0.35, "navarre": 0.4, "government_core": 0.45, "national": 0.85,
}
ENGLISH_GROUPS = {1: "Children", 2: "Young people", 3: "Working families", 4: "Professionals", 5: "Business owners", 6: "Pensioners"}


def _french_groups() -> Dict[int, str]:
    from src.french.texts import GROUPS as french
    return french


GROUPS = ByCountry(ENGLISH_GROUPS, _french_groups)


@dataclass
class Change:
    """One instrument moved by a known amount."""

    key: str
    label: str
    increase: bool
    size: float                    # 1.0 is a typical dose
    delta: float = 0.0             # In the unit shown to the player
    before: float = 0.0
    after: float = 0.0
    text: str = ""
    note: str = ""

    @property
    def instrument(self) -> Instrument:
        return INSTRUMENTS[self.key]


@dataclass
class Draft:
    """A decision that has been understood but not yet taken."""

    text: str
    title: str
    summary: str
    changes: List[Change] = field(default_factory=list)
    effects: List[Tuple[str, str, str, str]] = field(default_factory=list)  # instrument, target, tier, lag
    lever_deltas: Dict[str, float] = field(default_factory=dict)  # Native units
    not_understood: List[str] = field(default_factory=list)
    suggestions: List[str] = field(default_factory=list)
    outside_power: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    voices: List[dict] = field(default_factory=list)
    alignment: Dict[str, float] = field(default_factory=dict)
    mood: Dict[int, float] = field(default_factory=dict)
    yearly_cost_bn: float = 0.0
    controversy: float = 0.4
    urgent: bool = False
    symbolic: bool = False
    reader: str = "rules"          # "model" when a connected AI read the text

    @property
    def usable(self) -> bool:
        return bool(self.changes) or self.symbolic


class ModelChange(BaseModel):
    instrument: str
    direction: Literal["increase", "decrease"]
    amount: Optional[float] = Field(None, description="Size of the change, in the unit of the instrument. Omit if the text gives no figure.")
    target: Optional[float] = Field(None, description="New level, if the text says 'to' a level.")
    percent: Optional[float] = Field(None, description="Relative change in percent, if the text says so.")
    size: Literal["small", "normal", "large"] = "normal"


class ModelVoice(BaseModel):
    stakeholder_id: str
    supports: bool
    quote: str = Field(max_length=260)


class ModelReading(BaseModel):
    title: str = Field(max_length=90)
    summary: str = Field(max_length=420)
    changes: List[ModelChange] = Field(default_factory=list)
    not_modelled: List[str] = Field(default_factory=list, description="Parts of the text that no instrument can carry out.")
    outside_power: Optional[str] = Field(None, max_length=300)
    urgent: bool = False
    symbolic: bool = Field(False, description="True for a purely political or symbolic act with no instrument.")
    lean: float = Field(0.0, description="-1 left to 1 right. Used only for symbolic acts.")
    popularity: float = Field(0.0, description="-1 to 1. Used only for symbolic acts.")
    voices: List[ModelVoice] = Field(default_factory=list)
    risk: Optional[str] = Field(None, max_length=220)


def translate(text: str, macro: MacroState, politics: PoliticalState, client: LLMClient = CLIENT) -> Draft:
    text = re.sub(r"\s+", " ", text).strip()[:MAX_TEXT]
    if len(text) < 4:
        raise ValueError(tr("Describe what you want to do."))
    if client.is_live:
        reading = client.generate_structured(
            prompt=_prompt(text, macro, politics),
            response_model=_Outcome,
            system_instruction=_INSTRUCTION,
            fallback_fn=lambda: _Outcome(reading=None),
            timeout=30.0,
        ).reading
        if reading is not None:
            draft = _from_model(text, reading, macro, politics)
            if draft is not None:
                return draft
    draft = _from_rules(text, macro, politics)
    if is_president() and not draft.usable:
        draft.outside_power += [reply for pattern, reply in _own_powers() if pattern.search(text.lower())]
    return draft


class _Outcome(BaseModel):
    reading: Optional[ModelReading]


_INSTRUCTION = """You are the head of the legislative drafting office of the Prime Minister.
Translate the Prime Minister's words into the instruments listed. Rules:
- Use only the listed instrument keys. Choose the instruments that really carry out the intention, including indirect wording ("make rents bearable", "stop our kids leaving").
- Keep the direction the Prime Minister asked for. If the text gives a figure, use it in the unit of the instrument. If not, leave amount, target and percent empty and pick a size.
- Never add a measure the Prime Minister did not ask for. If part of the text has no instrument, list it in not_modelled in plain words.
- If the Constitution, the EU or the ECB decides the matter, explain that in outside_power, in one or two sentences, and suggest what the country can do.
- A speech, apology, appointment or gesture with no instrument is symbolic.
- voices: two or three people from the cast, with opposing views, each with one vivid and specific sentence in character. Refer to concrete places and people, not to abstractions.
- risk: one hidden drawback worth worrying about, without numbers.
- Write title and summary in the language of the Prime Minister. The title is short and factual, like a law. Do not predict economic results."""


def _prompt(text: str, macro: MacroState, politics: PoliticalState) -> str:
    rows = []
    for row in describe_reach():
        item = INSTRUMENTS[row["key"]]
        if item.is_reform:
            rows.append(f"{item.key}: {item.up_name} (increase) / {item.down_name} (decrease); reform, no amount")
        else:
            unit = {"percent": "percentage points", "eur_month": "euros a month", "bn_year": "billion euros a year",
                    "years": "years", "months": "months of pay", "switch": "on/off"}[item.unit]
            rows.append(f"{item.key}: {item.label}, now {item.current(macro):.1f}, unit {unit}, usual change {item.normal}")
    cast = ", ".join(f"{a.stakeholder_id} ({a.name}, {a.role})" for a in politics.stakeholders.values())
    return (
        "INSTRUMENTS\n" + "\n".join(rows)
        + f"\n\nCAST\n{cast}\n\nSITUATION\n{situation(macro, politics)}"
        + f"\n\nTHE PRIME MINISTER SAYS\n{json.dumps(text, ensure_ascii=False)}"
        + "\n\nAnswer with {\"reading\": {...}}. " + language_note()
    )


def situation(macro: MacroState, politics: PoliticalState) -> str:
    """The country in one paragraph, for prompts."""
    return (
        f"Month {macro.month_tick} of {politics.election_month}. Unemployment {100 * macro.unemployment_rate:.1f}% "
        f"(youth {100 * macro.youth_unemployment_rate:.0f}%), inflation {100 * macro.headline_cpi_annual:.1f}%, "
        f"growth {100 * macro.real_gdp_growth_annual:.1f}%, rents {macro.market_rent_index - 100:+.0f}% since taking office, "
        f"deficit {100 * macro.annualized_deficit_to_gdp:.1f}% of GDP, bond spread {macro.fiscal.sovereign_spread_bps:.0f} points. "
        f"Approval {politics.government_approval:.0f}%, political capital {politics.political_capital:.0f} of 100. "
        f"The government holds {politics.blocs['government_core'].seats} of {country().seats} seats."
    )


# --------------------------------------------------------------------- rules

_UP = (r"rais|increas|boost|expand|grow|more|hire|hiring|build|launch|creat|introduc|open|start|invest|spend|fund|"
       r"double|triple|protect|support|strengthen|improv|add|extend|higher|giv|grant|pay|subsid|limit|cap|freez|control|ban(?!k)|"
       r"crack|fight|tackl|enforc|back|keep|speed|accelerat|fast|approv|negotiat|agree|pass|regulari|legali|simplif|digiti|make|"
       r"help|step up|restrict|shorten|tighten|stop|reactivat|"
       r"sub(?:e|ir|imos)|aument|increment|ampli|cre(?:a|ar)|construi|invert|gast|financi|dobl|dupli|prote[gj]|apoy|refor[cz]|"
       r"mejor|contrat|introdu|lanz|abr(?:e|ir)|limit|top(?:a|ar|e)|congel|prohib|control|luch|aprob|reduc(?:e|ir) la jornada")
_DOWN = (r"cut|lower|reduc|decreas|less|slash|abolish|eliminat|scrap|remov|repeal|trim|shrink|drop|halv|end|lift|"
         r"withdraw|cancel|weaken|loosen|relax|clos|fewer|defund|get rid|undo\b|deregulat|liberali|free up|slow|"
         r"baj|recort|dismin|elimin|suprim|quit|derog|reduc|rebaj|menos|cerr|retir")
_DIRECTION = re.compile(rf"\b(?:(?P<up>{_UP})|(?P<down>{_DOWN}))\w*")
# For these the natural verb runs against the number: "cut red tape" is the reform itself.
_REFORM_DOWN = re.compile(r"\b(?:repeal|end|lift|scrap|abolish|remov|withdraw|cancel|weaken|loosen|relax|undo\b|undoing|"
                          r"deregulat|liberali|slow|clos|derog|elimin|suprim|quit|cerr|free up|drop|stop limiting)\w*")
_REFORM_CUT = re.compile(r"\b(?:cut|reduc|lower|slash|fewer|less|recort|menos|halv|dismin|baj)\w*")
_CUT_MEANS_DO = {"red_tape", "labour_inspection", "anti_corruption", "fiscal_rule", "working_week", "temporary_contracts",
                 "rent_cap", "tourist_lets", "price_controls", "planning"}
# Falling "waiting lists" need more spending, not less.
_PROBLEM = re.compile(r"waiting lists?|class sizes?|bills?\b|(?:energy|electricity|fuel) (?:prices?|costs?)|price of (?:electricity|energy|fuel)|"
                      r"unemployment|listas? de espera|factura de la luz|precio de la luz|paro juvenil")
_FORBID = re.compile(r"^(?:ban|stop|freez|limit|cap|control|congel|prohib|top)")
_SMALL = re.compile(r"\b(?:slight|modest|small|gradual|a (?:little|bit)|bit|somewhat|leve|ligera|poco|gradual)\w*")
_LARGE = re.compile(r"\b(?:massive|huge|big|bold|sharp|drastic|radical|major|large|dramatic|significant|ambitious|deep|"
                    r"masiv|enorme|gran|fuerte|dr[aá]stic|radical|ambicios)\w*")
_SPLIT = re.compile(r"[;!?\n]+|\.(?!\d)|,\s*(?!\d)|\s+(?:and|but|then|while|also|plus|y|pero|adem[aá]s|mientras)\s+")
_URGENT = re.compile(r"\burgent|emergency|crisis|immediately|right now|urgente|emergencia|inmediat")
NUMBER = r"(?P<number>\d[\d.,]*\d|\d)"
_AMOUNT = re.compile(
    rf"(?P<rel>\b(?:to|at|until|reach|up to|down to|hasta|al|a|en)\s+)?(?:(?P<by>\b(?:by|of|un|en|with|con)\s+))?(?P<euro>[€$]\s*)?{NUMBER}\s*"
    r"(?P<unit>bn|billion|b\b|mil millones|millardos|m\b|million|millones|k\b|%|percent|per ?cent|por ciento|percentage points?|points?|pp\b|puntos?|euros?|€|years?|a[nñ]os?|months?|meses|days?|d[ií]as)?",
)
_WORD_NUMBERS = {
    "half a point": "0.5 points", "a point": "1 points", "un punto": "1 puntos", "half a percent": "0.5%", "medio punto": "0.5 puntos", "one": "1", "two": "2", "three": "3",
    "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "twenty": "20",
    "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "diez": "10", "veinte": "20",
}
# Reasons and descriptions around a request are not requests themselves.
_CONTEXT = re.compile(r"(?:because|so|since|as|if|when|while|which|who|that|this|these|it|they|there|we (?:are|have)|i (?:am|think|believe)|"
                      r"our|people|please|for|with|without|porque|para|ya que|si|cuando|que|es|son|hay|la gente|estamos|por favor)\b")
_KEEP_AS_WORDS = re.compile(r"four[- ]day|(?:semana (?:de )?)cuatro d[ií]as|one[- ]stop")


@dataclass(frozen=True)
class Grammar:
    """The words that carry direction, size and amount in one language."""

    direction: re.Pattern
    reform_down: re.Pattern
    reform_cut: re.Pattern
    problem: re.Pattern
    not_problem: re.Pattern      # "Unemployment benefit" is not the problem of unemployment
    forbid: re.Pattern
    small: re.Pattern
    large: re.Pattern
    split: re.Pattern
    urgent: re.Pattern
    amount: re.Pattern
    targets: frozenset           # Words before a figure that make it a level and not a change
    units: Dict[str, str]        # Spelled unit to the name used by ``_wanted``
    word_numbers: Dict[str, str]
    context: re.Pattern
    keep_as_words: re.Pattern
    double: re.Pattern
    triple: re.Pattern
    half: re.Pattern
    abolish: re.Pattern
    untaxed: re.Pattern
    of_gdp: re.Pattern
    more_without_verb: re.Pattern
    tax_noun: re.Pattern
    inspections: re.Pattern
    against: Dict[str, re.Pattern]  # Wordings that turn one reform around


_FIXED_UNITS = {
    "billion": "bn", "b": "bn", "mil millones": "bn", "millardos": "bn", "m": "million", "millones": "million",
    "percent": "%", "per cent": "%", "por ciento": "%", "euros": "€", "euro": "€",
    "percentage point": "points", "percentage points": "points", "point": "points", "pp": "points", "punto": "points", "puntos": "points",
    "year": "years", "año": "years", "años": "years", "ano": "years", "anos": "years",
    "month": "months", "mes": "months", "meses": "months", "day": "days", "dia": "days", "dias": "days", "día": "days", "días": "days",
}

ENGLISH = Grammar(
    direction=_DIRECTION, reform_down=_REFORM_DOWN, reform_cut=_REFORM_CUT, problem=_PROBLEM, not_problem=re.compile("benefit"),
    forbid=_FORBID, small=_SMALL, large=_LARGE, split=_SPLIT, urgent=_URGENT, amount=_AMOUNT,
    targets=frozenset({"to", "at", "until", "reach", "up to", "down to", "hasta", "al", "a"}),
    units=_FIXED_UNITS, word_numbers=_WORD_NUMBERS, context=_CONTEXT, keep_as_words=_KEEP_AS_WORDS,
    double=re.compile(r"\b(?:doubl|dobl|dupli)\w*"), triple=re.compile(r"\b(?:tripl)\w*"),
    half=re.compile(r"^(?!.*half a).*\b(?:halv|half|la mitad)\w*"),
    abolish=re.compile(r"\b(?:abolish|eliminat|scrap|remov|suprim|elimin|get rid|repeal|quit)\w*"),
    untaxed=re.compile(r"\bno (?:more )?tax|tax[- ]free|exempt|sin (?:iva|impuestos)"),
    of_gdp=re.compile(r"[\d.,]+\s*% (?:of|del) (?:gdp|pib)"),
    more_without_verb=re.compile(r"plan|programme|program|free|new|universal|gratis|nuev|\d"),
    tax_noun=re.compile(r"tax "), inspections=re.compile("inspec"),
    against={
        "planning": re.compile(r"tighten|restrict|limit|ban|endurec"),
        "working_week": re.compile(r"longer|lengthen|more hours|extend|40[- ]hour"),
        "migration": re.compile(r"restrict|limit|stop|ban|cap|control|tighten|deport|close|fewer|limitar|frenar"),
        "renewables": re.compile(r"\b(?:ban|limit|stop|freeze)\w*"),
        "temporary_contracts": re.compile(r"allow|easier|flexib|facilit"),
        "fiscal_rule": re.compile(r"relax|loosen|suspend|break"),
    },
)


def _grammar() -> Grammar:
    if is_french():
        from src.french.reader import FRENCH
        return FRENCH
    return ENGLISH

def _number(raw: str) -> float:
    """Read 1,300 and 1.300 as thousands, 2.5 and 2,5 as decimals."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        return float(re.sub(r"[.,]", "", raw))
    if "," in raw and "." in raw:
        decimal = max(raw.rfind(","), raw.rfind("."))
        return float(re.sub(r"[.,]", "", raw[:decimal]) + "." + raw[decimal + 1:])
    return float(raw.replace(",", "."))


def _normalise(text: str) -> str:
    lower = text.lower().replace("’", "'")
    grammar = _grammar()
    if is_french():
        lower = re.sub(r"(?<=\d)[\s\u00a0\u202f](?=\d{3}(?!\d))", "", lower)  # 50 000 is one number
    if not grammar.keep_as_words.search(lower):
        for word, digits in grammar.word_numbers.items():
            lower = re.sub(rf"\b{word}\b", digits, lower)
    return lower


def _find_instruments(clause: str) -> List[Tuple[int, int, str]]:
    """Longest wording wins, so "VAT on bread" is not also "VAT"."""
    hits = [
        (m.start(), m.end(), key)
        for key, pattern in PATTERNS.items() for m in pattern.finditer(clause) if m.end() > m.start()
    ]
    hits.sort(key=lambda h: (h[0] - h[1], h[0]))
    chosen: List[Tuple[int, int, str]] = []
    for start, end, key in hits:
        if all(end <= s or start >= e for s, e, _ in chosen) and key not in {k for _, _, k in chosen}:
            chosen.append((start, end, key))
    chosen.sort()
    # "Tax the rich to fund hospitals" is two measures. "Hire doctors for clinics" is one.
    return chosen


def _wanted(item: Instrument, clause: str, macro: MacroState, increase: bool) -> Tuple[Optional[float], bool, str]:
    """Return (signed change in shown units, was a figure given, note)."""
    current, grammar = item.current(macro), _grammar()
    if grammar.double.search(clause):
        return current, True, ""
    if grammar.triple.search(clause):
        return 2 * current, True, ""
    if grammar.half.search(clause):
        return -0.5 * current, True, ""
    if not increase and item.unit in {"percent", "bn_year"} and grammar.abolish.search(clause):
        return -current, True, ""
    if item.unit == "percent" and grammar.untaxed.search(clause):
        return -current, True, ""
    clause = grammar.of_gdp.sub("", clause)
    for match in grammar.amount.finditer(clause):
        value, unit = _number(match["number"]), (match["unit"] or "").strip()
        unit = grammar.units.get(unit, unit)
        euro = bool(match["euro"]) or unit == "€"
        target = (match["rel"] or "").strip() in grammar.targets
        percent = unit == "%"
        if item.unit == "percent":
            if euro or unit in {"bn", "years", "months", "days"}:
                continue
            if target:
                return value - current, True, ""
            if percent or unit in {"", "points"}:
                return math.copysign(value, 1 if increase else -1), True, ""
        elif item.unit == "eur_month":
            if percent:
                return math.copysign(current * value / 100, 1 if increase else -1), True, ""
            if unit == "k":
                value *= 1000
            elif unit and not euro:
                continue
            if target or value > 0.6 * current:
                return value - current, True, ""
            return math.copysign(value, 1 if increase else -1), True, ""
        elif item.unit == "bn_year":
            if percent:
                return math.copysign(current * value / 100, 1 if increase else -1), True, ""
            billions = value if unit == "bn" else value / 1000 if unit == "million" else None
            if billions is None:
                continue
            if target and billions > 0.5 * current:
                return billions - current, True, ""
            return math.copysign(billions, 1 if increase else -1), True, ""
        elif item.unit == "years" and unit in {"", "years"}:
            return (value - current if value > 50 else math.copysign(value, 1 if increase else -1)), True, ""
        elif item.unit == "months" and unit in {"", "months"}:
            return (value - current if target else math.copysign(value, 1 if increase else -1)), True, ""
    return None, False, ""


def _outside_power() -> List[Tuple[Any, str]]:
    """What this player cannot decide. A President can dissolve and call a referendum, so those words are not refused."""
    if not is_president():
        return list(OUTSIDE_POWER)
    own = {pattern for pattern, _ in _own_powers()}
    return [row for row in OUTSIDE_POWER if row[0] not in own]


def _own_powers():
    from src.french.instruments import PRESIDENT_ALREADY_CAN
    return PRESIDENT_ALREADY_CAN


def _from_rules(text: str, macro: MacroState, politics: PoliticalState) -> Draft:
    lower, grammar = _normalise(text), _grammar()
    changes: Dict[str, Change] = {}
    missed: List[str] = []
    powers = _outside_power()
    outside = [reply for pattern, reply in powers if pattern.search(lower)]
    previous: Optional[bool] = None
    unpriced: List[Tuple[str, bool, float]] = []  # "Cut VAT and corporate tax by 2 points": VAT waits for the figure
    for clause in (part.strip() for part in grammar.split.split(lower) if part and part.strip()):
        if any(pattern.search(clause) for pattern, _ in powers):
            continue
        hits = _find_instruments(clause)
        verbs = list(grammar.direction.finditer(clause))
        if not hits:
            words = re.findall(r"[^\W\d_]{3,}", clause)
            if len(words) >= 2 and not grammar.context.match(clause):
                missed.append(clause)
            continue
        cursor = 0
        for index, (start, end, key) in enumerate(hits):
            item = INSTRUMENTS[key]
            limit = hits[index + 1][0] if index + 1 < len(hits) else len(clause)
            # The part of the clause that belongs to this instrument.
            local = clause[cursor:limit] if len(hits) > 1 else clause
            cursor = end
            inner = [v for v in verbs if v.start() < start and v.start() >= (hits[index - 1][1] if index else 0)] or [
                v for v in verbs if end <= v.start() < limit] or [
                v for v in verbs if start <= v.start() < end and not grammar.problem.search(clause[start:end])]
            if item.is_reform:
                increase = not grammar.reform_down.search(local) and not (grammar.reform_cut.search(local) and key not in _CUT_MEANS_DO)
                if key == "tax_fraud":  # "End tax evasion" fights it. "End tax inspections" does not.
                    inspections = grammar.inspections.search(clause[start:end])
                    increase = not (inspections and (grammar.reform_down.search(local) or grammar.reform_cut.search(local)))
                if key in grammar.against and grammar.against[key].search(local):
                    increase = False
            elif inner:
                verb = inner[-1]
                if grammar.forbid.match(verb.group()):
                    # "Ban private schools" is not a request to spend less on schools.
                    missed.append(clause)
                    continue
                increase = bool(verb["up"])
                if grammar.problem.search(clause[start:end]) and not grammar.not_problem.search(verb.group() + " " + clause[start:end]):
                    increase = not increase
            elif previous is not None:
                increase = previous
            elif index and not inner:
                continue  # A second noun without its own verb only gives context.
            else:
                # "A 10 billion plan for hospitals" or "free nurseries" means more.
                if not grammar.tax_noun.match(clause[start:end]) and not grammar.more_without_verb.search(local):
                    missed.append(clause)
                    continue
                increase = True
            previous = increase if not item.is_reform else previous
            amount, given, _ = _wanted(item, local, macro, increase) if not item.is_reform else (None, False, "")
            size = 0.5 if grammar.small.search(local) else 2.0 if grammar.large.search(local) else 1.0
            if not item.is_reform and not inner and given and amount is not None:
                for other, up, dose in unpriced:
                    if INSTRUMENTS[other].unit == item.unit and other in changes:
                        shared = _wanted(INSTRUMENTS[other], local, macro, up)[0]
                        changes[other] = _resolve(INSTRUMENTS[other], shared, up, dose, True, macro)
            if given:
                unpriced = []
            elif not item.is_reform:
                unpriced.append((key, increase, size))
            if amount is not None and abs(amount) < 1e-9:
                missed.append(tr("{label} is already at that level", label=item.label))
                continue
            if key not in changes and len(changes) < MAX_CHANGES:
                changes[key] = _resolve(item, amount, increase, size, given, macro)
                if item.is_reform and key != "working_week" and re.search(r"\d", re.sub(r"\b(?:19|20)\d\d\b", "", local)):
                    changes[key].note = (changes[key].note + tr(" This is one fixed programme, so your figure was not used.")).strip()
    changes = {key: change for key, change in changes.items() if change.size > 0}
    draft = Draft(text=text, title="", summary="", changes=list(changes.values()), urgent=bool(grammar.urgent.search(lower)))
    draft.not_understood = missed[:4]
    draft.outside_power = outside[:2]
    if not draft.changes and not outside:
        goal = next((g for g in GOALS if g[0].search(lower)), None)
        if goal:
            draft.not_understood = []
            draft.summary = tr("That is a goal, not yet a measure. Here are some ways to work on {goal}.", goal=goal[1])
            draft.suggestions = list(goal[2])
        elif not draft.not_understood:
            draft.not_understood = [text[:200]]
    return _complete(draft, macro, politics)


# --------------------------------------------------------------------- model

def _from_model(text: str, reading: ModelReading, macro: MacroState, politics: PoliticalState) -> Optional[Draft]:
    changes: Dict[str, Change] = {}
    for wish in reading.changes[:MAX_CHANGES]:
        item = INSTRUMENTS.get(wish.instrument)
        if item is None or item.key in changes:
            continue
        increase = wish.direction == "increase"
        current = item.current(macro)
        amount: Optional[float] = None
        if not item.is_reform:
            if wish.target is not None and math.isfinite(wish.target):
                amount = wish.target - current
            elif wish.percent is not None and math.isfinite(wish.percent) and item.unit != "percent":
                amount = math.copysign(current * abs(wish.percent) / 100, 1 if increase else -1)
            elif wish.amount is not None and math.isfinite(wish.amount):
                amount = math.copysign(abs(wish.amount), 1 if increase else -1)
        size = {"small": 0.5, "normal": 1.0, "large": 2.0}[wish.size]
        change = _resolve(item, amount, increase, size, amount is not None, macro)
        if change.size > 0:
            changes[item.key] = change
    symbolic = reading.symbolic and not changes
    if not changes and not symbolic and not reading.outside_power and not reading.not_modelled:
        return None  # An empty reading is no better than the built-in one.
    draft = Draft(
        text=text, title=reading.title.strip(), summary=reading.summary.strip(), changes=list(changes.values()),
        not_understood=[line.strip()[:200] for line in reading.not_modelled if line.strip()][:4],
        outside_power=[reading.outside_power.strip()] if reading.outside_power else [],
        urgent=reading.urgent, symbolic=symbolic, reader="model",
    )
    if symbolic:
        lean, liked = _unit(reading.lean), _unit(reading.popularity)
        draft.alignment = {b: _clip(9 * lean * pos + 4 * liked, -15, 15) for b, pos in PARTY_POSITION.items()}
        draft.mood = {group: 0.8 * liked for group in (2, 3, 4, 5, 6)}
        draft.controversy = _clip(0.2 + 0.4 * abs(lean), 0.1, 0.8)
    draft = _complete(draft, macro, politics)
    voices = [
        {"stakeholder_id": v.stakeholder_id, "supports": v.supports, "quote": v.quote.strip()}
        for v in reading.voices if v.stakeholder_id in politics.stakeholders and v.quote.strip()
    ][:3]
    if voices:
        draft.voices = voices
    if reading.risk and reading.risk.strip():
        draft.risks = [reading.risk.strip()] + [r for r in draft.risks][:1]
    return draft


# ------------------------------------------------------------------ the gate

def _unit(value: float) -> float:
    return _clip(value, -1.0, 1.0) if math.isfinite(value) else 0.0


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _resolve(item: Instrument, amount: Optional[float], increase: bool, size: float, given: bool,
             macro: MacroState) -> Change:
    """Fit any request inside the limits of its instrument and say what was adjusted."""
    if item.is_reform:
        text = (item.up_name if increase else item.down_name) or item.label
        scale = {0.5: tr("A limited version."), 2.0: tr("A far-reaching version.")}.get(size, "")
        return Change(item.key, item.label, increase, size, text=text, note=scale)
    current = item.current(macro)
    if item.unit == "switch":
        after = 1.0 if increase else 0.0
        if after == current:
            return Change(item.key, item.label, increase, 0.0)
        return Change(item.key, item.label, increase, 1.0, after - current, current, after,
                      text=item.up_name if increase else item.down_name)
    wanted = amount if amount is not None else math.copysign(item.normal * size, 1 if increase else -1)
    allowed = _clip(wanted, -item.largest, item.largest)
    after = _clip(current + allowed, min(item.low, current), max(item.high, current))
    delta = after - current
    if abs(delta) < 1e-6:
        return Change(item.key, item.label, increase, 0.0)
    note = ""
    if not given:
        note = tr("You gave no figure, so the ministry assumed {item}.", item=item.show_change(delta))
    elif abs(delta) < abs(wanted) - 0.005 * max(1.0, abs(wanted)):
        note = tr("You asked for {item}. {item2} is the most one measure can do.", item=item.show(current + wanted), item2=item.show(after))
    return Change(item.key, item.label, delta > 0, abs(delta) / item.normal, delta, current, after,
                  text=f"{item.label}: {item.show(current)} → {item.show(after)}", note=note)


def _complete(draft: Draft, macro: MacroState, politics: PoliticalState) -> Draft:
    """Work out effects, money, votes and reactions from the accepted changes."""
    deltas: Dict[str, float] = {}
    mood = dict(draft.mood)
    alignment = dict(draft.alignment)
    voices: List[Tuple[float, dict]] = []
    controversy: List[float] = []
    cost = 0.0
    for change in draft.changes:
        item, sign = change.instrument, 1 if change.increase else -1
        force = _clip(math.sqrt(change.size), 0.5, 1.5)
        if item.is_reform:
            draft.effects += [(item.key, t.value, tier.value, lag.value) for t, tier, lag in reform_effects(item, change.increase, change.size)]
            if item.cost_bn_year:
                bill = sign * item.cost_bn_year * _clip(change.size, 0.5, 2.0)
                deltas[item.cost_lever] = deltas.get(item.cost_lever, 0.0) + bill / 12.0
                cost += bill
        else:
            deltas[item.lever] = deltas.get(item.lever, 0.0) + change.delta * item.scale
            cost += _yearly_cost(item, change.delta, macro)
        for group, weight in item.mood.items():
            mood[group] = mood.get(group, 0.0) + sign * force * weight
        for bloc, position in PARTY_POSITION.items():
            regional = item.regional if politics.blocs[bloc].territory else -0.35 * max(0.0, item.regional - 0.8)
            points = 38 * item.lean * position + 6 * item.popularity + 7 * regional
            alignment[bloc] = alignment.get(bloc, 0.0) + sign * force * points
        for voice in item.voices:
            likes = voice.likes_increase * sign
            voices.append((abs(likes) * force, {
                "stakeholder_id": voice.stakeholder_id, "supports": likes > 0,
                "quote": voice.up if change.increase else voice.down,
            }))
        side = item.side_up if change.increase else item.side_down
        if side and change.size >= 0.6:
            draft.risks.append(side.hint)
        controversy.append(_clip(0.25 + 0.4 * abs(item.lean) * force, 0.2, 0.95))
    # The Prime Minister's own party follows, unless the measure is far from home.
    alignment["government_core"] = alignment.get("government_core", 0.0) * 0.6 + 6.0
    draft.alignment = {bloc: _clip(points, -32.0, 32.0) for bloc, points in alignment.items()}
    draft.mood = {group: _clip(1.6 * value, -5.0, 5.0) for group, value in mood.items()}
    draft.lever_deltas = {key: value for key, value in deltas.items() if abs(value) > 1e-9}
    draft.yearly_cost_bn = cost
    if controversy:
        draft.controversy = _clip(max(controversy) + 0.05 * (len(controversy) - 1), 0.2, 0.95)
    if cost > 6:
        draft.risks.append(tr("Markets will ask how it is paid for."))
    elif cost < -6:
        draft.risks.append(tr("Taking this much out of the economy at once may cost jobs."))
    draft.voices = _pick_voices(voices)
    if draft.changes and not draft.title:
        draft.title = _title(draft.changes)
    if draft.changes and not draft.summary:
        draft.summary = ". ".join(c.text for c in draft.changes) + "."
    if draft.symbolic and not draft.title:
        draft.title = draft.text[:80]
    return draft


def _pick_voices(voices: List[Tuple[float, dict]]) -> List[dict]:
    """Prefer strong feelings, always with both sides when there are two."""
    ranked = [v for _, v in sorted(voices, key=lambda pair: -pair[0])]
    seen, picked = set(), []
    for side in (True, False):
        first = next((v for v in ranked if v["supports"] is side), None)
        if first:
            picked.append(first)
            seen.add(first["stakeholder_id"])
    for voice in ranked:
        if len(picked) >= 3:
            break
        if voice["stakeholder_id"] not in seen:
            picked.append(voice)
            seen.add(voice["stakeholder_id"])
    return picked


def _title(changes: List[Change]) -> str:
    def name(change: Change) -> str:
        item = change.instrument
        if item.is_reform or item.unit == "switch":
            return change.text
        if item.unit == "bn_year" and change.increase:
            return tr("More for {noun}", noun=item.noun)
        return tr("Raise {noun}", noun=item.noun) if change.increase else tr("Cut {noun}", noun=item.noun)

    first = name(changes[0])
    if len(changes) == 1:
        return first
    second = name(changes[1])
    second = second if second.split()[0].isupper() else second[0].lower() + second[1:]
    return tr("{first} and {second}", first=first, second=second) if len(changes) == 2 else tr("{first}, {second} and more", first=first, second=second)


def _yearly_cost(item: Instrument, delta: float, macro: MacroState) -> float:
    """First-round cost to public finances in €bn a year, before the economy reacts."""
    f, native = macro.fiscal, delta * item.scale
    people = {cid: c.population_millions for cid, c in macro.cohorts.items()}
    collected = (0.88 + 0.15 * f.state_capacity_xi) * (1 - f.structural_collection_gap)
    if item.lever in BUDGET_SPENDING_KEYS:
        return delta
    if item.lever == "monthly_pension_per_retiree_k":
        return 12 * native * people[6]
    if item.lever == "monthly_unemp_benefit_k":
        return 12 * native * 0.65 * macro.unemployed_millions
    if item.lever == "retirement_age":
        return -0.045 * delta * 12 * f.ss_monthly_pensions_bn
    if item.lever.startswith("irpf:"):
        ids = [int(part) for part in item.lever[5:].split(",")]
        return -12 * native * collected * sum(macro.cohorts[i].gross_wage_income for i in ids)
    wages = f.ss_monthly_revenue_bn / max(0.01, 1.06 * f.payroll_tax_rate_ss)
    spending = {"vat_general": (1, 3, 4), "vat_reduced": (5, 6), "vat_super_reduced": (2,)}
    if item.lever in spending:
        base = sum(w * c.consumption for c in macro.cohorts.values() for j, w in c.basket_weights.items()
                   if int(j) in spending[item.lever])
        return -12 * native * base * collected * (1 - 0.65 * macro.shadow_economy_share_gdp)
    capitalists = macro.cohorts[5]
    bases = {
        "payroll_tax_rate_ss": 1.06 * wages,
        "corporate_tax_rate": collected * (0.65 * macro.corporate_operating_surplus_pool_bn
                                           + 0.5 * sum(c.gross_capital_rent_income for c in macro.cohorts.values())),
        "wealth_tax_rate": collected * (capitalists.gross_capital_rent_income + 0.0012 * capitalists.net_wealth_bn),
        "inheritance_tax_rate": f.regional_execution_multiplier * (macro.monthly_estate_financial_bn + macro.monthly_estate_housing_bn),
        "bank_windfall_tax_rate": 9.0 * macro.base.money,
    }
    return -12 * native * bases[item.lever] if item.lever in bases else 0.0


def draft_from_changes(title: str, wishes: List[Tuple[str, bool, Optional[float], float]],
                       macro: MacroState, politics: PoliticalState) -> Draft:
    """Build a decision from instruments chosen by the game itself, through the same gate."""
    changes = [
        _resolve(INSTRUMENTS[key], None if amount is None else (abs(amount) if up else -abs(amount)), up, size,
                 amount is not None, macro)
        for key, up, amount, size in wishes
    ]
    draft = Draft(text=title, title=title, summary="", changes=[c for c in changes if c.size > 0])
    for change in draft.changes:
        change.note = ""
    return _complete(draft, macro, politics)
