from typing import Any

from django.db import migrations

from apps.core.legal_changes import change_sentences

CHANGES = (
    (
        (
            "Ton enseignant peut relier la partie à une classe. Le site ne contient aucune liste "
            "d'élèves.\n"
            "Ces données servent à faire fonctionner la partie et à montrer les résultats à ton "
            "enseignant."
        ),
        (
            "Une partie est animée par un enseignant vérifié ou par un membre du site. Un "
            "enseignant peut relier la partie à une classe. Le site ne contient aucune liste "
            "d'élèves.\n"
            "Ces données servent à faire fonctionner la partie et à montrer les résultats à la "
            "personne qui l'anime."
        ),
    ),
    (
        (
            "{jours} jours après la fin de la partie, ton prénom ou ton pseudonyme est remplacé "
            "par « Joueur 1 », « Joueur 2 », etc. Les réponses que tu as écrites au clavier sont "
            "effacées."
        ),
        (
            "Ton prénom ou ton pseudonyme est remplacé par « Joueur 1 », « Joueur 2 », etc. : "
            "{jours} jours après la fin d'une partie animée par un enseignant, et dans les 24 "
            "heures après la fin d'une partie animée par un membre. Les réponses que tu as "
            "écrites au clavier sont effacées en même temps."
        ),
    ),
    (
        (
            "Pendant la partie, toute la classe peut voir ton prénom ou ton pseudonyme au grand "
            "écran, et tes points si tu es parmi les premiers. À la fin, elle voit aussi les "
            "noms des joueurs qui gagnent un prix. Ensuite, seuls ton enseignant et les "
            "administrateurs du site voient les résultats. Ton enseignant peut les télécharger "
            "dans un fichier. Nous ne vendons pas ces données."
        ),
        (
            "Pendant la partie, tous les participants peuvent voir ton prénom ou ton pseudonyme "
            "au grand écran, et tes points si tu es parmi les premiers. À la fin, ils voient "
            "aussi les noms des joueurs qui gagnent un prix. Ensuite, un enseignant voit les "
            "résultats de chaque joueur de sa partie et peut les télécharger dans un fichier. Un "
            "membre voit seulement les résultats de tout le groupe, sans les noms. Les "
            "administrateurs du site peuvent aussi voir les résultats. Nous ne vendons pas ces "
            "données."
        ),
    ),
    (
        (
            "Nous gardons ton commentaire avec la question, sans ton nom. N'écris rien de "
            "personnel dans ce commentaire."
        ),
        (
            "Nous gardons ton commentaire avec la question, sans ton nom. N'écris rien de "
            "personnel dans ce commentaire.\n"
            "Quand tu signales une partie, les administrateurs voient la raison, ton commentaire "
            "et le nom de la partie, mais pas ton pseudonyme. Le signalement est effacé 30 jours "
            "après leur décision."
        ),
    ),
    (
        (
            "Toute personne de 16 ans ou plus, quand les inscriptions sont ouvertes. Les "
            "enseignants reçoivent une invitation."
        ),
        (
            "Toute personne de 16 ans ou plus, quand les inscriptions sont ouvertes. Un membre "
            "peut demander l'accès enseignant, ou un enseignant reçoit une invitation."
        ),
    ),
    (
        (
            "Pour les enseignants et les administrateurs, nous gardons aussi le nom et ce qu'ils "
            "créent : classes, quiz, questions et parties. Nous gardons aussi l'adresse e-mail "
            "des personnes invitées."
        ),
        (
            "Nous gardons aussi les quiz, les questions et les parties de chaque compte. Pour "
            "les enseignants et les administrateurs, nous gardons aussi le nom et les classes. "
            "Nous gardons aussi l'adresse e-mail des personnes invitées.\n"
            "Avec une demande d'accès enseignant : le nom de l'école, la date et la décision, "
            "tant que le compte existe. Seuls les administrateurs les voient. L'accès est donné "
            "tout de suite si l'adresse e-mail appartient à une école reconnue. Sinon, une "
            "personne décide."
        ),
    ),
    (
        (
            "Un contributeur supprime son compte dans son profil. Un enseignant le demande par "
            "e-mail. Un compte désactivé n'est pas effacé automatiquement : il faut aussi nous "
            "écrire. Le nom et l'adresse e-mail sont alors effacés tout de suite. Les "
            "contributions restent, avec la mention « Compte supprimé ». Dans les copies de "
            "sécurité, ces données disparaissent après environ 14 jours."
        ),
        (
            "Un membre supprime son compte dans son profil : ses quiz, ses parties et ses "
            "questions privées sont effacés avec lui. Un enseignant le demande par e-mail. Un "
            "compte désactivé n'est pas effacé automatiquement : il faut aussi nous écrire. Le "
            "nom et l'adresse e-mail sont alors effacés tout de suite. Les contributions "
            "restent, avec la mention « Compte supprimé ». Dans les copies de sécurité, ces "
            "données disparaissent après environ 14 jours."
        ),
    ),
    (
        (
            "Les e-mails du site (invitation, confirmation du compte, code de connexion, nouveau "
            "mot de passe, changement d'adresse et alerte de sécurité) passent par ce service : "
            "{service_email}"
        ),
        (
            "Les e-mails du site (invitation, confirmation du compte, code de connexion, nouveau "
            "mot de passe, changement d'adresse, demande d'accès enseignant, partie signalée et "
            "alerte de sécurité) passent par ce service : {service_email}"
        ),
    ),
)


def change(apps: Any, schema_editor: Any) -> None:
    change_sentences(apps, "privacy_policy", CHANGES)


class Migration(migrations.Migration):
    dependencies = [("core", "0010_member_games")]

    operations = [migrations.RunPython(change, migrations.RunPython.noop)]
