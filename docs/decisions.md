# Decisions

The specification of the first version (`PROMPT_EN.md`) is a working document outside the public repository. This file records what it leaves open, and any approved change to it.
Status: **approved** = confirmed by the product owner; **default** = small reversible choice made by the engineer.

## Approved on 2026-12-25

| # | Decision | Reason |
|---|---|---|
| A1 | Replaced by A50. Every teacher can correct, publish and archive questions in the shared bank. The last editor and date are stored. | The site must not wait for an administrator. |
| A2 | A player who disconnects has 5 seconds to come back before early closing ignores them. The question never exceeds its own deadline. | A short network cut must not cost a student the question. |
| A3 | A question missed because of a disconnection counts as unanswered in the accuracy `a`. Questions opened before the player joined do not count. | Otherwise disconnecting on purpose would pay off. |
| A4 | Private GitHub repository with GitHub Actions. Local Git only until the owner approves creating the remote. | CI is required; publishing needs approval. |
| A5 | Local test mailbox during development. The real SMTP provider is chosen before Phase 6. | No provider is needed to build the feature. |
| A6 | Target server: Switzerland, at least 4 CPU cores and 8 GB RAM. This is an estimate until the load test. | Data location and capacity. |
| A7 | Assume that students under 16 use the site. | Sets the tone and content of the privacy page. |
| A8 | `ordre` questions are imported in Phase 2 but cannot be added to a quiz before Phase 5. | Their game screen is built in Phase 5. |
| A9 | The error report panel is built in Phase 2. The student button comes with the game (Phase 3) and practice (Phase 5). | The answer screens do not exist earlier. |
| A10 | Linking a game to a class is added in Phase 4. | Classes are built in Phase 4. |
| A11 | Before an import is confirmed, the uploaded file is kept temporarily, but no question is saved. | The preview needs the file. |
| A12 | IP addresses are only used as keyed hashes with a short lifetime in Redis, never in PostgreSQL. | Rate limiting without storing addresses. |

## Approved on 2026-12-25, with Phase 0

| # | Decision | Reason |
|---|---|---|
| A13 | Phase 1 includes a `Mot de passe oublié` page (added to the specification). | Without it, an administrator must help each time. |

## Approved on 2026-12-26, with the name

| # | Decision | Reason |
|---|---|---|
| A14 | The site is called `Mots en jeu`. The name is typed in the site settings; the code keeps its placeholder. | Simple words, says French and game, not tied to one canton. The trademark search is still to be done. |
| A15 | The site is for migrant pupils aged about 16 to 19 in Geneva, in the classes that prepare for an apprenticeship. | Decides the tone and the topics of new questions. |
| A16 | The privacy page advises asking a teacher or a trusted adult, not parents. | Some of these pupils live without their family. |

## Approved on 2026-12-27, for a livelier site

These replace the older rules on motion, sounds and images. `PROMPT_EN.md` is updated.

| # | Decision | Reason |
|---|---|---|
| A17 | Three steps: images, a lively game, 600 questions. Each one is tested, shown and approved before the next. | The site felt static. |
| A18 | OpenMoji 17 colour drawings (CC BY-SA 4.0), only the needed ones, stored in the project. | One style, free licence, no outside request. |
| A19 | New type `qcm_image`: a word or a sentence with exactly 4 pictures. | Vocabulary without translation. |
| A20 | The name of a picture is never sent before closing. Its address is random and its alternative text describes the look, not the word. | It would give the answer. |
| A21 | A 3-2-1 countdown before every question; the answer time starts after it. | Everybody looks up at the same time. |
| A22 | Sounds start when the teacher clicks `Commencer`. The mute button is always visible. | A browser needs a click before any sound. |
| A23 | The streak is only shown. The score formula does not change. | Fair and still explainable. |
| A24 | Lobby reactions: 6 fixed emojis, no text, limited in number, not stored. | No insults, no data. |
| A25 | Every question shows a visual, not only 40 %. Order of preference: OpenMoji for an object, a CC0 or public domain photo from Openverse for a situation, otherwise an illustration of the topic. | Asked by the owner on 2026-12-27. |
| A26 | Photos: licence checked on the original page, WebP of at most 60 KB, no logo, no recognisable private person. | Light pages, clean rights, privacy. |
| A27 | Step 2 comes before the end of step 1. Section 10 of the specification is replaced: vivid game show look, mascot, music, confetti (40 pieces at most). | Asked by the owner on 2026-12-27: the site feels too dry. |
| A28 | Replaced by A43. Style A, cut paper, with the mascot of style B: Bulle, a speech bubble with headphones. | Chosen by the owner on 2026-12-27 from two previews. |

## Approved on 2026-12-27, before the trial

Asked by the owner in three parts: teacher guidance, names and legal pages, open-source release. Each part is tested, shown and approved before the next.

