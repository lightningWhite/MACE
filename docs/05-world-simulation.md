# 5. World Simulation

The goal: a player who travels the same road twice should have two different
journeys, and both should feel like weather rather than like a random number
generator. That means the world needs **memory and momentum** — storms that
approach, linger, and pass; seasons that shift what's likely; nights that fall on
schedule.

Five layers, each built on the one below.

```
  ┌───────────────────────────────────────────────┐
  │ 5. World events     eclipses, eruptions, slides│  scheduled or building
  ├───────────────────────────────────────────────┤
  │ 4. Local weather    the condition you're in   │  what the player sees
  ├───────────────────────────────────────────────┤
  │ 3. Fronts           storms crossing the map   │  gives weather direction
  ├───────────────────────────────────────────────┤
  │ 2. Climate          what's likely, per season │  gives weather character
  ├───────────────────────────────────────────────┤
  │ 1. Clock & calendar tick → day part → season  │  the heartbeat
  └───────────────────────────────────────────────┘
```

Every layer is content-defined. `mace.core` ships sane defaults so a small game
can ignore all of this and still have day and night.

---

## Layer 1 — Clock and calendar

A **tick** is the atomic unit. `game.world.minutesPerTick` (default 30) gives it
real-world meaning; `calendar.ticksPerDay` (default 48) closes the loop.

Day parts are declared, not hard-coded, so a game on a tidally-locked planet or
in a lightless undercity can define its own:

```yaml
# packs/mace.core/calendars/standard-year.yml
- id: standard-year
  ticksPerDay: 48
  dayParts:
    - {id: dawn,  name: "dawn",      startTick: 10, light: 0.5}
    - {id: day,   name: "daylight",  startTick: 14, light: 1.0}
    - {id: dusk,  name: "dusk",      startTick: 36, light: 0.5}
    - {id: night, name: "night",     startTick: 40, light: 0.15}
  seasons:
    - {id: spring, name: "Spring", days: 30}
    - {id: summer, name: "Summer", days: 30, dayPartShift: {dawn: -3, night: +3}}
    - {id: autumn, name: "Autumn", days: 30}
    - {id: winter, name: "Winter", days: 30, dayPartShift: {dawn: +3, night: -3}}
```

`dayPartShift` gives long summer evenings and short winter days without a
sun-position model. Effective light level is
`dayPart.light × weather.visibility`, and that single number feeds stealth,
ranged combat accuracy, encounter detection, and description selection.

This replaces v0's `lightLevels` duration list. The v0 model rotated light levels
independently of everything else; anchoring day parts to a tick-of-day means
"you should reach the bridge by nightfall" is a statement the engine can make
truthfully.

---

## Layer 2 — Climate

A climate is a **weighted preference plus a transition matrix**, per season.
Preferences say what a place is like; transitions say how weather actually
changes.

```yaml
# packs/fantasy.core/climates/temperate.yml
- id: temperate
  name: "Temperate Lowlands"
  seasons:
    autumn:
      temperature: {min: 2, max: 16}
      weights: {clear: 25, overcast: 30, drizzle: 20, rain: 15, fog: 8, storm: 2}
    winter:
      temperature: {min: -12, max: 3}
      weights: {clear: 20, overcast: 30, light-snow: 25, blizzard: 5, fog: 10, sleet: 10}
  transitions:
    clear:      {clear: 60, overcast: 35, fog: 5}
    overcast:   {overcast: 45, clear: 20, drizzle: 25, rain: 10}
    drizzle:    {drizzle: 40, rain: 25, overcast: 35}
    rain:       {rain: 45, storm: 10, drizzle: 30, overcast: 15}
    storm:      {storm: 30, rain: 50, overcast: 20}
    blizzard:   {blizzard: 35, light-snow: 50, overcast: 15}
```

Each tick, the next condition is drawn from `transitions[current]`, reweighted by
`seasons[current_season].weights`. The transition matrix supplies coherence — you
don't jump from clear to blizzard — and the seasonal weights supply character.
Temperature also selects between physically-paired conditions: the same "wet"
draw becomes `rain` above freezing and `light-snow` below.

**Hand-authored sequences are still supported.** The v0 `conditionSequences` idea
is good for authored drama, so `climate.sequences` lets an author write an exact
progression that plays out uninterrupted once selected. The engine uses Markov
transitions by default and sequences when one is chosen, then returns to Markov.

