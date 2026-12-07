# Backlog

A working list of what's left, written 2026-11-29 for a fresh session to pick
up. The roadmap (`12-roadmap.md`) is still the plan of record. This is the
short-term to-do list under it. Tick items off, or delete them, as they land.

Workflow the owner prefers: Sonnet agents implement in worktrees, and Opus
reviews before anything is cherry-picked onto `main`. Run the full suites
before every push: `env/bin/pytest -q`, `env/bin/mace validate packs/`,
`npm --prefix web run check`, `npm --prefix web test`, and
`npm --prefix web run check:pyodide` (after `npm --prefix web run assets`).

## Suggested order

1. Pull-request checks (CI)
2. How-to-play panel (done)
3. In-app game gallery (done)
4. The small leftovers, in any order
5. The larger roadmap features

## 1. Pull-request checks

Today the tests run only in the local pre-push hook. `pages.yml` runs
`mace validate` plus `check:pyodide` on deploy, and `gallery.yml` runs
`mace smoke` on gallery submissions only.

- [x] A workflow on `pull_request` and on `push` to `main` that runs pytest,
      `mace validate packs/`, pre-commit (black, ruff, mypy), and the web
      `check` and `test`. Pin action SHAs the way `gallery.yml` does.
- [x] Run `mace smoke` over every game in `packs/games/` in that workflow
      (roadmap Phase 7: "Autoplay smoke tests over every pack"). Done:
      `.github/workflows/checks.yml`, with `mace smoke --all`.
- [ ] Optional: balance report as a PR comment (roadmap Phase 7).

## 2. How-to-play panel (done)

Shipped: a sheet reachable from the menu and the fight (web), and `?` / `help`
in the terminal. See `10-clients-and-interface.md`. Original brief:

There is no in-game explanation of the fight. Stamina, being winded, Recover,
enemy tiring and the new opening beat (Press the attack / Catch your breath)
all go unexplained until a player trips over them. Add a short, flavorful
how-to-play panel to the web client (reachable from the fight screen and the
main menu), with an equivalent help screen in the terminal. Source of truth
is `docs/07-combat.md`. Keep the text in presentation, not the engine.

## 3. In-app game gallery

- [x] Done: the main menu's "Browse games" page (`web/src/panels/Browse.tsx`)
      lists the bundled games and reads an author's `games.json`. See
      `docs/10-clients-and-interface.md`.

## 4. Small leftovers

Playing:
- [x] Eating bread (or any food) doesn't show the stamina gained in the log.
- [x] During a playtest from the wizard, the way back to the wizard is hidden
      mid-fight.

Combat polish (from the enemies-tire change, c271cd3):
- [x] A tired enemy's `tiredText` ("Its swings are getting heavier.") repeats
      on every tired tell. Show it once per fight, or once per tired stretch.
- [x] Only the bridge troll has `windedText`/`tiredText`. Write them for
      `quick-duelist`, `shield-line`, `pack-hunter` and `brawler` in
      `packs/fantasy.core/combat.yml`. The others use the generic engine line.
- [x] No test for a winded ally, or an enemy winded while targeting an ally.
      Both are narrated only. A winded ally is tested now. An enemy winded
      against an ally can't happen today, because `_target` sends enemies at
      the player while they stand; a test pins that instead.
- [x] Web edge case: an opening as a fight's very first tell would skip the
      begin gate. Looked at 2026-11-29 and left as is, on purpose. It is
      reachable (an enemy's pools persist, so one you fled from earlier can
      start a fight winded). But the opening has no clock, and answering it
      brings the ordinary result beat before the first timed tell. By then the
      player has the fight screen in front of them, exactly as in any
      mid-fight exchange, which is what the gate exists to provide.

Wizard:
- [x] Restoring a backup with "Keep both" doesn't rewrite the copy's
      references to itself, which still point at the original id.
- [x] Saving `.mace/story.yml` drops YAML comments.
- [x] The story chart can only outline a changed node if that node is on the
      chart.

