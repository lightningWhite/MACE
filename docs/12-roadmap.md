# 11. Roadmap

Ordering principle: **every phase ends in something you can play.** This project
stalled once by designing in the abstract; the antidote is that no phase is
allowed to be pure infrastructure.

---

## Phase 0 — Foundation *(done)*

Design settled and written down. This document set.

- [x] Audit the v0 prototype and templates
- [x] Design docs and decision records
- [x] Package skeleton `src/mace/`, `pyproject.toml` with real packaging
- [x] Move `src/games/` → `packs/games/`
- [x] `pytest`, `ruff`, `mypy` wired into pre-commit

---

## Phase 1 — The content pipeline *(done)*

**Playable at the end:** a linear, three-location game you can walk through in a
terminal, with scenes, choices, items, and win/lose.

- [x] Pydantic content models for pack, entity, location, route, scene, quest, game
- [x] JSON Schemas in `schemas/`, generated from the models
- [x] Pack loader: discovery, id resolution, `extends` inheritance, dependency order
- [x] Validator with error/warning/note severities and file+id reporting
- [x] `mace.engine.expr` — the safe expression parser and evaluator
- [x] Structured condition and effect evaluation
- [x] `GameState`, `Action`, `Event`, and the `step()` function
- [x] Seeded named RNG streams
- [x] Minimal CLI player: `mace play <pack>`
- [x] First golden replay test
- [x] Items carry `baseValue`; authored buy/sell scenes (`economy: simple`)
      *A **parameterised** shop scene needs the merchant block to exist, so it
      moves to phase 5 with the rest of the economy. What phase 1 gives is a
      price anchor on every item and trades written as ordinary structured
      effects — enough for a merchant to be worth talking to.*
- [x] `packs/games/peasants-quest` — four locations and a winnable road north

---

## Phase 2 — A world that moves *(done)*

**Playable at the end:** the same game, but journeys take days, storms roll
through, and the road between towns is dangerous.

- [x] Clock, calendar, day parts, seasons
- [x] Climate model: seasonal weights + Markov transitions
- [x] Regions, per-region weather chains, lazily fast-forwarded
- [x] Weather fronts propagating across the region graph, with omens
- [x] Weather effects: visibility, travel multiplier, stat modifiers, tags
- [x] Entity `env` responses
- [x] World events: celestial (scheduled), pressure (building, with omens), triggered
- [x] Event phases, aftermath world changes, and the news queue
- [x] Routes, waypoints, leg-by-leg travel resolution, interruption and resumption
- [x] Encounter tables: two-stage resolution, cooldowns, anti-clumping pressure
- [x] Exposure and rest — the mechanics that make weather bite
- [x] Conditional descriptions driven by weather and time
- [x] Status line in the CLI
- [x] `packs/fantasy.core` — first real library pack: weather, climates,
      fronts, terrains, an encounter table, and the scenes it plays

---

## Phase 3 — Combat *(done)*

**Playable at the end:** you can fight a troll in the terminal, lose, learn its
pattern, and win.

