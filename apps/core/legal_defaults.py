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
Le site propose des exercices de français du niveau A1 au niveau C1. \
Il ne délivre aucun diplôme ni certificat. \
Les auteurs et les licences sont indiqués sur la page « Sources et licences »."""

PRIVACY_POLICY = """\
## En bref
Pour jouer ou pour t'entraîner, tu n'as pas besoin de compte ni d'adresse e-mail. \
Tu écris seulement un prénom ou un pseudonyme. N'écris pas ton nom de famille. \
Il n'y a pas de publicité, et aucun autre site ne suit ta visite.

## Qui est responsable de tes données ?
{responsable}

## Que gardons-nous quand tu joues ?
Nous gardons le prénom ou le pseudonyme que tu écris, ton équipe, tes réponses, \
le moment et la durée de tes réponses, tes points, et si tu as choisi « J'ai compris » \
ou « À revoir ».
Une partie est animée par un enseignant vérifié, par un membre du site ou par une personne sans \
compte. \
Un enseignant peut relier la partie à une classe. \
Le site ne contient aucune liste d'élèves.
Ces données servent à faire fonctionner la partie et à montrer les résultats \
à la personne qui l'anime.

## Combien de temps ?
Ton prénom ou ton pseudonyme est remplacé par « Joueur 1 », « Joueur 2 », etc. : \
{jours} jours après la fin d'une partie animée par un enseignant, \
et dans les 24 heures après la fin d'une partie animée par un membre. Une partie créée sans compte \
est effacée en entier dans les 24 heures après sa fin, ou après la décision d'un administrateur \
si quelqu'un l'a signalée. \
Les réponses que tu as écrites au clavier sont effacées en même temps.
Les autres résultats restent, sans ton nom : les points, les choix et les durées.
Cette règle vaut aussi pour les copies de sécurité du site. Chaque copie est effacée \
après environ 14 jours.

## Qui peut voir tes données ?
Pendant la partie, tous les participants peuvent voir ton prénom ou ton pseudonyme \
au grand écran, et tes points si tu es parmi les premiers. \
À la fin, ils voient aussi les noms des joueurs qui gagnent un prix. \
Ensuite, un enseignant voit les résultats de chaque joueur de sa partie et peut les télécharger \
dans un fichier. Un membre voit seulement les résultats de tout le groupe, sans les noms. \
Une personne sans compte voit seulement le grand écran de sa partie. \
Les administrateurs du site peuvent aussi voir les résultats. Nous ne vendons pas ces données.

## Quand tu t'entraînes seul
Tes réponses restent environ 12 heures dans une mémoire temporaire du site, sans ton nom. \
Personne ne reçoit tes résultats.
Ton navigateur retient ton dernier choix : niveau, thème et nombre de questions. \
Il garde aussi tes progrès, seulement si tu réponds « Oui » à la question du bilan : \
le thème, le nombre de réponses justes et à revoir, et la date. \
Ces informations restent sur ton appareil, le site ne les reçoit pas. \
Sur un ordinateur partagé, réponds « Non ». \
Tu peux tout voir et tout effacer sur la page « Mes préférences ».

## Quand tu signales une erreur
Nous gardons ton commentaire avec la question, sans ton nom. \
N'écris rien de personnel dans ce commentaire.
Quand tu signales une partie, les administrateurs voient la raison, ton commentaire et le nom \
de la partie, mais pas ton pseudonyme. Le signalement est effacé 30 jours après leur décision.

## Comptes : qui peut en ouvrir un ?
Toute personne de 16 ans ou plus, quand les inscriptions sont ouvertes. \
Un membre peut demander l'accès enseignant, ou un enseignant reçoit une invitation.