| # | Decision | Reason |
|---|---|---|
| A29 | The dashboard shows 4 first steps: class, quiz, test, game. They disappear once a game has begun with students. | A new teacher knows what to do next. |
| A30 | `Tester ce quiz` starts a test game that the teacher plays alone, with the big screen and the phone side by side. Test games are in no list, no report and no class. | Practise before the lesson. |
| A31 | The CSV import is shown as 5 steps. The template holds one example of each type, and every column is explained. | Teachers had an empty file and a list of column names. |
| A32 | An import error says the row, the problem and what to do. | A teacher can correct it alone. |
| A33 | The form of one question shows the phone while the teacher writes. | No need to save to see the result. |
| A34 | A page `Aide` with pictures of the real site, and a guide of one printed page. | Help without a person. |
| A35 | A student writes a first name or a pseudonym. Reminder, in the owner's words: `Prénom ou pseudonyme. N'écrivez pas votre nom de famille.` Still no account and no email. | The teacher recognises the pupils, with little data. |
| A36 | Hossein Kazempour is responsible for the site, its design and development, named in the legal pages, the footer and the README. The person in charge and the contact address are site settings; the credit for design and development is part of the code. | Another school that installs the code is responsible for its own site. |

## Approved on 2026-12-28, open source and preparation of the launch

| # | Decision | Reason |
|---|---|---|
| A37 | `Réglages du site` becomes a panel in four parts that lists what is still missing. Host and email service have their own fields, and the legal texts only say where they go (`{hebergeur}`, `{serveur}`, `{service_email}`). | The owner changes the information of the site alone, at any time. |
| A38 | The SMTP address and password stay in `.env`. The panel shows the sending address and sends a test email. | A password must not be in the database, nor in its backups. |
| A39 | Code under AGPL-3.0, with a link to the source in the footer, changeable in the settings. | Asked by the owner. The licence requires offering the code to visitors. |
| A40 | The public repository starts with a new history. The working repository stays private. `.gitattributes` lists what is never published, and `scripts/publish.sh` makes the public copy. | The old history holds the complete question set and a private email address. |
| A41 | 30 sample questions, one for each topic, are public. The others are not. | Asked by the owner. |
| A42 | The site is hosted by Hetzner in Germany. This replaces Switzerland in A6. The privacy page names the host and the country. | Chosen by the owner. |
| A43 | Modern look for young adults instead of A28: one palette (petrol, ink, light paper, yellow as an accent), dark live game, light pages, font Outfit, answers on light cards with a coloured letter. Replaces D88 and D96 for the colours. | Asked by the owner on 2026-12-28: the site looked childish. Approved from a preview of 4 screens. |
| A44 | The first letter of the name in a coloured square replaces the animal avatars (D89). | Chosen by the owner on 2026-12-28. |
| A45 | « Tu » on every page of the pupils and in every instruction of the 600 questions. « Vous » stays inside sentences that teach it. | Asked by the owner. |
| A46 | A2 and B1 questions show real photos (CC0 or public domain) when a good one exists. | Asked by the owner. |
| A47 | The legal pages lose `Projet de texte`: the school has accepted the texts and hosting in Germany. The notice (D30) returns only in the draft of the new texts of Part 5, never on the accepted ones. | Decided by the owner on 2026-12-28. |
| A48 | Footer: `© year name of the site · Créé à Genève par Hossein Kazempour`. One section in the legal notice names the editor, the city, the developer and the contact. No home address, no phone number. Replaces the wording of A36. | Asked by the owner on 2026-12-28. |

## Approved on 2026-12-28, version 2, part 1: security

| # | Decision | Reason |
|---|---|---|
| A49 | Four roles: `Contributeur`, `Enseignant`, `Administrateur`, `Propriétaire`. A page or WebSocket without a declared role is closed. There is always exactly one owner, and only the owner manages administrators. The first administrator of a running site becomes its owner. | Every signed-in account had the rights of a teacher. |
| A50 | Questions are `Officielle` (administrators only), `Enseignant` (private to the author) or `Communauté`. The 600 first questions are official. The import of a teacher creates private questions. Replaces A1 and D17. | A teacher must not change what everybody uses. |
| A51 | Teachers search official questions only while building a quiz. The list shows the statement, and the answer opens one question at a time. No export. | The bank must not be easy to copy. |
| A52 | A colleague can see and play a shared quiz. A private question in it can be neither changed nor copied. Replaces D45. | Sharing must not give the question away. |
| A53 | A two-step login with an app and 10 recovery codes is required for the owner and administrators, also on `/technique/`. | One stolen password opened the whole site. |

## Approved on 2026-12-28, version 2, part 3: competition and sound

| # | Decision | Reason |
|---|---|---|
| A54 | Awards after the podium, at most one per player: `Précision`, `Belle série`, `Belle progression`, `Esprit d'équipe`. None uses the speed. A player needs 5 questions and half of the game, and is measured only on questions they could answer. Equal results share the award. | Fair for a late arrival, and nobody wins by luck. |
| A55 | `Esprit d'équipe` exists only in team games: right answers given while at most half of the team was right, at least twice. | It is measured, not judged. |
| A56 | Only the top half reads its rank. The others read their right answers and the points missing to the next place. The big screen lists the top half at most, and at least the 3 places of the podium. Replaces the rank for everybody. | No pupil is shown as last. |
| A57 | Goal of the class: 70 % of right answers, the same calculation as the reports. | The whole class can win, whatever the ranking. |
| A58 | Four modes: `Classique`, `Précision` (the weight of speed goes to the answer), `Équipes`, `Évaluation`. 10 questions by default, drawn from every type; never more than 3 of a type in a row when the quiz allows it. A test plays the whole quiz in its order. | Asked by the owner. |
| A59 | The music and sounds are composed for this site by `scripts/compose_sounds.py` and published under CC0. 2.6 MB in all; a screen loads the effects and the chosen tracks only. Replaces D93. | Better than tones, with a clear licence. |

## Approved on 2026-12-28, version 2, part 4: teachers