GitHub panel cosmetics:
- [x] An old manual-save note lingers after auto-save takes over.
- [x] The "Save to GitHub automatically" checkbox also shows in the game
      picker.

## 5. Larger roadmap features

- [x] Map features: rivers, coasts and forests as lines and areas drawn in the
      map editor (model + schema + docs + map editor). Roadmap Phase 6.
- [x] Playtest a beat: start a playtest at a story beat, with the beats before
      it already done. Roadmap Phase 6½.
- [x] `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, PR template. Roadmap Phase 7.
- [x] `packs/scifi.core`, the genre-neutrality proof. Roadmap Phase 7. Built,
      with `packs/games/dead-air`; the engine assumptions it found are listed in
      docs/11.
- [ ] Genre-neutrality follow-ups from `scifi.core`: the eleven findings in
      docs/11 ("What building `scifi.core` found"). Worth doing first: scope
      the library inside `engine.begin()`, send the effort pool's real name on
      the wire and in the UIs, and validator warnings for a climate with no
      weights for the game's seasons.
- [ ] Crafting by discovery (docs/15, ADR-0017 to 0020): recipes, verbs,
      the Workbench, know-how, practice, gathering, quality, spoilage,
      protection, statuses and the "what's affecting you" sheet, built in the
      fourteen steps in docs/plans/crafting.md, ending with a small
      castaway game.
- [ ] Phase 8, shared worlds. Far off. The direction is settled in
      open question 10.

## 6. Found building The Lost Heir (2026-11-29; shipped 2026-11-30 except where open)

An eleven-chapter game (`packs/games/the-lost-heir`) was built end to end,
partly by AI agents, as a stress test of what the engine and the wizard can
say. Everything below is something it needed and had to work around, or
something a person without AI could not have authored in the wizard.
Fixed in the same change: the validator's false "quest is never started" for
quests begun by `advanceQuest`, and a beaten player losing their location.

### Engine

- [x] **Enemy footwork into the sweet band (decide first — changes combat
      feel and goldens).** An enemy closes only when its move is strictly out
      of reach (`_reachable`), so at the zero-effectiveness edge of its band it
      swings for nothing, forever. Fights open at the player's weapon
      `sweetMax` (3 ft bare-handed), so any attack whose sweet band ends short
      of 3–4 ft is harmless — including `fantasy.core:bite` against a
      swordsman (0 damage at 4 ft). Proposal: step toward the sweet band when
      the range factor is below ~0.5. The Lost Heir works around it in content
      (see the note atop its `moves:` in `common.yml`).
- [x] **Hidden-when for menu scenes.** A scene's `when` never hides it from the
      menu (deliberate, so `else` works). Every conversation that changes with
      the story becomes a "Speak with X" hub with conditional choices and a
      "Take your leave". Want `visible:` to accept a condition, or a first-class
      talk/topics construct.
- [x] **Worn gear and artifacts.** `equippable()` requires `damage`, so armour
      can never be worn and nothing is equipped outside a fight. Want armour and
      accessory slots (rings, amulets, cloaks) with passive effects while worn,
      "Wield/Wear X" outside combat, putting one on or off as a fight response
      costing a beat (the owner's example: a ring of invisibility), and an
      `equip` effect.
- [x] **Combat-scoped states.** `applyModifier` ticks don't elapse inside a
      fight and modifiers stack: Malgrath's "binding words" (speed −15 for 3
      ticks) compounded every cast until timing windows vanished. Want
      modifiers that count exchanges, a no-stack/refresh option, and states an
      item or spell can grant (obscured/invisible, warded, hastened).
- [x] **Offensive spells.** A `use` effect can't target the opponent, so magic
      is limited to heal/buff (the game's spells are usable items). Want an
      opponent target for use-effects in combat.
- [x] **`deadlineTicks` does nothing.** It is in the model, schema and wizard;
      the engine never reads it. Implement it or remove it.
- [x] **`rules.onDefeat`.** A road encounter's bare `combat:` entry has no
      `onLose`, so losing a random fight ends a three-hour game. Want a
      game-wide "struck down" scene (or `onLose` on combat entries).
- [x] **Wait until.** `advanceTime` takes fixed ticks, so "wait for nightfall"
      over- or undershoots with the season. Want `advanceTime: {until: {dayPart: night}}`.
- [x] **Rename the player.** The reveal ("you are Edran") can't change the
      protagonist's name. Want `setName` or a name per flag.
- [x] **`game.openingScene`.** Only backgrounds can open on a scene.
- [x] **`clearModifier: {label}`** — lift a timed penalty early (a healed wound).
- [x] **`scenePlayed` condition** instead of a hand-set flag per scene.
- [x] **Rehearsal setup** allows only setFlag/giveItem/advanceQuest/reveal, so
      "playtest from chapter 9" starts at chapter-1 strength. Allow
      `setStat`/`raiseMax`/equip. Done for setStat, raiseMax, setVar and
      setName; equip waits on worn gear.
- [x] **Balance tool.** Auto mode never draws a weapon or uses items and reads
      at ~50%, so it can't judge a fight. A simulator with novice / learning /
      veteran / expert players (win rate, exchanges, HP left per fight) was
      essential and should ship as `mace balance`, with a wizard panel on an
      enemy. Validation could also warn about attack moves whose sweet band ends
      before 3 ft.

- [ ] **An "in a fight" condition.** An item's `use` effects can't branch on
      whether a fight is on, and fight-scoped effects (`exchanges`,
      `combatState`) are errors outside one — so a spell that should haste you
      in a fight and do something gentler outside it can't be written. Want
      `{inCombat: true}`, or per-context `use` effects.

### Wizard (what a person without AI couldn't author)

- [x] **`scene.when` copy is wrong.** "When is it available? Empty means
      always" — but `when` doesn't hide a menu scene (see above).
- [x] **Narration variants.** `say`, `description` and `legDescriptions` are
      plain text lists: no `{text, when}` variants and no `pause`.
- [x] **Location:** no `discovered` (essential for a hidden map), `visible`,
      `type`, `climate` override or `flags`.
- [x] **Exit:** no `hiddenUntil` (secret or learned ways).
- [x] **Route:** no `waypoints` (with `stopIf`/`barredText`), `description` or `when`.
- [x] **Entity/item:** no `item.range`, `item.ammo`, `env`, `skills`,
      `equipment`, `merchant`, `visible`, `flags`.
- [x] **No flows at all** for pressureEvents, celestialEvents, markets, goods,
      calendars.
- [x] **Big packs.** ~1,000 objects over 15 files: the studio needs search,
      and grouping by file or by beat. New-scene ids should be suggested with a
      place prefix — parallel authoring hit id collisions (`hall-arrival`,
      `the-beacon-burns`, `speak-with-pip`) three times.
- [ ] **Hidden-map consistency.** Seven places in a hidden-map game were left
      visible by default (no `discovered: false`), so the player saw the
      Gnawing Deep on day one. Validation could note a location that starts
      discovered when most of the game's places don't, and the wizard could
      default a new place's `discovered` to whatever its game mostly uses.
- [x] Verify: EffectBuilder's scene pickers for `startCombat`
      `onWin`/`onLose`/`onFlee`; nested `not`/`any`/`all` in the
      ConditionBuilder; a choice whose `goto` loops back to its own scene
      after effects ("wait, then look again").

## Waiting on the owner (not code)

- One-time GitHub setup: `docs/github-setup.md` (GitHub App, sign-in Worker,
  repo Variables).
- Gallery setup: `docs/gallery-setup.md` (labels, Actions permission to open
  PRs).
- The first real save, pull, publish and submit. All the GitHub code has only
  been tested against a local fake, so expect fixes after the first real run.
- The Lost Heir in `wip/`: the owner is restarting it fresh.
