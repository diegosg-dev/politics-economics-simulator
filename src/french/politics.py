"""La vie politique française du jeu : partis, personnages, textes et circonscriptions.

Every party and person is fictional. The identifiers are those of the Spanish
game: "national" is the partner without ministers, "basque" the island party
that negotiates on its own terms, and so on.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Dict

from src.soft_layer.catalog import SPANISH_BILLS, BillDefinition, create_spanish_political_state
from src.i18n import is_president
from src.soft_layer.state import ParliamentaryBloc, PoliticalState, Presidency, StakeholderState

# id: name, short name, seats, support, colour, territory, demand
PARTIES = {
    "neighbours": ("Quartiers Debout", "QD", 6, 21, "#81355a", "", ""),
    "common": ("Place Commune", "PlC", 58, 29, "#bc397a", "", ""),
    "social": ("Alliance Sociale", "AS", 152, 32, "#d83c40", "", ""),
    "south": ("Midi Vivant", "Midi", 8, 33, "#ce6754", "Occitanie et Provence",
              "Entendre les saisonniers et les viticulteurs du Midi en commission"),
    "basque_left": ("Bretagne Solidaire", "BzhS", 9, 28, "#799923", "Bretagne",
                    "Associer les communes bretonnes au logement et aux services de soins"),
    "horizon": ("Outre-mer Avenir", "OMA", 16, 33, "#d99718", "Outre-mer",
                "Réserver un siège aux élus ultramarins dans le comité de suivi"),
    "galicia": ("Massif et Ruralités", "MR", 10, 38, "#56a8d7", "Massif central",
                "Publier une étude d’impact propre aux communes rurales"),
    "levant": ("Alpes Vertes", "AV", 7, 37, "#ec8439", "Alpes et vallée du Rhône",
               "Donner aux communes de montagne un droit de regard sur l’eau et les sols"),
    "basque": ("Corsica Avvene", "CA", 4, 47, "#11745b", "Corse",
               "Soumettre le texte à l’avis de l’Assemblée de Corse"),
    "catalan": ("Alsace-Moselle Unie", "AMU", 9, 41, "#159d9e", "Alsace et Moselle",
                "Négocier le calendrier avec Strasbourg et préserver le droit local"),
    "islands": ("Îles et Littoraux", "ÎL", 8, 51, "#8270a9", "Façades maritimes",
                "Chiffrer le surcoût des services sur les îles et le littoral"),
    "navarre": ("Ouest Modéré", "OM", 26, 60, "#35496f", "Grand Ouest",
                "Consulter les départements de l’Ouest avant de toucher à leurs ressources"),
    "government_core": ("Cap Républicain", "CR", 188, 76, "#226ac0", "", ""),
    "national": ("Nation et Racines", "N&R", 76, 56, "#6b5b3e", "", ""),
}

# id: name, role, faction, red lines
CAST = {
    "chief_staff": ("Hélène Marchand", "Directrice de cabinet", "Matignon", ["La continuité de l’État"]),
    "economy_minister": ("Étienne Vasseur", "Ministre de l’Économie et des Finances", "CR · aile budgétaire", ["Un déficit qui baisse chaque année", "Aucune dépense pérenne sans recette"]),
    "labour_minister": ("Nadia Ferhat", "Ministre du Travail", "CR · aile sociale", ["L’indexation des retraites", "La protection du CDI"]),
    "welfare_minister": ("Camille Rousselot", "Ministre de la Santé et de l’Éducation", "CR · aile sociale", ["Des budgets réels pour l’hôpital et l’école"]),
    "interior_minister": ("Olivier Santoni", "Ministre de l’Intérieur et de la Fonction publique", "CR · aile budgétaire", ["Les moyens de l’État", "Le respect de la Constitution"]),
    "technocrat_baron": ("Guillaume d’Arcy", "Président du groupe CR à l’Assemblée", "CR · aile budgétaire", ["Une trajectoire budgétaire crédible"]),
    "oldguard_baron": ("Monique Lambert", "Figure historique du groupe CR", "CR · aile sociale", ["Les retraites par répartition", "Les charges des petites entreprises"]),
    "regional_baron": ("Ange Poggioli", "Député corse, chef de file de Corsica Avvene", "Corsica Avvene", ["L’autonomie de la Corse", "Les dotations aux collectivités"]),
    "horizon_whip": ("Maëva Célestine", "Présidente du groupe Outre-mer Avenir", "Outre-mer Avenir", ["La vie chère outre-mer", "L’accès à l’eau potable"]),
    "catalan_whip": ("Luc Hartmann", "Négociateur d’Alsace-Moselle Unie", "Alsace-Moselle Unie", ["Le droit local", "Une collectivité d’Alsace de plein exercice"]),
    "basque_left_whip": ("Nolwenn Le Goff", "Cheffe de file de Bretagne Solidaire", "Bretagne Solidaire", ["Le logement des habitants à l’année", "Les libertés communales"]),
    "galicia_whip": ("Josiane Vidalenc", "Négociatrice de Massif et Ruralités", "Massif et Ruralités", ["Les services publics ruraux", "Les petites lignes de train"]),
    "islands_whip": ("Marine Tessier", "Déléguée d’Îles et Littoraux", "Îles et Littoraux", ["La continuité territoriale", "La pêche et le recul du trait de côte"]),
    "national_whip": ("Thierry Delcourt", "Président du groupe Nation et Racines", "Nation et Racines", ["L’autorité de l’État central", "La baisse des impôts"]),
    "south_whip": ("Magali Fabre", "Porte-parole de Midi Vivant", "Midi Vivant", ["Les travailleurs saisonniers", "Les déserts médicaux"]),
    "levant_whip": ("Mathieu Blanchet", "Délégué d’Alpes Vertes", "Alpes Vertes", ["Le partage de l’eau", "Les transports de montagne"]),
    "navarre_whip": ("Anne-Sophie Guérin", "Déléguée d’Ouest Modéré", "Ouest Modéré", ["Les finances des départements", "Les routes et les lycées de l’Ouest"]),
    "common_whip": ("Clara Benoît", "Présidente du groupe Place Commune", "Place Commune", ["Les conventions collectives", "Le logement social"]),
    "neighbours_whip": ("Karim Toumi", "Député de la gauche urbaine", "Quartiers Debout", ["Les expulsions", "Les droits des locataires"]),
    "industrial_unions": ("Didier Caron", "Dirigeant syndical de l’industrie et du public", "Syndicats", ["Les salaires réels", "Le CDI"]),
    "service_unions": ("Inès Moreau", "Dirigeante syndicale des services et des précaires", "Syndicats", ["Le chômage des jeunes", "Le poids des loyers"]),
    "employers": ("François-Xavier Delorme", "Président du patronat", "Entreprises", ["Un coût du travail prévisible", "Des règles stables"]),
    "infra_ceo": ("Pauline Sabatier", "PDG d’un groupe de travaux publics et d’énergie", "Entreprises", ["Des chantiers programmés", "Des autorisations rapides"]),
    "retail_ceo": ("Hugo Mercier", "Patron de la grande distribution", "Entreprises", ["La consommation des ménages", "Pas de taxe exceptionnelle"]),
    "bank_chair": ("Béatrice Chastaing", "Présidente d’une grande banque", "Finance", ["Les fonds propres des banques", "Un marché de la dette ordonné"]),
    "tech_ceo": ("Raphaël Nguyen", "PDG des télécoms et du numérique", "Entreprises", ["Le crédit d’impôt recherche", "Les talents étrangers"]),
    "brussels": ("Giulia Bianchi", "Représentante de la Commission européenne", "Zone euro", ["Les règles de déficit", "Les réformes structurelles"]),
    "central_banker": ("Henrik Weiss", "Gouverneur à la banque centrale européenne", "Zone euro", ["La stabilité des prix", "L’indépendance de la banque centrale"]),
    "us_envoy": ("Elizabeth Ward", "Ambassadrice des États-Unis", "Diplomatie", ["La taxe sur le numérique", "Les engagements de défense"]),
    "core_envoy": ("Matthias Keller", "Ambassadeur d’Allemagne", "Diplomatie", ["Le sérieux budgétaire", "Les chaînes automobiles"]),
    "china_envoy": ("Li Wei", "Ambassadeur de Chine", "Diplomatie", ["Les investissements portuaires", "L’accès au marché"]),
    "south_envoy": ("Samira El Mansouri", "Envoyée du Maghreb et de l’Afrique de l’Ouest", "Diplomatie", ["La coopération migratoire", "Le commerce agricole"]),
    "court_president": ("Geneviève Aubert", "Présidente du Conseil constitutionnel", "Institutions", ["L’urgence réelle des ordonnances", "La séparation des pouvoirs"]),
    "pensioners": ("Robert Gauthier", "Président du mouvement des retraités", "Société civile", ["Des retraites indexées sur les prix", "L’accès aux soins"]),
    "housing_movement": ("Louna Perrin", "Porte-parole du syndicat des jeunes locataires", "Société civile", ["Le poids des loyers", "La construction durable de logements"]),
    "opposition_leader": ("Julien Castel", "Chef de l’opposition", "Alliance Sociale", ["Un gouvernement qui rend des comptes", "L’équité entre territoires"]),
}

# The head of state, a character when the player is the Prime Minister.
PRESIDENT = ("Bertrand Kervella", "Président de la République", "Élysée", ["Le domaine réservé : l’Europe et les armées", "La stabilité des institutions"])

# Whom the player may send to Matignon when they are the President. "parties" is
# support gained or lost for as long as this person governs.
PRIME_MINISTERS = {
    "economy_minister": {
        "role": "Premier ministre", "title": "Le gestionnaire", "cohesion": 2.0,
        "detail": "Il rassure les marchés et le centre. La gauche n’en attend rien.",
        "parties": {"navarre": 5, "national": 3, "social": -4, "common": -4},
        "news": "Bercy traverse la Seine. « Je compterai chaque euro », promet le nouveau Premier ministre."},
    "welfare_minister": {
        "role": "Première ministre", "title": "L’aile sociale", "cohesion": 3.0,
        "detail": "Une voix de l’hôpital et de l’école. Une partie de la gauche peut s’abstenir, la droite nationale beaucoup moins.",
        "parties": {"social": 8, "common": 4, "horizon": 5, "national": -8},
        "news": "Elle a commencé sa première journée aux urgences de Laval, sans prévenir la presse, ou presque."},
    "interior_minister": {
        "role": "Premier ministre", "title": "La fermeté", "cohesion": -1.0,
        "detail": "Nation et Racines ne censurera pas un homme qui parle comme lui. Tous les autres y penseront.",
        "parties": {"national": 12, "social": -6, "common": -6, "horizon": -6, "navarre": -5},
        "news": "Son premier déplacement est pour un commissariat, le deuxième aussi."},
    "navarre_whip": {
        "role": "Première ministre", "title": "L’ouverture au centre", "cohesion": -4.0,
        "detail": "Ses 26 députés et les élus des territoires suivront. Votre propre parti voulait le poste.",
        "parties": {"navarre": 20, "islands": 8, "catalan": 7, "galicia": 7, "levant": 6, "south": 5, "national": -6},
        "news": "Le centre entre à Matignon. Cap Républicain applaudit d’une main."},
    "opposition_leader": {
        "role": "Premier ministre", "title": "La gauche à Matignon", "cohesion": -14.0,
        "detail": "152 députés changent de côté. Votre parti ne vous le pardonnera pas vite, la droite nationale jamais.",
        "parties": {"social": 28, "common": 8, "government_core": -14, "national": -24},
        "news": "Il a traversé la cour de l’Élysée à pied, sans sourire. Une page se tourne, personne ne sait laquelle."},
}

POSITIONS = {
    "president": "Matignon gouverne, je préside. Tenez-moi informé avant les journalistes, et nous nous entendrons très bien.",
    "chief_staff": "Laissez-moi réunir les ministres avant toute annonce. Je veux un calendrier que chacun puisse défendre.",
    "economy_minister": "Montrez-moi la recette qui paiera la deuxième année, pas seulement la première.",
    "labour_minister": "Pouvez-vous protéger l’indexation des retraites et empêcher qu’on remplace des CDI par de l’intérim ?",
    "welfare_minister": "Un budget gelé, c’est moins de consultations chaque année. Protégez le pouvoir d’achat des écoles et des hôpitaux.",
    "interior_minister": "Qui appliquera ces règles ? Mes préfectures ont besoin d’agents et d’une base légale claire.",
    "technocrat_baron": "Donnez-moi un plan chiffré avant la commission. Je ne demanderai pas au groupe de signer un chèque en blanc.",
    "oldguard_baron": "Nos maires ont promis des retraites sûres et des charges plus légères. Donnez-leur quelque chose à ramener chez eux.",
    "regional_baron": "Ajaccio connaît le coût de la mer mieux que Bercy. Laissez-nous vérifier vos chiffres avant de demander nos voix.",
    "horizon_whip": "La dernière fois que Paris a promis l’eau courante à Mayotte, on nous a envoyé des bouteilles. Qui s’en charge, cette fois ?",
    "catalan_whip": "Notre droit local a survécu à trois Républiques. Je tiens à ce qu’il survive à votre réforme.",
    "basque_left_whip": "À Douarnenez, une maison sur trois est fermée l’hiver. Donnez aux communes le pouvoir de loger ceux qui travaillent.",
    "galicia_whip": "Vos calculs supposent un bus toutes les dix minutes. Venez en Lozère et essayez d’aller chez le médecin sans voiture.",
    "islands_whip": "À Ouessant, tout arrive par bateau. Montrez-moi la ligne où vous comptez la traversée.",
    "national_whip": "Nous n’avons pas censuré votre gouvernement. Ce n’était pas un chèque en blanc pour arroser chaque région.",
    "south_whip": "Les vendanges finissent dans quelques semaines. De quoi vivent les familles entre deux contrats, à Béziers ?",
    "levant_whip": "Les stations tirent l’eau des villages pour faire de la neige. Il nous faut un plan avant tout nouveau permis.",
    "navarre_whip": "Vingt-six sièges, et nous lisons chaque ligne. Laissez les départements relire la partie sur leurs recettes.",
    "common_whip": "Inscrivez la négociation de branche dans la loi. Une photo avec le patronat ne convaincra pas mon groupe.",
    "neighbours_whip": "Une locataire expulsée vendredi ne peut pas attendre le programme de construction de l’an prochain.",
    "industrial_unions": "Il me faut des salaires qui suivent les prix et un vrai chemin vers le CDI.",
    "service_unions": "À quoi sert un emploi si le loyer en prend la moitié ? Commencez par les jeunes.",
    "employers": "Laissez aux entreprises un cycle complet d’embauches pour absorber une hausse du coût du travail.",
    "infra_ceo": "Publiez un calendrier des appels d’offres. Sinon mes équipes iront sur d’autres chantiers.",
    "retail_ceo": "Nos magasins vivent de ce que les ménages dépensent. Je veux voir l’effet sur les prix avant toute taxe.",
    "bank_chair": "Si la dette française baisse, le crédit se durcit. Dites-moi comment le Trésor compte se refinancer.",
    "tech_ceo": "Nous pouvons ouvrir un centre de recherche ici, si le crédit d’impôt ne change pas tous les ans.",
    "brussels": "Envoyez-moi une trajectoire crédible et des dates. Je peux plaider pour de la souplesse sur le calendrier.",
    "central_banker": "Ma mission est la stabilité des prix. Je peux parler des perspectives, pas négocier les taux.",
    "us_envoy": "Notre délégation souhaite des discussions séparées sur la taxe numérique et sur les achats de défense.",
    "core_envoy": "Nos industriels ont besoin de pièces livrées à l’heure. Vos projets de transport protègent-ils l’axe rhénan ?",
    "china_envoy": "Les investissements portuaires nous intéressent. Quel accès les opérateurs auront-ils une fois les travaux finis ?",
    "south_envoy": "Nous pouvons parler des visas si nos étudiants et nos agriculteurs sont entendus eux aussi.",
    "court_president": "Je ne peux pas vous conseiller sur une affaire en cours. Une ordonnance doit expliquer pourquoi la loi ne pouvait pas attendre.",
    "pensioners": "Les médicaments et les courses augmentent chaque année. Les pensions suivront-elles ?",
    "housing_movement": "Mes adhérents ont besoin de baux longs et payables. Combien de logements reviendront vraiment à la location ?",
    "opposition_leader": "Mes députés peuvent vous éviter de dépendre de Nation et Racines. Montrez d’abord le texte aux syndicats.",
}

# id: title, summary, text of the discovery if there is one
_BILLS = {
    "social_pact": ("Pacte social et salarial", "Un accord négocié sur les revenus échange la paix sociale contre des salaires et des prix prévisibles.", ""),
    "rent_cap": ("Loi d’urgence pour les locataires", "Plafonne la hausse des loyers sans réforme de l’offre. Le soulagement peut pousser des logements vers la location touristique.",
                 "Le cadastre constate moins de baux renouvelés et davantage de meublés de tourisme."),
    "housing_supply": ("Loi de relance de la construction", "Finance un programme lent de logements et récompense les collectivités qui coopèrent, plutôt que de geler les prix.", ""),
    "tech_compact": ("Loi numérique et recherche", "Accepte une transition un peu désordonnée pour gagner plus tard en productivité et en investissement privé.", ""),
    "fiscal_compact": ("Loi de programmation des finances publiques", "Une trajectoire de réduction du déficit inscrite dans la loi, pour ancrer la confiance des marchés.", ""),
    "energy_relief": ("Bouclier temporaire contre la vie chère", "Une aide immédiate sur l’énergie, avec un coût budgétaire temporaire et assumé.", ""),
    "inspection_reform": ("Réforme de l’inspection du travail", "Renforce les contrôles et réduit l’intérêt du travail dissimulé et des contrats courts à répétition.", ""),
    "pension_sustainability": ("Réforme de l’équilibre des retraites", "Introduit des facteurs de stabilité pour protéger le système, au prix de la colère des retraités.", ""),
    "green_grid_acceleration": ("Loi d’accélération des énergies propres", "Simplifie les chantiers d’énergie propre et de réseau, pour dépendre moins des hydrocarbures importés.", ""),
}


def _bill(key: str) -> BillDefinition:
    title, summary, clue = _BILLS[key]
    original = SPANISH_BILLS[key]
    effects = tuple(replace(e, clue=(e.clue[0], clue, e.clue[2])) if e.clue else e for e in original.effects)
    return replace(original, title=title, summary=summary, effects=effects)


BILLS: Dict[str, BillDefinition] = {key: _bill(key) for key in _BILLS}


def create_french_political_state() -> PoliticalState:
    """The Spanish roster with French parties, people and seats."""
    state = create_spanish_political_state()
    for key, (name, short, seats, support, color, territory, demand) in PARTIES.items():
        party: ParliamentaryBloc = state.blocs[key]
        party.name, party.short_name, party.seats, party.support, party.color = name, short, seats, support, color
        if territory:
            party.territory, party.demand = territory, demand
    for key, (name, role, faction, red_lines) in CAST.items():
        actor = state.stakeholders[key]
        actor.name, actor.role, actor.faction, actor.red_lines = name, role, faction, list(red_lines)
    if is_president():
        state.presidency = Presidency()
        state.election_month = 60
        state.stakeholders["chief_staff"].faction = "Élysée"
        state.briefing = [
            "Les Français viennent de vous élire pour cinq ans. Votre parti n’a que 188 députés sur 577 : nommez un Premier ministre qui puisse durer.",
            "Une motion de censure ferait tomber le gouvernement, pas vous. Vous pourrez dissoudre l’Assemblée à partir du mois 12.",
        ]
        return state
    name, role, faction, red_lines = PRESIDENT
    state.stakeholders["president"] = StakeholderState("president", name, role, faction, leverage_weight=0.7, leak_propensity=0.12,
                                                       red_lines=list(red_lines))
    state.briefing = [
        "Cap Républicain gouverne seul avec 188 sièges sur 577. Nation et Racines ne vous censure pas, avec ses 76 députés, mais refuse d’entrer au gouvernement.",
        "Julien Castel mène les 152 députés d’Alliance Sociale. Il discutera des salaires et du logement si les syndicats sont autour de la table.",
        "Bertrand Kervella vous a confié Matignon. Il signe vos ordonnances et peut dissoudre l’Assemblée : gardez sa confiance.",
    ]
    return state


# Seats by region. France votes in 577 single seats over two rounds, where parties
# withdraw for each other in half of them. Lists of eight to sixteen seats give a
# similar chamber: the large parties gain, and nobody is wiped out. The weights of
# local parties are scenario assumptions, not polling.
DISTRICTS = (
    ((21, 11, 12, 13, 10, 11, 8, 11), {"neighbours": 6}),              # Île-de-France, 97
    ((14, 9), {"galicia": 22}), ((13, 15, 13), {"levant": 14}),        # Auvergne-Rhône-Alpes, 64
    ((21, 12, 17), {}),                                                # Hauts-de-France, 50
    ((9, 8), {"galicia": 22}), ((12, 11, 9), {"islands": 13}),         # Nouvelle-Aquitaine, 49
    ((10, 14, 9, 16), {"south": 11}),                                  # Occitanie, 49
    ((9, 6, 6), {"catalan": 48}), ((8, 11, 9), {}),                    # Grand Est, 49
    ((16, 13, 13), {"south": 6}),                                      # Provence-Alpes-Côte d'Azur, 42
    ((8, 10, 9), {"basque_left": 34, "navarre": 24}),                  # Bretagne, 27
    ((10, 9, 9), {"navarre": 24, "islands": 16}),                      # Normandie, 28
    ((10, 11, 9), {"navarre": 34}),                                    # Pays de la Loire, 30
    ((9, 10, 8), {}),                                                  # Bourgogne-Franche-Comté, 27
    ((11, 12), {"navarre": 14}),                                       # Centre-Val de Loire, 23
    ((4,), {"basque": 200}),                                           # Corse, 4
    ((7, 6, 5, 9), {"horizon": 75}),                                   # Outre-mer, 27
    ((11,), {}),                                                       # Français de l'étranger, 11
)
