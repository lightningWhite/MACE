# Packs

Content. No code lives here.

| Pack | Kind | What it is |
|---|---|---|
| `mace.core` | library | Genre-neutral scenes any game can reach into. Nothing here knows what century it is. |
| `fantasy.core` | library | Trolls, bread, gold, and the archetypes a fantasy game extends. |
| `scifi.core` | library | Station decks, hard vacuum, ion storms, drones, and a counter matrix of `duck` and `jam`. The genre-neutrality proof. |
| `games/peasants-quest` | game | Four locations, a troll who wants paying, and seven days to reach the castle. |
| `games/dead-air` | game | A dead relay, a failing station, one corridor, and a drone that has stopped taking orders. Built on `scifi.core` alone. |
| `games/island-escape` | game | Castaway on a waking volcano in the Philippine Sea, December 2026. Survive, find a silent 1944 Navy float plane in a sea cave, charge it from the mountain, find where you are by the stars, and fly it home. About eighty minutes. |

```bash
mace validate packs/                              # what CI runs
mace play packs/ --pack peasants-quest            # play it
mace play packs/ --pack peasants-quest --seed x   # the same seed replays exactly
```

A pack is any directory with a `pack.yml`. File organization inside one is
free — the loader globs and merges by id, so one file per location and one file
for all of them are equally correct. Point your editor at
[`schemas/`](../schemas/) for completion while writing.

Everything in here is expected to validate, always — `mace validate packs/`
is what CI and the pre-push hook run. A game that's still mid-build and not
ready for that bar belongs in [`wip/`](../wip/README.md) instead, not here.

See [docs/03](../docs/03-content-model.md) for the content model and
[docs/11](../docs/11-library-and-community.md) for what makes a library pack
worth depending on.