- [x] Moves, counter matrix, combat profiles, patterns, feints
- [x] Exchange resolution: read × precision × stats × gear
- [x] Stamina and momentum
- [x] `auto` mode first (it's the testable one), then `tactical`, then `reflex`
- [x] CLI timed input against a monotonic deadline
- [x] Multi-combatant fights with per-combatant action meters
- [x] Temporary allies — `attachAlly`/`dismissAlly`, allies fighting on `auto` profiles
- [x] Fleeing, with route-aware consequences
- [x] Skill growth and enemy familiarity
- [x] Balance pass: verify the acceptance test with real play
      *Numbers in [Combat](07-combat.md#where-the-balance-actually-sits), guarded
      by `test_reading_an_enemy_wins_fights`.*
- [x] [ADR-0008](decisions/0008-the-player-answers.md) — the player answers
      rather than taking turns
- [x] Using an item, in a room and mid-fight — `item.use` had been modelled
      and authored since phase 1 and never implemented, so bread declared six
      stamina and gave none

---

## Phase 4 — The wizard, properly *(done)*

**Usable at the end:** someone who isn't you can build a small game without
writing YAML.

- [x] Declarative step/flow model and field types
- [x] `Query`-backed selection so every reference is picked, never typed
- [x] Condition and effect builders with plain-English rendering
- [x] Project model, resumable task list, save/load round-trip through YAML
- [x] Live validation with a problem list
- [x] Playtest-from-anywhere with seed and start-state control
- [x] Debug overlay: condition evaluation, encounter rolls, active modifiers
- [x] World starter and encounter-table suggestions
- [x] Backgrounds and creation-point allocation at character creation
- [x] Retire `src/wizard.py`

---

## Phase 5 — The web client *(done)*

**Playable at the end:** a browser tab, no install, with a real map.

- [x] `mace.session` — a running game held open, so a terminal, a browser tab
      and an HTTP request all drive the engine the same way
- [x] Saves: the packs, the seed and the action log, with choices recorded by
      prompt so a save survives an author editing the menu. `mace play --save`
      and `--load`
- [x] The view-model: character sheet, pack, journal, and an atlas of the
      places and roads the player knows — the standing facts no event carries
- [x] An ASCII map in the terminal, drawn from that atlas, so the map is
      engine data before it is a browser feature
- [x] FastAPI session service; WebSocket event stream. `mace serve`, one
      frame shape for every reply, and [ADR-0009](decisions/0009-the-save-is-the-durability.md)
      — the server holds no playthroughs, the save does
- [x] React + TS client: narrative pane, choices, character, inventory,
      journal, standing status line. Tests replay frames recorded from the
      real engine, guarded by `tests/test_web_wire.py`
- [x] SVG map with fog of war, route lengths, weather overlay, and
      click-to-travel — the projection says which offered option goes where,
      so the map never guesses at content
- [x] Combat view with timing bar and momentum. The bar marks the spot
      `precision_of` actually rewards, and a window that runs out spends
      itself the way the terminal's does
- [x] Offline-capable PWA shell — installable, and honest about the fact
      that the *game* still needs the server until Pyodide lands
- [x] Pyodide build: engine client-side, static deploy to GitHub Pages.
      `mace bundle` packs the engine and the worlds into 350 KB; the client
      probes for a service and falls through to the engine in the tab when
      there is none, so one build serves both deployments
- [x] Accessibility pass — the time-pressure setting docs/10 asked for and
      nothing had implemented, ARIA live regions, focus that stays in the game
      between turns, reduced motion, and nothing carried by colour alone
- [x] **Economy**: goods, markets, stock, price formation, trade flow between
      connected markets (`economy: market`)
  - [x] The content half: `goods` and `markets` as modelled, schema-validated
        collections. A good names the item it is the market behaviour of
        rather than describing one of its own, so the sack the player carries
        and the sack the market prices stay the same sack
  - [x] Price formation from scarcity, and stock that moves with production,
        consumption and spoilage. Markets are fast-forwarded on being looked
        at rather than stepped, and a test holds the two to the same answer
  - [x] Trade flow between connected markets, throttled by route length,
        `tradeCapacity` and danger, and stopped dead by a closure — the part
        that makes a closed pass move a price. Markets a road can reach are
        fast-forwarded as one group, because they move each other
  - [x] Buying and selling: the trade action, the events it emits, and what a
        merchant says about its own prices. A merchant is an actor standing in
        front of a settlement's shelves, not a shop of its own; every unit is
        priced as the shelf moves under it, so a round trip at one counter
        always loses money; and `priceOf` is what lets a merchant's remark be
        content rather than a special case

---

## Phase 6 — Authoring in the browser *(current)*

**Usable at the end:** build a world by dragging nodes on a map.

- [x] Wizard flow graph rendered as web forms. `mace.wizard.studio` is the
      authoring session `mace.session` is the twin of: one shape for every
      reply, and pickers that arrive *resolved*, because a browser cannot ask
      the catalog a question mid-render. `mace author --web` serves it, off
      unless asked for because it writes to the author's disk. Repeats,
      statblocks and the condition cascade still say "open it in the terminal"
      — the vocabulary is on the wire, the browser does not draw it yet
- [x] Visual map editor — drag locations, draw routes, set travel times.
      Drawing a road is one call, because a route is a road and an exit is
      the option to walk down it; a place nobody has positioned says *not
      placed* rather than being quietly written somewhere
- [x] Scene graph visualization with unreachable-node detection — the
      reachability the validator already computes, drawn, so the two can
      never disagree about whether a scene is orphaned
- [x] Entity/item editors with live preview — the object as the engine sees
      it, `extends` resolved, saying which values the author wrote and which
      they inherited
- [x] The wizard in the tab, no server
      ([ADR-0013](decisions/0013-the-wizard-runs-in-the-tab.md)). In order,
      each step useful alone:
  - [x] The `/api/author` route bodies move into one plain dispatcher over
        a `Desk`; `mace.api.author` becomes a thin adapter over it. Pure
        refactor, existing tests unchanged. It is `mace.wizard.routes`:
        one function per route, `dispatch(desk, method, path, body)`, and
        `RouteError` (status + detail) for the adapter to map
  - [x] `mace.browser` exposes the dispatcher, `mace bundle` ships
        `mace.wizard`, and `web/src/author/api.ts` gets the local/remote
        transport the game client has. Projects held in memory: demo-able
        on Pages. `mace.browser.Authoring` holds a `Desk` over `/projects/`
        (seeded with a copy of `peasants-quest`) and answers
        `handle(method, path, body_json)` with `{status, body}` or
        `{status, detail}`; the worker's `author` message calls it and loads
        `ruamel.yaml` on first use (`mace bundle` already shipped the whole
        package, `mace.wizard` included). The client probes `/api/author`
        with its first call and falls through to the tab when the answer is
        not JSON. A playtest is played in the tab, on the session the
        worker holds (the one-click playtest item below)
  - [x] Projects persist to IndexedDB under `/projects/`, libraries
        read-only from the bundle; `navigator.storage.persist`; a warning
        before closing the tab with unsaved edits. The worker mounts IDBFS
        at `/projects` and pulls storage into memory *before*
        `Authoring.install` seeds (which only seeds an empty directory), then
        pushes after every authoring request that is not a GET and succeeded;
        syncs never overlap (`web/src/local/persist.ts`, which falls back to
        plain memory when there is no IndexedDB). The client asks
        `navigator.storage.persist()` once, the first time it runs in the tab,
        and remembers it asked. `beforeunload` is armed while the studio's
        `dirty` list is non-empty, for both transports. `check:pyodide` runs
        under Node, which has no IndexedDB, so it covers the wizard against
        in-memory files only; IDBFS itself was checked in headless Chromium
  - [x] *Share* (the existing `export_pack` zip) and import in the author
        client; *Back up my project* / *Restore*, a whole-project zip with
        `.mace/` included. `mace.wizard.share` gains `backup_project` and
        `restore_project` (stdlib `zipfile`, entries checked for absolute
        paths and `..`, entry and size caps, unpacked beside the destination
        and moved into place). `mace.wizard.routes` gains `POST /backup`,
        `/import` and `/restore`, and `/export` and `/backup` take `inline:
        true` to answer with the zip as base64 instead of a path on disk (the
        tab has no disk); the existing HTTP export is unchanged. A taken id
        answers `done: false` and writes nothing until the client asks again
        with `replace` or `keepBoth`. The client has *Share* and *Back up* in
        the header, *Open a shared game* and *Restore a backup* in the
        picker, and the one-line note about browser storage when it runs in
        the tab
  - [x] One `Studio` reload for changes from outside (a restore, a pull),
        shared with ADR-0012's reload-on-change, asking *keep mine / keep
        theirs* when an unsaved edit collides: `Studio.refresh()`, and
        `share.restore_open_project` goes through it
  - [x] The restore and pull routes call `Studio.refresh` instead of
        reopening the pack, and the client asks the question
- [x] Export a pack; import someone else's and remix it (the web half is
      the *Share* step above; the terminal half exists). "Remix" is still
      only `requires`: an imported game sits beside yours and nothing merges
- [x] One-click playtest from any point in the editor, in the worker when
      the wizard runs in the tab (`Authoring` adopts the session into the
      game `Runtime`; the game client plays it in the same tab; *Playtest
      from here* on a location)
- [x] Playability pass on the web client, phone and desktop alike
  - [x] The fight reads top to bottom in the order a player needs it: both
        vital pools with numbers, the tell, the clock (labelled *now* and
        *perfect*), then the answers, each saying what it beats
  - [x] A result beat after every exchange, in the fight panel itself: right
        or wrong read, damage both ways, and where the answer landed against
        the sweet spot. The next window opens when the next tell is shown,
        not when it arrived, so the pause buys no time
  - [x] The fight fits a phone screen with no scrolling: pools in the top
        bar, tab bar hidden, answers pinned to the foot, matrix collapsed
  - [x] A pause button in timed fights: it takes the blow (`recover`), then
        holds until Resume, which shows the next tell and starts its window
  - [x] An after-the-fight summary: reads per move type, and what beats the
        ones the player kept missing
  - [x] Story and choices as one column; a status strip (place, time,
        temperature, weather, vitals); map, character, pack and journal
        behind tabs — a sidebar on desktop, a bottom bar and sheets on a phone
- [x] Map features: rivers, coasts, forests and the like as lines and areas an
      author draws in the map editor, so a map can show the river the prose
      already talks about. Content today has places, routes and regions only,
      so this is a model + schema + docs + map-editor change
- [x] Economy phase 2
  - [x] Merchant capital: a purse that is the coin in the merchant's own
        pack, `restockTicks` to bring it back up, and a sale the merchant
        cannot cover simply not offered. What turns "carry grain north" into
        a route with a ceiling on it
  - [x] Event shocks: `marketShock` in an event's aftermath, outside the
        price clamp because a clamp is for runaway loops and a siege is not
        one. Threaded through the hauling loop, so a famine pulls carts
        toward it for exactly as long as it lasts
  - [x] Haggling as a real negotiation: every push likelier to sour than the
        last, so knowing when to stop is the skill. Charisma sets the odds,
        `patience` sets where they turn, and the leverage is a price the
        player has personally been quoted somewhere else — which is what the
        journal's price memory is for
  - [x] Caravans as mobile markets: `mobile: true` deals out of its own pack
        at its own prices, and a shock is a fact about a place — so the salt
        carrier in a famine is still asking what it asked last week. Reached
        the road through a new `spawnEntity` effect and `transient`
        instances, which is what an encounter needed to introduce a person
        rather than a fight
  - [x] The map's price overlay, drawn from the player's own price journal
        and nothing else — a map that shaded every market would be a map that
        told them where to go

---

## Phase 6½ — Story-first authoring

**Usable at the end:** paste a few paragraphs of prose, get a reviewed first
draft, and see at a glance what's still missing to make it winnable.
([ADR-0011](decisions/0011-story-first-authoring.md),
[ADR-0012](decisions/0012-claude-as-collaborator.md),
[Authoring § the story layer](09-authoring-and-wizard.md#the-story-layer))

Ordered so every step is useful on its own, and the first one helps games
that already exist. Everything here is plain Python over a `Project`, so it
runs in the tab as well as the terminal
([ADR-0013](decisions/0013-the-wizard-runs-in-the-tab.md)):

- [x] Requires/provides analysis in `mace.wizard`: keys, missing-key,
      deadlock and dead-end problems in the validator, a guard test per
      condition/effect tag. `mace story chart` (text tree, `--mermaid`)
- [x] `.mace/story.yml`: pitch, goal, beats, stubs. Pydantic model +
      JSON Schema; the Story screen in the CLI; stubs in pickers, made real
      on first use; planning backwards as a flow. (`mace.wizard.story` and
      `.planning`; `Story` is a row of its own on the task list rather than
      a `Section`, so the web `sections` are unchanged)
- [x] The Story screen in the author client: `GET`/`POST /story` and
      `POST /story/plan` over the one dispatcher, a Story row first on the
      task list, pitch and goal, the beat tree, stubs, linking a beat to
      content, and planning backwards one question at a time
- [x] The dependency chart in the author client, build layer: `GET /chart`,
      goal at the right, red missing keys and deadlocks, dashed `any`
      alternatives, click-through to the editor
- [x] The dependency chart, plan layer: beats from `story.yml` drawn above the
      build (`/chart` carries `plan`, from `chart_join`), dashed where nothing
      realises them; chart text at body size, opening scrolled to the goal
- [x] `mace brief` + *Copy brief for Claude*, vocabulary generated from the
      code with a completeness test; the `draft-mace-story` Claude Code skill
      (`mace brief` and `mace.wizard.brief.brief(project)`, the pure function
      the button will call; `.claude/skills/draft-mace-story/`; the formats
      of `.mace/changes.yml` and the chat bundle are defined with schemas.
      The *Copy brief* button is in the author client, task list and Story
      screen: see the web items below)
- [x] Review, Python core and terminal: the `.mace/reviewed/` baseline
      (`mace.wizard.review`), object-level accept/reject, the author's own
      saves approved as they happen, rejection notes into
      `.mace/changes.yml`, the Review screen in `mace author` grouped by beat
      with before/after and reasons; the project noticing files changed on
      disk (`Project.changed_on_disk`/`reload`, `Studio.refresh`) with
      keep-mine/keep-theirs on collisions
- [x] Review, web: the screen over the same API (`GET /review`, grouped by
      beat, before/after side by side or stacked, accept / edit / reject with
      a note, accept all), the chart outlining changed nodes, `desk.toReview`
      on every frame, `Studio.refresh` before every request with
      `desk.reloaded` and an inline keep-mine/keep-theirs (`POST /resolve`),
      and a plain 409 for a save that would overwrite outside work
- [x] Import changes, Python core and terminal: `review.import_bundle`
      writes a pasted bundle in as Claude Code would have and records the
      change set; the `i` screen takes a paste or a file path
- [x] Import changes, web: the paste screen over `POST /import-changes`,
      and *Copy brief for Claude* over `GET /brief` (clipboard, with a
      selected-text fallback)
- [x] The Creator's Guide, story shapes and sparks (`mace.wizard.guide`;
      `[G]`/`[s]`/`[k]` in the terminal Story screen, a start panel in the
      author client)
- [x] Playtest a beat: start with the beats before it already done
      (`mace.wizard.beats`; "Playtest from here" on a beat in the author client)

---

## Phase 7 — Community

**True at the end:** a repo full of worlds anyone can play, that accepts
contributions safely.

- [x] `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, PR template
- [x] CI: schema validation, reference integrity, reachability
      (`.github/workflows/checks.yml` runs `mace validate`, pytest, lint and
      the web checks on every pull request and push to `main`)
- [x] Autoplay smoke tests over every pack (`mace smoke --all packs/` in
      `checks.yml`)
- [ ] Balance report as a PR comment
- [x] Game gallery in the web client, driven by pack manifests (the main
      menu's *Browse games*)
- [x] Games in their authors' repos
      ([ADR-0014](decisions/0014-games-live-in-their-authors-repos.md)).
      In order:
  - [x] Play from a link, zip form:
        `?game=github:<owner>/<repo>/<path>.zip[@ref]`, a Share zip read from
        `raw.githubusercontent.com`, with caps, a banner, validation and
        per-game saves. Useful on its own, even for games built in the
        terminal
  - [x] Play from a link, `games.json` form:
        `?game=github:<user>/mace-games/<id>[@ref]`: reads the index, fetches
        the files it lists, same caps and validation as the zip form. The
        panel shows the link, with Copy, after *Publish*
  - [x] Sign out, and a "shared computer" sign-in that keeps the token for
        the tab only
  - [x] `mace publish <pack> <dir>`: writes a pack and `games.json` into a
        `mace-games` checkout, using `export_pack`'s rules. The layout is made
        once in `mace.wizard.share`, and the browser's *Publish* gets it from
        `POST /published`, so the two are byte-identical (tested)
  - [x] The sign-in Worker (`worker/`, from Schema's) and the maintainer
        setup checklist ([github-setup.md](github-setup.md)). Registering
        the GitHub App and deploying the Worker are still the owner's to do
  - [x] Save to `mace-projects` (private, whole projects): one commit per
        save, `force: false`, refuse and offer *Bring in their changes* when
        GitHub has moved, pull through the studio's reload, *Open from
        GitHub*. Built behind build-time config; inert until the owner does
        the setup. Tried only against a stand-in for GitHub, not the real
        thing
  - [x] Save automatically: after the wizard's Save, a push goes to
        `mace-projects` after 20 quiet seconds (saves coalesce), on by
        default per device, never over a refused state. On open and when
        the device comes back online it checks (one ref read) whether
        GitHub moved and offers *Bring in their changes* rather than
        pulling. Tried only against the stand-in
  - [x] *Publish* in the author client, to `mace-games` (public, packs
        only) with `games.json`. Same caveat: not tried against real GitHub
  - [x] *Submit to the gallery*, the receiving end: the issue form
        (`.github/ISSUE_TEMPLATE/gallery-submission.yml`) and the Action
        (`.github/workflows/gallery.yml`, `scripts/gallery/`) that vets,
        smoke-tests and opens the PR into `packs/games/community/`. Started
        by a maintainer label; split read-only and write jobs. Setup in
        [gallery-setup.md](gallery-setup.md). Not tried against live
        GitHub
  - [x] *Submit to the gallery* in the author client: after a Publish, a
        button opens the pre-filled form on the MACE repo (configurable with
        `VITE_GALLERY_REPO`), naming the publish commit
- [x] `packs/scifi.core` — the genre-neutrality proof (and `games/dead-air`).
      Findings, all follow-ups: [docs/11](11-library-and-community.md#what-building-scificore-found)
- [ ] Hosted deployment

---

## Phase 8 — Shared worlds

Deliberately vague; revisit when phases 1–7 exist.

Direction settled ([open question 10](13-open-questions.md#10-what-is-the-multiplayer-model--resolved-direction-only)):
**asynchronous shared persistent worlds**, not real-time co-op.

- [ ] Persistent server-side worlds
- [ ] Asynchronous traces: other players' choices visible in your world — the
      bridge you burned, the troll someone else killed, the market emptied of iron
- [ ] Crossing quests — several players' objectives on one map
- [ ] Shared economy and shared world-event history across sessions

---

See [backlog.md](backlog.md) for the short-term to-do list.

## Working notes

Kept from the v0 readme, since they're still the right instinct:

- Prefer small commits that leave the project playable.
- When a design question comes up, write the answer into `docs/` as part of the
  change. Undocumented decisions are how this stalled before.
- The templates in `templates/` are the v0 design. They stay until the schemas in
  `schemas/` replace them, then they go.
