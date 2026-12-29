# Live game protocol, version 1

Built in Phase 3, completed in Phase 5. Joining uses HTTP, because only an HTTP response can set the HttpOnly cookie. Everything live uses WebSocket.

## Joining

1. The student sends the PIN, then the nickname, with an ordinary form (`/rejoindre/`). The QR code opens `/rejoindre/<pin>/`.
2. The server checks the PIN, the lock, the nickname and blocked words, then creates the player.
3. It sets the `player_session` cookie: random token, HttpOnly, Secure, SameSite=Lax, 12 hours.
4. The page opens the WebSocket. Refreshing or reconnecting reuses the cookie.

## Connections

| Address | Client | Authentication |
|---|---|---|
| `/ws/jeu/<game_id>/` | Student | `player_session` cookie for this game |
| `/ws/pilotage/<game_id>/` | Teacher and big screen | Teacher session and game ownership |
| `/ws/partie/<game_id>/` | Big screen of a game without an account | Session of the browser that created this game. Same messages as above |

`game_id` is a random public identifier, not the PIN. The server checks the origin before accepting.

## Message format

```json
{"v": 1, "type": "answer.submit", "data": {"question": 3, "value": 2}}
```

- Every message is validated by a schema. Unknown types or fields are refused.
- Maximum size from a client: 4 KB. Repeated invalid messages close the connection.
- Times are UTC in milliseconds. `question` is the position in the game, starting at 1.
- `version` increases with each state change. Clients ignore older versions.

## States

```mermaid
stateDiagram-v2
    [*] --> LOBBY
    LOBBY --> QUESTION_OPEN: start
    QUESTION_OPEN --> QUESTION_CLOSED: deadline, all answered or teacher
    QUESTION_CLOSED --> LEADERBOARD: next
    QUESTION_CLOSED --> QUESTION_OPEN: next, assessment
    QUESTION_CLOSED --> FINISHED: next, assessment, last question
    LEADERBOARD --> QUESTION_OPEN: next, questions remain
    LEADERBOARD --> FINISHED: next, last question
    LOBBY --> FINISHED: end
    QUESTION_OPEN --> FINISHED: end, question cancelled
    QUESTION_CLOSED --> FINISHED: end
    FINISHED --> [*]
```

`LEADERBOARD` can also be ended by the teacher at any time. An idle game ends the same way after 60 minutes. Any other transition is refused with `invalid_transition`.

## Client to server

| Type | From | Data | Effect |
|---|---|---|---|
| `ping` | All | `client_time` | Presence and clock, every 5 seconds |
| `state.request` | All | none | Full state again |
| `answer.submit` | Student | `question`, `value` | Saves the answer |
| `feedback.submit` | Student | `question`, `understood` | `J'ai compris` or `À revoir`, changeable until the next question |
| `reaction.send` | Student | `reaction`: one of 6 names | Lobby only. Not stored; more than one a second is dropped |
| `game.start` | Teacher | `state_version` | First question |
| `question.close` | Teacher | `state_version` | Closes immediately |
| `game.next` | Teacher | `state_version` | Next step |
| `game.end` | Teacher | `state_version` | Ends the game |
| `game.pause` | Teacher | `paused` | Holds an automatic game, or lets it go on 3 seconds later |
| `entry.lock` | Teacher | `locked` | Opens or locks entry |
| `player.remove` | Teacher | `player` | Removes a player |

Teacher commands carry the version they saw. A double click therefore cannot skip a step: the second command gets `stale_state`.

`value` depends on the type:

| Question | `value` |
|---|---|
| `qcm` | Choice position, 1 to 4 |
| `texte` | Text, at most 200 characters |
| `ordre` | List of places in `choices`, in the chosen order. Every word exactly once |

`Signaler une erreur` is an ordinary HTTP form.

## Server to client

| Type | To | Content |
|---|---|---|
| `state` | All | Everything the current screen needs. Sent on every connection, on request and after every change of state |
| `host` | Teacher | Player count, entry lock, `is_paused`, `next_at` (when an automatic game moves on, or null), players (lobby only), `answered_count`, `expected_count`, `understood_count`, `to_review_count`. At most about twice a second |
| `reaction` | Teacher | `reaction`, to show for a moment |
| `pong` | One client | `client_time`, `server_time`, `version` |
| `answer.accepted` | One student | `question`, sent after the commit. No hint of correctness |
| `removed` | One student | Then the connection closes |
| `error` | One client | `code` and French `message` |

A single `state` message replaces separate events for each step. A client that missed something is therefore correct again after the next message. The public part is computed once for the whole game; only `me` is computed for each student.

