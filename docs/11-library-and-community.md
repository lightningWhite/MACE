# 10. Content Library & Community

> "I'd like people to be able to add to the library of objects, places,
> characters, environment conditions, etc. Then as people build new games, they
> can reuse stuff and modify it as needed."

Reuse is a *design* problem before it's an infrastructure problem. Namespacing
and `extends` (see [Content Model](03-content-model.md)) are the mechanism; this
document is about what gets put in the libraries and how contributions work.

## The pack hierarchy

```
mace.core          Genre-neutral. Stat conventions, day parts, calendars,
                   base weather conditions, the counter matrix, generic scenes
                   (buy/sell, rest, search). Nothing here says "sword."
     │
     ├── fantasy.core     Medieval fantasy: trolls, orcs, taverns, temperate and
     │                    alpine climates, roads, forest encounter tables
     ├── scifi.core       Ship decks, vacuum, ion storms, hull breaches, drones
     └── modern.core      Cities, streets, vehicles, contemporary hazards
              │
              └── games/*  Playable games, each depending on what it needs
```

`scifi.core` exists partly to prove the engine is genre-neutral. If building it
requires touching the engine, the engine has fantasy assumptions baked in and
that's a bug. It's a deliberate design check, not just content.

## What building `scifi.core` found

`packs/scifi.core` is built, and so is a small game on top of it,
`packs/games/dead-air` (a relay technician, a dead station, five days of air,
and a security drone in the only corridor). It requires `mace.core` and
nothing else. **No engine change was needed to make it play**, and
`mace smoke --all` runs it clean. Everything in fantasy.core has a counterpart:
three climates (a pressurised deck, hard vacuum, a dust moon) with eleven
"weather" conditions and four fronts, a watch-based calendar, six terrains
from concourse to hull walk, four traded goods, items (baton, plasma cutter,
a sidearm with four rounds of `ammo`, ration bar, medkit, oxygen canister),
a different counter matrix (`duck`, `brace`, `deflect`, `jam` against
`strafe`, `lock-on`, `ram`; `shock` and `fire` as the damage-carrying answers),
four combat profiles (security drone, boarding raider, feral bot, and the
player's `spacer`), crew archetypes, two quiet encounter tables and their
scenes.

The check was also a success in the thing it was for: weather fronts, the
counter matrix, pressure events, markets and encounter tables all took a
sci-fi vocabulary as pure content. The weather model in particular never cared
that it was weather. What it did turn up is below. These are findings, not
fixes: the engine was deliberately left alone, and each is a follow-up.

**Assumptions the engine or `mace.core` makes about the world**

1. **Five stat ids are an unwritten contract.** Combat reads `strength` and
   `speed` by name (`engine/combat/fight.py`, with a neutral fallback in
   `roster.py`), exposure resistance and skill growth read `endurance`
   (`environment.py`, `fight.py`), and haggling reads `charisma`
   (`economy/haggle.py`). Those names are genre-free enough, but nothing says
   they are reserved, and a sci-fi author who calls the stat `brawn` loses a
   rule with no warning. Follow-up: list them in docs/04, and let a pack give
   them a display label.
2. **The wire calls the effort pool `stamina` whatever the pack calls it.**
   `rules.effortPool: reserve` works in the engine, but combat payloads still
   carry `stamina`/`staminaMax` (`engine/events.py`), and the terminal
   (`cli/play.py`) and web client (`combat/Combat.tsx`, `protocol.ts`,
   `transcript.ts`, `Aftermath.tsx`) print the word "stamina", "winded" and
   "catch your breath" regardless. Dead Air's UI says stamina. Follow-up:
   rename the payload fields to `effort`, and render the pool's own name.
3. **`mace.core`'s rest scenes are not neutral.** `rest-a-while` and
   `sleep-until-morning` hard-code the stat `stamina` and speak of wind, legs,
   and weather tags `wet`/`cold`. A pack with another effort pool gets the
   wrong stat and a walker's prose. `scifi.core` ships its own
   `catch-your-breath` and `sleep-a-watch`. Follow-up: either parametrise the
   stat on `rules.effortPool` or move the two scenes to `fantasy.core`.
4. **`mace.core`'s default calendar is Earth-diurnal.** `standard-year` has
   `dawn`/`day`/`dusk`/`night` and four seasons, and fantasy.core's encounter
   tables and the wizard key on those day-part ids. A station has watches and
   an orbit, so `scifi.core` ships `ship-cycle`. Worse, **climates key their
   weights by season id and nothing checks the match**: pointing Dead Air at
   `mace.core:standard-year` validates and smokes clean while its climates have
   no weights for any of the game's seasons. Likewise a `dayPart: [dawn]`
   condition is never checked against the game's calendar. Follow-up: validator
   warnings for both. (`scifi.core`'s own tables match on weather tags instead
   of day parts, so they survive any calendar; that is the pattern to copy.)
5. **Exposure knows three words.** The survival meter reads the tags `cold`,
   `wet` and `severe` from a hard-coded set (`environment.py`
   `EXPOSURE_TAGS`), the rule ids `exposure` and `rest` are fixed, and the
   damage reason falls back to "the cold". Vacuum, radiation and thin air only
   hurt because the conditions were also tagged `severe`; there is no way to
   say "this tag hurts, unless you are suited". Follow-up: let a game declare
   which tags hurt (`rules.exposureTags`), and make the fallback reason
   neutral.
6. **Climates assume a planet.** `freezingPoint`, `freezesTo`, `lapseRate`
   and region `elevation` are always present. `scifi.core` neutralises them
   (`freezingPoint: -273`, `lapseRate: 0`) and the model copes, but an
   interior climate that has to say "never freezes" is a smell. Low priority:
   make them optional, with "none" as a default.
7. **`Library` is not scoped inside the engine, only inside `Session`.**
   `Session.begin` narrows the library with `reachable()` so a game never sees
   a sibling's content, but `engine.begin()` and `step()` do not, and the loops
   that build the starting world (`for pack in library.packs`: entities,
   revealed locations, regions to simulate, events) walk everything loaded.
   Landing a second game in `packs/` changed two peasants-quest golden
   streams, because the replay harness called `begin()` on the whole of
   `packs/` and the new game's regions joined the weather simulation. **This
   one did cost a test change** (`tests/test_golden_replay.py` now scopes with
   `reachable()`; the recordings are untouched). Follow-up: have `begin()`
   scope itself, so no caller can forget.
8. **Schema enums with a flavour.** Market `size` is
   `hamlet`/`village`/`town`/`city` (`model/economy.py`); a station has an
   outpost, a hub, a ring. Dead Air uses `village` for a dock. The meaning
   (how big a market is) is neutral; the words are not. Follow-up: accept free
   ids with these as the documented defaults, or alias them.
9. **Defaults and examples lean fantasy.** `mace init --requires` defaults to
   `fantasy.core` (`cli/main.py`), the wizard's task list reads "using
   fantasy.core defaults" (`wizard/tasks.py`), and its examples and
   placeholders say `hitpoints`/`stamina` (`wizard/examples.py`,
   `wizard/builders.py`). `wizard/studio.py` already reads the pool names from
   the game's rules, which is the right pattern. Follow-up: a genre choice at
   project creation, and the same rule-derived names everywhere.
10. **A little English in the engine.** `combat/fight.py` narrates "You draw
    the {name}.", "You break off and run." and "You turn to run, and it is on
    you before you can." Fine in sci-fi; just prose that belongs in content
    like everything else, and untranslatable where it is.
11. **Docs and docstrings name the fantasy answers as the engine's.** The
    damage-carrying defense is called `strike` throughout docs/07, the model
    docstrings and the web client's comments, though the engine finds it by
    its `damage` field and `scifi.core` calls it `shock` and `fire`. Reserved
    response ids (`recover`, `flee`, `focus`, `press`, and the `use:` and
    `equip:` prefixes) are the only combat words the engine does own.

**What was fine, and worth saying** (each was a worry going in): the counter
matrix, defense and attack types, move ids, damage types, profile names, item
slots, weapon `ammo`, location and route types, weather tags beyond the three
above, fronts and their omens, pressure events, goods, market tags,
currencies, and quest and win conditions are all free vocabulary. A pack
chooses `vitalPool` and `effortPool` itself, and `game.currency` takes any
item. That is most of the claim, and it holds.

## What belongs in a library

The test: **would a second author plausibly want this exact thing?**

| Good library content | Belongs in a game pack instead |
|---|---|
| `bridge-troll` — a generic troll statblock | `gorm` — *the* troll on *your* bridge, with dialog about your king |
| `tavern-keeper` with haggle and rumor scenes | The innkeeper who knows where the amulet is |
| `temperate` climate, `blizzard` condition | "The Long Winter of 'S3" as a scripted sequence |
| `forest-road-encounters` as a tunable table | The specific ambush that starts act two |
| `quick-duelist` combat profile | The final boss's unique pattern |

The rule of thumb: **libraries hold nouns and behaviors; games hold names, plot,
and place.** A library entity should be usable without reading the game it came
from.

## Making library content extendable

Library authors should design for override, and the wizard should nudge them
toward it:

- **Keep names generic and descriptions neutral.** `"A hulking creature with
  moss in its hair."` extends well. `"Gorm, who has guarded this bridge since
  your grandfather's day."` does not.
- **Split statblock from personality.** Ship `bridge-troll` (stats, combat,
  no scenes) and `bridge-troll-encounter` (a scene that uses it) separately, so
  authors can take one without the other.
- **Leave hooks.** A library scene can `goto` an id the game is expected to
  define, declared via `expects:` in the pack manifest so validation catches a
  missing hook rather than a dangling reference.
- **Tag generously.** Tags are how encounter tables, effects, and environment
  responses select things in bulk. An untagged entity is hard to reuse.
- **Version honestly.** Changing an id or removing a field is a major bump.
  Content is an API.

## Repository layout for the community

```
packs/
├── mace.core/
├── fantasy.core/
├── scifi.core/
└── games/
    ├── peasants-quest/          maintained in-tree as the reference game
    └── community/
        ├── the-drowned-city/
        └── station-nine/
```

Contributed games live in-tree first. A repo you can clone and immediately play a
dozen worlds from is the whole appeal, and it keeps quality visible. A separate
registry only becomes necessary when the repo gets too big to clone comfortably —
which is a good problem and a long way off.

## Contribution flow

There are two ways in, and both end at the same checks
([ADR-0014](decisions/0014-games-live-in-their-authors-repos.md)).

**From the wizard (most authors).** Build in the browser or the terminal,
**Publish** to your public `mace-games` repo, and press **Submit to the
gallery**. That opens a pre-filled issue on this repo naming the repo, the
game's folder and the exact commit, plus checkboxes confirming the licence and
that you made it. You never fork or touch git. What happens next, as built:

1. **A maintainer glances at the issue** and adds the `gallery-check` label.
   The form applies only `gallery-submission`, which starts nothing: the
   label that starts a check is one only a maintainer can apply, so a stranger
   cannot make the Action run (or spend its minutes).
2. **A read-only job vets the submission.** It parses the form with a script
   (issue text is passed in the environment, never put into a shell line) and
   checks every field against a strict pattern: the repo must be owned by the
   person who filed the issue, the folder must be a plain relative path, and
   the commit must be a full 40-character hash, never a branch name. It
   downloads that exact commit as a tarball (no checkout, so no hooks,
   submodules or LFS), writes only plain `.yml`, `.yaml`, `.md`, `.txt` and
   `LICENSE` files from the named folder into a directory of its own, and
   refuses symlinks, hidden files, nested packs, id clashes and anything over
   the size caps. It then runs `mace validate` against the bundled libraries
   and `mace smoke` (five seeded random playthroughs). Nothing from the
   author's repo is installed or executed: it is only ever read as data.
3. **On failure** a third job comments on the issue in plain words, with the
   validator's output quoted in a fenced block (mentions defused, length
   capped), and the maintainer's label is removed so the check can be
   re-requested.
