# ADR-0020 — Exposure hazards are content; clothing and shelter protect by degree

**Status:** Accepted; partly built (step 4d): hazards, worn protects, fixture/location shelter, the weighted rule. `hot`/`freezing`, `afflicts`, grades and wear pending.

## Context

A castaway game wants the sun to burn, clothes that wear out and stop
protecting you, a leaf hat that helps, and a lean-to that keeps off some of the
weather but not all of it. The exposure rule today (`mace.engine.environment`)
can't express any of that:

- the harmful weather tags are a hard-coded set: `cold`, `wet`, `severe`;
- a location is either `indoors` (full shelter) or not;
- only endurance reduces the rate. docs/05 says clothing helps, but nothing
  implements it.

Climates already draw a daily temperature and know their `freezingPoint`, but
nothing reads temperature except snow freezing.

The design is in [docs/15](../15-crafting.md) § Protection.

## Decision

- **Hazards are listed in `game.rules.exposure.hazards`**, each a tag with an
  optional `say`, `when` and `weight`. The default is today's three.
- **Temperature adds two tags**: `hot` (at or above the climate's new
  `hotAbove`) and `freezing` (at or below `freezingPoint`). Exposure and
  spoilage both read them.
- **Protection is a share per hazard, from 0 to 1**, from worn items
  (`worn.protects`), fixtures (`shelter`) and locations (`shelter`). Sources
  combine as `1 − Π(1 − p)`. `indoors: true` keeps its meaning of full shelter.
- **The exposure rule sums `weight × (1 − protection)`** over the hazards
  present, where it now counts tags. With the default hazards and no
  protection authored it is the same rule, so existing golden files stand.
- **One exposure pool**, as now. The hazard that contributed most names the
  damage ("the sun").

## Alternatives

- **Add `sun` to the hard-coded set.** Smallest change, but a sci-fi game wants
  `radiation` or `vacuum`, and the engine shouldn't carry a list of every
  world's dangers.
- **Clothing as endurance modifiers** (`worn.modify` on `endurance`). Possible
  today, but a shirt that protects against the sun would also protect against
  the cold the same amount, and the player can't see which hazard it helps
  with.
- **Shelter as a list of tags only** (fully kept off or not at all). Simpler,
  but it can't express a leaky roof, a sparse palm grove, or grades of
  thatching.
- **A pool per hazard** (sunburn, hypothermia). More realistic, but more for
  the player to watch and more recovery rules. Left open in docs/15 until the
  castaway game shows whether one pool is enough.

## Consequences

- docs/05's promise that clothing reduces exposure becomes true.
- Game manifests gain `rules.exposure` and `rules.spoilage`; climates gain
  `hotAbove`; items gain `worn.protects`; fixtures and locations gain
  `shelter`.
- The weather observation carries the derived `hot` and `freezing` tags, which
  conditions (`weatherTag`), entity `env` responses and encounter tables can
  all match. A heatwave can make trolls sluggish without new content.
- Step 4e: partial protection now also lets the body recover, by
  `SHELTER_RECOVERY × max(0, 1 − c)` a tick, so a fire under a roof warms you
  up instead of exposure creeping, and damage scales by `min(1, c)` (docs/15 §
  The exposure rule, generalised).
- Golden replay tests are needed for a hazard with `when`, for partial
  protection, and for combined protection.
