"""First version of the legal texts, editable afterwards in the site settings.

The words between braces are replaced by the settings when a page is shown (`fill_legal_text`).
"""

LEGAL_NOTICE = """\
## Éditeur et responsable du site
{responsable}
Conception et développement : Hossein Kazempour
{contact}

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
Nous gardons le prénom ou le pseudonyme que tu écris, ton équipe, tes réponses, \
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
Pendant la partie, toute la classe peut voir ton prénom ou ton pseudonyme \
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


# Added after the review of the two texts above, so it is shown apart until somebody reviews it.
COMMUNITY_PRIVACY = """\
## Comptes et communauté
Cette partie complète le texte ci-dessus. En cas de différence, c'est elle qui compte.

## Qui peut ouvrir un compte ?
Toute personne de 16 ans ou plus, quand les inscriptions sont ouvertes. \
Pour jouer ou s'entraîner, aucun compte n'est nécessaire.

## Que gardons-nous avec un compte ?
Le nom public, l'adresse e-mail, un mot de passe protégé, la date d'inscription, la date de la \
dernière connexion et la date à laquelle les règles ont été acceptées. \
Avec la connexion en deux étapes : une clé pour vérifier les codes, \
et des codes de secours protégés.
L'adresse e-mail n'est jamais publique. Elle sert à confirmer le compte, à changer le mot de passe \
et à prévenir d'un problème de sécurité.
Un compte qui n'est pas confirmé est effacé après 7 jours.

## Qu'est-ce qui est visible ?
Dans la communauté, les personnes connectées voient le nom public, les questions, les ressources, \
les commentaires, les corrections proposées et les votes. \
Toutes les versions d'une contribution restent dans l'historique, avec leur date et leur raison.
Les signalements graves sont visibles seulement par les administrateurs, avec le nom public \
de la personne qui signale. Ils restent aussi longtemps que la contribution.

## Supprimer un compte
Un contributeur supprime son compte dans son profil. Un enseignant le demande par e-mail. \
Le nom et l'adresse e-mail sont alors effacés tout de suite. \
Les contributions restent, avec la mention « Compte supprimé ». \
Dans les copies de sécurité, ces données disparaissent après environ 14 jours.

## Un cookie de plus
Après une connexion, un quatrième cookie nécessaire reconnaît le navigateur pendant un an. \
Il sert à prévenir d'une connexion inhabituelle et à empêcher \
qu'une autre personne bloque le compte.

## Une réclamation ?
Pour un contenu qui parle de vous, qui vous appartient ou qui est illégal, écrivez à {contact}. \
Donnez l'adresse de la page et la raison."""

COMMUNITY_RULES = """\
## Pour qui ?
La communauté est ouverte aux personnes de 16 ans ou plus. \
On y partage des questions et de courtes ressources pour apprendre le français.

## Personne ne vérifie avant la publication
Une contribution est visible tout de suite, avec la mention « Communauté – non vérifiée ». \
Elle peut contenir des erreurs. Tout le monde peut la commenter, la contester ou proposer \
une correction.

## Ce que vous publiez
Écrivez vous-même vos textes, ou utilisez seulement des contenus libres. \
Ne copiez pas un manuel, un examen ou un autre site.
Vous publiez sous la licence CC BY-SA 4.0 : https://creativecommons.org/licenses/by-sa/4.0/deed.fr \
Tout le monde peut réutiliser et modifier votre texte, en citant votre nom public \
et avec la même licence. Cette autorisation reste valable si vous supprimez votre compte.

## Ce qui est interdit
La haine, les insultes, les contenus sexuels, la violence, la publicité et tout contenu illégal. \
Les données personnelles : nom de famille, adresse, téléphone, compte personnel, \
information sur une autre personne.
Plusieurs comptes pour une même personne, les faux votes et les faux signalements.

## Ce qui peut arriver
Un contenu grave est masqué après 2 signalements, puis un administrateur décide. \
Un administrateur peut masquer un contenu ou bloquer un compte.

## L'historique
Chaque version est conservée avec son auteur, sa date, sa raison et ses votes. \
Si vous supprimez votre compte, votre nom est remplacé par « Compte supprimé ».

## Une réclamation ?
Écrivez à {contact}."""

ALLOWED_SITES = """\
apprendre.tv5monde.com
francaisfacile.rfi.fr
fr.wikipedia.org
fr.wiktionary.org
ge.ch
orientation.ch
ch.ch"""
