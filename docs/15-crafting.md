# 15. Crafting — Making Things by Discovery

> **Status:** designed, not built. The decision and the alternatives that were
> turned down are in [ADR-0017](decisions/0017-crafting-by-discovery.md).

A castaway washes up with a knife and a wet shirt. By the time the hurricane
arrives they need a fire that will stay lit, a shelter that keeps the rain off,
and something sharp enough to face whatever lives in the mangroves. Nobody hands
them a list of what can be built. They have to look at what they're holding and
think: *a straight stick, a sharp stone, a length of vine... lash them?*

That is the feeling this system exists to produce. Crafting in MACE is
**discovery first, convenience second**:

1. **The Workbench.** The player picks some of what they have, and what is
   around them, chooses a verb (*lash*, *strike*, *heat*, ...), and tries it.
   If the game has a recipe for that, something new comes out. If it doesn't,
   time passes and they may get a hint, or lose something they shouldn't have
   wasted.
2. **Know-how.** The first time a recipe works, the player *knows* it. From
   then on it is one tap: "Make a campfire", with its parts gathered
   automatically and anything missing named.

Nothing here is survival-specific. The same machinery covers a smith working a
blade, a chemist mixing a reagent, a hacker splicing a circuit board, or a
wizard brewing a potion. Verbs are content, so each genre brings its own.

---

## The pieces

| Thing | Lives in | What it is |
|---|---|---|
| **Recipe** | content (`recipes/`) | What goes in, what verb is done to it, what comes out, and what can go wrong. |
| **Verb** | content (`verbs/`) | Something the player can do to a selection: `lash`, `strike`, `heat`, `soak`, `whittle`, `solder`. |
| **Near miss** | content (on a recipe) | An authored reaction to an attempt that is *almost* right. Where the hints live, and where materials get wasted. |
| **Know-how** | session state | The set of recipes this player has discovered. Never written back to content. |
| **Tried** | session state | The attempts this player has already made, so the same failure isn't charged for twice. |

---

## Recipes

```yaml
# packs/games/castaway/recipes.yml
- id: crude-spear
  name: "Crude Spear"
  verb: lash
  inputs:
    - {tag: straight-stick, label: "a straight stick"}
    - {tag: sharp-stone,    label: "a sharp stone"}
    - {tag: cordage,        label: "something to bind with"}
  ticks: 4                                  # two hours, at 30 minutes a tick
  output:
    - {item: crude-spear}
  say: >
    You split the end of the stick, seat the stone in it, and bind it tight
    with wet vine that will shrink as it dries. It is ugly. It is sharp.
```

```yaml
- id: campfire
  name: "Campfire"
  verb: strike
  inputs:
    - {tag: tinder,   label: "dry tinder"}
    - {tag: kindling, label: "kindling", qty: 3}
  tools:
    - {item: flint-and-steel}               # selected, but not used up (see Tools)
  when:
    - {any: [{not: {weatherTag: [wet]}}, {nearby: {tag: roof}}]}
  ticks: 1
  output:
    - {place: campfire}                     # a fixture, set down where you stand
  failsWhen:                                # the recipe is right; the moment isn't
    - when: {weatherTag: [wet]}
      lose: [tinder]
      say: "Every spark drowns. The tinder is a sodden clump now."
  nearMisses:
    - missing: [tinder]
      say: "Sparks skitter across the sticks and die. They need something finer to catch."
    - missing: [kindling]
      say: "The tinder flares, curls, and is gone. Nothing bigger was there to take the flame."
      lose: [tinder]
```

### Recipe fields

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | `name` is what the player sees once they know the recipe. |
| `verb` | Ref | The verb that makes it. Exactly one. |
| `inputs` | [Input] | What goes in, and is used up by default. At least one. |
| `tools` | [Input]? | What must be selected but is not used up: the flint-and-steel, the knife, the anvil. |
| `when` | [Condition]? | What must be true of the moment: weather, place, time of day, a stat. Not something the player selects. |
| `ticks` | int? | How long it takes when it works. Default 1. |
| `output` | [Output] | What comes out. At least one. |
| `effects` | [Effect]? | Anything else that happens on success: a quest advances, a stat drops from the effort. |
| `say` | str? | Narrated on success. Defaults to "You make {name}." |
| `chance` | number? | 0–1. Absent means it always works when everything else is right. Rolls on the `craft` stream. |
| `failsWhen` | [Failure]? | The right attempt at the wrong moment, or an unlucky `chance` roll: what is lost and what is said. |
| `nearMisses` | [NearMiss]? | Reactions to attempts that are almost this recipe. |
| `known` | bool? | The player starts knowing it. Default false. For recipes a castaway would already know (tearing a shirt into bandages). |
| `secret` | bool? | Never counted by the hint (below). For easter eggs. Default false. |
| `tags` | [str]? | Free-form, for grouping in the know-how list (`fire`, `shelter`, `weapons`). |

