"""Trying things at the Workbench, and making what is already known.

Both actions end the same way: a recipe's parts are used up, its output goes
into the pack, and its minutes pass. They differ only in how the parts were
chosen — by the player's selection, or by the rule in `make`.

Nothing here moves the clock. Each attempt returns the minutes it took and the
effects it applied, and the step runner turns minutes into ticks and settles
the effects through the same path every other action uses, so the world
advances consistently.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from mace.engine import gear
from mace.engine.actions import Craft, Make
from mace.engine.conditions import RuleError, all_hold
from mace.engine.context import RuleContext
from mace.engine.craft import know, scope
from mace.engine.craft.make import plan
from mace.engine.craft.matching import Matched, Short, match
from mace.engine.effects import EffectOutcome, apply_all
from mace.engine.events import (
    CraftFailed,
    CraftMade,
    CraftRefused,
    Event,
    InventoryChanged,
    Narrated,
)
from mace.engine.state import EntityState

__all__ = ["Result", "craft", "make"]

#: Said when a verb with no `say` of its own matches nothing.
NOTHING_COMES_OF_IT = "Nothing comes of it."

#: Said when crafting is switched off for the game.
NOTHING_TO_MAKE_WITH = "There's nothing to make things with here."

#: Said when a recipe with no `say` of its own works. `{name}` is its name.
YOU_MAKE = "You make {name}."


@dataclass(slots=True)
class Result:
    """What an attempt did, for the runner to settle.

    Attributes
    ----------
    effects : EffectOutcome
        What the recipe's effects applied and asked the runner for. Empty when
        nothing worked.
    minutes : int
        How long the attempt took. Zero for a refusal.
    """

    effects: EffectOutcome = field(default_factory=EffectOutcome)
    minutes: int = 0


def craft(context: RuleContext, action: Craft, events: list[Event]) -> Result:
    """Try a selection with a verb.

    The answer order is: the verb cannot be done here (refused, no time); a
    recipe matches (it works); nothing matches (the verb's own line, the
    verb's minutes, nothing lost).

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    action : Craft
        The things and the verb.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The minutes it took and what its effects asked for.

    Raises
    ------
    RuleError
        If the verb or a thing names nothing.
    """
    if scope.rules(context) is None:
        return _refuse(events, action.verb, NOTHING_TO_MAKE_WITH)

    verb_id, verb = scope.find_verb(context, action.verb)
    if not verb.known or verb.for_ == "gather":
        return _refuse(events, verb_id, "That is not something you can do here.")
    if not all_hold(verb.needs, context):
        return _refuse(events, verb_id, verb.cannot or "You can't do that here.")

    held = scope.holdings(context)
    selection: list[str] = []
    for reference in action.things:
        item = context.item_id(reference)
        if item is None:
            raise RuleError(f"`{reference}` is not an item that exists")
        if held.held(item) < 1:
            name = scope.definition_of(context, item).name
            return _refuse(events, verb_id, f"You aren't carrying {name}.")
        selection.append(item)
    if not selection:
        return _refuse(events, verb_id, "Pick something to work with first.")

    found = match(context, verb_id, selection, held)
    if isinstance(found, Short):
        return _refuse(events, verb_id, found.message)
    if isinstance(found, Matched):
        return _work(context, found.scoped, found.parts, found.kinds, events)

    events.append(Narrated(verb.say or NOTHING_COMES_OF_IT))
    events.append(CraftFailed(verb_id, tuple(sorted(set(selection)))))
    return Result(minutes=verb.minutes)


def make(context: RuleContext, action: Make, events: list[Event]) -> Result:
    """Make something the player already knows how to make.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    action : Make
        The recipe, and any parts the player chose.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The minutes it took and what its effects asked for.

    Raises
    ------
    RuleError
        If the recipe or an item names nothing.
    """
    if scope.rules(context) is None:
        return _refuse(events, "", NOTHING_TO_MAKE_WITH, recipe=action.recipe)

    scoped = scope.find_recipe(context, action.recipe)
    verb_id = context.library.resolve(scoped.recipe.verb, "verbs", within=scoped.pack)
    _, verb = scope.find_verb(context, verb_id)
    if not verb.known or verb.for_ == "gather":
        return _refuse(
            events, verb_id, "That is not something you can do here.", recipe=scoped.id
        )
    if not know.knows(context.state, scoped.id):
        return _refuse(
            events, verb_id, "You don't know how to make that.", recipe=scoped.id
        )

    if not all_hold(verb.needs, context):
        return _refuse(
            events,
            verb_id,
            verb.cannot or "You can't do that here.",
            recipe=scoped.id,
        )

    held = scope.holdings(context)
    parts = scope.parts_of(context, scoped)
    picks: dict[int, str] = {}
    for position, reference in action.using:
        item = context.item_id(reference)
        if item is None:
            raise RuleError(f"`{reference}` is not an item that exists")
        if not 1 <= position <= len(parts):
            raise RuleError(f"{scoped.recipe.name} has no part {position}")
        part = parts[position - 1]
        if held.held(item) < 1 or not scope.provides(context, part, item):
            name = scope.definition_of(context, item).name
            return _refuse(
                events,
                verb_id,
                f"{name} won't do for {part.label}.",
                recipe=scoped.id,
            )
        picks[position] = item

    state = context.state
    chosen = plan(context, scoped, held, state.make_with.get(scoped.id), picks)
    if chosen.kinds is None:
        missing = ", ".join(part.called for part in chosen.missing)
        return _refuse(
            events,
            verb_id,
            f"You're missing: {missing}." if missing else "You haven't enough.",
            recipe=scoped.id,
        )

    result = _work(context, scoped, parts, chosen.kinds, events)

    # What the player picked is now their choice for this recipe, and a choice
    # that could not be honoured this time has run out: it is dropped.
    remembered = state.make_with.setdefault(scoped.id, {})
    remembered.update(picks)
    for position in [
        position
        for position, kind in remembered.items()
        if chosen.kinds[position - 1] != kind
    ]:
        del remembered[position]
    return result


def _refuse(
    events: list[Event], verb: str, reason: str, *, recipe: str | None = None
) -> Result:
    """Turn an attempt down before anything happens.

    Parameters
    ----------
    events : list of Event
        Accumulator.
    verb : str
        The verb, qualified where it could be.
    reason : str
        Why, for the player.
    recipe : str or None
        The recipe, for a `Make`.

    Returns
    -------
    Result
        No time, no effects.
    """
    events.append(CraftRefused(verb, reason, recipe))
    return Result()


def _work(
    context: RuleContext,
    scoped: scope.Scoped,
    parts: Sequence[scope.Part],
    kinds: Sequence[str],
    events: list[Event],
) -> Result:
    """Use the parts up, put the output in the pack, and say so.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.
    parts : sequence of Part
        Its parts, in card order.
    kinds : sequence of str
        The item filling each.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The recipe's minutes and the effects it applied.
    """
    state = context.state
    player = state.protagonist
    recipe = scoped.recipe
    first_time = not know.knows(state, scoped.id)

    used: dict[str, int] = {}
    for part, kind in zip(parts, kinds, strict=True):
        if part.consumed:
            used[kind] = used.get(kind, 0) + part.qty
    for kind, qty in used.items():
        _take(context, player, kind, qty, events)

    made: dict[str, int] = {}
    for output in recipe.output:
        item = context.library.resolve(output.item, "entities", within=scoped.pack)
        _change(player, item, output.qty, events)
        made[item] = made.get(item, 0) + output.qty

    events.append(
        CraftMade(
            recipe=scoped.id,
            name=recipe.name,
            used=tuple({"item": item, "qty": qty} for item, qty in used.items()),
            made=tuple({"item": item, "qty": qty} for item, qty in made.items()),
            first_time=first_time,
        )
    )
    events.append(Narrated((recipe.say or YOU_MAKE).replace("{name}", recipe.name)))

    if first_time:
        state.make_with[scoped.id] = {
            part.index: kind for part, kind in zip(parts, kinds, strict=True)
        }
        know.learn(context, scoped.id, events)

    outcome = apply_all(recipe.effects, context, source=scoped.id)
    events.extend(outcome.events)
    return Result(outcome, recipe.minutes)


def _change(player: EntityState, item: str, delta: int, events: list[Event]) -> None:
    """Add to or take from the pack, with the event.

    Parameters
    ----------
    player : EntityState
        Whose pack.
    item : str
        Qualified item id.
    delta : int
        How many to add, or take as a negative.
    events : list of Event
        Accumulator.
    """
    before = player.inventory.get(item, 0)
    after = max(0, before + delta)
    if after:
        player.inventory[item] = after
    else:
        player.inventory.pop(item, None)
    events.append(InventoryChanged(player.instance_id, item, after - before, after))


def _take(
    context: RuleContext,
    player: EntityState,
    item: str,
    qty: int,
    events: list[Event],
) -> None:
    """Use some of an item up, from the pack first and then from the body.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    player : EntityState
        Whose things.
    item : str
        Qualified item id.
    qty : int
        How many.
    events : list of Event
        Accumulator.
    """
    from_pack = min(player.inventory.get(item, 0), qty)
    if from_pack:
        _change(player, item, -from_pack, events)
    for _ in range(qty - from_pack):
        gear.unequip_item(player, item, context.library, events)
        _change(player, item, -1, events)
