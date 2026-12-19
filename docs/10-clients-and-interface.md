# 9. Clients & Interface

Every front-end is a renderer for the same event stream. Nothing below is a
feature of "the web version" — it's a presentation of engine data that the CLI
also has access to.

## The player interface

The web client's layout, on a desktop. Everything in it is driven by events:

```
┌──────────────────────────────────────────────────────────────────────────┐
│ Day 3 · dusk · Troll Bridge · light rain · 46°F     hitpoints ▬▬▬ 38/50  │
├────────────────────────────────────────────┬─────────────────────────────┤
│                                            │ Map  Character Pack Journal │
│  ▸ MEMORY                                  ├─────────────────────────────┤
│                                            │        ○ Dark Mtn           │
│  The troll unfolds itself from beneath     │        │                    │
│  the bridge, and the bridge seems glad     │   ●────┼──── ○ Hagan's      │
│  to be rid of the weight.                  │  Fenmoor│       Castle      │
│                                            │        ◌ Troll Bridge       │
│  "Toll," it says. "Ten gold, or swim."     │                             │
│                                            │  ● here ◍ visited ○ known   │
│  ▸ Pay the toll (10 gold)                  │                             │
│  ▸ Try to talk it down                     │                             │
│  ▸ Draw your sword                         │                             │
└────────────────────────────────────────────┴─────────────────────────────┘
```

And on a phone, where the panels become sheets over the story:

```
┌────────────────────────────┐
│ Day 3 · dusk · Troll Bridge│
│ hitpoints ▬▬▬  stamina ▬▬▬ │
├────────────────────────────┤
│ "Toll," it says. "Ten      │
│ gold, or swim."            │
│                            │
│ ▸ Pay the toll (10 gold)   │
│ ▸ Try to talk it down      │
│ ▸ Draw your sword          │
├────────────────────────────┤
│ Story Map Me Pack Journal ⚙│
└────────────────────────────┘
```

Three rules shape it, all learned from an earlier layout that gave the story,
the choices, the map and the character sheet a fixed quadrant each — and was
cramped everywhere as a result, worst of all on a phone, where the quadrants
stacked into one long page to scroll up and down:

- **The story and the choices are one column.** The choices sit directly
  under the lines that led to them, the way a reader expects; reading in one
  place and acting in another is what made the old layout feel clunky.
- **The status bar is across the top, always.** The simulation made visible,
  and it should never be absent: place, time, weather, temperature, and the
  player's vital and effort pools as numbers. It's what tells the player the
  world is running whether they act or not.
- **Everything else is one tap away, never all at once.** The map, the
  character, the pack, the journal and settings share one tabbed panel
  beside the story on a desktop (its width is the one divider a player can
  drag), and a bottom tab bar on a phone that slides each up as a sheet over
  the story, with "Story" to put it away. One set of tabs serves both, drawn
  differently, so nothing is rendered twice.

### The map

The single highest-value graphical element, and the reason a web client is worth
building at all.

- Nodes are locations, edges are routes. Edge length reflects `ticks`, so
  distance is legible at a glance.
- Fog of war: unknown / heard-of / visited / current, each visually distinct —
  and distinct by *shape*, not only by color. Discovery is a reward, and the
  scale runs from hollow to solid as the player learns a place: `○` heard of,
  `◍` been there, `●` here.
- Routes show what the player has learned about them — a road they've been
  ambushed on twice should look like it.
- Weather overlay per region, so an approaching front is something you can *see*
  and plan around.
- Click a known location to travel; the route preview shows estimated ticks under
  current weather and the waypoints you'd pass.
- Layout from authored `mapPosition` when present, force-directed otherwise, so
  authors get a decent map for free and a beautiful one if they care.
- On a phone, pinch to zoom and drag with two fingers to pan (one finger on
  the empty map still drags); **+** and **−** buttons beside the map zoom
  about its centre for anyone who can't pinch. The same hook, so the map
  editor and scene graph pinch too.
