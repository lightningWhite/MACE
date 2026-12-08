# ADR-0017 — Crafting by discovery: recipes in content, know-how in state

**Status:** Accepted (built). The verb-selection parts are superseded by
[ADR-0022](0022-use-this-on-that.md): an attempt is now "use these on those".

## Context

Survival games (a castaway on an island, a pilot lost in the bush) are about
making things out of nothing: fire, shelter, a spear, a raft. The engine has
items, fixtures, weather, exposure and time, but no way to turn things into
other things except authored scenes, one per transformation, each of which has
to be found as a menu option.

A menu of what can be made gives the puzzle away. The point of the genre is
working out that a straight stick, a sharp stone and a vine, lashed together,
make a spear. But once the player has worked that out, making the tenth spear
by hand is busywork.

Constraints from elsewhere in the project:

- **Genre neutrality.** A sci-fi game splices and solders; an alchemy game
  distils. The engine must not carry a closed list of crafting words.
- **Content and state are separate.** What a player has discovered is theirs,
  per playthrough.
- **Front-ends hold no rules.** Whether an attempt works is decided in the
  engine, never in the Workbench UI.
- **Determinism.** Every attempt is an action in the log, and replays exactly.

The full design is [docs/15](../15-crafting.md).

## Decision

- **Recipes and verbs are content.** A recipe names its inputs (by item or,
  preferably, by tag), its tools, one verb, an optional `when`, a time cost and
  its outputs (items to the pack, or fixtures placed in the world). Verbs are
  their own content objects, with a default set in `mace.core` that games can
  add to.
- **Discovery on a Workbench.** The player selects things they carry and things
  around them, chooses a verb, and tries. **Matching is exact**: every selected
  thing must be used and every input and tool must be selected. Quantities are
  not part of the guess.
- **Attempts cost a little time.** A failed guess costs its verb's minutes,
  ten by default. The engine carries the remainder until it adds up to a tick,
  so guessing is cheap but not free. Repeating a guess that already failed
  costs nothing.
- **Wrong guesses can still make something.** A verb's fallbacks catch whole
  families of mistakes (heating food makes a charred mess), as Breath of the
  Wild's cooking does.
- **Waste is authored, case by case.** A failed attempt loses materials only
  when a near miss or a `failsWhen` says so, because that's what would really
  happen: tinder struck in the rain is ruined. The default is time only.
- **Know-how.** A recipe that works is known for the rest of the playthrough,
  and from then on is one tap, with parts gathered automatically and missing
  parts named.
- **Three levels of help, `guided` by default, the player's choice.**
  *Think* first says how many undiscovered recipes could be made right now.
  `strict` stops there. `guided` goes on, if asked again, to name a part, then
  what to do with it. `open` also lists a recipe once the player has held
  everything it needs, as Minecraft's recipe book does. The game sets the
  default; the player can change it in settings.
- **Off by default.** `game.rules.crafting: true` turns it on.

## Alternatives

- **A menu of makeable recipes.** The simplest, and what most games do. It
  removes the discovery the genre is about. It survives as the know-how list,
  for what has already been discovered.
- **Lenient matching (extra selected things are ignored).** Friendlier to
  near-right guesses, but lets a player select everything and cycle the verbs,
  which finds every recipe in a few taps. Near misses do the friendly part
  instead, with authored hints.
- **A fixed engine list of verbs.** Easier to localize and lay out, but a
  fantasy word list in a genre-neutral engine. The same argument as for map
  feature kinds (ADR-0015) and pool names.
- **A typed text parser ("lash stick to stone").** Closest to classic text
  adventures, but guessing the parser's vocabulary is a worse puzzle than
  guessing the recipe, and it doesn't work on a phone.
- **Strict discovery only.** Minecraft shipped without an in-game recipe list
  for eight years, and most players went to a wiki. A homemade game has no
  wiki, and players differ in how much help they want.
- **"???" placeholders for undiscovered recipes.** Gives away the size of the
  whole recipe book and turns discovery into a checklist. The Think count only
  talks about what is possible now.
- **Failures always destroy materials.** Harsher and simpler, but it punishes
  experimenting, which is what the system wants players to do. **Failures never
  destroy anything** loses the drama of ruining your last dry tinder.
- **Crafting as scenes with conditions.** Already possible today, and fine for
  a single set-piece. As a system it means one scene per recipe, each offered as
  a menu choice, which is the menu again.

## Consequences

- New content collections `recipes/` and `verbs/`, new models and JSON Schemas,
  new actions (`Craft`, `Make`, `Think`), new `craft.*` and `recipe.learned`
  events, and a `workbench` projection on the wire.
- New general-purpose pieces that other features can use: fixtures placed and
  removed at runtime (`place`, `removeEntity`, `replaceEntity`), entity
  `lifespan`, the `nearby`, `holding` and `knowsRecipe` conditions, and tool
  `uses`.
- Shelter becomes a matter of degree (fixture `shelter` tags), which changes the
  exposure rule and its golden files when it lands.
- Authors have a new way to strand a player (a recipe whose inputs can't be
  got). The dependency chart has to learn about recipes to catch it.
- Exact matching plus authored near misses puts the quality of the puzzle on
  the author's writing. The wizard and the Claude brief should encourage near
  misses for every recipe a game depends on.