Weather runs **per region**, not globally. Each location belongs to a region;
each region has a climate. A `location.climate` override pins a place
permanently — Dark Mountain is always snowing and dark regardless of the season,
which is exactly the v0 `envOverrides` intent.

---

## Layer 3 — Fronts

This is what makes the weather feel like a world rather than a slot machine.

A **front** is a weather system with a life of its own, moving across the region
graph:

```jsonc
{
  "kind": "storm",
  "intensity": 0.8,
  "at": "northern-range",
  "heading": ["northern-range", "greenfell", "fenmoor", "the-marches"],
  "speedTicks": 6,          // ticks per region hop
  "lifespanTicks": 54,
  "biases": {"storm": 5.0, "rain": 3.0, "clear": 0.1}
}
```

While a front occupies a region, its `biases` multiply that region's transition
weights, and its intensity decays as it ages. The region ahead of the front gets
a fraction of the bias — which is how a player gets **foreshadowing**:

> The wind has shifted. Away north, the sky over the range has gone the color of
> a bruise.

Fronts are generated on the `weather.fronts` stream, at a rate set by the
climate's `frontFrequency`, with the origin biased toward `climate.prevailing`
regions. Two or three fronts alive at once across a map is plenty.

This gives four properties that a per-region Markov chain alone can't:

1. **Correlation across space** — neighbors have related weather.
2. **Predictability** — a player can learn to read the sky and choose to wait a
   day. That's skill, which is the point.
3. **Direction and narrative** — "the storm came down out of the north."
4. **Cheap** — a handful of objects, one hop every few ticks.

---

## Layer 4 — Local weather and its consequences

The condition at a location is: its hard override, else its region's current
condition modulated by elevation and biome, at the front-adjusted intensity.

Weather has to *matter*, or none of the above is worth the code:

| Property | Effect |
|---|---|
| `visibility` | Multiplies effective light. Feeds stealth, ranged accuracy, encounter chance, and which description variant is shown. |
| `travelMultiplier` | Route `ticks` scale by it. A storm turns a 3-tick road into a 5-tick slog. |
| `blocksTravel` | Hurricanes and blizzards close routes entirely — the player must shelter. |
| `modify` | Blanket stat changes on anyone exposed (`speed -5` in deep snow). |
| `tags` | `wet`, `cold`, `dark`, `windy`. Entities respond to tags, not just to specific conditions, so a new snow type automatically affects everything that reacts to `cold`. |

And entities respond individually — the v0 `envResponses` idea, kept:

```yaml
# an orc, in fantasy.core
env:
  - when: {weatherTag: [dark]}
    modify: [{stat: strength, add: 15}, {stat: stealth, add: 20}]
  - when: {weatherTag: [wet]}
    modify: [{stat: speed, add: -5}]
```

An `env` response with `effects` fires once, when its `when` comes to hold. It
is checked for the entities with the player and also, silently, for effectful
ones elsewhere at their own location, so the world changes whether or not you
are there to see it.

Encounter tables also read weather, so the ogre that hunts the road in fog stays
home in the sun. See [Travel & Encounters](06-travel-and-encounters.md).

