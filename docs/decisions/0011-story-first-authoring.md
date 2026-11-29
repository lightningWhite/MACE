# ADR-0011 — Story-first authoring: the pitch, the spine, and the dependency chart

**Status:** Accepted

## Context

The wizard is organised the way the engine is: places, characters, items,
quests, each a section on the task list ([Authoring](../09-authoring-and-wizard.md#the-authoring-model)).
That is the right shape for *storing* a game and the wrong shape for
*thinking* about one. An author thinks "the player needs the locket, which is
in the drowned chapel, which the abbess won't open until…" — a chain that cuts
across every section at once.

Nothing in the project holds that chain. It lives in the author's head, and
the head is the part that does not scale: every new object is something else
that has to stay consistent with everything already written, so the load
grows much faster than the game does. Building a real game surfaced this
directly — the parts were all authorable, but holding them together was the
hard part, and picking the work back up after a break meant reconstructing
the whole thing from the YAML.

What authors *do* have, usually, is a few paragraphs of prose: the premise,
the goal, the obstacles, roughly how it fits together. Today that prose has
nowhere to go.

## Decision

Add a **story layer** above the collections, made of three things, plus one
analysis that ties it to what is actually built.

**1. The pitch and the spine live in the project.** A new sidecar file,
`.mace/story.yml`, holds the author's prose **pitch** verbatim, the game's
**goal** in a sentence, and a **spine**: a list of **beats** (story beats —
"cross the river", "earn the ferryman's trust"), each saying which beats must
come before it. It is authoring metadata in the same sense as
`.mace/project.yml` ([open question 8](../13-open-questions.md#8-does-the-wizard-write-yaml-or-a-project-file--resolved)):
true about the *work*, never observed by a player, never loaded for play. It
gets a pydantic model and a JSON Schema like every other thing an author
writes, because Claude and hand-editors will write it too.

**2. Stubs are named placeholders, and they become real on first use.** A
**stub** is "the old ferryman" or "the locket" before either exists: a kind
(character, item, place, quest, flag), a name, and notes. Stubs appear in
pickers marked *not made yet*. Picking one creates the real object right then
— id from the name, `kind` set, the stub's notes carried into the object's
authoring note — and records on the stub what it became. So **content never
references a stub**; the rule that dangling references cannot be created
([Authoring § the flow graph](../09-authoring-and-wizard.md#the-flow-graph))
stands unchanged. A stub nothing has made real yet is a *note* on the problem
list, not an error. *(As built: the picker value is `stub:<id>`, and the swap
happens in `Step.write`, which makes the object through `Studio.create` — the
path "new" uses — so nothing about a born-from-a-stub object differs from one
made on purpose. `flag` stubs have no picker yet, so they stay plan-only. Only
pickers offer stubs; listings of what a pack holds never do.)*

**3. Planning backwards is a guided flow.** Starting from the goal, the wizard
asks one question over and over — *what does the player need before they can
do this?* — and each answer becomes a beat and the stubs it mentions. This is
the adventure designer's puzzle dependency chart, built one small question at
a time, and it is how a pitch gets broken down without the author facing a
blank form. *(As built it is a pure state machine, `mace.wizard.planning`, and
the stubs are typed as a kind and a name. The wrong-story rule is as written:
a missing `after` target or a loop is a warning, never a refusal to load.)*

**4. The dependency chart is computed from real content, and drawn.** *(The
analysis and `mace story chart` are built: `mace.wizard.dependencies`. As built
it reads the compiled pack rather than raw mappings, keys flags per entity, and
is optimistic about anything it cannot place; see
[Authoring § the dependency chart](../09-authoring-and-wizard.md#the-dependency-chart).)** A pure
function in `mace.wizard` walks every condition and effect in the project and
builds a requires/provides graph over **keys**:

| Key | Required by | Provided by |
|---|---|---|
| An item | `hasItem` | `giveItem`, `transferContents`, `spawnEntity`, starting inventory, an item placed where the player can take it |
| A flag | `flag` | `setFlag` |
| A quest stage | `questStage`, `questComplete` | `advanceQuest`, the stage before it completing |
| A place | `atLocation` | reachable by exits from the start, `move`, `openRoute` |

The things that require and provide are scenes, choices, quest stages, exits,
and the game's own `winConditions` — which is the **goal** node every chart
ends at. Everything is computed fresh every time; nothing is cached, for the
same reason the task list isn't ([tasks.py](../../src/mace/wizard/tasks.py)).

From that graph come three new kinds of problem, reported by the same
validator `mace validate` runs, so the chart and the problem list cannot
disagree:

- **Missing key** (warning): *"the ferry scene requires the Locket; nothing
  in this game gives it."*
- **Deadlock** (error, when certain): a key reachable only through something
  that already requires it — the abbess opens the chapel only if you have the
  locket, and the locket is inside the chapel.
- **Dead end** (note): a key provided and never required — *"`met-the-abbess`
  is set but nothing checks it."* Often deliberate, so only a note.

Where content can't be seen through — `expr`, `chance`, `setVar` — the
analysis says so on the edge ("depends on an expression") instead of
guessing. `any` becomes alternative edges; `not` requires nothing.

The chart has **two layers on one canvas**: the *plan* (beats from
`story.yml`) and the *build* (keys and edges from content), joined where a
beat is linked to the content that carries it out. A planned beat with no
content behind it is drawn dashed. A missing key is red. Layout follows the
scene graph's rule — columns by depth from the start, the goal at the far
right, read left to right — because a story has a beginning.

## Alternatives

- **Story outline as content** (a `story:` block in the pack, shipped to
  players). Rejected: the pitch is the author's working notes, often with
  spoilers and half-ideas, and content is what other packs inherit and players
  download. Rule 3 of `CLAUDE.md` separates content from state; this
  separates content from *drafts*.
- **Soft references in content** (let a location list `stub:ferryman` until
  it exists). Rejected: it would make every loader, validator and engine path
  understand a not-yet-real thing, and reintroduce the dangling reference the
  wizard was built to rule out. Making the stub real on first use gets the
  same "mention it before it exists" freedom without that.
- **Hand-drawn chart only** (the author draws boxes and arrows). Rejected as
  the only chart: a drawing tells you what you meant, not what you built, and
  drift between the two is exactly the bug authors can't see. It survives as
  the *plan* layer, checked against the built one.
- **Chart from the plan only** (no content analysis). Rejected for the same
  reason in reverse — and the content analysis helps a game that has no
  `story.yml` at all, including every game already written.

## Consequences

- A second sidecar file, and a second pydantic model plus schema to keep in
  step. Small, and it keeps prose-heavy, frequently rewritten text out of
  `project.yml`.
- The requires/provides walk needs a line per condition and effect tag, the
  same discipline `builders.py` and `language.py` already have: a test fails
  when a tag is added without saying what it requires or provides.
- "An item placed where the player can take it" and place reachability are
  approximations — the analysis is a reading of the content, not a solver,
  and it says *probably* where it can't be sure. Deadlock is reported as an
  error only when no alternative path exists at all.
- Beats give the wizard a second way to organise work ("what's left for beat
  3?") alongside the collections. The task list keeps its sections; the story
  view is an additional screen, not a replacement.