4. **On success** a second job, the only one with a write token, re-checks
   everything that crossed from the first (it re-reads the issue, re-walks the
   files, re-reads the id), copies the pack to
   `packs/games/community/<id>/` on a bot branch
   `gallery/<id>-<short-commit>`, refuses to commit anything outside that
   folder, and opens the pull request itself, linked to the issue and to the
   source commit. A resubmission from the same repo replaces the game and
   supersedes the older PR; an id used by a bundled pack or by someone else's
   game is refused.
5. **The maintainer reviews and merges.** Merging redeploys Pages.

The maintainer's one-time setup and review checklist are in
[gallery-setup.md](gallery-setup.md). A pre-filled link to the form is
`https://github.com/lightningWhite/MACE/issues/new?template=gallery-submission.yml&title=Gallery+submission%3A+<name>&repo=<owner>%2F<repo>&path=<folder>&commit=<sha>`:
the query names are the form fields' ids (`game_title`, `repo`, `path`,
`commit`, `notes`). The author client's button builds exactly this link (`web/src/author/github/submit.ts`; a MACE fork sets `VITE_GALLERY_REPO`). *verify:* GitHub documents id-based prefill for issue
forms' text fields; that the checkboxes cannot be prefilled (the author must
tick them) and that `game_title` prefills as written has not been tried
against live GitHub.

