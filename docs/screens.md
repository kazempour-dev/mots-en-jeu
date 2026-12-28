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
| Entraînement: choix (5) | Level, topic, number of questions | Fewer questions available than requested |
| Entraînement: question (5) | Answer, explanation, `Signaler une erreur` | Session expired |
| Entraînement: bilan (5) | Result, retry mistakes | No mistakes |
| Sources et licences (2) | AI notice, sources, licences | No external source |
| Confidentialité, Mentions légales (1) | Editable texts | Marked as draft until reviewed |
| Erreurs 400, 403, 404, 500 (1) | Explanation and link home | 500 works without the database |

## Student, phone

| Screen | Content | Special states |
|---|---|---|
| Salle d'attente (3) | Avatar to choose, 6 reactions, nickname, team | Removed by the teacher |
| Compte à rebours (step 2) | 3, 2, 1 in the colours of the topic | Joined too late: wait for the next question |
| Question `qcm` (3) | Statement, choices, timer | Sending, confirmed, too late |
| Question `qcm_image` (step 1) | Statement, 4 pictures, timer | Same as `qcm` |
| Question `texte` (3) | Field, accent buttons | Same |
| Question `ordre` (5) | Words to tap, tap again to remove, clear | Same, plus incomplete sentence |
| Réponse envoyée (3) | Waiting, no hint of the result | Joined during a question: wait for the next |
| Résultat (3) | Right, accent mistake or wrong; answer, explanation, points that count up, rank, streak badge, `J'ai compris` / `À revoir`, `Signaler une erreur` | No answer given |
| Classement (3) | Own rank and score, places won or lost | |
| Fin (3) | Final rank and message | Game ended early |

Right and wrong are always shown with an icon and a word, never by colour alone.

## Teacher, big screen

| Screen | Content | Special states |
|---|---|---|
| Salon (3) | PIN, QR code, live player count, avatars, reactions, music, lock, remove, start | No players: start disabled |
| Question (3) | Statement, choices, timer, answer counter, close | No player connected |
| Réponse (3) | Correct answer, explanation, distribution, feedback totals | No answers received |
| Classement (3, teams in 5) | Top 5 or teams, moving from their old place to the new one | Page reloaded: no movement |
| Podium (3) | 3rd, 2nd, then 1st with confetti, link to the report from Phase 4 | Fewer than 3 players |

Removing a player and ending the game ask for confirmation. Volume and mute are always visible. Sound is on, but the browser waits for a first click.

## Teacher panel

| Screen | Content | Special states |
|---|---|---|
| Connexion (1) | Email and password | Wrong login, too many attempts |
| Mot de passe oublié (1) | Email, then a new password from a single-use link | Same message whether or not the account exists; link expired |
| Activer mon compte (1) | Name and password | Link expired or used |
| Tableau de bord (1) | First steps for a new teacher, shortcuts | First steps: next one highlighted, done ones ticked, gone after the first real game |
| Aide | 8 sections with pictures of the site, frequent problems | |
| Guide à imprimer | One A4 page: before, during and after the lesson, problems | Without the header and footer on paper |
| Profil (1) | Name, password | |
| Banque de questions (2) | Search, filters, status, group publishing | No result |
| Question: modifier (2) | Form by type, phone preview while writing, folded options, image from the library or from the device, shown at once | Topic now inactive |
| Erreurs signalées (2) | Report, correct or archive in one step | None |
| Médiathèque (2) | Images and audio, search by name, pages | File refused, with reason |
| Importer (2) | 5 steps: template with examples, filling, upload, checking, confirming; explanation of each column; row, problem and correction of each error | Unreadable file, no valid row, only examples, preview expired |
| Quiz: liste (3) | Own and shared quizzes, copy | None |
| Quiz: modifier (3) | Choose and order questions, share, preview | A question was archived |
| Essai d'un quiz | Big screen and phone of one test pupil, side by side | Empty quiz, test ended |
| Lancer une partie (3, class in 4, teams in 5) | Mode, class, summary | Empty quiz |
| Classes (4) | Name, school year | None |
| Parties (3) | Running and past games, resume | None |
| Rapport de partie (4) | Rates by question, topic, level; hardest questions; export | Too little data, nicknames anonymised |
| Rapport de classe (4) | Same, across games | No linked game |

## Administrator

| Screen | Content | Special states |
|---|---|---|
| Utilisateurs et invitations (1) | Invite, resend, cancel, deactivate | Email already used, email not sent |
| Thèmes (2) | Add, rename, deactivate | Topic in use: no deletion |
| Sources (2) | Licence, attribution, URL | Source in use: no deletion |
| Réglages du site (5) | List of four parts, each complete or with what is missing: identity and contact, hosting and email, legal texts, game and data of the students. Test email | Something missing, everything complete, invalid value, email not sent |

The last active administrator cannot be deactivated. The retention period takes effect in Phase 4; the blocked words in Phase 3.
