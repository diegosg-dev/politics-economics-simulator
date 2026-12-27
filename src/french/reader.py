"""La grammaire des décisions en français, pour le lecteur intégré."""

import re

from src.game.translator import NUMBER, Grammar

from .instruments import plain


def _re(pattern: str) -> re.Pattern:
    return re.compile(plain(pattern))


_UP = (r"augment|hauss|relev|remont|mont(?:er|ez|ons)|accroî|accroi|accru|renforc|développ|cré(?:er|ons|ez|e\b|ation)|construi|bâti|lanc|investi|"
       r"dépens|consacr|alloue|débloqu|financ|doubl|tripl|protég|sout(?:en|ien)|aide|amélior|ajout|embauch|recrut|engag|ouvr|rouvr|instaur|introdui|"
       r"tax(?:er|ez|ons|e )|impos(?:er|ez|ons)|fai(?:re|sons|tes)|étend|généralis|accord|donn|vers(?:er|ez|ons)|plafonn|encadr|gel(?:er|ez|ons)|limit|bloqu|"
       r"interdi|contrôl|lutt|combatt|appliqu|rétabli|relanc|accélér|numéris|négoci|sign|adopt|vot(?:er|ez|ons)|régularis|légalis|index|revaloris|pay|"
       r"port(?:er|ez|ons)|fix(?:er|ez|ons)|pass(?:er|ez|ons)|met(?:tre|tez|tons) (?!fin)|prolong|sauv|plus d|davantage|un plan")
_DOWN = (r"baiss|rédui|diminu|supprim|abol|coup(?:er|ez|ons|e )|abaiss|allég|retir|enlev|ôt|arrêt|stopp|met(?:tre|tez|tons) fin|abrog|annul|"
         r"lev(?:er|ez|ons)|assoupl|affaibl|ralenti|ferm|moins|exonér|libéralis|dérégul|déréglement|économis|sabr|rogn|ramen|amput|dégraiss|divis|fin (?:de|des|du)\b")