| Field of `state` | Present |
|---|---|
| `state`, `version`, `server_time`, `title`, `position`, `question_count`, `mode` | Always |
| `question`: `position`, `type`, `level`, `topic`, `statement`, `choices`, `time_limit`, `opened_at`, `deadline`, `image` (`address`, `text`) and `audio`, or null | `QUESTION_OPEN`, `QUESTION_CLOSED` |
| `countdown`: `opens_at` | `QUESTION_OPEN` before `opens_at`. `question` is then null |
| `solution`: `text`, `correct_choice`, `explanation`, `distribution`, `can_report`, `streak_count` (players with 3 right answers in a row) | `QUESTION_CLOSED` |
| `leaderboard`: `rank`, `nickname`, `colour` (of the letter, 0 to 7), `score`, `previous_rank`, `previous_score` | `LEADERBOARD` (the top half, 3 to 5 rows), `FINISHED` (3 rows) |
| `goal`: `percent`, `target`, `is_reached` | `LEADERBOARD`, `FINISHED` |
| `ended_at`: the phones wait for the podium from this moment | `FINISHED` |
| `awards`: `title`, `reason`, `winners` (`nickname`, `colour`) | `FINISHED` |
| `teams`: `rank`, `name`, `score`, `player_count` | `LEADERBOARD`, `FINISHED`, in a team game |
| `me`: `nickname`, `score`, and `team` in a team game | Students, always |
| `me`: `is_playing`, `answer` | Students, during and after a question |
| `me`: `result` (`quality`, `points`, `understood`, `streak`) | Students, `QUESTION_CLOSED` |
| `me`: `player_count`, `right_count`, `played_count`, `rank`, `points_to_next` below the first place, and `team_rank` in a team game. In `FINISHED`, the lower half has no `rank` | Students, once the first question has closed |
| `me`: `previous_score`, and `previous_rank` from the second question | Students, `LEADERBOARD` |
| `me`: `celebration` (`group`: `winner`, `good` or `warm`, `title`, `sentence`, `next`, and `place` for a winner) | Students, `FINISHED` |
| `me`: `review` (`fact`, `right_count`, `played_count`, `topics`) | Students, `FINISHED` |

An assessment (`mode` is `evaluation`) sends no `question`, `solution`, `leaderboard`, `goal`, `awards`, `score`, `result` or rank after the start of a question. At the end, `me.review.questions` holds each statement, answer, solution and explanation, for its own student only.

For a `qcm_image`, each item of `choices` is a picture with an `address` and a `text`, like `image`. Its name is only sent as `text` of `solution`.

`distribution` counts each choice of a `qcm` or `qcm_image`; for a `texte`, it counts exact answers, answers with wrong accents and wrong answers; for an `ordre`, right and wrong answers.

For an `ordre`, `choices` holds the words, shuffled once for the whole game and never in the right order.

## Never sent before closing

The correct answer, accepted answers, explanation, strict accent setting, distribution of answers, and quality, points or changed scores. The words of an `ordre` question are visible, but only in their shuffled order. So are the pictures of a `qcm_image`, but not their names.

An automated test records every message of a whole game and checks this.

## Countdown

`game.start` and `game.next` open the question with `opened_at` three seconds later. Until then, `state` only says when it opens. At `opened_at` the `clock` process sends the same `state` again, same `version`, with the question. A client that has not received it 700 ms later sends `state.request`. `question.close` is refused during the countdown.

## Time

- The client estimates its clock offset from `ping` and `pong`, then draws the timer from `deadline`. The timer is only a display.
- The server records the reception time before any other work.
- Reception up to `deadline`: normal speed. Up to 500 ms later: accepted with `s = 0`. After that, or once closed: `answer_too_late`.
- The `clock` process closes the question 500 ms after `deadline`.

Early closing happens when every player who was connected at opening has answered, ignoring removed players and those disconnected for more than 5 seconds. At least one of the players still counted must be connected; otherwise the question waits for the deadline.

## Automatic games

With `auto_seconds` above 0, the `clock` process sends the game on, exactly like `game.next`:

| Screen | Time |
|---|---|
| `QUESTION_CLOSED` | 1.5 seconds of suspense, then `auto_seconds` to read the answer. 3 seconds in an assessment |
| `LEADERBOARD` | 4 seconds |

The questions close as in any game. `game.next` still works and ends a pause. While no player is connected, the game waits.

## Reconnection

- The client retries after 0.5, 1, 2, 4, then every 5 seconds, with a small random delay, and shows `Reconnexion…`.
- The first message received is always `state`.
- If a `pong` shows a newer `version`, the client sends `state.request`. This repairs a lost live message.
- If an answer was sent but not confirmed, the client sends it again. The server never saves it twice.
- Several tabs may use the same player; they all show the same state.
- If the teacher disconnects, the open question still closes on time and the game waits. An automatic game goes on.

## Error codes

| Code | Meaning |
|---|---|
| `invalid_message` | Refused by the schema |
| `invalid_transition` | Not possible in this state |
| `stale_state` | The command was based on an old state |
| `answer_too_early` | Sent during the countdown |
| `answer_too_late` | Question closed or time over |
| `already_answered` | A different answer was already saved |
| `not_eligible` | The player joined after this question opened |
| `rate_limited` | Too many messages |

Closing codes: `4400` repeated invalid messages, `4401` not authenticated, `4404` unknown or forbidden game, `4408` removed. The client does not reconnect after them. The teacher's rights are checked again at every command.
