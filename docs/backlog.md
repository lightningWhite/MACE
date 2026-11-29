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
3. In-app game gallery (best after the owner's GitHub setup, so there are real
   games to list)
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

`games.json` (the published-games index, see `mace.wizard.share` and
`web/src/remote.ts`) is built, but players can only reach a game through its
link. Add a "Browse games" page to the web client that reads the index and
opens each game through the existing play-link path. Roadmap Phase 7:
"Game gallery in the web client, driven by pack manifests". See ADR-0014 and
`docs/gallery-setup.md`.

## 4. Small leftovers

Playing:
- [ ] Eating bread (or any food) doesn't show the stamina gained in the log.
- [ ] During a playtest from the wizard, the way back to the wizard is hidden
      mid-fight.

Combat polish (from the enemies-tire change, c271cd3):
- [x] A tired enemy's `tiredText` ("Its swings are getting heavier.") repeats
      on every tired tell. Show it once per fight, or once per tired stretch.
- [x] Only the bridge troll has `windedText`/`tiredText`. Write them for
      `quick-duelist`, `shield-line`, `pack-hunter` and `brawler` in
      `packs/fantasy.core/combat.yml`. The others use the generic engine line.
- [ ] No test for a winded ally, or an enemy winded while targeting an ally.
      Both are narrated only.
- [ ] Web edge case: an opening as a fight's very first tell would skip the
      begin gate. Believed unreachable, since it needs a near-empty pool.

Wizard:
- [ ] Restoring a backup with "Keep both" doesn't rewrite the copy's
      references to itself, which still point at the original id.
- [ ] Saving `.mace/story.yml` drops YAML comments.
- [ ] The story chart can only outline a changed node if that node is on the
      chart.

GitHub panel cosmetics:
- [ ] An old manual-save note lingers after auto-save takes over.
- [ ] The "Save to GitHub automatically" checkbox also shows in the game
      picker.

## 5. Larger roadmap features

- [ ] Map features: rivers, coasts and forests as lines and areas drawn in the
      map editor (model + schema + docs + map editor). Roadmap Phase 6.
- [ ] Playtest a beat: start a playtest at a story beat, with the beats before
      it already done. Roadmap Phase 6½.
- [ ] `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, PR template. Roadmap Phase 7.
- [ ] `packs/scifi.core`, the genre-neutrality proof. Roadmap Phase 7.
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
