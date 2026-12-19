"""What the world does to the people standing in it.

Weather that only reads nicely is scenery. Three things here turn it into
something a player has to plan around.

**Blanket effects.** A condition's `modify` reaches everyone exposed to it,
scaled by how hard it is doing whatever it is doing.

**Individual responses.** An entity's `env` block answers the weather in its
own way — an orc that fights better in the dark, a horse that will not go in
deep snow. Responses match on *tags* rather than on named conditions, so a snow
type invented three packs later affects everything that reacts to `cold`
without anyone touching it.

**Exposure.** The pool that makes a blizzard genuinely dangerous rather than
slow. It accumulates while the player is outdoors in cold, wet or severe
weather, is held off by endurance and by shelter, and past a threshold starts
taking the vital pool with it. Rest is its counterpart, and the cost of rest is
hours — which run down quest deadlines, move fronts, and let event pressure
keep rising. That is the whole point: "shelter here until it passes, or push on
cold" has to be a real decision with real stakes on both sides.

Everything is recomputed from scratch each tick and written into the ordinary
modifier list, rather than being a special case inside `stats.effective`. That
keeps the stat pipeline one readable order, and it means a debug overlay can
show *why* a troll's strength is 85 today by listing modifiers.

See docs/05-world-simulation.md § Layer 4.
"""

from __future__ import annotations

from mace.engine import needs
from mace.engine.conditions import all_hold
from mace.engine.context import RuleContext
from mace.engine.events import Event, StatChanged
from mace.engine.protection import (
    HazardReading,
    Protected,
    hazards_present,
    severity_factor,
)
from mace.engine.state import EntityState, Modifier
from mace.engine.world import Observation

__all__ = [
    "ENVIRONMENT",
    "EXPOSURE_THRESHOLD",
    "apply",
    "exposure_band",
    "exposure_relief",
    "exposure_status",
    "exposure_trend",
    "present_hazards",
]

#: The `source` every environmental modifier carries, so the whole set can be
#: dropped and rebuilt without disturbing a potion or a scene's own modifier.
ENVIRONMENT = "environment"

#: Exposure runs 0 to 1. Past this, it starts taking the vital pool.
EXPOSURE_THRESHOLD = 0.6

#: Where the bands a front-end words exposure by begin. Band 3 starts exactly
#: where damage does (`EXPOSURE_THRESHOLD`), so the word "being hurt by it"
#: is never said while hitpoints are safe, or withheld while they drain.
EXPOSURE_BAND_EDGES = (0.15, 0.35, EXPOSURE_THRESHOLD, 0.85)

#: How much exposure a tick of the worst possible weather adds, before
#: endurance and shelter. A little over three hours of a full-intensity
#: blizzard to reach the threshold, at thirty minutes a tick.
EXPOSURE_PER_TICK = 0.09

#: How much of a tick's exposure a point of endurance holds off. At the
#: hundred-point scale stats use, a hardy character takes about half.
ENDURANCE_RELIEF = 0.006

#: How fast exposure clears under a roof, per tick.
SHELTER_RECOVERY = 0.12

#: Damage to the vital pool per tick, per unit of exposure past the threshold.
EXPOSURE_DAMAGE = 12.0


def apply(
    context: RuleContext,
    events: list[Event],
    *,
    ticks: int = 0,
    hold_needs: bool = False,
) -> None:
    """Recompute what the weather is doing to everyone the player can see.

    Only the player and whoever is standing with them: those are the entities
    whose stats anything is about to read, and an orc three regions away whose
    stealth is not adjusted is not an observable difference. When combat
    arrives every combatant is in the room anyway.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    ticks : int
        How many ticks of world have just gone by. Zero rebuilds the modifiers
        without charging anybody another hour of standing out in it, which is
        what a caller wants when it is only making sure things are current.
    hold_needs : bool
        The ticks are a montage: exposure still charges, but hunger and
        thirst do not rise or harm.
    """
    observed = context.weather()
    state = context.state
    # A snapshot: a response's effects can remove or replace the very entity
    # that fired them, and what replaces it answers the weather next pass.
    here = [state.protagonist, *state.here()]
    before = set(state.entities)
    for entity in here:
        if state.entities.get(entity.instance_id) is not entity:
            continue
        _reset(entity)
        _blanket(entity, observed)
        _responses(entity, context, events)
    _elsewhere(context, events, {entity.instance_id for entity in here}, before)

    if ticks and "exposure" in context.game.rules.survival:
        _exposure(context, observed, events, ticks)
    # Hunger and thirst: after exposure, and on every pass even with no ticks,
    # so a meal lifts what hunger put on in the same action.
    needs.tick(context, events, 0 if hold_needs else ticks)


