# ADR-0023 — Rest until morning: a wait that wakes you when the night turns on you

**Status:** Accepted (engine, CLI, web and docs built; to be played in the
fifth playtest)

## Context

The fourth playtest of `packs/games/first-night` went well: the player built a
fire and a roof and then had to pass the time until morning *somehow*. The
tools were a one-tick wait (a tap per half hour, a dozen taps through the
night) or a menu scene that waits for a day part (`mace.core:wait-until-morning`,
`advanceTime: {until: {dayPart: dawn}}`). The second has no judgement: it runs
the clock to dawn whatever happens. If the fire sinks to embers at midnight
the player sleeps through it and wakes frozen, which is a trap with no
decision in it, and the whole point of the night is the decisions.

What a player wants is what a person does: lie down, sleep, and be woken by
the things that would wake a person. The cold biting. The fire going out. The
rain starting. Something walking into camp.

## Decision

**`Wait` gains an optional `until`, a day part** (`"dawn"` today; any part of
the game's calendar is accepted). `Wait(until="dawn")` passes the time tick by
tick to the next time that part *begins*, at most a day (the rule
`advanceTime.until` already has), and after each tick asks whether something has
turned against the sleeper. If so, it stops at that tick.

Why `Wait` and not a new `Rest` action: it *is* a wait, the same tick loop and
the same world; it only knows when to stop. A separate action would duplicate
the loop, and the name would collide with the `rest` survival rule and the
`rest` effect, which are about refilling pools. A plain `Wait(ticks)` is
unchanged, records as before, and does not check anything.

**What wakes you** is decided in Python, per tick, from the state and the
events of that tick, in this order (the first that holds is the reason):

| code | when |
|---|---|
| `ended` | the game is over (a lose condition held mid-night) |
| `encounter` | an encounter table fired, or a fight began |
| `scene` | a scene or encounter is asking the player a question |
| `hurt` | the vital pool took damage (exposure biting, or anything else) |
| `protection` | something keeping a hazard off at the player's place stopped: a fixture with `shelter` ended or was replaced by one with less, worn gear wore out. `detail` names it ("Campfire") |
| `weather` | a hazard that was not getting through now gets through with at least half its weight after protection (`weight × (1 − protection) ≥ 0.5`); a squall behind a roof that keeps off 90% does not wake you, and what does leak in wakes you by `hurt` or `exposure` if it comes to that (`detail` is the weather's name) |
| `exposure` | the exposure status (`exposureStatus`) got worse than the worst it has been during this rest (so a status that flickers does not wake you twice) |

A world event is **not** a reason of its own: its announcement is narrated as
the rest runs, and it wakes you only through what it does (weather that gets
through, a fight, a question, damage). Otherwise First Night's nightfall chill
would wake everyone who lies down at dusk.

On the tick that reaches the day part only `ended`, `encounter` and `scene`
still stop the rest: the morning has come, and a little damage on the last tick
does not take it away (`rest.ended`, though with no refill if the vital pool
dropped that tick). A lose condition is judged on that tick *before* anything is
refilled, so a death at dawn is not undone; a win is left to the end of the
action, and is told after "You sleep until first light."

`protection`, `weather` and `exposure` are only read when the game has the
`exposure` survival rule on. The rest also keeps the quests moving tick by tick
(`_advance_quests`, `_judge`), because a night asleep must still pass through
"nightfall" on its way to morning; otherwise a quest whose stage completes "at
night" would never see the night. A quest stage that moves the clock counts
toward the rest: it is capped by ticks (`target = start + ticks`), not by
iterations, so it never carries the rest past the day part on its own account.

**Events.** The events of every tick come first, as ever, then the clock's
`world.time` for the whole rest, then one of:

- `rest.interrupted {reason, tick, slept, detail}` with the codes above;
- `rest.ended {reason: "dawn", tick, slept}` on reaching the day part.

Wording is the front-ends': codes in the engine, words in
`mace.cli.play.REST_WAKINGS` and `web/src/transcript.ts` (`WAKINGS`), one table
each ("You wake shivering: the Campfire has given out."). No front-end holds a
rule.

**Rest survival.** In a game with `survival: [rest]`, a **real night's rest**
counts as rest: the game offers it (`restPrompt`), it is `until: dawn`, it began
at dusk or at night, it reached dawn uninterrupted, and the vital pool did not
drop on that last tick. It refills pools by `slept / 8` of the range (the
`rest` effect's default eight ticks is a full one), through the same `_recover`
the effect uses, so it also sheds exposure as `_recover` does (a quarter as
much in the open as under a roof). An interrupted rest refills nothing: you did
not sleep it through. Any other `Wait(until=…)` (by day, to another day part, in
a game that does not offer the rest) is a plain wait: the same waking, no
refill.

**The menu.** A game that writes `rules.restPrompt` ("Rest until morning") is
offered that option in the engine's general menu at dusk and at night, out of a
fight. It is a `PendingChoice` with `rest: "dawn"`, so it reaches every
front-end as an ordinary menu choice (a story choice in the web, a numbered line
in the CLI) and is recorded like one (`choose`). It sits after the exits and
before the items. A scene's own questions never offer it, and it is not offered
while a question is pending, because the menu is not built then.

**It is opt-in** (`restPrompt` absent means no option). Adding an entry to every
game's night menu would change every existing golden recording's `choices`
events and shift menu indices in saved action logs. The golden replays are the
contract, so the option is something a game turns on, like `crafting`. First
Night does.

## Alternatives considered

- **A fixed "sleep eight hours" scene.** What `mace.core:sleep-until-morning`
  does with the `rest` effect: simple and good for an inn, where nothing can
  happen. Out in the open it is the trap above, and "eight hours" is not
  "until morning" in a season where the night is longer.
- **`Wait N` with no interruption.** Same trap. Waiting until the day part is
  better than a count, which is why `advanceTime.until` exists; but nothing
  checks on the sleeper.
- **Client-side looping of `Wait(1)`.** A front-end could send ticks until it
  sees something bad. Rejected: the rules for "bad" would live in each
  front-end (a rules-in-the-UI regression, [CLAUDE.md](../../CLAUDE.md) rule 4),
  a second front-end would drift, and a night is twenty round trips and as many
  menus and status lines to throw away. The engine already runs the world
  tick by tick; asking its question there costs nothing.
- **A separate `Rest` action.** See above: it would duplicate the tick loop and
  collide with the `rest` survival rule's name.
- **Interrupt on any quest stage change.** A journal update is not a thing that
  wakes you; if the stage's `onEnter` does something that matters (a world
  event, a scene), that wakes you.

## Consequences

- `Wait` records `{"kind": "wait", "until": "dawn"}`; a plain wait's record is
  unchanged. A saved log replays to the same stopping point, since the checks
  read only state and the seeded streams the ticks already used.
- Two new events (`rest.interrupted`, `rest.ended`) and one new field on
  `PendingChoice` (`rest`). The web's `Action` type gains `{kind: "wait",
  until}`.
- **The wire changed for First Night.** It now offers the rest at dusk and
  night, so `web/src/test/crafting.json` was regenerated. The option sits after
  the exits and before the items, which **shifts item indices** in First Night's
  night menus (a saved log that chose an item by index at dusk or night would
  choose something else). `web/src/test/author.json` was regenerated for the
  new `restPrompt` wizard step. `frames.json` and every golden recording
  before `rest-until-morning` are unchanged.
- **Quests step per tick only inside a rest.** `Wait(n)`, `advanceTime` and
  travel advance the clock through `_advance` and judge quests once, after the
  action; a rest advances them every tick. Under a rest a quest therefore sees
  every day part it passes through, and elsewhere it does not. That divergence
  is deliberate for now and a follow-up (docs/plans/crafting.md) moves quest
  stepping into `_advance` for everything.
- `GameRules.restPrompt` is new, in `schemas/content.schema.json`, documented in docs/03, and has a wizard step.
- First Night wins by resting, and the interplay is the point: under the lean-to
  a rest is cut short by the campfire sinking to embers, the player rekindles
  and lies down again (`scripts/first_night_survival.py`, `sleeper`); one who
  never tends is woken by the fire, then by the cold (`snoozer`).
- A nightfall world event (First Night's chill) is narrated as the rest runs
  and wakes nobody by itself.
- Golden: `tests/golden_craft/rest-until-morning.json` over the `rest-test`
  fixture pack. Nothing else changed.