| # | Decision | Reason |
|---|---|---|
| A60 | A guided tour of 5 steps opens once for each teacher. It can be skipped, and restarted from the dashboard or the help page. | Asked by the owner. |
| A61 | The checks beside the question form warn, they never block: two right answers, a missing explanation or a picture that gives the answer need a human eye. | A program cannot judge the language. |
| A62 | The printed poster opens the page where pupils type the PIN. Only the code in the lobby opens the game itself. | The PIN changes with each game. |
| A63 | Topics below 60 % are « à reprendre ». A review quiz takes 10 questions: those below 70 % first, then others with the same topic and level. | A short next lesson, built on the mistakes. |
| A64 | Before and after compares two games of one class, topic by topic. Every report says that names disappear and that results are not an official grade. | Nobody has a verified account. |

## Approved on 2026-12-28, version 2, part 5: open community

| # | Decision | Reason |
|---|---|---|
| A65 | Anybody aged 16 or older can open an account of contributor and publish without approval. Registrations are closed behind a switch that only the owner changes. | Decision of the owner. |
| A66 | A community item has immutable versions. PostgreSQL triggers refuse any change of a content, a version, a picture or a vote. | « Nobody can change it » must survive a mistake in the code. |
| A67 | A teacher adds the version on the screen, as a frozen copy with the collection `Communauté`. The copy does not name the author, whose page does. | The name must disappear with the account. |
| A68 | A correction applies when the author or an administrator accepts it, or with 2 votes of accounts at least 7 days old. A blocked account no longer counts. | Specified. |
| A69 | 2 serious reports hide a content, 3 objections about the answer remove it from community practice. | Specified. |
| A70 | The new legal text is a separate part of the privacy page, with its own « Projet de texte » mark. The text already accepted does not change. | Only the new part needs a review. |

## Approved on 2026-12-28, version 2, part 6: speed

| No. | Decision | Reason |
|---|---|---|
| A71 | Keep the current server: 200 players in one game are confirmed in about 200 ms (95 %). | The target is 300 ms. Eight full classes at once stay above it: see the launch review. |
| A72 | One privacy text instead of two, without "En cas de différence". Outdated details are corrected, the meaning stays. The join page keeps `nom de famille`; the error report of pupils says `N'écris pas ton nom.` | Asked by the owner. Two texts with a rule for conflicts are hard to read. |
| A73 | The top of the home page is dark petrol with moving letters, and a soft coral joins the yellow as an accent. The other light pages stay light. | Asked by the owner in the final work order. It changes A43 for the home page only. |
| A74 | Levels and topics are chosen on illustrated cards, by pupils and by teachers. A teacher gets an automatic quiz to check before saving. The search with filters stays, as `Choisir moi-même`. | Asked by the owner. A picture and an example help pupils who read little French. |
| A75 | Everybody with a confirmed account creates quizzes and hosts games. Verified teachers keep the official answers, the classes, the full reports and the assessment. | Work order of the owner, 2026-12-28. |
| A76 | Levels B2 and C1. The official bank grows from 600 to exactly 2000 questions: A1 400, A2 500, B1 550, B2 450, C1 100. The first 600 stay unchanged. | Work order of the owner, 2026-12-28. |
| A77 | Corrections after the independent review: questions with two correct answers, « tu » in every instruction, the font on every page, a header of two lines on phones, honest words after a perfect or a very short round, the complete sentence after an answer, and cards on « Apprendre ». | Work order of the owner, 2026-12-29. |

## Defaults

### Game

| # | Decision |
|---|---|
| D1 | Answers are graded when the question closes, not when received. No correctness value exists before closing, so none can leak. |
| D2 | An answer is confirmed only after its database commit. An answer that is not committed when the question closes is refused as late. |
| D3 | The first valid answer is final. The same answer sent again gets the same confirmation; a different one is refused. |
| D4 | Ranks use competition ranking: 1, 1, 3. |
| D5 | The leaderboard has at most 5 rows and the podium 3. Ties are listed by join time but show the same rank. Every student sees their own exact rank privately. |
| D6 | If the teacher ends the game during an open question, that question is cancelled and does not count. |
| D7 | If no eligible player is connected, the question waits for its deadline instead of closing early. |
| D8 | A game needs at least one player to start. |
| D9 | For a team, the average covers members who were connected when the question opened or who answered it. A pupil who left does not lower the team for the rest of the game. Rounded half up. |
| D10 | A late joiner enters the smallest team. |
| D11 | Nicknames are unique per game, ignoring case and repeated spaces. |
| D12 | A browser holds one player identity at a time. Joining another game replaces it. |
| D13 | Activity, for the 60-minute limit, means a teacher command, a join or the closing of a question. Open connections alone do not count. |
| D14 | The words of an `ordre` question are shuffled once per game, never into the correct order. Answers are compared by text, so two identical words are interchangeable. |

### Questions and import

| # | Decision |
|---|---|
| D15 | An import never updates an existing question. A known `id_externe` in the same source is a duplicate. |
| D16 | A source must already exist, like a topic. The 30 topics of the first file and the source `Création originale` are created in Phase 2. |
| D17 | Replaced by A50. `Publier directement` is for administrators only, as specified. Teachers publish afterwards, from the bank. |
| D18 | Images: JPEG, PNG, WebP, 2 MB. Audio: MP3, OGG, M4A, 5 MB. SVG is refused because it can contain scripts. |
| D19 | A question already used in a game is archived, never deleted. |