def _elsewhere(
    context: RuleContext, events: list[Event], seen: set[str], before: set[str]
) -> None:
    """Let what is out of sight answer the weather where it stands.

    A fire left burning at camp is doused by the rain that falls at camp, not
    the rain that happens to fall on the player. Only an entity whose `env`
    responses carry `effects` is evaluated this way, since a stat modifier on
    something the player cannot see is not an observable difference. Each is
    evaluated as if the player stood at its location, in instance-id order, and
    narration is dropped: nobody is there to hear it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    seen : set of str
        Instance ids already answered, because they are with the player.
    before : set of str
        The instances that existed when the pass began: what this pass made
        is first visited by the next.
    """
    state = context.state
    player = state.protagonist
    home = player.location
    for _key, entity in sorted(state.entities.items()):
        if entity.instance_id in seen or entity.instance_id not in before:
            continue
        if entity.location is None:
            continue
        if state.entities.get(entity.instance_id) is not entity:
            continue
        if not any(one.effects for one in context.definition(entity).env):
            continue
        player.location = entity.location
        try:
            made: list[Event] = []
            _reset(entity)
            _responses(entity, context, made)
        finally:
            player.location = home
        events.extend(event for event in made if event.kind != "narrate")


def _reset(entity: EntityState) -> None:
    """Drop the modifiers the environment put on an entity last tick.

    Parameters
    ----------
    entity : EntityState
        The instance.
    """
    entity.modifiers = [
        modifier for modifier in entity.modifiers if modifier.source != ENVIRONMENT
    ]


def _blanket(entity: EntityState, observed: Observation) -> None:
    """Apply the weather's own `modify` to someone standing out in it.

    Parameters
    ----------
    entity : EntityState
        The instance.
    observed : Observation
        The weather. Indoors, it has nothing to say about anybody's stats.
    """
    condition = observed.condition
    if condition is None or observed.sheltered:
        return
    for change in condition.modify:
        entity.modifiers.append(
            Modifier(
                stat=change.stat,
                add=(change.add or 0.0) * observed.intensity,
                mult=_scaled(change.mult, observed.intensity),
                label=condition.label,
                source=ENVIRONMENT,
            )
        )


def _responses(entity: EntityState, context: RuleContext, events: list[Event]) -> None:
    """Apply an entity's own answers to the conditions it finds itself in.

    A response's `modify` is held for as long as its `when` is. Its `effects`
    are one-shot: they fire on the tick the condition comes to hold, and not
    again until it has stopped holding and come back. That is what lets an
    unsheltered fire douse itself once, and a fire that is rekindled in the dry
    wait for the next rain.

    Parameters
    ----------
    entity : EntityState
        The instance.
    context : RuleContext
        The playthrough, for evaluating each response's conditions.
    events : list of Event
        Accumulator for what the effects say and do.
    """
    from mace.engine.effects import apply_all  # noqa: PLC0415 — effects use this

    definition = context.definition(entity)
    holding: set[int] = set()
    for position, response in enumerate(definition.env):
        if not all_hold(response.when, context):
            continue
        holding.add(position)
        for change in response.modify:
            entity.modifiers.append(
                Modifier(
                    stat=change.stat,
                    add=change.add or 0.0,
                    mult=change.mult if change.mult is not None else 1.0,
                    label=definition.name,
                    source=ENVIRONMENT,
                )
            )

    entering = sorted(holding - entity.responding)
    entity.responding = holding
    for position in entering:
        outcome = apply_all(
            definition.env[position].effects,
            context,
            source=f"env:{entity.instance_id}",
        )
        events.extend(outcome.events)
        if context.state.entities.get(entity.instance_id) is not entity:
            return


