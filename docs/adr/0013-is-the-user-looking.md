# 0013: Is the user looking? A closed tab is told to the agent

## Status

Accepted (2026-11-26).

## Context and Problem Statement

The agent hands the turn to the user in the browser (questions, the ADR, the
plan, a review gate) and waits there, often for an hour (`grill wait
--timeout 0`). When the user has closed the tab, or never opened the session,
nothing tells either of them: the agent waits for someone who does not see the
question, and the user sits in the chat wondering why nothing happens
(issue #5).

The server could not tell either. A session's page holds one event stream, but
htmx pauses it whenever the tab is hidden (another tab in front, a minimised
window): to the server a tab in the background, where the user of a coding
agent usually has it, looked exactly like a closed one. Keeping the stream open
in hidden tabs is not an option: browsers allow six connections per server over
HTTP/1.1, and a handful of bbq-me tabs would stall each other.

## Decision Outcome

- **Presence** (`platform/presence.py`: plumbing, in memory, per server). A
  session is *watched* while
  - a tab holds its event stream (a visible tab), or
  - a hidden tab said it is still there less than three minutes ago: the page
    posts `hidden` to `/ui/presence` when it goes to the background and again
    every minute, `visible` when it is back, and `left` (a beacon on
    `pagehide`) when it is closed or goes elsewhere;
  - and for ten seconds after the last sign of either, so a reload or a short
    trip to another page is not a closed tab.

  A tab that vanishes without a word (a crash, a discarded tab) runs out with
  its last "hidden". Each server knows the tabs of its own browser, which is
  the browser of the person its agent works for (ADR 0011).
- **The agent is told, the user is not nagged.** bbq-me never opens a browser
  by itself after the start. Instead:
  - Replies that hand the turn to the user (`grill ask`, `grill done`,
    `grill revise`, `plan submit`, a step done at a review gate, `exec status`
    while paused) and every wait that times out end with a paragraph when no
    tab shows the session: tell the user in the chat, with the link, or open it
    for them with `bbq-me --session ID open` (which now goes straight to the
    session's page).
  - A running wait (`grill wait`, `plan wait`, `exec wait`) ends when the last
    tab that showed the session goes away: HTTP 408 and exit code 3 like a
    timeout (`{"status": "tab_closed"}` with `--json`), with the same advice
    and "run the same wait again". Only a tab that goes away ends a wait: one
    that starts without a tab just waits, so the agent is not caught in a loop
    of waits that end at once.
  - `bbq-me session show` says whether a tab shows the session (`watched` in
    JSON): the test an agent can run at any time.
- `feedback --wait` is not ended by a closed tab: it waits for comments, which
  the user may or may not make, not for a turn the agent handed over.

## Consequences

- Good: a closed tab costs the user one line in the chat instead of an hour of
  mutual waiting.
- A tab in the background keeps counting as "looking": presence means the page
  is open, not that the user reads it. The page's title ("● Your answers")
  and the chat are what call them back.
- Presence is not stored and not an event: after a server restart every
  session is unwatched until its page reconnects (htmx does so by itself).
- Browsers throttle timers of background tabs; three missed pings in a row
  make a hidden tab look closed. The agent then tells the user about an open
  tab, which is harmless.