**Elevation costs travel time too**, on top of what it already does to
temperature here: a route gains a multiplier for the height it climbs from
origin to destination, same place `terrain` multiplies. See
[Travel & Encounters § "Terrain and elevation multiply on top"](06-travel-and-encounters.md#terrain-and-elevation-multiply-on-top).

**Shelter** matters: locations flagged `indoors: true` suppress `modify` and
`visibility` effects. That gives the inn a reason to exist and makes "wait out
the storm" a real decision with a real cost in days.

### Exposure and rest

Weather that only slows you down is scenery. **Exposure** is what makes it bite.

While a character is outdoors in a condition tagged with one of the game's
hazards (by default `cold`, `wet` and `severe`; a game lists its own in
`rules.exposure.hazards`), an `exposure` pool accumulates, scaled by the
condition's intensity and reduced by clothing, shelter, a fire, and endurance:
each hazard counts for `weight × (1 − protection)`. The rule and its YAML are in
[docs/15 § Protection](15-crafting.md#protection-shelter-clothing-and-the-weather).
Past a threshold it begins draining the vital pool and applying penalties — the
blizzard is genuinely trying to kill you.

**Rest** is its counterpart, and its cost is time. Resting clears exposure and
restores pools, but advances the clock by hours — which runs down quest
deadlines, moves weather fronts, and lets event pressure keep rising. So the
decision "shelter here until it passes, or push on cold" is a real one with real
stakes on both sides, and neither answer is always right.

**Resting until morning.** `Wait` takes an optional `until` day part
(`{kind: wait, until: dawn}`), and a game that writes `rules.restPrompt`
("Rest until morning") offers it in the menu at dusk and at night, out of a
fight. It passes the time tick by tick like any wait, but after each tick asks
whether something has turned against the sleeper, and stops there if so:
exposure hurting or newly biting, a fixture here that was keeping the weather
off ending or being replaced by something with less (the fire sinking to
embers), the weather turning to one whose hazard bites, an encounter, a scene
asking a question, the game ending (a world event wakes you only through what it does). The
engine emits `rest.interrupted` with a reason code (`hunger`, `thirst`, `hurt`,
`exposure`, `protection`, `weather`, `encounter`, `scene`, `ended`) and, for
`protection` and `weather`, the name of what changed; front-ends say it in
words. Reaching the day part emits `rest.ended`, and with `survival: [rest]` a
a real night's rest (offered, from dusk or night, to dawn, uninterrupted, no damage on the last tick) refills pools in proportion to the time slept; any other `Wait(until)` is a plain wait. It stops at
the first tick that does it, never after, and is capped at a day. Same seed and
log, same stopping point. See [ADR-0023](decisions/0023-rest-until-morning.md).

**Waiting until.** `advanceTime` takes either a fixed `ticks` or an `until`:
`{advanceTime: {until: {dayPart: [night]}}}` runs the clock to the next tick
that *begins* a listed day part, so "wait for nightfall" is right whatever the
season shifts the parts to (`mace.core:wait-until-dark` and
`wait-until-morning` are ready-made menu scenes). The rule when the clock is
already inside a listed part: the wait is for the **next start**, a day away
for the same part, never zero ticks. A wait is capped at one full day, so a
list that names every part, or a part the calendar does not have, advances a
day instead of hanging. `until: {season: [winter]}` works the same way against
seasons, capped at one year. The time passes tick by tick like any wait, so an
encounter can still cut it short.

#### Hunger and thirst

Optional, and off unless a game lists them in `rules.survival`. Not every world
wants to be about rations; a castaway who needn't eat or drink isn't really a
castaway. The aim: a player who eats on a long road is fine, one who never eats
suffers, and nobody does arithmetic.

```yaml
rules:
  survival: [exposure, rest, hunger, thirst]   # default is [exposure, rest]
  hunger:                  # every field optional; these are the defaults
    perDay: 40             # rise per 24 hours of world time, on a 0..100 scale
    start: 0               # where it stands when the game opens
    bands: [25, 50, 80]    # where bands 1, 2 and 3 begin
    modify: []             # StatModifiers applied from band 2 on
    harm: 0.5              # from band 3 on: share of the vital pool's max lost per day
    effortCap: [0.5, 0]    # effort pool held to this share of its max: from band 2, from band 3
    lingerBelow: 0.25      # harm slows once the vital pool is at or below this share of its max
    linger: 0.2            # ...to this fraction of its rate
    say: "hunger"          # what the damage line names
  thirst:                  # the same fields; defaults differ only here:
    perDay: 70
    harm: 1.0
    say: "thirst"
```

**State.** Each need is a number 0–100 in `EntityState.needs` (`{"hunger":
37.5}`), on the protagonist only, as exposure is: it exists for the player's
decision, not for every NPC. Set to `start` when the protagonist is created,
for each need that is on; a need that is off has no key and is never touched.
Not a content pool, although docs/13 first said so: pools are gauges that
`rest` refills and that every player entity would have to declare, and a need
runs the other way. Content decides *whether, how fast and how bad*; the value
is the engine's, like exposure. No RNG.

**Rising.** In `environment.apply`, after exposure, each tick of world time
adds `perDay × minutesPerTick / 1440` (0.83 a tick at 30 minutes), clamped
to 100. Every passing tick counts — walking, waiting, `advanceTime`, a `rest`
effect, resting until morning — because they all go through the same per-tick
sync, so a long road costs what it is long. Sleep, travel and weather don't
change the rate: one rule a player can learn. (Thirst in heat waits for the
`hot` hazard, docs/15 step 6; then a `faster: {hot: 0.5}` field.)

**Bands.** 0 below `bands[0]`, then 1, 2, 3. From band 2 the `modify` list
applies as modifiers with `source: need:<need>` (label: the need's `say`),
dropped and rebuilt on every `environment.apply`, ticks or not — so eating
lifts them in the same action. From band 2 the effort pool
(`rules.effortPool`, stamina) also cannot stand above `effortCap[0]` × its max,
and from band 3 above `effortCap[1]` × its max (default `[0.5, 0]`: half, then
none), so a hungry player tires fast and a starving one has nothing left. The
cap is a clamp on the current value on every `environment.apply`, ticks or not,
with a `stat.changed` (reason = `say`) only when it actually lowers the pool;
eating that drops the band lifts it at once, and the pool then refills only the
usual ways (rest, items). A game with no effort pool has nothing to cap. From
band 3 each tick takes `harm × max ÷ ticks per day` from the vital pool (a
`stat.changed` with `reason` = `say`) at full rate while the pool is above
`lingerBelow` × max, and at `linger` times that rate at or below it: it weakens
you fast, and the last little bit takes longer to kill you, leaving time to
find food. It still reaches 0 and kills, through the game's own lose conditions
or `onDefeat`, as exposure can. `harm: 0` makes it a misery without a death.

**Relief** is an effect, usable in an item's `use` and in any scene:

```yaml
# an item (the Pack's Eat button sends `use`)
  - id: roast-crab
    item:
      use:
        verb: Eat
        consumed: true
        effects:
          - {adjustNeed: {need: hunger, delta: -35}}
          - {adjustStat: {actor: player, stat: hitpoints, delta: 4, reason: "a hot meal"}}
# a scene: drinking from a spring, supper at an inn
  - id: drink-at-the-stream
    effects: [{adjustNeed: {need: thirst, delta: -100, reason: "the stream"}}]
```

`adjustNeed: {need: hunger | thirst, delta, reason?}`: negative relieves,
positive worsens (the hookworm's `every` adds hunger). Clamped 0–100. On a
need the game hasn't turned on it does nothing and emits nothing, so a shared
library's bread can carry it and games without hunger stay byte-identical.
Rough sizes: a mouthful −10, a meal −35, a full supper or a long drink −100.
Existing food keeps its stamina and hitpoint effects; each game that turns
hunger on gives its food an `adjustNeed` too (`fantasy.core:bread` gets −25).
`mace validate` warns when a game turns a need on and nothing in it or its
dependencies relieves it. Expressions read `player.needs.hunger` (0 when off).

**A montage.** `advanceTime: {ticks: 250, holdNeeds: true}` passes weeks in
which the hero is assumed fed and watered: needs neither rise nor harm for
those ticks, and every other per-tick thing (weather, exposure, events,
quests) runs exactly as before. Without it a long skip would starve the player
in it, because the skip's time passes after the scene's effects, so a meal
inside the same scene cannot feed it halfway. All of a scene's effects apply
before its time passes, so an `adjustNeed` anywhere in the scene works: put
one in so the player leaves fed. The held ticks are exactly those of the held
`advanceTime` (a plain skip, rest or craft in the same block still counts
its own ticks), and `until:` works too. If an encounter cuts the skip short,
the ticks that did pass were held. Not saved state: it is a flag on the skip.

**Events.** `need.changed {need, band, from, reason?}` when a need's band
changes, either way — never per tick. Damage is the ordinary `stat.changed`.

**Rest.** A need doesn't stop a night's rest refilling pools. Resting until
morning gains a reason code per need: `rest.interrupted` with `hunger` or
`thirst` when that need enters band 3 during the rest (checked before `hurt`,
which its damage would otherwise report). Band 1 or 2 never wakes a sleeper (the effort cap in band 2 is not damage), though a night's rest cannot refill stamina past it.
Once in band 3 every tick hurts, so the sleeper is woken and the night's refill
is lost: eat before you sleep.

**What the player sees.** `sheet.needs`, present only when a need is on (so
existing goldens and `frames.json` are unchanged): `[{need, value, band, say,
relievedBy}]` in the order hunger, thirst. `relievedBy` names the carried items
whose `use` effects relieve that need (a top-level `adjustNeed` with negative
delta), by item id. No trend: a need only ever rises with time and
falls by an act. Front-ends word the bands (web `src/needs.ts`, CLI
`cli/character.py`): hunger "", "peckish", "hungry", "starving"; thirst "",
"thirsty", "parched", "dying of thirst". The status line shows a mark per need
from band 2 ("Hungry: you have Roast Crab"; "Parched: nothing to drink"), and
tapping it opens the Character tab, which shows each need that is on with its
word and what relieves it. The CLI prints one line on `need.changed` and the
same on `character`.

**Decisions made building D1** (what the section above left open).

- *Band edges.* A need is in band *n* when its value is `>= bands[n-1]`, so
  `bands: [25, 50, 80]` puts 25.0 exactly in band 1. `bands` must be strictly
  ascending: the model checks the order, the schema bounds each edge to 0-100
  (and each `effortCap` share to 0-1).
- *A partial `thirst:` block keeps thirst's own defaults.* `thirst: {start:
  30}` is still `perDay: 70`, `harm: 1.0`, `say: "thirst"`; only the fields the
  author names change. (`hunger:` has the plain defaults.)
- *Harm and the cap use the pools' effective max* (`pool_bounds`, so a raised
  ceiling raises the toll), is charged for each tick spent in band 3 (judged
  after that tick's rise) and stops at 0; losing is the game's own lose
  conditions or `onDefeat`, as for exposure.
- *Modifiers* carry `label` = the rule's `say`, so a debug overlay reads
  "hunger", and are rebuilt on every `environment.apply`, ticks or not.
- *`need.changed.reason`* is the `adjustNeed`'s `reason`, when it had one. A
  band crossed by time carries none, and the key is then absent, not null.
- *Waits and rests run tick by tick*, so a long wait that crosses two bands
  says two `need.changed` events, in the order they happened. Should any call
  hand `environment.apply` several ticks at once, it rises by all of them and
  is judged once, from the band it started in to the band it ended in.
- *`relievedBy` counts only a literal negative `delta`.* An expression delta
  cannot be known to relieve, so the view does not promise it; the validator,
  which only asks whether anything *could*, accepts it.
- *Food that is not carried* (a stream, an inn's supper) is relief a scene
  gives; it does not appear in `relievedBy`, which is about the pack.
- *No wizard step yet* for `rules.hunger` / `rules.thirst` (the tuning
  knobs); the survival checkbox is the on/off switch. They are written in
  YAML like `rules.exposure.hazards`, until a step is worth building.
- *The character screen* (CLI and web) shows a need that is on even at band 0
  ("Hunger: fine"), so a player learns the game has them before they bite.

**Tuning** (D2, measured with scratch scripts that wait tick by tick, and by
playing each game's walkthrough with the needs logged; 48 ticks a day; the
needs are rng-free, so seeds a, b and c gave the same timeline). Defaults,
unfed (hunger from 0 at the dawn start): peckish after ~30 ticks, hungry
after ~60, starving after ~96.

- *Island Escape* (both on; `start: 20` each, hunger `perDay: 30` and thirst
  the default 70). A castaway who never eats or drinks: thirsty at tick 31
  (two hours after washing up), peckish at 35, parched at 48 (the first
  night), dying of thirst at 69 (nine the next morning, day 2), hungry at 75,
  starving at 123; hitpoints fall to a quarter at 113 and the player is dead
  at 151 (day 4, small hours) with exposure ignored. Thirst alone kills at
  166, hunger alone at 314 (day 7: starving at 123, a quarter at 209). With
  exposure on and no fire the cold finishes the same player on the first
  night (ticks 57, 81, 100 over seeds c, b, a), as before. The main
  walkthrough (a good player: a coconut or two on day 1, the pool every
  morning, crab or roast oysters each evening, the cave's seep and the pilot's
  biscuits in Acts III and IV) wins without `--god` and never takes need
  damage: hunger peaks at 47 (band 1), thirst at 70 (band 2, stamina capped,
  no damage). The wrong-heading walkthrough peaks at hunger 62 and thirst 70.
  The careless walkthrough (wait 34 ticks at the cove) is alive at tick 61,
  thirst 70, hunger 41.
  `walkthrough-never-drinks.txt` plays a sensible two days and never eats or
  drinks, to read the timeline above off a real run (`scripts/walkthrough.py
  --show need.changed --show stat.changed`): it dies at tick 151.
- *The Lost Heir* (hunger only; `start: 10`, `perDay: 30`, gentler than the
  default 40, because it is a long game with a fight in every chapter). Never
  eating: peckish at 35, hungry at 75, starving at 123, a quarter of hitpoints
  at 206, dead at 266 (day 6; the arrow's quest fails first, at 144, unless
  treated). The Long Sand (22 ticks) adds ~14, so a player who sets out fed
  arrives at worst peckish. The walkthrough eats what it finds and buys: with
  `--god` it wins and hunger peaks at 74 (band 2), no need damage; without
  `--god` it ends where it always did (the fight at Qal-Serith), hunger max
  59, no need damage.
- *What the games had to give.* Every food item and meal scene carries an
  `adjustNeed`. Oswin's four skips (250, 250, 100, 400 ticks) are montages
  (`holdNeeds: true`) with a meal at the end.

---

## Layer 5 — World events

Weather is the world's background hum. **Events** are its punctuation: the
volcano that has been smoking for a week, the comet nobody can explain, the
eclipse the priests have been counting down to, the hillside above the pass that
is going to come down eventually.

The design goal is the same one that makes the front system work: an event should
be **something the player can see coming and make a decision about**. A disaster
that fires without warning is a dice roll wearing a costume. A disaster you can
feel building is a story.

### Three kinds of event

They differ in *how their timing is determined*, which is what determines how the
player can relate to them.

| Kind | Timing | Player can | Examples |
|---|---|---|---|
| **Celestial** | Exactly scheduled by the calendar | *Know the date* | Eclipse, comet, conjunction, blood moon, meteor shower, spring tide |
| **Pressure** | Uncertain — builds toward a threshold | *Read the omens* | Eruption, landslide, avalanche, flood, dam break, plague, war |
| **Triggered** | Fired by story or player action | *Cause it* | The ritual that wakes the mountain, the dam you break yourself |

The distinction matters because it produces two genuinely different kinds of
play. A celestial event is a **deadline** — you know the eclipse is on day 12, so
you plan around it. A pressure event is a **risk assessment** — the tremors are
getting closer together, so how many more times do you dare take the pass?

---

### Celestial events — knowable, and therefore plannable

Computed from the calendar with a period and a phase. Fully deterministic, no
randomness at all; the same seed isn't even required.

```yaml
celestialEvents:
  - id: total-eclipse
    name: "The Swallowing"
    period: {days: 431}          # recurs on a fixed cycle
    phase: {day: 12}             # first occurrence
    durationTicks: 3
    warnTicks: 480               # omens start ten days out
    global: true                 # visible from everywhere
    announce:
      - "The sun goes out. Not dims — goes out, like a lamp under a cloth."
    while:
      - {setLight: 0.05}                       # night, at noon
      - {weatherTag: [$append, ominous]}
    effects:
      - {setVar: {name: eclipseHappening, value: true}}
    aftermath:
      - {setVar: {name: eclipseHappening, value: false}}
```

Because the timing is a pure function of the calendar, the world can **tell the
player about it**, which is the whole point:

- An **almanac** item or an **astronomer** NPC reports the exact date. That makes
  the almanac worth gold and the astronomer worth finding.
- The wizard shows the author a timeline of every celestial event across a
  typical playthrough, so they can build quests around one on purpose.
- A quest can require an event: *the ritual only works during the Swallowing*.
  Now the player has a hard date, a journey of known length, and a road with
  weather on it. That's a plot, generated by three systems agreeing with each
  other.

Some celestial events should be *rare enough to be unscheduled in practice* — a
comet with a 900-day period in a 40-day game is a once-in-a-campaign wonder that
a few playthroughs will see and most won't. Set `period` long and let the seed
decide whether this world's story includes it.

---

### Pressure events — the volcano that might go

This is the mechanism for "the volcano is about to blow up but I don't know
when." It's the most interesting of the three, and the most careful.

A pressure event carries a hidden accumulator. Each tick it rises; when it
crosses the threshold, the event fires. The rise rate can be modulated by
anything — season, weather, other events, the player's own actions.

```yaml
pressureEvents:
  - id: ashfell-eruption
    name: "The Ashfell"
    regions: [the-range, the-northwood]
    epicenter: dark-mountain

    pressure:
      start: {min: 0.0, max: 0.35}     # seeded: some worlds start closer to the edge
      ratePerTick: 0.0012              # ≈ baseline; threshold at 1.0
      variance: 0.4                    # ±40% jitter per tick, so it isn't a countdown
      threshold: 1.0
      modifiers:
        - {when: {season: [summer]}, mult: 1.4}
        - {when: {var: ritualPerformed}, mult: 4.0}   # the player can hasten it
        - {when: {var: mountainAppeased}, mult: 0.1}  # or hold it off

    omens:
      # Fired probabilistically, with frequency scaling to current pressure.
      # This is the honest signal: more omens genuinely means closer.
      - {atPressure: 0.3, weight: 30, regions: [the-range],
         text: "The snow on the Ashfell has a grey cast to it that it did not have."}
      - {atPressure: 0.5, weight: 40, regions: [the-range, the-northwood],
         text: "A tremor, small enough to doubt. The water in your flask disagrees."}
      - {atPressure: 0.7, weight: 60,
         text: "Birds are leaving the range. All of them, and all at once."}
      - {atPressure: 0.85, weight: 90,
         text: "The ground will not stop shaking. The mountain is lit from inside."}

    imminentAtPressure: 0.9
    imminent:
      announce:
        - "The Ashfell draws a long breath."
      effects:
        - {closeRoute: mountain-pass, reason: "The pass is shaking itself apart."}

    onset:
      announce:
        - "The mountain opens."
      effects:
        - {spawnFront: {kind: ash-fall, intensity: 0.9, at: the-range,
                        heading: [the-range, the-northwood, the-lowlands],
                        lifespanTicks: 400}}
        - {damage: {inRegion: the-range, amount: 40, reason: "the mountain"}}

    activeTicks: 60
    while:
      encounters: ashfall-hazards
      travelMultiplier: 1.8

    aftermath:
      - {closeRoute: {route: mountain-pass, permanent: true}}
      - {reveal: {location: the-new-caldera}}
      - {setVar: {name: ashfellErupted, value: true}}
      - {playScene: after-the-ashfell}     # only if the player is nearby
```

**Why pressure rather than a flat per-tick probability.** A flat probability is
memoryless: the volcano is exactly as likely to erupt on day one as on day thirty,
nothing can foreshadow it honestly, and the player can never learn anything. A
rising accumulator gives the event a *direction*, and direction is what makes the
omens truthful. The player reading "birds are leaving the range" and deciding to
take the long way round is doing the same thing as reading a storm front — and
that's the feeling this whole document exists to produce.

**Why the variance matters.** Without jitter, an attentive player could count
ticks and derive the exact eruption date, which turns the volcano back into a
scheduled event. With `variance`, omens narrow the window without ever closing
it. You can know it's *close*. You can't know it's *Tuesday*. That uncertainty is
the entire experience.

**The player can push.** `pressure.modifiers` reading game vars means the
eruption is something the story can accelerate or delay. A quest to appease the
mountain isn't flavor — it multiplies the rate by 0.1 and genuinely buys the
valley years. A player who performs the wrong ritual multiplies it by 4 and has
to live with that. This is the strongest reason to build events as a simulation
rather than as scripted cutscenes.

---

### Phases

Every event, of any kind, moves through the same lifecycle. Front-ends and
content hook the same names.

```
  dormant ──► building ──► imminent ──► onset ──► active ──► aftermath
             (omens)      (announce,   (the      (hazards,   (permanent
                           last        moment)    modified    world
                           chance)                weather)    change)
```

- **building** — omens fire. The player's only information channel.
- **imminent** — unambiguous. Routes may close, NPCs flee, the world reacts.
  This is the last exit, and it should be *late* — the tension lives in the gap
  between "probably" and "certainly."
- **onset** — the event happens. One dramatic beat.
- **active** — the world is different for a while: hazard encounter tables,
  travel multipliers, spawned weather fronts, blocked routes.
- **aftermath** — **permanent change**. This is what separates an event from a
  weather condition. A landslide closes a route *for the rest of the game*; an
  eruption redraws part of the map. If an event leaves nothing behind, it was a
  cutscene, and should be a scene instead.

### Small events too

Not everything needs a mountain. The same machinery, scaled down, is where most
of the value is — these are cheap to author and constantly change the texture of
a journey:

```yaml
pressureEvents:
  - id: hillside-slip
    name: "The Cutting"
    regions: [the-northwood]
    scope: route                     # affects one route, not a region
    route: north-road
    pressure:
      ratePerTick: 0.004
      modifiers:
        - {when: {weatherTag: [wet]}, mult: 3.0}   # rain is what brings it down
    omens:
      - {atPressure: 0.6, weight: 50,
         text: "The cutting above the road has shed a fan of loose stone since you last passed."}
    onset:
      announce: ["The hillside comes down behind you, unhurried and enormous."]
    aftermath:
      - {setRouteTicks: {route: north-road, ticks: 9}}   # the detour is longer now
```

A landslide made likelier by rain, foreshadowed by loose stone, that permanently
lengthens your main road. Twelve lines, and the world has a memory.

---

### News travels

Events fire whether or not the player is watching, and a world where things only
happen in your presence isn't a world. When an event reaches `onset` outside the
player's current region, it enters a **news queue** and surfaces later through
ordinary channels:

- Encounter entries tagged `news` (a traveller on the road, a rider, a refugee).
- NPC dialog in settlements, via a library scene that reads the queue.
- Visible at distance if `global` or if the epicenter is in view (a column of ash
  is a thing you can see from another region).

News carries **age and distortion**: a rumor three days old and two regions away
arrives garbled and possibly wrong. That's free atmosphere, and it means the
player's information is imperfect in a way that feels like a medieval world
rather than like a notification.

### Author control

Simulation shouldn't cost authors their story beats, so every event supports:

- `earliestDay` / `latestDay` — bound the window without scheduling it. A
  volcano that can't fire before day 5 (so the player has time to learn the
  world) and *must* fire by day 30 (so it can't be missed entirely) is still
  uncertain in the part that matters.
- `{fireEvent: ashfell-eruption}` as an effect — a quest can trigger it outright.
- `{setPressure: {event: ashfell-eruption, value: 0.8}}` — nudge it to the brink
  as an act two beat, and let the simulation deliver act three.
- `requires` conditions — an event that can only fire once the player has seen
  the mountain, so the payoff always lands.

### Budget

The failure mode is a world where a catastrophe happens every other day and none
of them matter. Guidance for authors, and a wizard warning when exceeded:

- At most **one or two major events** per playthrough. `earliestDay`/`latestDay`
  and rate tuning are how you get there.
- **Minor events** (a slip, a flood, a market fire) can be common — three or four
  a playthrough is fine.
- **Celestial events** should mostly be atmosphere; make at most one of them
  matter mechanically, or the calendar starts feeling like a bus timetable.
- Every major event must leave an aftermath. If you can't name what's permanently
  different afterward, cut it.
---

## Determinism

Every layer draws from its own stream: `weather`, `weather.fronts`,
`world.events`, `world.omens`. Adding an events system to a game does not change
the weather a previously-recorded playthrough experienced, and a chatty omen
does not shift the eruption date. See
[ADR-0004](decisions/0004-deterministic-seeded-simulation.md).

Pressure accumulation is deterministic: the jitter is drawn from `world.events`,
so a given seed always produces the same eruption tick. Celestial events need no
randomness at all — they're a pure function of the calendar, which is why they
can be forecast.

**Every region with a climate steps every tick.** The original design here was
to step only the player's region and fast-forward the rest on demand, and the
fast-forward is still in the code — a region that comes into existence
mid-game begins its chain at the playthrough's opening tick and catches up, so
looking at a place late gives the weather it would have had all along.

But it cannot be the normal path once fronts exist. A front's bias is a fact
about *when*: replaying a region's chain on day nine, under day nine's fronts,
would give a different world from having stepped it on days one through eight
under the fronts that were actually there. Stepping everything is a handful of
weighted draws per tick at any map size an author will actually build, and it
is correct. Determinism is worth more than the saving.

---

## What the player actually sees

The simulation is worthless if it's invisible. The front-end should surface it
constantly and cheaply:

- A status line: **`Day 3 · dusk · Fenmoor · light rain, easing`**
- Weather-change narration when it shifts, not every tick.
- Description variants that acknowledge conditions, so the same place reads
  differently in fog at night than in clear noon.
- Front foreshadowing, so a player can *plan*: leave now and beat the storm, or
  wait and lose a day.
- Omens surfaced as ordinary narration, never as a system message. "Birds are
  leaving the range" is the interface; there is no pressure bar.
- A journal that records what you've noticed — omens seen, events survived, dates
  learned from an almanac — so a long game doesn't rely on the player's memory.

The last two are the whole reason these systems exist: they turn weather and
disaster from flavor into decisions. The player should never see a number. They
should look at the sky, or at the birds, and choose.