def _exposure(
    context: RuleContext,
    observed: Observation,
    events: list[Event],
    ticks: int,
) -> None:
    """Accumulate or shed exposure, and bite once there is enough of it.

    The player only. Exposure is a mechanic about the decision *the player*
    makes — push on or shelter — and giving every wandering NPC a cold-weather
    death spiral would be simulation for its own sake.

    One net change, clamped once to 0..1: what still bites adds, and what is
    kept off lets the body recover. With `c` the summed `weight × (1 −
    protection)`, exposure moves by `gain − SHELTER_RECOVERY × max(0, 1 − c) ×
    ticks`. At `c = 0` that is plain recovery; at `c ≥ 1` plain gain.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    observed : Observation
        The weather.
    events : list of Event
        Accumulator.
    ticks : int
        How many ticks of it the player just stood through.
    """
    player = context.state.protagonist
    present = present_hazards(context, observed)
    count = sum(reading.contribution for reading in present)

    relief = exposure_relief(context)
    player.exposure = min(
        1.0,
        max(
            0.0,
            player.exposure
            + _gain(count, observed.intensity, relief, ticks)
            - _recovery(count, ticks),
        ),
    )
    if count <= 0.0:
        return

    over = player.exposure - EXPOSURE_THRESHOLD
    if over <= 0:
        return

    pool = context.game.rules.vital_pool
    before = player.pools.get(pool)
    if before is None:
        return
    # Scaled by what still bites, so a fire under a roof stings less than the
    # open night. At `c >= 1` the factor is exactly 1.0 and `x * 1.0` is exact,
    # so the left-to-right order keeps the old arithmetic byte for byte.
    after = max(0.0, before - EXPOSURE_DAMAGE * over * min(1.0, count) * ticks)
    if after == before:
        return
    player.pools[pool] = after
    events.append(
        StatChanged(
            actor=player.instance_id,
            stat=pool,
            delta=round(after - before, 3),
            value=round(after, 3),
            reason=_reason(present, observed),
        )
    )


def exposure_relief(context: RuleContext) -> float:
    """The share of a tick's exposure the player's endurance lets through.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    float
        1 for no endurance, down to a floor of 0.15.
    """
    from mace.engine.stats import effective  # noqa: PLC0415

    player = context.state.protagonist
    endurance = effective(context.definition(player), player, "endurance")
    return max(0.15, 1.0 - endurance * ENDURANCE_RELIEF)


def _gain(count: float, intensity: float, relief: float, ticks: int) -> float:
    """What the hazards that still bite add to exposure.

    Parameters
    ----------
    count : float
        The sum of `weight × (1 − protection)` over the hazards present.
    intensity : float
        The weather's intensity, 0 to 1.
    relief : float
        What endurance lets through, from `exposure_relief`.
    ticks : int
        How many ticks.

    Returns
    -------
    float
        Zero when nothing bites.
    """
    if count <= 0.0:
        return 0.0
    severity = intensity * severity_factor(count)
    return EXPOSURE_PER_TICK * severity * relief * ticks


def _recovery(count: float, ticks: int) -> float:
    """What a tick sheds: all of `SHELTER_RECOVERY` at no bite, none at a whole one.

    Parameters
    ----------
    count : float
        The sum of `weight × (1 − protection)` over the hazards present.
    ticks : int
        How many ticks.

    Returns
    -------
    float
        `SHELTER_RECOVERY × max(0, 1 − count) × ticks`.
    """
    return SHELTER_RECOVERY * max(0.0, 1.0 - count) * ticks


def present_hazards(
    context: RuleContext,
    observed: Observation,
    protected: Protected | None = None,
) -> list[HazardReading]:
    """The hazards the exposure rule counts right now.

    The one place that decides it, so the rule and anything that shows the
    player what the rule is doing agree: nothing counts under a roof.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    observed : Observation
        The weather where the player is.
    protected : Protected or None
        The player's protection, if already worked out.

    Returns
    -------
    list of HazardReading
        In the game's hazard order; empty when the player is sheltered.
    """
    if observed.sheltered:
        return []
    return hazards_present(context, observed, protected)