### Input

| Field | Type | Notes |
|---|---|---|
| `item` | Ref? | One particular item or fixture. |
| `tag` | str? | Anything carrying this tag. Exactly one of `item` and `tag`. |
| `qty` | int? | How many. Default 1. |
| `label` | str? | How the know-how card names a tag input: "a sharp stone". Defaults to the tag with hyphens as spaces. |
| `consumed` | bool? | Inputs default to `true`, tools to `false`. A recipe can say otherwise either way: lashing vines to a lean-to uses up the vines *and* the lean-to, which becomes a thatched one. |

**Prefer tags.** An author who writes `{tag: sharp-stone}` once lets a flint
shard, a broken shell, and a chipped obsidian flake all serve, and a library pack
can add more later. `{item: ...}` is for the one-of-a-kind part: *the* ship's
compass, *the* idol.

### Output

| Field | Type | Notes |
|---|---|---|
| `item` | Ref? | Goes into the player's inventory. |
| `place` | Ref? | A fixture set down at the player's location: a fire, a shelter, a snare, a signal pyre. |
| `qty` | int? | Default 1. |

Exactly one of `item` and `place`.

---

## Verbs

A verb is a small content object, not a hard-coded word. That is what lets a
survival game have *lash* and *whittle*, a sci-fi game *solder* and *splice*, and
an alchemy game *distil* and *steep*.

```yaml
# packs/mace.core/verbs.yml — the common ones, available to every game
- {id: combine, name: "Combine", prompt: "Put them together"}
- {id: strike,  name: "Strike",  prompt: "Strike them against each other"}
- id: heat
  name: "Heat"
  prompt: "Hold them over the fire"
  needs: [{nearby: {tag: heat}}]
  cannot: "There's nothing here hot enough."
- {id: cut,     name: "Cut",     prompt: "Cut",     needs: [{holding: {tag: blade}}],
   cannot: "You need something with an edge."}
```

```yaml
# packs/games/castaway/verbs.yml — the game's own
- {id: lash,    name: "Lash",    prompt: "Bind them together"}
- {id: soak,    name: "Soak",    prompt: "Soak them", needs: [{nearby: {tag: water}}],
   cannot: "There's no water here to soak anything in."}
- {id: whittle, name: "Whittle", prompt: "Whittle", needs: [{holding: {tag: blade}}],
   cannot: "You'd need a knife for that."}
```

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | `name` is the button. |
| `prompt` | str? | A longer phrasing for the confirm line: "Bind them together?" |
| `needs` | [Condition]? | When the verb can be tried at all. A verb whose needs aren't met is shown but disabled, with `cannot` as the reason. |
| `cannot` | str? | Why it is disabled. |
| `ticks` | int? | How long a *failed* attempt with this verb costs. Default 1. A successful attempt costs its recipe's `ticks`. |
| `known` | bool? | Default true. A verb with `known: false` is hidden until an effect teaches it (`learnVerb`): the old fisherman shows you how to *smoke* fish. |
| `say` | str? | Generic failure line when no recipe or near miss matches. Default: "Nothing comes of it." Per verb because "You strike them together. Nothing." and "You bind them together. It falls apart." read better than one line for everything. |

A disabled verb's reason is shown to the player. That tells them *heat* exists
and needs a fire, which is fine: a verb is a thing you can do, not a recipe
you've found.

---

## Trying something: the Workbench

The Workbench lists:

- **In your pack:** everything the player carries.
- **Around you:** fixtures at the current location that can take part in
  crafting (anything any recipe names, by id or tag, as an input or tool): the
  lean-to you built, the campfire, the fallen palm, the tide pool.
- **Verbs:** every known verb, the disabled ones greyed with their reason.

The player selects one or more things, chooses a verb, and tries. The engine
then answers in this order:

1. **The verb can't be done here** (`needs` unmet): refused with `cannot`, no
   time passes. This should rarely happen, since the button was disabled.
