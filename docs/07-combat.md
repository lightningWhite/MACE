# 7. Combat — Tempo Combat

## The design target

> "I'd like combat to be somewhat skill-based instead of pure chance... some way
> to make it feel like they're really doing good because they actually are good
> or improving."

The acceptance test for this whole system:

> **A player who has fought three trolls beats the fourth more reliably than a
> player who hasn't — with an identical character sheet.**

If that isn't true, the system has failed and should be redesigned. Everything
below exists to make it true.

## The core loop

Combat is a sequence of **exchanges**. Each exchange:

```
   1. TELL          The enemy telegraphs its next move.
                    "The troll heaves its club high over its head — it's
                    going to smash straight down."
                    ▸ move type: overhead   ▸ window: 7000ms   ▸ range: 3-6ft

   2. READ          You choose a response. The right response depends on
                    the move type — this is knowledge.
                    [P]arry [D]odge [B]lock [S]trike [R]ecover [F]lee [Br(e)ad]

   3. TIME & CLOSE  When you commit matters, and so does where you're
                    standing — both ride on the same answer. Early is
                    hesitant, late is too late; too far out and a `strike`
                    can't reach at all.

   4. RESOLVE       read correctness × timing precision × range × stats × gear
                    → damage dealt, damage taken, stamina spent, momentum
```

Two axes of skill, and they're genuinely different: **knowing** what beats an
overhead (learnable, permanent, transfers between fights) and **executing** it
under a deadline (practiced, per-fight). Both must matter; neither alone should
be sufficient.

## Reads — the knowledge layer

Moves have a `type`; defenses counter specific types. The counter matrix is
**content, not engine code**, so a sci-fi pack can define entirely different
verbs.

| Enemy move type | Beaten by | Bad answer |
|---|---|---|
| `overhead` (slow, huge) | `dodge` | `block` — it goes through your guard |
| `slash` (wide) | `block` | `dodge` — too wide to step out of |
| `thrust` (fast, precise) | `parry` | `block` — a straight edge slips it |
| `sweep` (low) | `jump` / `dodge` | `parry` — nothing to parry |
| `grapple` | `strike` (interrupt) | any defense — you get grabbed |
| `feint` | *any defense wastes stamina*; correct answer is `strike` | committing to a defense |

Four outcomes per exchange:

| Read | Timing | Result |
|---|---|---|
| Correct | Good | **Counter.** No damage taken, momentum up, an opening for a free strike. |
| Correct | Poor | **Absorbed.** Reduced damage, stamina cost, no opening. |
| Wrong | Good | **Glancing.** Partial damage — good reflexes salvage a bad read. |
| Wrong | Poor | **Clean hit.** Full damage, momentum lost. |

The player learns the matrix in five minutes and then spends the rest of the game
learning *enemies*, which is where the depth is.

## Patterns — the thing you actually learn

An enemy without a pattern is noise, and noise can't be learned. Every combat
profile has weighted **sequences**:

```yaml
- id: bridge-troll-profile
  moves: [club-overhead, club-sweep, troll-grab, troll-roar]
  aggression: 0.7
  feintChance: 0.1
  tellClarity: 0.8
  patterns:
    - sequence: [club-overhead, club-overhead, club-sweep]
      weight: 50
    - sequence: [troll-roar, club-sweep, troll-grab]
      weight: 30
    - sequence: [club-sweep, club-overhead]
      weight: 20
  fleeThreshold: 0.15
  routText: "The troll drops its club and lumbers off into the fog."
```

When a foe's vital pool falls below `fleeThreshold` it breaks and leaves the
fight alive (a *rout*). The engine says so with a `combat.routed` event whose
`text` is the profile's optional `routText` (null if the author wrote none, in
which case front-ends say "<name> breaks and runs."). When the fight ends,
`combat.end.fates` lists every enemy as `fell`, `fled` or `standing`, so a
front-end never has to guess whether the foes it stopped seeing are dead.
Content that follows a fight (`onWin` scenes) must not assume every foe died:
a routed foe is not a corpse.

The engine picks a pattern, plays it out, then picks another. So a troll really
does have habits: it likes to swing twice high then go low. A player who notices
that wins. That is the entire point.

`feintChance` and `tellClarity` are the difficulty dials — a veteran duelist
feints often and telegraphs faintly, and beating one feels earned.

## Timing — the execution layer

The windup window is `move.windupMs`, adjusted by the defender:

```
window   = move.windupMs × (1 + (defender.speed - 50) / 200) × difficultyScale
ideal    = 0.75 × window          # the sweet spot sits late — you must hold nerve
precision = clamp(1 - |t_input - ideal| / (0.5 × window), 0, 1)
```

A speed-70 defender facing a 7000 ms overhead gets 7700 ms. Stats widen the door;
the player still has to walk through it. This is the specific mechanism by which
**character growth and player growth both matter without either making the other
irrelevant** — and it's why stats can never be enough on their own.

`difficultyScale` is where familiarity lands: a character who has read this
profile forty times gets a window 20% wider, which is the character learning
trolls alongside the player.

`combat.begin` also introduces each combatant: its entity `description` and
the display name of the weapon it wields (`wielding`), both read from content
and null when there is none, so a front-end can say who the player faces.

