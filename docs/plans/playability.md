# Plan: playability before family and friends

The owner wants to start family and friends on **Island Escape** and **The Lost
Heir**. This plan collects what got in the way when the owner played most of
The Lost Heir (2026-12-19), plus what is left of
[the crafting plan](crafting.md), and puts it in order: first what makes the
two games pleasant to play on a phone, then what deepens them.

It is written so a fresh session can pick it up. Tick the boxes as steps land,
in the same commit as the step.

**Read first:** `CLAUDE.md`; [the crafting plan's "How the work is run"](crafting.md#how-the-work-is-run)
(it applies here unchanged: Opus orchestrates, Sonnet agents implement one at
a time, Opus reviews, the same gate before every commit, ⏸ means stop for the
owner); then the docs each chunk names.

**Shipping.** The owner plays through Pages, which deploys `main`. Work on the
session branch; at the end of each chunk, gate, then ask the owner before
fast-forwarding `main` (crafting plan, "Resuming", for the steps and how to
watch the Pages and Checks runs).

---

## What the owner found (The Lost Heir, 2026-12-19)

In the owner's words where it matters, with what a first look at the code
found. "Cause" lines are leads to confirm, not settled facts.

1. **Fights start abruptly.** The boar "just was there"; at the lake "I went
   to set things on fire … and suddenly I was in a fight with Sedge … I didn't
   know who he was, what I did to make him appear, or what he was wielding";
   Kessrin "didn't have an intro either"; the dune stalker the same.
   *Cause:* the content **does** have lead-ins (`the-boar-breaks`,
   `fire-the-boats`, `kessrin-springs` with `pause: true`, `the-dune-stirs`),
   but the web client never honours `pause` (only the CLI does) and opens the
   fight screen in the same frame, so the lead-in is lost behind it. Mostly a
   front-end fix; see A1.
2. **Sedge and the serpent.** "Later it talks of a fire and Sedge baiting the
   serpent. I think there's a gap explaining that part before I fought
   Sedge." *Cause:* `face-sedge-open` names the serpent-baiting, but the
   `fire-the-boats` route does not, and nothing before it may either. Content;
   see D.
3. **Kessrin and the wedges.** "Seems like I was supposed to learn something
   from him about the wedges." The wedges are described in `kessrin-springs`'
   lead-in (lost, as in 1). Check `kessrin-falls` makes the wedges and what
   to do with them plain. Content; see E.
4. **The result of a move vanishes.** "When fighting in untimed mode, the
   result of the move should stick around and the player should push a
   button to continue … maybe the same even in a timed fight?" *Cause:*
   `web/src/combat/ResultBeat.tsx` shows the result for a fixed `BEAT_MS`.
   See A2.
5. **Three goblins, one blow.** "It hit one, then hit the next, and then the
   last attack killed all three at the same time, but the first two I hit
   weren't dead yet?" Unknown: an engine bug (damage applied to every foe),
   or the end-of-fight message reading as if it did. See A3.
6. **The Long Sand from Haverford.** "I immediately end up in a fight with a
   dune stalker — no lead-in, no intro to taking that path … Then after I
   finish the fight, I'm still sitting in Haverford. Should this encounter
   happen in the sand area?" *Cause:* the lead-in is lost as in 1. The route
   has a `description` ("The last fields end at a line of white stones…") that
   may not be shown on setting out. An encounter interrupts the journey in
   `_travel` (`src/mace/engine/step.py`) before `_arrive`, and the player's
   location stays the origin until arrival, so the place view says Haverford.
   See B1 and B2.
7. **Weather lines repeat while travelling** "in a couple of places". Leg
   lines and `weather.changed` per tick; needs a reproduction. See B3.
8. **The character tab** should show "what you're wearing and wielding and
   how it impacts your attack or defense". This is crafting step 5 (the
   "what's affecting you" sheet). See F.
9. **Eating on the road.** "Can this game work so you have to periodically
   eat food as you travel the long distances? … the only time I really use it
   is after a battle." This is crafting step 8 (hunger and thirst), designed
   in docs/05 and never built; the `survival` toggles exist and do nothing.
   The owner rates this important for Island Escape. See D.
10. **The miners, after the rescue.** "If I go back down, there are still
    some options pertaining to the miners no longer there" (ch5-delvhollow,
    around "See to the miners in the cells"). Content; see E.
11. **The widow and the tag.** "After rescuing the Marrane guy, I can give the
    tag to the widow even though he's safe now, and she cries. Maybe take a
    pass through the options after things are done so they get properly
    disabled." (`widow-marrane`, ch5-delvhollow.) Content; see E.