- Scroll to zoom, drag the empty map to pan, with a "reset view" link once
  you've moved away from the fitted view (`useSvgPanZoom`, `web/src/panzoom.ts`) —
  the same mechanism the map editor and scene graph use for the same reason:
  a handful of places fits fine in a static box, a sprawling world doesn't.

Click-to-travel works because the projection says so. `Place.choice` is the
index of the option currently on offer that goes there — only the engine knows
that "Take the north road" is the one that walks to Hagan's Castle, and a
client that matched prompts to place names by their wording would be guessing
at content and would break on the first author who wrote "Head north". An
option the player cannot afford is not a way out: it stays on the menu, where
the author's hint says why, and the map does not pretend the place is
reachable.

Map features (rivers, coasts, forests; [schema](04-schema-reference.md#mapfeature))
are drawn first, under everything: a line is a stroked path, an area is a tinted
polygon, each styled by `kind` with theme tokens so dark mode works, and any
unknown kind falls back to a neutral grey. They are presentational and the
client holds no rule about them. They are drawn only on an authored layout,
because their coordinates are `mapPosition` coordinates, which the force
layout does not use. Which ones arrive is the projection's decision (a feature
near a place the player knows), so there is nothing to hide on this side. The
terminal map lists the named ones as a "lay of the land" line.

In the force layout a road's rest length is proportional to its `ticks`, which
is where "edge length reflects `ticks`" is literally true — a six-tick road
settles about three times as long as a two-tick one. The layout is seeded from
the place ids rather than `Math.random`, so a world lays out the same way
every time it is opened; a map that rearranged itself on reload would be
unreadable in a different way each time.

What is not done yet: the route preview, and roads showing what the player has
learned about them. Both want the projection to carry more than it does.

### Combat view

Takes over the story column during a fight, laid out top to bottom in the
order a player needs it. From [Combat](07-combat.md), what needs rendering:

- **Both sides first**: each combatant's vital pool as a number against its
  cap as well as a bar, stamina under the player's own. A player deciding
  whether one more misread will drop them needs the number, not a guess.
- The **tell**, prominently, in words — this is a text game and the tell is prose.
- A **timing bar** that drains over `windowMs`, with the sweet zone marked
  and its two marks *named* above it: `now`, moving, and `perfect`, fixed. A
  white line and a gold line are a guess until something says which is which.
- Defense choices as keys/buttons, each saying what it beats — the counter
  matrix read backwards, so it only names this foe's moves — until the player
  turns the training wheels off. Fleeing, eating and recovering sit in a
  smaller row beneath, out of the thumb's main reach.
- Stamina and momentum, always visible, since they're the resources being managed.
  Each answer shows its stamina cost, and one the player cannot afford is
  marked "too tired — needs N" (muted but still pressable — the choice is
  theirs). The stamina meter turns amber and reads "winded" as soon as any
  answer is out of reach, "exhausted" when none is affordable; Recover is then
  emphasised with what it gives back. A fight that is about to begin with
  stamina under ~30% warns once, at the gate.
- **Opponents tire too.** `combat.responses` carries `foes`, and the combat view
  marks an opponent "tiring" (below 40% of its stamina) or "winded" (cannot
  afford its cheapest attack) beside its name.
- **A winded enemy's opening** (`combat.tell` and `combat.responses` with
  `opening: true`) is a banner — "The troll is winded — your opening!" — over
  two buttons, *Press the attack* and *Catch your breath*. There is no timing
  bar, no footwork row and no pause, in any mode: it is a decision, not a
  reflex. The answer is an ordinary `combat.input` (`press` or `recover`) with
  no `elapsedMs`.
- Per-exchange feedback that names *why*: "Clean parry — you read the thrust."
  Attribution is what turns outcomes into learning.

