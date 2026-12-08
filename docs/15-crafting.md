# 15. Crafting — Making Things by Discovery

> **Status:** designed; steps 1 (recipes and verbs, items only), 2 (the
> world: fixtures, placing, lifespans, tool uses), 3 (failure, hints and
> fallbacks), the web Workbench and step 4b (feedback from the first playtest)
> are built. The
> decisions and the alternatives that were
> turned down are in [ADR-0017](decisions/0017-crafting-by-discovery.md)
> (discovery and know-how) and [ADR-0018](decisions/0018-practice-and-gathering.md)
> (practice and gathering) and [ADR-0019](decisions/0019-lots-grades-and-spoilage.md)
> (quality and spoilage) and [ADR-0020](decisions/0020-exposure-hazards-and-protection.md)
> (exposure hazards and protection) and [ADR-0021](decisions/0021-discovery-by-feedback.md)
> (discovery by feedback, from the first playtest).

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
   surer, able to try harder things, and making better ones.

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
| **Grade** | session state | How well a particular thing was made: `poor`, `standard`, `fine`, `superb`. |
| **Batch** | session state | Perishables gathered together, which go off together. |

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
  minutes: 120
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
  minutes: 30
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
| `minutes` | int? | How long it takes when it works. Default 30. See [Time](#time-in-minutes). |
| `hint` | str? | What guided help says to do with the part it names: "You could bind something with it." Defaults to the verb's `prompt`. |
| `output` | [Output] | What comes out. At least one. |
| `effects` | [Effect]? | Anything else that happens on success: a quest advances, a stat drops from the effort. |
| `say` | str? | Narrated on success. Defaults to "You make {name}." |
| `chance` | number? | 0–1. Absent means it always works when everything else is right. Rolls on the `craft` stream, and only when present. |
| `cannot` | str? | Why `when` does not hold, shown on the know-how card once it has stopped the player. |
| `failsWhen` | [Failure]? | The right attempt at the wrong moment, or an unlucky `chance` roll: what is lost and what is said. A Failure is `{when?, lose?, say, effects?}`; with a `when` it answers the moment, without one it answers a lost roll. |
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
- {id: cut,     name: "Cut",     prompt: "Cut them with a blade", needs: [{holding: {tag: blade}}],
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
| `minutes` | int? | How long a *failed* attempt with this verb costs. Default 10. A successful attempt costs its recipe's `minutes`. |
| `fallbacks` | [Fallback]? | What happens when no recipe or near miss matches but something still should: heating food gives a charred mess. See [Fallbacks](#fallbacks-the-charred-mess). |
| `known` | bool? | Default true. A verb with `known: false` is hidden until an effect teaches it (`learnVerb`): the old fisherman shows you how to *smoke* fish. |
| `for` | `craft`\|`gather`\|`both`? | Whether the verb shows on the Workbench, as a way of gathering (see [Gathering](#gathering)), or both. Default `craft`. |
| `say` | str? | Generic failure line when no recipe or near miss matches. Default: "Nothing comes of it." Per verb because "You strike them together. Nothing." and "You bind them together. It falls apart." read better than one line for everything. |

A disabled verb's reason is shown to the player. That tells them *heat* exists
and needs a fire, which is fine: a verb is a thing you can do, not a recipe
you've found.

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
  also name one of its `extra`. A name that is not a part (or an extra) is a
  validation error, and so is losing what the same near miss lists `missing`.
  A `lose` in a `failsWhen` or near miss that names a fixture part removes the
  fixture (the lowest instance id first); a fallback never takes one.
- **Near misses** are matched with the same exact rule against the recipe's
  parts minus `missing` plus `extra`, ignoring how many are carried. They are
  tried over recipes in content order, and each recipe's in the order written,
  so the first written wins. A near miss with a `verb` only answers that verb.
  A bare name in `extra` is a tag (`extra: [green-wood]`).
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
  crafting (anything any recipe names, by id or tag, as an input or tool): the
  lean-to you built, the campfire, the fallen palm, the tide pool.
- **Verbs:** every known verb, the disabled ones greyed with their reason.

The player selects one or more things, chooses a verb, and tries. The engine
then answers in this order:

1. **The verb can't be done here** (`needs` unmet): refused with `cannot`, no
   time passes. This should rarely happen, since the button was disabled.
2. **Already tried:** this exact selection and verb matched no recipe before
   (steps 4 to 6). "You've tried that already." No time passes and nothing is
   lost. Guessing is meant to cost something, but not twice for the same guess.
   Recipes are fixed content, so an attempt that matched none never will.
3. **A recipe matches exactly** (below):
   - its `when` holds and its `chance` (if any) succeeds: it **works**. Inputs
     are used up, outputs appear, its `minutes` pass, and the recipe becomes known.
   - otherwise it **fails**: the first matching `failsWhen` decides what is lost
     and said, the verb's `minutes` pass, and the recipe is *not* learned. Nothing
     is recorded as tried, because the same attempt may work when the rain
     stops.
4. **A near miss matches:** its `say`, its `lose`, the verb's `minutes`.
5. **A verb fallback matches:** its `say`, its output, its `lose`, the verb's
   `minutes`. See [Fallbacks](#fallbacks-the-charred-mess).
6. **Nothing matches:** the verb's `say`, the verb's `minutes`, nothing lost.
   Under `guided` and `open` help the answer also carries a
   [warmer or colder](#warmer-and-colder) hint.

### Warmer and colder

A wrong guess is the commonest thing a player does, and "nothing comes of it"
teaches nothing. Under `guided` and `open` help, step 6 above is answered with
how near the guess was. The engine sends data, a `warmth` on `craft.failed`;
the front-end phrases it.

Only recipes the player has not discovered count, that are not `secret` and
whose verb is known and usable at the Workbench, in content order. The first
recipe for which one of these holds answers, tried in this order:

| `warmth.kind` | When | Phrased as |
|---|---|---|
| `closer`, with `part` | Same verb, and the selection fills some of the recipe's parts (inputs and tools, by fit) and nothing else: a proper subset. `part` is the **label** of the first part still missing, in card order. | "You're onto something. It still wants something to strike it with." |
| `wrong-verb` | A different verb, and the selection fills every part exactly. | "These belong together, but not like that." |
| `extra` | Same verb, and the selection holds everything the recipe wants and more. | "Something here is getting in the way." |

- It **replaces only step 6**. A recipe that matches, a near miss and a
  fallback all still win, so an author's own answer is never talked over.
- **It never names an item.** A part is named by its `label`, the description
  an author wrote ("something to strike it with"). An item part with no
  authored `label` would be named by the item, so `part` is left out and the
  front-end says "It wants something more." A tag part's label is the tag's
  own words and is sent.
- **A recipe the player already knows is skipped**: being "onto" something you
  can already make is no help.
- It costs the verb's minutes, loses nothing, and the attempt is recorded as
  tried like any other non-recipe answer. `strict` is unchanged.

### Which things are of use

The workbench projection tells the front-end which things are not worth
guessing with. A thing is **of use** when a recipe (not `secret`, verb known
and usable) names it as an input or tool, by item or by tag, or as the `extra` of one of its near misses (those exist to teach), or when a known
verb's fallback that makes something or says something could be answering a
guess with it in (so the beach cobble a *strike* fallback sparks off is not
junk).

- `guided` and `open`: a thing not of use has `junk: true`. Front-ends grey
  it. It stays selectable: the player may know better.
- `open` also sends `goesWith` on every thing: the indices of the recipes it
  could be a part of. The indices are **opaque**, positions among the
  non-secret, usable-verb recipes in content order, never ids or names. The
  selection lives in the front-end, so the front-end first intersects the
  groups of **all** the selected things, then highlights a thing that is in
  one of the groups left: some one recipe could take it and everything picked.
  That is set intersection on data the engine chose; it decides nothing and
  names no recipe, so nothing undiscovered leaks by id. It does reveal that
  the things held share a recipe, which is the point of the highlight, and why
  it is `open` only.
- `strict`: no `junk`, no `goesWith`.
- The CLI marks junk with a `(no use)` suffix. It does not use `goesWith`: the
  terminal takes the whole selection in one line, so there is no half-made
  selection to highlight against.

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
when they run out: "The striker snaps." `uses` is a new `ItemProps` field that
also covers weapons and worn gear; see [Wearing out](#wearing-out).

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

### Fallbacks: the charred mess

In Breath of the Wild, cooking the wrong things doesn't do nothing. It makes
"Dubious Food". Finding out what your mistakes turn into is half the fun. A
verb can have fallbacks for that: outcomes that catch whole families of wrong
guesses, so the author doesn't have to anticipate each one.

```yaml
- id: heat
  name: "Heat"
  needs: [{nearby: {tag: heat}}]
  fallbacks:
    - ifAll: {tag: food}                    # everything selected is food
      output: [{item: charred-mess}]
      lose: all
      say: "It smokes, blackens, and fuses into something you would rather not eat."
    - ifAny: {tag: stone}
      say: "The stone gets warm. You feel a bit foolish."
- id: strike
  name: "Strike"
  fallbacks:
    - ifAll: {tag: stone}
      output: [{item: stone-chips}]
      lose: one
      say: "One of them cracks. A few sharp chips skitter into the sand."
```

| Field | Type | Notes |
|---|---|---|
| `ifAll` | {tag} or {item}? | Matches when every selected thing has the tag (or is the item). |
| `ifAny` | {tag} or {item}? | Matches when at least one does. Exactly one of `ifAll` and `ifAny`. |
| `output` | [Output]? | What it makes. Often nothing, sometimes junk, occasionally useful: stone chips are sharp. |
| `lose` | `all`\|`one`\|`none`? | What it uses up. Default `none`. `one` is the first selected thing that matched. |
| `say` | str | What happens. Default the verb's `say`. |
| `effects` | [Effect]? | Anything else: a burned hand. |

Fallbacks are tried in order after recipes and near misses, and the first that
matches wins. They don't make a recipe known, because nothing was discovered.
They're recorded in the tried set like any other non-recipe attempt, so the
same mistake isn't charged twice. A game with no fallbacks loses nothing; it
just answers "Nothing comes of it" more often.

### Time in minutes

A wrong guess should cost a little time, not half an hour. Ticks are 30
minutes by default, too coarse for a quick try. So crafting times (verbs,
recipes, Think) are written in **minutes**, and the engine keeps a running
remainder. A ten-minute guess spends no tick on its own; the third one in a
row spends one. The remainder is session state, so it replays exactly. Anything
else that spends ticks leaves the remainder alone.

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

That choice is a rule, so it is made in the engine. (Built in step 1: `Make`'s
`using` is a list of `[part index, item id]` pairs, and the remembered choice is
kept per recipe in the game state, dropped once the player no longer holds it.) `Make(recipe, using?)` takes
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

`materials` is the average over the inputs and tools that have a quality or a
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

- Counted: recipes not yet known, not `secret`, whose verb is known and whose
  inputs and tools are all at hand. `when` and `chance` are ignored, so the
  count doesn't change with the weather.
- The answer is only a number, so it gives away nothing about which recipes a
  game has beyond those the player can already make.

**Guided and open only: thinking again names a part.**

> The vine keeps catching your eye.

**And a third time, what to do with it.**

> The vine keeps catching your eye. You could bind something with it.

The phrasing comes from the verb's `prompt` ("Bind them together") unless the
recipe has its own `hint`. The recipe chosen is the undiscovered, makeable one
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
and take its first part not at hand. If a recipe in the closure makes that part
(by item or tag; the first in content order, never one already visited), go
into that recipe and take *its* first part not at hand. Stop at a part nothing
makes, a raw material to go and find, and send its label (labels only, with the
same no-item-name rule as warmth). `toward` is the aim's name unless the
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

Exposure is narrower. The engine counts exactly three weather tags as harmful
(`cold`, `wet`, `severe`), a location is either `indoors` or not, and only
endurance reduces the rate. docs/05 says clothing helps, but nothing in the
engine does that yet. There's no sun, no heat, and no partial shelter. This
section fills that gap.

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
| `say` | str? | The reason shown when this hazard costs hitpoints: "−3 hitpoints (the sun)". Defaults to the tag. |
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
up these weighted counts instead, with endurance still easing the total. When
nothing is left after protection, exposure recovers, as it does under a roof
today. Past the threshold, exposure costs the vital pool, and the reason given
is the hazard that contributed most: "the sun".

With only `cold`, `wet` and `severe` listed and no protection authored, this is
exactly today's rule, so existing games and their golden files don't change.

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
game, and a `breakdown` on each stat's gauge. The front-end renders words from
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
    effects: [{adjustStat: {stat: hunger, delta: 10, reason: "the worms"}}]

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
      effects: [{adjustStat: {stat: hunger, delta: -4, reason: "a clam"}}]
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
  inputs: [{tag: raw-fish, qty: 3}]
  tools: [{tag: smoking-rack}]       # something you built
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

- **Actions:** `Craft(things, verb)`, `Make(recipe, using?)`, `Think()`,
  `Gather(verb, source?)`, `ChangeCraftingHelp(level)`. All recorded in the action log, so a playthrough
  replays byte-for-byte.
- **Events:**

  | Event | Payload |
  |---|---|
  | `craft.made` | `recipe`, `name`, `used` (what was consumed), `made` (what appeared), `firstTime` |
  | `craft.failed` | `verb`, `things`, `lost`, and `recipe` only if it was a recipe that matched (its moment or its dice failed it), and `made` only if a verb fallback made something, and `warmth` (`{kind: closer\|wrong-verb\|extra, part?}`) only for a guess that matched nothing at guided or open help |
  | `craft.refused` | `verb`, `reason` (the `cannot` text, or "already tried", or "need more X") |
  | `recipe.learned` | `recipe`, `name` |
  | `entity.expired` | `entity`, `definition`, `at`, and `becomes` if it was replaced |
  | `entity.placed` | `entity`, `definition`, `at` |
  | `entity.removed` | `entity`, `definition`, `at`, `why` (`removed`, `consumed` or `replaced`) |
  | `craft.thought` | `count`, and from the second think at guided or open help `part` and `name`, from the third `hint` and `hintFrom` (`recipe` or `verb`); `toward` (a recipe name) when a quest stage aims at what `part` leads toward, and `lacking` (the label of the raw material found by descending from the aim) when aims exist and nothing toward them is makeable yet |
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
  `tried` (a set of `(sorted ids of the things, verb)` that matched no recipe),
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
- **View-model:** a `workbench` projection with `pack`, `around`, `verbs` (with
  `enabled` and `reason`), and `knowHow` (each card's parts, readiness, and
  what's missing). The front-end renders it and does no matching of its own.
  Matching is a rule, and rules live in the engine.
  `help` is the level in effect and `helpChosen` the player's own choice (null
  when the game's applies), so a settings screen can mark "as the game sets
  it" without working it out. Each pack and around thing carries `junk` (always
  false at `strict`) and, at `open`, `goesWith`; see
  [Which things are of use](#which-things-are-of-use).
- **Turned on per game:** `game.rules.crafting`. Absent or `false` is off, so no
  existing game grows a Workbench it doesn't need, even one that requires a
  library shipping recipes. `true` is on with the defaults (`help: guided`,
  `thinkMinutes: 10`). An object, `{help: strict|guided|open, thinkMinutes: 15}`,
  is on with those settings, so the switch and the settings are one field.
  When crafting is off, `Craft` and `Make` are refused with a `craft.refused`
  event ("There's nothing to make things with here.") and the view has no
  `workbench`, so the wire of a non-crafting game does not change. Gathering needs no switch: it appears wherever the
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
13. **The web Workbench**, gathering in the place view, and the wizard forms;
    recipes, forage and statuses in the dependency chart and the brief.
14. **The castaway game**, small: wash up, make fire, make shelter, make a
    spear, outlast the storm. Grown from the step 4 slice, and moved into
    `packs/games/` once it validates.

#### Decisions made building the web Workbench

- **A tab, not a screen.** On the web the Workbench is a `Bench` tab beside Map
  and Pack (a sheet on a phone), present only when the view has a `workbench`.
  Its two halves, *Try things* and *Know-how*, are tabs inside it, not columns.
- **Disabled is printed.** A verb the engine disables, a card Make cannot do,
  and a `cannot` line are all shown as text under the button; nothing is
  hover-only. A verb is also off until something is selected, which is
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
- **Greyed junk and "goes with"** (guided and open) stop the pack from being a
  pile of equally likely suspects. Make sure a thing that only a verb fallback
  uses (a beach stone you can spark) has the tag the fallback names, or it will
  be greyed.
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

---

## Still open

- **How hard should a recipe be to guess?** Two inputs and an obvious verb is
  easy; four inputs and an odd verb is a wall. A game probably wants mostly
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
