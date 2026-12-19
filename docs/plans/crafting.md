# Plan: building crafting, gathering and survival

The working plan for building [docs/15](../15-crafting.md) (crafting by
discovery) and its decisions, [ADR-0017](../decisions/0017-crafting-by-discovery.md)
to [ADR-0020](../decisions/0020-exposure-hazards-and-protection.md), with
[ADR-0022](../decisions/0022-use-this-on-that.md) replacing the verb parts of
ADR-0017. It is
written so that a fresh session with no memory of the design conversation can
pick it up. Tick the boxes as steps land, in the same commit as the step.

**Read first:** `CLAUDE.md`, then docs/15 end to end. docs/15 is the
specification. Where this plan and docs/15 disagree, docs/15 wins; fix this
plan.

---

## How the work is run

The owner asked for Sonnet agents to do most of the implementing and Opus to
review, to make tokens go further.

- **The main session (Opus) orchestrates.** For each step it writes a brief for
  the implementer, runs the gate, sends the review, decides on the findings,
  commits and pushes. It does not write large amounts of code itself, and it
  doesn't read whole diffs when a review summary will do.
- **Implementers are Sonnet agents** (`Agent`, `subagent_type:
  general-purpose`, `model: sonnet`), run one at a time in the main checkout,
  because each step builds on the last. A brief names: the step, the docs/15
  sections it implements, the files to touch or create, the tests to write,
  the "done when" list below, and these rules: the CLAUDE.md architecture rules,
  numpy-style docstrings, `snake_case` Python and `camelCase` YAML, no new
  dependencies, and don't commit.
- **Reviews are Opus** (`Agent`, `model: opus`): the step's diff against
  docs/15 and CLAUDE.md, looking for correctness bugs, determinism leaks
  (wall clock, bare `random`, dict-order dependence), content written into
  state or state into content, rules leaking into a front-end, and missing
  tests. Findings come back as a list; the orchestrator sends the ones worth
  fixing to a Sonnet agent, then reviews the fixes once more if they were
  substantial.
- **Small fixes** (a failing test, a typo, a formatting complaint) the
  orchestrator can make directly; spinning up an agent costs more.
- **Pause for the owner** at the checkpoints marked ⏸ below, and whenever a
  design question comes up that docs/15 doesn't answer. Write the answer into
  docs/15 (or a new ADR) as part of the step, per CLAUDE.md.

### The gate, before every commit

```bash
black --check src tests && ruff check src tests && mypy src
pytest -q                                   # ~3.5 minutes, 2410 tests at the start
mace validate packs/
npm --prefix web run check && npm --prefix web test        # if web/ or the wire changed
NODE_USE_ENV_PROXY=1 npm --prefix web run assets            # once per session, and after engine changes
NODE_USE_ENV_PROXY=1 npm --prefix web run check:pyodide     # after touching the engine, the bundle, or mace.browser
```

`pre-commit` isn't installed in the cloud container; the commands above are
what its hooks run. The `MACE` cloud environment's setup script installs the
Python package (`.[api,dev]`) and the web client's npm packages. Node's
`fetch` ignores the proxy unless `NODE_USE_ENV_PROXY=1` is set, and the Pyodide
assets come from `cdn.jsdelivr.net`, which that environment allows.

### Fixtures that change on purpose

- **Golden replays** (`tests/golden/`): regenerate with
  `MACE_UPDATE_GOLDEN=1 pytest tests/test_golden_replay.py` only when a step
  says its behaviour change is intended, and say so in the commit message.
  Every step below must leave existing golden files unchanged unless it says
  otherwise. Each step that adds behaviour adds its own golden replay.
- **Crafting goldens** (`tests/golden_craft/*.json`): step 4c changed all of
  them on purpose (the action shape moved from `things`/`verb` to
  `using`/`targets`). Regenerate with `MACE_UPDATE_GOLDEN=1 pytest
  tests/test_golden_craft.py`, and `web/src/test/crafting.json` with
  `MACE_UPDATE_FIXTURES=1 pytest tests/test_web_craft_wire.py`.
- **The wire** (`web/src/test/frames.json`): regenerate with
  `MACE_UPDATE_FIXTURES=1 pytest tests/test_web_wire.py` when a step changes
  what front-ends receive, and say so in the commit message.
- **JSON Schemas** (`schemas/`): regenerate with `python -m mace.model.jsonschema`
  whenever a content model changes. `tests/test_schemas.py` fails if they
  drift.

### Where the code goes

`src/mace/engine/step.py` is already about 3,800 lines. New rules go in a new
subpackage, `src/mace/engine/craft/` (matching, making, thinking, gathering,
spoilage), with `step.py` only dispatching to it. New content models go in new
files under `src/mace/model/` (`recipe.py`, `verb.py`, `forage.py`,
`status.py`), registered as collections in `src/mace/content/library.py`
beside `encounterTables`. New actions go in `src/mace/engine/actions.py` and
its `decode`, following `ChangeCombatMode` for the help setting. New events go
in `src/mace/engine/events.py`. View-model additions go in
`src/mace/session/view.py`, with their `record()` shared by every front-end.

