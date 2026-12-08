# ADR-0021 — Discovery by feedback: the world explains itself, the recipes stay hidden

**Status:** Accepted (built; the First Night content rework and a second
playtest are still to come)

## Context

[ADR-0017](0017-crafting-by-discovery.md) chose discovery: the player works out
what to make, and the game never shows a recipe list under `strict` or
`guided`. The first playtest of `packs/games/first-night`, on the owner's
phone, said the idea is right and the first execution is not. The owner's
verdict was that it was "a guess-what-the-teacher-is-thinking game".

What the playtest showed:

- **The campfire asked for too much at once.** Four kinds of thing (tinder,
  kindling × 3, flint, a knife), all selected together, with one verb. A
  player who has the right idea has to hit the whole combination blind. The
  number of wrong guesses grows with every part.
- **A near miss wasted material.** A try that was only missing the kindling
  used up the tinder. In the real world that is plausible; in a game where the
  tinder is scarce and the player cannot tell why it went, it reads as
  punishment for being nearly right.
- **Think pointed at the wrong thing.** It suggested cutting the shirt, which
  was a valid recipe and nothing to do with the goal. "The easiest thing first"
  is not "the thing the story is about".
- **Results appeared where the player was not looking.** The latest attempt's
  result sat at the top of the bench while the player was scrolled down at the
  verbs. Several attempts looked as if nothing had happened.
- **Death at the bench read as a bug.** The sheet's hitpoints showed 0, and the
  game went on until the next journey. No gap in the engine could be found: every
  action, the Workbench's included, ends in the same judgement of the lose
  conditions. The cause was the sheet rounding 0.4 hitpoints to "0" while the
  player was alive. It now shows 1 until it is really nothing (docs/15 §
  What the first playtest taught).

## Decision

**Discovery stays, and there is still no recipe list in `guided` or `strict`.
What changes is that the world explains itself.** Four things, all
engine-computed and sent as data (the front-ends only phrase and style them):

- **Small steps.** The way to author discovery is chains of two or three part
  recipes, each stage a fixture or item whose description says what it wants
  next: smouldering tinder, then a small flame, then a campfire. This is
  guidance (docs/15 § What the first playtest taught), backed by one engine
  feature: `lifespan` may be counted in `minutes`, so a stage can be a
  fragile thing that must be tended in real time rather than at the mercy of
  the tick length.
- **Warmer and colder.** Under `guided` and `open`, an attempt that matches no
  recipe, near miss or fallback is answered with how near it was: it is part
  of a recipe (and what that recipe still wants, in its own words), the right
  things with the wrong verb, or the right things plus something in the way.
  It replaces only the last step of the answer order, costs the verb's minutes
  and loses nothing.
- **Junk greyed, and what goes with what.** Under `guided` and `open`, the
  bench marks what no recipe or fallback could ever use, so the player is not
  guessing among a pocketful of shells. Under `open` it also tells the
  front-end which things share a recipe, so picking one can light up its
  partners.
- **Goal-aimed Think.** A quest stage may list `aims`, the recipes it is about.
  Think prefers the recipes that lead toward them, and can say "it might help
  toward a campfire".

## Alternatives

- **Showing recipe cards up front.** Cheapest, and it would fix the guessing.
  It also gives away the thing the system exists to produce, the feeling of
  having worked it out. Kept only as a possible `open`-help option, not built:
  `open` already shows a recipe once everything for it has been held.
- **Making Think say the answer sooner.** The same trade, with extra steps. The
  hint ladder (count, part, what to do) is right; what was wrong is which
  recipe it climbed for, which `aims` fixes.
- **Per-recipe "warmth" authored in content.** Near misses already exist for
  the cases an author anticipates. Warmth is for the cases nobody did, and
  writing it by hand for every subset of every recipe is exactly the burden
  the engine should take.
- **Hiding junk in the pack altogether.** Removes the player's ability to be
  wrong about what is junk, and hides things a recipe someone else wrote might
  want. Greyed and still selectable is gentler.
- **Telling the front-end which recipes each thing goes with.** The ids would
  leak every undiscovered recipe. Opaque indices, intersected by the client,
  tell it only that things are related.

## Consequences

- `lifespan` gains `minutes` beside `ticks` (exactly one). `QuestStage` gains
  `aims`. `craft.failed` gains `warmth`, `craft.thought` gains `toward`, and the
  workbench projection gains `junk` and, under `open`, `goesWith` on each
  thing. All are left out of an event or a record when they say nothing, so
  existing recordings are unchanged except where a guess now gets warmth.
- The golden replay `tests/golden_craft/discover-and-make-a-spear.json` gained
  one `warmth` field on a wrong guess made under the default `guided` help;
  nothing else in any existing recording changed.
- The web client and the CLI each phrase warmth and the aimed Think line once,
  in the same words. They hold no rules: the intersection of `goesWith` groups
  is set arithmetic on data the engine chose, and it names no recipe.
- The First Night pack needs reworking with these tools, and a second playtest
  will say whether they are enough. [docs/plans/crafting.md](../plans/crafting.md)
  step 4b leaves a box for it.