def exposure_band(exposure: float) -> int:
    """Which band of exposure the player is in, 0 to 4.

    Parameters
    ----------
    exposure : float
        The player's exposure, 0 to 1.

    Returns
    -------
    int
        0 below 0.15; 1 from 0.15; 2 from 0.35; 3 past `EXPOSURE_THRESHOLD`,
        where hitpoints start to drain; 4 above 0.85. Front-ends turn it into
        words; the number itself is never shown.
    """
    low, mid, threshold, high = EXPOSURE_BAND_EDGES
    if exposure > high:
        return 4
    if exposure > threshold:
        return 3
    if exposure >= mid:
        return 2
    if exposure >= low:
        return 1
    return 0


def exposure_trend(
    exposure: float,
    present: list[HazardReading],
    intensity: float,
    relief: float = 1.0,
) -> str:
    """Which way the next tick will move exposure, by the rule `_exposure` applies.

    Parameters
    ----------
    exposure : float
        The player's exposure now, 0 to 1.
    present : list of HazardReading
        What `present_hazards` returned.
    intensity : float
        The weather's intensity now.
    relief : float
        What the player's endurance lets through. Only matters where protection
        is partial, since there the gain and the recovery are weighed.

    Returns
    -------
    {'rising', 'easing', 'steady'}
        By the sign of the net change: the gain from what still bites minus
        the recovery under `SHELTER_RECOVERY × max(0, 1 − c)`. `rising` when it
        is positive (including at exposure 1, where hitpoints keep falling),
        `easing` when negative and there is exposure left to shed, else
        `steady`.
    """
    count = sum(reading.contribution for reading in present)
    net = _gain(count, intensity, relief, 1) - _recovery(count, 1)
    if net > 0.0:
        return "rising"
    return "easing" if net < 0.0 and exposure > 0.0 else "steady"


def exposure_status(
    exposure: float,
    present: list[HazardReading],
    trend: str,
    *,
    indoors: bool = False,
    game_over: bool = False,
) -> str:
    """How the player stands against the weather, in one word.

    Parameters
    ----------
    exposure : float
        The player's exposure now, 0 to 1.
    present : list of HazardReading
        What `present_hazards` returned.
    trend : str
        What `exposure_trend` returned.
    indoors : bool
        Whether the player is under a roof (`Observation.sheltered`), which
        shelters from everything even though no hazard is then present.
    game_over : bool
        Whether the game has ended; then there is nothing to report.

    Returns
    -------
    {'none', 'sheltered', 'recovering', 'exposed', 'hurting'}
        `none` once the game is over. `hurting` when exposure is past the
        damage threshold (band 3) *and* something bites (`c > 0`), exactly
        when damage is dealt. Else `exposed` while the trend is rising. Else,
        not rising: `sheltered` when a source keeps off a hazard that is
        present (or the player is indoors); `recovering` when nothing is
        sheltering them but exposure is above 0 (the weather cleared); else
        `none`.
    """
    if game_over:
        return "none"
    biting = sum(reading.contribution for reading in present) > 0.0
    if exposure_band(exposure) >= 3 and biting:
        return "hurting"
    if trend == "rising":
        return "exposed"
    if indoors or any(reading.protection > 0.0 for reading in present):
        return "sheltered" if (exposure > 0.0 or present) else "none"
    return "recovering" if exposure > 0.0 else "none"


def _reason(present: list[HazardReading], observed: Observation) -> str:
    """Name what is doing the damage.

    Parameters
    ----------
    present : list of HazardReading
        The hazards counted this tick, in the game's order.
    observed : Observation
        The weather, whose own name is the fallback.

    Returns
    -------
    str
        The `say` of the hazard contributing most (the first listed wins a
        tie), or else the weather's name, or else "the cold".
    """
    main: HazardReading | None = None
    for reading in present:
        if main is None or reading.contribution > main.contribution:
            main = reading
    if main is not None and main.say:
        return main.say
    return observed.label or "the cold"


def _scaled(mult: float | None, intensity: float) -> float:
    """Scale a multiplier toward 1 by how hard the weather is trying.

    Parameters
    ----------
    mult : float or None
        The authored multiplier.
    intensity : float
        0 to 1.

    Returns
    -------
    float
        The multiplier as it applies at this intensity.
    """
    if mult is None:
        return 1.0
    return 1.0 + (mult - 1.0) * intensity