**From a fork (developers).**

1. Fork, build with the wizard, `mace validate` locally.
2. Open a PR with the pack.

Either way, CI runs:
   - **Schema validation** on every file.
   - **Reference integrity** — no dangling ids across the whole pack graph.
   - **Reachability** — the win condition is achievable via at least one path
     through the scene/quest graph; no orphaned content.
   - **Autoplay smoke test** (`mace smoke`) — N seeded playthroughs in `auto` combat mode with a
     random-choice agent. Catches crashes, softlocks, and unwinnable states that
     no human would find quickly. This is the highest-value check by far.
   - **Balance report** — posted as a PR comment, not a gate: expected difficulty
     curve, encounter rates, whether the player can be starved of a required item.
4. Human review for tone, licensing, and content policy.

The autoplay test is what makes accepting community content tractable — a
maintainer should not have to play a stranger's four-hour game to know it works.

## Licensing

- **Engine:** MIT (already established in `LICENSE`).
- **Content packs:** default CC-BY-4.0, declared per pack in `pack.yml`. A pack
  may choose otherwise; the field is required so it's never ambiguous.
- Contributors must own what they submit. No text lifted from published games or
  novels, no assets with unclear provenance. The PR template asks explicitly.
- Packs declaring incompatible licenses can't depend on each other; the validator
  checks this and fails loudly.