### Accounts, privacy, reports

| # | Decision |
|---|---|
| D20 | An invitation link expires after 7 days. Only a hash of its token is stored. |
| D21 | The first administrator is created from the command line. |
| D22 | A teacher sees nicknames in their own reports until anonymisation. |
| D23 | Anonymisation also erases typed `texte` answers, because a student may type personal data. Statistics are kept. |
| D24 | Success rate is the average quality over players who were connected at opening or who answered. |

### Foundation (Phase 1)

| # | Decision |
|---|---|
| D27 | Sessions last 12 hours, because teachers often use shared classroom computers. |
| D28 | Password reset links last 1 hour and work once. At most 3 per 15 minutes per account and 30 per address. The answer never says whether the account exists. |
| D29 | Accounts are deactivated, never deleted, so that their games and quizzes keep an owner. |
| D30 | Legal pages show `Projet de texte` until an administrator ticks that they were reviewed. |
| D31 | The Content Security Policy is a small middleware, because Django includes one only from version 6.0. |
| D32 | Git hooks run in the container, so the laptop needs only Docker and Git. |
| D33 | The production Compose file is written in Phase 6, with the reverse proxy. Until then CI only builds the production image. |

### Question bank (Phase 2)

| # | Decision |
|---|---|
| D34 | Questions are never deleted from the panel, only archived. This replaces the "never used" case of D19. |
| D35 | A duplicate is found by type, statement and answer, ignoring extra spaces, even if the known question is archived. As specified, the choices of a `qcm` do not count. |
| D36 | An original source must have no web address; an external source needs one for each question. |
| D37 | Saving or archiving a question closes its error reports. |
| D38 | An import preview expires after 24 hours. Only the person who sent the file can see it. |
| D39 | The file of rejected rows keeps the original values unchanged, so that it can be corrected and sent back. Its two extra columns, `ligne` and `motif`, are accepted by the import. |
| D40 | An empty `modifiee` means `non`. An unknown column refuses the file, because it is usually a spelling mistake. |
| D41 | The type of a question cannot change after its creation. |
| D42 | Teachers can report an error from the question page now. Student buttons follow A9. |

### Live game (Phase 3)

| # | Decision |
|---|---|
| D43 | Until Phase 5, questions with an image or audio cannot be added to a quiz, like `ordre` (A8), because their display is built then. |
| D44 | A quiz has at most 100 questions and a game 250 players, above the 200 of the load test. |
| D45 | Replaced by A52. A shared quiz can be viewed and copied, not played or changed. An administrator can do everything. |
| D46 | A question archived after being added to a quiz is marked `Ne sera pas jouée` and skipped. |
| D47 | Blocked words match whole words, ignoring case and accents, or the whole nickname without its spaces. Other names that merely contain one are accepted. |
| D48 | A removed player cannot reuse their nickname, but can join again under another one unless entry is locked. |
| D49 | A student can send 5 error reports per 10 minutes. Reports stay anonymous. |
| D50 | The server sends one full `state` message at each step instead of a different event each time. See `docs/protocol.md`. |
| D51 | The Redis client of the live messages waits 20 seconds, because the default of `redis` 8 (5 seconds) cut every quiet connection. A test covers it. |

### Classes and reports (Phase 4)

| # | Decision |
|---|---|
| D52 | The school year changes on 1 August. A class can be created for the previous, current or next year. |
| D53 | Deleting a class keeps its games and their reports, without a class. A game can change class at any time from its report. |
| D54 | Reports exist for finished games only. A cancelled question and a removed player do not count. |
| D55 | In a class report, the same question played in several games is one line. A question whose statement was corrected in between is a separate line. |
| D56 | The hardest questions are the 5 lowest rates under 100 %. Below 10 expected answers, a notice says that the rates are only an indication. |
| D57 | The export has one file for questions and one for players. A risky cell starts with an apostrophe, as OWASP recommends. |
| D58 | Anonymisation also covers removed players. `Joueur 1` is the first who joined. |
| D59 | The server also refuses to start a game without a player (D8). Until Phase 4 only the button did. |

### Practice, `ordre`, media and teams (Phase 5)

| # | Decision |
|---|---|
| D60 | A8 and D43 end here: every published question can be played and practised. |
| D61 | In a live game, the audio plays on the big screen only, because 25 phones playing together would be unusable. Phones show a reminder. In practice, it plays on the phone. |
| D62 | The big screen starts the audio by itself when the question opens. The timer runs meanwhile, so an audio question needs a longer time limit. |
| D63 | An `ordre` sentence has at most 30 words. An incomplete sentence is not sent. |
| D64 | A file used in a game cannot be deleted from the library, so that old games stay complete. |
| D65 | Teams are called `Équipe 1` to `Équipe 6`. The leaderboard then shows all teams, and the podium shows teams and the three best players. |
| D66 | Practice offers 5, 10 or 20 random questions of one level, for one topic or all. An accent mistake can be tried again. |
| D67 | Practice has no statistics for teachers: nothing is saved outside the browser session. |

### Launch (Phase 6)

| # | Decision |
|---|---|
| D68 | The production proxy is Caddy. It serves static and media files, so WhiteNoise is removed. |
| D69 | One production Compose file for two cases: alone on the server with its own certificate, or behind the proxy of existing sites. |
| D70 | The load test is a small program with `aiohttp` instead of Locust, because almost everything happens over WebSockets. |
| D71 | Backups are kept 14 days. Names leave them at the end of the retention period too: the dump is made from a copy in which names that would become too old are already replaced. |
| D72 | A restore renames the former database instead of deleting it. |
| D73 | The code reaches the server with `git push` over SSH. No GitHub account is needed. |
| D74 | `web` uses 2 workers. The load test shows that more are not needed for 200 players. |

