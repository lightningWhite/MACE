# Island Escape: the blueprint

The plan every build step works from. The author's pitch is in `story.yml`;
this file pins down the facts, the map, the ids that cross between acts, and
the answers to the puzzles, so four people (or four agents) writing four acts
write one game. Authoring metadata: the engine never reads `.mace/`.

## The shape

Medium length: about 60–90 minutes of play, roughly a week of game days. Not
hard: `crafting.help: guided`, generous hitpoints, every fight lost is a
setback and not a death (except the volcano, which is the clock). Four acts:

| Act | Title | Game days | What it is |
|---|---|---|---|
| I | Washed Up | 1–2 | Fire, a roof, crabs. Survive the first night and its squall. |
| II | The Lay of the Land | 2–5 | Water, the tides and oysters, a cape for the cold heights, the volcano, the cliff and the cave you cannot reach, the swamp, the python (lose, then win), the raft, the breakers. |
| III | The Nightjar | 5–8 | The sea cave, the plane, the pilot, the journal, the lava tube, the steam vent, building a generator from the plane's own parts, charging the batteries. |
| IV | Where in the World | 8–10 | Latitude from Polaris, longitude from the noon sun and your watch, plotting on a 1944 chart, choosing a heading; takeoff, the storm, the landing; wrong headings send you back. Rescue and epilogue. |

The volcano erupts on day 19 or 20 (a lose), with its last warning a day or two before. A player who
plays steadily leaves around day 10–12; wrong headings cost a day or so each.

## Setting and history (keep it straight)

**Now:** December 2026. You are a modern person: delivery crew on a 44-foot
sailing yacht, *Halcyon*, taking her from Kaohsiung (Taiwan) to Subic Bay (the
Philippines). A winter gale (the northeast monsoon, *amihan*) knocked the
electronics out and had you running before it for two days with no idea where
you were. On the second night a wave took you over the side. You have:
a **dive watch** (still running, still on Taiwan/Manila time, UTC+8, whose
zone meridian is 120° E — this matters for the longitude puzzle), a
**pocketknife**, a **sodden shirt**. The yacht's radio, before it died, was
full of news of a big PLA exercise round Taiwan and the Bashi Channel. You
remember that, because it was the last thing you heard.

**Where you are (the answer):** an uncharted volcanic islet in the Philippine
Sea at **19.5° N, 122.9° E**, about 75 nautical miles north-east of the
north-eastern tip of Luzon. The 1944 chart shows it as a speck with a sounding
and the abbreviation "Vol." (volcano), nothing else. The island is fiction;
everything around it is real.

**Then:** October 1944. **Lieutenant (junior grade) Eli Marsh, USNR**, 26, of
Duluth, Minnesota (grew up fishing Lake Superior at night with his father, who
taught him Polaris). Test and reconnaissance pilot for **Project Nightjar**, a
small, secret Navy program run out of a hangar at Anacostia. His aircraft: the
**XN-1 Nightjar**, a single-seat float scout with two electric motors driving
long, looped *helical* propellers (blades that curve back and join, like a
ribbon twisted on itself — what we would now call toroidal propellers) and a
bank of **silver-zinc cells** (a real 1930s–40s chemistry, Henri André's,
used in wartime torpedoes; far beyond anything else flying). Silent: no
exhaust, no prop buzz. Built for one thing: to glide in at first light and
photograph what the enemy had, without being heard.

His mission (12–13 October 1944): launched from a seaplane tender, the
fictional **USS Tolland Bay**, slipped in through the Bashi Channel by night to
thirty-five miles south-west of Takao (the Nightjar's hundred-mile range
allows nothing further off; review fix), to photograph Takao harbour and
the airfields of southern Formosa at dawn, the morning Halsey's carriers
opened the **Formosa air battle** (real: 12–16 October 1944), nine days
after the Joint Chiefs set aside **Operation Causeway**, the planned invasion
of Formosa, in favour of Luzon and then Okinawa (real: the directive of 3
October 1944). The planners still wanted the pictures; nobody yet knew the
plan was dead for good. He got his
photographs. A typhoon caught him on the way back; he fought it south and east
for hours, burned through his charge, and put down beside this islet on the
last of it. He got her into the sea cave on a high tide and never got her out.