### Commits

One step is one to three commits on the session's branch, each passing the
gate, each pushed. Commit messages follow the repository's style (a summary
line, then what and why), say when a golden file or the wire was regenerated,
and end with the session's attribution lines.

---

## The steps

Each step lists what docs/15 sections it builds and when it's done. Steps are
in dependency order.

### 1. Recipes and verbs, items only

docs/15 § Recipes, § Verbs, § Trying something (steps 1–3 and 6 of the
answer order), § Matching is exact, § Tools (without `uses`), § Know-how,
§ Which parts Make uses, § Time in minutes.

- [x] Models and schemas: `Recipe` (inputs, tools, verb, minutes, output with
      `item` only, effects, say, known, secret, tags, hint), `Verb` (id, name,
      prompt, needs, cannot, minutes, known, for, say). Collections `recipes`
      and `verbs`. `game.rules.crafting` (on/off, `help`, `thinkMinutes`).
- [x] Default verbs in `packs/mace.core`: combine, strike, heat, cut.
- [x] Engine: exact matching (tags, items, quantities, tie-breaking by input
      order), `Craft`, `Make(recipe, using?)` with the part-picking order and
      remembered choices, known recipes, the minutes remainder.
- [x] Events: `craft.made`, `craft.failed`, `craft.refused`,
      `recipe.learned`. Effect `learnRecipe`, condition `knowsRecipe`.
- [x] CLI: a Workbench screen. Numbered list of things; the player types
      `2 5 7`, then picks a verb from a numbered list. Know-how list with Make.
- [x] Validation: a warning (not an error) when a recipe input or tool is
      something no item in scope provides.
- [x] Tests: unit tests for matching (exact, extras, tags, quantities,
      ambiguity), Make's part choice, the minutes remainder; a golden replay of
      a small test pack (in `tests/`, not `packs/`) that discovers a recipe and
      then Makes it.

**Done when** a test pack can discover and remake a spear in the CLI, and
every existing golden file is unchanged.

### 2. The world

docs/15 § What gets made lives in the world (without shelter), § Tools.