That feedback is shown **in the fight panel itself**, as a beat between one
tell and the next: the read in a word, why in a sentence, damage both ways,
and on the clock where the answer landed against `perfect` (which only the
client knows — the engine reports precision, not early or late). It used to
go only to the transcript, elsewhere on screen, at the moment the next tell
took the panel; a player lived through an exchange and learned nothing. The
beat buys no time: no window is open during it, and the next one opens when
the next tell is shown. After a misread it names the move and what beats it —
but only when the tell named it, since a vague tell explained afterwards would
make the browser the easier game.

**The fight fits the screen — a phone's included — with no scrolling.** The
top bar stops being the status strip and becomes the **fight bar**: both
pools as numbers and bars, the player's stamina under theirs, and the damage
chip on whichever bar just took a hit. The tab bar is put away for the length
of the fight, and the story lines above the fight are not shown once the first
tell is up (they remain in Memory). What is left is split two ways: the tell
takes the flexible middle (and scrolls inside itself if it must), while the
timing bar, footwork and answers are **pinned to the foot of the screen** and
never move. The "what beats what" table is a closed disclosure — each answer
button already names what it beats — so it costs no height until opened.

**Pause** (timed fights only) sits in the small row beside flee, eat and
recover. Pressing it during a live window sends `recover` with the whole
window spent — the player deliberately takes the blow, exactly as when the
window expires — and the fight then **holds**: the next tell is not shown and
no clock runs, under "Paused — you took the blow to stop the clock. Resume
when ready." Resume shows the next tell and opens its window then, the same
move the end of a result beat makes. Pausing during a result beat or
breather sends nothing, since no clock is running. It costs the blow because
a pause that was free would change outcomes in one front-end only: the
terminal has no pause and needs none, being turn-based, and its reflex mode
has no natural equivalent. Taking the blow keeps every front-end's fight the
same fight.

**How to play** is a short modal sheet (a few paragraphs: reading the tell,
the clock, stamina and wind, a tiring enemy and its opening, range, fleeing),
reachable from the main menu and from a **Help** button in the fight's small
row. Its text is presentation, not engine (`web/src/howToPlay.ts`, mirrored
for the terminal in `mace/cli/howto.py`), and it does not name move types as
universal, since the counter matrix is pack content. It closes with its
button or Escape. Opening it mid-fight is never free time: with a window
draining it goes through Pause, taking the same blow and holding; where no
clock runs (the gate, a result beat, an opening, a tactical fight) it costs
nothing but still holds the fight. In the terminal, `?` or `help` at the
menu prompt and at an untimed fight's prompt prints the same text; in a
timed fight a key is read against the deadline, so help is not offered there
(read it from the menu first).

A staggered answer's beat reads "Too tired", not "Wrong read", and says why:
what the answer needed, what the player had, and that it failed whatever the
timing. Without that, a player doing everything right just keeps losing and
cannot tell why.

When the fight ends, the panel holds a **summary** until the player moves on:
tells read against tells faced, average timing, damage, spoils, and the foe's
moves tallied worst first, with what beats the ones the player kept missing — and,
if any answers staggered, how many and how to avoid it (recover when the bar
turns amber, eat before a fight, rest before setting out — and that swinging
tires an enemy too, so a winded one is worth pressing).

In `tactical` mode the timing bar is absent and everything else is identical.

Two things the web client had to get right, and they are the same thing twice.
The bar marks the spot the engine actually rewards: `precision_of` puts the
sweet spot three quarters of the way through the window and falls off linearly
half a window either side, so the bar marks three quarters and shades the band
worth answering in. A bar that marked somewhere else would be worse than no
bar. And **a window that runs out spends itself** — the browser sends
`recover` with the whole window gone, exactly as the terminal does on a wrong
key or no key, because a front-end whose window is kinder than the other's is
a different game with the same content.

The keys are the terminal's keys too, by the same rule (`keys_for`): first
free alphanumeric of the label, then a digit. A player who learns a fight in
one front-end and finishes it in the other should not have to learn them
twice, and `tests/test_web_wire.py` records the terminal's bindings so the
client's tests can prove the two agree — including the case nobody would
guess, where `Bread` walks past `b` and `r` to land on `e`.

