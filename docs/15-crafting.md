# 15. Crafting — Making Things by Discovery

> **Status:** designed; steps 1 (recipes, items only), 2 (the
> world: fixtures, placing, lifespans, tool uses), 3 (failure, hints and
> fallbacks), the web Workbench, step 4b (feedback from the first playtest)
> and step 4c (use these on those: engine, model, CLI and docs) are built. The
> web Workbench has yet to move to 4c. The
> decisions and the alternatives that were
> turned down are in [ADR-0017](decisions/0017-crafting-by-discovery.md)
> (discovery and know-how) and [ADR-0018](decisions/0018-practice-and-gathering.md)
> (practice and gathering) and [ADR-0019](decisions/0019-lots-grades-and-spoilage.md)
> (quality and spoilage) and [ADR-0020](decisions/0020-exposure-hazards-and-protection.md)
> (exposure hazards and protection) and [ADR-0021](decisions/0021-discovery-by-feedback.md)
> (discovery by feedback, from the first playtest) and
> [ADR-0022](decisions/0022-use-this-on-that.md) (use these on those, which
> replaces the verb parts of ADR-0017).

A castaway washes up with a knife and a wet shirt. By the time the hurricane
arrives they need a fire that will stay lit, a shelter that keeps the rain off,
and something sharp enough to face whatever lives in the mangroves. Nobody hands
them a list of what can be built. They have to look at what they're holding and
think: *a straight stick, a sharp stone, a length of vine... lash them?*

That is the feeling this system exists to produce. Crafting in MACE is
**discovery first, convenience second**:

1. **The Workbench.** The player picks some of what they have, and what is
   around them, to **use**, and some to use them **on**: the knife on the
   husk, the flint on the tinder, the fire on the fish. If the game has a
   recipe for that, something new comes out. If it doesn't, time passes and
   they may get a hint, or lose something they shouldn't have wasted.
2. **Know-how.** The first time a recipe works, the player *knows* it. From
   then on it is one tap: "Make a campfire", with its parts gathered
   automatically and anything missing named.
3. **Practice.** Every fire you make, you get better at making fires: quicker,
   surer, able to try harder things, and making better ones.

And the materials come from **gathering**: searching, digging, fishing and
chopping at places whose supplies run low and come back over time.

Nothing here is survival-specific. The same machinery covers a smith working a
blade, a chemist mixing a reagent, a hacker splicing a circuit board, or a
wizard brewing a potion. Recipes, parts and the words that tell two recipes
apart are content, so each genre brings its own.

---

## The pieces

| Thing | Lives in | What it is |
|---|---|---|
| **Recipe** | content (`recipes/`) | What is used, what it is used on, what comes out, and what can go wrong. |
| **Verb** | content (`verbs/`) | A word for a recipe: `lash`, `strike`, `heat`, `whittle`, `solder`. It labels a choice between two recipes, and hints. It gates nothing. |
| **Near miss** | content (on a recipe) | An authored reaction to an attempt that is *almost* right. Where the hints live, and where materials get wasted. |
| **Craft fallback** | content (`craftFallbacks/`) | What a whole family of wrong guesses turns into, by what they are made of and which role each plays: a fire on food, food in a fire. |
| **Know-how** | session state | The set of recipes this player has discovered. Never written back to content. |
| **Tried** | session state | The attempts this player has already made (what was used, and what it was used on), so the same failure isn't charged for twice. |
| **Craft skill** | session state | How practised the player is at `firecraft`, `foraging`, ...: makes things quicker and surer, and finds more. |
| **Forage table** | content (`forage/`) | What can be gathered at a place or from a thing, by which verb, and how fast it comes back. |
| **Stock** | session state | How much of each find is left at each place, regrowing over time. |
| **Grade** | session state | How well a particular thing was made: `poor`, `standard`, `fine`, `superb`. |
| **Batch** | session state | Perishables gathered together, which go off together. |

---

## Recipes

A recipe has two sides, and the player's attempt does too: **use these on
those**. `using` is what the player works with (the knife, the flint, the
fire), and is not used up unless a part says so. `targets` is what they work on (the
husk, the tinder, the fish), and is used up unless a part says not. The
distinction is part of the guess: a fish used on a fire is not a fire used on a
fish ([ADR-0022](decisions/0022-use-this-on-that.md)).

```yaml
# packs/games/castaway/recipes.yml
- id: crude-spear
  name: "Crude Spear"
  verb: lash                                 # optional: a word, not a gate
  using:
    - {tag: sharp-stone, label: "a sharp stone", consumed: true}
  targets:
    - {tag: straight-stick, label: "a straight stick"}
    - {tag: cordage,        label: "something to bind with"}
  minutes: 120
  output:
    - {item: crude-spear}
  say: >
    You split the end of the stick, seat the stone in it, and bind it tight
    with wet vine that will shrink as it dries. It is ugly. It is sharp.
```