### Images

| # | Decision |
|---|---|
| D75 | The drawings, photos and topic illustrations, with their catalogue and credits, are in `content/pictures`. `manage.py load_pictures` copies them into the media library and can run again. A file added by a teacher under the same name is kept. |
| D76 | SVG stays refused for uploads (D18). The drawings of the project are the only exception; a test checks that they hold no script and no link. |
| D77 | The label of a picture is its file name without the extension. It is shown as the answer after the closing. |
| D78 | A `qcm_image` question has no other image. |
| D79 | The site itself puts a non-breaking space before `: ; ? ! »` and after `«`, so that a sign never starts a line on a phone. |
| D80 | A question without its own image shows the illustration of its topic (`Topic.image`), so a question written by a teacher has a visual too. |
| D81 | Every uploaded image becomes a WebP file of at most 60 KB and 1280 pixels. The teacher states its origin: own work, CC0 or public domain, the last two with author and page. |
| D82 | An image sent with a question goes to the library even if the question has a mistake elsewhere, so the teacher does not send it twice. |
| D83 | Replacing the image of a question never changes the file itself, because past games may use it. |
| D84 | A photo is refused when its original page cannot be read, for example on rawpixel.com, even if Openverse says CC0. |
| D85 | On the big screen the picture stands beside the question, so that all choices stay visible at 1280 × 720. |
| D86 | The countdown is part of `QUESTION_OPEN`: `opened_at` is 3 seconds after the click. The `clock` process then sends the question, and a client that missed it asks again. |
| D87 | The teacher cannot close a question during its countdown, because nobody has seen it. An answer sent before `opened_at` is refused. |
| D88 | Replaced by A43. Each topic gets one of 8 colour families, computed from its name, so nothing has to be configured. |
| D89 | Replaced by A44. 24 avatars, given out so that a class sees different ones, changeable in the lobby only. Two players may choose the same one. |
| D90 | The streak badge starts at 2. An answer with a wrong accent ends the streak. |
| D91 | The reveal waits 1.2 seconds on every screen. The phone announces the final rank after the podium, so it does not spoil it. A page opened in the middle skips these waits. |
| D92 | At the reveal, the big screen plays the happy sound when at least half of the answers are right, otherwise the soft one. |
| D93 | Music and sounds are written for this site and made by the browser (Web Audio), so there is no file and no licence. Volume and mute are remembered on the teacher's device. No countdown sounds during an audio question. |
| D94 | The podium shows the first three teams; every pupil sees the rank of their team on the phone, and the report shows all teams. |
| D96 | 25 topic illustrations are three OpenMoji drawings on a paper shape, shared under the same CC BY-SA 4.0 licence. The first 5 are drawn for this site. A test checks that every question of the project has its own image or an illustrated topic. |
| D97 | On the phone, the picture is smaller above a written answer or words to order, so that the button "Envoyer" stays visible at 360 × 720. |
| D98 | The 439 questions of step 3 are in `content/questions/lot-02.csv` to `lot-10.csv`: 262 `qcm`, 84 `texte`, 75 `ordre`, 18 `qcm_image`. The right answer is spread evenly over A, B, C and D. |

### Teacher guidance

| # | Decision |
|---|---|
| D99 | The two screens of a test are the real pages of the game in two frames. Only the pages of a test game may be framed, and only by this site. |
| D100 | Students cannot enter a test game, even with its PIN. Starting a test ends the previous one of the same teacher. |
| D101 | The import skips the examples of the template, recognised by their content, not by their row. An example that the teacher rewrites is imported. |
| D102 | The form folds the duration, audio, source and licence, already filled for a question that the teacher writes. A new question without attribution gets `Question écrite par un enseignant`, not the text about AI. |
| D103 | A row shows all its problems at once, and the closest existing name for an unknown topic, source, image or audio file. |
| D104 | Replaced by A51. The lists of questions show the answer, and the reports the whole sentence of an `ordre` question, because many of them share one statement. |
| D105 | The pictures of the help page are made by `tests/test_e2e_guide.py`, which follows the help from the first sign-in to the import. |

### Settings and open source

| # | Decision |
|---|---|
| D106 | The 30 sample questions and the 5 illustrations drawn for the site are under CC BY-SA 4.0, like OpenMoji. |
| D107 | One part of the settings saves only its own fields, so two administrators can work at the same time. |
| D108 | The column `Player.avatar` stays unused for one release, so that the former version still works if the server has to go back to it. |
| D109 | The colour of a letter comes from the identifier of the player: neighbours never share one, and nothing is stored. The tiles are light, unlike the dark letters of the answers. |
| D110 | On the big screen, the picture leaves the result, so that the four rows and the explanation fit. The audio stays. |
| D111 | « Connecté » is only for screen readers. A network problem is shown to everybody. |
| D112 | `update_questions` brings a corrected question file to a site that already has the questions. What was edited on the site stays. |

### Security (version 2, part 1)