2. **Already tried:** this exact selection and verb matched no recipe before
   (steps 4 and 5). "You've tried that already." No time passes and nothing is
   lost. Guessing is meant to cost something, but not twice for the same guess.
   Recipes are fixed content, so an attempt that matched none never will.
3. **A recipe matches exactly** (below):
   - its `when` holds and its `chance` (if any) succeeds: it **works**. Inputs
     are used up, outputs appear, `ticks` pass, and the recipe becomes known.
   - otherwise it **fails**: the first matching `failsWhen` decides what is lost
     and said, the verb's `ticks` pass, and the recipe is *not* learned. Nothing
     is recorded as tried, because the same attempt may work when the rain
     stops.
4. **A near miss matches:** its `say`, its `lose`, the verb's `ticks`.
5. **Nothing matches:** the verb's `say`, the verb's `ticks`, nothing lost.

### Matching is exact

The selection matches a recipe when **every selected thing is used by the
recipe and every input and tool of the recipe is selected.** Extra things in
the selection mean no match.

This is the rule that keeps discovery honest. If extras were ignored, a player
could select everything they own and try each verb in turn, and every recipe
would fall out in a handful of taps. Exact matching makes the guess a real
guess: twelve kinds of thing and eight verbs is thousands of combinations, each
one costing time while the storm comes in.

Quantities are **not** part of the guess. The player selects *kinds* of thing
("kindling"), and the recipe takes the `qty` it needs from what they carry.
Having too few is a near miss the engine writes itself, without the author
saying so: "You'll need more kindling than that (3)." Nothing is lost. Counting
sticks is not a puzzle.

When one selected thing could fill two inputs (a stick tagged both
`straight-stick` and `kindling`), the matcher tries the assignments and takes
the first that fills every slot, in the order the inputs are written. It is a
small search over a handful of items, and deterministic.

### Tools

