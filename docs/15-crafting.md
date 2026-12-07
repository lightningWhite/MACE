# 15. Crafting — Making Things by Discovery

> **Status:** designed, not built. The decisions and the alternatives that were
> turned down are in [ADR-0017](decisions/0017-crafting-by-discovery.md)
> (discovery and know-how) and [ADR-0018](decisions/0018-practice-and-gathering.md)
> (practice and gathering).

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
3. **Practice.** Every fire you make, you get better at making fires: quicker,
   surer, and able to try harder things.

And the materials come from **gathering**: searching, digging, fishing and
chopping at places whose supplies run low and come back over time.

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
| **Craft skill** | session state | How practised the player is at `firecraft`, `foraging`, ...: makes things quicker and surer, and finds more. |
| **Forage table** | content (`forage/`) | What can be gathered at a place or from a thing, by which verb, and how fast it comes back. |
| **Stock** | session state | How much of each find is left at each place, regrowing over time. |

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
| `skill` | str? | The craft skill practising this recipe trains, and that makes it quicker and surer: `firecraft`, `woodcraft`, `knapping`. See [Practice](#practice-getting-better-at-it). |
| `needsSkill` | int? | 0–100. Below this, the recipe can be discovered but not yet made. Default 0. |
| `teachesUpTo` | int? | 0–100. Making it trains `skill` no further than this. Default 100. Keeps a trivial recipe from being ground to mastery. |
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
| `for` | `craft`\|`gather`\|`both`? | Whether the verb shows on the Workbench, as a way of gathering (see [Gathering](#gathering)), or both. Default `craft`. |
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
them on the Workbench, with the same `when`, `chance` and `failsWhen`.

### Which parts Make uses

A recipe that asks for "a sharp stone" by tag can often be filled more than one
way. Say the player carries a dozen flint shards and one obsidian blade they
traded for, both tagged `sharp-stone`. One tap of Make has to pick, and it must
not quietly spend the obsidian on a crude spear.

The card shows what it will use, and the player can change it:

```
Crude Spear                                    [Make]
  straight stick · flint shard ⇄ · vine
  ✓ all here — takes 2 hours
```

Tapping a part marked ⇄ (there's more than one way to fill it) lists the
alternatives. The choice is remembered for that recipe until the player changes
it or runs out of what they picked. The first choice is whatever they used when
they discovered the recipe. When nothing has been chosen, or the choice has
run out, Make picks in this order:

1. Never something equipped, unless nothing else fills the slot.
2. What the player has the **most** of, so a dozen flint shards go before one
   obsidian blade.
3. Then the lowest `baseValue`.
4. Then the first in the pack.

That choice is a rule, so it is made in the engine. `Make(recipe, using?)` takes
the player's picks, and the know-how card in the view-model says what Make will
use, so a front-end never works it out for itself.

A recipe's `when` is not shown on the card until it has stopped the player
once. The card then says why: "✗ too wet to light out here." Showing it up
front would turn a lesson into a checklist.

---

## Practice: getting better at it

The first fire takes an hour of skinned knuckles and may not catch. The
twentieth takes ten minutes and always does. Practice is what makes know-how
worth more over time, and it gives the player a reason to keep making things
rather than hoarding the one spear.

**Craft skills are ordinary skills.** Actors already have `skills`, 0 to 100,
that grow with use. Combat trains a weapon's skill when it's used well. A
recipe's `skill` names a craft skill the same way: `firecraft`, `woodcraft`,
`knapping`, `weaving`, or `soldering` in another genre. Craft skills aren't
declared anywhere. A skill exists because a recipe or a forage table names it,
and validation checks that a background or entity granting `firecraft` refers
to a skill something in the game actually trains.

**What practice does.** With `mastery` meaning skill / 100:

- **It's quicker.** A recipe takes `ticks × (1 − mastery / 2)`, rounded, never
  less than 1. A master takes half the time.
- **It's surer.** A recipe with `chance` succeeds with
  `chance + (1 − chance) × mastery × 0.8`. A 40% fire-by-friction is about 88% at
  mastery, which is close to certain but never quite.
- **It opens recipes up.** A recipe with `needsSkill` can be *discovered* by a
  novice, because the idea is right. It then shows on the know-how card as
  "✗ needs more practice: firecraft 40 (you: 15)". Knowing how a bow drill works
  and being able to use one are different things, and the player sees how far
  they have to go.
- **It finds more.** Gathering uses skills too (below): a practised forager
  finds more, and finds things a novice walks past.

**How it grows.** Each attempt that matches a recipe trains its skill, using the
same diminishing-returns curve as weapon skill (`skill_gain` in
`mace.engine.combat.resolution`), so the first few makes teach a lot and the
last few points come slowly. A success trains a full step. A failure at the
right recipe trains half a step, because you learn from a fire that didn't
catch. Guesses that match no recipe train nothing, so there's no skill in
trying random things. A recipe stops training once the skill reaches its
`teachesUpTo`: braiding cordage teaches `weaving` up to 30, and the last 70
points come from harder work.

**Showing it.** The engine emits `skill.improved` each time a skill crosses a
multiple of 10. The front-end words the levels: *novice, handy, practised,
skilled, expert, master*, or the game's own words for them. The character sheet
lists craft skills beside weapon skills.

Skills can come from outside practice too: a background ("You grew up on a
fishing boat": `weaving: 30`), or the new `adjustSkill` effect when someone
shows you how.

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
| `skillAtLeast` | `{skill, value, actor?}` | A skill (craft or weapon) is at least this. Gates forage entries, scenes, dialogue: the fisherman only offers the net once you can weave. |

### Effects added

| Effect | Body | Notes |
|---|---|---|
| `learnRecipe` | Ref | The player knows it. Emits `recipe.learned`. |
| `learnVerb` | Ref | Unhides a verb with `known: false`. |
| `place` | `{entity, at?}` | Sets a fixture down. `at` defaults to the player's location. What a recipe's `place` output does, open to scenes too. |
| `removeEntity` | `{entity}` | Gone from wherever it is. |
| `replaceEntity` | `{entity, with}` | Swapped in place, keeping its location. |
| `adjustSkill` | `{skill, delta, actor?}` | Teaching, or a lesson learned the hard way. Clamped to 0–100. |

---

## Gathering

Crafting is half the loop. The other half is finding the straight stick and the
vine, and most castaway play is spent doing that. Gathering is designed so the
two feed each other: what you make lets you gather things you couldn't before,
and what you gather lets you make more.

> You wade the shallows with the spear for an hour. Two fish, and a crab that
> very nearly had your toe. The reef looks like it has plenty more.

### Forage tables

A **forage table** says what can be found at a place, and how. It is built like
an encounter table, but its entries are finds rather than fights. Tables are
their own collection, so a library can ship a `tropical-beach` table that many
games reuse.

```yaml
# packs/games/castaway/forage.yml
- id: beach
  name: "The beach"
  skill: foraging                 # the skill searching here trains and uses
  entries:
    - id: driftwood
      verb: search
      item: driftwood
      qty: {min: 1, max: 3}
      weight: 10
      stock: 12                   # how many the beach holds when full
      regrowTicks: 16             # one comes back every 8 hours (the tide)
    - id: shells
      verb: search
      item: sharp-shell
      weight: 6
      stock: 8
      regrowTicks: 48
    - id: coconut
      verb: search
      item: coconut
      weight: 3
      stock: 4
      regrowTicks: 240
      when: [{skillAtLeast: {skill: foraging, value: 20}}]   # you learn to spot the fallen ones
    - id: clams
      verb: dig
      item: clam
      qty: {min: 1, max: 4}
      weight: 8
      stock: 10
      regrowTicks: 24
      when: [{dayPart: [dawn, dusk]}]                       # low tide
  say:
    nothing: "You turn up nothing worth carrying."
    scarce: "The sand here has been picked over."
    gone: "There's nothing left to find here. Not for a while."
```

```yaml
# locations: attaching it
- id: wreck-beach
  name: "The Beach Where You Woke"
  forage: beach
```

A location's `forage` falls back to its region's, so a whole stretch of jungle
can share one table and a clearing can override it.

### ForageTable fields

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | |
| `extends` | Ref? | The beach on the far side is this beach with a wreck's worth of planks. |
| `skill` | str? | The skill this table's searching trains and uses. Default `foraging`. |
| `entries` | [ForageEntry] | |
| `say` | {nothing?, scarce?, gone?}? | Narration for an empty search, a place running low, and a place stripped bare. Each has a default. |

### ForageEntry

| Field | Type | Notes |
|---|---|---|
| `id` | str | Unique in the table. Stock is tracked by it. |
| `verb` | Ref | How it's gathered: `search`, `dig`, `fish`, `chop`, `climb`. A verb with `for: gather` or `both`. |
| `item` | Ref | What is found. |
| `qty` | int \| {min, max}? | How many one find yields. Default 1. |
| `weight` | number | Relative weight among eligible entries for that verb, as in encounter tables. |
| `when` | [Condition]? | Time of day, season, weather, skill, quest state. |
| `stock` | int? | How many the place holds. Absent means it never runs out (sand, seawater). |
| `regrowTicks` | int? | Ticks for one unit of stock to come back. Absent means it never comes back: the wreck's planks, once taken, are gone. |
| `startStock` | int? | What the place holds at the start, if not full. |

### Gathering verbs

Gathering uses the same verb objects as crafting, marked `for: gather` (or
`both`), with the same `needs` and `cannot`. That's what ties the loop
together:

```yaml
- {id: search, name: "Search", for: gather, ticks: 2}
- {id: dig,    name: "Dig",    for: gather, ticks: 2,
   needs: [{holding: {tag: digging-tool}}], cannot: "Bare hands won't get far in wet sand."}
- {id: fish,   name: "Fish",   for: gather, ticks: 2,
   needs: [{holding: {tag: fishing-gear}}], cannot: "You'd need a spear, or a line."}
- {id: chop,   name: "Chop",   for: gather, ticks: 3,
   needs: [{holding: {tag: axe}}],          cannot: "You'd need something heavy with an edge."}
- {id: check,  name: "Check",  for: gather}                # snares, traps, a rain catcher
```

At a place with a forage table, the player is offered every gathering verb the
table uses. Verbs whose `needs` aren't met are shown greyed with their reason:
standing on the reef, "Fish: you'd need a spear, or a line" is exactly the nudge
a stranded player should get. It tells them what to make next without telling
them how.

### A search, step by step

`Gather(verb)`:

1. The verb's `needs` are checked. If unmet, it's refused with `cannot` and no
   time passes.
2. The verb's `ticks` pass. Time is spent first, so the weather moves and the
   location's encounter table rolls as it does for any time spent there. Digging
   for clams at dusk is exactly when the python hunts. An encounter cuts the
   search short, and it finds nothing.
3. Eligible entries are those for this verb whose `when` holds and that have
   stock left. If none, the place says `gone` (or `nothing`, if nothing here was
   ever findable this way right now).
4. **Draws.** A search makes one draw, plus one more at skill 50 and another at
   skill 90. Each draw first rolls whether anything turns up at all, with a
   chance of `0.6 + 0.35 × mastery`, then picks an entry by weight. One unit of
   stock is spent per find, whatever its `qty`.
5. Found items go into the pack. `gather.found` carries what was found and a
   `scarcity` reading of the place: `plenty`, `some`, `scarce` or `gone`, from
   the remaining stock of the entries that verb can reach. The narration uses
   the table's `say` for `scarce` and `gone`, so the player learns to read when
   to move on.
6. The table's `skill` trains on every search that finds something, on the
   same curve as craft skill.

Every roll is on the `forage` stream.

### Stock and regrowth

Each (source, entry) pair keeps its remaining stock in session state, with the
tick it was last brought up to date. Regrowth is worked out when the place is
next searched or looked at, from the ticks that passed. Nothing is updated
tick by tick for places the player isn't at, which keeps a large map cheap. It
works out the same either way, so determinism isn't affected.

Stock is what makes the map matter. The beach where you woke has driftwood for
the first fire and the second, and by the fourth day you are walking to the
north cove for it, past the mangroves, at dusk, with the clouds building.

### Fixtures that can be gathered from

A forage table can also be attached to an entity, with `forage:` on a fixture.
Then the player gathers from *that thing* rather than from the place:

- **A coconut palm** with a `climb` table.
- **A fallen tree** with a `chop` table, stock 6, no regrowth. Six loads of
  firewood, then it's gone.
- **A snare.** A recipe places it. Its table has `verb: check`, one entry
  (`rabbit`, stock 1, `startStock: 0`, `regrowTicks: 16`). Set it at dusk and
  check it at dawn. This is passive gathering, a trap working while you sleep,
  and it falls out of the same machinery with nothing new.
- **A rain catcher** that fills with `fresh-water` only while
  `{weatherTag: [wet]}`. The hurricane is also the best drinking water you'll
  get.

`Gather(verb, source)` names the fixture. Without `source`, it's the place.

---

## Engine shape

Everything above fits the architecture rules in CLAUDE.md:

- **Actions:** `Craft(things, verb)`, `Make(recipe, using?)`, `Think()`,
  `Gather(verb, source?)`. All recorded in the action log, so a playthrough
  replays byte-for-byte.
- **Events:**

  | Event | Payload |
  |---|---|
  | `craft.made` | `recipe`, `name`, `used` (what was consumed), `made` (what appeared), `firstTime` |
  | `craft.failed` | `verb`, `things`, `lost`, and `recipe` only if it was a known recipe whose moment was wrong |
  | `craft.refused` | `verb`, `reason` (the `cannot` text, or "already tried", or "need more X") |
  | `recipe.learned` | `recipe`, `name` |
  | `craft.thought` | `count` |
  | `gather.found` | `verb`, `source`, `found` (items and quantities), `scarcity` |
  | `gather.empty` | `verb`, `source`, `scarcity` |
  | `gather.refused` | `verb`, `reason` |
  | `skill.improved` | `skill`, `level` (the multiple of 10 just reached) |
  | `say` | The narration, as everywhere else. |

- **Randomness:** two streams. `craft`, only for recipes with `chance`; most
  don't use it, because making something is a skill the player has, not a dice
  roll. And `forage`, for what a search turns up.
- **State:** `known_recipes`, `known_verbs` (only those that started hidden),
  `tried` (a set of `(sorted ids of the things, verb)` that matched no recipe),
  `makeWith` (the player's remembered part choices per recipe), placed fixtures
  with their remaining lifespans, and forage stock per source and entry. Craft
  skills go in the actor's existing `skills`. Content is untouched.
- **View-model:** a `workbench` projection with `pack`, `around`, `verbs` (with
  `enabled` and `reason`), and `knowHow` (each card's parts, readiness, and
  what's missing). The front-end renders it and does no matching of its own.
  Matching is a rule, and rules live in the engine.
- **Turned on per game:** `game.rules.crafting: true`. Off by default, so no
  existing game grows a Workbench it doesn't need, even one that requires a
  library shipping recipes. Gathering needs no switch: it appears wherever the
  game attaches a forage table, and attaching one is always the game's choice.

### Authoring

- The wizard gets **Recipe**, **Verb** and **Forage table** forms. Inputs,
  outputs and finds are pickers over items and tags, so an author never has to
  type an id.
- Recipes and forage tables join the **dependency chart** (docs/09): a recipe
  *requires* its inputs and tools and *provides* its outputs, and a forage entry
  *provides* its item at its place (requiring its verb's tool). That lets the chart warn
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
5. **Practice.** Craft skills, their effect on time and chance, `needsSkill`,
   `teachesUpTo`, `skill.improved`, `skillAtLeast`, `adjustSkill`.
6. **Gathering.** Forage tables, `Gather`, stock and regrowth, gathering verbs,
   forage tables on fixtures (snares).
7. **The web Workbench**, gathering in the place view, and the wizard forms;
   recipes and forage in the dependency chart and the brief.
8. **A castaway game** in `wip/`, small: wash up, make fire, make shelter, make
   a spear, outlast the storm. It is the test that the whole loop is fun.

---

## Still open

- **How hard should a recipe be to guess?** Two inputs and an obvious verb is
  easy; four inputs and an odd verb is a wall. A game probably wants mostly
  two- and three-input recipes. That is guidance for authors (and for the
  brief), not a rule, and needs a real game to tune.
- **Quality.** Should a skilled maker make a *better* spear (more damage, more
  uses), not just make it faster? It's the obvious next thing practice could
  do, but it means items with per-instance properties, which the engine
  doesn't have. Wait for a game that needs it.
- **The practice numbers.** Half the time at mastery, 80% of the chance gap
  closed, a level-up event every 10 points: these are first guesses to tune in
  the castaway game.
- **Spoilage.** Gathered food that rots, wood that gets wet. A `lifespan` on
  carried items would do it, but it's a lot of bookkeeping for the player. Try
  the castaway game without it first.
- **Taking things apart.** *Cut* the spear back into a stick and a stone? It is
  just a recipe with one input and several outputs, so it needs nothing new,
  but it is worth an example in the how-tos.
