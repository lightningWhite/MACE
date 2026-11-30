# 8. Authoring & the Wizard

The wizard is not a convenience wrapper around YAML. It is the primary way games
get made, and its quality determines whether anyone but the author of the engine
ever builds a world.

## The problem with the v0 wizard

The prototype at `src/wizard.py` established the right *tone* — patient,
explanatory, walking you through nested interactions — and its tone is the one
thing about it that survived into `mace.wizard`. Its limits were structural, and
this table is what phase 4 was built against. It is now history: the prototype
was removed once every row of it had a replacement.

| Problem | Fix |
|---|---|
| Prompts, validation, and flow control are tangled with `print`/`input` | Steps become **declarative data**; front-ends render them |
| References are typed by hand as free strings (`defineConditions` literally asks the user to type `player.location == castle`) | Every reference is **picked from a list** of things that exist |
| Recursion (`createInteraction` calling itself) means you can't back out, skip, or come back later | Flat, resumable **task list** over a project model |
| No validation until (never) | Validate on every save; a live problem list |
| Nothing is playable until everything is done | **Playtest from anywhere, at any time** |
| Only works in a terminal | Same flow graph drives CLI and web |

## The flow graph

An authoring flow is a list of **steps** described as data. `mace.wizard` owns
them; `mace.cli` and the web app are renderers.

```python
Step(
    id="game.intro",
    title="Write the introduction",
    help=(
        "These lines set the stage. The player presses enter between each one, "
        "so break them where you want a beat."
    ),
    field=TextList(min_items=1, placeholder="One morning the king's riders come..."),
    binds="game.introduction",
)

Step(
    id="location.entities",
    title="What's here?",
    help="Pick anything that should be at this location when the game begins.",
    field=MultiSelect(
        options=Query("entities", scope="project+libraries"),
        allow_create="entity",          # "+ Create a new one" inline
    ),
    binds="locations[{id}].entities",
)
```

Field types (`mace.wizard.fields`): `Text`, `TextList`, `Lines`, `Number`,
`RelativeNumber`, `Bool`, `Select`, `MultiSelect`, `StatAllocator`,
`ConditionBuilder`, `EffectBuilder`, `MapEditor`, `Repeat`. Each one answers
two questions — `describe`, what the current value is in English, and
`parse`, how to read one typed line — which is what keeps the terminal
renderer thin and the field types testable without a terminal. The ones a
builder drives instead say so with `interactive`.

`RelativeNumber` is the odd one out: it holds either a plain number or a
reference to the player's own stat (`{relativeToPlayer: {stat, factor}}`,
[docs/04-schema-reference.md § RelativeValue](04-schema-reference.md#relativevalue)) —
`3xhitpoints` typed in the CLI, or a factor plus a picker of the player's own
stat names in the browser. `StatAllocator`'s own entries (a stat's `base`/
`max`) carry the same duality, one fixed/relative toggle per number, since a
statblock is several of these at once rather than one field on its own.

**Narration is `Lines`, not `TextList`.** A description, a scene's `say`, a
weather condition's text, a route's `description`, a move's `tell`, a
merchant's `remarks` are all lists of `string | {text, when, pause}`. `Lines`
is a `Repeat` whose entry is `{text, when, pause}` (`pause` only where the
model has it — scene narration, not descriptions). It stores a line as a bare
string whenever the line carries only text, so a plain description stays
plain on disk; the form always edits the mapping. The web client draws it with
the ordinary entry form, which is why that form renders a `ConditionBuilder`
inside an entry; the terminal takes a line at a time and `/when N`,
`/edit N`, `/remove N` and `/pause N` for the ones already there.

**Rows over mappings.** Some content is a mapping a form cannot address
(`skills: {dagger: 20}`, `market.stock: {grain: {capacity: 40}}`) or a list
inside a list (an entity's `env[].modify`, a calendar's
`seasons[].dayPartShift`). The model is unchanged; the field type translates.
`Repeat(key="good")` edits a mapping as rows whose `good` column is the key
(`value="level"` for a mapping of scalars); `EnvRows` and `SeasonRows` spread
the inner list across rows that share their outer columns and fold them back
on save. Every `Field` has `expand` (stored to editable) and `collapse`
(editable to stored, idempotent); `Step.write` collapses, `studio` and the
terminal expand. Reopening an entry in the browser keeps any key its form has
no step for, so a row authored with something the form cannot show is never
silently trimmed.

`tests/test_wizard_coverage.py` walks every object of every pack under
`packs/` and fails if a key is bound by no step (and the model-field half
fails if a model field has none), so "an author without an AI can write
everything the shipped content uses" is checked, not hoped. The one known
gap, with its reason, is listed there.

**Naming and big packs.** A scene made from a place's or a person's own screen
is named after it (`great-hall-arrival`), shown as an editable id before it is
made; an id already in the pack is refused with the file it is in and the
nearest free one. Section lists carry each object's file and the story beat
that realizes it, and the browser offers search plus grouping by file or beat
(grouped by file by default over forty objects).

`Query` is the piece that fixes the biggest v0 gap: it asks the loaded project
and its libraries for valid options, so the author picks `Bridge Troll` from a
list and the wizard writes `fantasy.core:bridge-troll`. Dangling references stop
being possible to create. Two details the implementation adds: it reads the
project's **raw mappings** rather than compiled models, so a half-written
location is still something you can point at; and it resolves `extends`, so an
entity that inherits from `fantasy.core:soldier` and never writes `kind` is
still offered as an actor.

A step's **binding** says where the answer goes — `locations[{id}].entities`,
`game.player.startLocation`. Bindings read through `extends` as well, so the
wizard does not ask again about a field an object already has from its parent.

A step may also carry `visible_when` — another step's id in the same flow,
and the value it must currently hold: `("entity.kind", "item")` for a step
that only makes sense on an item. Resolved server-side
(`Flow.visible`) against whatever that sibling is currently answered, and
sent to the browser as a plain `visible` boolean per step rather than making
the client re-derive the lookup itself; the CLI calls `Flow.visible`
directly. This is what keeps `entity.item.*` off an actor's screen (`Entity`'s
own validator rejects an actor with an `item:` block at all) and a move's
`tell` off a defense's.

## The condition and effect builders

`defineConditions()` in v0 prints a syntax explanation and hopes. Its replacement
is a guided cascade, and it's the single highest-value piece of the wizard:

```
  What should this depend on?
    — The player
     1. Something somebody is carrying     — The story
     2. Where somebody is                 10. A quest is finished
     3. A character's stat is high enough 11. A quest has failed
     4. A character's stat is low enough  12. A quest has reached a stage
    — The world                            — Chance and combinations
     5. Something you flagged earlier     13. Random chance
     6. The weather                       14. All of several things
     7. The kind of weather — wet, cold   15. Any of several things
     8. The season                        16. The opposite of something
     9. The time of day                   17. Advanced: write an expression

  > 1

  Which item?
     1. The King's Token        (this pack)
     2. Reaping Hook            (this pack)
     3. Bread                   (fantasy.core)
     4. Gold                    (fantasy.core)
     ...
  > 4

  How many, at least?  > 10
  Who is carrying it?  (blank for player)  >

  ✓  the player is carrying at least 10 Gold
```

It emits `{hasItem: {item: fantasy.core:gold, qty: 10}}` and shows the
plain-English rendering back. Note what is *not* in that mapping: the cascade
filled `actor: player` in on the author's behalf and the round-trip through the
model dropped it again, so the file carries the smallest content that means what
the author said.