FRENCH = Grammar(
    direction=re.compile(rf"\b(?:(?P<up>{plain(_UP)})|(?P<down>{plain(_DOWN)}))\w*"),
    reform_down=_re(r"\b(?:abrog|supprim|met(?:tre|tez|tons) fin|fin (?:de|du|des)\b|lev(?:er|ez|ons)\b|retir|annul|affaibl|assoupl|libéralis|déréglement|dérégul|"
                    r"ralenti|frein|ferm|abandonn|renonc|arrêt|stopp|abol|enlev|sort(?:ir|ons|ez))\w*"),
    reform_cut=_re(r"\b(?:baiss|rédui|diminu|moins|coup(?:er|ez|ons)|sabr|allég)\w*"),
    problem=_re(r"(?:tva|taxes?) (?:sur|de) (?:l'|les |le )?(?:essence|carburants?|électricité|énergie|gaz|chauffage)|\bessence|carburants?|cadeaux|niches|listes? d'attente|factures?|prix (?:de l'|du |des |de )?(?:électricité|énergie|gaz|essence|carburants?|gazole)|tarifs?|chômage|déserts? médicaux"),
    not_problem=_re(r"\baid|\bpay|\bpai|financ|consacr|subvention|compens|alloc|assurance|indemni|partiel|technique"),
    forbid=_re(r"^(?:interdi|gel|limit|plafonn|bloqu|encadr|stopp)"),
    small=_re(r"\b(?:légère?|modeste|petit(?!e enfance|es retraites)|progressi|un peu|graduel)\w*"),
    large=_re(r"\b(?:massi|énorme|gros|radical|ambitieu|drasti|vaste|majeur|géant|historique|choc|fortement|très|"
              r"grand(?!es? (?:fortunes?|villes?|entreprises|groupes|surfaces?|distribution|écoles?)|s travaux))\w*"),
    split=_re(r"[;!?\n]+|\.(?!\d)|,\s*(?!\d)|\s+(?:et|puis|mais|aussi|ainsi que|tandis que|en même temps que)\s+"),
    urgent=_re(r"\burgen(?!ces)|crise|immédiat|tout de suite|sans délai|sans attendre"),
    amount=re.compile(
        r"(?P<rel>\b(?:jusqu'à|jusqu'a|à|a|au niveau de|atteindre)\s+)?(?:(?P<by>\b(?:de|d'|par|avec)\s*))?(?P<euro>[€$]\s*)?" + NUMBER + r"\s*"
        r"(?P<unit>" + plain(r"milliards?(?: d'euros)?|mds?\b(?: ?€| d'euros)?|md€|millions?(?: d'euros)?|m€|k€|%|pour ?cents?|points?|euros?|€|années?|ans?\b|mois|jours?") + r")?"),
    targets=frozenset({"à", "a", "jusqu'à", "jusqu'a", "au niveau de", "atteindre"}),
    units={
        **dict.fromkeys(("milliard", "milliards", "milliard d'euros", "milliards d'euros", "md", "mds", "md€", "mds€", "md €", "mds €", "mds d'euros", "md d'euros"), "bn"),
        **dict.fromkeys(("million", "millions", "million d'euros", "millions d'euros", "m€"), "million"),
        "k€": "k", "pour cent": "%", "pourcent": "%", "pourcents": "%", "point": "points", "euro": "€", "euros": "€",
        **dict.fromkeys(("an", "ans", "année", "années", "annee", "annees"), "years"), "mois": "months", "jour": "days", "jours": "days",
    },
    word_numbers={
        "un demi-point": "0,5 point", "demi-point": "0,5 point", "un demi point": "0,5 point", "un point": "1 point", "un milliard": "1 milliard", "un an": "1 an",
        "deux": "2", "trois": "3", "quatre": "4", "cinq": "5", "six": "6", "sept": "7", "huit": "8", "neuf": "9", "dix": "10",
        "vingt": "20", "trente": "30", "cinquante": "50", "cent": "100",
    },
    context=_re(r"(?:parce qu|car|puisqu|comme|si|quand|lorsqu|pendant qu|afin|qui|que|ce|cela|ça|c'est|ils?|elles?|on|nous (?:sommes|avons)|"
                r"je (?:pense|crois|suis|sais)|notre|nos|les gens|s'il (?:te|vous) plaît|pour|avec|sans|grâce)\b"),
    keep_as_words=_re(r"semaine (?:de )?quatre jours|pour cent|pourcent"),
    double=_re(r"\bdoubl\w*"),
    triple=_re(r"\btripl\w*"),
    half=_re(r"\b(?:moitié|divis\w* par (?:deux|2))\b"),
    abolish=_re(r"^(?!.*(?:\d|postes?|emplois?)).*\b(?:supprim|abol|exonér|retir|enlev|élimin|abrog)\w*"),
    untaxed=_re(r"\bsans (?:tva|impôts?|taxes?)|exonér|(?:tva|taux) (?:à )?zéro|\bzéro (?:tva|impôt)"),
    of_gdp=_re(r"[\d.,]+\s*% du pib"),
    more_without_verb=_re(r"plan|programme|gratuit|nouve|universel|\d"),
    tax_noun=_re(r"tax"),
    inspections=_re(r"contrôl"),
    against={
        "planning": _re(r"durci|restrei|limit|interdi"),
        "working_week": _re(r"allong|rallong|augment|travailler plus|plus d'heures|(?:39|40) ?h|jours? fériés?"),
        "migration": _re(r"limit|restrei|stopp|arrêt|rédui|moins|expuls|durci|ferm|frein|contrôl|interdi|contre"),
        "renewables": _re(r"interdi|limit|stopp|gel|moratoire|contre"),
        "temporary_contracts": _re(r"autoris|facilit|flexib"),
        "fiscal_rule": _re(r"suspend|relâch|assoupl|laisser filer"),
        "nuclear": _re(r"sort(?:ir|ie|ons)"),
    },
)
