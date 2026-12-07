# ADR-0019 — Lots: items that differ by grade and freshness

**Status:** Accepted (designed; not yet built)

## Context

Two crafting features need copies of the same item to differ:

- **Quality.** A master's spear should hit harder and last longer than a
  novice's (docs/15 § Quality).
- **Spoilage.** Clams dug today and clams dug yesterday go off at different
  times (docs/15 § Things that don't keep).

The engine's inventory is a count per item id (`EntityState.inventory: dict[str,
int]`). The only per-copy state is `ammo`, kept for the copy in use while every
other copy is assumed fresh.

## Decision

- **Inventory becomes a list of lots.** A lot is an item id, a quantity, and
  optionally a `grade` and a `spoilsAt` time. That time is on its holder's
  spoil clock, which runs faster in the heat and stops when frozen (docs/15 §
  Heat and cold), so everything in one pack ages at the same rate. Copies
  equal on all of these stack. An item that is neither `graded` nor `spoils` is always a single lot,
  so every existing game behaves exactly as before.
- **Good materials count.** An input's `item.quality`, or its grade, moves the
  grade roll by up to about one grade.
- **Grades are four fixed ids** (`poor`, `standard`, `fine`, `superb`) with
  default multipliers on damage, armor, uses and value, which an item can
  override. The words shown to the player are the game's own
  (`game.grades`).
- **Wear stays per copy in use**, generalising today's `ammo` record to the new
  `uses` field.
- **Perishable batches that turn within one `warn` window merge**, taking the
  earlier time, so the pack doesn't fill with one-clam batches.
- **The engine picks the lot** when an action names an item: soonest to spoil
  first, lowest grade first as a crafting input, highest grade first to equip.
  Actions may name a grade to override.
- **Lots land first as a pure refactor**, with no grades or spoilage, and every
  golden file must come out unchanged. Grades and spoilage follow as their own
  steps.

## Alternatives

- **Every item its own instance with an id.** The most general, and what
  per-item names, engravings or a continuous durability bar would need. But a
  pack of forty sticks becomes forty entries on the wire, in saves and in the
  UI, and every rule that counts items gets harder. Nothing designed so far
  needs more than lots give.
- **Grades as separate items** (`crude-spear`, `fine-spear`, ...). No engine
  change, but four times the content for every graded item, recipes that need
  four outputs, and conditions that have to list every variant.
- **Continuous quality (0–100) instead of grades.** Finer, but nothing would
  stack, and a player can't tell 63 from 67. Four grades are legible.
- **Spoilage as a freshness meter on the whole stack.** Simpler, but buying
  fresh fish would make the old fish fresh.
- **Spoilage per copy with no merging.** Accurate, but a day of digging clams
  one at a time would be a dozen lines in the pack.

## Consequences

- The inventory, containers, merchants, the view-model and the wire all carry
  lots. The wire changes, so `web/src/test/frames.json` is regenerated, and
  every front-end shows grade and freshness.
- `InventoryChanged` and related events carry `grade` where there is one.
- Prices read the grade multiplier. A spoiling batch's price is left to the
  market design as it stands; a merchant buying rotten clams is an author's
  choice.
- Leaves room for per-instance items later if a game needs named or engraved
  things. Nothing here makes that harder.