Both vocabularies are covered completely — every condition tag and every effect
tag has a recipe (`mace.wizard.builders`) and a phrasing
(`mace.wizard.language`), each guarded by a test that fails when a tag is added
without one. A tag the builder cannot produce is a tag an author has to
hand-write YAML for, and a tag the renderer cannot phrase is a line of YAML they
have to read. The same renderer displays existing conditions everywhere in the
UI, which is why an author can build a whole game and only see YAML if they go
looking. The `expr` option exists for power users and is never required.

## The authoring model

The wizard edits a **Project** — an in-memory pack plus authoring metadata
(completion state, notes, TODOs). Saving writes YAML; loading reads it. An author
can hand-edit files between sessions and the wizard picks up the changes, because
the project model is just the content model plus annotations.

The top level is a resumable task list, not a linear interview:

```
  A PEASANT'S QUEST                            ▸ 4 problems   ▸ 62% complete

    ✓  Game setup            name, intro, win/lose         complete
    ◐  World map             6 locations, 5 routes         2 locations have no exits
    ◐  Characters            4 defined                     'captain' has no scenes
    ✓  Items                 9 defined
    ○  Weather & climate     using fantasy.core defaults
    ◐  Encounters            2 tables                      north-road has no table
    ○  Quests                1 defined
    ✓  Player setup          Letholin, 20 creation points

    [ Playtest ]   [ Validate ]   [ Save ]   [ Export pack ]
```

You can work on anything in any order, leave things half-done, and come back.
That's how hobby projects actually get built.

Sections are groupings of **work**, not of collections: the world map is places,
roads, and regions together, and "characters" and "items" are two halves of one
collection. Completion is advisory in both directions — a section counts as done
when it holds something and has no errors, and an author can also mark one done
themselves and the wizard believes them. Nothing blocks anything, ever.

The terminal renders this as `mace author <pack>`, four screens deep — the task
list, a section, one object, one step — and you can leave any of them.

## The project, and loading content that is still wrong

A `Library` is finished content: immutable, validated, and useless to an author
halfway through a sentence. A **Project** is the other thing — the raw authored
mappings, editable, compiled on demand, and perfectly willing to be wrong for a
while.

Three rules shape it:

- **The YAML is canonical.** Objects are held as the mappings the author wrote,
  not as validated models, so an object the models would reject is still
  something the wizard can hold, show, and let you fix.
- **Every object stays in its file, in its place, with its comments.** The
  project holds the loaded *documents*, not detached copies of the objects in
  them, so an edit mutates the document and everything around it is untouched.
  Saving rewrites only files that actually changed, and a new object joins its
  collection wherever the author already keeps it.
- **Compiling never touches the disk**, so "playtest with unsaved changes" is
  true rather than approximately true.

This needed a change underneath. The loader used to stop at the first object it
could not build, which meant one misspelled field hid every other problem in the
pack — a world got fixed one invisible error at a time. Loading now carries a
**tolerance**: playing still stops at the first failure, because content that
will not compile cannot be played, while authoring collects failures, drops the
objects that caused them, and carries on. `mace validate` uses the collecting
form too, since reporting one error and hiding the rest is no better for CI than
it is for an author.

**Comments survive.** A content pack is mostly *explanation* —
`fantasy.core/combat.yml` opens with nine lines on why the counter matrix is
content rather than engine code — and a tool that ate that the first time it
touched a file would be a tool people stopped opening. So reading and writing
both go through `ruamel.yaml` in round-trip mode (`mace.content.writing`), and
the objects the wizard holds are the same objects it read, comments attached.
Editing one in place and dumping its document leaves the rest of the file
exactly as it was, down to the byte.

Three things do normalise, all cosmetic: hand-aligned columns collapse to one
space, redundant braces inside a flow sequence go away (`[{hasItem: ...}]`
becomes `[hasItem: ...]`), and a flow mapping the author wrapped by hand comes
back on one line. Across every file in `packs/` that is about a tenth of the
lines, no comments, and — checked by a test — no change of meaning anywhere.

This is the one place MACE takes a dependency it could have done without.
Neither `mace.engine` nor `mace.model` imports a YAML library at all, so the
Pyodide constraint is untouched; `ruamel.yaml` sits in the content layer beside
the `pyyaml` that was already there.

## Validation

Runs on save and on demand. Three severities:

- **Error** — the game cannot run. Dangling reference, unreachable start
  location, a quest that can never complete, a cycle in `extends`, a scene that
  `goto`s itself with no exit.
- **Warning** — probably a mistake. An entity nothing references, a scene nothing
  reaches, a location with no exits, an encounter entry whose `when` can never be
  true, a route with `ticks: 0`.
- **Note** — design advice. "This road has no encounters — journeys along it will
  feel empty." "This game has no safe locations, so the player can never rest."

Every message names the file, the id, and offers a fix where one is obvious.
Errors block export but never block saving — an author must be able to stop
mid-thought.

## Playtest from anywhere

The single most important feature for keeping authors engaged. From any point in
the wizard: **`[ Playtest ]`** launches a session with

- the current in-memory project (unsaved changes included)
- a fixed seed by default, so behavior is reproducible while iterating
- the ability to start at any location, with any items, at any tick, in any
  weather, as any background
- a debug overlay: current conditions being evaluated, encounter rolls with their
  results, active modifiers and their sources, the RNG stream positions

Being able to say "start me at the Troll Bridge at midnight in a blizzard with a
magic sword" and immediately see it is what turns authoring from a chore into
play. Every part of that is a **session-opening parameter**, the way the seed is
— `begin()` takes `start_at` and `start_tick`, and the weather and the extra kit
are set on the opening state — so a playtest is still an ordinary replayable
session rather than a special mode. The weather is *set* and then left to the
simulation, because watching a blizzard lift is half of why you asked for one.

The setup is remembered in `.mace/project.yml`, because iterating means running
the same awkward corner twenty times and retyping "the bridge, at midnight, in a
blizzard" twenty times is how people stop iterating. It is remembered only once
the session has actually opened: a form that reopened on the thing that just
failed would be a form fighting the author.

In the browser this is the same setup form and the same session. `GET
/api/author/playtest` hands over the remembered setup with its pickers already
resolved — a browser cannot ask the catalog where the bridge is in the middle of
drawing a form, which is the same rule a `Select` obeys — and `POST` opens the
playthrough and answers with a session id. From there the **game** client plays
it, in a tab of its own at `#play/<id>`, through the ordinary session routes.
Two front-ends, one engine: a playtest really is a playthrough, and the client
driving it cannot tell that the wizard opened it.

**In the tab** the wizard and the game share one Web Worker, so the "registry"
is the game runtime itself: `Authoring` hands the compiled session to
`Runtime.adopt`, which answers with the constant id `local`, and the author
client shows the game client on it *in the same tab* (no second window, which a
static site has no way to serve anyway). The studio stays mounted behind the
game, so **Back to the wizard** returns to the very screen the author left, and
the unsaved edits live in the worker either way. A tab plays one game at a
time, so a playtest replaces whatever playthrough the game runtime held. On a
location, **Playtest from here** opens the form with that place already chosen
as the start (`PlaytestSetup.start_location`).

The one thing it does differently is refuse to keep the save. `start()` sets the
weather and the extra kit on the opening state rather than smuggling them into
content, so they are not in the action log and would not come back; a "carry on"
button pointing at a half-finished pack in somebody else's process would be
worse than no button at all.