Momentum is shown as the multiplier `combat.responses` carries, in words,
rather than as a bar: the wire states the value and not its ceiling, and a bar
would have to invent one.

### Before the fight, and the beat after a line

A scene's `say` line may carry `pause: true`: the author wants a beat before
what follows. The CLI waits for Enter; the web client shows a **Continue**
button, holding the rest of the frame (later lines, the menu, a fight) until
it is tapped, one pause at a time. A resumed save and a stored transcript do
not pause again, and a frame that ends the game is not held.

A fight is never sprung on the player. When a frame carries `combat.begin`
after narration, the client shows the narration as it would any scene and then
one **Face it** button; the fight screen, and any clock, open only on the tap.
Under the narration it shows who is faced, from `combat.begin`: each foe's
name, `description`, and `wielding` ("Armed with: Club") when it holds a
weapon. Auto-mode fights end in one frame, so their foes are shown on the
summary instead. While the intro or a pause is pending, the map, pack and
Workbench do nothing and the tab bar is away.

Timed fights take **two taps**: "Face it", then the existing "Begin the fight"
gate on the first tell. This is deliberate. The gate exists so reading the
tell and finding the answer never costs time; starting the clock on the intro
tap would start it on a tell the player has not read.

The result of each move waits for the player too. After an answer the fight
panel shows the result beat (the read, the damage both ways, where the answer
landed in the window) and keeps it until the player presses **Continue**
(Enter or Space also work; the button takes focus). This is the same in timed
and untimed fights. Only then does the next tell appear, and a timed fight's
window opens at that moment, so the time spent reading never counts against
it and `elapsedMs` is measured from when the tell is shown. Auto-mode fights
have no beats. The last exchange of a fight has no next tell for a beat to
precede: the Aftermath, which also waits for Continue, states it ("Last
exchange: ..."). If timed fights should one day flow on their own, that
belongs in a setting, default off; there is none today.

### The CLI

Not a fallback — a real client, and the one that keeps the project honest, since
anything the terminal can render is provably engine data rather than UI logic.

- Same event stream, rendered as text with ANSI color.
- An ASCII map view on demand — `m` at the prompt. It draws the same atlas the
  web client will draw as SVG, plotted from `mapPosition` where an author set
  one and listed where they did not, so fog of war, route lengths and the
  weather overlay are all provably engine data before a browser is involved.
- Combat via single keypress against a monotonic deadline.
- The status line as a persistent bottom row.
- `mace author` — the whole wizard, rendering the same declarative steps the
  web client will. It is the proof that the flow graph is data: the terminal
  contains no questions.

## Technology

**Web client:** React + TypeScript, Vite, installable PWA (offline manifest +
service worker). No heavy game framework — this is a text UI with a graph view.
The map is SVG, which is cheap, accessible, themeable, and prints.

It lives in `web/` and holds no rules. Panels render `frame.view`, the
transcript renders `frame.events`, and `web/src/protocol.ts` is the only file
that knows the wire — a panel that wants something not on it gets a field on
`mace/session/view.py`, not a computation of its own. Its tests replay frames
recorded from a real playthrough, and `tests/test_web_wire.py` fails when the
engine stops sending what was recorded, so the client cannot keep passing
against a protocol that has moved.

**The same build is also the wizard**, at `#author`, and it is held to exactly
the same bar: it renders screens `mace.wizard.studio` projects and contains no
questions. `/api/author` only exists when a process opts into it — `mace
author --web`, which opens exactly one pack chosen on the command line, or
`mace dev`, which opens every pack under `--games` and lets the browser pick
one — because authoring writes to the author's disk and a bare `mace serve`
never does, so a hosted game has no way to reach a filesystem. See
[Authoring](09-authoring-and-wizard.md#the-authoring-session).

**Where the engine runs:** the engine is Python and stays Python.

- **Phase 4** — FastAPI serves sessions over HTTP/WebSocket; the browser is a
  thin renderer. Simplest path to something playable in a browser.
- **Phase 5** — the same engine compiled to WASM via Pyodide, running entirely
  client-side. A static build deployable to GitHub Pages, playable offline, with
  no server to run or pay for. This matters a great deal for a hobby community
  project.

  `mace bundle` writes the `mace` package and every content pack into one
  350 KB zip. A worker starts Pyodide, unzips it onto `sys.path`, and drives
  `mace.browser.Runtime` — the third front-end, sitting in the package beside
  `mace.cli` and `mace.api` so it is linted, typed and tested with everything
  else. It hands out the same frames `mace.session.frame` builds, so the
  client cannot tell it from the service.

  **The client is not told which it has; it asks.** It probes `/api/games`,
  and falls through to the engine in the tab when nothing answers. One build
  serves the hosted deployment and the static one, and an offline tab in a
  static deployment simply plays. The author client (`#author`) decides the
  same way with its first call: JSON from `/api/author` means `mace author
  --web` is serving it, anything else means the wizard runs in the worker
  (`mace.browser.Authoring`), so the static build needs no server to author.
- **Later, if needed** — a TypeScript port of the engine, verified against the
  Python one by the golden replay tests. Only worth doing if Pyodide's download
  size proves to be a real barrier; the decision can wait for data.

See [ADR-0005](decisions/0005-python-core-with-pyodide.md).

### The offline shell

In a **static** deployment there is nothing to be offline from: the engine, the
worlds and the runtime are all same-origin files, the service worker caches
them on the first visit, and the second visit plays with the network off. The
wizard joins it there ([ADR-0013](decisions/0013-the-wizard-runs-in-the-tab.md)):
an author's projects live in the tab, and the network is needed only to save
to GitHub, publish, or play someone else's game by link. The
shell below is what a *hosted* deployment can do — which is less, and says so.

The author's games in the tab are their own projects, not the games MACE
ships. The first visit copies one shipped game in so the picker is not empty.
After that, the picker's *Start from a game MACE ships* lists every bundled
game the author has no copy of, including ones a later release adds, and
copies one in on request (`GET /api/author/games` carries `examples`; `POST
/api/author/examples` copies one and opens it). Under `mace dev` the shipped
games already are the author's games, so the list is empty.

The service worker fetches what it caches with `cache: "no-cache"`. GitHub
Pages serves every file with `max-age=600`, and `mace-bundle.zip` keeps its
name from one build to the next, so a plain fetch in the ten minutes after a
deploy could cache last build's worlds under the new build's client. A
client and engine that disagree about the wire crash. The root error boundary
(`Crashed.tsx`) then shows a Reload button rather than a blank page.

Moving between the game and the wizard is a page load (`./?author`,
`./?play`; see `frontEnds.ts`). The two share one worker, and a page load is
what lets the wizard's unsaved-changes warning ask first.

The client is installable: a manifest, an icon, and a service worker written
by hand rather than generated, because what it has to do is small and a
build-time precache manifest is a dependency and a moving part between a
player and a page that loads. It caches what the page asks for as the page
asks for it, so the first online visit fills the cache and a later visit
without a network gets the shell back out of it.

The API is deliberately never cached. A stale frame is a stale world: it would
show a player a menu the session has already moved past, and they would click
it and be told no.

So what an installed client can do with no network is load, say exactly that,
and point at the save — which is local, and is the whole playthrough. That is
the honest shape of it until the engine moves into the tab
([ADR-0005](decisions/0005-python-core-with-pyodide.md)), at which point there
is no server to be offline from.

### Playing from a link

A game does not have to be in this repo to be played. The static client opens
one straight from a public GitHub repo, with no token and no server of ours
([ADR-0014](decisions/0014-games-live-in-their-authors-repos.md)):

```
?game=github:<owner>/<repo>/<path-to>/<game>.zip[@<ref>]
```

- `owner`, `repo`: a GitHub user or organisation and a repository, public.
- `path`: where the game's `.zip` is inside the repo, slash-separated. Every
  segment is letters, digits, `.`, `_` or `-`, and never `.` or its double.
- `ref`: a branch, tag or commit. Leave it off for the repo's default branch
  (`HEAD` on `raw.githubusercontent.com`). A commit pins the link to exactly
  the game you tested.

The file is the zip the wizard's **Share** button writes
(`mace.wizard.share.export_pack`: `pack.yml` at the top, the content beside
it). The client reads it from
`https://raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>`: no API, no
rate limit, and the host allows cross-origin reads. The link opens the game
directly, with a banner, *Playing X from github.com/owner/repo, not reviewed by
MACE*, and a link to the repo.

What makes this safe to hand to a stranger is that nothing about it is trusted
(content packs are community input; see [Architecture](02-architecture.md)):

- **The link is checked before anything is fetched.** Every part must be made
  of the characters GitHub allows. A `.`-segment, an empty segment, a query
  string, a backslash, a ref that is not a ref: the page says it is not a game
  link and stops.
- **The download is capped** at 5 MB, by the size it announces and again by the
  size it turns out to be.
- **The engine takes it in defensively** (`Runtime.add_remote` in
  `mace.browser`): entries that would land outside the game's directory are
  refused, the zip may hold at most 2000 files and unpack to 5 MB, the manifest
  must be a game with an id the bundle does not already use, and it goes
  through the same loader and validator as anything in `packs/`. Nothing is
  added unless all of that passes, and a refusal changes nothing.
- **It may `require` only what the bundle holds**: `mace.core`, `fantasy.core`
  and the games shipped with the site. Asking for another library gets a
  message naming it and listing what is there.
- **The text is rendered as text.** Whatever a refused game said is shown
  escaped, never as markup.

**The short form, for a published game.** A game published to its author's
`mace-games` repository (*Publish* in the wizard, or `mace publish`) plays from

```
?game=github:<owner>/mace-games/<id>[@<ref>]
```

The repository must be called exactly `mace-games` and `id` is the game's id
(lower-case letters, numbers and dashes, at most 63), or the page says it is not
a game link. The client reads `games.json` from the repo root
(`raw.githubusercontent.com/<owner>/mace-games/<ref>/games.json`; the format is in
[Library & community](11-library-and-community.md#published-games-the-layout-and-gamesjson)),
finds the entry with that id, and fetches exactly the files it lists from
`<id>/`, a few at a time. It is as strict as the zip form: a file name must be a
plain relative path (letters, numbers, `.`, `_`, `-`, `/`; no `.`/`..` segment,
no URL, no repeats), `pack.yml` must be listed, at most 2000 files and 5 MB in
all (by what is announced and by what arrives), `games.json` itself at most
1 MB. Then the files go to the engine (`Runtime.add_remote_files`), which
checks names and sizes again, packs them as the zip `add_remote` takes, and
runs the same defences, loader and validators. A missing `games.json`, an id
that is not in it, a file that is listed but absent, or an index MACE did not
write each gets its own plain message. Saves are keyed `github:<owner>/mace-games/<id>`.

Saves for a linked game are kept apart from the bundled games' save, under a
slot keyed by `owner/repo/path` (not the ref, so a fixed version carries on the
same playthrough; a divergence is the ordinary save-versions warning). A linked
game is fetched every time the page opens, and is **not cached for offline**: the
service worker caches this site's own files only, so with no connection the
shell opens and says that GitHub could not be reached, rather than pretending.
The engine and the bundled games still play offline as before.

A developer can try the whole path without a real repo: on a page served from
`localhost`, `&raw=http://localhost:<port>/<dir>` replaces
`raw.githubusercontent.com` as the place raw files are read from. It is refused
on any other host, and for any target that is not itself local.

### Browsing games

The main menu has a **Browse games** link (`web/src/panels/Browse.tsx`) for
players who have no link to follow. It has two shelves:

- **Featured** lists the games that ship in this copy of MACE (the gallery:
  accepted submissions are merged into `packs/games/community/`), with the name,
  description and version the engine already sends in `GameSummary`. Choosing
  one returns to the main menu with that game picked, to start exactly as a
  game chosen there. Nothing about the wire changed for this.
- **Games by an author** takes a GitHub username (or `owner/mace-games`),
  checks it against GitHub's own name rules *before* fetching anything, and
  reads `https://raw.githubusercontent.com/<owner>/mace-games/HEAD/games.json`
  through the same code as playing a published game (`browseAuthor` in
  `remote.ts`: same 1 MB cap, same `games.json` reader). Each entry shows its
  name, description and version and is a plain link to
  `?game=github:<owner>/mace-games/<id>`, so opening it is the play-link path
  above and no other. Entries whose id could not form a play link are left
  out. Everything fetched is rendered as text. A repo with no `games.json`, a
  `games.json` MACE did not write, a server error and a network failure each
  get their own plain-words message.

Like linked games, an author's games are not reviewed by MACE, and the page
says so.

### The session service

`mace serve packs/` runs it. It is a front-end like the terminal is a
front-end: it drives a `mace.session.Session`, hands out the ordered event
stream and the view-model, and holds no rules, no balance and no prose of its
own. A bug that shows up here is a bug in the engine, or it is a bug in the
JSON.

| | |
|---|---|
| `GET /api/games` | What there is to play |
| `GET /api/games/{pack}/creation` | The character-creation question, or `asksAnything: false` |
| `POST /api/sessions` | Open one. `{pack, seed, combatMode, character}`, or `{save}` to carry one on |
| `GET /api/sessions/{id}` | Where it stands, and what it last said |
| `POST /api/sessions/{id}/actions` | Do one thing |
| `GET /api/sessions/{id}/save` | The save record |
| `DELETE /api/sessions/{id}` | Stop holding it open |
| `WS /api/sessions/{id}/stream` | The same exchange, held open |

Every reply is one **frame** — `{session, playing, events, choices, view}` —
so a client has one renderer rather than one per endpoint. `events` is what
happened, `view` is what stands, and `choices` is what may be done next, named
the way a save names it. A reconnecting client is handed the last step's
events again rather than being told to work out what it missed.

A frame's `events` are each `Event.wire()`: the event's `record()` plus
presentation-only marks that golden files leave out. Today that is one,
`choices.options[].item` (`{kind: use|equip|unequip, id}`, on menu options
about something carried, so a front-end with a Pack can leave them out of the
story and offer them there). `web/src/test/frames.json` pins the wire form. A
new presentation-only field goes in `wire()`; anything that is simulation goes
in `record()`, where the golden replays will catch a change.

The socket carries exactly the same frames, and exists because combat has a
clock in it: a `combat.tell` opens a window measured in milliseconds, and
spending a chunk of it on connection setup would make the fight unfair in a
way the player would feel and could not name. An action the engine refuses
comes back as an error frame and the connection stays open — a mistyped action
is not a reason to reconnect mid-fight.

**Sessions live in one process and die with it**, and the client's save is the
only durability. That is [ADR-0009](decisions/0009-the-save-is-the-durability.md),
and it is why the 404 for a missing session tells the client to post the save
it was given. There is no authentication: a session id is a bearer token, so
`mace serve` binds to localhost by default.

**`mace dev`** is the shorter path for playing or authoring locally: one
process, one port, serving every game under `--packs` to play and every game
under `--games` to author, picked in the browser rather than on the command
line. It rebuilds the web client first if it looks stale. `mace serve` and
`mace author --web` are what it is built from, kept separate for a hosted
deployment and for frontend development against Vite's own reload — see
[web/README.md](../web/README.md#running-it) for that split.

Unlike `mace serve`, `mace dev` (and `mace play`) load `--packs` **best-effort**
rather than strict: a pack or object elsewhere that will not build is dropped
with a warning on the terminal rather than refusing to start, the same
tolerance the wizard already gives one bad object in the pack it has open —
extended here to one bad *pack* among many. A game mid-edit should not stop a
finished one from playing, or the wizard from opening to author it. `mace
serve` stays strict on purpose: a hosted deployment should refuse to start on
broken content rather than silently serve a subset of it. `mace validate` is
the strict gate either way, and what CI runs.

## Saves

A save is `(pack ids + versions, seed, character, action log)`, and one day a
periodic snapshot beside it. Tiny, diffable, shareable. Sharing a save shares an
exact playthrough, which makes bug reports trivially reproducible and makes
"watch how I beat the troll" a thing that works — a save is a golden recording
missing only its expected events.

If content changes under a save (an author updates the pack), the loader compares
versions and warns before it replays anything. Replaying an action log against
changed content may then diverge. **Today a divergence stops the load**, naming
the action it stopped at and the menu that was on offer instead. The snapshot
that would let the session continue anyway, with the divergence flagged, is the
half of this that is designed and not yet built.

A log meant to survive that should record its choices by **prompt** rather than
by index — see [Architecture § Determinism](02-architecture.md#determinism-and-randomness).
An index quietly points at a different option once the menu changes; a prompt
either finds what it meant or says what it could not find.

## Accessibility

Not an afterthought, because the reflex layer in combat is exactly the kind of
thing that excludes people by default.

- `tactical` combat mode removes all time pressure with no loss of depth.
- A speed dial for players who want reflex mode but slower — a playback-speed
  multiplier, like a video player's, not a duration: 1.0 is the fight as
  written, 2.0 plays it twice as fast (half the window), 0.5 plays it at half
  speed (twice the window). `--speed` on the CLI (`--time-pressure` still
  works, unadvertised, for scripts written against the old name), `timePressure`
  when a session opens, and a plain number field on the web client's opening
  screen and in its in-game settings panel. It divides into the same `ease`
  that familiarity multiplies, so "give me more time" and "I have fought
  trolls before" widen the same door rather than two.

  It opens as a **session** setting, kept in the save beside the seed, for the
  same reason `combatMode` is: a recorded `elapsedMs` only means anything
  against the window it was answered inside, so neither moves *retroactively*.
  Both can still move **forward**, mid-playthrough, through a `ChangeSpeed` or
  `ChangeCombatMode` action — the CLI's `speed`/`combat` commands and the web
  client's settings panel, both reachable outside a fight and refused inside
  one. Recording the change as an action rather than mutating a fixed session
  parameter is what keeps replay honest: only what comes after it in the log
  runs at the new speed, and a resumed save reconstructs the exact same
  history by replaying the change in its original place rather than assuming
  the whole log ran at whatever value it opened with. Either way, speed scales
  the window and nothing else — precision is still measured against the
  window the player was actually given, so a slower clock is a longer door and
  not an easier one to aim at.
- Text size: Settings has Smaller, Normal, Larger and Largest (87.5%, 100%,
  112.5% and 125%), kept on the device and applied before first paint. The
  root size is a percentage of the browser's own base, never pixels, so the
  phone's own text-size setting is respected and the choice scales on top of
  it; `text-size-adjust: 100%` stops iOS inflating text on rotation. Text is
  `rem` throughout; the few `px` font sizes left are SVG text in map and graph
  units, which scale with their drawing.
- Full keyboard navigation; the terminal client is inherently screen-reader
  friendly and the web client must be too — combat tells are announced in an ARIA
  live region, and the fight's answers are bound to the same keys the terminal
  binds. After a turn the web client moves focus to the next thing to press:
  the button the player just used is gone by then, and without it a keyboard
  player would tab back in from the top of the page every single turn.
- Never encode information in color alone: weather, danger, and map states carry
  a shape or label as well. On the map, the three fog states are three shapes,
  a closed road is dashed *and* says "shut", and each region's sky is named.
- Respect `prefers-reduced-motion`; the timing bar degrades to a numeric countdown.
