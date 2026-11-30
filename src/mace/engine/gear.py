"""Worn gear: putting things on, taking them off, and what that holds.

One place owns the bookkeeping so a menu option, a fight's `equip:<item>`
response and an `equip` effect all do the same thing. The rule is small:
equipping moves an item from the pack into its slot (and whatever was in the
slot back to the pack); an item's `worn.modify` is held as ordinary
`Modifier`s sourced `worn:<item id>` for exactly as long as it stays
equipped. `worn.states` is not stored at all — a fight reads it off what is
equipped when it builds its fighters (docs/07-combat.md § Worn gear).

Nothing here narrates; callers say what happened in their own voice.
"""

from __future__ import annotations

from mace.content import Library
from mace.content.ids import split
from mace.engine.conditions import RuleError
from mace.engine.events import Event, InventoryChanged
from mace.engine.state import EntityState, Modifier
from mace.model import Entity
from mace.model.entity import ItemProps

__all__ = [
    "WORN_SOURCE",
    "can_equip",
    "equip",
    "item_named",
    "unequip_item",
    "unequip_slot",
    "worn_modifiers",
]

#: Prefix of the `source` of a modifier a worn item holds.
WORN_SOURCE = "worn:"


def item_named(item_id: str, library: Library) -> Entity:
    """Look an item definition up by qualified id.

    Parameters
    ----------
    item_id : str
        Qualified entity id.
    library : Library
        The loaded content.

    Returns
    -------
    Entity
        The definition.

    Raises
    ------
    RuleError
        If the content is no longer there.
    """
    pack_id, local_id = split(item_id)
    found = None
    if pack_id is not None:
        found = library.pack(pack_id).entities.get(local_id)
    if found is None:
        raise RuleError(f"`{item_id}` is not an item any more")
    return found


def can_equip(props: ItemProps | None) -> bool:
    """Whether an item can be put on or wielded at all.

    Parameters
    ----------
    props : ItemProps or None
        The item block.

    Returns
    -------
    bool
        True when it has an `equipSlot`.
    """
    return props is not None and props.equip_slot is not None


def worn_modifiers(item_id: str, item: Entity) -> list[Modifier]:
    """The stat modifiers an item holds while it is worn.

    Parameters
    ----------
    item_id : str
        Qualified item id, for the modifier's `source`.
    item : Entity
        Its definition.

    Returns
    -------
    list of Modifier
        One per `worn.modify` entry, in authored order; empty for gear that
        holds none. No expiry: they last until the item comes off.
    """
    props = item.item
    if props is None or props.worn is None:
        return []
    return [
        Modifier(
            stat=one.stat,
            add=float(one.add or 0.0),
            mult=float(one.mult if one.mult is not None else 1.0),
            label=item.name,
            source=f"{WORN_SOURCE}{item_id}",
        )
        for one in props.worn.modify
    ]


def _give(actor: EntityState, item_id: str, delta: int, events: list[Event]) -> None:
    """Move one item in or out of a pack, with the event.

    Parameters
    ----------
    actor : EntityState
        Whose pack.
    item_id : str
        Qualified item id.
    delta : int
        +1 or -1.
    events : list of Event
        Accumulator.
    """
    left = max(actor.inventory.get(item_id, 0) + delta, 0)
    if left:
        actor.inventory[item_id] = left
    else:
        actor.inventory.pop(item_id, None)
    events.append(InventoryChanged(actor.instance_id, item_id, delta, left))


def unequip_slot(actor: EntityState, slot: str, events: list[Event]) -> str | None:
    """Take whatever is in a slot off and put it in the pack.

    Parameters
    ----------
    actor : EntityState
        Who is undressing.
    slot : str
        The slot.
    events : list of Event
        Accumulator.

    Returns
    -------
    str or None
        The qualified id of what came off, or None when the slot was empty.
    """
    item_id = actor.equipment.pop(slot, None)
    if item_id is None:
        return None
    actor.modifiers = [
        m for m in actor.modifiers if m.source != f"{WORN_SOURCE}{item_id}"
    ]
    _give(actor, item_id, 1, events)
    return item_id


def unequip_item(
    actor: EntityState, item_id: str, library: Library, events: list[Event]
) -> str:
    """Take a particular item off, wherever it is worn.

    Parameters
    ----------
    actor : EntityState
        Who is undressing.
    item_id : str
        Qualified item id.
    library : Library
        The loaded content.
    events : list of Event
        Accumulator.

    Returns
    -------
    str
        The slot it came out of.

    Raises
    ------
    RuleError
        If it is not being worn.
    """
    for slot, worn in sorted(actor.equipment.items()):
        if worn == item_id:
            unequip_slot(actor, slot, events)
            return slot
    name = item_named(item_id, library).name
    raise RuleError(f"you are not wearing the {name}")


def equip(
    actor: EntityState, item_id: str, library: Library, events: list[Event]
) -> Entity:
    """Put an item from the pack into its slot, sending the old occupant back.

    Parameters
    ----------
    actor : EntityState
        Who is equipping.
    item_id : str
        Qualified item id.
    library : Library
        The loaded content.
    events : list of Event
        Accumulator.

    Returns
    -------
    Entity
        The item's definition, so a caller can name it.

    Raises
    ------
    RuleError
        If the actor holds none of it, or it has no `equipSlot`.
    """
    definition = item_named(item_id, library)
    props = definition.item
    if props is None or props.equip_slot is None:
        raise RuleError(f"`{definition.name}` is not something you can wear or wield")
    if actor.inventory.get(item_id, 0) < 1:
        raise RuleError(f"you have no {definition.name}")

    _give(actor, item_id, -1, events)
    unequip_slot(actor, props.equip_slot, events)
    actor.equipment[props.equip_slot] = item_id
    actor.modifiers.extend(worn_modifiers(item_id, definition))
    return definition