### Playtest from a beat *(built; `mace.wizard.beats`, `mace.engine.rehearsal`)*

On a beat of the story, **Playtest from here** starts a session with the beats
before it already done. Two questions, and the answers are rules:

**What does "done" mean?** It is read from the content the beats already point
at (`realizedBy`), and from nothing else. The beats before a beat are its
`after` ancestors, each once, oldest first (a missing parent or a cycle is
skipped, in keeping with "a plan is allowed to be wrong"). Each earlier beat
contributes, per linked object:

| `realizedBy` | what is set up |
| --- | --- |
| `scenes/x` | the scene's own effects, limited to `setFlag` (when it sets), `giveItem`, `advanceQuest`, `reveal`, `setStat`, `raiseMax`, `setVar` and `setName`. Its choices are branches the player picks between, so none is assumed. |
| `quests/x` | the quest taken to its last stage and completed |
| `locations/x` | the place revealed on the map |
| anything else | nothing: a character or an item existing is not a thing that was *done* |

The chosen beat's own content is *not* done (that is what is being played), but
a location it points at is where the playtest opens, replacing the form's start
location. References are qualified against the pack they were written in, so a
scene from a library means the same thing once lifted out.

**If a beat has nothing machine-readable**, the game does not guess. The Story
screen says plainly "This beat isn't linked to anything the game can set up
yet", offers no Play button, and `POST /playtest` with that beat answers 400
with the same sentence. A beat that has *some* set-up is playable, and the
panel names the earlier beats it could not set up, so a half-linked chain is
visible rather than silently shallow.