The staged fire, the model for a first recipe chain (each stage is a fixture
whose description says what it wants next; see [What the first playtest
taught](#what-the-first-playtest-taught)):

```yaml
- id: glow                                   # strike tinder with the flint
  name: "Smouldering Tinder"
  using:
    - {tag: striker, label: "something to strike a spark"}
  targets:
    - anyOf: [tinder, dry-fibre]             # either will do for one part
      label: "something dry and fine"
  minutes: 10
  output:
    - {place: smouldering-tinder}            # lifespan: 25 minutes
  say: "A spark lands, and the tinder takes it: a red eye in the grass."

- id: small-flame                            # feed the glow
  name: "Small Flame"
  using:                                     # dry twigs, put ON the glow
    - {tag: kindling, qty: 2, label: "a little kindling", consumed: true}
  targets:
    - {item: smouldering-tinder, label: "the glowing tinder"}
  minutes: 10
  output:
    - {place: small-flame}

- id: campfire                               # feed the flame
  name: "Campfire"
  using:                                     # bigger sticks, put ON the flame
    - {tag: kindling, qty: 3, label: "kindling", consumed: true}
  targets:
    - {item: small-flame, label: "the small flame"}
  when:
    - {any: [{not: {weatherTag: [wet]}}, {nearby: {tag: roof}}]}
  minutes: 20
  output:
    - {place: campfire}
  failsWhen:                                 # the recipe is right; the moment isn't
    - when: [{weatherTag: [wet]}]
      lose: [kindling]
      say: "Every spark drowns, and the sticks are a sodden clump now."
  nearMisses:
    - missing: [kindling]
      say: "The flame leans toward nothing, and gutters."
    - swapped: true
      say: "You hold the sticks to the flame. It is not the way to feed it."
```

A fire as the thing used, and food as the thing worked on:

```yaml
- id: cook-fish
  name: "Cook the Fish"
  verb: heat
  using:
    - {tag: heat, label: "a fire"}
  targets:
    - {item: raw-fish, label: "something to eat"}
  minutes: 20
  output:
    - {item: cooked-fish}
```

### Recipe fields

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | `name` is what the player sees once they know the recipe. |
| `verb` | Ref? | Optional. A word for the question the engine asks when two recipes fit the same attempt, and a phrase for Think's hint. It gates nothing and costs nothing. See [Verbs](#verbs). |
| `using` | [Part]? | What the player works with. Not used up unless a part says `consumed: true`. |
| `targets` | [Part]? | What they work on. Used up unless a part says `consumed: false`. At least one part in `using` and `targets` together. |
| `when` | [Condition]? | What must be true of the moment: weather, place, time of day, a stat, a fire `nearby`. Not something the player selects. |
| `minutes` | int? | How long it takes when it works. Default 30. See [Time](#time-in-minutes). |
| `hint` | str? | What guided help says to do with the part it names: "You could bind something with it." Defaults to the verb's `prompt`, and without a verb to a generic "You could use the {part} on something." |
| `output` | [Output] | What comes out. At least one. |
| `effects` | [Effect]? | Anything else that happens on success: a quest advances, a stat drops from the effort. |
| `say` | str? | Narrated on success. Defaults to "You make {name}." |
| `chance` | number? | 0 to 1. Absent means it always works when everything else is right. Rolls on the `craft` stream, and only when present. |
| `cannot` | str? | Why `when` does not hold, shown on the know-how card once it has stopped the player. |
| `failsWhen` | [Failure]? | The right attempt at the wrong moment, or an unlucky `chance` roll: what is lost and what is said. A Failure is `{when?, lose?, say, effects?}`; with a `when` it answers the moment, without one it answers a lost roll. |
| `nearMisses` | [NearMiss]? | Reactions to attempts that are almost this recipe. |
| `skill` | str? | The craft skill practising this recipe trains, and that makes it quicker and surer: `firecraft`, `woodcraft`, `knapping`. See [Practice](#practice-getting-better-at-it). |
| `needsSkill` | int? | 0 to 100. Below this, the recipe can be discovered but not yet made. Default 0. |
| `teachesUpTo` | int? | 0 to 100. Making it trains `skill` no further than this. Default 100. |
| `known` | bool? | The player starts knowing it. Default false. |
| `secret` | bool? | Never counted by the hint, and never a group on the bench. For easter eggs. Default false. |
| `tags` | [str]? | Free-form, for grouping in the know-how list (`fire`, `shelter`, `weapons`). |

`inputs` and `tools`, the old fields, are gone. A recipe that still has them
fails validation with "extra inputs are not permitted".

### Part

| Field | Type | Notes |
|---|---|---|
| `item` | Ref? | One particular item or fixture. |
| `tag` | str? | Anything carrying this tag. |
| `anyOf` | [{item} or {tag}]? | Alternatives: any one of these will do. A bare name is a tag: `anyOf: [tinder, dry-fibre]`. Exactly one of `item`, `tag` and `anyOf`. |
| `qty` | int? | How many. Default 1. |
| `label` | str? | How the know-how card and the warmer-or-colder answer name the part: "a sharp stone". Defaults to the tag with hyphens as spaces, or the item's name, or for `anyOf` its options' names joined with "or". |
| `consumed` | bool? | `using` parts default to `false`, `targets` parts to `true`. A recipe can say otherwise either way: the sharp stone set into a spear is `consumed: true`, a twig laid on a fire is not worth keeping and so is `consumed: true`. |

**Prefer tags.** An author who writes `{tag: sharp-stone}` once lets a flint
shard, a broken shell, and a chipped obsidian flake all serve, and a library
pack can add more later. `{item: ...}` is for the one-of-a-kind part: *the*
ship's compass, *the* idol. `anyOf` is for two different kinds that each do for
one part (tinder or dry fibre), where inventing a shared tag would be wrong.
`anyOf` takes a list of one kind of option per part: it does not nest, and a
part with `anyOf` has no `item` or `tag` of its own.

### Output

| Field | Type | Notes |
|---|---|---|
| `item` | Ref? | Goes into the player's inventory. |
| `place` | Ref? | A fixture set down at the player's location: a fire, a shelter, a snare, a signal pyre. |
| `qty` | int? | Default 1. |

Exactly one of `item` and `place`.

---

## Verbs

A verb is now only **words**. It gates nothing, costs nothing and says
nothing: the player never picks one, they use some things on others. A verb is
still a small content object, which is what lets a survival game have *lash*
and *whittle* and an alchemy game *distil* and *steep*, for two jobs:

1. When two recipes fit what the player tried, the engine asks which was meant
   (`craft.choose`) and labels each option with its recipe's verb: its `name`,
   and its `prompt` underneath. Never the recipe's own name, which would give
   away something undiscovered. A recipe with no verb is offered with neither
   (the front-end says something like "Another way").
2. Think's third step says something about the part it named. A recipe's
   `hint` wins, then its verb's `prompt`, then a generic line.

```yaml
# packs/mace.core/verbs.yml — the common ones, available to every game
- {id: combine, name: "Combine", prompt: "Put them together"}
- {id: strike,  name: "Strike",  prompt: "Strike them against each other"}
- {id: heat,    name: "Heat",    prompt: "Hold them over the fire"}
- {id: cut,     name: "Cut",     prompt: "Cut them with a blade"}
```

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | `name` labels one side of a `craft.choose`. |
| `prompt` | str? | A longer phrasing: "Bind them together". Under the name in a `craft.choose`, and Think's hint. |
| `known` | bool? | Default true. A verb with `known: false` is unhidden by an effect (`learnVerb`). Crafting no longer reads it; a gathering verb does (see [Gathering](#gathering)). |
| `for` | `craft`\|`gather`\|`both`? | Default `craft`. Only gathering reads it. |
| `needs`, `cannot`, `minutes` | | For a *gathering* verb: when it can be tried, why not, and what an attempt costs. Crafting ignores them: a recipe's `when` gates a recipe, and `game.rules.crafting.tryMinutes` is what a failed try costs. |

What was on a verb and is not any more: `say` (the line for a guess that
matched nothing: now `game.rules.crafting.nothing`), `fallbacks` (now the
pack's `craftFallbacks`, with roles), and the shadowing of a verb by a nearer
pack's verb of the same id (crafting no longer asks which verb a name means, so
there is nothing to disagree about; `learnVerb` still unhides the verb it names).

> **Superseded in part.** The step 1 to 3 decisions below were written when an
> attempt was a selection plus a verb. Where they speak of verbs gating,
> shadowing or failing an attempt, [step 4c](#decisions-made-building-step-4c)
> and [ADR-0022](decisions/0022-use-this-on-that.md) replace them.

#### Decisions made building step 1

- **Several recipes match the same selection:** the first in content order wins
  (pack order, then file order). Authors who want a specific one to win list it
  first. Quantities come from the recipe, so a selection with extras never
  matches an exact recipe.
- **Too few of something:** when no recipe fits but one would with more of an
  item the player selected, the refusal reads "You'll need more X than that (N)."
  with N the quantity the recipe wants. The refusal costs no time.
- **Default verbs:** `combine`, `strike`, `heat` and `cut` live in
  `packs/mace.core`. `heat` needs `{nearby: {tag: heat}}` and `cut` needs
  `{holding: {tag: blade}}`, each with a `cannot` line. A game's fires and
  edges are tagged `heat` and `blade` to work with them.
- **Verbs with `known: false`** stay hidden until a `learnVerb` effect teaches
  them (step 2). Which have been taught is `known_verbs` in the state.
- **Equipped copies:** `Craft` and `Make` follow the same rule. A part that is
  used up comes from carried copies first, and a worn copy is spent only when
  there are too few carried ones. A worn copy can always serve as a tool, which
  is not used up.
- **Verbs that cannot craft:** `Make` refuses a recipe whose verb is
  `for: gather` or not known, as `Craft` refuses the verb. Validation warns
  about a recipe on a `for: gather` verb, since it can never be made.
- **Work can be interrupted:** crafting time passes through the shared time
  path, so it can bring an encounter or a fight. The CLI Workbench then leaves
  the bench and hands the screen back to the main menu.
- **Minutes:** a make or failed attempt reports minutes, which go through the
  shared time path as whole ticks; the leftover under one tick is kept in the
  game state and carried to the next attempt.
- **Workbench layout in the CLI:** one numbered list. Around-you things come
  after the pack, so the numbers a player has typed don't shift when a fixture
  appears. Verbs are a second numbered list.

#### Decisions made building step 2

- **Fixtures as parts.** The Workbench's `around` is the fixtures at the
  player's location that some recipe names, by id or by tag, in id order. They
  are selected, matched, counted and planned exactly as the pack's things are,
  so a recipe can ask for "embers" or "a roof". A consumed fixture input is
  removed from the location (the lowest instance id first); a tool is not.
  Asking to use a fixture that is not here is refused with "There is no X here."
- **Which copy fills a part nobody has chosen** now has three tiers before the
  rest of Make's rule (most held, lowest value, first by id): **the pack, then
  a fixture around, then something worn.** Using a fixture up is the bigger
  loss, so what is carried goes first; worn gear still goes last of all.
  `Craft` and `Make` use one rule.
- **Placing.** A recipe's `place` output, and the `place` effect, set a
  non-transient fixture instance down in session state. It is offered at the
  location like any entity there: its `scenes` appear in the menu. Only a
  fixture can be placed (a validation error otherwise). `craft.made.made` lists
  a placed one as `{place, qty}` beside the `{item, qty}` rows.
- **Lifespans** count in world ticks, per instance, for every instance
  wherever the player is, from the moment it exists: a fixture an author put in
  `locations[].entities` begins counting at game start. Items in the pack are
  not instances and do not expire (spoilage is step 12). At zero the instance is
  removed or replaced by `becomes`, and a replacement starts its own lifespan
  fresh, uncounted by the tick that made it. The engine emits `entity.expired`
  and says nothing else; the content's `lifespan.say` is narrated only when the
  player is at that location, so flavour stays in content.
- **`removeEntity` / `replaceEntity`** take an instance id or a definition. A
  definition means the instance at the player's location, or else the first
  anywhere by instance id. Nothing there is not an error. `entity` may be
  omitted only inside the entity's own `env` response, where it means "me".
- **`env` response effects** (`effects` on an `EnvResponse`, until now
  unimplemented) are one-shot: they fire when the response's `when` comes to
  hold and not again until it has stopped holding. Responses are checked for
  the player and what stands with them, whenever the world is synced (each
  tick and the end of each action) and at game start. The pass works from a
  snapshot, so an entity that replaces itself is safe, and what replaces it is
  first visited by the next pass. Only events come back from them: time,
  scenes and fights asked for by an `env` effect are ignored.
- **Off-screen `env` effects.** An entity whose `env` has effectful responses
  is also evaluated at its own location while the player is elsewhere, in
  instance-id order, as if the player stood there; its narration is dropped.
  So rain that arrives while you are away douses the unroofed fire silently,
  and the roofed one survives. Instances made during the same pass wait for
  the next. Evaluation is by `weatherTag` at that location; an `indoors: true`
  location does not yet shelter a fire from rain (left for step 6).
- **A recipe-placed fixture does not count its placing tick.** It is marked
  fresh until the end of that sync, so a lifespan of N lasts N full ticks.
- **The player cannot be removed or replaced.** `find` returns direct matches
  only for ids containing `#`; a bare definition id never matches the player.
  The runtime refuses it, and validation reports errors for an omitted
  `entity` outside `env`, for removing or replacing the player, and for
  `place` of a non-fixture, and a warning for runner-request effects (time,
  scenes, fights) inside `env`, which are dropped.
- **Events:** the engine emits `entity.placed` and `entity.removed` (`why`:
  `removed`, `consumed`, `replaced`) as well as `entity.expired`.
- **Refusal wording** is "There is no X here." (not at the location),
  "You can't make anything with the X." (no recipe), and "You aren't carrying
  X." (not in the pack).
- **`uses_left`** is dropped for an item once the player no longer holds it in
  the pack or equipped, so a dropped tool starts fresh.
- **Tool `uses`** (`ItemProps.uses`, an int) is spent once per successful make
  by a non-consumed tool part. The remaining count belongs to the copy in use
  (`uses_left` on the carrier, as `ammo` is kept); when it runs out that copy is
  gone, `item.wornOut {item}` is emitted, and the next copy starts fresh. A
  failed attempt spends none. `per` and `breaksInto` are step 11, and weapons
  and worn gear do not wear yet.
- **`nearby`** looks at the entities at the player's location (any kind, by tag
  or by definition); **`holding`** at the pack and what is equipped.

#### Decisions made building step 3

- **A failure answers either the moment or the dice.** A recipe whose `when`
  does not hold fails for its *moment*, and the first `failsWhen` whose `when`
  holds decides. A recipe whose `when` holds but whose `chance` roll is lost
  fails for *luck*, and the first `failsWhen` with **no** `when` decides. So
  an entry with a `when` never answers a bad roll, and one without never
  answers the weather. When none applies, nothing is lost and the verb's own
  `say` (else "Nothing comes of it.") is said. Either way the verb's `minutes`
  pass, the recipe is not learned, and nothing is recorded as tried. Validation
  warns about an entry that can never apply: a `when` on a recipe with no
  `when`, or no `when` on a recipe with no `chance`.
- **`chance` rolls only when it must.** `rng.stream("craft")` is touched only
  by a recipe that has a `chance`, and only when its `when` holds, so a recipe
  without one consumes nothing and the older craft recordings are unchanged.
  `chance: 0` and `chance: 1` are certain and draw nothing.
- **What `lose` takes.** It names a part of the recipe as the recipe wrote it
  (a `tag`, or an `item`) and loses the full `qty` the recipe asks of that
  part, capped by what the player has. A near miss ignores quantities when it
  matches, so the cap can bite there: three kindling asked, two held, two
  lost. A tool can be lost too (the striker snaps). A near miss's `lose` may
  also name one of its extras (`extraUsing`, `extraTargets`). A name that is not a part (or an extra) is a
  validation error, and so is losing what the same near miss lists `missing`.
  A `lose` in a `failsWhen` or near miss that names a fixture part removes the
  fixture (the lowest instance id first); a fallback never takes one.
- **Near misses** are matched with the same exact rule against the recipe's
  parts minus `missing` plus `extra`, ignoring how many are carried. They are
  tried over recipes in content order, and each recipe's in the order written,
  so the first written wins. (The old near-miss `verb` and `extra` fields are
  gone: see [Changes while building](#decisions-made-building-step-4c); a near
  miss now says `extraUsing`/`extraTargets`/`swapped`, and a bare name in
  either is a tag: `extraTargets: [green-wood]`.)
- **Fallbacks.** `lose: one` takes one of the first selected thing (in id
  order) that matched; `lose: all` takes one of every kind selected, because
  how many is not part of the guess. A fixture around is never lost to a
  fallback. `output` may set a fixture down. A bare name in `ifAll`/`ifAny` is
  a tag and in `output` an item. `craft.failed` carries what was `made`.
  A fixture the player selected counts as one of the selected things, so
  `ifAll: tinder` does not match tinder selected together with the campfire,
  while `ifAny: heat` does.
- **Tried.** Steps 4 to 6 record `(sorted ids of the things, verb)` as tried,
  so the same guess is refused for free, with nothing lost, whatever answered
  it the first time. The "too few" refusal is not recorded: it costs nothing
  and may be fixed by carrying more. Make never consults it.
- **The card's "why".** A recipe may carry `cannot`, the line the know-how card
  shows once the recipe's `when` has stopped the player (`state.stopped`, one
  entry per recipe, added only by a wrong moment, not a lost roll) and does not
  hold now. Without `cannot` the card says "This isn't the moment for it." A
  `failsWhen` `say` is a story beat, not a reason, so it is not reused. Make on
  a known recipe goes down the same failure path as a Craft.
- **Think.** The count is the undiscovered, non-`secret` recipes whose verb is
  known and usable at the Workbench and whose parts are all at hand (pack,
  worn, fixtures around), ignoring `when`, `chance` and the verb's `needs`.
  The second think (guided and open) names the **first part of the first
  recipe** in content order, as the item that would fill it; the third adds the
  recipe's `hint`, else the verb's `prompt` (`craft.thought` says which). The
  recipes are ordered by `needsSkill` then content order; until practice
  arrives every recipe asks for 0. A fourth think says the third again. The
  steps start over when what is at hand changes (the held count of every kind
  in reach, in id order, is compared) or when the player makes or learns
  something. Each think costs `thinkMinutes`, whatever it says, through the
  minutes remainder.
- **The wording is the front-end's.** `craft.thought` is `{count}`, plus
  `part` and `name` from the second think, plus `hint` and `hintFrom` from the
  third. The CLI phrases it; the engine says no prose.
- **Open help's book.** `state.glimpsed` records every recipe the player has
  had everything for while not knowing it, at any help level, so switching to
  `open` shows what was held before. Open help lists those cards marked
  *not yet made* (never a `secret` one, nor one whose verb is not usable), and
  **Make works from them**: that is how it is learned, as in a recipe book.
  Under strict or guided help the same Make is refused as an unknown recipe.
- **Changing level mid-think** does not restart the steps: they depend only on
  what is at hand and on making or learning something, so a strict think
  followed by a switch to guided makes the next think the second.
- **Help level.** `ChangeCraftingHelp(level)` stores the player's choice in
  `state.craft_help`, `None` handing it back to `game.rules.crafting.help`,
  as `ChangeCombatMode` does; the replay of the log carries it. The CLI command
  is `crafting strict|guided|open|default`.
- **Older recordings.** The two earlier craft recordings are unchanged. A
  recorded attempt is now refused if it repeats an unrecognised guess, which
  none of them does; a near miss that is just the recipe (no `missing`, no
  `extra`, its own verb) can never fire, and validation warns; two unit tests that repeated one guess to count minutes
  now use different guesses.

---

## Trying something: the Workbench

The Workbench lists:

- **In your pack:** everything the player carries.
- **Around you:** fixtures at the current location that can take part in
  crafting (anything any recipe or craft fallback names, by id or tag, as a
  part): the lean-to you built, the campfire, the fallen palm, the tide pool.

There is no list of verbs. The player picks in **two roles**:

1. **Use** some of it: none, one, or several things. The knife, the flint, the
   fire.
2. **On** some of it: none, one, or several things. The husk, the tinder, the
   fish.

Either role may be empty but not both. The same thing may be picked in both
roles when there is enough of it (flint struck on flint). As things are
picked the bench lights up what goes with the picks ([below](#which-things-go-together)).
The two *roles* are what the engine knows. The CLI asks for them as two prompts
(`use:` then `on:`); the web has one list and two boxes, **Use** and **On**,
read back as a sentence (see
[the web Workbench decisions](#decisions-made-building-the-web-workbench)).
Tapping into a box rather than a drag: dragging fights scrolling on a phone
and has no equivalent in a terminal.

The engine then answers in this order:

1. **Refused for free:** crafting is off, nothing is picked, something is not
   at hand, or a recipe fits but the player has too few ("You'll need more
   kindling than that (3)."). No time passes and nothing is tried.
2. **Already tried:** this exact guess matched no recipe before. "You've tried
   that already." No time passes and nothing is lost. A guess is the sorted
   things used and the sorted things worked on, so fire on fish and fish on
   fire are two guesses, and the order within a side changes nothing.
3. **A recipe fits** ([Matching](#matching)). If one does, it is the answer. If
   several do, the engine asks which was meant and nothing else happens
   (`craft.choose`, [below](#when-two-recipes-fit)). Then:
   - its `when` holds and its `chance` (if any) succeeds: it **works**. The
     parts marked consumed are used up, outputs appear, its `minutes` pass, and
     the recipe becomes known.
   - otherwise it **fails**: the first matching `failsWhen` decides what is lost
     and said, `tryMinutes` pass, and the recipe is *not* learned. Nothing is
     recorded as tried, because the same attempt may work when the rain stops.
4. **A near miss matches:** its `say`, its `lose`, `tryMinutes`.
5. **A craft fallback matches:** its `say`, its output, its `lose`,
   `tryMinutes`. See [Fallbacks](#fallbacks-the-charred-mess).
6. **Nothing matches:** `game.rules.crafting.nothing`, `tryMinutes`, nothing
   lost. Under `guided` and `open` help the answer also carries a
   [warmer or colder](#warmer-and-colder) hint.

Steps 4 to 6 record the guess as tried.

### When two recipes fit

Two recipes may want the same things (cutting the husk to make shavings, or
to make a tinder bundle). The engine does not choose, and does not guess:

```json
{"kind": "craft.choose", "options": [
  {"index": 0, "verb": "Cut", "prompt": "Cut them with a blade"},
  {"index": 1, "verb": "Combine"}]}
```

Nothing has happened and no time has passed. The options are **every recipe
whose roles fit the selection, in content order, whether or not the player has
enough of the materials**. The list depends only on what was picked and the
content, never on what is carried, so asking does not leak how much of
something the player has. `choice` indexes that full list. Choosing a recipe
the player is short for gets the usual refusal ("You'll need more kindling
than that (3)."), for free and untried.
Each option carries its recipe's verb `name` and `prompt`, when it has them,
and **never the recipe's id or name**: the player has not discovered what they
are. Options whose verb and prompt are the same (or that have neither) also
carry `n`, 1, 2, ... in content order, so a front-end can say "Lash (one way)"
and "Lash (another way)"; validation warns that players cannot tell such
recipes apart and suggests different verbs.
The front-end asks, and sends the same `Craft` again with `choice: 1`. A
`choice` that is not one of the options is refused ("That isn't one of the
choices."), for free, and one that is not a whole number is a rule error. The `choice` is part of the recorded action, so a replay
makes the same choice. The validator does not forbid two recipes with the same
parts; it is how an author lets a verb mean something.

### Warmer and colder

A wrong guess is the commonest thing a player does, and "nothing comes of it"
teaches nothing. Under `guided` and `open` help, step 6 above is answered with
how near the guess was. The engine sends data, a `warmth` on `craft.failed`;
the front-end phrases it.

Only recipes the player has not discovered count, that are not `secret`, in
content order. The first recipe for which one of these holds answers, tried in
this order:

| `warmth.kind` | When | Phrased as |
|---|---|---|
| `closer`, with `part` | The things picked fill some of the recipe's parts, each in its own role, and nothing else: a proper subset. `part` is the **label** of the first part still missing, in card order (what is used first, then what is worked on). | "You're onto something. It still wants something to strike it with." |
| `swapped` | Every thing picked fits a part and every part is filled, but some are in the wrong role: the right things, the wrong way round. | "These belong together, but the other way round." |
| `extra` | Every part is filled in its own role, and something picked fills none besides. | "Something here is getting in the way." |

- It **replaces only step 6**. A recipe that matches, a near miss and a
  fallback all still win, so an author's own answer is never talked over.
- **It never names an item.** A part is named by its `label`, the description
  an author wrote ("something to strike it with"). An item part with no
  authored `label` would be named by the item, so `part` is left out and the
  front-end says "It wants something more." A tag part's label is the tag's
  own words and is sent.
- **A recipe the player already knows is skipped**: being "onto" something you
  can already make is no help.
- It costs `tryMinutes`, loses nothing, and the guess is recorded as tried like
  any other non-recipe answer. `strict` is unchanged.
- There is no `wrong-verb` any more: nobody picks a verb.

### Which things go together

Under `guided` and `open` help the bench lights up what goes with what has been
picked, so a pocketful of things is not a pocketful of equally likely suspects.
This is the one rule in this chapter that a front-end implements itself, so it
is written down exactly, and `mace.session.highlight` is the reference code
the CLI uses and the tests pin. The web client's TypeScript is to mirror it
line for line.

**What the engine sends.** Every thing on the bench (pack and around) carries
two lists of opaque integers, its **groups**:

- `asUsing`: the groups in which it could fill a part that is *used*.
- `asTarget`: the groups in which it could fill a part that is *worked on*.

A group is a recipe that is not `secret` (known ones included, so a thing does
not go dark the moment its recipe is learned), numbered by its position among
those in content order; then each craft fallback that makes something,
numbered on from there. A fallback that only says something is not a group: it
is a reaction to a mistake, not a place to steer. A thing "could fill" a part
when the part's item, tag or any of its `anyOf` options names it. The numbers
mean nothing else and are the same on every replay. The engine never sends a
recipe's id or name, so nothing undiscovered leaks by name. It does reveal
that the things held share a recipe, which is the point of the highlight, so
`strict` sends no groups at all and nothing ever lights.

**Choosing what to use.** Let `U` be the things picked to use so far and `O`
the things picked to work on so far (always empty in the CLI, which asks for
the roles in order). Let `S` be the intersection of the `asUsing` lists of `U`,
when `U` is not empty, further intersected with the intersection of the
`asTarget` lists of `O`, when `O` is not empty.

- With nothing picked in either role, nothing lights.
- Otherwise a thing that is not picked lights when its `asUsing` **or** its
  `asTarget` shares a group with `S`: something to use with the picks in the same
  recipe, or something the picks would be used on. With `O` empty this is
  the original rule exactly. The web, where the player may pick what to work on
  first, passes `O`: picking the husk first lights the knife and the flint.

**Choosing what to work on.** Let `U` be what was picked to use and `O` the
things picked to work on so far. A thing that is not in `O` lights when its
`asTarget` list, narrowed by

- the intersection of the `asUsing` lists of `U`, when `U` is not empty, and
- the intersection of the `asTarget` lists of `O`, when `O` is not empty,

still has a group in it. A narrowing with nothing picked behind it is dropped
(with only `O` picked, the second alone applies), but with nothing picked in
either role nothing lights: skipping the first step lights nothing.

**Only targets left.** One more question is answered from the same groups,
beside the rule above (`only_targets_left` in `mace.session.highlight`, and
`onlyTargetsLeft` in the web client, checked against the same shared cases in
`web/src/test/highlight.json`). It is true when something is picked to use,
nothing is picked to work on, no thing outside the Use picks has an `asUsing`
group in `S` (the intersection of the Use picks' `asUsing` lists), and at
least one thing has an `asTarget` group in `S`; false otherwise, including
with nothing picked. The web bench uses it for its one automatic move to the
On box (step 4f). The target test looks at every thing, a Use pick included:
a thing used and worked on in one recipe really can be the target.

**Marks.** A picked thing is marked picked, which beats lit. The CLI draws `*`
beside what is picked and `+` beside what is lit; the web uses a fill, a
pattern and a mark in a fixed slot (● use, ◆ on, a faint ✦ lit), since colour
alone is not enough (step 4f).

The owner's scenario, with a recipe that uses the knife and the flint on the
husk, and another that uses the axe on a branch: picking the **knife** lights
the **flint** (used with it) and the **husk** (what they are used on), and not
the axe or the branches. Picking the flint as well and then choosing what to work on
lights the husk alone. Picking nothing at all lights nothing, in either role
(skipping the first step used to light both the husk and the branches; it does
not now, because a screen that lights everything says nothing).

This is an aid, not a promise: lit means that some recipe takes these things
together, not that the guess is right (quantities, the moment, and which roles
are still unfilled are not considered).

### Matching

The things picked match a recipe when:

1. **every thing picked to use fills a `using` part, and every thing picked to
   work on fills a `targets` part** (by item, by tag, or by an `anyOf` option), and
2. **every part of the recipe has something picked in its role to fill it.**

A thing that fills no part of the right role means no match. This is the rule
that keeps discovery honest, and it is what stops "pick everything you own and
try them all": a stray thing costs the guess. Roles are part of it: the right
things in the wrong roles are not a match (they are `swapped` warmth).

Two relaxations over the old exact matching, both to stop the game punishing a
correct idea:

- **Several things may stand for one part.** The campfire wants *tinder*, and
  dry grass is tinder too: picking both is not a stray thing, because both fill
  the one part. The same for two sharp stones, and for the options of an
  `anyOf`. The part takes what it needs from the best-ranked of them and
  leaves the others alone.
- **Every recipe that fits is returned**, in content order, and the engine
  asks when there is more than one ([above](#when-two-recipes-fit)).

Quantities are **not** part of the guess. The player picks *kinds* of thing
("kindling"), and the recipe takes the `qty` it needs from what they carry.
Having too few is a refusal the engine writes itself: "You'll need more
kindling than that (3)." Nothing is lost. Counting sticks is not a puzzle.

When one thing could fill two parts (a stick tagged both `straight-stick` and
`kindling`), or two things the same part, the matcher tries the assignments in
a fixed order and takes the first that is held in enough number: parts are
filled in card order (what is used, then what is worked on), each part tries its
candidates best first (the order Make uses, below), and the first part's choice
varies slowest. It is a small search over a handful of items, and
deterministic.

### Using and being used up

A thing used is picked like any other, because choosing the flint is part of
working out how to make fire. It is not used up unless its part says
`consumed: true`. If the item has `item.uses`, one use is spent on each
successful make, and the tool breaks when they run out: "The striker snaps."
`uses` is an `ItemProps` field that also covers weapons and worn gear; see
[Wearing out](#wearing-out). A thing worked on is used up unless its part says
`consumed: false`.

### Near misses and waste

A near miss is an attempt the author anticipated: close to a recipe, with a
specific reaction. It is matched the same way, against the recipe's parts
*minus* what the near miss lists as `missing`, plus anything it lists as
`extraUsing` or `extraTargets` in that role, and with every part's role turned round
first if it is `swapped`:

```yaml
nearMisses:
  - missing: [tinder]                       # parts, by tag or item as written
    say: "Sparks skitter across the sticks and die."
  - extraTargets: [{tag: green-wood}]            # a stray thing worked on
    say: "The green wood hisses and smokes and will not burn."
    lose: [tinder]
  - swapped: true                           # the right things, the wrong way round
    say: "You hold the tinder to... what, exactly? The flint is what strikes."
```

| Field | Type | Notes |
|---|---|---|
| `missing` | [str]? | Parts of the recipe left out, named by their `tag` or `item`, in either list. |
| `extraUsing` | [Part]? | Things used that the recipe doesn't use. A bare name is a tag. |
| `extraTargets` | [Part]? | Things worked on that the recipe doesn't use. |
| `swapped` | bool? | The roles turned round: what the recipe uses was picked to work on, and the other way about. Combines with `missing`. |
| `say` | str | The reaction. This is the hint. Write it so the player learns something. |
| `lose` | [str]? | Which picked things are used up, named as in `missing`. Default none. |
| `effects` | [Effect]? | Anything else: a burned hand, a stat drop. |

`verb` and `extra` are gone: there is no verb to get wrong, and an extra is
said by role. A near miss that lists none of `missing`, the extras and
`swapped` is the recipe itself and never fires; `mace validate` warns.

**Waste is the author's choice, case by case.** The default is that a failed
try costs only time. An author makes it cost materials when that's what would
really happen: tinder struck in the rain is ruined, an unfired clay pot put in
the fire cracks, a bad splice fries the board. Waste that makes sense teaches
the player to think before trying; waste that doesn't is just punishment. The
same goes for `failsWhen`.

A near miss only fires on an attempt that matches no recipe. If two near misses
match, the one written first wins.

### Fallbacks: the charred mess

In Breath of the Wild, cooking the wrong things doesn't do nothing. It makes
"Dubious Food". Finding out what your mistakes turn into is half the fun. A
**craft fallback** catches whole families of wrong guesses by what they are made
of and which role each plays, so the author doesn't have to anticipate each
one. Fallbacks are pack-level, in `craftFallbacks`, beside recipes, because a
mistake no longer belongs to a verb.

Roles are the point. A fire used on a fish chars the fish; a fish used on a
fire is dropped in the coals. Different mistakes, different answers:

```yaml
# craftFallbacks
- id: charred-mess                          # fire on food: the food is spoiled
  name: "Food held in a fire too long"      # a note to the author
  using: {ifAny: heat}                      # a fire among the things used
  targets: {ifAll: food}                         # and everything worked on is food
  output: [charred-mess]
  lose: {targets: all}                           # one of each food is lost
  say: "It smokes, blackens, and fuses into something you would rather not eat."

- id: dropped-in                            # food on fire: the food is gone
  using: {ifAll: food}
  targets: {ifAny: heat}
  lose: {using: all}
  say: "You drop it in the fire. It is gone before you can take it back."

- id: knapped-stone                         # stone on stone
  using: {ifAny: sharp-stone}
  targets: {ifAny: sharp-stone}
  output: [stone-chips]
  lose: {using: one}
  say: "One of them cracks. A few sharp chips skitter into the sand."
```

| Field | Type | Notes |
|---|---|---|
| `id` | str | Unique within the pack. |
| `name` | str? | A note to the author. The player never sees it. |
| `using`, `targets` | RoleMatch? | What the things picked in that role must be like. A role left out is not asked, so anything (or nothing) may be picked there. At least one of the two is written. A bare name is `ifAll` of that tag: `targets: food`. |
| `output` | [Output]? | What it makes. Often nothing, sometimes junk, occasionally useful: stone chips are sharp. A bare name is an item. |
| `lose` | `all`\|`one`\|`none`, or `{using, targets}` | What it uses up from the pack: one of each kind picked, one of the first that matched, or nothing; for both roles, or for each separately. Default `none`. A fixture around is never used up. |
| `say` | str? | What happens. `game.rules.crafting.nothing` when absent. |
| `effects` | [Effect]? | Anything else: a burned hand. |

A RoleMatch is `ifAll: {tag}` or `ifAll: {item}` (something was picked in the
role and every thing picked there fits), or `ifAny` (at least one does).
Exactly one of the two. The role key is `targets` and not `on` because YAML 1.1
(PyYAML, and many editors) reads an unquoted `on:` as the boolean `true`.

Fallbacks are tried in order after recipes and near misses, and the first that
matches wins. They don't make a recipe known, because nothing was discovered.
They're recorded in the tried set like any other non-recipe attempt, so the
same mistake isn't charged twice. A game with no fallbacks loses nothing; it
just answers `nothing` more often. A fallback that makes something is a group
on the bench ([above](#which-things-go-together)), so a stone you can spark
lights up with the stones it sparks against; one that only says something is
not, and never steers the player.

### Time in minutes

A wrong guess should cost a little time, not half an hour. Ticks are 30
minutes by default, too coarse for a quick try. So crafting times (recipes,
failed tries, Think) are written in **minutes**, and the engine keeps a running
remainder. A ten-minute guess spends no tick on its own; the third one in a
row spends one. The remainder is session state, so it replays exactly. Anything
else that spends ticks leaves the remainder alone.

What a failed try costs is `game.rules.crafting.tryMinutes` (default 10),
whatever answered it: a near miss, a fallback, warmth, nothing, or a recipe whose
moment or dice were against it. A success costs its recipe's `minutes`.

The clock still only moves in whole ticks, so the world (weather, encounters,
spoilage) is unchanged. Only crafting and gathering are written in minutes,
because only they are short enough to need it. Lifespans, regrowth and
spoilage stay in ticks.

---

## Know-how

Once a recipe works, it is known for the rest of the playthrough. It can also
be learned without being discovered: a `learnRecipe` effect (from a castaway's
journal, a fisherman, a salvaged manual), or `known: true` from the start.

The know-how list shows each known recipe as a card:

```
Campfire                                       [Make]
  using: something to strike a spark
  on:    dry tinder · kindling ×3
  ✓ all here — takes 30 minutes
```

```
Crude Spear                                    [Make]  (disabled)
  using: a sharp stone
  on:    a straight stick · something to bind with
  ✗ missing: something to bind with
```

**Make** gathers the parts and makes it, exactly as if the player had picked
them on the Workbench, each in its own role, with the same `when`, `chance` and `failsWhen`.

### Which parts Make uses

A recipe that asks for "a sharp stone" by tag can often be filled more than one
way. Say the player carries a dozen flint shards and one obsidian blade they
traded for, both tagged `sharp-stone`. One tap of Make has to pick, and it must
not quietly spend the obsidian on a crude spear.

The card shows what it will use, and the player can change it:

```
Crude Spear                                    [Make]
  using: flint shard ⇄
  on:    straight stick · vine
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

That choice is a rule, so it is made in the engine. (Built in step 1: `Make`'s
`using` is a list of `[part index, item id]` pairs, the index counting the
card's parts from 1, what is used first and then what is worked on; the
remembered choice is kept per recipe in the game state, dropped once the player
no longer holds it.) `Make(recipe, using?)` takes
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

- **It's quicker.** A recipe takes `minutes × (1 − mastery / 2)`, rounded. A master takes half the time.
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

## Quality: better hands make better things

A novice's spear and a master's spear are both spears, but they shouldn't be the
same spear. Practice already makes things quicker and surer. It also makes
them **better**: they hit harder, protect more, and last longer.

### Grades

An item that can vary in quality says so with `graded: true`. Spears, knives,
bows, clothes, shelters and pots are graded. Sticks, vines and clams are not.
Only graded items get a grade. Everything else stays exactly as it is today.

There are four grades:

| Grade | What it means |
|---|---|
| `poor` | Botched, but it works. Weaker, and wears out fast. |
| `standard` | What the item's content describes. Anything not crafted (found, bought, starting gear) is standard unless the content says otherwise. |
| `fine` | Better made than it needed to be. |
| `superb` | A master's work. |

The grade ids are fixed so that rules can rely on them. The *words* are the
game's: `game.grades: {poor: "crude", fine: "well-made", superb: "masterwork"}`.
A sci-fi game might use "jury-rigged" and "mil-spec". The player sees
"Well-made Spear".

### What a grade changes

Each grade multiplies the item's numbers:

| | `poor` | `standard` | `fine` | `superb` |
|---|---|---|---|---|
| `damage` (min and max) | ×0.8 | ×1 | ×1.15 | ×1.3 |
| `armor` | ×0.8 | ×1 | ×1.15 | ×1.3 |
| `uses` and `ammo` | ×0.5 | ×1 | ×1.5 | ×2.5 |
| `baseValue` | ×0.5 | ×1 | ×1.75 | ×3 |
| `protects` and `shelter` | ×0.7 | ×1 | ×1.15 | ×1.3 (never over 1) |

Damage moves least on purpose. Combat in MACE is meant to be about reading the
fight (docs/07), and a masterwork spear mustn't let a player stop reading it.
Lasting longer is where a better grade really shows. Protection scaling down is
the leaky roof: a poorly thatched lean-to lets a third of the rain through.

An item can override any of these for itself:

```yaml
- id: fishing-spear
  kind: item
  name: "Fishing Spear"
  item:
    graded: true
    damage: {min: 3, max: 6, type: pierce}
    uses: {count: 30, breaksInto: straight-stick}
    grades:
      fine:   {uses: 2}           # a well-made one lasts twice as long
      superb: {uses: 4, damage: 1.2}
```

Grades can also change what an item *is* beyond its numbers. A `superb` bow
can grant an extra move by adding `moves` under `grades.superb`. That's for an
author who wants it; nothing does it by default.

### How a grade is decided

When a recipe whose output is graded works, its grade is rolled on the `craft`
stream:

```
quality = mastery − needsSkill / 100 + materials + a random nudge between −0.2 and +0.2

below −0.15   poor
below  0.3    standard
below  0.7    fine
otherwise     superb
```

In practice:

- **A novice** making an easy recipe: standard seven times in eight, otherwise
  poor.
- **At skill 60** on the same recipe: fine three times in four, otherwise
  superb.
- **A master** makes superb easy things every time. A hard recipe
  (`needsSkill: 60`) comes out fine three times in four for them, otherwise
  standard.
- **Working at the edge of your ability** (skill just at `needsSkill`) is like
  being a novice at it: mostly standard, sometimes poor. Fine work comes from
  being well past what a recipe asks.

### Good materials

A spear tipped with obsidian should come out better than one tipped with a
broken shell, even from the same hands. Each item can say how good it is to
work with:

```yaml
- {id: obsidian-flake, kind: item, tags: [sharp-stone], item: {quality: 0.2}}
- {id: flint-shard,    kind: item, tags: [sharp-stone]}                     # 0
- {id: broken-shell,   kind: item, tags: [sharp-stone], item: {quality: -0.1}}
```

`item.quality` runs from −0.3 to +0.3. A graded item used as an input or a tool
counts by its grade instead: poor −0.15, standard 0, fine +0.15, superb +0.3.
A fine knife whittles a better bow.

`materials` is the average over the parts, used and worked on, that have a quality or a
grade. Plain sticks and vines don't dilute the obsidian. The total is kept
between −0.3 and +0.3, so good materials can lift a novice's work by about one
grade but can't make them a master.

This is why the know-how card's part picker (§ Which parts Make uses) matters:
Make reaches for the flint you have a dozen of, and the card shows what a
better choice would likely make: "with obsidian: likely fine".

The grade made is in `craft.made` and in the narration: "It's the best spear
you've made." The thresholds are first guesses to tune in the castaway game.

A recipe can turn grading off for its output (`graded: false` on the output)
when the result shouldn't vary: a signal fire is a signal fire.

### Wearing out

Lasting longer needs things that wear out. `uses` (introduced for tools above)
becomes general:

```yaml
uses: {count: 20, breaksInto: straight-stick}
```

| Item | One use is |
|---|---|
| A tool | One make or one gather that needed it. |
| A weapon | One fight in which it struck at least once. |
| Worn gear (armour, clothes) | One fight in which it was hit. |

`uses: 20` is shorthand for `{count: 20}`. When the count runs out, the item is
gone ("The spear's binding finally gives."), replaced by `breaksInto` if set,
so a broken spear gives you back the stick. A recipe can repair it: *lash* a
worn spear with fresh vine to get a fresh spear.

Wear is kept the way `ammo` is kept today: only the copy in use carries a count,
and every other copy is fresh. Three spears in the pack are three spears; the
one in your hand is at 12 of 20. The character sheet and know-how cards show it.

---

## How much the game helps: strict, guided, open

Discovery is only fun while it feels possible. Minecraft went eight years with
no in-game recipe list, and most players learned recipes from a wiki, so in
2017 it added a recipe book that shows recipes as soon as you pick up an
ingredient. Little Alchemy and Zelda: Breath of the Wild's cooking show the
other side: discovery can carry a whole game when guessing is cheap and the
logic is common sense. A homemade MACE game has no wiki, so the game itself
has to keep players from getting stuck, and different players want different
amounts of help.

So help comes in three levels:

| Level | Think says | Undiscovered recipes |
|---|---|---|
| `strict` | Only how many things you could make right now. | Never shown. |
| `guided` | The count, then, if you think again, a thing that's part of one, then what to do with it. | Never shown. |
| `open` | The same as guided. | A recipe appears on the know-how list, marked *not yet made*, once you have held everything it needs. That's Minecraft's recipe book. |

**The game sets the default, and the player can change it.**
`game.rules.crafting.help` defaults to `guided`. The player changes it in
settings, as they change combat mode (docs/07), and the change is an action
(`ChangeCraftingHelp`) in the log, so a replay knows what help the player had.
An author can make a game strict by default and a player can still choose more
help. That's fine: it's their game to enjoy.

### Think, step by step

The Workbench has a **Think** button.

**First think: the count.** **How many things you haven't discovered yet could
you make, right now, with what's in your pack and around you?**

> You turn over what you have. There are **two** things here you haven't
> thought of yet.

It names nothing. It tells the player whether to think harder about what they
hold, or go and find more. "None" is a hint too: you need to go looking.

- Counted: recipes not yet known, not `secret`, whose parts (used and worked
  on) are all at hand. `when` and `chance` are ignored, so the
  count doesn't change with the weather.
- The answer is only a number, so it gives away nothing about which recipes a
  game has beyond those the player can already make.

**Guided and open only: thinking again names a part.**

> The vine keeps catching your eye.

**And a third time, what to do with it.**

> The vine keeps catching your eye. You could bind something with it.

`craft.thought` carries the part's `role` (`using` or `target`), so the front-end
can say "The knife keeps catching your eye" or "The husk...". The part named is
the first of the chosen recipe's parts, in card order (what is used first),
that the player holds. The hint is the recipe's own `hint`, else its verb's
`prompt` ("Bind them together"), else a generic "You could use the {part} on
something." (`hintFrom` is `recipe`, `verb` or `generic`). The recipe chosen is the undiscovered, makeable one
with the lowest `needsSkill`, then the first in content order, so the help
points at the easiest thing first and is the same on every replay, unless a
quest stage is aiming somewhere (below). The steps
reset when the player makes something or what's at hand changes.

**Think leans toward the story.** A quest stage may list `aims: [campfire]`,
the recipes it is about. Think then prefers the **aim closure** of the current
stages of the active quests: the aimed recipes themselves, and any recipe whose
output (an item or a placed fixture) can fill a part, by item or tag, of a
recipe already in the closure, transitively. Among the undiscovered makeable
recipes it orders by distance to an aim (aims first), then as before.
`craft.thought` may then carry `toward`, the aimed recipe's name, and the
front-end adds "It might be a step toward the campfire." Only aims are ever
named: the story has already told the player about them. With no `aims`
nothing changes, and `strict` still only counts.

**When nothing toward the aim can be made yet,** guided and open Think does
not fall back to unrelated recipes (it would suggest cutting the shirt when the
player needs fire). Instead, on the part-naming step, `craft.thought` carries
`lacking`, found by descending from the aim: start at the first aimed recipe
and look at its parts not at hand. If any of them is something a recipe in the
closure makes (by item or tag; the first such recipe in content order, never
one already visited), take the first such part and go into its recipe. Only
when every missing part is one nothing makes, stop at the first of them, a raw
material to go and find, and send its label (labels only, with the same
no-item-name rule as warmth). Made parts are followed before raw ones so the
answer points at the start of a chain: a player with nothing gets "something
dry and fibrous" for a fire, not the driftwood its last step burns. (Found in
the third playtest build; the first rule took the first missing part, which
stopped at the fuel.) `toward` is the aim's name unless the
recipe reached is the aim itself. The count is unchanged. The front-ends phrase
it: "You'd need dry tinder. It might be a step toward the campfire."

**Each think costs a little time**, ten minutes by default
(`game.rules.crafting.thinkMinutes`), because sitting and thinking is time not
spent building. Set it to 0 for a gentler game.

This replaces showing "???" placeholders for undiscovered recipes. Placeholders
tell the player the size of the whole recipe book up front, which makes it a
completion checklist. Think only ever talks about *now*.

Deeper, authored hints can still come from content: a scene where the old
journal describes fire-making, a `learnRecipe` from a stranger.

### Descriptions are the cheapest hint

An item's description is where most players will look first, and it costs the
author one sentence:

> **Vine.** Tough and stringy. It would hold a knot.
>
> **Flint.** Hard and glassy. It sparks if you strike it against steel.

The how-tos (docs/14) and the Claude brief ask for a description like this on
every item a recipe uses. It works at every help level, and it's also what
makes the world feel real.

---

## What gets made lives in the world

Crafting is only as good as what the things it makes *do*. Most of that the
engine already has: items with `use`, weapons with `moves`, `damage` and `ammo`,
fixtures with scenes. The rest is a few small, general additions:

**Placed fixtures.** A recipe's `place` output adds a fixture instance to the
current location, in session state. It is listed there, can be interacted with,
and can be an input to further recipes, as an ordinary fixture.

**Fixtures that burn down.** A new `lifespan` on any entity: `{ticks, becomes?}`
(or `minutes`, [below](#lifespans-in-minutes)).
When it runs out, the entity is removed, or replaced with `becomes`. A campfire
(`lifespan: {ticks: 72, becomes: embers}`) is a day and a half of fire, then
embers that a recipe can rekindle with fresh kindling and no flint.
`lifespan` can be extended by a recipe: *feed the fire* consumes the campfire and
some wood and places a fresh campfire.

#### Lifespans in minutes

`lifespan` takes `minutes` instead of `ticks` (exactly one of them). The
world's minutes elapsed are `tick × minutes per tick + the crafting
remainder` (the part of a craft's time that has not yet filled a tick), a
single number, so a tick that passes and a remainder it consumes are never
counted twice. An instance with a minute lifespan stores an absolute expiry in
world minutes, set when it is first settled into the world, so the action that
made it does not count against it (as for ticks). It expires at the same
points a tick lifespan does, and also after a crafting action that adds minutes
without a tick: ten minutes of failed guessing really can let the glow go out.
`becomes`, `say` and the `entity.expired` event are as for ticks. A
replacement with a minute lifespan starts from the exact minute the old one
ended (`expires_at = old.expires_at + minutes`), so a chain of stages loses no
minutes; a replacement with a tick lifespan starts fresh, as before.

For both kinds the clock starts only in the sync at the **end** of the action
that made the instance, not at the first per-tick sync inside it, so a craft
of several ticks does not age what it has just made.

**Weather that matters.** Entities already have `env` responses. Two new effects,
`removeEntity` and `replaceEntity`, let a fixture react to weather: an
unsheltered fire in `wet` weather becomes `doused-fire`.

**Shelter by degree.** A fixture can keep some of the weather off: a bare
lean-to keeps off the wind and the sun, the thatched one (lashing large leaves
to it) the rain as well, and the fire beside it the cold. Each improvement
shows directly in how fast exposure climbs. This is part of a wider change to
exposure, with clothing and the sun, in
[Protection](#protection-shelter-clothing-and-the-weather) below.

**Tags on fixtures.** A campfire is tagged `heat` and `light`, a stream `water`,
a shelter `roof`. Those are what recipes' `when`, a part's tag and (for gathering) verbs' `needs` look for,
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
| `place` | `{entity, at?, made?}` | Sets a fixture down. `at` defaults to the player's location. What a recipe's `place` output does, open to scenes too. `made` (default false; always true inside a recipe) says the player made it, so the place view and the map list it. |
| `removeEntity` | `{entity}` | Gone from wherever it is. |
| `replaceEntity` | `{entity, with}` | Swapped in place, keeping its location. |
| `adjustSkill` | `{skill, delta, actor?}` | Teaching, or a lesson learned the hard way. Clamped to 0–100. |

---

## Protection: shelter, clothing and the weather

Your shipwreck clothes are all that stands between you and the sun. They wear
thin, then tear, then go to rags. By the end of the first week you're burning
by midday and losing hitpoints to it, so you weave a leaf hat and lash together
a lean-to in the shade, and that keeps the sun off well enough to work. Being
protected becomes something you make and keep up.

### What exists today, and what's missing

Worn and wielded gear already does a lot (docs/07 § Worn gear): weapon damage,
range, moves and ammo; `armor` summed over everything worn; `worn.modify` stat
modifiers held while an item is equipped; and combat states (`obscured`) while
it's worn.

Exposure was narrower. Before step 4d the engine counted exactly three weather
tags as harmful (`cold`, `wet`, `severe`), a location was either `indoors` or
not, and only endurance reduced the rate. docs/05 said clothing helped, but
nothing in the engine did that. There was no sun, no heat, and no partial
shelter. This section fills that gap; step 4d built the hazards, protection and
the weighted rule, and the rest is listed under the decisions below.

### Hazards are content

The game lists the hazards its exposure rule counts. The default is today's
three:

```yaml
# game.yml
rules:
  exposure:
    hazards:
      cold:   {say: "the cold"}
      windy:  {say: "the wind", weight: 0.5}
      wet:    {say: "the wet"}
      severe: {say: "the storm"}
      sun:    {say: "the sun", when: [{dayPart: [day]}]}
      hot:    {say: "the heat"}
```

| Field | Type | Notes |
|---|---|---|
| `say` | str? | The reason shown when this hazard costs hitpoints: "−3 hitpoints (the sun)". Defaults to the weather's own name ("light rain"), else "the cold". |
| `when` | [Condition]? | When this hazard counts. The sun only burns in daylight. |
| `weight` | number? | How hard it bites compared with the others. Default 1. |
| `afflicts` | Ref? | A status given when exposure crosses the threshold with this hazard as the main cause: `sunburned`. See [Statuses](#statuses-parasites-curses-sunburn). |

A weather condition opts in by its tags: a tropical `clear` is tagged `sun`.
The engine also adds two tags from the day's **temperature**, which every
climate already draws:

- `hot`, when it's at or above the climate's new `hotAbove` (default 30 °C or
  86 °F, in the climate's own unit);
- `freezing`, when it's at or below its `freezingPoint`, which already exists.

So a heatwave is `hot` without anyone authoring a "heatwave" condition, and the
same tags drive spoilage (below).

### Protection

Anything that keeps a hazard off says which, and how much:

```yaml
- id: leaf-hat
  kind: item
  name: "Leaf Hat"
  item:
    equipSlot: head
    graded: true
    worn: {protects: {sun: 0.6}}
    uses: {count: 3, per: day, breaksInto: wilted-leaves}

- id: ship-shirt
  kind: item
  name: "Your Shirt"
  item:
    equipSlot: body
    worn: {protects: {sun: 0.5, cold: 0.3, wet: 0.1}}
    uses: {count: 6, per: day, breaksInto: torn-shirt}   # torn-shirt protects less, then rags

- id: lean-to
  kind: fixture
  name: "Lean-to"
  tags: [roof]
  shelter: {sun: 0.9, windy: 0.8}

- id: palm-grove
  name: "The Palm Grove"
  shelter: {sun: 0.7}          # a location can give partial shelter too
```

**A fire is shelter.** The warmth of a fire needs no rule of its own: it is a
fixture whose `shelter` keeps off the cold, for as long as it stands where the
player is. It goes out (`lifespan`, or the rain in its `env`) and the
protection goes with it.

```yaml
- id: campfire
  kind: fixture
  name: "Campfire"
  tags: [heat, light]
  shelter: {cold: 0.8}         # most of the cold, while you stand by it
  lifespan: {minutes: 90, becomes: embers}
```

| Where | Field | Means |
|---|---|---|
| Worn item | `worn.protects` | Protection while it's equipped. |
| Fixture | `shelter` | Protection while it stands where the player is. |
| Location | `shelter` | Protection anywhere in the place. `indoors: true` stays, and means full shelter from everything. |

Each value is 0 to 1, the share of that hazard kept off. A bare list
(`shelter: [sun, windy]`) means 1 for each. Protection from several sources
combines without ever going over 1: a hat (0.6) and a shirt (0.5) keep off
`1 − 0.4 × 0.5 = 0.8` of the sun. Grades scale protection the way they scale
armor, so a poorly made hat keeps off less, and a poorly thatched roof leaks.

### The exposure rule, generalised

Each tick outdoors, every hazard that's present and whose `when` holds counts
for `weight × (1 − protection)`. Today's rule counts biting tags; it now adds
up these weighted counts instead, with endurance still easing the total.
Past the threshold, exposure costs the vital pool, and the reason given is the
hazard that contributed most: "the sun".

**Recovery is partial too.** Let `c` be the sum of `weight × (1 − protection)`
over the hazards present. Each tick exposure changes by one net amount, clamped
to 0 to 1:

```
exposure += gain − SHELTER_RECOVERY × max(0, 1 − c) × ticks
gain      = EXPOSURE_PER_TICK × intensity × f(c) × relief × ticks
```

At `c = 0` (nothing bites, or you are under a roof) that is plain recovery. At
`c ≥ 1`, as when no protection is authored, the recovery term vanishes and it is
plain gain. In between, the body sheds some of what the weather still adds.
Damage past the threshold is taken from the resulting exposure, scaled by what
still bites: `EXPOSURE_DAMAGE × over × min(1, c) × ticks`, and only while
something bites (`c > 0`). That removes the jump at `c → 0` (a nearly whole
shelter used to sting as hard as none), and a fire under a roof stings less than
the open night. At `c ≥ 1` the factor is exactly `1.0`, and `x × 1.0` is exact in
floating point, so the old arithmetic is reproduced byte for byte.

"Whole `c`" means `c ≥ 1.0` in floating point: at and above it, the recovery
term is exactly `0.0` and the damage factor exactly `1.0`.

*Worked example* (a different fire from the shelter-test recording, which uses
0.8 and a weak "embers" fixture of 0.1 to show the damage side). A fire keeps off 0.85 of the cold, so `c = 0.15`. At full
intensity and no endurance the gain is `0.09 × 0.15 = 0.0135` a tick and the
recovery is `0.12 × 0.85 = 0.102`, a net of about `−0.09`: by the fire you warm
up, from 0.85 down toward nothing in about ten ticks (five
hours), and the damage stops as soon as you drop under the threshold.
Standing still on the same night with nothing keeping the cold off, you gain
`0.09` a tick as before.

With only `cold`, `wet` and `severe` listed and no protection authored, `c ≥ 1`
and this is exactly today's rule, so existing games and their golden files
don't change.

### Clothes that wear out

`uses` gains `per`: what spends one use.

| `per` | One use is | Default for |
|---|---|---|
| `use` | One make or gather that needed it. | Tools |
| `fight` | One fight it struck (weapons) or was hit in (worn gear). | Weapons, armour |
| `day` | One day it was worn for any part of. | Nothing; clothes say so |

A chain of `breaksInto` is how clothes decay: shirt → torn shirt → rags →
nothing, each protecting less. That's ordinary content, and it's what turns
"my clothes are falling apart" into a reason to craft.

---

## What's affecting you

Once a spear can be fine or poor, a shirt can be half worn through, and the sun
can be burning you, the player needs one place that shows all of it and why.
The character sheet gains a section, **What's affecting you**, listing
everything currently changing the character:

```
What's affecting you

  Wielded   Fine Crude Spear             damage 3–7 (×1.15), reach 2
                                         worn: 12 of 30 uses left
  Worn      Leaf Hat                     sun −60%
                                         wilting: 2 days left
  Worn      Torn Shirt                   sun −25%, cold −15%
  Status    Hookworm                     strength −5, hungrier faster
                                         until cured
  Status    Sunburned                    endurance −10, sun +30%
                                         about 2 days left
  Weather   Blazing sun                  speed −5
  Skills    firecraft: practised · knapping: handy · foraging: novice

  Against the weather    sun: 70% kept off   cold: 15%   wet: 0%
```

And each stat on the sheet can be opened to show how it was reached:

```
  Strength 41
    base 50
    Hookworm            −5
    Exhausted           −4
```

### Where it comes from

Almost all of this already exists in the engine and isn't shown yet:

- **Modifiers.** Every stat change is a `Modifier` with a `label` and a
  `source`: `worn:<item>` for gear, `environment` for weather, a scene's
  `applyModifier` with its own label ("Elixir of Haste") and expiry. The stat
  breakdown is a list of them.
- **Equipment.** What's in each slot, its damage, range, moves, armor and worn
  states (docs/07 § Worn gear).
- **Skills.** Weapon skills already grow; craft skills will join them.

New in this design: grade, wear, protection and statuses (below).

### The `influences` projection

The view-model gains `sheet.influences`, one entry per source:

| Field | Notes |
|---|---|
| `kind` | `wielded`, `worn`, `status`, `weather`, `modifier` (a timed effect from a scene or item use), `skill`. |
| `name` | As the player should read it, grade included: "Fine Crude Spear". |
| `effects` | `[{stat, add?, mult?}]`, from its modifiers. |
| `protects` | `{hazard: share}`, negative for a vulnerability. |
| `weapon` | For a wielded weapon: damage range after grade, range, moves. |
| `states` | Combat states it grants. |
| `wear` | `{left, of, per}`, for things that wear out. |
| `lasts` | Ticks left, or absent for "until removed or cured". |

Plus `sheet.protection`, the combined share kept off for each hazard in the
game, and a `breakdown` on each stat's gauge. `protection`, `hazards`,
`shelteredBy` and `exposureTrend` already exist, ahead of the rest of step 5
(see "The exposure line" under step 4d's decisions); `influences` and the
breakdown do not yet. The front-end renders words from
these ("about 2 days left", "practised"). It doesn't work out any numbers
itself.

This is useful before any crafting exists: a ring of shadows and an elixir of
haste would show up today. That's why it is early in the build order.

---

## Statuses: parasites, curses, sunburn

Some things that affect a character aren't items. A hookworm picked up wading
barefoot, a curse from a shrine you shouldn't have touched, sunburn, a
blessing, being well fed. Today an author can approximate these with a
labelled `applyModifier`, but a modifier only changes stats. It can't do
something every day, can't change what protects you, and can't be cured by
kind.

A **status** is a named, lasting thing on a character:

```yaml
# packs/games/castaway/statuses.yml
- id: hookworm
  name: "Hookworm"
  kind: affliction                 # affliction | boon: shown red or green
  tags: [parasite]
  description: "Something you picked up wading barefoot."
  unknownAs: "Something's wrong"   # shown until it's identified
  modify: [{stat: strength, add: -5}]
  every:
    ticks: 48
    effects: [{adjustNeed: {need: hunger, delta: 10, reason: "the worms"}}]

- id: sunburned
  name: "Sunburned"
  kind: affliction
  tags: [burn]
  modify: [{stat: endurance, add: -10}]
  protects: {sun: -0.3}            # burned skin burns faster
  lasts: {ticks: 96}
```

| Field | Type | Notes |
|---|---|---|
| `id`, `name` | | |
| `kind` | `affliction`\|`boon`? | Presentation only. Default `affliction`. |
| `tags` | [str]? | What a cure can target: a remedy that cures anything tagged `parasite`. |
| `description` | str? | Shown on the sheet. |
| `unknownAs` | str? | If set, the sheet shows this instead of the name until an `identify` effect reveals it: the healer tells you it's hookworm. Its effects show; its name doesn't. |
| `modify` | [{stat, add?, mult?}]? | Held while it lasts, as ordinary modifiers sourced `status:<id>`. |
| `protects` | {hazard: share}? | As on worn items, and may be negative. |
| `every` | {ticks, effects}? | Effects that fire on a schedule while it lasts. |
| `lasts` | {ticks}? | How long. Absent means until cured. |
| `stacks` | bool? | Whether a second dose adds or just refreshes. Default false. |

New effects and a condition:

| | Body | Notes |
|---|---|---|
| effect `afflict` | `{status, actor?, ticks?}` | Gives a status (boons too). `ticks` overrides `lasts`. |
| effect `cure` | `{status}` or `{tag}` | Removes it, or every status with the tag. |
| effect `identify` | `{status}` | Reveals an `unknownAs` status's name. |
| condition `hasStatus` | `{status}` or `{tag}` | Scenes, recipes and forage can react to it. |

Hazards can give statuses too: `sun: {say: "the sun", afflicts: sunburned}`
gives sunburn when exposure crosses the threshold with the sun as the main
cause. So sunburn is more than lost hitpoints: it lingers, makes you weaker,
and makes the next day's sun worse, which is exactly when the leaf hat starts
to matter. An aloe poultice (a recipe) whose `use` cures `burn` closes the
loop.

Statuses are general-purpose, not part of crafting: a fantasy game's lycanthropy
or a sci-fi game's radiation sickness is the same thing. They're designed here
because this is where the need came up.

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
- {id: search, name: "Search", for: gather, minutes: 60}
- {id: dig,    name: "Dig",    for: gather, minutes: 60,
   needs: [{holding: {tag: digging-tool}}], cannot: "Bare hands won't get far in wet sand."}
- {id: fish,   name: "Fish",   for: gather, minutes: 60,
   needs: [{holding: {tag: fishing-gear}}], cannot: "You'd need a spear, or a line."}
- {id: chop,   name: "Chop",   for: gather, minutes: 90,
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
2. The verb's `minutes` pass. Time is spent first, so the weather moves and the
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

## Things that don't keep

Clams go off in a day. Fish lasts a little longer smoked, and a lot longer
salted. Sticks keep forever. Spoilage gives food a clock of its own, which adds
pressure to a survival game and gives preserving recipes a reason to exist.

### Spoils

An item that goes off says how fast:

```yaml
- id: clam
  kind: item
  name: "Clam"
  item:
    stackable: true
    spoils: {ticks: 24, becomes: rotten-clam, warn: 6}
    use:
      consumed: true
      effects: [{adjustNeed: {need: hunger, delta: -10, reason: "a clam"}}]
```

| Field | Type | Notes |
|---|---|---|
| `ticks` | int | How long it keeps in mild weather, from the moment it's gathered, made, bought or given. Heat shortens it and cold lengthens it; see [Heat and cold](#heat-and-cold). |
| `becomes` | Ref? | What it turns into. Absent means it's simply gone. |
| `warn` | int? | Ticks before it turns when the player is told it's going off. Default a quarter of `ticks`. |

Items without `spoils` never spoil, which is every item today.

### What the player sees

The pack shows perishables in batches by freshness:

```
Clam ×4          fresh
Clam ×2          going off
Smoked fish ×3
```

When a batch reaches its `warn` point (counted on its spoil clock; see
[Heat and cold](#heat-and-cold)), the engine says so once ("The clams
you dug yesterday are starting to smell."). When it turns, it says so again,
and the batch becomes its `becomes`. Eating, using, crafting and selling always
take the batch closest to turning first, so the player doesn't have to manage
it by hand.

What it turns into can still be useful. A rotten clam is good **bait**: a snare
baited with one, or fishing with it, finds more. That's a recipe or a forage
`when` (`{holding: {item: rotten-clam}}`), not a new rule.

### Preserving

Preserving is just crafting. The output is an item that keeps longer, or never
spoils:

```yaml
- id: smoked-fish
  verb: smoke
  using: [{tag: smoking-rack}]        # something you built, and keep
  targets: [{tag: raw-fish, qty: 3}]
  when: [{nearby: {tag: heat}}]
  minutes: 240
  skill: firecraft
  output: [{item: smoked-fish, qty: 3}]   # smoked-fish: spoils {ticks: 240}
```

A fresh catch, a fire, a rack you had to build, and eight hours of tending it
buys you ten days. Whether that is worth eight hours with the storm coming is
the kind of decision this whole design is for.

### Spoilage is per batch

The time a perishable turns is part of its batch. Things gathered on the same
tick stack together. Things gathered on different ticks are separate batches.
To stop a pack filling with one-clam batches, batches that turn within the same
`warn` window are merged, taking the earlier time. That rounds in the
player's disfavour, which is the safe direction.

### Heat and cold

Fish rots fast in the sun and keeps in a cold cave. Spoilage runs at a rate set
by the same temperature tags that drive exposure:

```yaml
# game.yml — these are the defaults
rules:
  spoilage: {hot: 2, cold: 0.5, freezing: 0}
```

Where several tags apply, the strongest effect wins (`freezing` stops it even
when it's also `cold`). On top of the weather:

- a **container** can slow what's inside it: `container: {keeps: 0.25}` for a
  jar of brine or a cool clay pot;
- a **location** can too: `keeps: 0.5` for a cave or a spring house.

A rate of 2 means a clam that keeps a day in mild weather keeps half a day in
the heat. The player can read it: "Clam ×4, fresh (spoiling fast in this
heat)".

### How it's kept

Every holder of perishables (the player, each container) has a **spoil clock**
that runs at that holder's current rate, one per tick in mild weather, two in
the heat, none when frozen. A batch's turning time is written on that clock,
not the world clock. Everything in one pack ages at the same rate, so batches
keep their order and still merge. Moving a batch into a jar converts its time
left into the jar's clock.

Rates only change with the weather, a move, or a tick, all of which the engine
already handles, so spoil clocks advance with the rest of the world each tick.
There are only a few of them. A container far from the player advances at its
own location's rate. Nothing about it is random.

---

## Engine shape

Everything above fits the architecture rules in CLAUDE.md:

- **Actions:** `Craft(using, targets, choice?)` (the two lists of references, and the
  player's answer to a `craft.choose` when there was one), `Make(recipe,
  using?)`, `Think()`, `Gather(verb, source?)`, `ChangeCraftingHelp(level)`.
  All recorded in the action log, so a playthrough replays byte-for-byte. On
  the wire `Craft` is `{"kind": "craft", "using": [...], "targets": [...],
  "choice": 1}`, with `choice` left out when there is none.
- **Events:**

  | Event | Payload |
  |---|---|
  | `craft.made` | `recipe`, `name`, `used` (what was consumed), `made` (what appeared), `firstTime` |
  | `craft.choose` | `options`: `[{index, verb?, prompt?, n?}]`, one per recipe whose roles fit (short of materials or not), in content order; `n` (1-based) only when options share a verb and prompt; never an id or a name. Nothing else happened. |
  | `craft.failed` | `using`, `targets` (the sorted ids), `lost`, and `recipe` only if it was a recipe that matched (its moment or its dice failed it), and `made` only if a craft fallback made something, and `warmth` (`{kind: closer\|swapped\|extra, part?}`) only for a guess that matched nothing at guided or open help |
  | `craft.refused` | `reason` ("already tried", "need more X", "That isn't one of the choices.", ...), and `recipe` when it was a Make that was refused |
  | `recipe.learned` | `recipe`, `name` |
  | `entity.expired` | `entity`, `definition`, `at`, and `becomes` if it was replaced |
  | `entity.placed` | `entity`, `definition`, `at` |
  | `entity.removed` | `entity`, `definition`, `at`, `why` (`removed`, `consumed` or `replaced`) |
  | `craft.thought` | `count`, and from the second think at guided or open help `part` and `name`, the part's `role`, from the third `hint` and `hintFrom` (`recipe`, `verb` or `generic`); `toward` (a recipe name) when a quest stage aims at what `part` leads toward, and `lacking` (the label of the raw material found by descending from the aim) when aims exist and nothing toward them is makeable yet |
  | `settings.crafting-help-changed` | `level`, or null for the game's own |
  | `gather.found` | `verb`, `source`, `found` (items and quantities), `scarcity` |
  | `gather.empty` | `verb`, `source`, `scarcity` |
  | `gather.refused` | `verb`, `reason` |
  | `skill.improved` | `skill`, `level` (the multiple of 10 just reached) |
  | `item.wornOut` | `item`; `grade` and `becomes` arrive with step 11 |
  | `item.spoiling` | `item`, `qty` |
  | `item.spoiled` | `item`, `qty`, `becomes` |
  | `status.began` | `status`, `name` (or its `unknownAs`), `kind` |
  | `status.ended` | `status`, `why` (`lapsed` or `cured`) |
  | `say` | The narration, as everywhere else. |

- **Randomness:** two streams. `craft`, for recipes with `chance` and for the
  grade of a graded output; a plain recipe for an ungraded thing rolls nothing,
  because making something is a skill the player has, not a dice roll. And `forage`, for what a search turns up.
- **State:** `known_recipes`, `known_verbs` (only those that started hidden),
  `tried` (a set of `(sorted ids used, sorted ids worked on)` that matched no recipe),
  `makeWith` (the player's remembered part choices per recipe), the help level,
  the Think step reached, the minutes remainder, placed fixtures
  with their remaining lifespans (ticks left, or the absolute world minute they
  run out), forage stock per source and entry, the
  inventory's lots, wear on the copy in use (as `ammo` is kept today), and
  each actor's statuses with their expiry, next `every` tick and whether
  they're identified. Craft
  skills go in the actor's existing `skills`. Content is untouched.
- **Lots.** Grades and spoilage both mean that two copies of an item can
  differ, and the engine's inventory is a plain count per item id. Rather than
  give every item its own identity, inventory becomes a list of **lots**: an
  item id, a quantity, and optionally a `grade` and a `spoilsAt` tick. Copies
  that agree on all of these stack, so a pack of sticks is still one line and
  three fine spears are one lot. Items that are neither graded nor perishable
  behave exactly as now. Actions still name items by id, with an optional
  grade, and the engine picks the lot (soonest to spoil first; for inputs, the
  lowest grade first; for equipping, the highest). Containers, merchants and
  the wire use lots too. This changes the wire, so `frames.json` is regenerated
  when it lands.
- **View-model:** a `workbench` projection with `pack`, `around`, and `knowHow`
  (each card's parts, each with its `role`, readiness, and what's missing). It
  has no `verbs`: there is nothing to pick. The front-end renders it and does no matching of its own.
  Matching is a rule, and rules live in the engine.
  `help` is the level in effect and `helpChosen` the player's own choice (null
  when the game's applies), so a settings screen can mark "as the game sets
  it" without working it out. Each pack and around thing carries `asUsing` and
  `asTarget` (opaque group indices, left out at `strict`); the front-end lights up
  what goes with the pick by the rule in
  [Which things go together](#which-things-go-together), and
  `mace.session.highlight` is the reference for it.
- **Turned on per game:** `game.rules.crafting`. Absent or `false` is off, so no
  existing game grows a Workbench it doesn't need, even one that requires a
  library shipping recipes. `true` is on with the defaults (`help: guided`,
  `thinkMinutes: 10`, `tryMinutes: 10`, `nothing: "Nothing comes of it."`). An
  object, `{help: strict|guided|open, thinkMinutes: 15, tryMinutes: 5, nothing:
  "..."}`, is on with those settings, so the switch and the settings are one field.
  When crafting is off, `Craft` and `Make` are refused with a `craft.refused`
  event ("There's nothing to make things with here.") and the view has no
  `workbench`, so the wire of a non-crafting game does not change. Gathering needs no switch: it appears wherever the
  game attaches a forage table, and attaching one is always the game's choice.

### Authoring

- The wizard gets **Recipe**, **Verb**, **Craft fallback** and **Forage table**
  forms. What is used, what it is used on, outputs and finds are pickers over
  items and tags, so an author never has to type an id.
- Recipes and forage tables join the **dependency chart** (docs/09): a recipe
  *requires* its parts (used and worked on) and *provides* its outputs, and a forage entry
  *provides* its item at its place (requiring its verb's tool). That lets the chart warn
  "nothing in this game provides anything tagged `cordage`", or "the python
  fight needs a spear, but the spear needs a knife you can't get until after
  the python", before a player finds it out.
- The Claude **brief** carries the recipe set, so "draft the fire-making
  recipes for my castaway game" is a request Claude can fill in, near misses,
  fallbacks and hinting item descriptions included.
- A **playtest helper** in the author's preview: "show me every recipe makeable
  from this inventory", the answer the player has to work out, shown to the
  author so they can check their own puzzle.

---

## Building it, in small steps

The working plan, with how each step is run, checked and committed, is
[docs/plans/crafting.md](plans/crafting.md).

Each step is a commit or two, with its own tests, and leaves every pack
validating and every existing golden file unchanged unless the step says
otherwise.

1. **Recipes and verbs, items only.** Models and schemas; `Craft` and `Make`;
   exact matching with tags and quantities; know-how; `craft.*` events; the
   default verbs in `mace.core`. A golden replay test. CLI only.
2. **The world.** Fixtures as inputs and outputs; `place`, `lifespan`,
   `removeEntity`, `replaceEntity`; `nearby` and `holding`; tool `uses`.
3. **Failure.** `when`, `failsWhen`, `chance`, near misses, waste, the tried
   set, and Think.
4. **First playtest.** A tiny "first night" slice in `wip/`, played in the
   CLI: wash up, find what's lying about (placed by hand), and get a fire lit
   before dark. Discovery is the riskiest idea here. Either it's fun or it's
   a pixel hunt, and that's worth knowing before building the rest on it.
   The playtest's lessons are [below](#what-the-first-playtest-taught).
   **4b. Feedback from the first playtest:** lifespans in minutes, warmer and
   colder answers, junk and goes-with on the bench, Think that aims at a quest
   stage's recipes, results shown where the player is looking.
   **4c. Use these on those:** the second playtest found verbs forcing the
   player's intent into the author's vocabulary, and exact matching punishing
   two valid alternatives for one part. A craft attempt is `using` and `targets`,
   recipes have roles and `anyOf`, verbs shrink to words, fallbacks are
   pack-level and role-aware, the bench highlights what goes with the pick
   ([ADR-0022](decisions/0022-use-this-on-that.md)).
5. **What's affecting you.** The `influences` projection, stat breakdowns,
   and the sheet in the CLI and web client, for the gear and modifiers that
   exist today. Changes the wire.
6. **Protection and statuses.** Exposure hazards as content, `hot` and
   `freezing` from temperature, `worn.protects`, fixture and location
   `shelter`; statuses with `afflict`, `cure`, `identify`, `hasStatus`, and
   hazards that afflict.
7. **Practice.** Craft skills, their effect on time and chance, `needsSkill`,
   `teachesUpTo`, `skill.improved`, `skillAtLeast`, `adjustSkill`.
8. **Hunger and thirst.** Designed in docs/05 and never built. A castaway game
   is pointless without them, and food is what gathering mostly finds.
9. **Gathering.** Forage tables, `Gather`, stock and regrowth, gathering verbs,
   forage tables on fixtures (snares).
10. **Lots.** Inventory as lots, with no grade or spoilage yet: a refactor
    with the same behaviour. Changes the wire.
11. **Quality and wear.** Grades, `game.grades`, the grade roll, materials,
    general `uses` with `per` and `breaksInto`.
12. **Spoilage.** `spoils`, batches, warnings, spoil clocks and their rates.
13. **The web Workbench** (built in 4c and reshaped in 4d and 4f: two boxes and a sentence, the
    highlight rule, `craft.choose`), gathering in the place view, and the
    wizard forms;
    recipes, forage and statuses in the dependency chart and the brief.
14. **The castaway game**, small: wash up, make fire, make shelter, make a
    spear, outlast the storm. Grown from the step 4 slice, and moved into
    `packs/games/` once it validates.

#### Decisions made building the web Workbench

- **A tab, not a screen.** On the web the Workbench is a `Bench` tab beside Map
  and Pack (a sheet on a phone), present only when the view has a `workbench`.
  Its two halves, trying things and Know-how, are views inside it, not columns (see step 4f below).
- **Disabled is printed.** A verb the engine disables, a card Make cannot do,
  and a `cannot` line are all shown as text under the button; nothing is
  hover-only. The Try button is also off until something is picked, which is
  presentation, not a rule: the engine would refuse an empty `Craft` anyway.
- **Only what was tapped is sent.** Make's `using` carries just the parts the
  player swapped on that card; every other part is the engine's choice. The
  choice lives in the component until Make is pressed and is not remembered
  client-side: the engine remembers it per recipe and sends it back as `using`.
- **The phrasing of Think is the client's**, in `web/src/crafting.ts`, word for
  word the CLI's `thought()`.
- **A nearer verb shadows a further one.** A verb in a pack hides every verb
  with the same *local* id in the packs it requires, transitively, so a game's
  own `strike` replaces `mace.core:strike` on the bench
  (`Library.verb_shadowing`, worked out once per library and game). Naming the
  hidden verb means the one that hides it, everywhere a verb is read from
  content or an action: a `Craft` naming `mace.core:strike`, a library recipe
  whose `verb` (or a near miss's) is `mace.core:strike`, Think's count and
  hint, and `learnVerb` of the hidden verb (which teaches the shadowing one).
  The same selection therefore means the same thing however it is spelled.
  Bare ids already resolved this way.
- **Diamonds.** If two packs that do not require each other both define `x`,
  neither shadows the other and both are listed. If both shadow the same
  `core:x`, the one later in dependency order wins. `mace validate` warns about
  the first case, and about a shadowing verb that is `for: gather` or
  `known: false` while recipes in required packs use the verb it hides, since
  those recipes could then never be tried.
- **Names in the transcript** come from the view, not the events: item events
  carry ids, so the web client keeps every name it has been sent in
  `carried` and the workbench and uses them for pack-change lines. (The CLI
  still prints local ids for those lines, and says `item.wornOut` too.)
- **`helpChosen`** was added to the projection for the settings screen.
- **Interruptions.** Like the CLI's bench, the web one gives way to
  `scene.entered`, `encounter`, `combat.begin` and `game.over`: the sheet comes
  down and the story column shows what is being asked.

**Step 4f: two boxes and a sentence.** The fifth playtest's first-time player
got lost on the step 4d bench (one list, a Use/On toggle, ghosts) and thought
it was broken: the list jumped as picks grew bolder, the colours read as
random, and "Use" and "On" meant nothing on their own. The bench was rebuilt
to a clickable prototype, `docs/prototypes/workbench-4f.html`, which both
players approved; the prototype is the reference for its layout and wording.

- **Layout, top to bottom:** a heading row (Workbench, a **?** button, the
  Know-how switch); the things, scrolling (*In your pack*, *Around you*, each
  a two-column grid), with Think at the end; then a **tray pinned** to the
  bottom of the panel: the latest result (capped in height, scrolling), the
  two boxes, a note line, the sentence, then **Try it** and **Clear**. The
  tray stays in view while the list scrolls. Know-how is a separate view with
  a "Back to the bench" button, as before.
- **Two boxes are the role.** A **Use** box, an arrow, and an **On** box, side
  by side, are a radio group labelled "Fill which box" (arrow keys move
  between them). The box being filled is outlined in its colour and its empty
  text says what to do: "Tap things to use", then "Now tap what to use them
  on" once Use has a pick. Picks show as chips inside their box; tapping a
  chip takes it out. The boxes replace 4d's toggle and 4e's ghosts.
- **The sentence** under the boxes reads the picks back in words: "Use the
  pocketknife and the flint nodule on the dry grass.", "Use the pocketknife on
  …" with nothing in On, "Use nothing on the dry grass." with nothing in Use,
  and "Nothing picked yet." It is a polite live region. It replaces 4d's
  summary line.
- **Tiles never change size.** Every thing is a button of the same height,
  with a constant border, its name on up to two lines (×qty and "(worn)"
  inside that text), and a fixed slot at the right edge: empty, ● (in Use), ◆
  (in On), ●◆ (both, when the quantity allows), or a faint ✦ (a hint). A pick
  changes only the fill and the slot: no bolder text, no role words, no extra
  marks. "new" is a corner badge that takes no room. `aria-pressed` and
  visually-hidden role and hint text carry the state for screen readers.
- **One meaning per colour:** amber (`--use`) for Use, hatched blue (`--on`)
  for On, violet (`--try`) for Try only, and a faint green tint with ✦
  (`--hint`) for hints and nothing else.
- **Hints are quieter than picks, and explained.** Lit things (by the rule in
  "Which things go together", for the box being filled) get the tint and ✦.
  While an unpicked thing is lit, a key line above the list says what it is
  lit for: "✦ might go with the pocketknife" (the Use picks, or the On picks
  when Use is empty).
- **The automatic switch is rare on purpose.** The bench never moves to On by
  itself after a pick, because using several things together is common and a
  switch would suggest nothing else fits. The one exception: after a tap that
  adds to Use, when On is empty, nothing else could be used with the Use picks
  and something could be worked on with them (`only_targets_left`, see "Which
  things go together"), the On box becomes the one being filled and the note
  line says why: "Nothing else goes with the vine. Now tap what to use it
  on." ("them" for several). The note clears on the next tap, box tap, Try or
  Clear.
- **The tray shrinks** (step 4g). A slim handle at its top ("Shrink" /
  "Show all", `aria-expanded`) hides the boxes and the note, keeping the
  sentence and Try it / Clear, with the latest result cut to one line that
  reopens the tray. The choice is kept on the device (`mace:bench-tray`).
  A `craft.choose` question sits outside the part that hides, so it is
  always shown in full, and the automatic switch to On opens the tray for
  that once (without changing the kept choice) so its note is seen. The open
  tray caps the result at about 22% of the screen.
- **The ? explainer** is a sheet with three steps (fill Use, fill On, Try it)
  and the ✦ line, closed with "Got it". It opens by itself the first time the
  Workbench is opened on a device (`mace:bench-help` in local storage; a
  browser without storage shows it each time). Focus moves into it and back
  to **?** on close.
- **Kept from 4d:** a tap marks the thing in the box being filled, again lets
  it go, and moves a single thing from the other box; a thing held in
  quantity can be in both boxes. Picks are cleared, and Use becomes the box
  being filled, only when the answer to a try contained `craft.made`; after a
  failure, a near miss, a fallback, "tried already", a refusal or a
  `craft.choose` question they stay. Picks live in the app, survive switching
  panels, and are un-picked when a thing leaves the bench. Nothing can be
  tapped while the engine is busy. Strict help lights nothing.

#### What the first playtest taught

The owner played `packs/games/first-night` on a phone and found discovery too
hard: "a guess-what-the-teacher-is-thinking game". The decision is
[ADR-0021](decisions/0021-discovery-by-feedback.md): keep discovery and the
hidden recipes, but make the world explain itself. What went wrong, and what
to do about it as an author:

- **Too many parts at once.** The campfire wanted tinder, three kindling, flint
  and a knife in one go. *Prefer chains of two or three part recipes, where
  each stage is a fixture or item whose description says what it wants next.*
  The staged fire is the model: strike tinder with flint for **smouldering
  tinder** ("a red eye in the grass; it wants kindling, and soon"), feed it
  kindling for a **small flame** ("it leans toward anything dry; it wants
  bigger sticks"), feed that for a **campfire**. Every step is a guess a
  player can make from the last description. A stage that must be tended (the
  glow goes out in half an hour) uses a `lifespan` in `minutes`.
- **Near misses should not waste materials**, unless a real-world failure
  would. A try that only lacked the kindling should leave the tinder alone. Use
  `lose` when something truly would be ruined (wet tinder, a snapped line) and
  say why in the `say`.
- **Quantities are taken automatically.** The player selects *kinds* of thing,
  never counts; the recipe takes what it needs. Do not ask the player to
  pick "three of the kindling".
- **Say what a thing wants.** The description of a half-made thing is the
  cheapest hint there is ([above](#descriptions-are-the-cheapest-hint)); the
  engine's warmer-or-colder answer names a missing part by its `label`, so give
  every part a `label` that reads as a clue ("something to strike it with"),
  not as a name.
- **Aim the story.** Put `aims: [campfire]` on the quest stage that is about
  the fire, so Think points at what leads toward it and not at the shirt.
- **Lighting up what goes together** (guided and open) stops the pack from
  being a pile of equally likely suspects. This began as greyed junk and a
  `goesWith` list; step 4c turned it into the groups of [Which things go
  together](#which-things-go-together). Make sure a thing that only a craft
  fallback uses (a beach stone you can spark) has the tag the fallback names,
  and that the fallback makes something, or it will never light.
- **Show the result where the player is looking.** The web bench draws the
  result of a Craft, Make or Think directly under the verbs or the card that
  was tapped, and scrolls it into view, because on a phone the top of the
  panel is off screen.
- **Hitpoints are shown whole, and zero only when it is zero.** The playtester
  was "dead at the bench" for a turn because the sheet rounded 0.4 to 0. The
  engine judges the lose conditions after every action that passes time, the
  bench's included (a test pins this, with and without a whole tick passing);
  the sheet now shows 1 for anything above zero.

#### Decisions made building step 4b

- **Warmth considers recipes the player has not yet discovered** (not the
  spec's wording, which says only "not secret"): hinting toward something
  already known is noise. Within a recipe the order is closer, wrong-verb,
  extra; across recipes it is content order.
- **An unlabelled item part is not named**: its label would be the item's name,
  which warmth must never give away; a tag part's label is the tag's words and
  is sent. A recipe with a verb that names nothing is skipped silently
  (`mace validate` already reports it).
- **A lifespan's clock starts at the end of the action that made it**, for
  ticks and minutes alike (or at once, for what was never new, such as an
  author's placement at game start). An earlier version started it at the first
  per-tick sync, so an action spanning two ticks aged what it had just made.
- **A replacement continues its predecessor's minutes**, as above.
- **Think with aims but nothing makeable toward them names what is lacking**
  (`craft.thought.lacking`) instead of pointing at an unrelated recipe; see
  Think above.
- **`toward` is only sent when the chosen recipe leads toward the aim**, not
  when it is the aim itself.
- **A guess made under `strict` stays tried.** Tried attempts are recorded
  whatever the help level, so switching to `guided` later does not give an
  earlier guess its warmth; it is refused as already tried.
- **The CLI shows junk as `(no use)` and does not use `goesWith`** (see above).
- **Pickups** in the web transcript use the names the engine projected (`+1
  Dry Grass`), as before; the bench marks a thing that has just arrived with a
  small *new*.
- **One existing golden changed on purpose.**
  `tests/golden_craft/discover-and-make-a-spear.json` gained a `warmth` field
  on a wrong guess made at the default `guided` help. `crafting.json`, the web
  client's recording of that pack, was regenerated for `junk` and `goesWith`.
  `tests/golden/` and `frames.json` are untouched.

#### Decisions made building step 4d

Fire and shelter reduce exposure in the engine (a subset of step 6). The model
(`rules.exposure.hazards`, `worn.protects`, fixture and location `shelter`) and
the rule (`mace.engine.protection`, used by `environment._exposure`) are built.

- **The severity factor is `f(c)`.** With `c` the sum of
  `weight × (1 − protection)` over the hazards present, `f(c) = c` up to 1 and
  `1 + 0.5 × (c − 1)` beyond. It is continuous at 1, and for whole counts of
  weight-1 unprotected hazards it is the old `1 + 0.5 × (n − 1)`, so no existing
  golden file moved. `severity = intensity × f(c)`; endurance relief is
  unchanged. When `c` is 0 exposure recovers by `SHELTER_RECOVERY` per tick.
- **The damage reason is the biggest contributor's `say`.** Largest
  `weight × (1 − protection)` wins, ties going to the hazard listed first.
  A hazard with no `say` falls back to what was shown before: the weather's own
  name, then "the cold". That is what keeps existing games' output identical.
- **A fire's warmth is fixture `shelter`.** `campfire: shelter: {cold: 0.8}`,
  not a heat mechanic. Protection is while it stands where the player is.
- **A shelter simply stands where you are.** There is no sub-location to be
  "inside" the lean-to, matching how `nearby: roof` already works.
- **Authored `hazards` replace the defaults.** Writing any list means exactly
  that list; the default is `cold`, `wet` and `severe`, weight 1, no `say`.
  Protection sources combine as `1 − Π(1 − p)` in a fixed order (indoors,
  location, fixtures by instance id, worn gear by item id), so a float product is
  the same everywhere.
- **`protection(context)` keeps a per-source breakdown** (kind, name, id,
  shares) for the step that shows the player what protects them.
- **A span is charged once, with its end-of-span state.** Over a multi-tick
  wait or journey exposure is charged in one go from the state at the end of
  it, so a fire that burns out mid-wait protects for none of it. That matches
  weather being sampled once per span.
- **The exposure line.** Built early, from the protection breakdown, because a
  playtester died of cold and could not tell why. The sheet carries, only when
  `exposure` is in `game.rules.survival` (otherwise all four keys are absent,
  and front-ends show nothing):
  - `protection`: `{hazardTag: share}` for every hazard in
    `rules.exposure.hazards`, in that order, 0 included.
  - `hazards`: the hazards present now, in hazard order:
    `{tag, say, keptOff, biting}`. `say` is the hazard's own `say`, else its
    tag. The weather's name is not used here (unlike the damage reason) because
    with several hazards it would repeat for each; "cold" and "wet" read better
    than "blizzard" twice. Under a roof the list is empty.
  - `shelteredBy`: `{kind, name, protects: {tag: share}}` for each source in
    effect, `kind` one of `indoors`, `location`, `fixture`, `worn`, in the
    engine's fixed combining order.
  - `exposureTrend`: what the next tick will do. `rising` if any hazard bites
    (`weight × (1 − protection)` over 0) and the weather has intensity; this
    includes exposure already at 1.0, where a biting hazard still reads
    "rising" because hitpoints keep falling. A hazard that bites at intensity 0
    adds nothing, so that is `steady`. If none bites, `easing` while exposure is
    above 0, else `steady`. Once the game is over (won or lost) it is `steady`.
    `environment.present_hazards` and `environment.exposure_trend` are the
    functions both `_exposure` and the projection call, so the rule is written
    once; a test checks the trend against a real one-tick Wait.
  - `exposureBand`: an integer 0 to 4, decided in Python by
    `environment.exposure_band` next to `EXPOSURE_THRESHOLD`, so band 3 starts
    exactly where hitpoints start to drain: 0 below 0.15; 1 from 0.15; 2 from
    0.35; 3 past the threshold (0.6); 4 above 0.85.
  - `hazardSay`: `{tag: say}` for every hazard, so a source can be read as
    "Campfire (the cold 80%)".
  - `keptOff`, `protection` and `protects` shares are rounded to 4 places.

  Both front-ends map the band to the same hazard-neutral words and no others:
  1 "feeling it", 2 "badly exposed", 3 "being hurt by it", 4 "in a bad way"
  (0 has none). The phrase is the word plus ", and getting worse" or ", and
  recovering"; at band 0 and rising it reads "not feeling it yet, but it's
  getting worse". The terminal's status line uses the same words.

  ```json
  {"exposure": 0.5, "exposureTrend": "rising",
   "protection": {"cold": 0.9, "wet": 0.5, "severe": 0},
   "exposureBand": 2, "hazardSay": {"cold": "the cold", "wet": "the wet", "severe": "severe"},
   "hazards": [{"tag": "cold", "say": "the cold", "keptOff": 0.9, "biting": true}],
   "shelteredBy": [
     {"kind": "fixture", "name": "Campfire", "protects": {"cold": 0.8}},
     {"kind": "worn", "name": "Shirt", "protects": {"cold": 0.5, "wet": 0.5}}]}
  ```

  The CLI shows it under `c` (character) as an "Against the weather" block, and
  the web Character panel shows the same information, tinted when something
  bites. The web status line (always visible, so a phone player sees it) adds
  "⚠ the cold: being hurt by it, and getting worse" while a hazard bites, and a
  hitpoints loss in the transcript is a warning line, not a dim aside. Names
  (`say`, item names) come from the data and the band words from the table
  above; the only arithmetic a front-end does is formatting a share as a
  percentage.
- **Left for step 6 proper:** the derived `hot` and `freezing` tags, `afflicts`,
  grades scaling protection, and worn-item wear (`uses.per: day`). Rest relief
  (`_recover` and `OPEN_REST_RELIEF` in `step.py`) still looks only at
  `indoors`, not at protection. Wizard steps for `shelter`, `worn.protects` and
  `rules.exposure.hazards` are also missing; the wizard-coverage test allowlists
  them until then.

**First Night after 4d.** The game's survival half now runs on the engine, with
no scene faking warmth (`warm-yourself` and `warm-at-embers` are gone). The
numbers, and why:

- Hazards (`game.yml`): `cold` "the night chill", `wet` "the rain", `windy` "the
  wind" at weight 0.5. They read as "-3 hitpoints (the night chill)" and "⚠ the
  night chill: being hurt by it".
- Fire (`shelter` against `cold`): campfire 0.85, embers 0.5, small flame 0.3.
  A campfire lasts 10 ticks (five hours) and its sinking to embers is announced;
  embers last 12 more and still keep half the cold off, so a fire lit at dusk
  carries a player almost to dawn untended, and one rekindle (two twigs) carries
  it the rest of the way.
- Lean-to: `wet` 0.9, `windy` 0.9, `cold` 0.15. It is also a `roof`, so a fire
  under it is not doused and sparks catch in the rain.
- The squall is five ticks at intensity 0.9 (it was three at 0.7), so rain on an
  unroofed player who has just lost the fire is dangerous and not an
  inconvenience. The chill is unchanged (18 ticks).
- Place text: a location's description is the first entry whose `when` holds. (Step
  4d gave every place a roofed variant saying the lean-to stands right here; step
  4e removed them, because the place view's "Here" line says it, see below.) The
  craft `say` says it too. Fixture descriptions are not shown by the place view
  or `look`.
- The sodden shirt is not equippable, so it protects nothing; no gear was added.

`scripts/first_night_survival.py` plays four scripted players over many seeds
(`win`: roof and fire, rekindled; `lazy`: the same, never rekindled; `fire`: no
roof; `none`: nothing) and checks the goals. Over 24 seeds: roof and fire wins
every time at full hitpoints (never worse than "badly exposed", and only if
caught gathering in the rain); the lazy one wins every time at 23.4 hitpoints or
better; fire only wins at 20 hitpoints or better when no squall hits during the
night, and in the 10 squall seeds ends with 8 to 20 hitpoints or dies (4 of
them); doing nothing dies on every seed.

**First Night re-checked after 4e** (exposure that recovers under partial
protection, food, rest). No content numbers needed to change: the fire's
`shelter` (campfire 0.85, embers 0.5, small flame 0.3), the lean-to (`wet` 0.9,
`windy` 0.9, `cold` 0.15), the squall (five ticks at 0.9, weight 0.08 at dusk
or night) and the chill (18 ticks) stand as in 4d. I tried a six-tick squall;
nothing moved, so it went back. Results from `scripts/first_night_survival.py`:

- Over 24 seeds and again over 48: fire and roof wins every time at full
  hitpoints (never worse than band 2); the lazy one, the sleeper (rests, wakes
  when the fire sinks, rekindles) and the cook-and-eat player all win
  comfortably (the feast at 20, the two crabs eaten at dusk); doing nothing
  dies on every seed. The sleeper is woken only by the fire going out, never by
  the cold; the snoozer (fire, no roof, never tends) is woken by the fire and
  then by the cold, and loses 8 of 24 (21 of 48).
- Fire only wins on every dry seed. A squall hit 10 of 24 seeds (23 of 48);
  fire only was hurt (below 22 hitpoints) on 7 of the 10 (14 of 23) and died on
  1 (2 of 23). The ones it shrugs off are squalls at the edges of the night:
  one at tick 34 blows through before the chill starts, one at 54 ends as the
  light comes. Every squall beginning between ticks 40 and 52 hurt.
- So the goal's check is "hurt on most squall-hit seeds, and dies on some",
  not "on every one": a squall that barely touches anyone is the island, not a
  bug. It is no weaker than that.
- Text: the journal no longer says to build the roof "where you mean to sit"
  and the night stage says you can rest until morning once a fire and roof
  are made, and that a hot crab eaten from the pack helps a little.

#### Decisions made building step 4e

From the fourth playtest (docs/plans/crafting.md § 4e, findings 1, 2 and 4;
finding 3 below).

- **Partial protection recovers.** `_exposure` applies one net change, gain
  minus `SHELTER_RECOVERY × max(0, 1 − c) × ticks`, clamped once to 0 to 1 (see
  "The exposure rule, generalised"). Gain then recovery as a single net keeps it
  continuous in `c` and in the trend. `exposure_trend` weighs the same two terms
  (it takes the player's endurance relief) and says `rising` when the net is
  positive, `easing` when negative with exposure left to shed, else `steady`.
  `tests/golden/` and all golden-craft recordings except the shelter-test one
  are unchanged; that one changes on purpose, because a fire under a roof now
  warms you up instead of letting exposure creep.
- **Damage scales with what still bites**, by `min(1, c)` (see the exposure
  rule above): no jump as `c → 0`, identical at `c ≥ 1`. The shelter-test
  recording gained a stretch where the cloak is off and a weak "Embers"
  fixture (cold 0.1) leaves 0.9 of the cold biting, so a partial-protection
  damage line ("the frost") is in a golden.
- **`exposureStatus` is on the sheet**, decided in Python beside the band
  (`environment.exposure_status`): `none` (nothing present and exposure 0, or
  the game is over), `hurting` (band 3 or more *and* something bites, so
  exactly when damage is dealt: never indoors or under a full roof),
  `exposed` (the trend is rising and not hurting), `sheltered` (not rising, and
  a source keeps off a hazard that is present, or you are indoors), and
  `recovering` (not rising, exposure above 0, and nothing is sheltering you: the
  weather cleared). Absent where the game has no exposure system. The wire is
  `exposureStatus`; fixtures `frames.json` and `crafting.json` were regenerated.
- **The status bar shows an icon, not a sentence.** A shield (sheltered), a
  thermometer (exposed) or a warning triangle (hurting), drawn as strokes like
  the bottom-bar icons. The thermometer is a deliberately neutral mark, since
  heat and sun are hazards too. `recovering` and `none` show nothing; the
  Character panel says "Recovering". Tones: green, amber, red, each at least
  3:1 against the bar in both themes, and the shapes differ, so colour is never
  the only cue. The label is visually hidden text inside the button, not an
  `aria-label`, so the status line's live region announces a change: "Sheltered
  from the night chill" (every hazard present), "Exposed: the night chill,
  getting worse" and "Being hurt by the night chill" (only what bites; three or
  more join as "a, b and c"). A tap opens the Character panel, which still has
  the full block and leads with the same word. The terminal's status line takes
  the short word (`sheltered`, `recovering`, `exposed`, `HURTING`) and `c`
  leads with `Standing: <word>`.
- **Nothing lights with nothing picked, in either role.** `lit_for_targets`
  (and `litForTargets`) now return nothing when neither `U` nor `O` has a pick,
  as `lit_for_using` always did. The CLI's skipped first step therefore shows no
  `+` at the `(on) >` prompt until something is picked. The shared fixture
  `web/src/test/highlight.json` changed in one case: the `targets` step with
  nothing picked, which used to light the branch and the husk.
- *(Replaced in step 4f by the two boxes.)* **The things show what a tap will do.** An unpicked thing carries a faint
  ghost of the role in hand: `○` and a solid edge under Use
  (`bench-thing-ghost-use`), `◇` and a dashed edge under On
  (`bench-thing-ghost-on`). A lit thing keeps its green highlight and shows the
  ghost marker too, and its edge follows the role the same way (solid under
  Use, dashed under On). The ghost is `aria-hidden`: the role in hand is already the
  radio group, so a screen reader hears nothing extra per thing. There is no
  second control per thing, which would crowd a phone.
- *(Replaced in step 4f by the two boxes.)* **The Use/On toggle is sticky** (`bench-roles-sticky`) at the top of the side
  panel's scroll, below the app's own bar, which sits outside the scrolling
  region. Things and the result keep a scroll margin the height of the toggle,
  so nothing focused or scrolled to ends up under it.
- **Try has its own colour**, a violet (`--try`), distinct from Use yellow, On
  blue and lit green, at full strength with `bench-go-ready`; it is muted
  (`bench-go-idle`) only when nothing is picked or a try is in flight. It had
  borrowed `--warm`, the Use yellow family, and shared the muted look of the
  disabled buttons.

- **What stands here (finding 5).** The view-model's `here` lists the
  fixtures standing where the player is, each as `{name, note, count}`. The
  rule: a fixture is listed when it is `visible` (the default) and either keeps
  weather off (`shelter`) or burns down (`lifespan`), whoever put it there; or
  the player made it (below) and it has `scenes` to offer. Authored scenery with
  none of these (a heap, a rock, a tuft of grass) is already in the place's text
  and is not listed, and neither is made ash with nothing left in it (dead
  embers, spent tinder).
- **How you stand is authored, not guessed.** A fixture may say `stand: under`
  (a roof) or `stand: beside` (a fire); fixtures only, validated, in the
  schema. The view sends the code as `note` (`"under"`, `"beside"` or null) and
  each front-end words it: "you're under it", "you're beside it". With no
  `stand` there is no note: `shelter` alone does not imply one, and the engine
  reads no tag for it (a `nearby: {tag: roof}` condition in content is a
  different thing and stays). The web draws one line under the story, `Here:
  Campfire (you're beside it) · Lean-To (you're under it)`; the terminal prints
  the same line under its standing line. There is still no sub-location:
  standing under a roof is only the fixture being here.

  ```yaml
  - {id: lean-to, kind: fixture, name: "Lean-To", stand: under, shelter: {wet: 0.9}}
  - {id: campfire, kind: fixture, name: "Campfire", stand: beside, shelter: {cold: 0.8}}
  ```
- **Equal things are counted.** Fixtures with the same name and `stand` are one
  entry with a `count` ("Campfire ×2"), in the order of the first instance id
  of each group; the map's `madeHere` counts the same way.
- **Food is made, then eaten from the pack (finding 6).** Making a thing never
  eats it: a recipe's `say` says what you cooked, and the dish lands in the
  pack. An item with `item.use` is eaten from there. `use.verb` (optional, "Eat",
  "Drink", "Read"; "Use" when absent) is the word on the button, in the web's
  Pack and in the terminal's menu ("Eat Roast Crab"). The view-model's `carried`
  stacks carry what a front-end needs, decided in Python: `use` (the verb, or
  null) and `wear` (the equip slot, or null). The Pack panel groups from those
  alone: **To eat and use** (anything with `use`, each with a button that sends
  the existing `use` action, disabled while busy), **To wear or wield** (a
  `wear` and no `use`) and **Other things**; an empty group is hidden. A stack
  also carries `equip` ("Wear", "Wield" or null), which is the engine saying
  whether the `equip` action would work now; the button sends it. What is worn
  or wielded is `view.worn` and is listed first, each with a **Take off**
  button that sends `unequip`. The story menu leaves item options out (see
  `ChoiceOffered.item`); the terminal keeps them. Eating on a phone closes the sheet to show the story, where
  the result is told, like a journey from the map. First Night's roast crab is
  `use: {verb: Eat, consumed: true}` for warmth and a little health. Cooking
  gives nothing; eating gives it. A use made while a scene or encounter question
  is open does not discard it: the same choices are offered again afterwards.

  ```yaml
  use:
    verb: Eat
    consumed: true
    effects:
      - say: "You crack it open and eat it with your fingers, hot, and burn your mouth, and do not care. It is the best thing you have ever eaten. The warmth goes all the way down."
      - {adjustStat: {actor: player, stat: hitpoints, delta: 4, reason: "a hot meal"}}
      - {applyModifier: {actor: player, stat: endurance, add: 20, ticks: 6, stacks: false, label: "a hot meal"}}
  ```
- **Made is where it came from.** `EntityState.made` is set when something is
  put into the world: true for a recipe's `place` output, for a `place` effect
  run as one of a recipe's own effects, and for a `place` effect that says
  `made: true` (default false, so a scene that sets a thing down does not claim
  it was the player's work):

  ```yaml
  - {place: {entity: signal-pyre, at: ridge, made: true}}
  ```

  A replacement inherits it from what it replaces: `replaceEntity` and a
  lifespan's `becomes` copy `made`, so a made fire's embers are made and an
  authored torch's stub is not. `craft.place.place` takes `made` as an
  explicit argument. It is session state, not in a save (a save is the action
  log, which replays it the same way), so old saves load with it off for
  whatever was authored.
- **The map marks what you made.** `atlas.places[].madeHere` is what the
  player made and left standing at that place, by the same listing rule as
  `here` but only fixtures that were made, as `{name, count}`. Only places the
  player has been to carry it, not ones they have only heard of. Burnt-out and
  removed things are gone from the instances, so they leave the map; embers a
  fire became are made and listed while they last. The web map draws a small
  tent mark and the names beside the place (below a printed price, when price
  shading is on), with `Made here: ...` as its tooltip, a sentence in the map's
  accessible label and a line in the legend; the terminal's map listing appends
  `— made here: Campfire ×2 and Lean-To`.
- **First Night's roofed place texts are gone.** The place view says it now,
  so each location's description is back to the one text per time of day. The
  lean-to's craft `say` and description stay.

**Finding 7 (passing the night), [ADR-0023](decisions/0023-rest-until-morning.md).**

- **Rest until morning is `Wait` with `until: dawn`**, not a new action: the same
  tick loop that also asks, after each tick, whether the night has turned on
  you. Reasons, in order: `ended`, `encounter`, `scene`, `hurt`,
  `protection` (a fire or roof here fell, named: "Campfire"), `weather`,
  `exposure`. On interruption the tick's own events, `world.time`, then
  `rest.interrupted {reason, tick, slept, detail}`; on dawn `rest.ended`. Words
  live in the front-ends, one table each.
- **Offered from `rules.restPrompt`** (absent means not offered), at dusk and
  night, out of a fight, after the exits in the general menu. Opt-in so no
  existing golden's menu changed. First Night turns it on.
- **Quests advance tick by tick during a rest**, so "at night" stages are seen.
  The campfire sinking to embers under the lean-to wakes the player, who
  rekindles and lies down again; `scripts/first_night_survival.py` has a
  `sleeper` and a `snoozer` path for it. Golden: `tests/golden_craft/
  rest-until-morning.json` (`rest-test`).

#### Decisions made building step 4c

[ADR-0022](decisions/0022-use-this-on-that.md) replaced "select things, pick a
verb" with "use these on those". Engine, model, CLI and these docs are built;
the web Workbench and the First Night content are the next steps.

- **The highlight rule is the one written above, and differs from a plain
  intersection in two ways.** A group is any recipe that is not `secret`,
  *known ones included*, so a thing does not go dark once its recipe is
  learned; and a craft fallback that makes something is a group too, so the
  stone you can spark lights up with the stones it sparks against. A fallback
  that only says something is not one. Both are in `mace.session.highlight`'s
  tests, with the owner's scenario (knife lights the flint and the husk).
- **`anyOf` takes one kind per part.** A part is an `item`, a `tag`, *or* an
  `anyOf` list of items and tags; it does not nest, and it has no `item` or
  `tag` beside it. The card labels it with the part's `label` or, failing that,
  its options' names joined with "or".
- **Verbs are words only.** A recipe's `verb` is optional, gates nothing and
  costs nothing; it labels one side of a `craft.choose` and gives Think a
  phrase. The verb fields that stay (`needs`, `cannot`, `minutes`, `known`,
  `for`) are for gathering and `learnVerb`; crafting ignores them. The core
  verbs lost their `needs` and `cannot`.
- **`tryMinutes` and `nothing` live in `game.rules.crafting`.** They replace
  the verb's `minutes` and `say`, which could only be the same for every
  recipe anyway.
- **Fallbacks are pack-level and role-aware, and a fallback with an output is a
  group.** `craftFallbacks` is a new collection (with its own wizard form);
  `lose` is `all`, `one`, `none`, or `{using, targets}`. The old `ifAll`/`ifAny`
  moved inside `using` and `targets`.
- **A near miss says its extras by role** (`extraUsing`, `extraTargets`) and gains
  `swapped`. `verb` and `extra` are gone. `swapped` flips every part's role
  before the extras are added.
- **A selection that fits two recipes asks, and says nothing about the
  recipes.** `craft.choose` lists every role-fitting recipe (short of
  materials or not), with opaque indices in content order, the verb's `name` and
  `prompt`, and an ordinal `n` where those collide; the second `Craft` carries `choice`. Nothing is tried,
  charged or learned until it is answered.
- **The tried key is `(sorted using, sorted targets)`.** The same two things in
  opposite roles are two guesses. A save from before this change does not
  replay (see the golden note below).
- **The role is called `targets` in content, wire and state, never `on`.**
  An unquoted `on:` is the boolean `true` in YAML 1.1, which PyYAML and many
  editors follow (the GitHub Actions gotcha), and changing how every pack reads
  `yes`/`no`/`on`/`off` to dodge it would break community packs. So recipe
  parts are `using` and `targets`, a near miss has `extraUsing` and
  `extraTargets`, `lose` is `{using, targets}`, `Craft` carries `using` and
  `targets`, the bench things carry `asUsing` and `asTarget`, and a card part's
  `role` is `using` or `target`. The player-facing words stay "Use ... on ...":
  that is front-end text only, as is the CLI's `(on) >` prompt.
- **Verb shadowing is gone for crafting.** There is no verb to disagree about,
  so a nearer pack's verb hiding a farther one's id no longer matters on the
  bench. `learnVerb` still unhides the verb it names.
- **Think no longer checks a verb is known or usable**, and a thought carries
  the part's `role` (`using` or `target`). The hint is the recipe's `hint`, else its
  verb's `prompt`, else a generic line (`hintFrom: generic`).
- **Card parts are numbered using first, then on.** `Make.using` names a part by
  that position. The spear's sharp stone, a `using` part, is part 1.
- **`wrong-verb` warmth became `swapped`.** `closer` and `extra` stay.
- **Every `tests/golden_craft/*.json` changed on purpose**: the action shape
  moved from `things`/`verb` to `using`/`targets`, so each recording was rewritten
  by hand and its stream regenerated. The `spear-test` pack gained two recipes
  (sling and bolas, both a pebble and a vine) for the Workbench tests, and a new
  pack, `tests/golden_craft/choice-test`, has its own recording,
  `choose-any-of-and-swapped.json`: a `craft.choose` and its answer, a choice of
  a recipe the player is short for (refused), an `anyOf` part with both
  alternatives selected, and a `swapped: true` near miss. `tests/golden/` and `web/src/test/frames.json` are
  untouched; `web/src/test/crafting.json` is regenerated (it is a change to
  the contract every front-end is written against).

---

## Still open

- **How hard should a recipe be to guess?** Two parts and an obvious pairing is
  easy; four parts and an odd one is a wall. A game probably wants mostly
  two- and three-input recipes. That is guidance for authors (and for the
  brief), not a rule, and needs a real game to tune.
- **The practice numbers.** Half the time at mastery, 80% of the chance gap
  closed, a level-up event every 10 points: these are first guesses to tune in
  the castaway game.
- **One exposure pool, or one per hazard?** Sunburn and hypothermia are
  different, and a real castaway can have both. One pool keeps the screen
  simple and is what exposure is today. Separate pools would need their own
  recovery rules. Try one pool in the castaway game first.
- **Eating something going off.** Should it carry a risk (a chance of
  sickness), or is going off only a warning? Content can already do this with
  a separate item for the warn stage if an author wants it.
- **Taking things apart.** *Cut* the spear back into a stick and a stone? It is
  just a recipe with one input and several outputs, so it needs nothing new,
  but it is worth an example in the how-tos.