- [x] Fixtures as inputs and tools (the Workbench's "around you"), `place`
      outputs, `lifespan` with `becomes`.
- [x] Effects `place`, `removeEntity`, `replaceEntity`, `learnVerb`.
      Conditions `nearby`, `holding`.
- [x] Tool `uses` (simple count, spent per make; `per` and `breaksInto` come
      in step 11).
- [x] Tests and a golden replay: build a fire, let it burn to embers, rekindle
      it; rain douses an unsheltered fire through an `env` response.

### 3. Failure, hints and fallbacks

docs/15 § Trying something (steps 3–5), § Near misses and waste, § Fallbacks,
§ How much the game helps, § Think, step by step.

- [x] Recipe `when`, `failsWhen`, `chance` (on the `craft` RNG stream), near
      misses with `lose`, verb fallbacks (`ifAll`, `ifAny`, `lose`), the tried
      set.
- [x] `Think` with all three help levels; `ChangeCraftingHelp`; the
      `craft.thought` event; the help level in settings in the CLI.
- [x] Tests for each answer path in order, and that a tried attempt costs no
      time; golden replays for strict and guided Think.

### 4. ⏸ First playtest

docs/15 § Building it, step 4.

- [x] A tiny "first night" game in `wip/first-night/`: wash up with a few
      things, find more lying about (hand-placed entities, no gathering yet),
      and light a fire before dark and the first exposure bites. Five to eight
      recipes, near misses and a fallback or two, descriptions that hint.
      Written with the `draft-mace-story` skill if it helps.
- [x] **Stop and ask the owner to play it.** Pages only deploys `main` and
      doesn't bundle `wip/`, so this is a CLI playtest: either on the owner's
      desktop (`pip install -e . && mace play wip/first-night` on this branch),
      or played through the chat, with the session running `mace play` and
      relaying the screens. Ask which they prefer.
- [x] Write what was learned into docs/15 (time costs, help, wording) before
      going on. This is the point to change course if discovery isn't fun.

### 4b. Feedback from the first playtest

docs/15 § What the first playtest taught; ADR-0021.

- [x] `lifespan.minutes` (exactly one of `ticks` and `minutes`), counted in
      world minutes with the crafting remainder; an absolute expiry in state.
- [x] Warmer and colder: `warmth` on `craft.failed` (`closer`, `wrong-verb`,
      `extra`) under guided and open help; phrased once by the CLI and once
      by the web.
- [x] `junk` on the bench's things (guided and open) and opaque `goesWith`
      (open); greyed and highlighted on the web, `(no use)` in the CLI.
- [x] `QuestStage.aims` (schema, model, validation, wizard step) and Think's
      aim closure; `toward` on `craft.thought`.
- [x] Web: the result drawn under the verbs or card the player tapped and
      scrolled into view; a *new* marker; hitpoints never shown as 0 while
      alive; a test that death at the bench ends the game.
- [x] Golden replay `tests/golden_craft/feedback-warmer-colder-and-minute-lifespans.json`.
- [x] **Content rework and a second playtest.** (Done across 4c–4e.) Rework First Night with
      staged recipes, `aims`, labelled parts and no wasteful near misses, then
      ask the owner to play it again.

### 4c. Use this on that

docs/15 § Recipes, § Trying something, § Decisions made building step 4c;
ADR-0022. The second playtest found verbs forcing the player's intent into the
author's vocabulary, and exact matching punishing two valid alternatives for
one part. An attempt is now "use these on those".

- [x] ADR-0022 and the supersession note on ADR-0017.
- [x] Model: recipes have `using` and `targets` (role-tagged parts with `anyOf`),
      an optional `verb`; near misses have `extraUsing`, `extraTargets`, `swapped`;
      the pack-level `craftFallbacks` collection with role-aware `ifAll` /
      `ifAny` and per-role `lose`; verbs are words (the gather fields stay);
      `game.rules.crafting.tryMinutes` and `nothing`. Schemas regenerated.
- [x] The role key is `targets`, not `on`, which YAML 1.1 reads as `true`.
- [x] Validation: parts, `anyOf` and fallbacks checked; verb shadowing dropped
      for crafting; near-miss and failure `lose` names checked by role.
- [x] Engine: `Craft(using, targets, choice)`; relaxed-exact matching (several
      things for one part, every fitting recipe returned); `craft.choose` and
      its answer; role-aware near misses and fallbacks; `swapped` warmth; the
      tried key `(using, targets)`; Think without verb gating, with a `role`.
- [x] View-model: no `verbs`; `asUsing` / `asTarget` groups on every thing (none at
      `strict`); card parts with a `role`; `mace.session.highlight`, the
      reference for the highlight rule.
- [x] CLI Workbench: `(use) >` then `(on) >`, `*` picked and `+` lit, the
      `(which) >` question; the wizard's flows for the new shapes.
- [x] Tests, including roles, `anyOf`, alternatives, strays, `craft.choose`,
      the highlight helper with the owner's scenario, and the tried key.
- [x] Fixtures changed on purpose: every `tests/golden_craft/*.json` and
      `web/src/test/crafting.json` (and the `spear-test` pack gained a sling
      and bolas). `tests/golden/` and `frames.json` are unchanged.
- [x] A recording for `craft.choose` (asked, answered, a short recipe refused),
      an `anyOf` part with both alternatives picked, and a `swapped: true` near
      miss: `tests/golden_craft/choose-any-of-and-swapped.json`, in the
      `choice-test` pack.
- [x] **Web Workbench**: two tap steps, the highlight rule from docs/15 in
      TypeScript, `craft.choose`, the new action and event shapes (no `verbs`,
      no `junk` or `goesWith`; `warmth` `swapped`; thought `role`).
- [x] **First Night content** moved to the new shapes (`inputs`/`tools` to
      `using`/`targets`, verbs to words, verb fallbacks to `craftFallbacks`,
      near-miss `extra` to `extraUsing`/`extraTargets`, `verb:` near misses to
      `swapped`, `anyOf` for the tinder alternatives). It does not validate
      until then.
- [x] **A third playtest** on the owner's phone (2026-12-09, build
      00e9042). Findings in 4d.

### 4d. ⏸ Third playtest: polish the Workbench, make warmth and shelter work

The owner's verdict on the use-on build: **"fun and usable and intuitive. I
like it a lot!"** The highlighting is "really helpful". Discovery by feedback
works; what's left is the layout and the survival half of the game, which was
never built properly (see step 6). Findings, in the owner's words where it
matters:

1. **Related things sit on opposite sides of the page.** The Try / Use
   buttons and info are at the top, the selections at the bottom, and results
   in between. "Clunky."
2. **Selections stay selected after an attempt.** The owner expected them to
   clear.
3. **The two steps feel disjointed.** Picking things to use and then switching
   to pick what to use them on feels like two separate screens.
4. **The lean-to gave no way in.** After building it, the owner didn't know how
   to "go into it" to make the fire in it. (In the engine the lean-to is a
   fixture at the same place, so a fire lit there already counts as roofed;
   nothing tells the player that.)