A tool is selected like an input, because choosing the flint-and-steel is part
of working out how to make fire. It is not used up. If the tool item has
`item.uses`, one use is spent on each successful make, and the tool breaks
when they run out: "The striker snaps." (`uses` is a new `ItemProps` field,
the tool counterpart of a weapon's `ammo`.)

### Near misses and waste

A near miss is an attempt the author anticipated: close to a recipe, with a
specific reaction. It is matched the same exact way, against the recipe's
inputs and tools *minus* what the near miss lists as `missing`, plus anything it
lists as `extra`:

```yaml
nearMisses:
  - missing: [tinder]                       # input or tool tags/ids, as written
    say: "Sparks skitter across the sticks and die."
  - extra: [{tag: green-wood}]
    say: "The green wood hisses and smokes and will not burn."
    lose: [tinder]
  - verb: heat                              # the right parts, the wrong verb
    say: "You hold the tinder to... what, exactly? Fire is what you're trying to make."
```

| Field | Type | Notes |
|---|---|---|
| `missing` | [str]? | Inputs or tools of the recipe left out, named by their `tag` or `item`. |
| `extra` | [Input]? | Things selected that the recipe doesn't use. |
| `verb` | Ref? | A different verb than the recipe's. Default the recipe's own. |
| `say` | str | The reaction. This is the hint. Write it so the player learns something. |
| `lose` | [str]? | Which selected inputs are used up, named as in `missing`. Default none. |
| `effects` | [Effect]? | Anything else: a burned hand, a stat drop. |

**Waste is the author's choice, case by case.** The default is that a failed
try costs only time. An author makes it cost materials when that's what would
really happen: tinder struck in the rain is ruined, an unfired clay pot put in
the fire cracks, a bad splice fries the board. Waste that makes sense teaches
the player to think before trying; waste that doesn't is just punishment. The
same goes for `failsWhen`.

A near miss only fires on an attempt that matches no recipe. If two near misses
match, the one written first wins.

---

## Know-how

Once a recipe works, it is known for the rest of the playthrough. It can also
be learned without being discovered: a `learnRecipe` effect (from a castaway's
journal, a fisherman, a salvaged manual), or `known: true` from the start.

The know-how list shows each known recipe as a card:

```
Campfire                                       [Make]
  dry tinder · kindling ×3 · flint-and-steel
  ✓ all here — takes 30 minutes
```

```
Crude Spear                                    [Make]  (disabled)
  a straight stick · a sharp stone · something to bind with
  ✗ missing: something to bind with
```

**Make** gathers the parts and makes it, exactly as if the player had selected
them on the Workbench, with the same `when`, `chance` and `failsWhen`. When
there's a choice of what fills an input (two kinds of sharp stone), it takes the
one with the lowest `baseValue`, then the first in the pack. A later version
might let the player choose; the first should not need to.

A recipe's `when` is not shown on the card until it has stopped the player
once. The card then says why: "✗ too wet to light out here." Showing it up
front would turn a lesson into a checklist.

---

## The hint: "What could I make?"

The Workbench has a **Think** button. It answers one question: **how many
things you haven't discovered yet could you make, right now, with what's in
your pack and around you?**

> You turn over what you have. There are **two** things here you haven't
> thought of yet.

That is the whole hint. It doesn't name anything. It tells the player whether
it's worth thinking harder about what they hold, or whether they should go and
find more. "None" is a hint too: you need to go looking.

- Counted: recipes not yet known, not `secret`, whose verb is known and whose
  inputs and tools are all at hand. `when` and `chance` are ignored, so the
  count doesn't change with the weather.
- **It costs time**, one tick by default (`game.rules.crafting.thinkTicks`),
  because sitting and thinking is time not spent building. Set it to 0 for a
  gentler game.
- The answer is only a number, so it gives away nothing about which recipes a
  game has beyond those the player can already make.

This replaces showing "???" placeholders for undiscovered recipes. Placeholders
tell the player the size of the whole recipe book up front, which makes it a
completion checklist. The count only ever talks about *now*.

Deeper, authored hints can still come from content: a scene where the old
journal describes fire-making, a `learnRecipe` from a stranger. Those belong to
the story, not the Workbench.

---

## What gets made lives in the world

Crafting is only as good as what the things it makes *do*. Most of that the
engine already has: items with `use`, weapons with `moves`, `damage` and `ammo`,
fixtures with scenes. The rest is a few small, general additions:

**Placed fixtures.** A recipe's `place` output adds a fixture instance to the
current location, in session state. It is listed there, can be interacted with,
and can be an input to further recipes, as an ordinary fixture.

**Fixtures that burn down.** A new `lifespan` on any entity: `{ticks, becomes?}`.
When it runs out, the entity is removed, or replaced with `becomes`. A campfire
(`lifespan: {ticks: 72, becomes: embers}`) is a day and a half of fire, then
embers that a recipe can rekindle with fresh kindling and no flint.
`lifespan` can be extended by a recipe: *feed the fire* consumes the campfire and
some wood and places a fresh campfire.

**Weather that matters.** Entities already have `env` responses. Two new effects,
`removeEntity` and `replaceEntity`, let a fixture react to weather: an
unsheltered fire in `wet` weather becomes `doused-fire`.

**Shelter by degree.** Today `location.indoors` is all or nothing. A fixture
can carry `shelter: [windy, cold]`, a list of weather tags it keeps off. While
it stands where the player is, those tags are suppressed for exposure, the way
`indoors` suppresses all of them. A bare lean-to keeps off `windy`. The
thatched lean-to, made by lashing large leaves to it, keeps off `windy` and
`wet`. The fire beside it keeps off `cold`. Each improvement shows directly in
how fast exposure climbs. (This changes the exposure rule in docs/05 and needs
its own golden test.)

**Tags on fixtures.** A campfire is tagged `heat` and `light`, a stream `water`,
a shelter `roof`. Those are what verbs' `needs` and recipes' `when` look for,
through two new conditions:

| Condition | Body | True when |
|---|---|---|
| `nearby` | `{tag}` or `{entity}` | A fixture with that tag (or that fixture) is at the player's location. |
| `holding` | `{tag}` or `{item}` | The player carries one. Like `hasItem`, but by tag. |
| `knowsRecipe` | Ref | The player has learned it. Lets scenes react: the fisherman nods at your fire. |

### Effects added

| Effect | Body | Notes |
|---|---|---|
| `learnRecipe` | Ref | The player knows it. Emits `recipe.learned`. |
| `learnVerb` | Ref | Unhides a verb with `known: false`. |
| `place` | `{entity, at?}` | Sets a fixture down. `at` defaults to the player's location. What a recipe's `place` output does, open to scenes too. |
| `removeEntity` | `{entity}` | Gone from wherever it is. |
| `replaceEntity` | `{entity, with}` | Swapped in place, keeping its location. |

---

## Gathering — the other half

Crafting without gathering is thin. Most castaway play is *finding* the
straight stick and the vine. The shape of it, to be designed properly when
crafting is built:

- A location can carry a `forage` table, built like an encounter table, whose
  entries are items with weights and conditions (`{dayPart: [day]}` for the
  shellfish at low tide, `{season: [autumn]}` for nuts).
- **Search** is an action that costs ticks and draws from it on the `forage`
  RNG stream.
- Each location keeps a forage count in session state that falls with each
  find and recovers over time, so a beach stripped of driftwood is stripped for
  a while, and the player has to range further.

Gathering is a separate step from crafting, and can ship after it. A game can
always put materials in the world by hand: entities at locations, scenes that
give items.

---

## Engine shape

Everything above fits the architecture rules in CLAUDE.md:

- **Actions:** `Craft(things, verb)`, `Make(recipe)`, `Think()`. All
  recorded in the action log, so a playthrough replays byte-for-byte.
- **Events:**

  | Event | Payload |
  |---|---|
  | `craft.made` | `recipe`, `name`, `used` (what was consumed), `made` (what appeared), `firstTime` |
  | `craft.failed` | `verb`, `things`, `lost`, and `recipe` only if it was a known recipe whose moment was wrong |
  | `craft.refused` | `verb`, `reason` (the `cannot` text, or "already tried", or "need more X") |
  | `recipe.learned` | `recipe`, `name` |
  | `craft.thought` | `count` |
  | `say` | The narration, as everywhere else. |

- **Randomness:** only `chance`, on the `craft` stream. Most recipes don't use
  it. Making something is a skill the player has; it isn't a dice roll.
- **State:** `known_recipes`, `known_verbs` (only those that started hidden),
  `tried` (a set of `(sorted ids of the things, verb)` that matched no recipe),
  and placed fixtures
  with their remaining lifespans. Content is untouched.
- **View-model:** a `workbench` projection with `pack`, `around`, `verbs` (with
  `enabled` and `reason`), and `knowHow` (each card's parts, readiness, and
  what's missing). The front-end renders it and does no matching of its own.
  Matching is a rule, and rules live in the engine.
- **Turned on per game:** `game.rules.crafting: true`. Off by default, so no
  existing game grows a Workbench it doesn't need.

### Authoring

- The wizard gets **Recipe** and **Verb** forms. A recipe's inputs and outputs
  are pickers over items and tags, so an author never has to type an id.
- Recipes join the **dependency chart** (docs/09): a recipe *requires* its
  inputs and tools and *provides* its outputs. That lets the chart warn
  "nothing in this game provides anything tagged `cordage`", or "the python
  fight needs a spear, but the spear needs a knife you can't get until after
  the python", before a player finds it out.
- The Claude **brief** carries the recipe set, so "draft the fire-making
  recipes for my castaway game" is a request Claude can fill in, near misses
  included.
- A **playtest helper** in the author's preview: "show me every recipe makeable
  from this inventory", the answer the player has to work out, shown to the
  author so they can check their own puzzle.

---

## Building it, in small steps

1. **Recipes and verbs, items only.** Models and schemas; `Craft` and `Make`;
   exact matching with tags and quantities; know-how; `craft.*` events; the
   default verbs in `mace.core`. A golden replay test. CLI only.
2. **The world.** Fixtures as inputs and outputs; `place`, `lifespan`,
   `removeEntity`, `replaceEntity`; `nearby` and `holding`; tool `uses`.
3. **Failure.** `when`, `failsWhen`, `chance`, near misses, waste, the tried
   set, and Think.
4. **Shelter by degree.** Fixture `shelter` tags in the exposure rule.
5. **The web Workbench** and the wizard forms; recipes in the dependency chart
   and the brief.
6. **Gathering**, designed in detail then.
7. **A castaway game** in `wip/`, small: wash up, make fire, make shelter, make
   a spear, outlast the storm. It is the test that the whole loop is fun.

---

## Still open

- **How hard should a recipe be to guess?** Two inputs and an obvious verb is
  easy; four inputs and an odd verb is a wall. A game probably wants mostly
  two- and three-input recipes. That is guidance for authors (and for the
  brief), not a rule, and needs a real game to tune.
- **Skill.** Entities already have `skills` that grow with use. A recipe's
  `chance` could scale with a skill (`firecraft`), so the first fire is hard
  and the tenth routine. Worth doing if `chance` turns out to be used much;
  not before.
- **Choosing which parts Make uses.** Lowest value first is a guess. If players
  want to protect a particular item (the good knife), the know-how card may
  need a way to pick.
- **Taking things apart.** *Cut* the spear back into a stick and a stone? It is
  just a recipe with one input and several outputs, so it needs nothing new,
  but it is worth an example in the how-tos.