The same familiarity gates what `combat.begin` says about an opponent's
stats, so a player learns an enemy's numbers the same way they learn its
patterns. A stranger's `strength`/`speed` are never shown, the same as
today; once the reader's own fighter has faced this profile before, a
qualitative read appears ("Hits hard.", "Quick."), sharpening to the exact
numbers once the profile is fully known. Showing every opponent's exact
stats immediately was considered and rejected — it would hand away the
numbers this document spends its whole first half arguing should be earned,
not given.

Committing *after* the window is not a slow answer, it is no answer:
`precision` is zero and the outcome is whatever a wrong read timed badly gets.
Late is late.

The arithmetic runs on integer milliseconds down to a single division, because
an exchange that resolves one way in Python and another in a browser is not an
exchange anybody can balance. Elapsed times are quantized to 10 ms before
anything looks at them, so two machines reading 812 ms and 814 ms agree
(ADR-0004).

Front-ends express the same window differently:

- **PWA:** a shrinking bar with a highlighted sweet zone. Direct, readable,
  learnable.
- **CLI:** the tell prints, a key is read with a monotonic deadline, precision is
  computed from elapsed time. Works in a plain terminal.

Both send the same `combat.input {response, elapsedMs}` action. The engine never
sees a UI, and it never measures anything: the front-end writes what it measured
into the action log and the engine quantizes the recorded number, so a replay
resolves against what was written down rather than against a fresh measurement.

Where a terminal cannot be put in raw mode — a pipe, a recorded session — the
CLI says so and drops to the untimed presentation. A window that is secretly
unfair is worse than no window, and it is the exact failure this system exists
to avoid.

Reaching into your pack is a response like any other: `use:<item>` spends the
exchange, so the move that was coming lands with nobody answering it. That is
what makes the healing draught a decision about *when* rather than a button —
you buy the hitpoints with a hit, and taking one at the wrong moment is how a
fight is lost. It is the same price an order costs, for the same reason.

## Range — closing, holding, and giving ground

Distance is the third thing an exchange resolves against, alongside reading
and timing. It exists so a bow and a sword are actually different weapons
instead of the same swing with a different damage band, and so "get in
close" or "back off" is a decision rather than flavor text ([ADR-0010](decisions/0010-linear-range-in-combat.md)).

Every combatant sits at a `position` in feet along one shared line; the
distance to any other combatant is just the difference. There is no grid,
no facing, no second dimension — deliberately: a full tactical grid was
already weighed and rejected for tempo combat ([ADR-0006](decisions/0006-tempo-combat.md)),
and a single scalar keeps that promise while still making a bow feel
nothing like a dagger.

A fight opens at the edge of whatever the player has armed: the far side of
their weapon's own sweet spot (`sweetMax`, not the harder `max` — starting at
the point a weapon is already down to zero effectiveness would waste
everyone's first exchange). A bow-wielder opens a fight well clear of a
troll's reach; a dagger-wielder opens already close. Nothing about an
unranged weapon changes — its melee default's `sweetMax` sits inside its own
sweet spot, so a fight where nobody has touched `range` still opens exactly
where it always has.

That assumes the player saw it coming. `startCombat: {surprise: true}` skips
weapon-based positioning and opens at melee distance regardless of what's
armed — an ambush doesn't wait for a bow to come up. It changes only where
the fight opens; it is not a free hit or an unanswerable first exchange, both
of which are their own, larger design question this doesn't take on.

A road's own `combat:` encounters get the identical field —
`combat: {against: [...], surprise: true}` in an encounter table entry —
wired through to the same place `startCombat` reaches. It defaults to
`false`: unlike a scene's deliberate `startCombat`, a road encounter might
just as well be bandits blocking the way that the player saw coming, not
wolves out of the brush.

Range is `{min, max, sweetMin, sweetMax}` in feet, and it lives wherever
`damage` already lives for that move — no new rule, just extending the one
`fight.py` already has:

- **Attack moves carry it directly**, next to their `damage`. `club-overhead`,
  `sword-thrust`, and `bite` already have no weapon item behind them in the
  shipped packs — they *are* the weapon, as content — so a troll's sweep and
  a wolf's lunge simply get one more field:

  ```yaml
  - id: club-overhead
    type: overhead
    range: {min: 3, max: 6, sweetMin: 3.5, sweetMax: 5}
    damage: {min: 9, max: 15, type: bludgeon}
    ...
  ```

