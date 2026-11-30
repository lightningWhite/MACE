# ADR-0016 — Enemy footwork into the sweet band

**Status:** Accepted

## Context

[ADR-0010](0010-linear-range-in-combat.md) gave moves a range band and let an
engine-played attacker spend a meter turn on footwork instead of telegraphing
— but only when its drawn move was *strictly* outside `[min, max]`. A move
sitting at the zero-effectiveness edge of its band was "attemptable, just
weak", so the attacker swung for nothing, every time, forever.

Fights open at the far edge of the player's weapon sweet spot (`sweetMax`;
3 ft unarmed, 3.5 ft with the reaping hook). Anything whose own sweet band
sits well inside that is crippled from the first exchange: `fantasy.core:bite`
(sweet 0.5–2.5 ft) lands at a third of its effect against a 3.5 ft hook and
at nothing against a 4 ft sword. Short-reach enemies were harmless, and the
player was never rewarded for reading them, because there was nothing to
read.

## Decision

An engine-played attacker also takes the footwork beat when the move it drew
would land at a range factor **below `FOOTWORK_BELOW` (0.5)** at the current
distance, not only when the move cannot reach at all.

- The beat is the same one `_close_in` already is: same `MOVE_COST`, charged
  outright; an attacker that cannot afford it stops to catch its breath, the
  same beat (and line) as a fighter too winded to swing; the drawn move goes
  back where it came from, so a pattern stays learnable.
- It moves toward the **midpoint of the sweet band**. For a reachable-but-weak
  move it stops there rather than at full speed, so a three-foot step cannot
  overshoot a narrow band into the weak region on its far side and oscillate.
  The out-of-reach case keeps its old behaviour (full speed) so nothing that
  already moved changes how it moves.
- A move already at or above the threshold never costs a beat.

The threshold is a named constant in `mace.engine.combat.fight`, next to
`MOVE_COST` and `BASE_MOVE_STEP`.

### A retreating player cannot pin an enemy for free

The worry is a player who steps out every exchange, forcing the enemy to walk
instead of swing. The costs say otherwise:

- The player's step costs `MOVE_COST × (feet moved / step)`, the enemy's
  costs `MOVE_COST` flat — equal over a full step, and the speed clamp is the
  same formula, so an equal-speed enemy always closes what the player opened.
- The enemy telegraphs on the beat after it closes, so every exchange still
  has a swing in it. Distance bought is distance for one exchange.
- The enemy pays for footwork *and* swings from the same pool; when it cannot,
  it is winded and gives the player an opening. A test pins the outcome: a
  player backing off every exchange sees the enemy follow, then run dry.

A *faster* enemy follows with steps to spare; a *slower* one falls behind and
simply stays out of reach, which is the point of speed.

## Alternatives considered

**Lower `fight` opening distance for short-reach enemies.** Fights open at the
player's weapon edge by design (a bow should open at 40 ft). Making the enemy
move is the same answer the existing out-of-reach case already gives.

**Retune every short-reach move to a wider band.** Fixes the shipped wolf and
nothing else, and every author would have to rediscover it. The engine should
not let a move be silently harmless.

**Zero-factor only** (a threshold of epsilon). Closes the "edge forever" hole
but leaves a move at 0.1 effectiveness as pointless as before.

## Consequences

- **Balance moves.** Wolves are no longer toothless against a long weapon:
  against the reaping hook a lone wolf is now beaten by a novice 16% of the time
  instead of 63%, and two wolves are a real fight. The balance table in
  [07-combat.md](../07-combat.md#where-the-balance-actually-sits) is
  re-measured. Gorm and Captain Orin are unchanged. No golden replay changed.
- Content with a deliberately weak move (a clumsy swing at the edge of its
  band) now walks into its sweet band first. An author who wants an enemy that
  stands off should give the move a range that sits where the enemy stands.
- Short-reach enemies against ranged players give the player the same
  closing/kiting texture ranged enemies already had.
