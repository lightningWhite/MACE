# ADR-0018 — Practice and gathering: craft skills, and supplies that run low

**Status:** Accepted (designed; not yet built)

## Context

ADR-0017 settled how the player discovers recipes. Two things were left over:

- **Practice.** A known recipe was one tap forever, so making the twentieth
  fire felt like making the first. Players should get better at what they do,
  so that know-how grows in value.
- **Gathering.** Crafting needs materials. Hand-placing every stick as an
  entity doesn't scale, and a supply that never runs out takes away the reason
  to explore.

The engine already has per-actor `skills` (0–100) that grow with use on a
diminishing-returns curve (weapon skill, docs/07 § Growth), and encounter tables
that pick weighted entries under conditions. The design is in
[docs/15](../15-crafting.md) § Practice and § Gathering.

## Decision

- **Craft skills are ordinary `skills` entries**, named by recipes (`skill:
  firecraft`) and forage tables (`skill: foraging`). They aren't declared
  anywhere; validation checks that anything granting a skill names one the
  game trains.
- **Practice makes things quicker, surer, and possible.** Time shrinks to half
  at mastery, a recipe's `chance` closes most of its gap to certain, and
  `needsSkill` lets a recipe be discovered before it can be made. Skill also
  raises what a search finds.
- **Growth comes only from real attempts.** A success trains a full step and a
  right-but-failed attempt half a step, on the weapon-skill curve. Guesses
  that match nothing train nothing. A recipe's `teachesUpTo` caps how far it can
  train, so trivial recipes can't be ground to mastery.
- **Gathering is forage tables**, built like encounter tables: weighted
  entries, each with a gathering verb, conditions, and a **stock** that falls
  with each find and **regrows** over time. They attach to locations, to
  regions as a fallback, and to fixtures (a palm, a fallen tree, a snare).
- **Gathering verbs are the crafting verbs**, marked `for: gather`, with the
  same `needs`. A greyed "Fish: you'd need a spear" is what links the two
  halves of the loop.
- **Regrowth is computed lazily** from ticks elapsed when a source is next
  touched, never ticked across the whole map.

## Alternatives

- **One crafting skill for everything.** Simpler, but a castaway who has made
  forty fires is no better at weaving. Named skills cost nothing extra, since
  the engine already keys skills by name.
- **Declared skill objects** (a `skills/` collection with names and level
  words). It would catch typos at the source, but it's another thing for an
  author to make. Checking that every granted skill is trained by something
  catches the typos that matter.
- **Skill as a hard gate only** (can't make it below N). That turns practice
  into a level treadmill. Making the same recipe quicker and surer makes every
  point of skill felt, not only the thresholds.
- **Unlimited finds with a cooldown per search.** Simpler, but it never makes
  the player move on, and moving on, into weather and encounters, is what makes
  the map matter.
- **Stock per place rather than per entry.** Fewer numbers, but it can't
  express a beach with endless sand and finite driftwood.
- **A separate list of gathering actions.** Gathering verbs reuse the verb
  object instead, so `needs`, `cannot`, and learning a verb (`learnVerb`) all
  work the same way in both places.

## Consequences

- New content collection `forage/`; new `Gather` action; `gather.*` and
  `skill.improved` events; `skillAtLeast` condition; `adjustSkill` effect;
  a `forage` RNG stream; per-source stock in session state.
- Backgrounds can grant craft skills, so "grew up on a fishing boat" means
  something in a survival game.
- The practice numbers (half time, 80% of the chance gap, a draw at 50 and 90)
  are first guesses, to be tuned in the castaway game.
- The dependency chart learns that a forage entry provides its item, which is
  what lets it check a recipe's inputs can actually be got.