## Content policy

An open community repo needs a stated line, and it's easier to write now than
during an argument. Games may be dark — this is a genre about violence and peril.
They may not be vehicles for real-world hate, sexual content involving minors,
harassment of real people, or malware in a pack. `CONTRIBUTING.md` and a
`CODE_OF_CONDUCT.md` should carry this before the first outside PR arrives.

## Discovery

Once there are more than a handful of games, the play menu (CLI and web) reads
pack manifests to offer: name, tagline, author, tags, estimated play time,
difficulty, and last update. All of that already exists in `pack.yml` — which is
why those fields are in the schema from the start rather than added later.

A game doesn't have to be in the gallery to be played. A game in any public
GitHub repo plays from a link to its Share zip, read from
`raw.githubusercontent.com` with no API and no token (see
[Playing from a link](10-clients-and-interface.md#playing-from-a-link), and
[Share a game with a link](14-how-tos.md#share-a-game-with-a-link)). A game
published to its author's `mace-games` repo plays from a shorter link that
names it by id (`?game=github:<owner>/mace-games/<id>`), via `games.json`. The
gallery is the curated list on top: being in it means being *featured*, not
being *playable*.

### Published games: the layout and `games.json`

*Publish* in the author client and `mace publish <pack> <dir>` in the terminal
write the same layout, because one function makes it
(`mace.wizard.share.published_pack`; the browser asks for it through
`POST /published`). Into the root of a `mace-games` repo (a local clone, for the
terminal; the repo itself, for the browser, in one commit):

```
games.json
<id>/pack.yml        what Share would carry: the pack, never `.mace/`
<id>/locations.yml
...
```

`games.json` is authoring/publishing metadata that MACE writes and a static
page reads without the GitHub API. It is never edited by hand; MACE refuses to
overwrite one it did not write.

```json
{
  "games": [
    {
      "id": "tiny",
      "name": "Tiny",
      "version": "0.1.0",
      "description": null,
      "license": "CC0-1.0",
      "requires": [{ "id": "fantasy.core", "version": ">=0.1" }],
      "files": ["game.yml", "locations.yml", "pack.yml"]
    }
  ]
}
```

- `games` is sorted by `id`; publishing a game again replaces its entry. The
  file is two-space-indented JSON with a trailing newline, so a republish of an
  unchanged game changes nothing.
- `files` is every file of the game, sorted, as a path under `<id>/`. A client
  fetches exactly these and nothing else, so a stray file in the folder is
  never loaded.
- `requires` are the manifest's, as written. A linked game may need only the
  libraries in MACE's bundle.
- Files the game no longer has are removed from `<id>/` on the next publish.

## The long road to multiplayer

Deliberately not designed in detail yet, but the architecture is chosen so it
isn't a rewrite:

- Deterministic simulation + action logs means a server can be authoritative and
  clients can predict.
- Named RNG streams mean two players' independent events don't desync each other.
- The content/state split means one world definition can back many sessions.

The likely first step is **asynchronous shared worlds** — several players'
sessions in one persistent world, where your choices leave traces others find:
the bridge you burned, the troll you killed, the message you left at the shrine.
That's achievable without real-time netcode and fits the medium far better than
synchronous play. See [Open Questions](13-open-questions.md).