He lived on the island about five months (October 1944 – March 1945). He tried
to recharge her: he rigged the spare motor as a dynamo on a windmill (the
first gale broke it). The lava tube at the back of the cave was his way in and
out from the first week (it comes out in the fern skylight on the flank; the
rubble that chokes it now fell later, as the mountain woke). In January he
found the side passage off it to the chamber and the dead vent: "a chimney where this mountain used to breathe, cold as a
church." He knew a motor turned backwards is a generator (true, and these are
DC machines, so no rectifier is needed: true). He wrote: *if this mountain
had a breath of fire left in it, steam would turn the dynamo, and I would be
home for June's first birthday.* It had none. He died of fever in March 1945
(note his symptoms soberly: fever, then weakness), in the cockpit, with the
journal in his hands. He named the island **Lazarus Rock**, "because something
here ought to get up and walk, and it isn't going to be me."

His wife was **Ruth**; his daughter **June** was born September 1944, after he
deployed; he never met her. The last pages of the journal are a letter to her.
June Marsh is alive in 2026, 82, in Duluth. The epilogue gets the letter to
her.

**Why secrecy:** in July–November 1944 three American B-29s made emergency
landings in the Soviet Far East and were kept; the Soviets copied them rivet
for rivet as the Tupolev Tu-4 (real). After Nightjar was lost, the Navy buried
the program for fear it had been captured. In 2026 a perfectly preserved
silent electric aircraft of 1944 is still worth a great deal to anyone
studying quiet propulsion. You do not want it landing in anyone's hands but
your own country's (and its allies'). This is the reason the heading matters.

**Now, around you (what the castaway knows and the chart confirms):**

- South-west, **214° true, 75 nm**: Santa Ana, Cagayan, at the north-east tip
  of Luzon: Port San Vicente and **Camilo Osias Naval Base**, a Philippine
  Navy base that is one of the EDCA sites where US forces work alongside the
  Philippines (real, named 2023). **The right answer.** With the monsoon
  behind you, it is the easy flight.
- North-west, 321°, about 185 nm: southern Taiwan, across the Bashi Channel,
  where the PLA exercise is running. Beyond the Nightjar's range (and the
  monsoon, from the north-east, is on the right beam on that heading, not a
  headwind: it only pushes you off line to the south-west), and the wrong place to arrive unannounced in an unidentified aircraft.
  **Wrong: intercepted, warning shots, turn back.**
- Due west, 270°: the latitude runs north of Luzon's coast; you pass over
  empty sea and scattered islets with no runway and no light and out towards
  the South China Sea. **Wrong: lost over the sea, turn back.**
- East: the open Philippine Sea, nothing for well over a thousand miles.
  **Wrong: lost, turn back.**

**The Nightjar's range:** "about a hundred nautical miles in still air, at
ninety knots, on a full charge" (the journal). Into a 20-knot wind it is far
less; with it behind you, more.

**Weather:** December, the northeast monsoon (*amihan*): a steady, cool wind
from the north-east nearly every day, showers, and squall lines. Sea level
lows around 20 °C, highs 26–27 °C. That is not cold on a chart, and the text
should say so: soaked through, in a 20-knot wind, at night, the body gets
dangerously cold anyway (wind chill on wet skin; real). The heights (the
volcano rises to about 1,100 m) are several degrees colder and always windy.

**Stars (December, 19.5° N):** Polaris stands 19½° above the northern horizon
(its altitude is your latitude, within a degree: true). Orion is high in the
south in the evening. The Southern Cross rises low over the southern sea
before dawn (from 19.5° N it clears the horizon by a few degrees: true). The
pilot noted the Cross in October; you see it in December's small hours.

**The longitude rule (from the pilot's navigation notes):** the sun crosses
the meridian four minutes earlier for every degree of longitude east of your
clock's zone meridian. Your watch keeps UTC+8, zone meridian 120° E. After the
almanac's small correction for the week (the equation of time, which the 1944
Air Almanac in the plane gives), your noon shadow is shortest at **11:48:24 by
your watch** — round it to **11 minutes 36 seconds early → 2.9° east of 120°
→ 122.9° E**. In play, keep the arithmetic simple: present it as "the sun's
noon, corrected, falls **11½ minutes** before twelve by your watch", and the
answer choice is 122.9° E (wrong choices: 117.1° E — subtracting instead of
adding; 125.8° E; 120.0° E).

**Latitude:** the bubble octant puts Polaris at 19½° → 19.5° N. Wrong choices:
70.5° N (90 minus the reading), 9.75° N, "can't tell without the date".

## Flying, done right

The flight fights are tempo combat against the sea, the air and the water,
not against a creature. The player's **answers** (defense moves) come from an
item, **the Nightjar's controls** (`nightjar-controls`), given and equipped
when you climb into the cockpit and taken away when you climb out. The same
five answers serve all three flight fights, so a player who learns them on
the takeoff is better in the storm and best on the landing (MACE's combat
promise: skill transfers).

