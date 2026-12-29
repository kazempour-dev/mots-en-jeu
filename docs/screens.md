# Screens

The phase in brackets is when the screen is built. Visible names are in French.

## States shared by all screens

| State | Behaviour |
|---|---|
| Empty | One sentence that explains, and one button for the next step |
| Loading | Pages are rendered by the server. A button that is working is disabled and says so |
| Error | Clear French message, entered data kept, a way to continue |
| Disconnected (live screens) | Status `Reconnexion…` at the top, last content kept, an answer waits and leaves on return; `Connexion rétablie` on return |

## Public

| Screen | Content | Special states |
|---|---|---|
| Accueil (1, PIN active in 3) | Large PIN field, link to practice | Unknown PIN, too many attempts |
| Rejoindre (3) | First name or pseudonym, reminder not to write the family name | Entry locked, nickname taken or refused, game finished |
| Entraînement: niveau, then choix (5) | Three cards for the level, then cards for the topic in two groups, any number of questions, « Terminer maintenant » after the first answer | Fewer questions than asked: the number is lowered and the page says so |
| Entraînement: question (5) | Answer, explanation, `Signaler une erreur` | Session expired |
| Entraînement: bilan (5) | Result, retry mistakes | No mistakes |
| Sources et licences (2) | AI notice, sources, licences | No external source |
| Confidentialité, Mentions légales (1) | Editable texts, date of the last change | Marked as draft until reviewed |
| Erreurs 400, 403, 404, 500 (1) | Explanation and link home | 500 works without the database |

## Student, phone

| Screen | Content | Special states |
|---|---|---|
| Salle d'attente (3) | First letter of the name, 6 reactions, nickname, team | Removed by the teacher |
| Compte à rebours (step 2) | 3, 2, 1 | Joined too late: wait for the next question |
| Question `qcm` (3) | Statement, choices, timer | Sending, confirmed, too late |
| Question `qcm_image` (step 1) | Statement, 4 pictures, timer | Same as `qcm` |
| Question `texte` (3) | Field, accent buttons | Same |
| Question `ordre` (5) | Words to tap, tap again to remove, clear | Same, plus incomplete sentence |
| Réponse envoyée (3) | Waiting, no hint of the result | Joined during a question: wait for the next |
| Résultat (3) | Right, accent mistake or wrong; answer, explanation, points that count up, rank, streak badge, `J'ai compris` / `À revoir`, `Signaler une erreur` | No answer given |
| Classement (3) | Top half: own rank, places won. The others: right answers and points to the next place | Assessment: this screen does not exist |
| Fin (3) | Rank or progress, award, one positive fact, topics to review with a button to practise | Game ended early; assessment: result and every correction |

Right and wrong are always shown with an icon and a word, never by colour alone.

| Apprendre, one level, one lesson | Rule, table, examples, frequent mistake, 3 exercises with a folded answer, `S'entraîner` | Topic without questions: the button opens the level |
| Mes préférences | Last choice, progress by topic, switches, `Tout effacer` | Nothing kept, storage blocked, no JavaScript |
| Installer l'application | Picture guide for iPhone, steps for Android and computers, how to remove it | Install button when the browser allows it, refused, installed |
| Pas de connexion | Says that games and practice need Internet, `Réessayer` | – |
| Entraînement: Pour toi | `Reprendre`, topics to review with the reason, `Un mélange pour toi` | Hidden when nothing is kept |
| Bilan: `Garder mes progrès sur cet appareil ?` | `Oui`, `Non`, asked once | Never shown when the storage is blocked |
| Signaler cette partie | Reason and comment, in its own tab | Already reported, sent |
| Créer une partie, without an account | Levels, topics, number of questions, mode, automatic | Own game still running, too many games, site busy, stopped by the owner |
| Big screen of a game without an account | The screen of teachers, without report, certificate or lists | Other browser: back to « Créer une partie » |

## Teacher, big screen

| Screen | Content | Special states |
|---|---|---|
| Salon (3) | PIN, QR code, live player count, names with their letter, reactions, music, lock, remove, start | No players: start disabled |
| Question (3) | Statement, choices, timer, answer counter, close | No player connected |
| Réponse (3) | Correct answer, explanation, distribution, feedback totals | No answers received |
| Classement (3, teams in 5) | Top half, at most 5, or teams, moving from their old place to the new one; goal of the class | Page reloaded: no movement |
| Podium (3) | 3rd, 2nd, then 1st with confetti, awards, goal of the class, link to the report from Phase 4 | Fewer than 3 players |

Removing a player and ending the game ask for confirmation. Volume and mute are always visible. Sound is on, but the browser waits for a first click.

## Teacher panel