| # | Decision |
|---|---|
| D113 | The site recognises a browser with a signed cookie only, valid one year and worthless after a new password. Nothing about browsers is stored. |
| D114 | Only administrators, and teachers with a two-step login, get an email after a login from a new browser. Teachers often use several school computers. |
| D115 | The key of the authenticator app is stored in the database, readable: the site needs it to check a code. It is useless without the password. Recovery codes are stored as hashes. |
| D116 | Sounds become mono MP3 files of at most 3 minutes, written by a separate process with little time and memory. |
| D117 | A file of a teacher is private. Files of administrators form the library of the site. |
| D118 | Duplicates of an import are searched only among the questions that its author can already see. |
| D119 | Images and GitHub actions are pinned by digest. Dependabot proposes updates on the public repository; they are applied in the working one, then published. |
| D120 | Pillow 13.0.0 is still the latest version on 2026-12-28, so the exception for CVE-2026-137940 stays. The site uses neither ImageMath nor TIFF. |
| D123 | The certificate is a page that the teacher prints. The name is typed there, without a form, so it cannot be sent. |
| D124 | A loop repeats a quarter of a second at both ends of its MP3 file, because the format adds silence there. |
| D125 | Volumes, mute and chosen music are remembered on the teacher's device only. |
| D126 | A frequent wrong answer is shown only when at least 2 players gave it. |

### Community (version 2, part 5)