## Comptes : que gardons-nous ?
L'adresse e-mail, un mot de passe protégé, la date d'inscription et la date de la \
dernière connexion. \
Avec la connexion en deux étapes : la méthode choisie, une clé pour vérifier les codes de \
l'application ou un code envoyé par e-mail, et des codes de secours protégés. \
Un code envoyé par e-mail est valable 10 minutes.
Avec « Se souvenir de cet appareil » : le nom du navigateur et de l'appareil, par exemple \
« Firefox sur Windows », et la date de la dernière utilisation, pendant 30 jours.
Nous gardons aussi les quiz, les questions et les parties de chaque compte. \
Pour les enseignants et les administrateurs, nous gardons aussi le nom et les classes. \
Nous gardons aussi l'adresse e-mail des personnes invitées.
Avec une demande d'accès enseignant : le nom de l'école, la date et la décision, \
tant que le compte existe. Seuls les administrateurs les voient. L'accès est donné tout de suite \
si l'adresse e-mail appartient à une école reconnue. Sinon, une personne décide.
Pour les membres de la communauté, nous gardons aussi le nom public et la date à laquelle \
les règles ont été acceptées.
L'adresse e-mail n'est jamais publique. Elle sert à confirmer le compte, à changer le mot de passe \
et à prévenir d'un problème de sécurité.
Un compte qui n'est pas confirmé est effacé après 7 jours.

## Comptes : qu'est-ce qui est visible ?
Dans la communauté, les personnes connectées voient le nom public, les questions, les ressources, \
les commentaires, les corrections proposées et les votes. \
Toutes les versions d'une contribution restent dans l'historique, avec leur date et leur raison.
Les signalements graves sont visibles seulement par les administrateurs, avec le nom public \
de la personne qui signale. Ils restent aussi longtemps que la contribution.

## Comptes : comment en supprimer un ?
Un membre supprime son compte dans son profil : ses quiz, ses parties et ses questions privées \
sont effacés avec lui. Un enseignant le demande par e-mail. \
Un compte désactivé n'est pas effacé automatiquement : il faut aussi nous écrire. \
Le nom et l'adresse e-mail sont alors effacés tout de suite. \
Les contributions restent, avec la mention « Compte supprimé ». \
Dans les copies de sécurité, ces données disparaissent après environ 14 jours.

## Où sont les données ?
{serveur}
Les e-mails du site (invitation, confirmation du compte, code de connexion, nouveau mot de passe, \
changement d'adresse, demande d'accès enseignant, partie signalée et alerte de sécurité) \
passent par ce service : {service_email}

## Cookies
Le site utilise seulement cinq cookies nécessaires.
Le premier retrouve ta place dans une partie, pendant 12 heures.
Le deuxième sert à l'entraînement, à animer une partie sans compte et à la connexion aux comptes, \
pendant 12 heures.
Le troisième protège les formulaires, pendant 7 jours.
Le quatrième reconnaît le navigateur après une connexion à un compte, pendant 180 jours. \
Il sert à prévenir d'une connexion inhabituelle et à empêcher \
qu'une autre personne bloque le compte.
Le cinquième existe seulement si tu coches « Se souvenir de cet appareil » à la connexion. \
Il évite de demander un code sur cet appareil, pendant 30 jours.
Le reste est dans la mémoire du navigateur : le dernier choix, les progrès, les choix \
pour l'apparence (claire ou sombre) et pour les animations, ton refus \
d'installer l'application, et les réglages du son. \
Le site ne le reçoit pas. Après 90 jours sans visite, tout est effacé \
à la visite suivante. Le navigateur garde aussi des fichiers du site (styles, police, icônes) \
et une page « Pas de connexion », pour l'application. Ils ne contiennent rien \
sur toi. Le tableau à la fin de cette page donne la liste exacte.

## Protection contre les abus
Pour bloquer les attaques, le site garde une empreinte codée de l'adresse Internet, \
pendant 1 heure au plus, et de l'adresse e-mail, pendant 24 heures au plus. \
L'adresse Internet n'est ni dans notre base de données, ni dans nos journaux.

## Tes droits
La loi suisse sur la protection des données (nLPD) te permet de demander quelles données \
nous avons sur toi, de les faire corriger ou de les faire effacer. \
Pour cela, écris à {contact}. \
Après le remplacement de ton nom, nous ne pouvons plus savoir quels résultats sont les tiens. \
Tu peux demander de l'aide à ton enseignant ou à un adulte de confiance. \
Tu peux aussi t'adresser au Préposé fédéral à la protection des données \
et à la transparence (PFPDT).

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

## Quand vous animez une partie
Choisissez un titre correct et respectez les joueurs. Ne demandez pas leur nom de famille. \
Retirez un joueur dont le nom ne convient pas.
Un joueur peut signaler la partie. Un administrateur peut l'arrêter.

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
