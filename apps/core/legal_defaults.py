"""First version of the legal texts, editable afterwards in the site settings.

The words between braces are replaced by the settings when a page is shown (`fill_legal_text`).
"""

LEGAL_NOTICE = """\
## Responsable du site
{responsable}

## Conception et développement
HOSSEIN KAZEMPOUR

## Hébergement
{hebergeur}

## Contenu
Le site propose des exercices de français pour les niveaux A1, A2 et B1. \
Il ne délivre aucun diplôme ni certificat. \
Les auteurs et les licences sont indiqués sur la page « Sources et licences »."""

PRIVACY_POLICY = """\
## En bref
Pour jouer, tu n'as pas besoin de compte ni d'adresse e-mail. \
Tu écris seulement un prénom ou un pseudonyme. N'écris pas ton nom de famille. \
Il n'y a pas de publicité, et aucun autre site ne suit ta visite.

## Qui est responsable de tes données ?
{responsable}

## Que gardons-nous quand tu joues ?
Nous gardons le prénom ou le pseudonyme que tu écris, ton avatar, ton équipe, tes réponses, \
le moment et la durée de tes réponses, tes points, et si tu as choisi « J'ai compris » \
ou « À revoir ».
Ton enseignant peut relier la partie à une classe. \
Le site ne contient aucune liste d'élèves.
Ces données servent à faire fonctionner la partie et à montrer les résultats à ton enseignant.

## Combien de temps ?
{jours} jours après la fin de la partie, ton prénom ou ton pseudonyme est remplacé \
par « Joueur 1 », « Joueur 2 », etc. Les réponses que tu as écrites au clavier sont effacées.
Les autres résultats restent, sans ton nom : les points, les choix et les durées.
Cette règle vaut aussi pour les copies de sécurité du site. Chaque copie est effacée \
après environ 14 jours.

## Qui peut voir tes données ?
Pendant la partie, toute la classe peut voir ton prénom ou ton pseudonyme et ton avatar \
au grand écran, et tes points si tu es parmi les premiers. \
Ensuite, seuls ton enseignant et les administrateurs du site voient les résultats. \
Ton enseignant peut les télécharger dans un fichier. Nous ne vendons pas ces données.

## Quand tu t'entraînes seul
Tes réponses restent environ 12 heures dans une mémoire temporaire du site, sans ton nom. \
Personne ne reçoit tes résultats.

## Quand tu signales une erreur
Nous gardons ton commentaire avec la question, sans ton nom. \
N'écris rien de personnel dans ce commentaire.

## Où sont tes données ?
{serveur}

## Cookies
Le site utilise seulement trois cookies nécessaires. Le premier retrouve ta place dans \
une partie, pendant 12 heures. Le deuxième sert à l'entraînement et à la connexion des \
enseignants, pendant 12 heures. Le troisième protège les formulaires, pendant un an.

## Protection contre les abus
Pour bloquer les attaques, le site garde au plus 15 minutes une empreinte codée \
de l'adresse Internet. Cette adresse n'est ni dans notre base de données, ni dans nos journaux.

## Comptes des enseignants
Pour les enseignants et les administrateurs, nous gardons le nom, l'adresse e-mail, \
un mot de passe protégé, la date de la dernière connexion et ce qu'ils créent : classes, quiz, \
questions et parties. Nous gardons aussi l'adresse e-mail des personnes invitées.
Un compte désactivé n'est pas effacé automatiquement. Il faut nous écrire pour le faire effacer.
Les e-mails du site (invitation et nouveau mot de passe) passent par ce service : \
{service_email}

## Tes droits
La loi suisse sur la protection des données (nLPD) te permet de demander quelles données \
nous avons sur toi, de les faire corriger ou de les faire effacer. \
Après le remplacement de ton nom, nous ne pouvons plus savoir quels résultats sont les tiens. \
Tu peux demander de l'aide à ton enseignant ou à un adulte de confiance. \
Tu peux aussi t'adresser au Préposé fédéral à la protection des données \
et à la transparence (PFPDT)."""