**How it replays.** The derived steps are ordinary authored-form effects. They
are a parameter of how the session *opens*, like the seed: `Session.begin(...,
setup=[...])` hands them to the engine's `begin`, which applies them to the
opening state, quietly, before the first frame (no events, no clock, no random
draws, so the opening frame is byte-identical to an ordinary session's). The
session keeps them and `Save` writes them as `setup`, so `resume` replays a beat
playtest to the same place. Content is never written to: it is flags on this
playthrough's entities, items in this playthrough's pockets. A golden recording
may carry `setup` (`tests/golden/beat-toll-already-paid.json`).

The allowlist (`mace.engine.rehearsal.SETUP_TAGS`: `setFlag`, `giveItem`,
`advanceQuest`, `reveal`, `setStat`, `raiseMax`, `setVar`, `setName`) is the
safety. The last four are what let "playtest from chapter 9" begin at chapter-9
strength and with the story's variables and names already set: a scene that
raised the hero's maximum or set a stat does so in the setup too, in the order
the scene wrote them. A setup may set
world state and nothing else (no narration, fights, clock moves or ending the
game), and the engine refuses any other tag whoever supplies it.

**Playtest-only.** The only way to supply a setup is `Session.begin(setup=)`,
which the authoring route `POST /api/author/playtest` (and its in-tab twin) is
the sole caller of; `POST /api/sessions` and the browser game's `begin` take no
such field. A *save* that carries a setup is refused by the game services
(`resume(..., rehearsal=False)`, the default) so a player cannot write
themselves a head start into a save of a published game; `mace play --load`, a
local file the person owns, accepts it.

**The wire**, changed once in `mace.wizard.routes`, which the FastAPI service
and the in-tab worker both answer with: `Trial` (the `POST /playtest` body) gains
`beat`, and each beat on the Story screen carries `rehearsal` (`playable`,
`message`, `lines` in the author's words, `startAt`, `unlinked`). The client
holds no rules; it shows `message` and `lines` and sends the beat's id.

The overlay (`mace.engine.debug`) is a **projection**, not a second event
channel: it reads state and content and returns a description, and the engine
emits nothing extra when somebody is watching. A test asserts that a playthrough
with it open records the same events as one without, because otherwise the
overlay would be a second engine. It hands conditions back unrendered and the
front-end puts them into English, which is how the engine avoids importing the
wizard.

## Generators and assists

For authors staring at an empty world, the wizard offers scaffolding — always
editable, never mandatory:

- **World starter** *(built)* — pick a flavour and a size, get a hub, some
  settlements, one dangerous place at the far end, roads between them with
  sensible travel times, and a region per band. A skeleton to rearrange rather
  than a blank page. It writes exits as well as routes, because a route is a
  road and an exit is the option to walk down it, and a starter map that opened
  with five "cannot leave" notes would be a worse start than an empty file.
- **Encounter table suggestions** *(built)* — from the route's `dangerLevel`,
  propose a table drawn from the loaded libraries, with the tuning presets from
  [Travel & Encounters](06-travel-and-encounters.md#tuning-guidance-for-authors).
  The entries are borrowed, never invented, so every reference in the result is
  real — the same rule the pickers follow.
- **Statblock assistant** *(partly)* — the `StatAllocator` field takes a budget
  and spreads it, which is the shape of it. What is still missing is the part
  that reads the player's expected state at that point in the game and proposes
  a number, which needs the balance report below to exist first.
- **Balance report** *(not yet)* — walk the quest graph and report the expected
  player power curve against encounter difficulty by region, flagging spikes.

These are the difference between "I have an idea for a world" and "I have a
world."

A flavour is a **naming palette and nothing else**. The shape of the map is
identical in all of them, checked by a test, because "a road between two
settlements" is not a fantasy idea and a generator that assumed otherwise would
make `scifi.core` a second-class citizen ([Vision](01-vision.md)). Generation
goes through the seeded RNG service, so "give me another one" is a different
seed rather than a dice roll and the one you liked is still there.

**Generation is an authoring assist and never a play-time feature.** Everything
above produces content the author reviews and edits before anyone plays it.
Nothing is generated during a session — the variety players experience comes from
simulation (weather, events, encounters, markets), which is consistent and
learnable, rather than from generation, which can't be balanced and undermines
determinism.

## The story layer

*(model, stubs, planning backwards, the CLI Story screen and the web Story
screen **built**, and the drawn chart with both layers —
[ADR-0011](decisions/0011-story-first-authoring.md))*

The sections above are how a game is **stored**. This is how a game is
**thought about**: a premise, a goal, and a chain of "you can't do this until
you've done that" running through every section at once. Without somewhere to
put that chain, the author has to keep it in their head, and that load grows
much faster than the game does.

### The pitch, the goal, and the spine

`.mace/story.yml` *(built; `mace.wizard.story`, schema at
`schemas/story.schema.json`)* sits next to `project.yml`. It holds authoring
metadata and is never loaded for play, and `mace validate` never reads it. A
file with no `story.yml` is an empty story. It is written only when it
changed, and a file that will not load is reported on the problem list and
never overwritten:

```yaml
story:
  pitch: |
    The river has flooded the only road out of Millbrook, and the old
    ferryman won't cross for anyone — not since his daughter drowned at the
    chapel downstream. Find out what happened to her, and he might take you.
  goal: Reach the far shore before the floodwater takes the village.
  beats:
    - id: cross-the-river
      title: Cross the river
      after: [earn-tams-trust]
      realizedBy: [quests/the-crossing]
    - id: earn-tams-trust
      title: Earn the ferryman's trust
      after: [find-the-locket]
    - id: find-the-locket
      title: Find his daughter's locket in the drowned chapel
      notes: Maybe the abbess knows more than she says.
  stubs:
    - id: ferryman
      kind: character
      name: Old Tam, the ferryman
      becomes: entities/ferryman       # filled in when it's made real
    - id: locket
      kind: item
      name: A tarnished silver locket
    - id: drowned-chapel
      kind: place
      name: The drowned chapel
```

The pitch stays prose and stays visible while you work: on the Story screen,
and as a collapsible strip above every object editor. A beat names the beats
that come before it (`after`) and, once there is content for it, what carries
it out (`realizedBy`).

**Stubs** *(built)* let you mention something before you've made it. They show
up in every picker marked *not made yet*. Picking one creates the real object
right then, with its name and notes already filled in, so content itself never
points at something that doesn't exist.

In a picker an unmade stub is an `Option` whose value is `stub:<id>`
(`stub:ferryman`) and whose note is `not made yet`. Which pickers offer it
follows the stub's `kind`: a `character` stub in pickers of actors, an `item`
in pickers of items, a `place` in pickers of locations, a `quest` in pickers of
quests (a picker of any entity offers both characters and items). `flag` stubs
are plan-only for now: there is no flag picker, so nothing offers them. Only
pickers see stubs — the listings of what a pack holds (the task list's counts,
a section's objects) never do.

`Step.write` is where a stub becomes real. Any `stub:<id>` in an answer — bare,
in a list, or inside a built condition or a repeat entry — is first made through
`Studio.create`, the same path the web form and the terminal use for "new", so
a character born from a stub has the starter stats of any other. Its notes go
to the new object's authoring note in `project.yml`, the stub's `becomes` is
set to `entities/ferryman`, and the real id is what gets written. If the author
already made an object with that id by hand, the stub links to it instead of
duplicating it.

**Problems** *(built)*: an unmade stub and a beat with no `realizedBy` are
*notes*; a beat that follows a beat that is not there, or any loop in `after`,
is a *warning*. They appear on the wizard's problem list and in the Story row of
the task list, and never in `mace validate`.

### Planning backwards *(built)*

The guided way to turn a pitch into a spine. Start from the goal and keep
asking one question:

```
  Your goal:  Reach the far shore before the floodwater takes the village.

  What does the player need before they can do that?
  > The ferryman has to take them across.
    ✓ beat "Ferryman takes you across"   ✓ stub: the ferryman (character)

  What does the ferryman need before he'll do that?
  > His daughter's locket back.
    ✓ beat "Return the locket"            ✓ stub: the locket (item)

  Where is the locket?
  > In the drowned chapel downstream.
    ✓ stub: the drowned chapel (place)

  What's in the way of getting there?
  > ...                                   (blank to stop here)
```

Each answer is one small decision that follows from the one before. You can
stop at any depth and come back.

As built, the flow is a pure state machine in `mace.wizard.planning`:
`plan_start(story, beat_id=None)` and `plan_step(story, plan, answer)` return
the new story, the new state and the next prompt, so the terminal is a loop
around it and the browser can call it once per answer. A stub is typed as its
kind and name — `character the ferryman`, `item coin of passage` — and a blank
answer moves on, then stops. Planning can start from any beat rather than the
goal; the beats made are listed in `after` by the beat they were needed for.

In the terminal the Story row is `0.` at the top of the task list
(`mace author <pack>`, then `0`): the pitch and goal, the beats as a tree by
`after` (`✓` built, `○` not), the stubs (`not made yet` or `→ entities/ferryman`),
and keys to edit all of them, link a beat to content, and plan backwards.

In the author client the Story row leads the task list too, and opens the same
screen *(built)*: the pitch and goal as text boxes kept on request, the beats
as an indented tree (`✓ built` / `○ not built yet`, with what each is linked
to and a way to unlink), the stubs (`not made yet` / `→ made`), and a form for
each to add, edit and remove, plus *Link to content* (a picker of the pack's
scenes, quests, locations and entities). *Plan backwards from the goal* — or
*Plan before this* on a beat — is one question at a time: an input with *Add
a beat* and *Stop*, then, for the beat just made, a kind and a name with *Add a
stub* and *Nothing to make*. The wizard holds the conversation; the client
only sends the state of the last reply back with each answer. Three routes
serve it from the one dispatcher (`mace.wizard.routes`), so `mace author
--web` and the in-tab worker behave alike:

- `GET /story` returns the screen: `pitch`, `goal`, `done`, `summary`, `beats`
  in tree order (each with `depth`, `after`, `realizedBy`, `built`), `stubs`,
  the story's own `problems`, and `linkable` (what a beat can point at).
- `POST /story` takes one operation, `{op, fields}`: `say`, `addBeat`,
  `editBeat`, `removeBeat`, `addStub`, `editStub`, `removeStub`, `link`,
  `unlink`, `done`. They are applied by `mace.wizard.story.apply_edit`, saved
  through the project like any answer (so the pack is unsaved and *Save*
  writes `.mace/story.yml`), and answered with the screen as it now is.
- `POST /story/plan` takes `{plan, answer, beat}` — `plan: null` to begin —
  and answers with the screen plus the new `plan` state and the next
  `prompt`. Nothing is held between calls.

### The dependency chart *(analysis, `mace story chart`, and both layers in the author client built)*

Two layers on one canvas, read left to right from the start to the goal:

```
  START ──▶ [Millbrook] ──▶ ┌ Talk to the abbess ┐ ──⚑ chapel-unlocked──▶ ┌ Find the locket ┐
                            └────────────────────┘                        └───────┬─────────┘
                                                                                  🗝 Locket
                                                                                  ▼
                              ┌ ─ Earn Tam's trust ─ ┐  ◀── (not built yet: dashed)
                              └ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─┘
                                        │ ✦ the-crossing: board
                                        ▼
                                     ◆ GOAL  (winConditions)
```

- **The plan** is the beats and their `after` links, from `story.yml`.
- **The build** is computed from the content: every condition is something
  *required* and every effect is something *provided*, over **keys** (an
  item, a flag, a quest stage, a place). The game's `winConditions` is the
  goal node.

Where a beat is linked to content, the two layers join *(the join is built:
`mace.wizard.story.chart_join` maps each beat to the chart nodes of its
`realizedBy` content, as JSON, for the client to draw)*. A beat with nothing
behind it is drawn dashed. A key nothing provides is drawn red. A loop where
the only way to get something already requires it (the chapel opens only if
you have the locket, and the locket is in the chapel) is a **deadlock**, and
it's an error on the problem list as well as on the chart. A key that's
provided but never required is a quiet note, since that's often on purpose.

In the author client the build layer is built: **What it takes to win**, a link
under the task list, draws it from `GET /chart` (the same reading, as nodes and
edges). Columns run by steps from the goal, so the start is on the left and the
goal on the right; keys are pills with a glyph per kind, gates are boxes, a
missing key or deadlock is red and says so in words, `any` alternatives are
dashed lines, and a condition the reading cannot see through is written under
its node. A node that is an object of the game opens in the editor on a click.
The chart scrolls inside its own box at phone width. Its text is body-size
(13px) and it uses the full width of the window; it opens scrolled to the
goal, with *the start* and *the goal* links to jump between the ends.

The plan layer is drawn above the build: `GET /chart` carries `plan` (what
`chart_join` returns), and `StoryChart` lays each beat in the column of the
chart nodes that make it real, with dashed lines between beats that follow one
another. A beat linked to nothing is a dashed box labelled *planned, not built yet* —
the word as well as the line; one that is linked but whose content the chart
does not draw stays a solid box, labelled *planned, built*.

The chart comes from the same validator `mace validate` runs, so the chart
and the problem list always agree. It also works on a game with no
`story.yml` at all, where it shows the build layer alone. Clicking a node
opens it. The terminal gets `mace story chart` *(built)*, which prints the same
graph backwards from the goal as an indented tree, and `--mermaid`, which
exports it as text that renders on GitHub and that Claude can read:

```
$ mace story chart packs/games/peasants-quest
GOAL  win the game
└─ needs The King's Summons complete
   └─ given by finishing the `report` stage of The King's Summons
      ├─ needs The King's Summons at the `report` stage
      │  └─ given by finishing the `travel` stage of The King's Summons
      │     ├─ needs The King's Summons at the `travel` stage
      │     │  └─ given by starting The King's Summons
      │     └─ needs being at Hagan's Castle
      └─ needs the `has-spoken` flag on Captain Orin
         └─ given by the scene `report-to-orin`
```

**How it reads the content *(built; `mace.wizard.dependencies`)*.** It reads the
*compiled* pack, not the raw YAML, so `extends`, qualified ids and
dependencies are already settled, and it follows the same rule everywhere:
every tag is classified (`CONDITION_ROLES`, `EFFECT_ROLES`), and a test fails
if a tag is added without saying whether it is a key.

- **Keys** are an item, a flag *on an entity* (the captain's `has-spoken` is not
  the peddler's; the protagonist is always `player`), a quest stage, a quest
  complete, a place, and two the chart mostly hides: a quest having started and
  a scene having been reached.
- **Gates** are scenes, choices, quest stages finishing, exits, routes, portals,
  things lying in a place, the start of the game, and the goal. A condition is
  a requirement on its gate; an effect is a provision.
- `hasItem`, `flag`, `questStage`, `questComplete` and `atLocation` (for the
  player) are keys. `all` is all of them, `any` is alternatives, `not` and
  `flag ... is: false` require nothing. `expr`, `chance`, stat and price
  conditions are *opaque*: counted as met, and printed on the chart as
  "depends on ...". Weather, season and day part are *world*: the same.
  `scenePlayed` is a key on reaching that scene (so a scene that plays gives
  it). `questFailed` is deliberately not a key.
- The reading plays the graph forward **optimistically** — opaque conditions
  pass, any provider anywhere counts — to find every key that can be had at
  all. Anything it cannot place behind a gate is treated as given freely by
  "the world": an item somebody carries, sells, or that sits in a container, a
  scene that an effect somewhere plays, an effect inside an item's `use`. That
  is generous on purpose; it is how the analysis stays honest about being a
  reading rather than a solver.

The three problems, as built:

- **Missing key** (warning) is raised for items, flags, quest stages and quest
  completion only. Places and scenes are reached in too many ways for
  "nothing leads here" to be worth saying (unreached scenes already have their
  own warning). An `any` group is only a problem when every alternative is.
- **Deadlock** (error) is deliberately strict, because it fails builds. A key is
  deadlocked only if it cannot be had even optimistically, *every* gate that
  gives it is held shut by a chain of keys that leads back to it, and nothing
  in that chain is a key nobody gives (that is a missing key instead). Partial
  or "probably" cases are not reported at all.
- **Dead end** (note) is flags only, and a flag counts as checked if any condition
  mentions it (including under `not`) or any expression's text contains its
  name, since an expression can read a flag in ways a condition does not show.

A scene's `visible` and its `when` are different questions, and the chart reads
them differently. `when` gates what happens when the scene is reached (and its
`else` is still reachable); `visible` gates whether a *location menu* offers the
scene at all. A menu scene whose `visible` carries conditions therefore gets its
own gate, "the menu entry for ...", requiring being at the place *and* those
conditions, so a talk scene hidden until a flag is raised is a missing key if
nothing raises the flag. `visible: true/false` is not a condition and adds
nothing. A `scenePlayed` condition is a key on reaching that scene.

`mace.wizard.dependencies.Analysis.record()` is the JSON-safe projection the
client chart will draw: the tree, flat nodes and edges, and the problems.

### Working with Claude

*([ADR-0012](decisions/0012-claude-as-collaborator.md))* MACE never calls a
model and needs no API key. It hands Claude a **brief**, accepts Claude's
work by whichever route suits the tool, and shows you everything that
changed before you trust it.

**The brief** *(built: `mace brief`, and the *Copy brief for Claude* button on the
task list and the Story screen)*. `mace brief <pack>` (`-o FILE` to save it) produces one
Markdown document: what a MACE game is, the full content vocabulary
(**generated** from the builders, the English phrasing and the JSON Schema, so
it's never out of date; a test fails if a tag, collection or field is
missing), your story and the dependency chart as they stand, what already
exists, what the libraries offer, the rules, how to deliver the work, and your
notes on earlier drafts. It's a pure function of the open project
(`mace.wizard.brief.brief`), so the button and the command give the same text.
For *peasants-quest* it is about 46,000 characters. The button fetches `GET
/brief`, writes it to the clipboard, and says what to do next (*paste this into
a chat with Claude along with what you want next, for example "Draft the first
act"; Claude will answer with changes to paste back into Import changes*). A
page the browser will not let touch the clipboard gets the text in a selected
box instead, so the button is never a dead end.

**With Claude Code** (it writes the files itself):

```
  $ mace author packs/games/river-crossing --web     # leave it open
  $ claude
  > Here's the pitch in .mace/story.yml. Draft the first act.
```

The `draft-mace-story` skill *(built: `.claude/skills/draft-mace-story/`)*
gives Claude Code its loop: run the brief, write
objects straight into the pack's YAML where that collection already lives,
make stubs real and link beats to what carries them out, give a reason for
each object in `.mace/changes.yml`, then run `mace validate` and
`mace story chart` and fix what they find before handing back. It never marks
anything reviewed. The open author client notices the files changing and the
review count goes up as Claude works. `mace claude <folder>` installs the
skill and a short `CLAUDE.md` into an author's own projects folder (single
source: `mace.wizard.claude_kit`; never exported, always backed up).

**With a claude.ai chat** (it can only hand back text): paste the brief and
your pitch, and Claude answers with a **bundle**, one YAML document of
objects, each with a `why:`. Paste that into *Import changes* *(built: `i` on
the terminal's task list, and the *Import changes* screen in the web client,
reached from the task list and the Story screen; both are
`mace.wizard.review.import_bundle`, the web one over `POST /import-changes`)*,
which writes it into the pack the same way Claude Code would have. The screen
is one big box (*Paste Claude's answer here*) and an *Import* button; it then
says what came in (new, replaced, story changes, problems) and links to Review. From there the two routes are the same. The brief already
tells the chat the bundle format, and the format is schema-checked
(`schemas/bundle.schema.json`,
[Schema reference](04-schema-reference.md#mace-changesyml-and-the-chat-bundle)).
A bundle that does not parse, names a collection that does not exist, or
repeats an object is refused with a message (a 400 on the wire, shown under the
box with your text left in place to fix) and nothing is written. Problems
in what it *did* write are listed, not refused: projects tolerate wrong
content, and the review shows each one against its object.

In the browser the chat route works as it is, offline included. The Claude
Code route reaches a browser author through GitHub: Claude Code works in a
clone of `mace-projects` and pushes, and the tab pulls the changes into
review ([ADR-0014](decisions/0014-games-live-in-their-authors-repos.md)).

**Review** *(built: `r` on the terminal's task list, and the Review screen in
the web client; both over `mace.wizard.review`)*. `.mace/reviewed/` is a copy of the pack as you last approved it.
The review screen is the difference between that and what's on disk now,
grouped by beat. Each object is in English with its preview and its reason,
a changed object shows before and after, and the dependency chart marks
what's new. Accept, edit, or reject each one. Rejecting puts back what you
had and keeps your note for Claude's next brief.

In the browser the task list shows a *Review — N changes since you last looked*
row whenever `desk.toReview` is above zero. The screen (`GET /review`) lists
each change under its beat (*Not tied to a beat* last) with a `+`, `~` or `-`,
its name, what it is, and its reason in quotes, or *no reason given, edited
outside the wizard*. A row opens to before and after side by side (stacked on a
phone), in the wizard's English where it has some, and a changed object also
lists which fields moved, each value read as lines (a list is one line per
item, a mapping is `key: value`, a description's conditions are spelled out the
way the preview says them) and never as a Python repr. The YAML for each side
is behind a small *Show YAML* disclosure, open by default only where there is
no English to read. A bundle that will not parse is refused in a sentence that
names the object and the field (``locations/x is missing `why` ``), not with
the validator's own message. **Accept** (`POST
/review/accept`), **Edit** (the object's ordinary editor; saving there
approves it) or **Reject** (`POST /review/reject`, with an optional note that
goes into the next brief; it saves, as the terminal does). *Accept all* is at
the top, and *See it on the chart* opens the chart with the changed steps
outlined. The chart only draws what it takes to win, so a changed object that
is not one of its steps (a cellar nobody needs) cannot be outlined; it is
listed under the chart as "Also changed, not on the chart", each a link to its
editor. That was chosen over outlining the nearest drawn ancestor, which would
point at a step that did not change and need a rule for what "contains" means.

- Your own edits in the wizard are approved as you save them. Review is only
  for changes made some other way: Claude, a pasted bundle, or hand-editing
  the YAML. Mechanically, the project records each object the wizard writes
  and saving approves exactly those, object by object. An outside edit to
  another object in the same file stays in the review.
- No baseline means everything is approved: the first time a project is opened
  in the studio or the terminal without `.mace/reviewed/`, the current files
  become it. Share never exports it; *Back up* carries it.
- Comparison is by parsed value, so reformatting or editing a comment is not a
  change. The manifest (`pack.yml`) and the `game:` block count as one object
  each; collections no model covers yet, the story and the sidecar are not
  reviewed.
- Unreviewed changes are already in the game, so you can playtest a draft
  before deciding. The task list shows how many are waiting.

**Changes from outside.** A project can notice that its files changed on disk
(`Project.changed_on_disk()`, size and time first, then a content hash) and
re-read them (`Project.reload()`, behind the one door `Studio.refresh()`). The
front end decides when to ask, because nothing in `mace.wizard` watches files:
the terminal checks on every screen (*3 files changed outside the wizard, 5
changes to review*) and the web client's routes check on every request: before
any route handles an open pack it asks `changed_on_disk()` and, if something
moved, calls `Studio.refresh()`. The next frame carries `desk.toReview` (always)
and `desk.reloaded` `{files, collisions}` (the files once, the collisions until
answered), which the client shows as a dismissible *2 files changed outside the
wizard, 3 changes to review* notice and, for each collision, an inline
*Keep mine* / *Keep theirs* showing both versions (`POST /resolve`). An object
with unsaved edits that also changed on disk is a **collision**: the author's
version stays in memory, saving is refused, and `resolve(ref, "mine" |
"theirs")` picks. Restoring a backup over the open pack goes through the same
door (`share.restore_open_project`). If a file changed under the project
between reading and saving, the save is refused until it is refreshed. On the
wire both refusals are a plain 409 (*nothing was saved; choose which version to
keep first*), not an error from the writer. In a tab nothing changes under the
project except through *Restore*, which goes through the same door.

### The Creator's Guide and story starters *(built; `mace.wizard.guide`)*

Breaking a pitch down is one problem. Not having a pitch yet is another, and
the blank page is where most would-be authors stop. The **Creator's Guide**
is a sequence of short prompts the author answers in order. Each answer feeds
`story.yml`, so by the end they have a pitch, a goal, and the start of a
spine:

1. **Start with someone who wants something.** Who is the player, and what
   do they want badly enough to leave home for?
2. **Decide how it ends.** What does winning look like? (This becomes the
   goal and, later, `winConditions`.)
3. **Put something in the way.** One big obstacle, a person or a place or a
   problem, that stops them getting it outright.
4. **Ask "what would it take?"** two or three times, which is planning
   backwards with training wheels.
5. **Give each step a place.** Where does it happen? (Stubs for places, and
   a reason to open the map editor.)
6. **Give each step a face.** Who helps, who blocks, who's lying? (Stubs for
   characters.)
7. **Let the world push back.** What is the world doing while the player
   dawdles: a flood rising, a festival ending, winter coming? This is where
   MACE's weather, seasons and pressures make a story feel alive.
8. **Decide what losing costs.** A deadline, a death, a door that closes for
   good.

Two things sit alongside the guide for an author who's stuck on a step:

- **Story shapes**: a fetch chain, a locked valley, a race against time, a
  mystery with three clues, an escort. Each one seeds a spine with beats and
  stubs to rename, the way the world starter seeds a map. They're
  genre-neutral by the same rule.
- **Sparks**: one-line prompts ("a debt nobody will admit to", "a bridge
  that's only safe at low water"), drawn through the seeded RNG so *another
  one* is a new seed and the one you liked can be got back. Each flavour gets
  its own list, like the world starter's naming palettes.

The guide's text is data in `mace.wizard`, so the terminal and the browser
show the same guide. The last step points at the brief: *you have a pitch
now, so if you'd like a first draft, here's how to ask Claude for one.*

**As built.** The eight prompts are `mace.wizard.guide.GUIDE` (id, title,
question, help, an example, and what the answer feeds). They are the list
above with these ids: `who`, `ending`, `obstacle`, `take`, `places`, `faces`,
`push-back`, `losing`. What each writes into `story.yml`:

| Prompt | Writes |
| ------ | ------ |
| `who` | opens the pitch |
| `ending` | the **goal**, and a sentence of the pitch |
| `obstacle` | a sentence of the pitch |
| `take` | beats, by *planning backwards* (its own questions, stubs included) |
| `places` | a `place` stub per name; "It takes place around…" in the pitch |
| `faces` | a `character` stub per name (`Name - what they are`); "The people who matter…" |
| `push-back` | a line of **notes**, plus a reminder that climates and world events can do the pushing |
| `losing` | a line of **notes**: the lose condition |

`Story` gained a `notes` field for the last two (they are decisions no beat or
stub holds; the brief carries them). The guide is a pure state machine like
planning backwards: `guide_step(story, state, answer, move="next"|"skip"|
"back")` returns the new story, the new state and the next prompt. The state
is plain JSON (`step`, `said`, and the planning sub-state), sent back by the
client with each answer, so a half-finished guide resumes (`move: "resume"`)
and the terminal and browser hold no logic. A blank answer skips. Going back
undoes nothing; answering a step again *replaces* what its first answer wrote
rather than adding to it, and a stub planning backwards already made is not
made twice.

**Shapes** (`SHAPES`): a fetch chain, a locked valley, a race against time, a
mystery with three clues, an escort. Each is beats with `after` links and
stubs with named roles; `apply_shape(story, shape, flavour, seed)` fills the
names from the same three flavours the world starter has (places from its
palettes, plus people and things beside them), picking through the seeded RNG
(`wizard.story-shape`). It adds to the story and never replaces: ids that
collide are numbered, names already used by a stub are not picked again, and
the goal is set only when empty. A test holds the shapes to the genre-neutral
rule: the same structure in every flavour.

**Sparks** (`SPARKS`, `spark(flavour, seed)`): 25 or more lines per flavour,
drawn through the seeded RNG (`wizard.story-spark`). "Another" is the next
seed; the same seed gives the same line.

Wire: `POST /story/guide`, `GET /story/shapes`, `POST /story/shape`,
`POST /story/spark` (spark is a POST because the dispatcher's GETs carry no
query). Terminal: `G` (capital, since `g` is the goal), `s`, `k` on the Story
screen, which suggests the guide when the story is empty. Author client: an
empty story opens on a start panel (*Start with the guide / Pick a story
shape / Give me a spark*); the same three stay beside a story under way.

## CLI and web parity

Because steps are data, the CLI and the web app render the same flow. The CLI
stays the fast path for authors who like a terminal (and for the maintainers,
since it's testable end to end); the web app adds direct manipulation the
terminal can't do — dragging map nodes, drawing routes, seeing the scene graph.

Neither is a second-class citizen. A step type that can't render usefully in the
terminal (`MapEditor`) must declare a text fallback.

### The authoring session

Phase 4 made the *questions* data and left the screens around them inside the
terminal loop, which meant "the same flow graph drives CLI and web" was true of
the steps and untrue of everything holding them. `mace.wizard.studio` is the
other half, and `mace.session` is its twin: a session holds a playthrough open
and hands out frames, a studio holds a **project** open and hands out screens.

One shape for every reply — the pack, which files are unsaved, the task list,
and whatever was asked for — so a client has one renderer, and so the problem
count in the header moves on every answer without anybody asking for it.

Three things it adds over the flow graph, and none of them is a rule:

- **Options are resolved.** A `Select` reaches a browser as the list a `Query`
  produced, because a browser cannot ask the catalog a question in the middle
  of a render. This is the piece that makes a web form possible at all; without
  it a form would go straight back to typing references by hand, which is the
  exact hole `Query` exists to close.
- **Screens are described.** The task list, a section's contents, one object's
  steps — the same three the terminal walks, as JSON.
- **The cascade is data too.** Both vocabularies ship with their questions, so
  a tag added to `mace.wizard.builders` appears in the browser without anybody
  touching the browser. `build` round-trips through the model on the Python
  side, which is what stops a browser writing content the loader would reject.

`mace.api.author` is the HTTP surface and **it is off unless asked for**.
Authoring writes to the author's disk and the session service never does, so
the routes are a separate router that `create_app` mounts only when handed an
open studio. `mace author --web` is the way in: one pack, bound to localhost,
the same questions and the same validator as the terminal. One pack per
process, the way the terminal is one pack per window — a project holds unsaved
edits in memory, and two behind one process would be two authors overwriting
each other.

**The same studio runs in the tab** *(built —
[ADR-0013](decisions/0013-the-wizard-runs-in-the-tab.md))*. The route bodies
are one plain dispatcher over a `Desk` — `mace.wizard.routes`, with
`RouteError` carrying the status each refusal has always had and no import a
browser cannot satisfy. `mace.api.author` serves it over HTTP,
and `mace.browser.Authoring` serves it to the author client from the same
Pyodide worker that runs the game, JSON text in and out. Projects live in the
tab's filesystem (`/projects/`, seeded with a bundled game), mounted on
IndexedDB and synced after every authoring request that wrote, so a reload
finds them; libraries come read-only from the bundle. The client asks the
browser for persistent storage once, and closing the tab with unsaved edits
asks first, over either transport. A playtest is played in the tab too: see above.
The first visit boots Python, a game runtime and then the YAML writer, several
seconds before the wizard can answer, so the author client says so while it
waits ("Waking the engine… first visit takes a few seconds", then "Opening
your games…"), driven by the same progress lines the game's opening screen
shows (`author/Working.tsx`). The author client
picks a transport the way the game client does, and can't tell which one it
has. So the Pages site authors as well as plays, offline once cached, with
no server anywhere.

### Sharing a pack

A pack is a directory of YAML and nothing else, so handing one to somebody is a
zip (`mace.wizard.share`). What makes it a module rather than two lines of
`shutil` is the rule on either side of the exchange.

**Errors block an export.** This is the one place the wizard is allowed to say
no. Saving is never blocked — an author has to be able to stop mid-thought — but
handing somebody a pack that will not load is a different thing. Warnings and
notes do not block: a road with no encounters is an opinion, not a fault. The
export saves first, because an export that silently left the last twenty minutes
on the floor would be worse than no export.

**An imported pack is untrusted.** Content packs are community input, which
architecture boundary 5 says to treat as such, and a zip is the classic way to
be handed a path that escapes where you meant to put it. Every entry is checked
against the destination before anything is written, and an archive that is not a
pack is refused before it can leave a directory of loose files behind. Importing
over a pack that is already there refuses unless asked twice, and when it is
asked twice it *replaces* rather than unpacks over the top — a file the new
version dropped would otherwise stay on disk and go on being loaded, leaving a
pack that is neither the old one nor the new one.

An archive never carries `.mace/`. That directory is the author's own — their
playtest setup, and the reminders they left themselves at midnight — and it is
not part of the pack.

Importing does not merge, remix, or rename. It puts somebody else's pack beside
yours, and `requires` is how you build on it: the mechanism packs already have,
and the reason `fantasy.core` exists.

    [e] in the wizard          →  peasants-quest-0.4.0.zip
    mace import <archive>      →  packs/peasants-quest/

`mace import` validates what it opened and says what is wrong with it. Finding
that out at `mace play` time would be finding out too late.

### Keeping, publishing and submitting a game

*(**Share**, **Back up my project** and **Restore** are built, and so are
**Save to GitHub**, **Bring in changes**, **Open from GitHub** and **Publish**,
which stay hidden until the owner has done the one-time
[setup](github-setup.md); submitting to the gallery is designed, not yet —
[ADR-0013](decisions/0013-the-wizard-runs-in-the-tab.md),
[ADR-0014](decisions/0014-games-live-in-their-authors-repos.md))*

Sharing is one of four ways a game leaves the wizard, and the line between
them is `.mace/`: the author's own notes go wherever the author's own copies
go, and never anywhere else.

| | Carries `.mace/` | Blocked by errors | Where it goes |
|---|---|---|---|
| **Share** (zip) | no | yes | whoever you hand it to |
| **Back up my project** (zip) | yes | no | your downloads, and *Restore* brings it back |
| **Save to GitHub** | yes | no | `<you>/mace-projects`, private |
| **Publish** | no | yes | `<you>/mace-games`, public, playable by link |

In the tab, a zip has no path to be written to, so the same routes take
`inline: true` and answer with the file's name and bytes (base64), and the
client hands them to the browser as a download. Going the other way,
**Open a shared game** and **Restore a backup** in the game picker upload a zip
(`POST /import`, `POST /restore`). If a project of that id is already there
nothing is written: the client is told, and asks *replace it* or *keep both*.
Keep both unpacks beside it as `<id>-2` and rewrites the manifest's `id` (not
`<id>:thing` references inside the content, so a kept copy of a game that names
itself that way needs a look). Restore reads the zip defensively: absolute paths
and `..` entries are refused, the entry count and the unpacked size are capped,
and it is unpacked beside its destination and moved into place, so a bad
archive leaves nothing behind. Importing a *shared* pack drops any `.mace/` it
carries. In the tab the client says one plain line: *Your work is kept in this
browser. Back it up to keep it safe.*

Saving to GitHub is optional and the wizard works without it. The owner's
one-time setup (GitHub App, Worker, Pages variables) is a checklist in
[github-setup.md](github-setup.md). The author's setup is two
pre-filled GitHub pages: create the backup, then let MACE use it, through a
GitHub App that can see only the repos you pick. After that it is one button,
*Save to GitHub* (saving on its own after an edit is still to come). If
GitHub has changes this device has not brought in, saving says so and
changes nothing; *Bring in their changes* takes them in. Changes that arrive from
outside, such as another device or Claude Code working in a clone, come in
through the same reload the studio uses for files changed on disk. Review
counts them as unreviewed, because `.mace/reviewed/` came with them.

**What signing in lets MACE do, and how to take it back.** The token can
read and write file contents in only the repositories you installed the app on
(your backup, and your published games once you publish), and nothing else: no
account settings, no other repositories, no issues or workflows. It stays in
this browser. The panel always says *Signed in to GitHub as <you>* with a
**Sign out** button, which deletes the token from this browser. On a computer
other people use, tick **This is a shared computer — forget me when I close the
tab** before signing in: the token is then kept for that tab only and is gone
when it closes. Sign out leaves one thing behind on purpose: the per-game list
of file names and content hashes that tells a later save whether GitHub has
changes you have not seen. It holds nothing the game's own files in this
browser do not already, and clearing it would make the next save refuse as
stale. To revoke the app everywhere, at once, on GitHub: Settings,
Applications, Authorized GitHub Apps, MACE Authoring, Revoke.

From the terminal, `mace publish <pack> <dir>` writes the same published layout
(Share's files under `<dir>/<id>/` and an updated `<dir>/games.json`) into a
local clone of `mace-games`. It refuses on errors, as Share does, and commits
nothing: look, then commit and push it yourself.

A published game plays from a link (`?game=github:<you>/mace-games/<id>`), so
showing it to friends needs nobody's approval. **Submit to the gallery** files
a pre-filled issue on the MACE repo. An Action validates the game, autoplays
it, and opens the pull request, so the author never forks anything. See
[Library & community § contribution flow](11-library-and-community.md#contribution-flow).

### The map editor

The one screen a browser draws that a terminal cannot, and the reason a step
type the terminal renders badly (`MapEditor`) declares a text fallback rather
than being refused: a position is a pair of numbers, and dragging is one way of
choosing one. Everything it writes goes through the ordinary wizard — dragging
a place posts the same `location.mapPosition` answer the terminal writes when
somebody types `0 120`.

Two things it does not do, deliberately:

- **It never turns a guess into a choice.** A place with no `mapPosition` comes
  over as `null`, is drawn where the client puts it, and says *not placed*. An
  editor that quietly wrote a position the first time somebody opened the map
  would be an editor that wrote content nobody asked for.
- **It does not replace the forms.** Clicking a place or a road opens its
  flow. Dragging is a way to place a location, not a way to write everything
  else about one.

Drawing a road is **one call**, because it is one authoring intention: a route
is a road and an exit is the option to walk down it. `Studio.link` writes the
route and both exits, and `unlink` takes the exits away with it — an exit
naming a route that is gone is a dangling reference, and leaving an author to
find two of them is not a tool being helpful. That is the rule the world
starter has followed since phase 4; the map editor is the second thing to obey
it, which is why it lives in `mace.wizard` rather than in the browser.

**Drilling into a hub.** A place naming another via `submapOf` (docs/06 §
"A hub's own small map") never draws on the world canvas — it would just be
clutter for a room nobody can walk into from outside its castle. A hub
(anywhere named by another place's `submapOf`) carries a small badge on its
pin instead; clicking it swaps the canvas to that hub's own places, plus the
hub itself pinned at a fixed origin to anchor around, with a "back to the
world map" control to return. Positioning and drawing roads inside that
scoped canvas are the exact same `location.mapPosition`/`/roads` calls as the
world map — an interior place's position just means "on its hub's canvas"
instead of "on the world's." A small form lets an author add a new room
without leaving the scope, which posts the new location's `location.submapOf`
answer in the same breath `Studio.create`'s `answers` parameter already
supported for every other step, so it never needed a new endpoint. This is a
convenience, not the only way in: `submapOf` is an ordinary wizard step,
answerable — and readable by a screen reader — from a place's own form, same
as any other field.

**Drawing a feature.** The same canvas draws map features
([ADR-0015](decisions/0015-map-features.md)). Pick a kind (river, forest, or
any word), press *Draw*, tap or click the map to add points, then *Done*; *Undo
point* removes the last one and *Cancel* drops the sketch. A drag still pans. A
line needs two points and an area three, and *Done* is disabled until then.
Tap a drawn feature to select it, then rename or rub it out. Everything goes
through the ordinary wizard: `Studio.create("mapFeatures", ...)` with the kind
and points as answers (`mapFeature.kind`, `mapFeature.points`), `answer` for a
rename, and `delete`, so the YAML is written by the same ruamel round-trip as
every other map edit and the author's comments survive. The points step is a
single `Repeat` of `{x, y}`, because the web wizard cannot nest a `Repeat`
inside another, which is why a feature is its own collection of one object per
shape instead of a list of shapes inside one.

### The live preview

Beside the form, the object **as the engine will see it**. The gap a form
cannot close on its own is `extends`: the file is not the object. A troll that
inherits from `fantasy.core:bridge-troll` and writes only `strength: 85` has
eighty hitpoints, a combat profile and a response to the dark, and none of that
appears anywhere the author can see. A conditional description is the same
problem the other way — three lines in a file and one line in play.

So the preview is built from the *compiled* pack, and every value says whether
the author wrote it or inherited it, in words rather than in a shade. An author
who cannot tell what they typed from what they were given is an author who will
retype it.

It is genuinely live, because compiling never touches the disk: a preview of
unsaved work is true rather than approximately true, which is the same property
that makes playtest-from-anywhere work. An object that will not build shows why
instead of going blank — a preview that vanished exactly when somebody broke
something would be a preview nobody trusted.

### The scene graph

Nothing on it writes. It is not an authoring step — it is the thing an author
cannot hold in their head past about a dozen scenes, and the one question worth
asking of a pack that size: **is there any way in?**

Reachability comes from the wizard, computed the way `mace validate` computes
it, so the graph and the problem list cannot disagree about whether a scene is
orphaned. A client that walked the edges itself would be a second
implementation of the rule, and the first thing a second implementation does is
drift. A scene reachable only from its own `goto` is unreachable, which is what
makes a loop show up as an island rather than as a healthy corner of the map.

Laid out in columns by depth from an entrance rather than as a force
simulation: a story is a thing with a beginning, and an author looking for the
way into a scene reads left to right. A force layout would look more impressive
and answer the question worse. Scenes that will not compile are named
separately, because a scene missing from the graph is not a scene somebody
deleted.

The client lives at `#author` in the same build as the game. It renders the
three screens and every field type that can be answered with a control; a
field a builder drives — a condition, a repeat, a statblock — is shown as its
English description and says the terminal can change it, because rendering
nothing would lose an author's content silently. Its tests replay frames
recorded from a real project by `tests/test_web_author_wire.py`, the same
arrangement the game client has and for the same reason.