12. **The map should zoom.** `web/src/panzoom.ts` zooms with a mouse wheel and
    pans by dragging; there is no pinch and no zoom buttons, so on a phone it
    does not zoom. See C2.
13. **Text size.** "My wife's [phone] makes the text really small, while it
    seems just right on my phone." See C1.
14. **Island Escape: where's the flint?** (2026-12-19, the first minutes of
    Island Escape) The player loses health soon and needs a hint that a fire
    wants a flint and where to find one. Think already names tinder first and
    then "something hard to strike a spark from", but nothing said *where*.
    Done in content: `wake-on-the-sand` and the `make-fire` journal say the
    knife is steel and a spark wants a hard stone from the rocks along the
    shore, and the pool stones show one that "catches the light like glass".
15. **Wear, wield and eat from the Pack.** (2026-12-19) The story page
    offers "Wear Palm Frond Cape", "Wield Pocketknife", "Eat Roast Crab"
    beside the places to go, while the Pack lists the same things with no
    button to wear them. See D1b.

---

## Part one: before family and friends

Chunks are in order. Each ends with a ⏸ ship-and-play check.

### A. Fights that make sense

The biggest complaint, and mostly one fix.

**A1. Every fight has its lead-in, and the player starts it.**

- Confirm the cause with a frame: play to `the-boar-breaks` through
  `mace.session.Session` and look at the frame that carries `combat.begin`.
  Expect `narrate` lines (the lead-in) before it in the same frame.