| Screen | Content | Special states |
|---|---|---|
| Connexion (1) | Email and password | Wrong login, too many attempts |
| Mot de passe oublié (1) | Email, then a new password from a single-use link | Same message whether or not the account exists; link expired |
| Deuxième étape | Code of the app, or a recovery code | Wrong or used code, too many attempts, password step too old |
| Activer mon compte (1) | Name and password | Link expired or used |
| Tableau de bord (1) | Guided tour of 5 steps, first steps for a new teacher, shortcuts | Tour open, skipped or restarted. First steps: next one highlighted, done ones ticked, gone after the first real game |
| Tableau de bord of a member | First steps without a class, running game, `Je suis enseignant` | Request waiting |
| Je suis enseignant | Name of the school | Accepted at once, waiting, refused less than 7 days ago |
| Créer ma première partie | Four steps with pictures | |
| Résultats d'une partie, for a member | Rates by topic and question, no name, no text, review quiz | Too little data, nothing played |
| Surveillance des parties, for administrators | Reports of players, running games, one switch for the games of members and one for games without an account | Nothing to read, games of members or visitors stopped |
| Aide | 9 sections with pictures of the site, frequent problems | |
| Guide à imprimer | One A4 page: before, during and after the lesson, problems | Without the header and footer on paper |
| Profil (1) | Name, password, two-step login, devices that need no code | |
| Mieux protéger votre compte | Offered once after the first login, `Plus tard` | |
| Connexion en deux étapes | Method and password, then the first code and the recovery codes | Wrong or expired code, too many codes |
| Connexion en deux étapes | QR code, key, first code, then 10 recovery codes shown once | Required for administrators |
| Mes questions, or Banque de questions for administrators (2) | Search, filters, status, group publishing | No result |
| Question: modifier (2) | Good and bad example, form by type, live checks, preview on phone and big screen, folded options, image from the library or from the device, shown at once | Topic now inactive |
| Erreurs signalées (2) | Report, correct or archive in one step | None |
| Médiathèque (2) | Images and audio, search by name, pages | File refused, with reason |
| Importer (2) | 5 steps: template with examples, filling, upload, checking, confirming; explanation of each column; row, problem and correction of each error | Unreadable file, no valid row, only examples, preview expired |
| Quiz: liste (3) | Own and shared quizzes, copy | None |
| Nouveau quiz | Cards for several levels and topics, any number of questions, link to `Choisir moi-même` | Nothing chosen, topic without a question at this level |
| Vérifier le quiz | Title, questions with answers, replace, remove, move, save. Not saved before | Nothing left, daily limit reached |
| Choisir moi-même | Title, then the search with filters | None |
| Quiz: modifier (3) | Choose and order questions, share, preview | A question was archived |
| Essai d'un quiz | Big screen and phone of one test pupil, side by side | Empty quiz, test ended |
| Lancer une partie (3, class in 4, teams in 5) | Mode with its explanation, number of questions, class, link to the sounds | Empty quiz |
| Les sons (v2) | Every track and effect to listen to, choice of the music | |
| Affiche (v2) | QR code of the page « Rejoindre », to print | |
| Certificat (v2) | Name typed in the page only, award, printing on A4 | |
| Classes (4) | Name, school year | None |
| Parties (3) | Running and past games, resume | None |
| Rapport de partie (4) | Rates by question, topic, level; hardest questions, frequent wrong answers, topics to teach again, review quiz; export | Too little data, nicknames anonymised |
| Rapport de classe (4) | Same, across games; before and after two games | No linked game |

## Community (version 2)

Signed-in accounts only, except the registration and the rules.

| Screen | Content | Special states |
|---|---|---|
| Créer un compte | Public name, address, password, age, rules | Closed registrations, too fast, temporary address, name taken |
| Regardez vos e-mails | The same answer for every address | |
| Confirmer mon compte | The password again | Link expired or used |
| Rejoindre | Public name and rules, for teachers | Change of the public name |
| Communauté, Mes contributions | Label, author, date, filters | None, publications stopped, hidden, `Réponse contestée` |
| Contribuer | Question by type with preview, or resource | Refused by a check, daily limit |
| Contribution | Answer, corrections with differences and votes, comments, objections, `Ajouter à un de mes quiz` | Hidden, contested, account too recent to vote |
| Historique | Every version, reason, votes, restoration | |
| S'entraîner avec la communauté | One question at a time | No question at this level |
| Signaler un contenu grave | Reason and detail | Already reported, daily limit |
| Changer d'adresse, Supprimer mon compte | Password | |

## Administrator


| Screen | Content | Special states |
|---|---|---|
| Utilisateurs et invitations (1) | Invite, resend, cancel, deactivate, change a role, remove a lost second step | Email already used, email not sent |
| Modération (v2) | Reported and hidden contents, objections about rights, hide a whole account | Nothing to decide |
| Thèmes (2) | Add, rename, deactivate | Topic in use: no deletion |
| Sources (2) | Licence, attribution, URL | Source in use: no deletion |
| Réglages du site (5) | List of five parts, each complete or with what is missing: identity and contact, hosting and email, legal texts, game and data of the students, accounts and community. Test email | Something missing, everything complete, invalid value, email not sent |

The owner cannot be deactivated, and only the owner manages administrators. The retention period takes effect in Phase 4; the blocked words in Phase 3.
