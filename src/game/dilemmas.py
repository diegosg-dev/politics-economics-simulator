"""Situations that land on the Prime Minister's desk.

Each one starts from the real state of the country, puts two people with
opposing interests in the room, and offers ways out that all cost something.
The choices use the same instruments as any other decision, so the economy, the
votes and the later record of consequences treat them alike.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Sequence, Tuple

from src.hard_layer import MacroState
from src.i18n import ByCountry, number, tr
from src.soft_layer.state import PoliticalState

# (instrument, increase, amount in shown units or None, dose)
Wish = Tuple[str, bool, Optional[float], float]


@dataclass(frozen=True)
class Option:
    label: str
    detail: str
    wishes: Tuple[Wish, ...] = ()
    capital: float = 0.0
    approval: float = 0.0
    cohesion: float = 0.0
    legitimacy: float = 0.0
    people: Dict[str, float] = field(default_factory=dict)   # Trust and satisfaction by person
    parties: Dict[str, float] = field(default_factory=dict)  # Support by party
    outcome: str = ""
    follow_up: str = ""
    follow_in: int = 3


@dataclass(frozen=True)
class Dilemma:
    key: str
    title: str
    body: str
    speakers: Tuple[Tuple[str, str], ...]
    options: Tuple[Option, ...]
    ignored: Option
    when: Callable[[MacroState, PoliticalState], bool] = lambda m, p: True
    weight: float = 1.0
    follow_only: bool = False
    scene: str = "office"  # office, street, sea, court, market, hospital


def _calendar(m: MacroState) -> int:
    return (m.month_tick % 12) + 1


SPANISH_DILEMMAS: Dict[str, Dilemma] = {d.key: d for d in (
    Dilemma(
        "eviction", "The eviction in Carabanchel",
        "A court officer is due on Friday morning to evict a cleaner and her two sons. Rents are up {rent}% since you took office. "
        "Four hundred people say they will block the street, and the police want instructions.",
        (("housing_movement", "Her name is Dolores. She has never missed a payment she was able to make. Do you want the photograph to be of a battering ram?"),
         ("interior_minister", "A judge signed that order. If the state picks which rulings it obeys, I cannot do my job.")),
        (Option("Suspend evictions of families", "Order a pause while a longer law is written. Owners will feel betrayed.",
                (("rent_cap", True, None, 0.5),), 6, 1.5, -1, -3, {"housing_movement": 14, "employers": -9, "interior_minister": -5},
                {"neighbours": 4, "common": 3, "national": -4}, "The officers went home. By evening three landlords' associations had filed appeals.", "landlords", 4),
         Option("Find the family a public flat", "Fix this case, and start buying homes for the next ones.",
                (("public_housing", True, None, 0.5),), 4, 1.0, 0, 0, {"housing_movement": 5, "welfare_minister": 4},
                {"basque_left": 2}, "Dolores moved into a flat in Vallecas. The waiting list behind her has 40,000 names."),
         Option("Let the court order stand", "The law is the law. It will be on every phone in the country.",
                (), 0, -2.5, 2, 3, {"interior_minister": 8, "employers": 4, "housing_movement": -14},
                {"national": 3, "neighbours": -4}, "It took eleven minutes. The video has been watched six million times.")),
        Option("", "", (), 0, -2.0, -1, -1, {"housing_movement": -8, "interior_minister": -6},
               outcome="Nobody at La Moncloa answered. The police went in at dawn and learned the policy from the radio."),
        lambda m, p: m.market_rent_index > 102.5, 1.3, scene="street"),
    Dilemma(
        "landlords", "The owners strike back",
        "Since the pause on evictions, new long-term listings have dropped by a third in Madrid and Barcelona. "
        "Small owners say they are being asked to provide the welfare state.",
        (("employers", "My mother rents out one flat. That is her pension. You have made her afraid of her own tenant."),
         ("housing_movement", "They hid the flats, not the problem. Do not blink now.")),
        (Option("Insure small owners against missed rent", "The state covers unpaid rent for people with one or two flats.",
                (("regions", True, 1.2, 1.0),), 3, 1.0, 1, 1, {"employers": 9, "housing_movement": 2},
                outcome="The guarantee opened on a Tuesday. Listings stopped falling the next month."),
         Option("End the pause", "Give the market back its rules and take the anger in one go.",
                (("planning", True, None, 1.0),), 5, -1.5, 1, 1, {"employers": 10, "housing_movement": -16},
                {"national": 3, "common": -4}, "Courts resumed evictions. Tents appeared outside the Ministry of Housing."),
         Option("Tax homes left empty", "If a flat has no tenant and no owner, somebody should pay for that.",
                (("wealth_tax", True, 0.3, 1.0),), 7, 0.5, -3, 0, {"employers": -10, "housing_movement": 10, "bank_chair": -6},
                {"national": -5, "common": 5}, "The register of empty homes turned out to be eleven years old. Building a new one takes time.")),
        Option("", "", (), 0, -1.0, 0, 0, {"employers": -7},
               outcome="Listings kept falling. Nobody claimed the policy as their own."),
        follow_only=True, scene="street"),
    Dilemma(
        "factory", "The plant in Figueruelas",
        "A car maker will choose this week where to build its new electric model. If it is not Zaragoza, 5,300 people lose their jobs "
        "there. Unemployment is {unemployment}%. The company would like to hear a number.",
        (("industrial_unions", "I have buried two factories. The managers always say it was close."),
         ("technocrat_baron", "Pay them once and there will be a queue outside your door by Monday.")),
        (Option("Match the offer from Slovakia", "Pay €1.8bn, with a promise of jobs in writing.",
                (("industry", True, None, 1.0),), 5, 1.5, -1, 0, {"industrial_unions": 13, "technocrat_baron": -9, "core_envoy": 3},
                outcome="The first line opens in two years. The contract is 340 pages long and Marcos Ortega has read all of it.", follow_up="plant_audit", follow_in=9),
         Option("Offer training, not cash", "Tell workers the state backs them, whoever owns the plant.",
                (("universities", True, 1.0, 1.0),), 3, -0.5, 1, 0, {"industrial_unions": -4, "tech_ceo": 5, "technocrat_baron": 5},
                outcome="The company chose Bratislava. The training centre in Zaragoza has 1,900 people on its first course."),
         Option("Cut the tax bill for every firm", "No special favours. Make Spain cheaper for all of them.",
                (("corporate_tax", False, 1.5, 1.0),), 6, -0.5, -1, 0, {"employers": 11, "industrial_unions": -8, "brussels": -4},
                {"national": 4, "common": -5}, "The plant stays, for now. So does the hole in next year's accounts.")),
        Option("", "", (), 0, -2.0, -1, 0, {"industrial_unions": -12},
               outcome="The company announced Bratislava at noon. Your office found out from the regional president."),
        lambda m, p: m.unemployment_rate > 0.095, scene="market"),
    Dilemma(
        "plant_audit", "What the subsidy bought",
        "Auditors are back from Figueruelas. The line is on schedule, but a third of the promised jobs are temporary agency contracts.",
        (("service_unions", "They hired through three agencies with the same address. I have been to it. It is a mailbox."),
         ("employers", "They will make those jobs permanent when the orders arrive. Humiliate them and they will not be there.")),
        (Option("Ask for part of the money back", "The contract allows it. Other investors will be watching.",
                (("labour_inspection", True, None, 1.0),), 4, 1.5, 0, 2, {"service_unions": 10, "employers": -8},
                outcome="€210m came back with a letter from the company's lawyers and no signature from its president."),
         Option("Give them another year", "Protect the plant and the relationship.",
                (), 1, -1.0, 1, -1, {"employers": 7, "service_unions": -9},
                outcome="The year was granted. A union banner now hangs opposite the gate."),
         Option("Write job quality into every subsidy", "Fix the rule, not only the case.",
                (("temporary_contracts", True, None, 0.5),), 5, 1.0, -1, 2, {"service_unions": 8, "labour_minister": 8, "employers": -5},
                outcome="Lucía Ferrer drafted the clause that evening. She had been carrying it in her bag for a year.")),
        Option("", "", (), 0, -1.5, 0, -2, {"service_unions": -8},
               outcome="The audit leaked. The headline had the word 'mailbox' in it."),
        follow_only=True, scene="market"),
    Dilemma(
        "hospital", "The corridor in Málaga",
        "A nurse has published photographs of 31 patients on beds in a hospital corridor. One of them died there on Sunday. "
        "Regional governments run the hospitals. People are looking at you.",
        (("welfare_minister", "I can send field teams tonight. I cannot send doctors who do not exist."),
         ("regional_baron", "Health belongs to the regions. Send the money, not a minister with cameras.")),
        (Option("Send €4bn to hospitals", "An emergency credit, starting this month.",
                (("healthcare", True, 4.0, 1.0),), 6, 2.0, 0, 1, {"welfare_minister": 13, "technocrat_baron": -8, "economy_minister": -6, "pensioners": 6},
                outcome="The corridor was empty in nine days. Martín Vidal asked which year you intend to stop."),
         Option("Send money to the regions, with conditions", "They get funds if they publish waiting times.",
                (("regions", True, 2.5, 1.0),), 5, 0.5, 0, 2, {"regional_baron": -2, "welfare_minister": 3, "horizon_whip": 3},
                {"basque": 2, "catalan": 2}, "Eleven regions published their figures. Six are arguing about the word 'waiting'."),
         Option("Order an inquiry", "Find out what happened before paying for it.",
                (), 1, -2.0, 0, 3, {"welfare_minister": -7, "court_president": 4},
                outcome="The inquiry will report in six months. The nurse has been suspended by her region.", follow_up="nurse", follow_in=4)),
        Option("", "", (), 0, -3.0, -2, -1, {"welfare_minister": -12, "pensioners": -7},
               outcome="On the third day Sofía León went to Málaga without telling you. She was applauded."),
        scene="hospital"),
    Dilemma(
        "nurse", "The nurse who took the photographs",
        "The inquiry confirms every detail in the photographs. It also finds that the nurse broke patient confidentiality. "
        "Her union has called a strike in her name.",
        (("welfare_minister", "She did in one afternoon what we failed to do in a year."),
         ("court_president", "I will say only that a law on whistleblowers has been missing for some time.")),
        (Option("Pass a law to protect whistleblowers", "It covers nurses. It will also cover people inside your own government.",
                (("anti_corruption", True, None, 1.0),), 6, 2.0, -3, 5, {"court_president": 9, "oldguard_baron": -8, "welfare_minister": 7},
                outcome="She came to the signing and stood at the back. You were asked who will be the first to use it against you."),
         Option("Ask the region to reinstate her", "Quietly, by telephone.",
                (), 2, 0.5, 1, 0, {"welfare_minister": 4, "regional_baron": -4},
                outcome="She is back at work. Nobody has announced why."),
         Option("Respect the disciplinary process", "Patients have rights too.",
                (), 0, -2.0, 1, 2, {"welfare_minister": -8, "interior_minister": 4},
                outcome="She was dismissed on a Thursday. The strike started on the Friday.")),
        Option("", "", (), 0, -2.0, 0, -1, {"welfare_minister": -5}, outcome="The strike went ahead. Surgeons marched with porters."),
        follow_only=True, scene="hospital"),
    Dilemma(
        "boats", "Six hundred people at sea",
        "A fishing boat with six hundred people on board is drifting south of El Hierro. Two merchant ships are nearby and refuse to act "
        "without orders. The Canary Islands say their centres are full.",
        (("islands_whip", "We will pull them out of the water because that is what we do. Then I will ask you where the other sixteen regions are."),
         ("national_whip", "Every rescue is an advertisement for the next boat. You know what our voters think.")),
        (Option("Rescue them and share them out", "Regions must each take in a share. Some will refuse on television.",
                (("migration", True, None, 0.5),), 7, 0.0, -2, 3, {"islands_whip": 14, "national_whip": -13, "south_whip": 5},
                {"islands": 7, "national": -7, "south": 3, "common": 3}, "All six hundred were landed alive. Three regional presidents called you a coward, in writing."),
         Option("Rescue them and process claims on the islands", "Faster decisions, and faster returns.",
                (("administration", True, 0.8, 1.0),), 4, 0.5, 1, 0, {"islands_whip": -8, "interior_minister": 7, "national_whip": 2},
                {"islands": -5}, "They were landed at La Restinga, population 600. The school is now a dormitory."),
         Option("Ask Morocco to take the boat back", "It can be done by tonight, at a price you will hear about later.",
                (), 5, 0.0, 0, -6, {"south_envoy": 8, "national_whip": 9, "islands_whip": -4},
                {"national": 5, "common": -6, "neighbours": -5}, "The boat was towed south. A reporter has the coordinates.", "coordinates", 5)),
        Option("", "", (), 0, -2.5, -2, -6, {"islands_whip": -15, "interior_minister": -5}, {"islands": -6},
               "Fishermen from El Hierro went out by themselves. They reached the boat before the state did."),
        lambda m, p: _calendar(m) in range(5, 12), 1.1, scene="sea"),
    Dilemma(
        "coordinates", "The coordinates",
        "A newspaper will publish the position of the boat on the night you asked Morocco to act. It was inside the Spanish rescue zone.",
        (("chief_staff", "They have the log and the recording. They are asking for a comment by six."),
         ("interior_minister", "My officers followed an order. I would like it to be clear whose.")),
        (Option("Admit it and publish the record", "Give them the truth before they print it.",
                (), 6, -2.5, -3, 7, {"court_president": 9, "chief_staff": 5, "interior_minister": 4},
                outcome="It was the worst day of the year. It lasted one day."),
         Option("Say it was an operational decision", "It is not a lie. It has a minister's name on it.",
                (), 3, -1.0, -8, -5, {"interior_minister": -22},
                outcome="Álvaro Santos did not come to the Council of Ministers on Tuesday."),
         Option("Refuse to comment", "Security matters are not discussed.",
                (), 1, -3.0, -1, -5, {"chief_staff": -4},
                {"islands": -4}, "They printed your refusal in larger type than the coordinates.")),
        Option("", "", (), 0, -4.0, -3, -7, {"interior_minister": -10}, outcome="At six there was no comment. At seven there was a front page."),
        follow_only=True, scene="sea"),
    Dilemma(
        "bills", "The electricity bill",
        "The average household bill has gone up again and it is about to get cold. Inflation is at {inflation}%. "
        "Two power companies announced record dividends in the same week.",
        (("pensioners", "Carmen in Ourense wears her coat at the kitchen table. She is not a metaphor. I can give you her number."),
         ("economy_minister", "If we pay part of every bill, we also pay part of the bill for heated swimming pools.")),
        (Option("Pay part of everyone's bill", "Quick, popular and expensive.",
                (("energy_support", True, 3.0, 1.0),), 4, 2.0, 0, 0, {"pensioners": 11, "economy_minister": -8, "brussels": -5},
                outcome="The discount appeared on the January bill, with the government's logo. Brussels noticed the logo."),
         Option("Tax the dividends to pay for it", "Take from the power companies and the banks behind them.",
                (("energy_support", True, 2.0, 1.0), ("bank_levy", True, 1.0, 1.0)), 7, 2.0, -3, 0,
                {"pensioners": 9, "bank_chair": -13, "infra_ceo": -11, "common_whip": 7}, {"common": 5, "national": -4},
                "Shares fell four per cent. The companies say they will see you in court."),
         Option("Build our way out", "More sun and wind. The bill falls later.",
                (("renewables", True, None, 1.0),), 4, -1.0, 1, 1, {"infra_ceo": 11, "pensioners": -8, "galicia_whip": -4},
                outcome="Forty permits were signed in a week. The first turbine turns in twenty months. Winter is in two.")),
        Option("", "", (), 0, -2.5, 0, 0, {"pensioners": -10}, outcome="Regional television followed Carmen for a day. She was wearing her coat."),
        lambda m, p: _calendar(m) in (1, 2, 10, 11, 12) or m.headline_cpi_annual > 0.035, scene="market"),
    Dilemma(
        "bonds", "A bad auction",
        "The Treasury could not sell all its ten-year bonds this morning. Investors now ask {spread} points more than they ask Germany. "
        "The deficit is {deficit}% of GDP.",
        (("bank_chair", "I am a Spaniard and I am also a buyer. This morning only one of them raised a hand."),
         ("common_whip", "Yesterday there was money for the banks. Today there is none for buses. Explain that to a bus queue.")),
        (Option("Announce spending cuts tonight", "Take €6bn out of administration and public works.",
                (("administration", False, 2.0, 1.0), ("infrastructure", False, 4.0, 1.0)), 8, -2.5, -3, 1,
                {"bank_chair": 11, "brussels": 12, "economy_minister": 10, "infra_ceo": -10, "interior_minister": -7}, {"national": 3, "common": -5},
                "Spreads narrowed by Friday. So did the list of people who return your calls."),
         Option("Raise VAT by one point", "Broad, immediate and visible on every receipt.",
                (("vat", True, 1.0, 1.0),), 9, -4.0, -3, 0, {"brussels": 9, "retail_ceo": -11, "economy_minister": 6, "national_whip": -10}, {"national": -7},
                "It raised what you said it would. Rodrigo Valdés read your manifesto aloud in Congress."),
         Option("Tell markets they are wrong", "Growth will pay. Give an interview in English.",
                (), 3, 0.5, 1, -2, {"bank_chair": -8, "brussels": -9}, outcome="The interview was calm and clear. The next auction is in four weeks.", follow_up="bonds_again", follow_in=4)),
        Option("", "", (), 0, -1.5, -1, -2, {"bank_chair": -9, "brussels": -9}, outcome="Silence is also a signal. Investors added eleven points to it."),
        lambda m, p: m.fiscal.sovereign_spread_bps > 125, 1.8, scene="market"),
    Dilemma(
        "bonds_again", "The second auction",
        "Four weeks after your interview the Treasury goes back to the market. Investors ask {spread} points over Germany.",
        (("economy_minister", "I can sell them a plan or I can sell them the bonds at a discount. I would like the plan."),
         ("brussels", "A letter from you to the Commission this week is worth more than one from us to you next month.")),
        (Option("Sign a binding deficit plan", "Written targets, checked every quarter by Brussels.",
                (("fiscal_rule", True, None, 1.0),), 6, -1.5, -1, 1, {"brussels": 15, "economy_minister": 9, "welfare_minister": -9}, {"common": -4, "basque_left": -4},
                "The plan has a graph. The line goes down. It is now your line."),
         Option("Borrow from Spanish savers", "A patriotic bond with a good rate, sold at the post office.",
                (("administration", True, 0.8, 1.0),), 4, 1.5, 0, 0, {"bank_chair": -7, "pensioners": 6},
                outcome="There were queues at the post office. The banks lost deposits and sent a polite note.")),
        Option("", "", (), 0, -2.0, -2, -3, {"brussels": -10, "economy_minister": -10}, outcome="The auction was covered, barely. Martín Vidal said the word 'resign' to a wall."),
        follow_only=True, scene="market"),
    Dilemma(
        "drought", "The reservoirs",
        "Reservoirs in the south are at a fifth of their capacity. Hotels and strawberry farms want the same water, and Doñana needs it too. "
        "You can only decide this once this year.",
        (("south_whip", "You can drink wine for a week in Jerez. Strawberries cannot."),
         ("levant_whip", "The river does not have a party card, Prime Minister. It has a level.")),
        (Option("Build desalination plants", "Water in two years, and a bill now.",
                (("infrastructure", True, 3.0, 1.0),), 4, 0.5, 0, 1, {"levant_whip": 6, "south_whip": 7, "infra_ceo": 8, "technocrat_baron": -6}, {"south": 3, "levant": 2},
                "Three sites were chosen. Two of them are in towns that did not ask."),
         Option("Ration water for farms", "Protect the cities and the wetlands.",
                (), 5, -0.5, -1, 3, {"south_whip": -15, "levant_whip": 10}, {"south": -8, "levant": 5, "national": -2},
                "Tractors closed the motorway at Lepe. Storks were seen in Doñana again."),
         Option("Compensate the farmers who stop", "Pay them not to plant this year.",
                (("regions", True, 1.5, 1.0),), 4, 0.5, 0, 0, {"south_whip": 9, "economy_minister": -5}, {"south": 4},
                "Eight thousand farms took the money. Somebody in Murcia claimed for a car park.")),
        Option("", "", (), 0, -1.5, 0, -1, {"south_whip": -9, "levant_whip": -7}, {"south": -3, "levant": -3}, "The wells were dug at night, without permits. There are nine hundred of them."),
        lambda m, p: _calendar(m) in (5, 6, 7, 8, 9), 1.0, scene="sea"),
    Dilemma(
        "generation", "A generation at the airport",
        "Forty thousand people under 30 left Spain in the last year. Youth unemployment is {youth}%. A video of a doctor packing for "
        "Dublin has been seen more often than your last speech.",
        (("service_unions", "They did everything we told them to do. Then we told them there was nothing here."),
         ("tech_ceo", "I would hire half that plane. I cannot pay Dublin salaries with Spanish payroll costs.")),
        (Option("Pay half their first-year contributions", "Cheaper to hire, if you are under 30.",
                (("youth_jobs", True, 2.0, 1.0),), 4, 1.5, 0, 0, {"service_unions": 6, "tech_ceo": 8, "employers": 6},
                outcome="Ninety thousand contracts in the first quarter. Nobody knows yet how many would have happened anyway."),
         Option("Raise the minimum wage", "Tell them work here is worth something.",
                (("minimum_wage", True, 70, 1.0),), 5, 1.5, -2, 0, {"service_unions": 13, "employers": -13}, {"national": -3, "common": 4},
                "Payslips changed in the first week of the month. So did some opening hours."),
         Option("Fund grants and laboratories", "Give the doctor a reason to unpack.",
                (("research", True, 1.5, 1.0),), 3, 0.0, 1, 0, {"tech_ceo": 10, "service_unions": -4},
                outcome="She stayed in Dublin. Her sister applied for one of the grants.")),
        Option("", "", (), 0, -1.5, 0, 0, {"service_unions": -8}, outcome="The doctor posted a second video. It was filmed in the rain and she looked happy."),
        lambda m, p: m.youth_unemployment_rate > 0.20, scene="street"),
    Dilemma(
        "donor", "The donor's nephew",
        "A company that won €40m in public contracts belongs to the nephew of your party's treasurer. The bids were the lowest. "
        "A journalist has the family tree and will call you tomorrow.",
        (("oldguard_baron", "Everything was legal. If you apologise for legal things, where do you stop?"),
         ("court_president", "I do not give advice. I read newspapers like everybody else.")),
        (Option("Suspend the treasurer and open the books", "It will hurt you more than it will hurt him.",
                (("anti_corruption", True, None, 1.0),), 7, 1.0, -7, 8, {"oldguard_baron": -18, "court_president": 10, "chief_staff": 4},
                outcome="He left by the garage. Four mayors have stopped answering the party telephone."),
         Option("Publish the contracts and defend them", "They were the lowest bids. Show it.",
                (), 4, -1.0, 1, 1, {"oldguard_baron": 5}, outcome="The documents were clean. The word 'nephew' trended for five days."),
         Option("Call the newspaper's owner", "He has asked you for a favour before.",
                (), 3, 0.5, 2, -4, {"oldguard_baron": 8, "retail_ceo": 5}, outcome="The story did not appear. The journalist resigned and took her notes with her.", follow_up="notes", follow_in=6)),
        Option("", "", (), 0, -3.0, -1, -5, {"court_president": -5}, outcome="You were 'not available for comment'. The family tree took up two pages."),
        lambda m, p: m.month_tick > 5, 0.8, scene="court"),
    Dilemma(
        "notes", "Her notes",
        "The journalist who resigned has started her own site. The first story is about the nephew. The second one is about the call you made.",
        (("chief_staff", "She has the date, the time and the length of the call. Four minutes and ten seconds."),
         ("opposition_leader", "I will ask you one question on Wednesday. You already know which.")),
        (Option("Tell Congress the truth", "Yes, I called. It was wrong.",
                (), 8, -3.0, -2, 6, {"court_president": 8, "opposition_leader": 4, "chief_staff": 5},
                outcome="The chamber was quiet for longer than you had expected. Then everybody shouted."),
         Option("Deny it", "It is her word against yours.",
                (), 2, -1.0, 1, -10, {"chief_staff": -14, "opposition_leader": -8},
                outcome="You denied it on Wednesday. Elena Navarro asked for a week off on Thursday.")),
        Option("", "", (), 0, -4.5, -4, -9, {"chief_staff": -10}, outcome="On Wednesday your seat was empty. Cameras stayed on it for the whole session."),
        follow_only=True, scene="court"),
    Dilemma(
        "partner", "A price for fifty-two votes",
        "Raíz Nacional wants something in writing before the next vote. Without their 52 seats you hold 133 of 350.",
        (("national_whip", "We put you in that chair. My people would like to see something for it, and I do not mean a dinner."),
         ("labour_minister", "Every time you say yes to him, three regional parties cross my name off their list.")),
        (Option("Give them a tax cut", "Take one point off income tax. Their voters and yours will notice.",
                (("income_tax_workers", False, 1.0, 1.0),), 4, 1.5, 0, 0, {"national_whip": 13, "economy_minister": -9, "labour_minister": -5}, {"national": 7, "common": -3},
                "Rodrigo Valdés announced it before you did."),
         Option("Give them fewer transfers to the regions", "One country, one treasury. The Basques and Catalans will not forget.",
                (("regions", False, 3.0, 1.0),), 4, -1.0, -1, -1, {"national_whip": 15, "regional_baron": -17, "catalan_whip": -14, "horizon_whip": -12}, {"national": 9, "basque": -8, "catalan": -8, "horizon": -7},
                "You have 185 votes, on paper. You also have no other friends."),
         Option("Tell them no", "Try to govern with a different majority every week.",
                (), 2, 1.0, 1, 1, {"national_whip": -14, "labour_minister": 9, "regional_baron": 5}, {"national": -9, "basque": 3, "catalan": 3, "social": 4},
                "He smiled and left his coffee untouched. The Basque delegation called twenty minutes later.")),
        Option("", "", (), 0, 0.0, -1, 0, {"national_whip": -10}, {"national": -6}, "He waited in the corridor for forty minutes. He counted them for the press."),
        lambda m, p: m.month_tick >= 2 and p.blocs["national"].support < 62, 1.2),
    Dilemma(
        "catalonia", "The trains stopped again",
        "For the third time this month every commuter train around Barcelona has stopped. 400,000 people walked along the tracks. "
        "The Catalan parties want control of the network.",
        (("horizon_whip", "My grandmother walked on those tracks yesterday. She is 81. She asked me whose trains they are."),
         ("national_whip", "First the trains, then the taxes, then the flag. You know where this line ends.")),
        (Option("Hand over the trains", "Control and money pass to the Generalitat.",
                (("regions", True, 2.0, 1.0),), 7, 0.0, -2, 0, {"horizon_whip": 17, "catalan_whip": 13, "national_whip": -16}, {"horizon": 10, "catalan": 9, "national": -9},
                "The new logo went up in a week. The old signals are still behind it."),
         Option("Invest and keep control", "€3bn for tracks and signals, run from Madrid.",
                (("infrastructure", True, 3.0, 1.0),), 4, 0.5, 0, 0, {"horizon_whip": 2, "infra_ceo": 9, "economy_minister": -5}, {"horizon": 1, "national": 2},
                "The work starts at night. For two years it will make the trains worse."),
         Option("Dismiss the head of the railway", "Somebody has to go.",
                (), 1, 0.5, 0, -1, {"horizon_whip": -7}, {"horizon": -3}, "He was an engineer and had warned about this in March. The memo is now public.")),
        Option("", "", (), 0, -2.0, 0, -1, {"horizon_whip": -13, "catalan_whip": -7}, {"horizon": -7, "catalan": -4}, "On the fourth day they walked again. This time they had brought banners."),
        scene="street"),
    Dilemma(
        "flood", "The night of the water",
        "A year of rain fell on Valencia in eight hours. There are eleven dead and forty missing. The regional government asked for help "
        "late, and in the wrong form. The army is ready to leave.",
        (("levant_whip", "People are on their roofs. I do not care whose stamp is missing."),
         ("interior_minister", "If we take command without a request, we also take the blame for tomorrow morning.")),
        (Option("Take command now", "Send the army and pay for the damage. Argue about powers later.",
                (("infrastructure", True, 2.5, 1.0),), 5, 4.0, 1, 1, {"levant_whip": 17, "interior_minister": -3}, {"levant": 10, "social": 3},
                "The first soldiers arrived at 3.40. An old man in Paiporta would not let go of one of them."),
         Option("Offer everything and wait for the request", "Respect the regional government's powers.",
                (("regions", True, 1.5, 1.0),), 1, -4.0, 0, -3, {"levant_whip": -16, "regional_baron": 5}, {"levant": -9},
                "The request arrived at noon. You went to Paiporta on Sunday. They threw mud.")),
        Option("", "", (), 0, -7.0, -5, -7, {"levant_whip": -25, "interior_minister": -8}, {"levant": -15}, "Volunteers walked there from the city with brooms. There were thousands of them, and not one minister."),
        lambda m, p: _calendar(m) in (9, 10, 11), 0.8, scene="sea"),
    Dilemma(
        "pensioners_march", "White hair on the Gran Vía",
        "Two hundred thousand pensioners filled the centre of Madrid. Their real income is {retiree} compared with the day you took office. "
        "The reserve fund holds €{fund}bn.",
        (("pensioners", "We are not asking for a present. We are asking for the thing we already paid for."),
         ("housing_movement", "I love my grandfather. He owns two flats and gets a rise every year. I am 29 and I share a bathroom with four people.")),
        (Option("Raise pensions by 3%", "It will never come down again.",
                (("pensions", True, 45, 1.0),), 5, 2.0, -1, 0, {"pensioners": 15, "economy_minister": -10, "brussels": -7, "housing_movement": -4},
                outcome="Antonio Ruiz kissed the document. Martín Vidal looked at the ceiling."),
         Option("Tell them the fund is empty", "Say what no Prime Minister has said, and start a reform.",
                (("retirement_age", True, 0.5, 1.0),), 9, -4.5, -3, 3, {"pensioners": -17, "brussels": 12, "economy_minister": 10, "industrial_unions": -11}, {"common": -6, "social": -5},
                "Economists called it brave. That is the word they use for things that end careers."),
         Option("Promise to protect what they have", "No rise and no cut. Put it in writing.",
                (), 2, 0.0, 0, 0, {"pensioners": 2}, outcome="They folded the banners carefully, to use them again.")),
        Option("", "", (), 0, -2.5, 0, 0, {"pensioners": -13}, outcome="They came back a week later. There were more of them and they had brought grandchildren."),
        lambda m, p: m.month_tick > 7, scene="street"),
    Dilemma(
        "strike", "No trains, no bins, no schools",
        "The unions have called a general strike in three weeks. They say workers have lost buying power while prices rose {inflation}% in a year.",
        (("industrial_unions", "I do not want it. It costs my people a day's pay. Give me something I can take to them."),
         ("employers", "If a strike works once, you will have one every spring.")),
        (Option("Sit down and sign a wage deal", "Wages rise with prices. Employers will want something back.",
                (("wage_pact", True, None, 1.0), ("minimum_wage", True, 35, 1.0)), 7, 1.5, 0, 1, {"industrial_unions": 13, "service_unions": 8, "employers": -6, "central_banker": 3},
                outcome="It was signed at 4.50 in the morning. Everybody in the photograph looks defeated, so it may last."),
         Option("Let the strike happen", "Most people will go to work.",
                (), 2, -2.0, 0, 0, {"industrial_unions": -14, "service_unions": -12, "employers": 9}, {"national": 3, "common": -5},
                "Both sides published their figures. If you add them, 104% of the country was somewhere."),
         Option("Order minimum services at 80%", "Legal, probably. A strike that nobody notices.",
                (), 3, -2.0, 1, -5, {"industrial_unions": -18, "court_president": -7, "interior_minister": 5}, {"national": 4, "common": -8},
                "The court ruled against you in the spring. By then everybody had been to work.")),
        Option("", "", (), 0, -3.0, -2, -1, {"industrial_unions": -13, "employers": -5}, outcome="The strike closed the country for a day. You watched it from an empty Congress."),
        lambda m, p: p.stakeholders["industrial_unions"].ideological_satisfaction < 2 and m.month_tick > 8, 1.4, scene="street"),
    Dilemma(
        "ports", "An offer from Beijing",
        "A Chinese operator would pay €2bn for a 40-year stake in the port of Valencia. Your allies have asked, politely, whether you are serious.",
        (("china_envoy", "It is a port. Ships arrive and ships leave. We only want them to arrive more often."),
         ("us_envoy", "We would never tell a friend what to do. We would only remember what the friend did.")),
        (Option("Accept", "Money and cranes now. A colder phone line with Washington.",
                (("infrastructure", True, 2.0, 1.0), ("industry", True, None, 0.5)), 4, 0.0, -1, -1, {"china_envoy": 17, "us_envoy": -17, "brussels": -8, "levant_whip": 4},
                outcome="The first crane arrived fully assembled. It took up the whole ship."),
         Option("Refuse and ask Brussels to match it", "Europe says it wants strategic autonomy. Send the invoice.",
                (), 4, 0.5, 0, 1, {"china_envoy": -11, "us_envoy": 9, "brussels": 5, "core_envoy": 5},
                outcome="Brussels has formed a working group. The Chinese offer went to Piraeus."),
         Option("Offer a smaller stake with a veto", "Try to please everybody.",
                (("industry", True, None, 0.5),), 5, 0.0, 0, 0, {"china_envoy": 4, "us_envoy": -5, "brussels": -2},
                outcome="The contract has a clause that lets you say no. Nobody agrees on what it says.")),
        Option("", "", (), 0, -0.5, 0, 0, {"china_envoy": -7, "us_envoy": -2}, outcome="The offer expired. The envoy left a fountain pen as a souvenir."),
        lambda m, p: m.month_tick > 10, 0.8, scene="sea"),
    Dilemma(
        "ai_layoffs", "Four thousand letters",
        "A telephone company sent 4,000 dismissal letters this morning. An automatic system wrote them and sent eleven to people who had died. "
        "Other companies are watching how you react.",
        (("tech_ceo", "The letters were a mistake. The decision was not. It is coming to every office in Europe."),
         ("labour_minister", "My mother answered phones for thirty years. Tell me what she should retrain as at 58.")),
        (Option("Pay for retraining", "A large programme for the people whose jobs change.",
                (("universities", True, 1.5, 1.0),), 4, 0.5, 1, 0, {"labour_minister": 7, "tech_ceo": 7, "service_unions": 3},
                outcome="The first course has 600 places and 9,000 applications."),
         Option("Make dismissals dearer", "A company that saves on people pays for people.",
                (("firing_cost", True, 4, 1.0),), 6, 1.5, -1, 0, {"labour_minister": 12, "service_unions": 11, "tech_ceo": -13, "employers": -9}, {"national": -3, "common": 5},
                "The company withdrew 1,500 letters. It also stopped hiring."),
         Option("Bet on the technology", "If it is coming anyway, let it be built here.",
                (("digital", True, None, 1.0),), 5, -1.5, 0, 0, {"tech_ceo": 13, "service_unions": -10, "labour_minister": -8},
                outcome="A data centre will open near Zaragoza with 140 jobs, all of them very good.")),
        Option("", "", (), 0, -1.5, 0, 0, {"labour_minister": -9, "service_unions": -7}, outcome="The son of one of the eleven read the letter aloud on breakfast television."),
        lambda m, p: m.month_tick > 14, 0.9, scene="office"),
    Dilemma(
        "tourists", "The city that is full",
        "Residents of Palma and Barcelona are blocking hotel entrances with suitcases. Tourism brings record income. Rents are up {rent}% since you took office.",
        (("housing_movement", "On my street there are nine key boxes and one neighbour. He is moving in March."),
         ("retail_ceo", "One in eight Spanish pay packets comes from the people you want to send home.")),
        (Option("Close illegal tourist flats", "Inspectors and fines. Many owners vote.",
                (("tourist_lets", True, None, 1.0),), 6, 1.5, -1, 1, {"housing_movement": 14, "retail_ceo": -10, "employers": -6}, {"common": 3, "horizon": 3},
                "Fourteen thousand listings disappeared from the platforms in a week. Some came back under new names."),
         Option("Tax the visitors", "Raise VAT on hotels and give the money to the cities.",
                (("vat_hospitality", True, 1.0, 1.0), ("regions", True, 1.0, 1.0)), 5, 0.5, 0, 0, {"retail_ceo": -11, "levant_whip": 6, "islands_whip": -5}, {"islands": -3, "horizon": 3},
                "The cities took the money and asked for the flats as well."),
         Option("Defend the industry", "These are jobs, and it is August.",
                (), 1, -1.0, 1, 0, {"retail_ceo": 10, "housing_movement": -12, "islands_whip": 4}, {"islands": 2, "neighbours": -4},
                "Occupancy reached 94%. In Palma a teacher is living in a caravan behind her school.")),
        Option("", "", (), 0, -1.5, 0, 0, {"housing_movement": -8, "retail_ceo": -3}, outcome="The suitcases stayed until September. So did the photographs."),
        lambda m, p: _calendar(m) in (4, 5, 6, 7, 8) and m.market_rent_index > 101.5, 1.1, scene="street"),
    Dilemma(
        "surplus", "Money you did not expect",
        "Tax receipts are better than forecast and the deficit is down to {deficit}% of GDP. For once people are coming to your office with ideas and not problems.",
        (("economy_minister", "Put it away. The next bad year has already been born, we have just not been introduced."),
         ("oldguard_baron", "Give it back. A voter with fifty euros in his hand remembers who put it there.")),
        (Option("Pay down debt", "Nobody will thank you until the next crisis.",
                (("fiscal_rule", True, None, 0.5),), 1, -1.0, 1, 2, {"economy_minister": 12, "brussels": 12, "oldguard_baron": -6},
                outcome="The Commission quoted you as an example. It was the least-read story of the week."),
         Option("Cut income tax by one point", "Give it to people who work.",
                (("income_tax_workers", False, 1.0, 1.0),), 3, 2.5, 1, 0, {"oldguard_baron": 11, "national_whip": 8, "welfare_minister": -8}, {"national": 4},
                "The average household gained €24 a month. Half of them say they did not notice."),
         Option("Put it into nurseries", "Free places from the age of one.",
                (("schools", True, 2.5, 1.0),), 3, 1.5, 0, 0, {"welfare_minister": 13, "economy_minister": -7, "labour_minister": 7}, {"social": 3, "neighbours": 3},
                "The first nursery opened in Parla. It has a waiting list, and the waiting list has a waiting list.")),
        Option("", "", (), 0, -0.5, 0, 0, {}, outcome="The money went where money goes when nobody decides."),
        lambda m, p: m.month_tick > 6 and m.annualized_deficit_to_gdp < 0.024, 1.4),
)}


def _french_dilemmas():
    from src.french.dilemmas import DILEMMAS as french
    return french


DILEMMAS = ByCountry(SPANISH_DILEMMAS, _french_dilemmas)


def facts(m: MacroState) -> Dict[str, str]:
    """Live figures for the text of a dilemma."""
    retired = m.cohorts[6].per_capita_real_disposable_index - 100
    return {
        "rent": number(max(0.0, m.market_rent_index - 100), ".0f"),
        "unemployment": number(100 * m.unemployment_rate, ".1f"),
        "youth": number(100 * m.youth_unemployment_rate, ".0f"),
        "inflation": number(100 * m.headline_cpi_annual, ".1f"),
        "spread": number(m.fiscal.sovereign_spread_bps, ".0f"),
        "deficit": number(100 * m.annualized_deficit_to_gdp, ".1f"),
        "fund": number(m.fiscal.pension_reserve_fund_bn, ".0f"),
        "retiree": (tr("{size:.1f}% higher", size=abs(retired)) if retired >= 0 else tr("{size:.1f}% lower", size=abs(retired))),
    }


@dataclass(frozen=True)
class Pledge:
    key: str
    label: str
    detail: str
    check: Callable[[MacroState, PoliticalState, set], bool]
    progress: Callable[[MacroState, PoliticalState, set], str]


# "ever:" marks a measure that was in force at some point, even if it was undone later.
TAX_RISES = {f"ever:{key}+" for key in ("income_tax_workers", "income_tax_high", "vat", "vat_food", "vat_hospitality", "payroll_tax")}

SPANISH_PLEDGES: Dict[str, Pledge] = {p.key: p for p in (
    Pledge("jobs", "Unemployment below 10%", "More than one in ten people who want a job cannot find one.",
           lambda m, p, done: m.unemployment_rate < 0.10, lambda m, p, done: f"now {100 * m.unemployment_rate:.1f}%"),
    Pledge("youth", "Youth unemployment below 22%", "Young people are leaving because they see no way in.",
           lambda m, p, done: m.youth_unemployment_rate < 0.22, lambda m, p, done: f"now {100 * m.youth_unemployment_rate:.1f}%"),
    Pledge("rents", "Rents up no more than 8% in four years", "Rents are rising faster than pay.",
           lambda m, p, done: m.market_rent_index < 108, lambda m, p, done: f"now {m.market_rent_index - 100:+.1f}%"),
    Pledge("homes", "A public housing law", "Congress has not passed one in fifteen years.",
           lambda m, p, done: "public_housing+" in done, lambda m, p, done: "in force" if "public_housing+" in done else "not passed"),
    Pledge("taxes", "No rise in income tax, VAT or contributions", "One rise, however small, breaks it.",
           lambda m, p, done: not done & TAX_RISES,
           lambda m, p, done: "broken" if done & TAX_RISES else "kept so far"),
    Pledge("deficit", "Deficit below 3% of GDP", "Brussels wants it. So do the markets.",
           lambda m, p, done: m.annualized_deficit_to_gdp < 0.03, lambda m, p, done: f"now {100 * m.annualized_deficit_to_gdp:.1f}%"),
    Pledge("pensioners", "Pensioners at least 4% better off", "In real terms, compared with today.",
           lambda m, p, done: m.cohorts[6].per_capita_real_disposable_index >= 104,
           lambda m, p, done: f"now {m.cohorts[6].per_capita_real_disposable_index - 100:+.1f}%"),
    Pledge("health", "€6bn a year more for the health service", "On top of today's €97bn.",
           lambda m, p, done: m.fiscal.spend_healthcare_bn >= 8.6, lambda m, p, done: f"now {12 * (m.fiscal.spend_healthcare_bn - 8.1):+.1f}bn"),
    Pledge("clean", "An independent anti-corruption office", "Your own party would rather you did not.",
           lambda m, p, done: "anti_corruption+" in done, lambda m, p, done: "in force" if "anti_corruption+" in done else "not created"),
)}


def _french_pledges():
    from src.french.dilemmas import PLEDGES as french
    return french


PLEDGES = ByCountry(SPANISH_PLEDGES, _french_pledges)
