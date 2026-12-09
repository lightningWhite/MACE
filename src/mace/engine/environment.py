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

from mace.engine.conditions import all_hold
from mace.engine.context import RuleContext
from mace.engine.events import Event, StatChanged
from mace.engine.protection import (
    HazardReading,
    hazards_present,
    severity_factor,
)
from mace.engine.state import EntityState, Modifier
from mace.engine.world import Observation

__all__ = [
    "ENVIRONMENT",
    "EXPOSURE_THRESHOLD",
    "apply",
]

#: The `source` every environmental modifier carries, so the whole set can be
#: dropped and rebuilt without disturbing a potion or a scene's own modifier.
ENVIRONMENT = "environment"

#: Exposure runs 0 to 1. Past this, it starts taking the vital pool.
EXPOSURE_THRESHOLD = 0.6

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


def apply(context: RuleContext, events: list[Event], *, ticks: int = 0) -> None:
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
    from mace.engine.stats import effective  # noqa: PLC0415

    player = context.state.protagonist
    present = hazards_present(context, observed) if not observed.sheltered else []
    count = sum(reading.contribution for reading in present)

    if count <= 0.0:
        player.exposure = max(0.0, player.exposure - SHELTER_RECOVERY * ticks)
        return

    endurance = effective(context.definition(player), player, "endurance")
    relief = max(0.15, 1.0 - endurance * ENDURANCE_RELIEF)
    severity = observed.intensity * severity_factor(count)
    player.exposure = min(
        1.0, player.exposure + EXPOSURE_PER_TICK * severity * relief * ticks
    )

    over = player.exposure - EXPOSURE_THRESHOLD
    if over <= 0:
        return

    pool = context.game.rules.vital_pool
    before = player.pools.get(pool)
    if before is None:
        return
    after = max(0.0, before - EXPOSURE_DAMAGE * over * ticks)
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
