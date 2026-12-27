"""What a Prime Minister can actually change, in words people use.

Each instrument ties everyday language to one bounded change in the economy,
and records who wants it, who will fight it and what it may bring with it. The
translator (rules or AI) may only choose from this list, so no wording, however
inventive, can reach the simulation except through a limit set here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, Optional, Sequence, Tuple

from src.i18n import ByCountry, ListByCountry, number, tr
from src.hard_layer import ImpactTier as Tier, LagArchetype as Lag, MacroState, TargetVariable as TV
from src.hard_layer.levers import read_lever

# (target variable, strength at a normal dose, timing)
Effect = Tuple[TV, Tier, Lag]

YOUTH, WORKERS, SKILLED, OWNERS, RETIREES = 2, 3, 4, 5, 6


@dataclass(frozen=True)
class Voice:
    """A line someone says when the instrument goes up, and one when it goes down."""

    stakeholder_id: str
    likes_increase: float  # -1 to 1
    up: str
    down: str


@dataclass(frozen=True)
class SideEffect:
    """A consequence the ministry does not see in advance. ``hint`` is all the player gets."""

    hint: str
    effects: Tuple[Effect, ...]
    discovery: str
    delay: int = 4


@dataclass(frozen=True)
class Instrument:
    key: str
    label: str
    words: str                     # Regex alternatives, English and Spanish, lower case
    authority: str                 # executive, law or budget
    lever: str = ""                # Fiscal lever; empty for a reform
    unit: str = ""                 # percent, eur_month, bn_year, years, months, switch
    normal: float = 0.0            # A typical change, in the unit shown to the player
    largest: float = 0.0           # The most one decision may change it
    low: float = 0.0               # Limits, in the unit shown to the player
    high: float = 0.0
    up: Tuple[Effect, ...] = ()    # Extra effects through the bridge
    down: Tuple[Effect, ...] = ()
    cost_bn_year: float = 0.0      # What a normal dose of a reform costs
    cost_lever: str = "spend_public_admin_bn"
    lean: float = 0.0              # -1 left to 1 right, for an increase
    popularity: float = 0.0        # -1 to 1, for an increase
    regional: float = 0.0          # Appeal to territorial parties
    mood: Dict[int, float] = field(default_factory=dict)  # First reaction by group
    voices: Tuple[Voice, ...] = ()
    side_up: Optional[SideEffect] = None
    side_down: Optional[SideEffect] = None
    up_name: str = ""
    down_name: str = ""
    example: str = ""
    needs_existing: bool = False   # Can only be undone if this government did it
    said: str = ""                 # The label in the middle of a sentence, when it is not obvious

    @property
    def noun(self) -> str:
        """The label as it reads in the middle of a sentence."""
        return self.said or _NOUNS.get(self.key, self.label[0].lower() + self.label[1:])

    @property
    def is_reform(self) -> bool:
        return not self.lever

    @property
    def scale(self) -> float:
        """Native units per unit shown to the player."""
        return {"percent": 0.01, "eur_month": 0.001, "bn_year": 1.0 / 12.0}.get(self.unit, 1.0)

    def current(self, state: MacroState) -> float:
        return read_lever(state, self.lever) / self.scale if self.lever else 0.0

    def show(self, value: float) -> str:
        if self.unit == "percent":
            return tr("{value}%", value=_round(value))
        if self.unit == "eur_month":
            return tr("€{value:,.0f} a month", value=value)
        if self.unit == "bn_year":
            return tr("€{value:,.1f}bn a year", value=value)
        if self.unit == "years":
            return tr("{value} years", value=_round(value))
        if self.unit == "months":
            return tr("{value:.0f} months' pay", value=value)
        if self.unit == "switch":
            return tr("on") if value > 0.5 else tr("off")
        return number(value, ".2f")

    def show_change(self, delta: float) -> str:
        sign = "+" if delta > 0 else "−"
        size = abs(delta)
        if self.unit == "percent":
            return sign + tr("{size:.1f} points", size=size)
        if self.unit == "eur_month":
            return sign + tr("€{value:,.0f} a month", value=size)
        if self.unit == "bn_year":
            return sign + tr("€{value:,.1f}bn a year", value=size)
        return f"{sign}{self.show(size)}"


def _round(value: float) -> str:
    """One decimal, or none when it is a zero."""
    return number(value, ".0f" if f"{value:.1f}".endswith(".0") else ".1f")


_NOUNS = {
    "minimum_wage": "the minimum wage", "retirement_age": "the retirement age", "healthcare": "the health service",
    "bank_levy": "the levy on bank profits", "wealth_tax": "the wealth tax", "vat": "VAT", "vat_food": "VAT on food",
    "vat_hospitality": "VAT on hospitality and housing", "administration": "the civil service",
    "regions": "the regions",
}


def _spend(key, label, words, lever, normal, largest, low, high, **kw) -> Instrument:
    return Instrument(key, label, words, "budget", lever, "bn_year", normal, largest, low, high, **kw)


def _tax(key, label, words, lever, normal, largest, low, high, **kw) -> Instrument:
    return Instrument(key, label, words, "law", lever, "percent", normal, largest, low, high, **kw)


_ALL: Sequence[Instrument] = (
    # ---------------------------------------------------------------- incomes
    Instrument(
        "minimum_wage", "Minimum wage", r"minimum wage|\bsmi\b|salario m[ií]nimo|wage floor|living wage",
        "executive", "minimum_wage_smi_k", "eur_month", 60, 250, 900, 1900,
        lean=-0.75, popularity=0.55, mood={YOUTH: 1.0, WORKERS: 0.5, OWNERS: -0.5},
        voices=(
            Voice("service_unions", 1.0, "Every euro of this goes to people who spend it by the twentieth of the month.",
                  "You are asking the waitress to pay for the terrace."),
            Voice("employers", -0.9, "A bar in Teruel pays the same wage floor as a bank in Madrid. Some of them will close.",
                  "Finally, small firms can plan their payroll."),
        ),
        side_up=SideEffect("Some small employers may move hours off the books.",
                           ((TV.SHADOW_ECONOMY_PRESSURE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M),),
                           "Inspectors in farming and hospitality find contracts cut to half-time while the working day stays the same."),
        example="Raise the minimum wage to €1,250",
    ),
    Instrument(
        "pensions", "Pensions", r"pensions?\b|pensionistas?|pensiones|retiree income",
        "law", "monthly_pension_per_retiree_k", "eur_month", 50, 180, 1100, 2400,
        lean=-0.35, popularity=0.6, mood={RETIREES: 1.3, YOUTH: -0.2},
        voices=(
            Voice("pensioners", 1.0, "Our members kept their families afloat in the last crisis. This is what respect looks like.",
                  "Ten million of us vote, Prime Minister. We will remember the month you did this."),
            Voice("economy_minister", -0.8, "Pensions never go back down. You are signing this cheque every month for thirty years.",
                  "It is the hardest saving there is, and the only one large enough to matter."),
        ),
        example="Raise pensions by 4%",
    ),
    Instrument(
        "retirement_age", "Retirement age", r"retirement age|retire (?:at|later|earlier)|edad de jubilaci[oó]n|jubilaci[oó]n",
        "law", "retirement_age", "years", 1, 2, 62, 68,
        lean=0.6, popularity=-0.8, mood={WORKERS: -1.2, RETIREES: -0.4, SKILLED: -0.4},
        voices=(
            Voice("industrial_unions", -1.0, "Tell a roofer he has two more years on the scaffolding. Go on. I will hold the ladder.",
                  "People who started at sixteen have waited a long time to hear this."),
            Voice("brussels", 0.8, "This is the reform markets have been waiting for. It buys you credibility elsewhere.",
                  "We will need to see how this is paid for. The arithmetic runs the other way."),
        ),
        example="Raise the retirement age to 67",
    ),
    Instrument(
        "unemployment_benefit", "Unemployment benefit", r"unemployment (?:benefit|pay|insurance|support)|\bdole\b|jobless benefit|(?:subsidio|prestaci[oó]n) (?:de|por) (?:desempleo|paro)",
        "law", "monthly_unemp_benefit_k", "eur_month", 70, 250, 500, 1700,
        lean=-0.65, popularity=0.15, mood={YOUTH: 0.6, WORKERS: 0.4, OWNERS: -0.3},
        voices=(
            Voice("industrial_unions", 0.8, "It gives people time to find a decent job rather than the first one.",
                  "You cannot starve people into vacancies that do not exist."),
            Voice("employers", -0.6, "We already struggle to fill shifts. This will not help.",
                  "Work should always pay more than waiting."),
        ),
        example="Increase unemployment benefit by 10%",
    ),
    Instrument(
        "firing_cost", "Severance pay", r"severance|firing costs?|dismissal|despido|indemnizaci[oó]n",
        "law", "firing_cost_indef_months", "months", 4, 10, 8, 33,
        lean=-0.75, popularity=0.2, mood={WORKERS: 0.6, OWNERS: -0.6},
        voices=(
            Voice("labour_minister", 0.7, "A permanent contract only means something if ending it has a price.",
                  "You will lose me on this one if there is nothing for workers in return."),
            Voice("employers", -0.9, "Firms will answer with temporary contracts. They always do.",
                  "When letting go is possible, hiring stops being a gamble."),
        ),
        example="Cut severance pay to 14 months",
    ),
    Instrument(
        "furlough", "Furlough scheme", r"furlough|\berte\b|short[- ]time work|kurzarbeit",
        "executive", "erte_decree_active", "switch", 1, 1, 0, 1,
        lean=-0.25, popularity=0.35, mood={WORKERS: 0.7},
        voices=(
            Voice("industrial_unions", 0.7, "Better a quiet factory than an empty one.",
                  "Then be ready for the layoffs to arrive all at once."),
        ),
        up_name="Open the furlough scheme", down_name="Close the furlough scheme",
        example="Open the furlough scheme so firms stop laying people off",
    ),
    # ------------------------------------------------------------------ taxes
    _tax("income_tax_workers", "Income tax on ordinary wages",
         r"income tax(?:es)?|\birpf\b|impuesto sobre la renta|taxes? on (?:workers|wages|families|the middle class)|impuestos a (?:los trabajadores|la clase media)|middle[- ]class tax",
         "irpf:2,3", 1.5, 4, 3, 30, lean=-0.35, popularity=-0.7, mood={WORKERS: -1.0, YOUTH: -0.7},
         voices=(
             Voice("national_whip", -0.9, "You promised relief and you sent a bill.",
                   "Now that is why we voted you in."),
             Voice("economy_minister", 0.6, "Broad taxes are dull and they work.",
                   "Very popular. Very expensive. Which service pays for it?"),
         ), example="Cut income tax for workers by 2 points"),
    _tax("income_tax_high", "Income tax on high earners",
         r"(?:income )?tax(?:es)? (?:on|for) (?:the )?(?:rich|wealthy|high[- ]earners|top earners|high incomes?)|top (?:income )?(?:tax )?rate|impuestos? a (?:los )?ricos|rentas altas|tax the rich|high[- ]earners",
         "irpf:4,5", 3, 8, 10, 52, lean=-0.85, popularity=0.3, mood={SKILLED: -1.0, WORKERS: 0.3},
         voices=(
             Voice("tech_ceo", -0.8, "I am recruiting against Dublin and Amsterdam. You just made their offer for them.",
                   "Two engineers accepted our offer this morning."),
             Voice("common_whip", 0.9, "A small step, in the right direction for once.",
                   "A tax cut for people who will not notice it."),
         ), example="Raise income tax on high earners by 4 points"),
    _tax("payroll_tax", "Social security contributions",
         r"payroll tax(?:es)?|social security contributions?|social contributions?|cotizaciones|cuotas? (?:a la )?seguridad social|labou?r tax(?:es)?",
         "payroll_tax_rate_ss", 1.5, 4, 26, 42, lean=-0.4, popularity=-0.35, mood={WORKERS: -0.5, YOUTH: -0.4, OWNERS: -0.4},
         voices=(
             Voice("oldguard_baron", -0.8, "Every shopkeeper in my province will ask me why hiring costs more.",
                   "Small firms have asked for this for ten years. Mind the pension fund."),
             Voice("pensioners", 0.4, "It keeps the pension fund alive.",
                   "And who fills the hole in the pension fund?"),
         ), example="Cut social security contributions by 2 points"),
    _tax("corporate_tax", "Corporate tax",
         r"corporat(?:e|ion) tax(?:es)?|business tax(?:es)?|company tax(?:es)?|tax(?:es)? on (?:companies|business(?:es)?|firms|corporations)|impuesto de sociedades|profits tax",
         "corporate_tax_rate", 2, 6, 12, 35, lean=-0.8, popularity=0.15, mood={OWNERS: -1.0, SKILLED: -0.2},
         voices=(
             Voice("employers", -1.0, "Investment committees meet in January. This is what they will be reading.",
                   "Give it eighteen months and count the building permits."),
             Voice("common_whip", 0.8, "Profits recovered long before wages did.",
                   "Another gift, and no strings attached."),
         ), example="Cut corporate tax to 20%"),
    _tax("wealth_tax", "Wealth tax",
         r"wealth tax(?:es)?|impuesto (?:de|sobre el) patrimonio|tax(?:es)? on (?:fortunes|wealth|assets)|grandes fortunas",
         "wealth_tax_rate", 0.4, 1.5, 0, 3.5, lean=-0.95, popularity=0.3, mood={OWNERS: -1.5, YOUTH: 0.3},
         voices=(
             Voice("bank_chair", -0.8, "Money that can leave will be in Lisbon by Friday.",
                   "Clients who moved their address are asking about schools here."),
             Voice("service_unions", 0.7, "At last somebody looked up instead of down.",
                   "So the yacht gets relief and the rent does not."),
         ),
         side_up=SideEffect("The largest fortunes may move before the tax arrives.",
                            ((TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_DECREASE, Lag.IMMEDIATE_DECAY_12M),),
                            "The tax agency notes a wave of changed residences among its largest payers.", 5),
         example="Raise the wealth tax by half a point"),
    _tax("inheritance_tax", "Inheritance tax",
         r"inheritance tax(?:es)?|estate tax|death tax|impuesto de sucesiones|sucesiones|herencias?",
         "inheritance_tax_rate", 2, 9, 0, 25, lean=-0.7, popularity=-0.45, mood={RETIREES: -0.6, OWNERS: -0.7},
         voices=(
             Voice("oldguard_baron", -0.7, "You will hear about the family flat in every village hall in Spain.",
                   "People weep when they thank me for this. I am not exaggerating."),
             Voice("housing_movement", 0.5, "Half my generation will inherit a flat and half never will. That is the whole story.",
                   "The property ladder is now officially a family heirloom."),
         ), example="Abolish inheritance tax"),
    _tax("bank_levy", "Levy on bank profits",
         r"make (?:the )?banks pay|que paguen los bancos|que la banca pague|bank(?:ing)? (?:levy|tax|windfall)|lev(?:y|ies) on (?:the )?bank(?:s|ing)?(?: profits)?|tax(?:es)? (?:on )?(?:the )?bank(?:s|ing)?(?: profits)?|windfall tax|impuesto a la banca|bank profits",
         "bank_windfall_tax_rate", 1.5, 4, 0, 6, lean=-0.8, popularity=0.55, mood={OWNERS: -0.7, WORKERS: 0.3},
         voices=(
             Voice("bank_chair", -1.0, "Capital we send to the Treasury is capital we do not lend. The mortgage desk will feel it first.",
                   "Credit committees can breathe again."),
             Voice("common_whip", 0.9, "They were rescued with public money. This is the invoice.",
                   "The banks won. Nobody is surprised."),
         ), example="Introduce a 2% levy on bank profits"),
    _tax("vat", "VAT", r"\bvat\b|\biva\b|sales tax|value[- ]added tax",
         "vat_general", 1, 4, 15, 27, lean=0.1, popularity=-0.75, mood={YOUTH: -0.8, WORKERS: -0.9, RETIREES: -0.7},
         voices=(
             Voice("retail_ceo", -0.8, "It shows on every receipt in the country the very same day.",
                   "We can put new price tags on by Monday."),
             Voice("brussels", 0.5, "Efficient, immediate and easy to verify.",
                   "It costs billions, and shops keep part of it."),
         ), example="Raise VAT to 23%"),
    _tax("vat_food", "VAT on food",
         r"(?:vat|iva|tax(?:es)?)(?: \w+){0,2} (?:on|on basic|en|de|a) (?:los |basic )?(?:food|bread|milk|groceries|alimentos|pan|basic goods|staples)|food vat|super[- ]reduced (?:rate|vat)|grocery tax",
         "vat_super_reduced", 2, 4, 0, 10, lean=0.2, popularity=-0.8, mood={YOUTH: -0.7, WORKERS: -0.9, RETIREES: -0.9},
         voices=(
             Voice("pensioners", -0.9, "You put a tax on bread. I want you to say that sentence out loud.",
                   "It is a few euros on the weekly shop. We notice a few euros."),
             Voice("retail_ceo", -0.5, "Customers count this one item by item.",
                   "We will pass it on. People will be watching us do it."),
         ), example="Remove VAT on bread and basic food"),
    _tax("vat_hospitality", "VAT on hospitality and housing",
         r"(?:vat|iva|tax(?:es)?)(?: \w+){0,2} (?:on|en|de|a) (?:the |la |los )?(?:hotels?|hospitality|restaurants?|bars|tourism|hosteler[ií]a|turismo)|hotel tax|tourist tax|reduced (?:rate|vat)",
         "vat_reduced", 1.5, 5, 4, 18, lean=0.0, popularity=-0.35, mood={WORKERS: -0.4, OWNERS: -0.4},
         voices=(
             Voice("retail_ceo", -0.8, "August pays for the other eleven months. Do not touch August.",
                   "Terraces will be full. So will the payrolls."),
             Voice("levant_whip", 0.3, "The coast carries the cost of tourism. It should carry some of the money too.",
                   "More visitors, the same pipes and the same water."),
         ), example="Raise VAT on hotels and restaurants by 3 points"),
    # --------------------------------------------------------------- spending
    _spend("healthcare", "Health service", r"health ?care|health service|hospitals?|clinics?|doctors?|nurses?|waiting lists?|sanidad|hospitales|m[eé]dicos?|salud",
           "spend_healthcare_bn", 4, 14, 70, 145, lean=-0.4, popularity=0.7, regional=0.5,
           mood={RETIREES: 0.9, WORKERS: 0.5, YOUTH: 0.3},
           voices=(
               Voice("welfare_minister", 1.0, "I can open the afternoon clinics in Toledo and Cádiz before the summer.",
                     "Tell me which waiting list you want me to lengthen. I need it in writing."),
               Voice("technocrat_baron", -0.6, "Money goes in quickly. Show me what comes out.",
                     "Nobody will thank you. The bond desk might."),
           ), example="Spend €5bn more on hospitals"),
    _spend("schools", "Schools and nurseries", r"schools?|teachers?|nurser(?:y|ies)|childcare|child care|kindergartens?|class sizes?|colegios?|escuelas?|profesores|guarder[ií]as?|education|educaci[oó]n",
           "spend_basic_ed_bn", 2.5, 8, 32, 75, lean=-0.4, popularity=0.55, regional=0.4, mood={WORKERS: 0.6, YOUTH: 0.5},
           voices=(
               Voice("welfare_minister", 0.9, "Children starting school this year will vote in 2040. Somebody has to plan for them.",
                     "It saves money until about the day you leave office."),
               Voice("neighbours_whip", 0.5, "A free nursery place is worth more than a tax cut on my street.",
                     "Parents on my street already do the sums twice."),
           ), example="Fund free nursery places with €3bn"),
    _spend("universities", "Universities and training", r"universit(?:y|ies)|vocational|apprentice(?:s|ships?)?|training|retrain(?:ing)?|scholarships?|formaci[oó]n profesional|\bfp\b|universidad(?:es)?|becas?",
           "spend_higher_ed_fp_bn", 1.8, 6, 14, 42, lean=-0.25, popularity=0.4, regional=0.3, mood={YOUTH: 0.9, SKILLED: 0.2},
           voices=(
               Voice("tech_ceo", 0.8, "Two years from now I will be hiring those graduates.",
                     "Then I will keep hiring in Porto."),
               Voice("service_unions", 0.6, "Training is good. Training that ends in a job is better.",
                     "You closed the only door that was open."),
           ), example="Double apprenticeship places"),
    _spend("research", "Research and innovation", r"research|r&d|r\+d|\bi\+d\b|science|innovation|innovaci[oó]n|investigaci[oó]n|ciencia|start-?ups?",
           "spend_rd_subsidies_bn", 1.5, 5, 6, 30, lean=0.0, popularity=0.15, mood={SKILLED: 0.7, OWNERS: 0.2},
           voices=(
               Voice("tech_ceo", 1.0, "Stable money matters more than large money. Keep it for three years.",
                     "The laboratory in Málaga was going to be announced on Thursday."),
           ), example="Invest €2bn a year in research"),
    _spend("infrastructure", "Public works", r"infrastructure|railways?|rail\b|trains?|roads?|motorways?|bridges?|ports?\b|metro|public works|investment plan|infraestructuras?|trenes|carreteras?|obra p[uú]blica|rodalies|cercan[ií]as",
           "spend_infrastructure_bn", 4, 15, 15, 66, lean=-0.1, popularity=0.4, regional=0.9, mood={WORKERS: 0.5, OWNERS: 0.4},
           voices=(
               Voice("infra_ceo", 1.0, "Give me signed tenders by spring and I will give you cranes by autumn.",
                     "We are standing down four crews tonight."),
               Voice("horizon_whip", 0.7, "If it includes Rodalies, we can talk. If it is another study, we cannot.",
                     "The commuters of Mataró send their regards."),
           ), example="Launch a €5bn rail programme"),
    _spend("energy_support", "Energy bill support", r"price of (?:electricity|energy|fuel)|energy (?:bills?|support|subsid(?:y|ies)|aid|prices?|costs?)|electricity (?:bills?|prices?)|fuel (?:subsid(?:y|ies)|prices?|discount)|gas bills?|(?:factura|precio) de la luz|gasolina|electric bills?",
           "spend_energy_subsidies_bn", 2.5, 8, 1, 24, lean=-0.15, popularity=0.65, mood={RETIREES: 0.7, WORKERS: 0.6, YOUTH: 0.5},
           voices=(
               Voice("pensioners", 0.8, "Some of our members heat one room. This lets them open a door.",
                     "Ask Carmen in Ourense which room she should close."),
               Voice("brussels", -0.6, "Temporary, targeted and tailored. I see the first word is missing.",
                     "Withdrawing it now is sensible. Do it before winter, not during."),
           ), example="Subsidise electricity bills with €3bn"),
    _spend("youth_jobs", "Youth hiring support", r"youth (?:jobs?|hiring|employment|unemployment)|(?:hir(?:e|ing)|employ(?:ing)?|help(?:ing)?|jobs? for|contratar(?: a)?|ayudar a(?: los)?) (?:more )?(?:young (?:people|workers)|j[oó]venes)|first jobs?|hiring (?:subsid(?:y|ies)|bonus(?:es)?)|empleo juvenil|paro juvenil",
           "spend_youth_hiring_bn", 2, 7, 1, 18, lean=-0.1, popularity=0.45, mood={YOUTH: 1.2},
           voices=(
               Voice("service_unions", 0.7, "Tie it to permanent contracts or it will pay for jobs that already existed.",
                     "A quarter of them cannot find work and you closed the desk."),
               Voice("employers", 0.6, "A subsidy gets a young person through the door. After that it is up to them.",
                     "Those hires were on next month's plan."),
           ), example="Spend €2bn on hiring young people"),
    _spend("administration", "Public administration", r"civil servants?|public administration|bureaucrats?|funcionarios?|public (?:employees|sector workers)|tax inspectors?|tax agency|hacienda|courts?\b|judges?|police|defen[cs]e|army|military(?! service)|polic[ií]a|defensa|ej[eé]rcito|justicia",
           "spend_public_admin_bn", 2, 8, 28, 62, lean=0.05, popularity=0.05, mood={SKILLED: 0.3},
           voices=(
               Voice("interior_minister", 0.9, "Laws do not run themselves. Somebody has to answer the phone in Badajoz.",
                     "Expect every programme you announce this year to start late."),
               Voice("technocrat_baron", -0.6, "I ran on a leaner state. I would like to finish on one.",
                     "Good. Start with the ministry nobody can name."),
           ), example="Hire 5,000 tax inspectors"),
    _spend("regions", "Transfers to the regions", r"regional (?:funding|transfers?|governments?|financing)|the regions|autonomous communities|autonom[ií]as|financiaci[oó]n auton[oó]mica|town halls?|municipalit(?:y|ies)|ayuntamientos|councils",
           "spend_regional_transfers_bn", 4, 12, 58, 115, lean=-0.1, popularity=0.15, regional=1.6, mood={WORKERS: 0.2},
           voices=(
               Voice("regional_baron", 0.9, "Now we are speaking the same language.",
                     "I will take that back to Bilbao. You will hear the answer from here."),
               Voice("national_whip", -0.9, "Seventeen governments, and you feed every one of them.",
                     "One country, one treasury. Keep going."),
           ), example="Increase transfers to the regions by €4bn"),
    # ---------------------------------------------------------------- reforms
    Instrument(
        "rent_cap", "Rent cap", r"topes? de precios en zonas tensionadas|topes? (?:a|de|en)(?: \w+){0,3} alquiler(?:es)?|rent (?:caps?|controls?|freeze|limits?|ceilings?|brakes?)|(?:cap|freeze|limit|control)(?: \w+){0,2} rents?|tope (?:a|de) (?:los )?alquiler(?:es)?|(?:limitar|congelar|topar|regular)(?: \w+){0,3} alquiler(?:es)?",
        "law", lean=-0.95, popularity=0.55, mood={YOUTH: 1.3, WORKERS: 0.5, OWNERS: -1.4},
        up=((TV.SECTOR_5_RENT_INFLATION, Tier.SEVERE_DECREASE, Lag.IMMEDIATE_DECAY_12M),),
        down=((TV.SECTOR_5_RENT_INFLATION, Tier.MODERATE_INCREASE, Lag.IMMEDIATE_DECAY_12M),
              (TV.SECTOR_5_HOUSING_SUPPLY, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        voices=(
            Voice("housing_movement", 1.0, "Two million contracts come up this year. You just gave each of them a floor to stand on.",
                  "Landlords sent the new prices before you finished speaking."),
            Voice("employers", -0.8, "The owners I know are already asking what a tourist licence costs.",
                  "Flats will come back to the market. Quietly, at first."),
        ),
        side_up=SideEffect("Owners may pull flats out of the long-term market.",
                           ((TV.SECTOR_5_TO_6_TOURIST_DIVERSION, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
                            (TV.SECTOR_5_HOUSING_SUPPLY, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M)),
                           "The Land Registry detects owners switching long leases to seasonal lets that the cap does not cover.", 3),
        needs_existing=True, up_name="Cap rents", down_name="Lift rent controls", example="Cap rent rises at 2% a year",
    ),
    Instrument(
        "tourist_lets", "Limits on tourist flats", r"tourist (?:flats?|lets?|apartments?|rentals?|licen[cs]es?)|air ?bnb|holiday (?:lets?|rentals?)|short[- ]term (?:lets?|rentals?)|pisos? tur[ií]sticos?|vivienda tur[ií]stica|alquiler tur[ií]stico",
        "law", lean=-0.6, popularity=0.5, regional=0.3, mood={YOUTH: 0.8, WORKERS: 0.4, OWNERS: -1.0},
        up=((TV.SECTOR_5_TO_6_TOURIST_DIVERSION, Tier.MODERATE_DECREASE, Lag.PERSISTENT),
            (TV.SECTOR_5_RENT_INFLATION, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_5_TO_6_TOURIST_DIVERSION, Tier.MODERATE_INCREASE, Lag.PERSISTENT),),
        voices=(
            Voice("housing_movement", 0.9, "Whole stairwells in Lavapiés have key boxes instead of neighbours.",
                  "The last neighbour on my staircase moved out on Sunday."),
            Voice("retail_ceo", -0.7, "Those guests ate dinner somewhere. Usually with us.",
                  "Bookings for Easter jumped overnight."),
        ),
        up_name="Limit tourist flats", down_name="Free up tourist flats", example="Ban new tourist flats in crowded cities",
    ),
    Instrument(
        "public_housing", "Public housing programme", r"public housing|social housing|council (?:homes|housing)|affordable (?:homes?|housing|flats?)|build (?:\S+ ){0,3}(?:homes?|houses?|flats?)|vivienda (?:p[uú]blica|social|protegida|asequible)|\bvpo\b|construir (?:\S+ ){0,2}viviendas?|housing",
        "law", lean=-0.5, popularity=0.6, regional=0.6, mood={YOUTH: 1.0, WORKERS: 0.5},
        up=((TV.SECTOR_5_HOUSING_SUPPLY, Tier.HIGH_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.SECTOR_5_RENT_INFLATION, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_5_HOUSING_SUPPLY, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=3.0, cost_lever="spend_infrastructure_bn",
        voices=(
            Voice("basque_left_whip", 0.8, "Let town halls choose the sites and you will have our votes and our land.",
                  "The queue in Vitoria is eleven years long. You made it longer."),
            Voice("infra_ceo", 0.8, "Publish the plots first, then the speech.",
                  "I had two hundred bricklayers on that list."),
        ),
        up_name="Build public housing", down_name="Cut public housing", example="Build 50,000 affordable homes",
    ),
    Instrument(
        "planning", "Faster building permits", r"building permits?|planning (?:laws?|rules|permission)|zoning|land use|licencias? de (?:obra|construcci[oó]n)|ley del suelo|urbanismo|(?:permits?|licen[cs]es?) for (?:builders?|homes|housing)",
        "law", lean=0.45, popularity=0.2, regional=-0.2, mood={OWNERS: 0.7, YOUTH: 0.3},
        up=((TV.SECTOR_5_HOUSING_SUPPLY, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_5_HOUSING_SUPPLY, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        voices=(
            Voice("infra_ceo", 0.9, "Fourteen months for a stamp. Cut it to three and stand back.",
                  "Another year of drawings, then."),
            Voice("levant_whip", -0.7, "We have built on flood plains before. We buried people.",
                  "Thank you. Let the councils check the water first."),
        ),
        up_name="Speed up building permits", down_name="Tighten building permits", example="Approve building permits in 90 days",
    ),
    Instrument(
        "labour_inspection", "Labour inspection", r"labou?r inspect(?:ion|ors?)|undeclared work|black economy|shadow economy|informal (?:work|economy)|cash in hand|inspecci[oó]n de trabajo|econom[ií]a sumergida|trabajo negro|wage theft",
        "executive", lean=-0.45, popularity=0.3, mood={YOUTH: 0.5, WORKERS: 0.3, OWNERS: -0.5},
        up=((TV.SHADOW_ECONOMY_PRESSURE, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.TEMP_CONTRACT_SUBSTITUTION, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SHADOW_ECONOMY_PRESSURE, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=0.4,
        voices=(
            Voice("south_whip", 0.8, "In the greenhouses the inspector's car is famous. Buy him a second one.",
                  "Pickers in Huelva will learn about this from their payslip. If they get one."),
            Voice("employers", -0.4, "Honest firms have nothing against it, if the visits come with a calendar.",
                  "Less paper. Fine. The cheats will be pleased too."),
        ),
        up_name="Step up labour inspection", down_name="Scale back labour inspection", example="Crack down on undeclared work",
    ),
    Instrument(
        "temporary_contracts", "Limits on temporary contracts", r"temporary (?:contracts?|work(?:ers)?|jobs?)|temps?\b|permanent contracts?|contratos? temporales?|temporalidad|gig (?:economy|workers?)|riders?\b|precari(?:ty|ous|edad)|zero[- ]hours?",
        "law", lean=-0.7, popularity=0.45, mood={YOUTH: 0.9, WORKERS: 0.5, OWNERS: -0.7},
        up=((TV.TEMP_CONTRACT_SUBSTITUTION, Tier.SEVERE_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        down=((TV.TEMP_CONTRACT_SUBSTITUTION, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
              (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        voices=(
            Voice("labour_minister", 0.9, "Nobody signs a lease on a three-week contract.",
                  "I negotiated the last reform for nine months. You undid it in a paragraph."),
            Voice("retail_ceo", -0.8, "Christmas lasts six weeks. So do my Christmas jobs.",
                  "We can staff the season now."),
        ),
        side_up=SideEffect("Seasonal employers may hire fewer people.",
                           ((TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_DECREASE, Lag.IMMEDIATE_DECAY_12M),),
                           "Hotels on the coast shorten their season to avoid keeping staff through the winter.", 5),
        up_name="Restrict temporary contracts", down_name="Loosen temporary contracts", example="Limit temporary contracts to three months",
    ),
    Instrument(
        "working_week", "Shorter working week", r"(?:shorter |four[- ]day |4[- ]day |35[- ]hour |37[.,]?5?[- ]hour )(?:working )?week|working (?:hours|time|week)|jornada(?: laboral)?|semana (?:de )?(?:cuatro|4) d[ií]as|35 horas",
        "law", lean=-0.8, popularity=0.55, mood={WORKERS: 1.0, YOUTH: 0.7, OWNERS: -1.0},
        up=((TV.WAGE_MODERATION_PACT, Tier.MODERATE_DECREASE, Lag.PERSISTENT),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MODERATE_DECREASE, Lag.IMMEDIATE_DECAY_12M),
            (TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.WAGE_MODERATION_PACT, Tier.MINOR_INCREASE, Lag.PERSISTENT),
              (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.IMMEDIATE_DECAY_12M)),
        voices=(
            Voice("industrial_unions", 1.0, "Our grandparents won the eight-hour day. It is our turn.",
                  "You found time to take, and none to give."),
            Voice("employers", -1.0, "The same pay for fewer hours is a wage rise. Call it that.",
                  "Orders are late in Vigo. Those hours matter."),
        ),
        up_name="Shorten the working week", down_name="Lengthen the working week", example="Introduce a 35-hour week",
    ),
    Instrument(
        "wage_pact", "Wage restraint pact", r"(?:wage|incomes?|social) (?:pact|restraint|moderation|agreement)|pacto (?:de rentas|social)|wage[- ]price|moderaci[oó]n salarial|social dialogue",
        "executive", lean=0.35, popularity=-0.1, mood={WORKERS: -0.5, OWNERS: 0.5},
        up=((TV.WAGE_MODERATION_PACT, Tier.MODERATE_INCREASE, Lag.PERSISTENT),
            (TV.EXPECTED_INFLATION_NUDGE, Tier.MINOR_DECREASE, Lag.IMMEDIATE_DECAY_12M)),
        down=((TV.WAGE_MODERATION_PACT, Tier.MODERATE_DECREASE, Lag.PERSISTENT),),
        voices=(
            Voice("industrial_unions", -0.6, "We will sit down. We will not lie down. What do prices do in return?",
                  "Then we will bargain sector by sector, and loudly."),
            Voice("central_banker", 0.7, "Agreements like this do more for inflation than another speech from me.",
                  "I will have to take note of that in Frankfurt."),
        ),
        needs_existing=True, up_name="Agree a wage pact", down_name="End the wage pact", example="Negotiate a wage pact to bring inflation down",
    ),
    Instrument(
        "price_controls", "Food price controls", r"(?:food )?price (?:controls?|caps?|ceilings?|freeze)|(?:cap|freeze|limit|control)(?: \w+){0,2} (?:food |supermarket )?prices|(?:controlar|topar|congelar|limitar)(?: \w+){0,2} precios|cesta b[aá]sica",
        "law", lean=-0.9, popularity=0.5, mood={RETIREES: 0.8, WORKERS: 0.6, YOUTH: 0.5, OWNERS: -0.8},
        up=((TV.EXPECTED_INFLATION_NUDGE, Tier.MODERATE_DECREASE, Lag.IMMEDIATE_DECAY_12M),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MODERATE_DECREASE, Lag.IMMEDIATE_DECAY_12M)),
        down=((TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.IMMEDIATE_DECAY_12M),),
        voices=(
            Voice("retail_ceo", -1.0, "Then somebody else will set my shelves as well. Expect gaps.",
                  "Shelves fill themselves when prices are allowed to speak."),
            Voice("common_whip", 0.8, "Olive oil should not need a security tag.",
                  "The supermarkets thank you. The shoppers do not."),
        ),
        side_up=SideEffect("Suppliers may send less to the shops.",
                           ((TV.SHADOW_ECONOMY_PRESSURE, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),),
                           "Wholesalers in Mercamadrid report unmarked vans buying before dawn. Capped goods are running short.", 3),
        needs_existing=True, up_name="Control food prices", down_name="Lift price controls", example="Freeze supermarket prices for basic food",
    ),
    Instrument(
        "tax_fraud", "Fight against tax fraud", r"tax (?:fraud|evasion|evaders?|cheats?|dodg\w+|havens?|inspect\w+)|(?:evad|dodg|cheat)\w* (?:on )?(?:their )?tax(?:es)?|"
        r"fraude fiscal|evasi[oó]n fiscal|evasores|para[ií]sos fiscales|inspecci[oó]n (?:fiscal|de hacienda)",
        "executive", lean=-0.25, popularity=0.45, mood={OWNERS: -0.4, WORKERS: 0.4, SKILLED: 0.2, RETIREES: 0.2},
        up=((TV.STATE_CAPACITY_XI, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.SHADOW_ECONOMY_PRESSURE, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.STATE_CAPACITY_XI, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M),
              (TV.SHADOW_ECONOMY_PRESSURE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        cost_bn_year=0.3,
        voices=(
            Voice("service_unions", 0.7, "My members pay to the cent because it is taken from their wages. Ask the others to do the same.",
                  "So honesty is for people with a payslip."),
            Voice("employers", -0.5, "You will send two inspectors to a workshop with three employees.",
                  "Small firms could use some peace from the tax office."),
        ),
        up_name="Fight tax fraud", down_name="Ease tax inspections", example="Crack down on tax fraud",
    ),
    Instrument(
        "anti_corruption", "Anti-corruption law", r"anti[- ]?corruption|corruption|corrupci[oó]n|transparency|transparencia|lobby(?:ing|ists?)?|whistle-?blowers?|public contracts?|party (?:funding|financing)",
        "law", lean=-0.05, popularity=0.55, mood={WORKERS: 0.5, YOUTH: 0.5, SKILLED: 0.5, RETIREES: 0.4},
        up=((TV.INSTITUTIONAL_CREDIBILITY, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.STATE_CAPACITY_XI, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.INSTITUTIONAL_CREDIBILITY, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=0.2,
        voices=(
            Voice("court_president", 0.8, "Independence is easy to print. Put a budget behind it.",
                  "The Court speaks only through its rulings. You may expect some."),
            Voice("oldguard_baron", -0.6, "You are going to find things. Some of them will be ours.",
                  "Sensible. We were not elected to investigate ourselves."),
        ),
        up_name="Fight corruption", down_name="Weaken corruption controls", example="Create an independent anti-corruption office",
    ),
    Instrument(
        "red_tape", "Simpler administration", r"red tape|bureaucracy|burocracia|digital(?:i[sz]e|i[sz]ation)?(?: \w+){0,2} (?:state|administration|government|services)|simplif(?:y|ication|icar)|one[- ]stop|ventanilla [uú]nica|streamline",
        "executive", lean=0.35, popularity=0.35, mood={OWNERS: 0.5, SKILLED: 0.4},
        up=((TV.STATE_CAPACITY_XI, Tier.MODERATE_INCREASE, Lag.J_CURVE_24M),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.STATE_CAPACITY_XI, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=0.5,
        voices=(
            Voice("interior_minister", 0.4, "It gets worse for a year, and then it gets better. Please be here for the second part.",
                  "The forms breed when nobody is watching."),
            Voice("employers", 0.8, "Opening a bakery takes eleven forms. I counted them on television once.",
                  "We will keep the queue numbers as souvenirs."),
        ),
        up_name="Cut red tape", down_name="Add controls and paperwork", example="Digitise public services and cut red tape",
    ),
    Instrument(
        "renewables", "Clean energy push", r"renewables?|solar|wind (?:farms?|power|energy)|green energy|clean energy|energ[ií]as? (?:renovables?|limpias?|verde)|placas solares|decarboni[sz](?:e|ation)|climate",
        "law", lean=-0.15, popularity=0.35, regional=0.2, mood={YOUTH: 0.5, SKILLED: 0.4, OWNERS: 0.2},
        up=((TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MINOR_INCREASE, Lag.J_CURVE_24M)),
        down=((TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=1.0, cost_lever="spend_infrastructure_bn",
        voices=(
            Voice("infra_ceo", 0.9, "The sun is free. The grid connection takes six years. Fix the second part.",
                  "There are forty turbines on a dock in Bilbao with your name on them."),
            Voice("galicia_whip", -0.5, "Every hill in my province has a turbine and no bus. Ask us first this time.",
                  "The villages will sleep better. The mayors will not."),
        ),
        up_name="Speed up clean energy", down_name="Slow down clean energy", example="Fast-track solar and wind farms",
    ),
    Instrument(
        "nuclear", "Nuclear power", r"nuclear(?: \w+)?|almaraz|central(?:es)? nucleares?|reactors?",
        "law", lean=0.6, popularity=0.05, regional=0.0, mood={OWNERS: 0.4, YOUTH: -0.2},
        up=((TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MINOR_INCREASE, Lag.PERSISTENT),
            (TV.EXPECTED_INFLATION_NUDGE, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MINOR_DECREASE, Lag.PERSISTENT),
              (TV.EXPECTED_INFLATION_NUDGE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        cost_bn_year=1.2, cost_lever="spend_infrastructure_bn",
        voices=(
            Voice("infra_ceo", 0.5, "Keeping a reactor open is a decision. Building one is a decision for your grandchildren.",
                  "You will need gas on windless nights. Tell people that part too."),
            Voice("levant_whip", -0.7, "Nobody has told my constituents where the waste goes. They have asked since 1984.",
                  "Finally. Now keep the jobs in those towns."),
        ),
        up_name="Back nuclear power", down_name="Close nuclear plants", example="Keep the Almaraz nuclear plant open",
    ),
    Instrument(
        "industry", "Industrial policy", r"industr(?:y|ial)(?: \w+)?|factor(?:y|ies)|manufacturing|car ?makers?|exports?|reindustriali[sz]|industria|f[aá]bricas?|exportaciones|battery plants?|semiconductors?|chips?\b",
        "law", lean=0.0, popularity=0.3, regional=0.4, mood={WORKERS: 0.6, OWNERS: 0.4},
        up=((TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_3_EXPORT_COMPETITIVENESS, Tier.MODERATE_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=1.8, cost_lever="spend_rd_subsidies_bn",
        voices=(
            Voice("industrial_unions", 0.8, "Write the jobs into the contract. We have seen factories leave with the ribbon still on.",
                  "Another plant will close and somebody will call it restructuring."),
            Voice("core_envoy", 0.4, "Our suppliers would welcome it. Our competition lawyers will read it closely.",
                  "Stuttgart is asking me whether the parts will arrive."),
        ),
        up_name="Back industry", down_name="End industrial support", example="Support car makers to build batteries here",
    ),
    Instrument(
        "digital", "Technology strategy", r"tech(?:nology)?\b(?: \w+)?|artificial intelligence|\bai\b|digital economy|broadband|\b5g\b|tecnolog[ií]a|inteligencia artificial|data cent(?:er|re)s?",
        "law", lean=0.2, popularity=0.15, mood={SKILLED: 0.8, OWNERS: 0.4},
        up=((TV.SECTOR_4_TFP_GROWTH, Tier.MODERATE_INCREASE, Lag.J_CURVE_24M),
            (TV.PRIVATE_CAPEX_CONFIDENCE, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.SECTOR_4_TFP_GROWTH, Tier.MINOR_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=1.0, cost_lever="spend_rd_subsidies_bn",
        voices=(
            Voice("tech_ceo", 0.9, "You will not see it in this term. Your successor will take the photo.",
                  "Understood. Lisbon returned our call within the hour."),
        ),
        up_name="Back technology", down_name="Cut technology support", example="Make Spain a hub for artificial intelligence",
    ),
    Instrument(
        "fiscal_rule", "Spending rule", r"(?:spending|fiscal|deficit|debt) (?:rule|limit|cap|ceiling|brake|law)|balance(?:d)? (?:the )?budget|regla de gasto|techo de gasto|(?:cut|reduce|lower) (?:the )?(?:deficit|debt)|(?:reducir|bajar) (?:el |la )?(?:d[eé]ficit|deuda)|austerity|austeridad",
        "law", lean=0.7, popularity=-0.15, regional=-0.5, mood={OWNERS: 0.5, WORKERS: -0.2},
        up=((TV.EXPECTED_DEFICIT_NUDGE, Tier.MODERATE_DECREASE, Lag.PERSISTENT),
            (TV.INSTITUTIONAL_CREDIBILITY, Tier.MINOR_INCREASE, Lag.RAMP_UP_3_TO_9M)),
        down=((TV.EXPECTED_DEFICIT_NUDGE, Tier.MODERATE_INCREASE, Lag.PERSISTENT),),
        cost_bn_year=-2.5,
        voices=(
            Voice("brussels", 0.9, "Give me this on paper and I can defend you in the next three meetings.",
                  "I will need to inform the Commission. They read Spanish newspapers too."),
            Voice("welfare_minister", -0.6, "A ceiling has a floor underneath it. My patients are on that floor.",
                  "I can plan a hospital again, not only close one."),
        ),
        up_name="Bind spending by law", down_name="Drop the spending rule", example="Pass a spending rule to bring the deficit down",
    ),
    Instrument(
        "migration", "Work permits for migrants", r"(?:im)?migra(?:nts?|tion)|work permits?|undocumented|asylum|inmigra(?:ntes?|ci[oó]n)|papeles|regulari[sz](?:e|ation|aci[oó]n|ar)|border",
        "law", lean=-0.7, popularity=-0.2, mood={RETIREES: -0.3, YOUTH: 0.1, OWNERS: 0.3},
        up=((TV.SHADOW_ECONOMY_PRESSURE, Tier.SEVERE_DECREASE, Lag.RAMP_UP_3_TO_9M),),
        down=((TV.SHADOW_ECONOMY_PRESSURE, Tier.MODERATE_INCREASE, Lag.RAMP_UP_3_TO_9M),),
        cost_bn_year=0.3,
        voices=(
            Voice("south_whip", 0.8, "They already pick the strawberries. Now they can sign for them.",
                  "The harvest will still need hands. They will just have no names."),
            Voice("national_whip", -1.0, "We backed your investiture. We did not back this.",
                  "Order at the border. That was the deal."),
        ),
        up_name="Open legal work permits", down_name="Restrict work permits", example="Give work permits to undocumented farm workers",
    ),
)

_LADDER = [Tier.SEVERE_DECREASE, Tier.MODERATE_DECREASE, Tier.MINOR_DECREASE, Tier.NEUTRAL,
           Tier.MINOR_INCREASE, Tier.MODERATE_INCREASE, Tier.HIGH_INCREASE]

SPANISH_INSTRUMENTS: Dict[str, Instrument] = {item.key: item for item in _ALL}


def _french_instruments() -> Dict[str, Instrument]:
    from src.french.instruments import INSTRUMENTS as french
    return french


INSTRUMENTS = ByCountry(SPANISH_INSTRUMENTS, _french_instruments)


def _patterns(items: Dict[str, Instrument]):
    return {key: re.compile(rf"(?<!\w)(?:{item.words})") for key, item in items.items()}


PATTERNS = ByCountry(_patterns(SPANISH_INSTRUMENTS), lambda: _patterns(_french_instruments()))


def reform_effects(item: Instrument, increase: bool, size: float) -> list[Effect]:
    """The bridge effects of a reform at a small (<0.75), normal or bold (>1.5) dose."""
    result = []
    step = -1 if size < 0.75 else 1 if size > 1.5 else 0
    for target, tier, lag in (item.up if increase else item.down):
        index = _LADDER.index(tier)
        side = 1 if index > 3 else -1
        index = min(6, max(0, index + side * step))
        if index == 3:  # A small dose of a minor effect is still something.
            index += side
        result.append((target, _LADDER[index], lag))
    return result


# Things people reasonably ask for that a Spanish Prime Minister cannot order.
SPANISH_OUTSIDE_POWER = (
    (re.compile(r"interest rates?|euribor|\becb\b|\bbce\b|tipos de inter[eé]s|print money|monetary"),
     "Interest rates are set in Frankfurt, not Madrid. You can lower inflation at home or reduce the deficit, which brings down what Spain itself pays."),
    (re.compile(r"devalu|leave the euro|peseta|exit the eu|leave the eu|salir (?:del euro|de la ue)|spexit"),
     "Spain has no currency of its own to devalue, and leaving the euro is outside this government's mandate. Lower labour costs or support exports instead."),
    (re.compile(r"\btariffs?\b|aranceles?|trade war|import dut"),
     "Tariffs are decided by the European Union as a bloc. You can back Spanish exporters directly."),
    (re.compile(r"oil price|price of oil|precio del petr[oó]leo|\bopec\b"),
     "World oil prices do not answer to La Moncloa. You can support energy bills, or need less oil."),
    (re.compile(r"dissolve (?:congress|parliament|the courts?)|martial law|ban (?:the )?(?:opposition|parties|elections?|newspapers?|press)|cancel (?:the )?elections?|arrest (?:the )?(?:opposition|judges?|journalists?)|suspend the constitution"),
     "The Constitution does not allow this, and your own cabinet would resign before signing it."),
)


def _french_outside():
    from src.french.instruments import OUTSIDE_POWER as french
    return french


OUTSIDE_POWER = ListByCountry(SPANISH_OUTSIDE_POWER, _french_outside)


def describe_reach() -> list[dict]:
    """The areas a player can act on, for the interface and for the AI prompt."""
    return [
        {
            "key": item.key, "label": item.label, "example": item.example, "unit": item.unit,
            "authority": item.authority, "normal": item.normal, "largest": item.largest,
            "low": item.low, "high": item.high, "reform": item.is_reform,
            "up": item.up_name or tr("Raise: {label}", label=item.label), "down": item.down_name or tr("Lower: {label}", label=item.label),
        }
        for item in INSTRUMENTS.values()
    ]


# Goals are not measures. The player gets concrete ways to pursue them.
SPANISH_GOALS = (
    (re.compile(r"\brents?\b|\balquiler(?:es)?\b|housing (?:crisis|costs?|prices?)|house prices?|precio de la vivienda"),
     "rents", ("Cap rent rises", "Build 50,000 affordable homes", "Ban new tourist flats in crowded cities", "Approve building permits in 90 days")),
    (re.compile(r"unemployment|\bjobs?\b|employment|\bparo\b|desempleo|empleos?"),
     "jobs", ("Spend €2bn on hiring young people", "Cut social security contributions by 2 points", "Launch a €5bn rail programme", "Double apprenticeship places")),
    (re.compile(r"inflation|cost of living|\bprices\b|purchasing power|inflaci[oó]n|coste de la vida|precios"),
     "the cost of living", ("Subsidise electricity bills with €3bn", "Remove VAT on bread and basic food", "Negotiate a wage pact to bring inflation down", "Freeze supermarket prices for basic food")),
    (re.compile(r"poverty|inequality|the poor|pobreza|desigualdad"),
     "poverty", ("Raise the minimum wage to €1,250", "Increase unemployment benefit by 10%", "Raise the wealth tax by half a point", "Fund free nursery places with €3bn")),
    (re.compile(r"\bgrowth\b|economy|productivity|competitive|econom[ií]a|crecimiento|productividad"),
     "growth", ("Invest €2bn a year in research", "Cut corporate tax to 20%", "Digitise public services and cut red tape", "Launch a €5bn rail programme")),
    (re.compile(r"\btax(?:es)?\b|impuestos?"),
     "taxes", ("Cut income tax for workers by 2 points", "Cut corporate tax to 20%", "Raise income tax on high earners by 4 points", "Introduce a 2% levy on bank profits")),
    (re.compile(r"emigrat|brain drain|leaving (?:spain|the country)|fuga de cerebros"),
     "keeping young people here", ("Invest €2bn a year in research", "Spend €2bn on hiring young people", "Build 50,000 affordable homes")),
)


def _french_goals():
    from src.french.instruments import GOALS as french
    return french


GOALS = ListByCountry(SPANISH_GOALS, _french_goals)