| # | Decision |
|---|---|
| D127 | The community is readable only with an account. Fewer robots, and no unchecked text on public pages under the name of the site. |
| D128 | A registration is not an account: the row waits 7 days, its link 2 days. The password is asked again on the link, so nobody opens an account with the address of somebody else. |
| D129 | Teachers choose a public name and accept the rules before writing. Their real name is never shown in the community. |
| D130 | Limits a day: 40 changes, 10 proposals, 30 comments, 5 serious reports. Only the number of publications can be changed in the settings. |
| D131 | After 3 refused reports, the reports of an account still reach the administrators but no longer hide anything. |
| D132 | An objection about the answer closes when the statement, the choices or the answer change. A question of rights closes only by an administrator. |
| D133 | A duplicate is searched in the community only. Comparing with the official bank would reveal what it contains. |
| D134 | Disposable domains: local copy of the CC0 list `disposable-email-domains`. To update it, replace `apps/accounts/data/disposable_domains.txt`. |
| D135 | Contributors delete their account alone. Teachers ask an administrator, because classes and games depend on them. |
| D136 | During a live game, a community question carries no label: the teacher has read and chosen it. The quiz page shows it. |
| D137 | A page is computed in one thread (`apps/core/handlers.py`), and the states of all players are read together (`personal_states`). Before, Django crossed between threads about ten times for each page, and 200 players needed over 1000 queries after each question. |
| D138 | Only `clock` closes a question early, five times a second. A check after each answer slowed down several classes. |
| D139 | The name of the site and the other settings shown on every page may be 1 second old in production. |
| D140 | A request with a null character gets a 400 page: PostgreSQL cannot store it, and no keyboard types it. |
| D141 | The date of a legal text changes only when the text that visitors read changes, also through a setting that it names, such as the host. |
| D142 | Search engines see six pages (`apps/core/public_pages.py`): home, join, practice, sources, privacy, legal notice. Every other answer carries `X-Robots-Tag: noindex, nofollow`. `robots.txt` forbids nothing, because a forbidden page can still be listed when another site links to it. |
| D143 | The picture for shared links and the icons are drawn by `scripts/make_site_pictures.py`. On a home screen the site opens in the ordinary browser: it does not work offline. |
| D144 | The galaxy of words (`static/js/sky.js`): one canvas on the home page and on the teacher's big screen, in the lobby and on the podium. Never during a question, on a phone in a game, or at the end of an assessment. Letters go out behind texts, so the contrast never depends on them. It keeps one still picture with `prefers-reduced-motion`, data saving, 2 cores or 2 GB of memory, and when 20 frames in a row are late. |
| D145 | The choice to stop the animations is not remembered: storing it would change the reviewed privacy text. |
| D146 | The drawings of the cards are original SVG files (`scripts/make_card_pictures.py`). Open Peeps and Open Doodles were free to use, but their black line style does not match our colours. The licence of unDraw forbids packs and copies of its service, so it was not used. |
| D147 | Grammar cards are words set in the font of the site, not pictures: no weight, and sharp at every size. The text of a card lives in `questions/domain/cards.py`, found by the name of the topic. A topic that an administrator adds or renames goes to "Autres thèmes", with its name as the cover, until the file names it. |
| D148 | An automatic quiz uses official published questions only. Levels, then topics, take turns, and each time the type used least comes next (`quizzes/domain/mix.py`). The easiest level comes first. |
| D149 | An automatic quiz stays in the session until it is saved, so an abandoned one leaves nothing in the list. Each answer shown counts in the daily limit of D122. |
| D150 | The two-step login by email: six random digits, stored with a keyed hash (an ordinary hash of six digits is guessed at once), 10 minutes, one use, 5 tries, 8 codes an hour and one a minute. The subject of the message never contains the code. |
| D151 | "Se souvenir de cet appareil" is not offered to administrators: their code is asked at every login. A new password, another method or switching off the second step forgets every device. |
| D152 | The offer of a second step is shown once, right after the first login. The method cannot be changed in one step: switch it off, then on again, with the password each time. |
| D153 | Legal texts live in the database, so `core/legal_changes.py` replaces only the sentences that a migration names. A sentence that the owner rewrote stays. |
| D154 | A member is the role `contributor`, shown as « Membre ». Members use every mode except `Évaluation`, start 10 trials and write 60 questions a day, and add no picture of their own, because nobody checks it. Closing the account deletes their quizzes, games and private questions. |
| D155 | Accepting a teacher needs a signed-in administrator: the email links to the list, where one click decides. A link that decides alone would work for everybody who reads the email. |
| D156 | A verified teacher whose address changes is a member until the new address is checked, by the list or by a person. Classes and reports are kept meanwhile. |
| D157 | Names in games of members are replaced after 23 hours, because the clock looks every hour and the promise is 24. Closed reports are deleted after 30 days. |
| D158 | The site is « busy » from 250 connected players (`GAME_BUSY_PLAYERS`): then only verified teachers start games. |
| D159 | The memory of the browser: `mej-choix` (last level, topic, number), `mej-progres` (only after « Oui »: five last results of each topic) and `mej-visite`, written by `static/js/memory.js` alone. It is an ordinary script in the head, so suggestions are there before the first drawing. A browser cannot erase by itself: after 90 days without a visit, the next visit erases first. |
| D160 | The table of the privacy page comes from `core/stored_data.py`, and a test compares it with the code. The form cookie now lasts 7 days instead of one year, `known_browser` 180 days instead of one year, and short messages use the session instead of a sixth cookie that the page did not name. |
| D161 | « Un mélange pour toi »: up to five topics of one level, first those with mistakes the last time, then those not seen for 14 days. An accent to review counts as something to review. |
| D162 | The public lessons are files (`content/lessons/*.toml`), read by `core/lessons.py`. A test refuses any sentence that exists in the question bank. The only structured data are the breadcrumb and the name of the site, as attributes on the visible text: an inline JSON script would add nothing and Google accepts both. No quiz or course mark: Google gives no result for our kind of page, or asks for information we do not have. |
| D163 | Google calls pages made in number for the search « scaled content abuse », whatever wrote them. So a topic without something useful to explain gets no page, and no page repeats a sentence of another one. |
| D164 | One rule for movement: `memory.js` writes `data-motion` on the page, from the choice of the person or else from the device. Style sheets and scripts read only that. The media query stays for browsers without JavaScript. |
| D165 | Why the celebration was not seen: « Reduce Motion » removed every effect, and after a page was loaded again at the end (an iPhone does so after a lock) it never played. Now it is stored as played only when it was really shown. |
| D166 | The phone shows a place only after the big screen: `ended_at` plus 1.6, 3.2 or 5 seconds, 5.4 for the others. Also without movement: before, such a phone came first. |
| D167 | Winners are places 1 to 3 with at least one point. The third of three reads « 3e place », because the podium already shows it, but never « sur 3 ». In a team game, the members of the first team who scored. An assessment has no place, only « good » from 80 % or « warm ». |
| D168 | A sentence of the card must be true for everybody in its group (`core/praise.py`). What the person did well is a separate line, computed from the answers. |
| D169 | Any whole number of questions, instead of D66 and A58. One rule (`core/question_count.py`), one form field, one control (`components/question_count.html`, `js/question-count.js`). Five limits in the settings, for the owner only: practice 1 to 100, game and automatic quiz from 3, game and quiz up to 100. |
| D170 | Too small, empty or not a whole number is refused with a sentence. Larger than what is available is lowered and said. A saved quiz of two questions still plays: the minimum is never above what exists. |
| D171 | The number the person asked for comes back when a larger choice allows it again. Without this, touching a small topic by mistake would lower it for good. |
| D172 | One drawing for all three (`questions/domain/drawing.py`): levels in turn, then topics, then the type used least. Practice was a pure chance before. |
| D173 | Dark mode is a second set of the same variables (`tokens.css`), inside `@media screen`, so that paper stays light. `memory.js` writes `data-theme` before the first drawing: no white flash, and the Content Security Policy is unchanged. Without JavaScript the site stays light. |
| D174 | New variables: `--on-petrol` (text on petrol, green or red), `--on-bright` (text on yellow or coral), `--picture` (light ground behind drawings with dark lines). The live game, the certificate, the covers and the previews keep the light set. |
| D175 | Every state that a browser test checks is checked again with the dark colours (`check_page`), about 130 states. |
| D176 | The site can be installed. The service worker (`templates/core/worker.js`, address `/application.js`) keeps only versioned styles, scripts, fonts and icons, and one page without data for a lost connection. Every page comes from the network. A file name changes with its content, so an old style never meets a new page, and nothing is reloaded by force. |
| D177 | The owner can switch it off (Réglages → Application): the address then gives a script that erases what was kept and removes itself, and every page does the same. Tested in Chromium and WebKit with the versioned files of production. |
| D178 | The offer to install is one link in the footer, never on a live page. It is hidden when the browser cannot install, once installed, and for 90 days after a refusal (`mej-installation`). Safari has no offer of its own, so there the link opens the guide `/installer/`. |
| D179 | B2 and C1 are shown to visitors only when a published official question exists at that level (`offered_levels`). The first three levels are always shown. |
| D180 | The new questions were written and checked by AI, never by a teacher: automatic rules, a separate checker that solves each question without the answer, then a second check of the French, the level and the explanation. What both found was corrected or rejected, and changed questions were solved again. |
| D181 | A question that is typed or put in order is worded so that every accepted answer is listed. Two orders that are both right are a reason to reject. |
| D182 | An automatic choice of questions takes the same picture twice only when nothing else is left in the topic (`balanced_mix`). |
| D183 | Our own scenes come from `scripts/make_question_pictures.py`, with the people of the cards. Their names and descriptions tell the situation, never the answer. Each topic has a drawing for questions without a picture of their own. |
| D184 | Two questions with the same type, statement and place of the answer count as copies. So « Quelle phrase est correcte ? » gets a short situation before it. |
| D185 | The font is `optional`: on a slow first visit the page keeps a common font of the same width, and the next page has Outfit. A late change moved the lines of some lessons (CLS 0.24 on a slow line), and loading the font first cost 0.2 s. |
| D186 | The speed of the celebration is only required on a machine that keeps up with a still page, and 20 pictures a second are enough for WebKit, which draws without a graphics card in the tests. |
| D187 | Every page preloads the font, and it stays `optional` (completes D185). Measured in Chromium and WebKit on normal and slow lines: Outfit on every page and no movement, for about 0.2 s more on a slow first visit. With `swap`, a font that comes very late still moves the lines of some lessons (CLS up to 0.27). |
| D188 | On a phone, « Créer un compte » stands beside the name, and the links of a signed-in person are one line that slides. The computer keeps its header. |
| D189 | The card at the end chooses its words by `Tone` (perfect, good, warm, or short under five answers) and its drawing by `Group`. The next challenge depends on the number of questions played. |
| D190 | « Argumentation », « Collocations », « Nuances et registres » and « Sens implicite » form the group « Expression et style ». |
| D191 | The complete sentence after an answer is built from the statement (`questions/domain/full_sentence.py`): no instruction, no verb between brackets, and the accepted answer closest to the one given. |
| D192 | `update_questions` also brings corrected choices and accepted answers. The question keeps its number, level and results, and what somebody corrected on the site stays. |
| D193 | A game can go on by itself, chosen before the start (asked by the owner on 2026-12-29). The clock of the server moves it, not the browser of the teacher. The right answer is always shown (6 seconds, or 4 to 30), also when everybody answered early, then the ranking for 4 seconds. « Pause » holds it, and any click on « Question suivante » ends the pause. Without a connected player it waits. The usual way stays the default. |
| D194 | Replaces A56 during the game (asked by the owner on 2026-12-29). After each question every phone shows the table of the big screen, and each player reads their own place and how it moved, also in the lower half. A player outside the table stands below it, on their own phone only: nobody reads the name of somebody else in the lower half. At the end A56 stays: the lower half reads its progress, not its rank. |
| D195 | Anybody creates a group game without an account (asked by the owner on 2026-12-29), and nothing else: no editing, no report, no list, no free text. `Game.teacher` is empty; the number of the game in the session of the browser is the only right to host it, on `/partie/` and `/ws/partie/`. Official questions only, 20 at most, never the mode Évaluation. The title comes from the site. Automatic by default, because the creator often plays too. |
| D196 | Limits of games without an account, fixed in the code: 6 an hour per browser, 12 per address (an IPv6 home counts as one address), 30 running games and 100 players for all visitors together, 30 players in a game, end after 15 idle minutes. When the site is busy (250 players), classes come first. The owner stops them all with one button in « Surveillance des parties »; the switch of the members is separate. |
| D197 | A game without an account is deleted completely 23 hours after its end, with names and answers. An open report keeps it until an administrator closes the report. |

