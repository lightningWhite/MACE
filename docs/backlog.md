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

- [ ] Map features: rivers, coasts and forests as lines and areas drawn in the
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
- [ ] Phase 8, shared worlds. Far off. The direction is settled in
      open question 10.

## Waiting on the owner (not code)

- One-time GitHub setup: `docs/github-setup.md` (GitHub App, sign-in Worker,
  repo Variables).
- Gallery setup: `docs/gallery-setup.md` (labels, Actions permission to open
  PRs).
- The first real save, pull, publish and submit. All the GitHub code has only
  been tested against a local fake, so expect fixes after the first real run.
- The Lost Heir in `wip/`: the owner is restarting it fresh.