5. **Died despite the fire and food.** They cooked crab ("burning my fingers
   was funny, nice touch!"), got the fire going, left the Workbench, sat by the
   fire, ate, and still died of cold. "How do I not die? That wasn't clear.
   Should the fire have prevented the cold from affecting me so much? Or did I
   need to be able to get into the shelter?" Cause: neither a fire nor a roof
   reduces exposure in the engine yet (that is step 6, ADR-0020). The game fakes
   it with a "Sit close to the fire" scene (`warm-yourself` in
   `packs/games/first-night/story.yml`) that grants +100 endurance for 4 ticks
   and spends 3, against an 18-tick night chill fired by the quest
   (`nightfall-chill` in `world.yml`). Time spent at the Workbench is unwarmed,
   and nothing tells the player the warmth runs out.

**The owner's design for the Workbench (build this):**

- **One screen, one list, a role toggle.** A toggle at the top switches between
  **Use** and **On**. Tapping a thing marks it in the current role, and the two
  roles look different by colour *and* pattern (colour-blind friendly): for
  example yellow with a solid border and ● for Use, blue with a striped or
  hatched fill and ◆ for On. Green highlighting of compatible things keeps
  working in both roles, by the same docs/15 rule.
- **Underneath the selections, a summary line**, "Use: knife, flint · On: dry
  grass", and **the Try button directly under it**, so what you picked, what
  you're about to do and the button are together.
- **Results appear right there**, under the Try button, beside what produced
  them.
- **Clear the selection only when something was made** (`craft.made`). After
  an attempt that comes to nothing (a failure, a near miss, a fallback, "tried
  already", a refusal) the picks stay, so the player can drop or add one thing
  and try again without rebuilding a complex selection; and when the engine
  asks `craft.choose`, which re-sends the same picks. (The owner's refinement,
  after the third playtest.)
- Think and Know-how stay reachable but out of the main flow, e.g. as a row
  below the result.
- The CLI keeps its `use:` / `on:` prompts; only the web changes.

**Make warmth and shelter real** (pull the needed part of step 6 forward):

- A burning fire at the player's place, and a roof over it, must reduce
  exposure through the engine, per ADR-0020 (fixture `shelter`/protection,
  hazards as content), not through a scene. First Night's `warm-yourself`
  workaround goes once this works, or becomes flavour only.
- The lean-to needs a visible meaning: its description, and the place view,
  should say that you are under it and that a fire lit here is sheltered
  ("You can work under the lean-to here; a fire lit here is out of the rain").
  Decide whether a shelter is entered (a sub-location) or simply stands where
  you are; standing where you are is simpler and is how the engine already
  treats `nearby: roof`. Say so in the text either way.
- The player must be able to see why they're losing hitpoints and what stops
  it: this is step 5's "what's affecting you" sheet (exposure, its cause, what
  protects). Pull at least the exposure line forward.
- Retune First Night so a player who lights a fire and builds the lean-to
  survives the night comfortably, and one who does neither doesn't. Check
  with scripts (see "Resuming" below) and a fourth playtest.

- [x] Web Workbench: role toggle, one list, patterned roles, summary + Try
      together, results beside them, selection cleared after something is
      made (kept after an attempt that comes to nothing).
- [x] Fire and shelter reduce exposure in the engine (step 6 subset), with a
      golden replay; First Night's warm-yourself workaround removed or made
      flavour.
- [x] The lean-to (and any shelter) says plainly that you're under it.
- [x] Exposure shown with its cause and what protects (step 5 subset).
- [x] First Night retuned (`scripts/first_night_survival.py`).
- [x] A fourth playtest (2026-12-09, build 10e8648). Findings in 4e.

### 4e. Fourth playtest: polish, where things are, food, and sleeping

The owner's verdict: **"This is looking really good! I'm liking it a lot!"**
Findings, and the decisions taken (the owner asked for best recommendations
and was away; revisit any of these at the next playtest):

1. **On lights things with nothing picked.** With the On role in hand and
   nothing picked, things lit. *Decision:* nothing lights until something is
   picked, in either role. `mace.session.highlight`, `web/src/crafting.ts`
   and `highlight.json` change together; the CLI's skipped first step also
   lights nothing now.
2. **Forgetting to switch the role.** *Decision:* the things themselves show
   what a tap will do. Unpicked things carry a faint ghost of the role in
   hand (○ and a solid edge under Use, ◇ and a dashed edge under On), and
   the toggle stays in view while the list scrolls. No second control per
   thing: that crowds a phone.
3. **The weather warning is long, and stayed red by the fire under the
   roof.** Two causes: the line is too long for the status bar, and under
   85% protection exposure still crept up, because the rule only recovers
   when *nothing* bites. *Decisions:*
   - **Partial protection lets you recover.** Each tick, exposure gains
     what still bites and sheds `SHELTER_RECOVERY × max(0, 1 − c)`, where
     `c` is the summed `weight × (1 − protection)`. At `c = 0` it is
     today's recovery; at whole `c ≥ 1` with nothing authored it is
     today's gain, so existing goldens stand. By a fire under a roof you
     warm up.
   - **The engine says how you stand:** `exposureStatus` on the sheet,
     `none`, `sheltered` (a source keeps off a hazard here), `recovering` (easing,
     nothing sheltering you), `exposed` (it is getting worse), `hurting`
     (damage is being dealt). Damage also scales by `min(1, c)`.
   - **The status bar shows an icon, not a sentence:** a shield when
     sheltered, a cold/weather mark when exposed, a red ⚠ when hurting, each
     with an accessible label, and a tap opens the Character panel.
4. **Try it looks muted, and its yellow is the Use colour.** *Decision:* Try
   gets its own strong colour, distinct from both roles, and only looks
   muted when there is nothing to try or a try is in flight.
5. **Am I under the lean-to? Where is my fire?** The place view and the map
   show no fixtures. *Decisions:* the place view lists what stands here
   ("Here: Campfire, Lean-To — you're under it"), saying "you're under it"
   for anything with `shelter`; the map marks places with something you
   made standing there (a campfire, a lean-to), from the engine. First
   Night's roofed copy of every location description goes: the place view
   says it now.
6. **Roast crab: "you eat it", then it's in the pack, and nothing can be
   done with it.** *Decisions:* making food does not eat it; the recipe's
   `say` stops claiming so. Food is eaten from the pack: items with
   `item.use` get a Use button (labelled by a new optional `use.verb`,
   "Eat"), through the existing `Use` action. The pack groups what you
   carry by what you can do with it, from view-model flags: things to use
   (eat, drink), things to wear, and everything else. The roast crab gives
   warmth and a little health when eaten.
7. **Passing the night.** *Decision:* a **Rest until morning** action, `Wait`
   with `until: dawn`, offered at night. It waits tick by tick and stops
   early when something turns against you: exposure starts to hurt, a fire
   you are relying on goes out, the weather turns, an encounter or story
   event happens. The interruption says why ("You wake shivering: the fire
   is out."). Deterministic, recorded like any action. ADR-0023.

- [x] Highlight with nothing picked; role ghosts on things; sticky toggle;
      Try's own colour (1, 2, 4).
- [x] Partial protection recovers; `exposureStatus`; status-bar icon to the
      Character panel (3). Golden: the shelter-test recording changes on
      purpose; `tests/golden/` unchanged.
- [x] Place view "Here", "you're under it", map marks for what you made (5).
- [x] Use from the pack, `use.verb`, pack groups; roast crab eaten from
      the pack (6).
- [x] Rest until morning, interrupted by danger; ADR-0023 (7). `Wait` with
      `until`, offered from `rules.restPrompt`; golden `rest-until-morning`.
- [ ] Follow-up (ADR-0023): move quest stepping (`_advance_quests` and the
      judging) into `_advance`, so `Wait(n)`, `advanceTime` and travel see every
      day part they pass through, as a rest does today.
- [x] First Night re-checked with `scripts/first_night_survival.py` after
      the rule change (24 and 48 seeds; see docs/15).
- [x] A fifth playtest. ⏸ Findings in 4f.

### 4f. ⏸ Fifth playtest: a Workbench a first-time player understands

A first-time player got lost on the Workbench and thought it was broken.
Findings:

1. The list jumps. A picked thing got a bolder name, a thicker edge and an
   extra USE/ON word, so it grew and everything after it reflowed.
2. The colours read as random: picks, hints, the lit edge and Try all
   changed colour in ways a newcomer could not follow.
3. "Use" and "On" meant nothing to her, nor did their order. She expected
   columns.
4. Hints and picks look alike. A hint should be quieter than a pick.
5. The ○/◇ ghosts crowd the tiles.
6. It should make sense without help, and also have a help button.

*Decisions* (prototyped first, in `docs/prototypes/workbench-4f.html`, a
self-contained page with made-up things and recipes):

- **A sentence of two boxes.** A pinned tray holds a Use box, an arrow, and
  an On box, read back underneath in words ("Use the pocketknife on the
  coconut husk."). Tapping a box makes it the one being filled; it replaces
  the separate toggle and the ghosts.
- **Tiles never change size.** Every thing has the same footprint and a
  fixed slot at its right edge: empty, ● (in Use), ◆ (in On), or a faint ✦
  (might go with what's picked). Names may wrap to two lines.
- **Hints are quiet and explained.** A faint ✦ and a soft tint, with a key
  line only while hints show: "✦ might go with the pocketknife".
- **No automatic switch to On**, because using several things together is
  common and switching would suggest nothing else fits. The one exception:
  when nothing else could go with the Use picks and something could be the
  target, the bench moves to On and says why ("Nothing else goes with the
  vine. Now tap what to use it on.").
- **A "?" explainer** in three steps, shown once by itself on first open.
- Picks still clear only when something is made (4d).

- [x] Clickable prototype, checked on a phone-sized screen.
- [x] The player and a first-time player try the prototype. ⏸ Both liked
      it as it stands. One fix from it: the prototype had twigs and limb the
      wrong way round (you use the twigs *on* the glow); First Night was
      already right.

#### Building 4f

The prototype is the spec: match its layout, wording and behaviour, in the
real client's styles and with real engine data. Open it in a browser beside
the work. Only the presentation changes; no engine rule, action or wire
field changes, so no golden or wire fixture should move (if one does,
stop and find out why). Three commits, one Sonnet implementer at a time,
each reviewed by Opus before the gate.

**4f-1. The "only targets left" rule, both copies.** The automatic switch
needs one new question answered from the bench's groups, beside the
highlight rule so the web holds no rule of its own:

- `only_targets_left(bench, using, targets) -> bool` in
  `src/mace/session/highlight.py`, and its twin `onlyTargetsLeft` in
  `web/src/crafting.ts`. True when something is picked to use, nothing is
  picked to work on, no thing outside the Use picks has an `asUsing` group
  in S (what the Use picks all share in `asUsing`), and at least one thing
  has an `asTarget` group in S. False otherwise, including with nothing
  picked. (The prototype's `tap()` has it in two lines.)
- Cases in `web/src/test/highlight.json` (a new `onlyTargetsLeft` list of
  `{using, targets, expect}` beside the existing cases), checked by
  `tests/test_craft_roles.py` and `web/src/crafting.test.ts` as the lit
  cases are. At least: nothing picked (false); the axe alone, if nothing
  else is used with it (true); something with a partner still free (false);
  something already with a target picked (false); a Use pick that shares no
  group with anything (false: there is nothing to switch to).
- Unit tests both sides. The CLI's ordered steps could later skip "anything
  else to use?" on it; not in this step.

**4f-2. The Workbench rebuilt to the prototype.** `web/src/panels/Workbench.tsx`,
its test, and the Workbench block of `web/src/styles.css` (from
`/* ── The Workbench` on). What stays as it is: the Try / Know-how views,
Think, the Know-how cards and Make, `Which` for `craft.choose`, picks kept
in `App` (`BenchPicks`), `tidy`, picks cleared only on `craft.made`, the
interruptions, and the Result block's behaviour. What changes:

- **Layout, top to bottom:** heading row (Workbench, a **?** button, the
  Know-how switch); the things, scrolling (*In your pack*, *Around you*
  headings kept, each a 2-column grid); then a **tray pinned** at the bottom
  of the panel: the latest result, the two boxes, the note line, the
  sentence, then **Try it** and **Clear**. The tray stays in view while the
  list scrolls (the sticky role toggle goes).
- **The two boxes replace the role toggle and the ghosts.** "Use" box, an
  arrow, "On" box, side by side. The box being filled is outlined in its
  colour and its empty text says what to do: "Tap things to use" /
  "Now tap what to use them on" (the second only once Use has a pick,
  otherwise "Tap what to use them on"). A box is a `role="radio"` in a
  `radiogroup` labelled "Fill which box", arrow keys move between them
  (keep the existing keyboard handling). Picks show as chips inside their
  box; tapping a chip takes it out. `Role` and `BenchPicks.role` keep their
  names and meaning.
- **The sentence** under the boxes reads the picks back with names from
  the bench: "Use the pocketknife and the flint on the dry grass." With
  nothing in On: "Use the pocketknife on …"; with nothing in Use but
  something in On: "Use nothing on the dry grass."; with nothing picked:
  "Nothing picked yet." Lower-case names with "the", "a, b and c". It
  replaces `bench-summary`. `aria-live="polite"`.
- **Tiles never change size.** Each thing is a button of fixed height
  (about 3.5rem) with a constant 2px border, the name on up to two lines
  (line-clamped; ×qty and "(worn)" inside that text), and a fixed slot at
  the right edge that shows nothing, ● (in Use, amber fill), ◆ (in On,
  hatched blue), ●◆ (both, when qty allows), or a faint ✦ (hint). Nothing
  else about a tile changes with picks: no bolder text, no USE/ON words,
  no extra marks. "new" becomes a small corner badge positioned absolutely
  so it takes no room. `aria-pressed` and a visually-hidden role and hint
  text stay for screen readers.
- **Colours, one meaning each:** amber `--use` for Use (box outline, chips,
  picked tiles), hatched blue `--on` for On, violet `--try` for Try only,
  a faint green `--hint` tint plus ✦ for hints and nothing else. The
  current light/dark tokens stay; drop any other accent the old marks used.
- **Hints:** lit things (`litForUsing` / `litForTargets` for the box being
  filled, unchanged) get the faint tint and ✦. While any are lit, a key line
  above the list: "✦ might go with the pocketknife" (the Use picks, or the
  On picks when Use is empty).
- **The automatic switch:** after a tap that adds to Use while On is empty,
  if `onlyTargetsLeft` is true, the On box becomes active and the note line
  says "Nothing else goes with the vine. Now tap what to use it on." ("them"
  for several). The note clears on the next tap. Never switch otherwise.
- **The ? explainer:** a sheet (a `dialog` or the app's existing sheet
  pattern) with the prototype's three steps and the ✦ line, and a "Got it"
  button. It opens by itself the first time the Workbench is opened on this
  device: a `mace:bench-help` key in localStorage, read and written inside
  try/catch as `storage.ts` does, so a browser without storage just shows it
  each time. Focus moves into the sheet and back to **?** on close.
- **Tests (`Workbench.test.tsx`, `App.test.tsx`):** tile classes and size
  don't change when picked (check the class list and that no role words
  appear); chips in boxes, and tapping a chip removes it; the sentence
  wording; the box radios switch role; the auto-switch happens with an
  only-target pick and not with a partnered one; the note text; the help
  sheet opens on first visit and not on the second; Try off with nothing
  picked; picks kept after a failure and cleared after `craft.made` (these
  exist; keep them passing).
- **Phone check:** `mace serve packs/` plus the Vite dev server,
  Playwright with `devices['iPhone 13']`, light and dark, First Night from
  the start: knife and flint on the dry grass, twigs on the glow, a long
  name wrapping, the tray with the result in it. Compare with the
  prototype and fix what differs.

**4f-3. Docs.** docs/15's "Decisions made building the web Workbench":
replace the step 4d layout paragraph with 4f's (boxes and sentence, fixed
tiles, colour meanings, hints and the key line, the automatic switch and
why it is rare, the help sheet), and name `only_targets_left` in the
highlighting section. `web/README.md` if it describes the bench. Tick the
boxes below.

- [x] 4f-1 `only_targets_left` / `onlyTargetsLeft`, shared cases.
- [x] 4f-2 Workbench rebuilt to the prototype; phone screenshots checked.
- [x] 4f-3 docs/15 updated.
- [x] A sixth playtest (2026-12-10, build 15a03a6). Findings in 4g.

### 4g. Sixth playtest: room to see the things

The 4f bench went to `main` (15a03a6) for the sixth playtest. First
findings from the owner, on a phone:

1. **The tray crowds out the list.** With a long result in it (a recipe's
   `say` plus a journal line), the tray took most of the screen and only
   a row of things showed. *Decision:* a slim handle at the top of the tray
   shrinks it to the sentence and Try it / Clear, with the result cut to one
   line that reopens it; the boxes hide. The choice is remembered on the
   device (`mace:bench-tray`). A `craft.choose` question always shows in
   full, and the automatic switch to On opens the tray so its note is seen.
   The open tray's result cap drops from 30vh to about 22vh.
2. **The help sheet named the island.** The bench is the same in every
   game, so its words must be too: "The game tells you if you're close."

- [x] Tray handle, shrunk state, remembered; result cap lowered (1).
- [x] Help sheet wording generic (2).
- [x] Any further sixth-playtest findings (none; shipped 1912009, and the owner
      signed the bench off: "this looks awesome").

### Resuming from a fresh session

**Superseded for ordering (2026-12-19):** what to do next is in
[playability.md](playability.md), which puts the playtest fixes for The Lost
Heir and Island Escape first and then the rest of this plan (its part two,
"G"). The notes below on running the gate, shipping and driving First Night
still apply.

Where things stand (2026-12-10): steps 1–3 and 4–4e are done, reviewed,
committed and on `main` (the fifth playtest ran on 4e). The fifth playtest's
findings, the Workbench prototype that answered them, and the owner's approval
of it are in 4f. 4f is built (4f-1 to 4f-3) on the session branch, not yet
on `main`. **Next: the sixth playtest**, shipped to `main` only when the owner
says so. After that, step 5 (the rest of
"what's affecting you") or step 6 (the rest of protection), as the owner
prefers. All of crafting is documented in docs/15 (with a "Decisions made
building step …" block per step) and ADRs 0017–0023.

- Read `CLAUDE.md`, this plan's "How the work is run", ADR-0021 and ADR-0022,
  and docs/15's sections on the Workbench, highlighting and Think.
- The gate is `pre-commit run --all-files` (pre-commit is pip-installable in
  the container; its mypy hook also checks `tests/` and `scripts/`, which a
  plain `mypy src` misses), the full `pytest -q`, `mace validate packs/`,
  `npm --prefix web run check && npm --prefix web test`, and
  `NODE_USE_ENV_PROXY=1 npm --prefix web run assets && NODE_USE_ENV_PROXY=1
  npm --prefix web run check:pyodide`. CI's Lint job runs the same pre-commit.
- The owner plays on their phone through Pages, which deploys `main` and
  bundles `packs/` only. First Night lives in `packs/games/first-night` as
  "The First Night (playtest)" for that reason. To ship a build for a
  playtest: gate, commit, fast-forward `main` to the branch, push, and watch the
  Pages and Checks runs (`gh api repos/lightningWhite/MACE/actions/runs?head_sha=…`).
- Web screenshots for checking a layout on a phone: `mace serve packs/` plus
  the Vite dev server (web/README.md), then Playwright with
  `devices['iPhone 13']`.
- First Night can be driven from a script: `mace.session.Session.begin(
  load_library(Path("packs")), "first-night", seed=…)`, then
  `session.perform(decode({"kind": "craft", "using": [...], "targets":
  [...]}, offered=session.offered))`, with `mace.session.highlight` for what
  lights up. Check a win path, a careless player and a no-fire death over
  several seeds whenever the content changes.

### 5. What's affecting you

docs/15 § What's affecting you.

- [ ] `sheet.influences` and `sheet.protection` in the view-model, and a
      `breakdown` on each stat gauge, for what exists today: equipment (with
      weapon damage, range, moves, armor, worn states), labelled modifiers with
      time left, weather effects, weapon skills.
- [ ] CLI character screen; web `Character` panel (`web/src/panels/Character.tsx`).
- [ ] **Changes the wire:** regenerate `frames.json`, run `check:pyodide`.

### 6. Protection and statuses

docs/15 § Protection, § Statuses; ADR-0020.

- [ ] `game.rules.exposure.hazards` (`say`, `when`, `weight`, `afflicts`),
      defaulting to today's three; derived `hot` and `freezing` tags
      (`climate.hotAbove`); `worn.protects`; fixture and location `shelter`;
      the weighted exposure rule. **All existing golden files unchanged** with
      the defaults.
- [ ] `Status` model and collection; effects `afflict`, `cure`, `identify`;
      condition `hasStatus`; `every` schedules; `unknownAs`; events
      `status.began`, `status.ended`. Statuses and protection appear in the
      sheet from step 5.
- [ ] Update docs/05 § Exposure to match.
- [ ] Resolve per ADR-0020 whether `indoors`/`shelter` should stop `weatherTag`
      from dousing a fire (step 2 leaves it as outdoors-only).
- [ ] Golden replays: sun with a `when`, partial and combined protection, a
      hazard that afflicts.

### 7. Practice

docs/15 § Practice.

> Note for this step: once `needsSkill` lets a recipe be discovered but
> not yet makeable, re-check that no key in `tried` can come to match a recipe
> (docs/15 step 3 relies on a tried attempt matching no recipe, ever).

- [ ] Recipe `skill`, `needsSkill`, `teachesUpTo`; growth on the existing
      `skill_gain` curve (full step on success, half on a right-but-failed
      attempt, none on guesses); quicker and surer with mastery;
      `skill.improved`; condition `skillAtLeast`; effect `adjustSkill`.
      Backgrounds can grant craft skills; validation checks each granted skill
      is trained by something.
- [ ] Craft skills in the sheet.

### 8. Hunger and thirst

docs/05 § Exposure and rest, and docs/13 question 4. Designed, never built.

- [ ] `hunger` and `thirst` pools, enabled by `game.rules.survival`, rising
      with time, costing the vital pool past a threshold, relieved by `use`
      effects. Write any detail docs/05 leaves open into docs/05 first.
- [ ] Golden replay; existing games (which don't enable them) unchanged.

### 9. Gathering

docs/15 § Gathering.

- [ ] `ForageTable` model and collection; `forage` on locations, regions (as a
      fallback) and entities; gathering verbs (`for: gather`); `Gather(verb,
      source?)`; draws, stock and lazy regrowth, scarcity; the `forage` RNG
      stream; `gather.*` events; skill growth.
- [ ] The place view offers the gathering verbs (CLI first).
- [ ] Golden replays: a beach stripped and regrowing, a snare checked at dawn.

### 10. Lots

docs/15 § Engine shape (Lots); ADR-0019.

- [ ] Inventory, containers and merchants as lots, with no grades or spoilage
      yet. A pure refactor: **every golden file must come out unchanged.**
- [ ] **Changes the wire:** regenerate `frames.json`, run `check:pyodide`.

### 11. Quality and wear

docs/15 § Quality, § Good materials, § Wearing out.

- [ ] `item.graded`, `item.quality`, `item.grades` overrides, `game.grades`
      words, the grade roll (on `craft`), materials, the multipliers in combat,
      exposure and prices; general `uses` with `per` and `breaksInto`.
- [ ] Grades and wear in the sheet and the know-how card ("with obsidian:
      likely fine").

### 12. Spoilage

docs/15 § Things that don't keep, § Heat and cold.

- [ ] `item.spoils`, batches and merging, warnings, spoil clocks with rates
      from `hot`, `cold`, `freezing`, container and location `keeps`; events
      `item.spoiling`, `item.spoiled`.

### 13. The web client and the wizard

- [ ] The web Workbench, moved to step 4c's two steps (see 4c): pack and
      around-you lists, use then on with the highlight rule, the `craft.choose`
      question, Think, the know-how cards with part swapping; gathering verbs
      in the place view (gathering keeps its verbs, with `needs` and disabled
      reasons); the help level in settings.
- [ ] Wizard forms for Recipe, Verb, Craft fallback, Forage table and Status; recipes, forage
      and statuses in the dependency chart; the Claude brief; a how-to in
      docs/14 for "make something craftable" that asks for hinting
      descriptions.

### 14. ⏸ The castaway game

- [x] *(Island Escape, `packs/games/island-escape`, is this game.)* Grow the step 4 slice into the full game: wash up, fire, shelter, a
      spear, the python, outlast the hurricane. Tune the first-guess numbers in
      docs/15 (practice, grades, Think cost, spoilage rates) from play, and
      record what changed. Move it to `packs/games/` once it validates. Ask the
      owner to play it.

---

## Decisions to make along the way

Small things docs/15 leaves to implementation. Decide, write the answer into
docs/15, and mention it in the commit:

- The exact CLI layout of the Workbench, and whether "around you" fixtures and
  pack items share one numbered list.
- Whether a recipe's `say` can use the chosen parts' names ("You lash the
  obsidian flake to the stick...").
- How `Make` reports a known recipe whose `when` stopped it, on the card.