- Web: when a frame's `combat.begin` follows narration, show the narration
  first (in the story column, as any scene), then a single button to begin
  the fight ("Face it", or the scene's own words if we add a field). The
  fight screen, and a timed fight's clock, only start on that tap. Honour
  `pause: true` generally in the web transcript the way the CLI does (a
  "Continue" before the lines after it), since authors already use it.
- The fight screen opens with **who you face**: each foe's name and its
  entity `description` (the dune stalker has a good one: "A sand-coloured
  thing like a scorpion the size of a pony, that comes up out of the dune you
  were standing on."), and what it carries if anything. If `combat.begin`
  does not carry the description, add it: **changes the wire** (regenerate
  `frames.json`, run `check:pyodide`, say so in the commit).
- The CLI already waits on `pause`; check it also shows the foe's
  description at the start of a fight.
- Tests: a frame with narration then `combat.begin` shows the narration and
  the button and no fight screen until the tap; `pause` in the transcript;
  the foe description on the fight screen.

**A2. The result of a move waits for the player.** Decision (the owner
leaned this way): in **untimed** fights the result stays with a **Continue**
button; in **timed** fights the result also waits, and the next tell's clock
starts only on Continue, so reading never costs time. The existing
"gated"/opening logic in `web/src/combat/Combat.tsx` is where the clock is
already held back. Keyboard: Enter or Space continues. If the owner later
wants timed fights to flow on their own, make it a setting, default off.

**A3. Three goblins, one blow.** Reproduce with a script against
`ch5-delvhollow`'s goblin fight (or `goblins-from-the-rocks`) with three
foes: does one attack reduce every foe's pool, or does the end of the fight
announce every remaining foe as dead? If it is an engine bug, fix it with a
unit test and a **golden replay**, and say so in the commit. If it is
wording, make the end of a fight say what happened ("The last goblin falls;
the other two flee" or whatever the engine actually decided).

- [x] A1 lead-in before every fight, `pause` honoured, foe introduced.
- [x] A2 results wait for Continue, in both modes.
- [x] A3 the three-goblin kill explained and fixed.
- [ ] ⏸ Ship; the owner replays the boar, Sedge and Kessrin.

### B. Journeys that read well

**B1. Where you are when the road is interrupted.** After an encounter on a
route the player is still at the origin in state, so the place view says
"Haverford". Decide and document (docs/ or an ADR) what an interrupted
journey looks like: most likely the place view says "On the Long Sand, a
little way out of Haverford" with **Go on** and **Turn back**, from the
pending journey in state. Check what `_interrupt` leaves in state and what
the view-model already projects about a journey; the fix may be view-only.
If an encounter fires on the very first leg, consider whether the first leg
should be encounter-free so the player is visibly *on* the road first (an
engine rule: unit test and golden replay if so).

**B2. Setting out says where you're going.** Show a route's `description`
when the journey starts (it is the "intro to taking that path" the owner
missed), before any leg line or encounter.

**B3. Weather lines don't repeat on the road.** Reproduce: travel the Long
Sand and a long road in The Lost Heir and Island Escape, print the frames'
narration, and find the repeats (a `weather.changed` per tick with the same
words, or a leg line and a weather line that say the same). Fix in the
presentation (fold repeats, say a change once) unless the engine is emitting
changes that are not changes.

- [x] B1 an interrupted journey shows you on the road, with Go on / Turn back.
- [x] B2 the route's description when setting out.
- [x] B3 no repeated weather lines on the road.
- [ ] ⏸ Ship; the owner crosses the Long Sand.

### C. Readable on every phone

**C1. Text size.** A setting in Settings: Smaller, Normal, Larger, Largest,
setting the root font size (styles.css sets `font-size: 16px` on the root;
most of the rest is `rem`, so check what isn't). Saved on the device in
localStorage (try/catch, as `storage.ts`). Also respect the phone's own
setting: if the root size is fixed in `px`, Android and iOS text-size
settings are ignored, which may be exactly why the wife's phone looks small.
Check `<meta name="viewport">` and `text-size-adjust` too. Screenshots on two
device profiles (Playwright `iPhone 13` and a small Android, e.g.
`Galaxy S9+`).

**C2. The map zooms on a phone.** Pinch to zoom and two-finger pan in
`web/src/panzoom.ts` (pointer events, two active pointers), plus **+ / −**
buttons beside the existing "reset view", for anyone who can't pinch. Tests
for the pinch arithmetic like the existing wheel ones.

- [x] C1 text size setting, and the phone's own text size respected.
- [x] C2 pinch zoom and zoom buttons on the map.

### D. Hunger and thirst (crafting step 8)

**Important for Island Escape** (the owner, 2026-12-19): a castaway who
needn't eat or drink isn't really a castaway. Also the owner's Lost Heir
finding 9: food should matter on long journeys, not only after a fight.

Hunger (and thirst, for Island Escape) as docs/05 § Exposure and rest
designed: pools rising with time, costing the vital pool past a threshold,
relieved by `use` effects (the pack's Eat button already exists). Then turn
it on in The Lost Heir (long roads make you hungry; food found on the way
matters) and Island Escape (water and oysters), and tune with scripts so a
player who eats on long journeys is fine and one who never eats suffers. Write
anything docs/05 leaves open into docs/05 first. Golden replay; games that
don't enable it unchanged.

- [x] D1 hunger and thirst in the engine, shown in the status bar and the
      character tab, with the cause and what relieves it (as exposure is).
- [x] D1b things are done from the Pack (below).
- [x] D2 on in Island Escape (hunger and thirst) and The Lost Heir (hunger),
      tuned with scripts across seeds; the walkthroughs still win.
      Done: numbers in docs/05 "Tuning". Oswin's weeks (ch2) are
      montages: `advanceTime` gained `holdNeeds`.
- [ ] ⏸ Ship; the owner plays the first days of Island Escape.

**D1b. Things are done from the Pack** (the owner, 2026-12-19: "it might be
more intuitive and clean up the options in the story page if we didn't
display the wear or wield options in the story page and left that to the
pack page"; then "move eating to the Pack too, with the hungry shortcut").
Decided:

- The engine gains `equip` and `unequip` actions beside `use`, so a front-end
  can wear, wield and take off without a menu option.
- The engine keeps offering item options (use, wear/wield, take off) in the
  menu, because the terminal has nowhere else to show them, but marks each
  option with what it is, so the web can leave them out of the story page.
  The web story page shows only the place: scenes, roads, rest.
- The Pack has a button on every stack it can act on: the `use` verb ("Eat",
  "Check the watch"), Wear or Wield, and Take off for what is worn, which is
  shown as worn.
- The status line's hunger/thirst mark opens the Pack (it names what you
  have to eat); the Character tab still shows the needs.
- The Character tab lists what is worn and wielded (just names; what each
  does is F).
- Open: starting `equipment` is not taken out of `inventory` (peasants-quest's
  hook, dead-air's baton), so the Pack shows the wielded hook again with no
  button; decide what starting equipment means (docs/07 or 04) in its own
  step. It changes goldens.
- Changes the wire: regenerate `frames.json`, run `check:pyodide`, say so.
  Existing golden files should not change; if marking menu options cannot
  avoid it, say so in the commit.

### E. The Lost Heir: a content pass

One pass through the game's choices, for things that no longer make sense
after the story has moved on. Use the `draft-mace-story` skill's tools and the
game's walkthroughs where they help.

- **The miners** (ch5-delvhollow): once they are out, the cell and miner
  options go or change.
- **Widow Marrane** (ch5-delvhollow): once her son is safe, giving her the tag
  goes, or becomes a different, happy scene.
- **Sedge** (ch4-brackwater): the player learns before the fight, on every
  route into it, who Sedge is and that he has been baiting the serpent; the
  `fire-the-boats` route gets the same information as `face-sedge-open`.
- **Kessrin** (ch6-qal-serith): after the fight, `kessrin-falls` says plainly
  what the wedges are and what to do with them.
- **A sweep**: for every choice gated by a story flag, check it has a `when`
  that turns it off after the thing is done. A script that lists choices
  whose scene mentions a character or item that a later flag resolves, with
  no `not:` condition on that flag, gives a list to read by hand.
- Re-run `mace validate packs/` and the game's walkthroughs.

**Done (E).** Miners: `at-the-delve-cells` and `speak-with-dunstan` are
`visible: not miners-led-out`, and `the-march-out` removes Dunstan; the cells
text changes on `miners-freed`. Orrin loses the ask/suspect/ledger options and
greets you in a full hall after the rescue. Marrane: the hope and grief options
go on `miners-led-out`; a new happy scene, `marrane-gives-it-back`, returns
the tag to Joss. Sedge: `the-night-crossing` now states who he is and the
baiting; `fire-the-boats`, `sedge-on-the-burning-landing` and
`face-sedge-open` name him and what he carries before the fight; the landing's
scenes and description go on `sedge-thwarted`. Kessrin: `kessrin-falls` says
what the wedges are, that they are proof, and where to take them. The sweep
also gated Harrow's house on `harrow-judged` (he is removed), the barbed hook
with Hobb and Nettle's "Ask about Old Coil" on `sedge-thwarted`. Judged fine:
the Thornhold, Calithar, Hornwood, Mirefen, Qal-Serith and Kingsholt hubs (each
choice already turns off on its own flag), Cindermaw, the forge and the
beacon (handled by their own say-text), `seren-on-the-envoy` (lore after the
fact), Nettle's hook hint (still useful until Old Coil is calmed).

- [x] E The Lost Heir content pass.
- [x] Island Escape played end to end by a script (its walkthroughs).
      Done: a sweep of every scene tied to a story flag plus a read of both
      winning transcripts. Retired once the story has moved on: the cliff's
      "look over the edge" and "try the climb" (once you have been in the
      cave), "watch the breakers" (once through), "study the trough" (once the
      python is beaten), "look at the floats" (once patched) and "read the
      chalk" (once the motor and plank are taken); the Nightjar, the windmill,
      the drift, the cliff top and the swamp edge describe what is true now
      (open canopy, a stripped windmill, an empty drift). Text fixed: the
      coconut crab and the ash omen named palms where they can fire on rock
      and in caves; the handover said "And Eli." when he lay under the cairn.
      Hints: the make-fire journal names the coconuts as the first drink, the
      longitude journal says where and when to watch the shadow, the swamp
      edge warns once you have seen the track. Every fight already had its
      lead-in. Never-drinks run (`walkthrough-never-drinks.txt`): thirsty 31,
      parched 48, dying 69, hungry 78, starving about 125, dead at 151 (ticks
      as the run prints them, at the end of each step; the rates are
      unchanged); the winning walkthroughs peak at thirst
      band 2 and never take need damage. `scripts/walkthrough.py` gained
      `--show KIND` and prints the tick.
- [x] Island Escape played once on a phone by the owner, start to finish:
      won, leaving the island on day 13 (2026-12-21). Fixed from it: the
      flint hint, the two-step spear, the coconut and daytime stamina, the
      map known from the start, the Pack and the map staying open, the raft
      and four other recipes saying where they must be made, rekindling
      embers with grass, "over a beer", Eli's last wish, and the journal
      saying where the chart is.
- [x] Ship (everything above is on `main`). **Family and friends can start
      here.**
- [ ] Pack hint: when the current journal step needs an item in the Pack
      (the octant, the watch, the chart case), the Story page shows a nudge
      such as "✦ Something in your Pack could help here". The owner found
      the chart only by looking through the Pack (2026-12-20).

---

## Part two: deeper games

### F. What you're wearing and wielding (crafting step 5, first part)

The character tab shows equipment and what it does: weapon damage, reach and
moves, armour and what it protects, worn states, and labelled modifiers with
time left, with a `breakdown` on each stat (base, from gear, from effects).
docs/15 § What's affecting you is the spec. **Changes the wire.**

- [ ] F Character tab: equipment and its effect on attack and defence.

### G. The rest of the crafting plan

From [crafting.md](crafting.md), still open (2026-12-19):

- **ADR-0023 follow-up:** move quest stepping into `_advance`, so waiting,
  `advanceTime` and travel see every day part they pass through, as a rest
  does.
- **Gathering** (step 9): forage tables, stock and regrowth, snares. Island
  Escape fakes gathering with scenes (`gather-drift`, `gather-husks`,
  `gather-fronds`, `gather-oysters`); move it over once built.
- **Statuses** and the rest of protection (step 6): sunburn, sickness,
  parasites; `hot` and `freezing`.
- **The rest of the sheet** (step 5): influences and protection in full.
- **Wizard forms** for forage tables and statuses, and a "make something
  craftable" how-to (step 13).
- **Practice** (step 7), **lots** (10), **quality and wear** (11),
  **spoilage** (12): only when a game wants them.

Step 14 (the castaway game) is Island Escape.

### H. A faster start (the owner's question, 2026-12-19)

"Do we do some sort of lazy loading of the worlds and games? … would the
client come up faster if it just displayed the available games but didn't
download them until they are selected?" Measure before building. A first
look (2026-12-19): of what the static site downloads, the games are small
(`mace-bundle.zip` is 1.2 MB, of which the packs are ~1.4 MB unzipped
against ~6.5 MB of engine code) and Pyodide is most of it (~15 MB, the
9 MB `pyodide.asm.wasm` above all), cached by the service worker after the
first visit. So downloading games lazily would save little; what may
matter more:

- **Time to the game list:** time each phase in the worker on a phone
  profile (Pyodide boot, unpacking the bundle, importing `mace`, loading and
  validating *every* pack) on a first and a repeat visit.
- **Load only what is played:** list the games from their `pack.yml`
  headers without loading and validating every pack, then load the chosen
  game and its dependencies (`load_library` per game).
- **Show the list before the engine is ready:** the game list could come
  from a small JSON beside the bundle, so the opening screen appears while
  Pyodide boots behind it.
- Whatever is chosen, a second visit should be near-instant: check the
  service worker caches all of it.

- [ ] H Measure the start, then the cheapest fix that makes it feel quick.

---

### Content guidelines (the owner, 2026-12-20)

`docs/content-guidelines.md` is the line for every game: all ages, *The Lord
of the Rings* or *Star Wars* as the bar. Both games were swept against it.

- [x] The guide, linked from CONTRIBUTING, the code of conduct, docs/11,
      CLAUDE.md and the drafting brief; both games cleaned.
- [ ] A `mace validate` warning for words the guide leaves out (drink,
      tobacco, oaths), from one word-list file that is the only place in the
      repo the oaths are spelled out.
- [x] Quell (ch7) and Vesk (ch9), offered to be killed after they yield, are
      captured and exiled instead (owner, 2026-12-20; Lost Heir 0.1.2, a save
      that took either old choice stops there). Old Coil and the sand-folk of
      Qal-Serith stay as they are (owner's call).
- [x] Island Escape: Eli's letter asks not to be left in the cave. The cairn
      now says it is for now, and "Lift the stones and take him home" brings
      him home once she can fly (owner, 2026-12-20).

## Resuming from a fresh session

Where things stand (2026-12-19, evening): chunks A–D are on `main`, shipped
together for the owner to play the first days of Island Escape. Besides D
(hunger and thirst, D1b things done from the Pack), that ship carried owner
findings 14 and 15 and a few more from the same play: a phone install tip on
the opening page, the Workbench tray keeping Try on screen, "Who you face"
folding after the first exchange, Island Escape's spear in two steps (cut,
then harden; knife on pole used to fall through to Act IV's shadow stick),
and How to Play rewritten in chapters covering the whole game.

Decided by the owner along the way: starving and thirst can kill, but weaken
first and linger (`effortCap`, `lingerBelow`, `linger` in docs/05); eating
and using things moved to the Pack, with the hunger mark as the shortcut.

**Next:** the owner's playtest (the ⏸ under D). Then E (The Lost Heir
content pass), then part two. Open, small: starting `equipment` is not taken
out of `inventory` (D1b's note); an encounter cutting a `holdNeeds` skip has
no test; The Lost Heir's walkthrough without `--god` stops at Qal-Serith (a
fight, as before D). B's leftovers: front omens repeat across multi-week time
skips. H (a faster start) is noted for later.