| Answer (move id) | Name | Type | What it is |
|---|---|---|---|
| `aileron-left` | Left aileron | `aileron-left` | Stick left: left wing down, right wing up. |
| `aileron-right` | Right aileron | `aileron-right` | Stick right. |
| `ease-back` | Ease back | `ease-back` | Stick gently back: nose up. |
| `nose-down` | Nose down | `nose-down` | Stick forward: nose down. |
| `hold-her-steady` | Hold her steady | `hold-steady` | The damage-dealing answer (like `strike`): power on, hold the attitude, keep going. Beats the feints and is how you make progress. |

The physics the tells must respect:

- **Crosswind on a water takeoff or landing:** hold aileron *into* the wind
  (wind from the left: left aileron), or the upwind wing lifts and the
  downwind float digs in.
- **A gust lifts the right wing** (the plane rolls left): right aileron to
  bring it down. A gust lifts the left wing: left aileron.
- **Float takeoff:** the floats plough, then climb "onto the step" and plane.
  Nose digging into a swell: ease back. **Porpoising** (the floats bouncing,
  nose see-sawing): nose down (ease forward), not back. **Feeling light before
  flying speed** (the feint): do not pull up — it would stall and slam back
  down — hold her steady and let the speed build. Nightjar lifts off at about
  55 knots.
- **Downdraft** in a storm (nose drops, altimeter unwinds): ease back.
  **Updraft** (balloons up, airspeed bleeding off): nose down. **Lightning
  dazzle / vertigo** (the feint: the horizon seems to tilt but the
  instruments say level): hold her steady, trust the instruments.
- **Landing:** steep and fast, water rushing up: ease back (flare).
  **Ballooning** (flared too high, speed bleeding off): nose down a touch.
  Crosswind drift on the approach: aileron into the wind. **Glassy-water
  illusion** (the feint: flat water hides the height): hold her steady, hold
  the attitude and let her settle.

The raft fight (the breakers) works the same way with a paddle
(`bamboo-paddle`) that grants three answers: `bow-into-it` (meet a breaker
square), `lean-and-brace` (a wave from the side), and `paddle-hard` (the
damage-dealing answer: in a lull, drive through the gap).

The python is a real fight. The spear grants `strike` and a `thrust`-type
answer; the player's own profile gives `dodge` and `jump`. Python moves:
`python-strike` (a lunge; beaten by `dodge`), `python-coil` (a grapple; beaten
by `strike`, the interrupt), `python-lash` (a tail sweep; beaten by `jump`),
and a feint (`python-sway`, the head weaving; beaten by `strike`). Without the
spear the player has only bare hands or the pocketknife's tiny reach and
damage, and loses — on purpose, and without dying.

## The map

Two regions: `the-shore` (sea level) and `the-heights` (elevation, colder,
always windy). One climate, `amihan`. Positions are for the map view; north is
up (negative y). The island runs south-west (the lee, calm) to north-east (the
windward side, cliffs and the volcano). Exits use short routes (1–3 ticks).

| id | Name | Region | Act | Notes |
|---|---|---|---|---|
| `driftwood-cove` | Driftwood Cove | shore | I | Start. Lee beach, driftwood. The first camp. |
| `tide-shelf` | The Tide Shelf | shore | I/II | Black rock, pools, crabs; the **oyster bed** shows at low tide. |
| `palm-grove` | The Palm Grove | shore | I | Husks, fronds, vines, a broken bough. |
| `the-freshet` | The Freshet | shore | II | A stream off the mountain: fresh water, a clay bank. |
| `lagoon-beach` | Lagoon Beach | shore | II | A reef-sheltered lagoon on the east side; where the raft is built and launched. |
| `swamp-edge` | The Swamp Edge | shore | II | Mangrove and mud; bamboo seen beyond. |
| `bamboo-swamp` | The Bamboo Swamp | shore | II | The python's ground. Bamboo, rattan, resin trees. Reached through the edge. |
| `the-saddle` | The Saddle | heights | II | The ridge between the lee and the windward side. Cold and windy; the cape matters from here on. |
| `cliff-top` | The Cliff Top | heights | II | Windward cliffs. Look down: a sea cave at the base, a glint of metal. No way down. |
| `volcano-flank` | The Volcano's Flank | heights | II/IV | Steam, sulphur, warm ground, ash. Omens. The clear-sky place for stars, and level ground for the noon shadow. |
| `sea-cave` | The Sea Cave | shore (sheltered) | III | Only by raft at first. The Nightjar on a shingle shelf. |
| `lava-tube` | The Lava Tube | heights (sheltered) | III | Climbs from the back of the cave. |
| `vent-chamber` | The Vent Chamber | heights (sheltered) | III | The pilot's dead vent, now roaring. Where the generator is built. |
| `fern-skylight` | The Fern Skylight | heights | III | The upper mouth of the tube, choked with rubble and fern; cleared from inside, it joins the tube to the volcano's flank (no more rafting). |