- **`strike`** — the player's only source of damage, since a playable
  character has defenses and nothing else ([ADR-0008](decisions/0008-the-player-answers.md))
  — is one generic move every profile shares verbatim, and its damage was
  never on the move to begin with: it's `Fighter.weapon_damage`, resolved
  fresh each exchange from whatever's equipped, falling back to a bare-hands
  constant (`UNARMED`) when nothing is. Range follows the identical wire: a
  new `Fighter.weapon_range`, sourced from the equipped item's own `range`
  and falling back to `UNARMED_RANGE` — hands as the default weapon, which
  the engine already does for damage and now does for range too.

  ```yaml
  - id: hunting-bow
    kind: item
    item:
      equip_slot: mainHand
      range: {min: 10, max: 80, sweetMin: 20, sweetMax: 40}
      damage: {min: 4, max: 9, type: pierce}
      moves: [strike]

  - id: dagger
    kind: item
    item:
      equip_slot: mainHand
      range: {min: 1, max: 3, sweetMin: 1.5, sweetMax: 2.5}
      damage: {min: 2, max: 5, type: pierce}
      moves: [parry, strike]
  ```

  A bow's `range` says the weapon itself is ranged — nothing about equipping
  one can be used at 2 ft, because `strike` has no range of its own to
  override it with. (Range doesn't stack the way `strike`'s small bonus
  damage stacks on top of `weapon_damage`: it's one effective band per
  exchange, sourced from whatever's in hand, not two bands combined.)

Outside `[min, max]` the move cannot be attempted at all. Inside it,
effectiveness ramps from 0 at the outer edge to 1.0 across `[sweetMin,
sweetMax]` — the identical clamp shape `precision` already uses for timing:

```
rangeFactor = 1.0                                              if sweetMin ≤ d ≤ sweetMax
            = clamp((d - min) / (sweetMin - min), 0, 1)          if d < sweetMin
            = clamp((max - d) / (max - sweetMax), 0, 1)          if d > sweetMax
```

`rangeFactor` multiplies into resolution alongside `precision`, so a called
shot at the very edge of a bow's range behaves the way a late-committed parry
already does: it can still land, just for less.

Nothing lives on the profile — range is what a move already is (an attack's
own reach, or whatever's equipped for `strike`), and a profile is
temperament, not gear. A duelist's thrust (3–5 ft) and kick (0–2 ft) are
already two different attack moves with their own `damage`; a profile's
`patterns` already teach the player when an enemy needs to close distance
before it can throw one — a pattern that sequences a melee move after a
ranged one now implicitly requires the enemy to close first.

Two things fall out of range riding on `strike` and on attack moves this way:

- **A ranged-only loadout can get stuck, on purpose.** A bow-wielder grappled
  at 2 ft can't `strike` back at all — nothing the bow grants reaches that
  close, and unlike the `ammo: 0` case there's no fallback weapon underneath
  it, because they're still holding the bow. Getting out of that is what
  [switching weapons mid-fight](#reusable-limited-and-gone) is for: spend the
  exchange, draw the dagger. A loadout with no close-range answer at all is a
  real cost of that loadout, not something the engine quietly patches over.
- **A ranged enemy can kite — bounded by the same effort pool everything
  else spends.** An archer whose sweet spot is 20–40 ft now has a real
  reason to retreat instead of standing still, and footwork in `_close_in`
  costs `MOVE_COST` of the mover's own effort pool, charged outright, on top
  of what its [attacks cost](#resources--why-you-cant-just-spam). A kiter
  that never gets answered is a one-way drain: it runs dry, stands, and
  stops to catch its breath — the same beat, and the same line, as an
  attacker too [winded to swing](#a-winded-attacker-stops-and-gives-you-an-opening)
  — before it can afford to run again. `RECOVER_REGEN` outstrips
  `MOVE_COST`, so one rest refills enough for several more retreats: this
  throttles kiting into a running-and-resting rhythm rather than forbidding
  it, and it's the standing beats that let a pursuer close the gap for good.

### Moving is part of the answer, not a separate turn

`combat.input` carries an optional `moveBy` — signed feet, positive to close
the distance, negative to open it — alongside the existing `response` and
`elapsedMs`. It resolves in the *same* exchange as whatever was chosen: you
step in while you parry, or back off while you strike. There is no separate
"move" response competing for the turn, because footwork that costs its own
exchange stopped feeling like fighting and started feeling like a chore —
folding it into the answer already being given is what keeps a fight feeling
like one continuous motion.

How far you can move is bounded by speed, with the same shape the timing
window already uses:

```
maxStep = BASE_STEP × (1 + (mover.speed - 50) / 200)
```

Footwork also isn't free: a defender's own `moveBy` costs `MOVE_COST` of
their effort pool, prorated to how far they actually went — a one-foot nudge
barely registers, moving the full step every exchange adds up, the same
"why you can't just spam" the [resources](#resources-why-you-cant-just-spam)
section already covers for every other response.

Enemies move the same way on their own meter turns: when an enemy's meter
fills and the move it drew is either out of reach altogether or would land
for less than `FOOTWORK_BELOW` (0.5) of its full effect at the current
distance, that turn is spent walking toward the move's sweet band instead of
telegraphing — narrated, not silent ("The troll closes the distance."). This
is the existing per-combatant meter ([multi-combatant fights](#multi-combatant-fights)),
now sometimes producing a movement beat instead of a tell, not a second race
([ADR-0016](decisions/0016-enemy-footwork-into-the-sweet-band.md)).

The second half of that rule is what stops a short-reach enemy being harmless.
A fight opens at the player's weapon `sweetMax`, so a wolf's `bite` (sweet
0.5–2.5 ft) against a 3.5 ft hook sits at a third of its effect; before
ADR-0016 it would swing for that forever, because only a move *strictly*
outside `[min, max]` counted as unreachable. Footwork toward a reachable-but-weak
move stops at the sweet band's midpoint rather than at full speed, so a short
step cannot overshoot into the weak band on the far side and oscillate; an
out-of-reach move still moves at full speed. A move already in its sweet
band never spends a beat on footwork.

**A retreating player cannot pin an enemy for free.** Each follow-up costs the
enemy the same `MOVE_COST` the player paid to step (the player's cost is
prorated by distance, the enemy's is flat, so over a full step they are
equal), at the same speed clamp, and the enemy still telegraphs on the very
next beat once it has closed. What bounds a chase is the pool: the enemy pays
for its steps *and* its swings, and when it can't afford either it stops to
catch its breath, which is the player's opening. Retreating every exchange
therefore buys one exchange of distance at a time and ends with the enemy
winded, not with the enemy stuck at the edge of its band.

`auto` mode's own defender — whoever's answering without a keypress, which
is the player in a fully-`auto` fight and an ally answering on its own in
any mode — moves the same corrective way: only when its own weapon genuinely
can't reach, never to chase the sweet spot every exchange. `auto` stays a
stats-only baseline, not a second player.

### Reusable, limited, and gone

Not every weapon answers twice. `item.ammo` counts uses: `null` is a sword —
unlimited. A number counts down each time `weapon_damage`/`weapon_range`
resolves against that item; a thrown rock is `ammo: 1`, and at zero
`fighter_for`'s gear lookup passes over it, back down to `UNARMED`/
`UNARMED_RANGE` (or the next item held, if slots allow more than one). A
thrown rock is otherwise an ordinary weapon in content terms — it grants
`strike` like a dagger does, it just runs out:

```yaml
- id: skipping-stone
  kind: item
  name: "Fist-sized Rock"
  item:
    equip_slot: mainHand
    ammo: 1
    range: {min: 5, max: 30, sweetMin: 10, sweetMax: 20}
    damage: {min: 2, max: 5, type: blunt}
    moves: [strike]
```

Picking a spent rock back up mid-fight is a world interaction, not a combat
one — it's an item on the ground, handled the way picking up anything else
is, not a new piece of exchange machinery.

**Switching weapons mid-fight is new engine surface, not a reuse of
something that already exists.** `use:<item>` today only covers items with a
`use` block — potions, not equipment. This adds a parallel `equip:<item>`
response, offered only when the inventory holds another weapon-kind item,
costing the exchange the same way `use:<item>` already does: the move that
was coming lands unanswered. It's the actual fix for "my ranged weapon got
closed on" — not a hardcoded fallback, a real decision that costs a beat.

## Combat states and fight-scoped modifiers

Items and moves can change a fight without touching the character sheet, and
without outliving the fight. Everything here is an ordinary effect
([03 § Effects](03-content-model.md#effects)), so it works from an item's `use`
block (the exchange it costs is the usual `use:` price) and from a move's
`effects`.

**Fight-scoped modifiers.** `applyModifier` takes `exchanges: N` instead of
`ticks: N`. Fights happen inside a tick and never move the clock, so a
tick-timed modifier applied mid-fight never runs down until the fight is long
over; an `exchanges` modifier counts down once per resolved exchange and is
removed when the fight ends, whatever it had left. It counts the exchange it
was applied in: from an item (applied before the exchange resolves) `exchanges:
2` covers the spent exchange and the next; a move's `effects` run after that
exchange's damage was worked out, so there the first exchange it covers is the
next one. `stacks: false` makes a same-`label`, same-stat modifier on the same
actor *replace* the old one, so a move that saps strength every time it lands
refreshes the sap instead of compounding it; with the default `stacks: true`
they add up. `clearModifier: {label}` removes every modifier with a label from
an actor, player by default. Exactly one of `ticks` and `exchanges` is
required, and `exchanges` only works while a fight is on.

**Combat states.** `combatState: {state, exchanges, actor?}` puts one of three
engine-defined states on a fighter. They are not stats, and they live on the
fight's combatant, so they cannot outlast it.

| State | Effect |
|---|---|
| `obscured` | Every blow aimed at the actor has a 50% chance (`OBSCURED_MISS`) to miss outright and do nothing. The roll is drawn on its own seeded stream, `combat.<id>.obscured`, only when there is a blow to turn aside, so adding the state to a fight shifts no other roll in it. It applies both ways: an obscured enemy turns aside the player's counter, press and strike too. |
| `warded` | Damage the actor takes is multiplied by 0.5 (`WARDED_DAMAGE`), whoever dealt it. |
| `hastened` | The actor's reaction windows are 1.5x as long (`HASTENED_SPEED`), the same lever speed pulls, pulled harder. For an engine-played enemy, which answers nobody, the same factor speeds its action meter instead. |

A state lasts `exchanges` exchanges counting the one it was applied in, and ends
with the fight. Reapplying one refreshes it. The engine tells the front-end
about every state with a `combat.state` event: `phase: begin` (with
`exchanges`) when it lands, `trigger` when an `obscured` combatant had a blow
turned aside, and `end` when it lapses or the fight does. The CLI prints a line
for each; the web client adds one to the fight's transcript.

```yaml
- id: smoke-bomb
  kind: item
  name: "Smoke Bomb"
  item:
    use:
      consumed: true
      effects:
        - {combatState: {actor: player, state: obscured, exchanges: 3}}
```

## Offensive spells

An item's `use` effects can reach the other side of the fight. `actor: opponent`
(accepted wherever an effect takes an `actor`) means the enemy currently
telegraphing at the player or, with none winding up, the first enemy still
standing; outside a fight it names nothing and the effect fails. A `damage`
effect that empties the vital pool of whoever it hits marks them defeated
through the same path a landed blow takes, so an item can finish an enemy and
the fight ends in the usual way (`won`, spoils and all). Since using an item
costs the exchange, a spell that doesn't kill still lets the blow it interrupted
land; one that does kill takes the blow with it:

```yaml
- id: fire-bolt
  kind: item
  name: "Scroll of Fire-bolt"
  item:
    use:
      consumed: true
      effects:
        - {damage: {actor: opponent, amount: 12, reason: "fire-bolt"}}
```

## Worn gear and artifacts

Any item with an `equipSlot` can be equipped — weapons and worn gear alike. The
slot name is the author's (`mainHand`, `body`, `finger`, `neck`...); an item
takes its slot and whatever was in it goes back to the pack. Two items may share
a slot (that is how one ring replaces another).

**Out of a fight**, the menu offers "Wield X" (an item with `damage`) or "Wear X"
(anything else) for each equippable item in the pack, and "Take off X" for each
worn one, after the "Use X" options. They cost nothing and no tick. A scene can
dress someone too: `equip: {item}` / `unequip: {slot|item}`.

**In a fight**, `equip:<item>` (labelled "Wield X" / "Put on X") and
`unequip:<item>` ("Take off X") are responses. They are priced like `use:`: the
exchange is spent and the move that was coming lands unanswered — but against
the gear as it now is, so a ring of shadows put on in response to a troll's
windup already gives that blow its 50% chance to miss.

**What gear does.**

- `armor` is summed over everything equipped and taken off every blow. Only an
  item with `damage` can be the weapon (the first by slot order); a mail shirt
  never replaces the sword's damage or range. Worn gear's `moves` (a shield's
  `block`) are granted too.
- `worn.modify` holds stat modifiers for as long as the item is equipped. They
  are ordinary modifiers sourced `worn:<item id>`, added on equip and removed on
  unequip; they persist in saves and also apply to NPCs that start with the item
  in `equipment`.
- `worn.states` lists combat states active for the *whole* of any fight while
  the item is worn, with no exchange count and no lapse. They are derived from
  what is equipped each time a fighter is built, nothing is stored, so putting
  the item on mid-fight starts the state at once and taking it off ends it. A
  timed `combatState` of the same name simply overlaps; the state is on while
  either holds. `obscured`'s misses use the same `combat.<id>.obscured` stream,
  so replays stay byte-identical.
- A fight begins with a `combat.state` `begin` event, `exchanges: 0` (meaning
  "while worn"), for each worn state; equipping or unequipping mid-fight emits
  `begin`/`end`. Front-ends read `exchanges: 0` as "is obscured." with no length.

Example: the mail shirt and ring of shadows in [04 § WornEffects](04-schema-reference.md#worneffects).

## Resources — why you can't just spam

**Stamina** (`effortPool`) is spent by every action, **by whoever takes it** —
the player and the monster draw on the same kind of pool. Attacks cost most,
defenses cost by weight (blocking a heavy overhead is expensive, dodging is
cheap but has a recovery window), and a *wrong* defense costs extra. Stamina
regenerates slowly between exchanges and faster if you spend an exchange doing
nothing.

**Attacks cost the attacker.** When a combatant — enemy or ally — telegraphs a
move it is charged the move's `cost` from its own effort pool, feints
included (a feint's cost is just small). Each time it acts it also regains
`PASSIVE_REGEN` of its pool, the same 5% a defender gets back per exchange, so
it drains gradually instead of falling off a cliff. This is the same in every
mode: `reflex`, `tactical` and `auto` all run the one loop. A fighter that has
no effort pool at all (a stat block that never declared one) pays nothing and
never tires, and a move dearer than a fighter's whole pool is charged at the
pool's ceiling, so it is a move it can throw at full strength rather than one
it can never throw. A player who watches a troll swing for the tenth time
without it ever flagging is watching a monster that cheats; this is what stops
that.

### A winded attacker stops, and gives you an opening

If a fighter cannot afford the move it drew, **it does not swing.** The drawn
move is put back — the pattern step is not consumed, so the same move is what
comes next once it has rested, and patterns stay learnable — and the beat is
spent catching its breath (`RECOVER_REGEN` of its pool, the same beat
`_close_in` spends when it cannot afford to move). The line saying so comes from
the profile's optional `windedText` (*"The troll leans on its club, heaving for
breath."*); without one the engine says *"<name> stops to catch its breath."*.
The line is told **once per winded stretch**, on the beat the fighter runs out of
wind. A foe that needs two or three breathers is still winded on each, but the
news is not repeated. The mark clears when the foe swings while back above
`TIRED_BELOW` (the same line the tired hint uses), so a second stretch after a
real recovery says it again; a foe that never climbs back above it says the
line once per fight. In a tactical-mode opening the tell is a prompt, so it
keeps the authored line.

When it was an **enemy that was going to hit the player**, that pause is the
player's opening. They are offered a beat with two answers and **no clock, in
any mode** (it is a decision, not a reflex — no windup timer, no `elapsedMs`,
no footwork, no pause):

| Answer | What it does |
|---|---|
| **Press the attack** (`press`) | A free hit, dealt like a counter's opening: the same damage, the same momentum multiplier, the same criticals and ammunition use, and the player takes nothing. If their weapon cannot reach, they step into its range first, as far as speed allows. It counts as a correct read for the streak and the momentum ladder — noticing that the troll is out of breath *is* reading it — but it teaches no weapon skill and no familiarity, which are earned by answering an actual move. |
| **Catch your breath** (`recover`) | The player regains `RECOVER_REGEN` of their own pool (plus the ordinary `PASSIVE_REGEN`) and takes no blow. Streak and momentum stay where they were. |

Either way the exchange counts toward `MAX_EXCHANGES`. If the troll is still
short of breath after one rest it stops again, and another opening follows.

On the wire, the beat is a `combat.tell` with `opening: true` (`text` is the
winded line, `move` and `type` are empty, `windowMs` is 0) followed by a
`combat.responses` with `opening: true` and the options `press` and `recover`.
The player answers with an ordinary `combat.input`. It resolves as a
`combat.resolve` with `opening: true`, `move` empty, and `result` `counter`
(pressing) or `rest` (breathing). `press` is reserved, like `recover` and
`flee`: a defense may not use it as its `type`.

In `auto` mode the stand-in player presses unless it is itself winded — below
its cheapest defense — in which case it takes the breath. When an *ally* is
winded, or an enemy is winded while it was after an ally, nothing is offered:
the line is narrated and the fight carries on.

### Showing that something is tiring

The pause should never come out of nowhere:

- **A tired attacker winds up slower.** Below `TIRED_BELOW` (40%) of its pool,
  its windups run `TIRED_WINDUP` (×1.25) longer, so a flagging monster is easier
  to read and to answer — modestly, not a different fight.
- **The tell can say so.** A profile's optional `tiredText` (*"Its swings are
  getting heavier."*) is appended to the tell's prose on the first tell of
  each tired stretch — once, not on every tell while it stays tired, since the
  second time it is noise. Getting back above `TIRED_BELOW` clears it, so a
  second stretch says it again. Nothing else about the tell changes.
- **The view says so.** `combat.responses` carries `foes`: for each opponent
  still standing, its stamina as a share of its pool, whether it is `tired`
  (below `TIRED_BELOW`) and whether it is `winded` (cannot afford its cheapest
  attack — its next beat will be spent breathing). Front-ends mark the
  opponent; the engine only reports.

```yaml
combatProfiles:
  - id: bridge-troll-profile
    windedText: "The troll leans on its club, heaving for breath."
    tiredText: "Its swings are getting heavier."
```

Authoring note: a move's `cost` is now spent by whoever uses it, so it is the
dial for how soon something tires. A fighter should last roughly a fair fight
and a half before it stops — long enough that it only ever happens to a fight
that has gone on, short enough to happen at all.

A defense you cannot afford **staggers**: it fails automatically, whatever the
read and timing. The engine says so rather than leaving a player to wonder —
`combat.responses` carries each answer's `cost` and whether it is `affordable`
(plus `staminaMax`, so a front-end can show the pool as a fraction), and
`combat.resolve` carries `staggered` and `needed` ("Parry needs 8, you had 3").
`read` stays `wrong` for a staggered answer, since it did not answer the move;
`staggered` is what says why. A player may still press an unaffordable answer —
it is their choice — but every front-end marks it before they do.

**Getting stamina back — what a player is told.** Travel spends it (the road
costs a few points a leg). In a fight every exchange gives back 5% of the pool
passively, **Recover** gives back 28% but you take the blow, and food eaten
from the small row (bread, +6) restores it too. Between fights, "Rest a while"
gives some back for an hour or so and "Sleep until morning" restores the pools,
at any safe place that offers them. The fight UI turns the stamina meter amber
and reads "winded" as soon as any answer is out of reach, emphasises Recover
then, and the summary after a fight counts the answers that failed this way and
repeats this advice — adding that swinging tires an enemy too.

At zero stamina you can only stagger — defenses fail automatically. So combat has
a rhythm: pressure, recover, pressure. It stops being "press the right key
twenty times" and becomes pacing, which is a second, slower skill on top of the
per-exchange one — and the monster keeps the same rhythm, which is how you
learn when to push.

**Momentum** rewards streaks: each consecutive successful read multiplies damage
(1.0 → 1.15 → 1.3 → 1.5, capped) and grants openings. A clean hit taken resets it
to 1.0, a glance costs one step, and a right read timed late holds where it is.
Streaks are how a fight builds, and how a skilled player finishes a troll
in eight exchanges where a novice takes twenty-five and loses.

**Recovering** is a response like any other: you spend the exchange breathing,
take the blow that was coming, and get roughly a quarter of your effort pool
back. That is the pacing skill made concrete — it is a *choice to be hit*, and
knowing when to make it is the second, slower thing a player learns.

## Randomness — bounded, on purpose

Randomness exists only to keep fights from being solvable puzzles:

- Pattern selection (from the profile's weights)
- Feint occurrence (`feintChance`)
- Whether a telegraph is legible (`tellClarity`)
- The roll inside a move's own `damage` band — that band *is* the variance, and
  nothing multiplies another wobble on top of it
- Critical openings (~5%, scaled by momentum)

**Nothing rolls to decide whether your read was correct or your timing was good.**
Those are pure functions of the player's input — `outcome_of(correct, precision)`
has nowhere to put a seed, which is the guarantee stated as a signature. A player
who reads and times perfectly cannot lose to dice, and that is what makes
practice feel worth it.

## Three modes, one engine

Not everyone wants a reflex game, and MACE shouldn't lock those people out.
All three modes use the same moves, patterns, counters, stamina, and momentum —
they differ only in how the response is collected.

| Mode | Response collected | For |
|---|---|---|
| `reflex` | Timed window; precision from input time | The default. Full experience. |
| `tactical` | Untimed; `precision` fixed at 0.8, but the tell is shown for fewer characters or with lower clarity, so *reading* is still the challenge | Turn-based players, accessibility, slow connections, play-by-post |
| `auto` | Engine plays both sides from stats and profiles | Testing, replay verification, spectating, background NPC-vs-NPC fights |

Tactical mode preserves the acceptance test: the *knowledge* half of skill is
fully intact, and it's the larger half. Authors set a default in `game.rules`;
players can always override in settings. Achievements and leaderboards, if they
ever exist, record the mode.

## Growth

Skills improve through use, which closes the loop between the two kinds of
mastery:

- Using a weapon raises its `skills` entry, with diminishing returns.
- Weapon skill narrows the gap between poor and good timing (a master's sloppy
  parry still works) and raises damage.
- Successful reads against a *specific* enemy profile grant a small permanent
  "familiarity" bonus with that profile — the character learns trolls too.
- Stats with `growth` improve slowly from use: fleeing raises speed, taking hits
  raises endurance.

Growth is capped low enough that a skilled player with a weak character can still
beat a strong enemy, and a strong character can't autopilot. Roughly: stats
should account for about a third of outcome variance, player decisions two thirds.

## Multi-combatant fights

Fights are 1-vs-N or M-vs-N. Each enemy has its own action meter filling at a
rate proportional to its speed; tells arrive from whoever is ready. Facing three
wolves means three overlapping windows — the pressure comes from parallelism, not
from bigger numbers.

**The player is not in the meter race** ([ADR-0008](decisions/0008-the-player-answers.md)).
Enemies and allies race; the player answers. Their side of a fight is reading,
and what a clean read buys is the opening they hit back through — `strike` is a
defense that answers by hurting. Their speed is spent widening the window rather
than filling a bar, which keeps a fight a conversation about the enemy's habits
rather than two bars racing each other.

Allies act on their own profiles in `auto` mode, and whatever they swing at
answers on `auto` too, so nobody waits on a keypress for a fight they are
watching. The player can spend an exchange on an order instead of answering:
`focus` moves the party's attention to the next enemy still standing. It costs
the exchange — the move that was coming lands unanswered — which is what makes
it a decision rather than a button. It is offered only when there is somebody to
direct and more than one thing to direct them at.

## Fleeing

Always available, never free. Fleeing rolls against the fastest pursuer, costs
stamina, and grants the enemy a free exchange if it fails — and a failed break
earns nothing back, unlike the deliberate choice to recover.

Where it puts you is the author's call and then the road's. An encounter's
`fleeTo` or an effect's own setting names a place. Without one, fleeing
mid-journey pushes you back down the road you came up, with the ticks and the
weather that implies; fleeing in a room leaves you in it, because a room has
nowhere else to put you. Running away should be a decision with a story
attached.

## Where the balance actually sits

Measured against the shipped `fantasy.core` profiles, with `peasants-quest`'s
protagonist — a peasant with 50 hitpoints, strength 32, and a reaping hook.
Four simulated players, identical character sheets, differing only in how often
they pick the right counter and how tightly they hit the sweet spot. 150 fights
per cell; win rate over mean exchanges. (Re-measured when attacks began costing
the attacker their own stamina — see [Resources](#resources--why-you-cant-just-spam).
The simulated players press a winded enemy's opening and never choose to
recover, so the table says nothing about pacing.)

| | novice `.30/.25` | learning `.60/.55` | veteran `.85/.80` | expert `.98/.95` |
|---|---|---|---|---|
| Gorm the bridge troll | 1% / 8.2 | 28% / 10.2 | 72% / 8.4 | 92% / 6.8 |
| one wolf | 38% / 17.6 | 93% / 6.6 | 98% / 4.0 | 100% / 2.9 |
| two wolves | 2% / 23.7 | 50% / 16.9 | 85% / 10.2 | 93% / 7.3 |
| Captain Orin | 2% / 10.0 | 17% / 10.3 | 57% / 7.8 | 85% / 6.0 |

(Re-measured when enemies began walking into their sweet band
([ADR-0016](decisions/0016-enemy-footwork-into-the-sweet-band.md)), 100 fights
per cell. Gorm and Orin do not move: every one of their moves is at full or
near-full effect at the reaping hook's 3.5 ft opening. The wolves do — their
`bite` is at a third of its effect there, so before this change a wolf spent
most of a fight swinging for almost nothing. With footwork they became far
sharper (one wolf 16/78/96/100%, two wolves 1/16/46/68%), so the wolf was
retuned to keep the promise below: `bite` 4–8 → 2–5 and 22 → 16 hitpoints.
The wolf rows above are after that retune, measured with `mace balance`, 60
fights per cell. The pre-ADR rows were one wolf 58/98/100/100% and two wolves
12/67/93/100%.)

`auto` mode — the stats-only baseline, no player at all — wins 0% against Gorm,
37% against one wolf (it was 85% before ADR-0016), 5% against two (41%), and
6% against Orin.

Three things to read off this:

- **The gradient is monotone in every matchup**, which is the acceptance test
  passing rather than a claim about it. `test_reading_an_enemy_wins_fights`
  guards it.
- **A lone wolf is a fair fight for someone who has never fought** — and a
  long one: wolves have only 30 stamina, so a novice who survives long enough
  finds it winded. Gorm and
  Orin are not: they are things to talk past, pay off, or come back to. A
  library whose every enemy is beatable by a novice has no difficulty dial.
- **Perfect play takes no damage at all** and finishes Gorm in exactly eight
  exchanges. Both are pinned by tests, because both are promises this document
  makes.

The tuning constants all live in `mace.engine.combat.resolution` and
`mace.engine.combat.fight`, named and commented, so re-balancing is editing
numbers in one place rather than hunting for them.

## Measuring a fight

```bash
mace balance --pack GAME --vs ENEMY[,ENEMY...] [--vs ...] \
    [--hp N] [--stamina N] [--strength N] [--speed N] [--weapon ITEM] \
    [--runs N] [--json]
```

This is the table above, for your own game. `mace balance` builds each fight
directly in a throwaway arena (the game's scenes are not needed and nothing on
disk changes), then plays it `--runs` times at each of the four skill levels
(novice `.30/.25`, learning `.60/.55`, veteran `.85/.80`, expert `.98/.95`,
reads over aim). Each cell is win rate, mean exchanges, and mean hitpoints a
winner has left. Comma-join ids for a group fight; repeat `--vs` for several
fights; with none, it measures every hostile actor with a combat profile that
the game pack itself defines (enemies that only appear in a dependency, or that
start neutral like Gorm, need an explicit `--vs`).

The overrides replace the protagonist's starting pools. Raising `--hp` or
`--stamina` above the definition's maximum raises the ceiling too, the way
`raiseMax` does; a plain pool write would be clamped straight back. `--weapon`
arms the main hand, and the fight opens at that weapon's `sweetMax`, as it does
in play. The simulated players answer an opening with `press`, never recover,
and answer by defense *type*, so the table says nothing about pacing.

`mace validate` adds a note for an attack whose sweet band ends before 3 ft,
where an unarmed fight opens: it "will rarely land at full strength" until
someone closes the distance. It is a note, not a warning, because a wolf's bite
is meant to be like that.

From code, `mace.balance.measure(library, pack, enemies, player_overrides,
runs)` returns a `Report` (`.format()` for the table, `.record()` for JSON).
It is pure, seeded and prints nothing, so the studio can call it.

## What the author writes

The point of all this machinery is that authoring stays simple. A complete new
enemy:

```yaml
- id: bandit
  kind: actor
  name: "Road Bandit"
  extends: fantasy.core:humanoid-fighter
  stats: {hitpoints: {base: 40}, speed: {base: 55}}
  equipment: {mainHand: fantasy.core:shortsword}
  combat: {profile: fantasy.core:quick-duelist}
```

Everything else — moves, tells, patterns, counters, range — comes from the
library profile. An author who wants a signature enemy writes a custom
profile; an author who wants a bandit gets a good fight for four lines, and
never has to think about `range` unless they want a weapon that behaves
unusually — a move with no `range` given falls back to a close-quarters
default, so nothing about authoring a normal melee enemy changes.

A stat or a move's damage may also be authored relative to the player's own
numbers, instead of an absolute figure meaningful only next to whatever scale
a particular game picked:

```yaml
- id: bridge-troll
  kind: actor
  name: "Bridge Troll"
  stats:
    hitpoints: {base: {relativeToPlayer: {stat: hitpoints, factor: 3}}, max: 200}
combatProfiles:
  - id: troll-style
    moves: [club-overhead]
moves:
  - id: club-overhead
    kind: attack
    type: overhead
    tell: "The troll heaves its club high over its head — it's going to smash straight down."
    vagueTell: "The troll's arms start to rise."
    cost: 10
    damage:
      min: {relativeToPlayer: {stat: hitpoints, factor: 0.15}}
      max: {relativeToPlayer: {stat: hitpoints, factor: 0.25}}
```

"3x the player's hitpoints" and "15–25% of the player's hitpoints per hit"
read the same whether a game's hitpoints run 0–10 or 0–10,000, so a library
troll built this way fights sensibly in every game that uses it rather than
needing per-game retuning. Resolved against the player's stat *cap*, not
their current pool — a monster's stats resolve once, at the moment it's
spawned, and a hit's damage resolves fresh on every roll. See
[Schema Reference § RelativeValue](04-schema-reference.md#relativevalue).
