"""Fixtures that come and go: placed, removed, replaced, and burnt down.

A recipe's `place` output, the `place`, `removeEntity` and `replaceEntity`
effects, and a `lifespan` running out all end the same way: an entity instance
appears in `state.entities`, or disappears from it. This module is the one
place that happens, so they cannot disagree about what a placed campfire starts
with or where its replacement stands.

Nothing here reads the clock or a random stream. Anything that walks the
instances does so in instance-id order.
"""

from __future__ import annotations

from mace.content.ids import split
from mace.engine.context import RuleContext
from mace.engine.events import (
    EntityExpired,
    EntityPlaced,
    EntityRemoved,
    Event,
    Narrated,
)
from mace.engine.state import EntityState

__all__ = ["expire", "find", "place", "remove", "replace", "settle"]


def place(
    context: RuleContext,
    reference: str,
    location: str | None,
    events: list[Event] | None = None,
    *,
    transient: bool = False,
) -> str:
    """Set an entity down at a location.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    reference : str
        The entity's definition, as content wrote it.
    location : str or None
        Where. None is where the player stands.
    events : list of Event or None
        Accumulator for `entity.placed`; None says nothing.
    transient : bool
        Whether it goes when the player moves on. A placed fixture stays.

    Returns
    -------
    str
        The new instance's id.
    """
    from mace.engine.step import spawn  # noqa: PLC0415 — the runner owns it

    where = context.state.location if location is None else location
    instance = spawn(reference, context, where, transient=transient)
    made = context.state.entities[instance]
    made.fresh = True
    if events is not None:
        events.append(EntityPlaced(made.definition, instance, where))
    return instance


def find(context: RuleContext, reference: str) -> EntityState | None:
    """Find the instance a reference means.

    An instance id (the ones with a `#`) means that instance. A definition
    means the one standing where the player is, or failing that the first
    anywhere, by instance id. The player is never found: nothing here takes
    the protagonist out of the world.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    reference : str
        An instance id or a definition reference.

    Returns
    -------
    EntityState or None
        The instance, or None when nothing matches.
    """
    state = context.state
    if "#" in reference:
        direct = state.entities.get(reference)
        return None if direct is None or direct.instance_id == state.player else direct
    wanted = context.qualify(reference, "entities")
    matches = [
        entity
        for _key, entity in sorted(state.entities.items())
        if entity.definition == wanted and entity.instance_id != state.player
    ]
    here = [entity for entity in matches if entity.location == state.location]
    found = here or matches
    return found[0] if found else None


def remove(
    context: RuleContext,
    entity: EntityState,
    events: list[Event] | None = None,
    why: str = "removed",
) -> None:
    """Take an instance out of the world.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    entity : EntityState
        The instance.
    events : list of Event or None
        Accumulator for `entity.removed`; None says nothing.
    why : str
        The `why` the event carries.
    """
    if context.state.entities.get(entity.instance_id) is not entity:
        return
    del context.state.entities[entity.instance_id]
    if events is not None:
        events.append(
            EntityRemoved(entity.definition, entity.instance_id, entity.location, why)
        )


def replace(
    context: RuleContext,
    entity: EntityState,
    reference: str,
    events: list[Event] | None = None,
) -> str:
    """Swap an instance for a fresh one, where it stood.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    entity : EntityState
        The instance to replace.
    reference : str
        The definition that takes its place.
    events : list of Event or None
        Accumulator for the removal and the placing; None says nothing.

    Returns
    -------
    str
        The new instance's id.
    """
    remove(context, entity, events, "replaced")
    return place(
        context, reference, entity.location, events, transient=entity.transient
    )


def settle(context: RuleContext) -> None:
    """Tidy what an action or a tick left behind.

    Instances put into the world are no longer new: the next tick counts
    against their lifespan. And a tool's remaining uses are forgotten once the
    player has none of it left, so a fresh copy later starts fresh.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    """
    state = context.state
    for entity in state.entities.values():
        entity.fresh = False
    player = state.protagonist
    for item in [
        item
        for item in player.uses_left
        if player.inventory.get(item, 0) <= 0 and item not in player.equipment.values()
    ]:
        del player.uses_left[item]


def expire(context: RuleContext, ticks: int, events: list[Event]) -> None:
    """Run every lifespan down by the ticks that have gone by.

    An instance whose count reaches zero is removed, or replaced by its
    definition's `becomes`. The replacement starts its own lifespan fresh. An
    instance that was put into the world during this action does not count the
    tick that made it. The player is told only when they are standing there
    and the content says something.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    ticks : int
        How many world ticks have just passed.
    events : list of Event
        Accumulator.
    """
    if ticks <= 0:
        return
    state = context.state
    for _key, entity in sorted(state.entities.items()):
        if (
            entity.lifespan is None
            or state.entities.get(entity.instance_id) is not entity
        ):
            continue
        if entity.fresh:
            continue
        entity.lifespan -= ticks
        if entity.lifespan > 0:
            continue
        lifespan = context.definition(entity).lifespan
        becomes = None
        if lifespan is not None and lifespan.becomes is not None:
            owner, _ = split(entity.definition)
            becomes = context.library.resolve(
                lifespan.becomes, "entities", within=owner or state.pack
            )
        at = entity.location
        if becomes is None:
            remove(context, entity)
        else:
            replace(context, entity, becomes)
        events.append(EntityExpired(entity.instance_id, entity.definition, becomes, at))
        if lifespan is not None and lifespan.say and at == state.location:
            events.append(Narrated(lifespan.say))
