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
from mace.engine.craft.minutes import world_minutes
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
    made: bool,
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
    made : bool
        Whether the player made it: true for a recipe's `place` output, for a
        `place` effect run by a recipe or that says `made: true`, and for a
        replacement of something already made. False for what content set down
        on its own (an authored torch burning down to a stub).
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
    placed = context.state.entities[instance]
    placed.fresh = True
    placed.made = made
    if events is not None:
        events.append(EntityPlaced(placed.definition, instance, where))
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

    Notes
    -----
    The replacement inherits `made` from what it replaces, so a made fire's
    embers are made and an authored torch's stub is not.

    Returns
    -------
    str
        The new instance's id.
    """
    remove(context, entity, events, "replaced")
    return place(
        context,
        reference,
        entity.location,
        events,
        made=entity.made,
        transient=entity.transient,
    )


def settle(context: RuleContext, *, ending: bool = True) -> None:
    """Tidy what an action or a tick left behind.

    Instances put into the world are not yet counting against their
    lifespan: that starts when the action that made them is over, so an action
    that spans several ticks does not age what it has just made. `ending` says
    this is the sync at the end of the action; only then is an instance no
    longer new, and one whose lifespan is in minutes starts its clock. (Things
    that were never new, such as what an author placed at game start, start at
    once.) A tool's remaining uses are forgotten once the player has none of it
    left, so a fresh copy later starts fresh.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    ending : bool
        Whether this is the sync that ends an action, rather than one of the
        syncs for the ticks inside it.
    """
    state = context.state
    now = world_minutes(context)
    for entity in state.entities.values():
        if entity.fresh and not ending:
            continue
        entity.fresh = False
        if entity.expires_at is None:
            minutes = _minutes_of(context, entity)
            if minutes is not None:
                entity.expires_at = now + minutes
    player = state.protagonist
    for item in [
        item
        for item in player.uses_left
        if player.inventory.get(item, 0) <= 0 and item not in player.equipment.values()
    ]:
        del player.uses_left[item]


def expire(context: RuleContext, ticks: int, events: list[Event]) -> None:
    """Run every lifespan down, and end those that have run out.

    A lifespan in ticks loses the ticks that have gone by. One in minutes ends
    when the world's minutes reach its `expires_at`, and is looked at on every
    sync, tick or not, so ten minutes at the Workbench can burn a fire out.
    An instance whose life is over is removed, or replaced by its definition's
    `becomes`. A replacement with a lifespan in minutes starts from the exact
    minute the old one ended, so a chain of them loses nothing; one in ticks
    starts fresh. An instance put into the world during this action does not
    count against its lifespan yet. The player is told only when they are
    standing there and the content says something.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    ticks : int
        How many world ticks have just passed; zero after an action that spent
        none.
    events : list of Event
        Accumulator.
    """
    state = context.state
    if ticks > 0:
        for _key, entity in sorted(state.entities.items()):
            if (
                entity.lifespan is None
                or state.entities.get(entity.instance_id) is not entity
                or entity.fresh
            ):
                continue
            entity.lifespan -= ticks
            if entity.lifespan <= 0:
                _end(context, entity, events)

    now = world_minutes(context)
    while True:
        due = [
            entity
            for _key, entity in sorted(state.entities.items())
            if entity.expires_at is not None and entity.expires_at <= now
        ]
        if not due:
            break
        for entity in due:
            _end(context, entity, events)


def _end(context: RuleContext, entity: EntityState, events: list[Event]) -> None:
    """End an instance's life: remove it, or replace it by its `becomes`.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    entity : EntityState
        The instance whose lifespan has run out.
    events : list of Event
        Accumulator.
    """
    state = context.state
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
        made = state.entities[replace(context, entity, becomes)]
        minutes = _minutes_of(context, made)
        if minutes is not None and entity.expires_at is not None:
            made.expires_at = entity.expires_at + minutes
    events.append(EntityExpired(entity.instance_id, entity.definition, becomes, at))
    if lifespan is not None and lifespan.say and at == state.location:
        events.append(Narrated(lifespan.say))


def _minutes_of(context: RuleContext, entity: EntityState) -> int | None:
    """The minutes an instance's definition says it lasts, if it counts in them.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    entity : EntityState
        The instance.

    Returns
    -------
    int or None
        None when the definition has no lifespan, or counts it in ticks.
    """
    lifespan = context.definition(entity).lifespan
    return None if lifespan is None else lifespan.minutes
