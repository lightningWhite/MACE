# ADR-0022 — Use these on those: crafting by roles, not by verbs

**Status:** Accepted (engine, model, CLI and docs built; the web Workbench and
the First Night content are still to come, and a third playtest after them)

## Context

[ADR-0017](0017-crafting-by-discovery.md) made a craft attempt a selection of
things plus a **verb**: the player ticks tinder and dry grass and flint, then
picks Strike from a list. [ADR-0021](0021-discovery-by-feedback.md) added
feedback on top. The second playtest, of `packs/games/first-night` on the
owner's phone, showed that the verb list was in the way:

- **Verbs forced the player's intent into the author's vocabulary.** The
  player who wants to light the tinder with the flint has to guess whether the
  author called that Strike, Combine, Heat or Light. A right idea in the wrong
  word failed, and the failure said nothing about the word.
- **Exact matching punished a correct pair of alternatives.** The campfire
  wants tinder, and dry grass is tinder too. A player who selected *both* the
  tinder and the dry grass, two valid answers for one part, got a miss, because
  the selection no longer matched the recipe's parts one for one.
- **What the player does is not a verb, it is a direction.** The knife is used
  *on* the husk. The flint is struck *on* the tinder. Nobody thinks "I will now
  Cut"; they think "this, on that".

## Decision

**A craft attempt is "use THESE on THOSE".** The player picks what to use
(none, one, or several things), then what to use it on (the same). Two tap
steps, a numbered list on the terminal.

- A recipe has two roles. `using` is what is used (not consumed unless the
  part says `consumed: true`); `targets` is what is worked on (consumed unless the
  part says `consumed: false`). A part may take `anyOf` alternatives: tinder
  or dry fibre, two things that each do for one part.
- A selection matches a recipe when each thing selected is wanted in the role
  it was selected in, and nothing is left over, nothing is missing. Several
  things may stand for one part (tinder and dry grass), when the part takes
  alternatives. A stray thing means no match.
- Every recipe that matches is a candidate. One candidate is done. Several
  ask the player which was meant (`craft.choose`), in the words of each
  recipe's verb (its name and prompt), never the recipe's own name.
- Verbs shrink to words: a name and a prompt, for the question above and for
  Think's generic hint. A verb gates nothing, costs nothing and says nothing.
  A recipe's `verb` is optional.
- What a wrong guess turns into is a **craft fallback**, at pack level, role
  aware: "a fire used on food chars the food", "food used in a fire is gone".
  A near miss can be `swapped` (the right things, the wrong way round) and
  has `extraUsing` / `extraTargets`.
- A tried guess is remembered as the sorted things used and the sorted things
  worked on, so using A on B and B on A are two guesses.
- The bench highlights, from what has been picked so far, everything that goes
  with it (docs/15 § Highlighting what goes with the pick). The engine sends
  opaque groups, never recipe ids, and under `strict` none.

This supersedes the **verb-selection parts of ADR-0017**: the verb as part of
the player's attempt, verb-gated recipes and cards, verb `needs` and `say`,
verb fallbacks, and the shadowing rules for verbs of the same name. Everything
else in ADR-0017 stands: discovery, know-how in state, the cards, `when`,
`chance`, and the rest.

**The role is spelled `targets`, never `on`.** The player's words are "use
these on those", but a content key `on:` is the boolean `true` to YAML 1.1,
which PyYAML and many editors follow (the GitHub Actions gotcha). Reading all
content as YAML 1.2 would silently change `yes`/`no`/`on`/`off` for every
pack, including community packs, so the key is renamed instead: `using` and
`targets` in recipes and craft fallbacks, `extraUsing` and `extraTargets` in
near misses, `lose: {using, targets}`, the `Craft` action, `asUsing` and
`asTarget` on the bench, and a card part's `role` of `using` or `target`. "On"
survives only in front-end text.

## Alternatives

- **Keep verbs.** The finding above is the case against. The playtest did not
  ask for more verbs or a better list; it asked for the word to stop mattering.
- **Drag and drop.** Dragging one thing onto another is the natural gesture
  with a mouse. On a phone it fights scrolling, hides the list behind the
  finger, and has no equivalent on a terminal. Two tap steps (pick what to
  use; pick what to use it on) work the same everywhere, and let a player pick
  several things per step.
- **Roles only as a thinking aid.** Roles could stay in the author's head and
  the matcher could ignore them: a selection is a set. Rejected because fish
  on fire is not fire on fish: one cooks it, the other drops it in the coals.
  Order is part of the idea, and the feedback (swapped warmth, role-aware
  fallbacks) depends on it.

## Consequences

- Every content pack that wrote `inputs`, `tools`, verb `needs`/`say`/
  `fallbacks` or near-miss `extra`/`verb` has to move. The First Night pack
  does not validate until it has.
- A new wire: `Craft` carries `using`, `targets` and an optional `choice`; a
  `craft.choose` event; `craft.failed` and `craft.refused` carry no verb; a
  card's parts say their role. Every front-end is written against it.
- `game.rules.crafting` gains `tryMinutes` (what a failed try costs) and
  `nothing` (the line when nothing was written), taking over from the verb's
  `minutes` and `say`.
- Two recipes can now claim the same selection; authors see it as a
  disambiguation question in play, and the validator does not forbid it.
- The golden crafting replays all changed, intentionally.
