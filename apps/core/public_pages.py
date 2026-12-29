"""What search engines and messaging apps show about the public pages."""

from dataclasses import dataclass
from functools import cache

from django.urls import reverse

from apps.core.lessons import all_lessons


@dataclass(frozen=True)
class PublicPage:
    title: str
    description: str
    # Search engines find only these pages. Every other page asks them to stay away.
    is_indexed: bool = False


PUBLIC_PAGES = {
    "core:home": PublicPage(
        "Quiz de français en direct, niveaux A1 à C1",
        "Joue en classe avec un code à 6 chiffres, ou entraîne-toi seul. Des quiz de français "
        "du niveau A1 au niveau C1. Sans compte et sans publicité.",
        is_indexed=True,
    ),
    "games:enter_pin": PublicPage(
        "Rejoindre une partie",
        "Entre le code à 6 chiffres affiché en classe et joue sur ton téléphone. "
        "Un prénom ou un pseudonyme suffit.",
        is_indexed=True,
    ),
    "practice:choose": PublicPage(
        "Entraînement libre en français, de A1 à C1",
        "Des exercices de français gratuits, à ton rythme : grammaire, conjugaison et "
        "vocabulaire. Sans compte, sans chronomètre et sans classement.",
        is_indexed=True,
    ),
    "practice:lessons": PublicPage(
        "Apprendre le français : leçons courtes de A1 à C1",
        "Une leçon courte pour chaque thème : la règle, des exemples, une erreur fréquente et un "
        "mini-exercice corrigé. Gratuit et sans compte.",
        is_indexed=True,
    ),
    "core:install": PublicPage(
        "Installer l'application",
        "Placer le site sur l'écran d'accueil d'un iPhone, d'un téléphone Android ou d'un "
        "ordinateur, sans magasin et sans compte.",
        is_indexed=True,
    ),
    "questions:credits": PublicPage(
        "Sources et licences",
        "L'origine des questions, des dessins, des photos, des musiques et de la police de "
        "caractères du site, avec leurs licences.",
        is_indexed=True,
    ),
    "core:privacy": PublicPage(
        "Confidentialité",
        "Les données que le site garde, pourquoi et pendant combien de temps, "
        "les cookies et tes droits.",
        is_indexed=True,
    ),
    "core:legal_notice": PublicPage(
        "Mentions légales",
        "La personne responsable du site, l'hébergeur et l'adresse de contact.",
        is_indexed=True,
    ),
    "core:preferences": PublicPage(
        "Mes préférences",
        "Voir et effacer ce que ce navigateur retient : le dernier choix, les progrès et le son.",
    ),
    "games:join": PublicPage(
        "Entre dans la partie",
        "On t'invite à un quiz de français en direct. "
        "Écris un prénom ou un pseudonyme, puis joue sur ton téléphone.",
    ),
    "games:guest_new": PublicPage(
        "Créer une partie sans compte",
        "Choisis un niveau, partage le code et joue avec tes amis à un quiz de français en "
        "direct. Sans compte.",
    ),
    "core:community_rules": PublicPage(
        "Règles de la communauté",
        "Ce que les membres peuvent publier, ce qui est interdit et ce qui arrive "
        "à un contenu signalé.",
    ),
    "accounts:login": PublicPage(
        "Connexion", "La page de connexion des enseignants et des membres de la communauté."
    ),
    "accounts:register": PublicPage(
        "Créer un compte",
        "Un compte pour partager des questions et des ressources de français, dès 16 ans. "
        "Pour jouer, aucun compte n'est nécessaire.",
    ),
    "accounts:registration_sent": PublicPage(
        "Regardez vos e-mails", "Un lien envoyé par e-mail confirme la création du compte."
    ),
    "accounts:confirm_registration": PublicPage(
        "Confirmer mon compte", "La dernière étape de la création d'un compte."
    ),
    "accounts:accept_invitation": PublicPage(
        "Activer mon compte", "La page pour accepter une invitation et choisir un mot de passe."
    ),
    "accounts:password_reset": PublicPage(
        "Mot de passe oublié",
        "La page pour recevoir par e-mail un lien et changer de mot de passe.",
    ),
    "accounts:password_reset_done": PublicPage(
        "Vérifiez vos e-mails",
        "Un lien envoyé par e-mail permet de choisir un nouveau mot de passe.",
    ),
    "accounts:password_reset_confirm": PublicPage(
        "Nouveau mot de passe", "La page pour choisir un nouveau mot de passe."
    ),
}


@cache
def indexed_addresses() -> list[str]:
    """Every address for search engines, without the name of the site."""
    fixed = [reverse(name) for name, page in PUBLIC_PAGES.items() if page.is_indexed]
    lessons = list(all_lessons().values())
    levels = dict.fromkeys(lesson.level.lower() for lesson in lessons)
    return [
        *fixed,
        *(reverse("practice:level_lessons", args=[level]) for level in levels),
        *(reverse("practice:lesson", args=[item.level.lower(), item.slug]) for item in lessons),
    ]