Edges: cove–tide-shelf, cove–palm-grove, palm-grove–the-freshet,
the-freshet–the-saddle, tide-shelf–lagoon-beach, lagoon-beach–swamp-edge,
swamp-edge–bamboo-swamp, the-saddle–cliff-top, the-saddle–volcano-flank,
volcano-flank–fern-skylight (only once cleared), fern-skylight–lava-tube,
lava-tube–vent-chamber, lava-tube–sea-cave, lagoon-beach→sea-cave (only by
raft, after the breakers are beaten; the fight is the way in).

## Ids that cross acts (fixed; use exactly these)

Items: `pocketknife`, `wet-shirt`, `dive-watch`, `dry-twig`, `driftwood-limb`,
`green-limb`, `dry-husk`, `dry-grass`, `palm-frond`, `vine`, `flint-nodule`,
`beach-cobble`, `crab`, `roast-crab`, `oyster`, `tinder-bundle`, `cloth-strip`,
`sharp-chip`, `bamboo-pole`, `rattan`, `tree-resin`, `clay`, `palm-cape`
(worn: protects cold/wet/windy), `fire-hardened-spear`, `bamboo-paddle`,
`pilots-journal`, `tool-roll` (the Nightjar's tool kit: wrench, tin snips,
pliers), `spare-motor`, `antenna-wire`, `turbine-wheel`, `bamboo-nozzle`,
`bubble-octant`, `chart-case` (the 1944 chart and Air Almanac),
`shadow-stick`, `nightjar-controls`.

Fixtures: `driftwood-heap`, `husk-litter`, `fallen-fronds`, `hanging-vines`,
`broken-bough`, `tidal-rocks`, `oyster-bed`, `dry-grass-tuft`, `stream-pool`,
`clay-bank`, the fire stages (`smouldering-tinder`, `spent-tinder`,
`small-flame`, `dead-embers`, `campfire`, `embers`, `doused-fire`),
`lean-to`, `bamboo-stand`, `rattan-tangle`, `resin-tree`, `the-python`
(actor), `raft` (placed fixture at lagoon-beach), `the-nightjar` (fixture in
the sea cave), `pilots-remains`, `windmill-rig` (the pilot's broken
windmill with the spare motor), `rubble-choke`, `steam-vent`,
`steam-generator` (placed), `the-breakers` (actor),
`the-takeoff-run`, `the-squall-line`, `the-landing` (actors, the flight
fights).

Quests (each `onComplete` starts the next with `advanceQuest`): 
`the-first-night` (I) → `the-lay-of-the-land` (II) → `a-way-round` (II) →
`the-nightjar` (III) → `fire-in-the-mountain` (III) → `where-in-the-world`
(IV) → `the-last-flight` (IV). Win: `{questComplete: the-last-flight}`.

Flags (on `player`): `saw-the-cave`, `python-beaten`, `breakers-beaten`,
`read-the-journal`, `skylight-cleared`, `float-patched`, `batteries-charged`,
`knows-latitude`, `knows-longitude`, `position-plotted`, `heading-chosen`,
`volcano-erupted`. A flag per wrong heading tried is fine.

The volcano: pressure event `the-mountain-wakes`, scope region, both regions,
`latestDay: 20` (rate tuned so it erupts on day 19–20), omens rising through the game (warm
ground, sulphur, tremors, ash fall, a glow at night, the sea steaming at the
cliff foot), `imminent` on the last day, `onset` sets `volcano-erupted`; the
game's `loseConditions` include that flag. Its `onLose` scene is the eruption.

The tide: there is no tide engine, so it is a rule over the clock, written
once and reused: low water lasts 5 ticks out of every 25 (a 12½-hour cycle,
drifting about half an hour later each day, as real tides do):
`{expr: "(world.tick - 10) % 25 < 5"}`. High water: `{expr: "(world.tick - 10)
% 25 >= 12 and (world.tick - 10) % 25 < 20"}`. Oysters only at low water;
the Nightjar can only be floated out of the cave at high water.

Night cold: every weather condition is tagged `cold` (the monsoon is a cool
wind), and the exposure hazard `cold` has `when: {dayPart: [night]}` so it
only bites after dark. The heights' weather is also `windy`; hazards:
`cold`, `wet`, `windy` (weight 0.5).