### Rate limits (confirmed by the load test)

| # | Decision |
|---|---|
| D95 | Reactions: one a second for each player, and 8 a second on the big screen for the whole class. The others are dropped in silence. |
| D25 | Only failed PINs count: 10 per minute per browser, 300 per 10 minutes per address. |
| D26 | Failed logins: 10 per 15 minutes per account and address, 100 per 15 minutes per address. |
| D121 | After 30 failed logins in an hour from any address, an account accepts one attempt every 20 seconds, except from a browser that already signed in. |
| D122 | Practice: 150 answers an hour per browser, 2000 per address. A teacher opens at most 300 official questions a day and 300 pages of search an hour. This slows a copy down; it cannot make one impossible, because practice is public. |

## Risks

| Risk | Impact | Answer |
|---|---|---|
| Question closed twice, or an answer arriving during closing | Wrong scores | Row lock, state check, database constraints, concurrency tests |
| Correct answer sent too early | Cheating | Separate schemas for open and closed questions; a test inspects every message sent before closing |
| Weak school Wi-Fi | Lost players | Token cookie, full state on every connection, 5-second grace |
| Live message lost in Redis | Frozen screen | State version compared at every ping, then resynchronisation |
| One public address for a school | Students blocked | Only failures are counted, with a high limit per address |
| Error in an AI question | Wrong teaching | Two passes before import, error reports, public notice |
| A picture or its text gives the answer | Useless question | Every drawing looked at, neutral descriptions, tests |
| `channels_redis` not declared as tested on Python 3.14 | Unexpected failures | Python 3.13 |
| Pupils' data | Legal exposure | Minimal data, anonymisation, human review of the privacy page |
| Several accounts of one person | False votes, reports or objections | One confirmed address each, 7 days before voting, limits, history of votes, decision of an administrator. It cannot be excluded |
| Illegal or personal content in an old version | It stays in the immutable history | Hide the whole item. Real deletion needs a migration that lifts the trigger |
| Shared production server | Damage to other sites | Read-only inspection first, plan approved before any command |

## Suggestions, not in the specification

Not built unless approved.

- Let an author withdraw a contribution.
- Hide a single version of the history.
