"""The exact table of the privacy page: every cookie, and every name in the browser storage."""

from dataclasses import dataclass

COOKIE = "Cookie"
BROWSER = "Mémoire du navigateur"
NINETY_DAYS = "90 jours sans visite, ou « Tout effacer »"


@dataclass(frozen=True)
class StoredItem:
    name: str
    purpose: str
    duration: str
    place: str


STORED_ITEMS = (
    StoredItem("player_session", "Retrouver ta place dans une partie", "12 heures", COOKIE),
    StoredItem(
        "sessionid",
        "L'entraînement en cours, la partie créée sans compte et la connexion à un compte",
        "12 heures",
        COOKIE,
    ),
    StoredItem("csrftoken", "Protéger les formulaires", "7 jours", COOKIE),
    StoredItem(
        "known_browser",
        "Reconnaître le navigateur après une connexion à un compte, prévenir d'une connexion "
        "inhabituelle",
        "180 jours",
        COOKIE,
    ),
    StoredItem(
        "trusted_device",
        "Ne pas demander de code, seulement si « Se souvenir de cet appareil » est coché",
        "30 jours",
        COOKIE,
    ),
    StoredItem(
        "mej-choix",
        "Le dernier niveau et le dernier thème de l'entraînement, le dernier nombre de questions",
        NINETY_DAYS,
        BROWSER,
    ),
    StoredItem(
        "mej-progres",
        "Ta réponse à « Garder mes progrès sur cet appareil ? ». Après « Oui » : le thème, "
        "le nombre de réponses justes et à revoir, et la date",
        NINETY_DAYS,
        BROWSER,
    ),
    StoredItem(
        "mej-visite", "La date de la dernière visite, pour tout effacer", NINETY_DAYS, BROWSER
    ),
    StoredItem(
        "mej-mouvement",
        "Ton choix pour les animations, si tu l'as changé",
        NINETY_DAYS,
        BROWSER,
    ),
    StoredItem(
        "mej-apparence",
        "« Clair » ou « Sombre », si tu l'as choisi",
        NINETY_DAYS,
        BROWSER,
    ),
    StoredItem(
        "mej-installation",
        "Ton refus d'installer l'application, pour ne plus la proposer",
        NINETY_DAYS,
        BROWSER,
    ),
    StoredItem(
        "mej-app",
        "Les styles, les scripts, la police et les icônes du site, et la page « Pas de "
        "connexion ». Rien sur toi",
        "Jusqu'à la version suivante du site, ou « Tout effacer »",
        BROWSER,
    ),
    StoredItem(
        "mej-fete",
        "La dernière partie fêtée, pour ne pas rejouer les confettis",
        "Jusqu'à la fermeture de l'onglet",
        BROWSER,
    ),
    StoredItem(
        "sound-music, sound-effects, sound-muted, sound-attente, sound-question",
        "Les réglages du son du grand écran",
        NINETY_DAYS,
        BROWSER,
    ),
)
