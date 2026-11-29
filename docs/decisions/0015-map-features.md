# ADR-0015 — Map features: rivers and forests as drawn lines and areas

**Status:** Accepted

## Context

Content describes the world's geography as places (`mapPosition`), routes and
regions. Prose often mentions more: the river under the troll bridge, the wood
the road runs through, the coast to the west. None of that can appear on the
map, so a map and its descriptions disagree. The backlog asked for rivers,
coasts and forests as lines and areas an author draws in the map editor.

Constraints from elsewhere in the project:

- **Genre neutrality.** A sci-fi pack wants an asteroid field and a nebula, not
  a forest. The engine must not carry a closed list of terrain words.
- **The engine core stays rule-pure.** A river that slowed crossings would be
  a second place travel rules live, beside routes and terrains.
- **Fog of war.** The map reveals places as the player hears of them. A coast
  drawn from turn one would give away more than a road to a stranger's town.
- **The web wizard cannot nest a `Repeat`** inside another, so "a list of
  features, each a list of points" cannot be one field.

## Decision

- **A new content collection, `mapFeatures`**, one object per feature: `id`,
  optional `name`, `kind`, optional `shape` and `points`, a list of
  `{x, y}` in `mapPosition` coordinates. Each feature is one wizard object whose
  only list is its points, which the web wizard can render.
- **`kind` is a free kebab-case word.** The renderers know the common ones
  (lines: `river`, `stream`, `coast`, `wall`, `cliff`, `ridge`, `border`; areas:
  `forest`, `lake`, `sea`, `marsh`, `hills`, `mountains`, `desert`, `field`) and
  draw anything else with a neutral style. The line kinds are a table in the
  model; the web client's styling is a table of CSS classes keyed by kind.
- **Lines or areas** are decided by an optional `shape`, defaulting from the
  kind (the line kinds are lines, all else is an area). Validation requires two
  points for a line, three for an area, and each coordinate within 10,000 of
  the origin, which catches a stray zero.
- **Purely presentational.** No rule reads a feature. Travel times, weather,
  encounters and fog are unchanged, and saying so is in the schema reference.
- **Visibility:** the player's atlas carries a feature, whole, when a place
  they know about (with a `mapPosition`) is within 40 map units of it, or inside
  it, for an area. The same kind of rule as places: nothing is shown that the
  player has no reason to know of. A hub's small map carries none. The client
  draws features only on an authored layout, because force layout places have no
  shared coordinates.
- **The wire** gains `atlas.features` (`feature`, `name`, `kind`, `shape`,
  `points` as `[x, y]` pairs) and the author's atlas gains `features` with
  `{x, y}` points. Both fixtures were regenerated.

## Alternatives

- **A `features` list on the game manifest or on locations.** Rejected: a list
  of shapes with a list of points each is a nested `Repeat`, which the web
  wizard cannot render, and a library pack could not contribute rivers.
- **A closed enum of kinds.** Rejected for genre neutrality. The cost of the
  open form is that a typo (`rivre`) validates and draws as a grey area; the
  wizard's help lists the known kinds.
- **Features that change travel** (a river as a terrain, a ford as a
  waypoint). Rejected for now: that is a real rules feature that deserves its
  own decision. Routes already carry `terrain` and waypoints for it.
- **Always show every feature.** Simpler, but leaks the world's shape before the
  player has seen any of it.
- **Reveal a feature only when the player stands on it.** Rejected: rivers are
  seen from a bridge or a bank, not crossed, and it would hide most of them.

## Consequences

- Authoring a river is one map-editor gesture (pick a kind, tap points, Done).
- A pack can ship a library of features, since they are an ordinary collection
  and merge and namespace like any other.
- A feature can be drawn over a place or route; draw order (features, then
  regions' tint, roads, places) keeps the places legible.
- Revealing "within 40 units" is a presentation heuristic tuned to maps that
  span a few hundred units. A map at a very different scale will want the
  constant exposed; that is deliberately left until someone needs it.
