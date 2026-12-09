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
from mace.engine.craft import know, miss, scope, warmth
from mace.engine.craft import place as world
from mace.engine.craft.make import plan
from mace.engine.craft.matching import Matched, match
from mace.engine.effects import EffectOutcome, apply_all
from mace.engine.events import (
    CraftChoose,
    CraftFailed,
    CraftMade,
    CraftRefused,
    Event,
    InventoryChanged,
    ItemWornOut,
    Narrated,
)
from mace.engine.state import EntityState
from mace.model import RecipeOutput

__all__ = ["NOTHING_TO_MAKE_WITH", "Result", "craft", "make"]

#: Said when crafting is switched off for the game.
NOTHING_TO_MAKE_WITH = "There's nothing to make things with here."

#: The RNG stream a recipe's `chance` is rolled on.
CRAFT_STREAM = "craft"

#: Said when an attempt is one the player has already made.
TRIED_ALREADY = "You've tried that already."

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
    """Try using some things on others.

    The answer order is docs/15-crafting.md § Trying something: the attempt was
    already made (refused, no time, nothing lost); a recipe matches (it works,
    or fails if its moment or its dice are against it; when several match, the
    player is asked to choose and nothing happens yet); a near miss; a craft
    fallback; and last the generic line, which under `guided` and `open` help
    carries a warmer-or-colder answer. The last three are recorded as tried.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    action : Craft
        What is used, what it is used on, and the choice if one was asked for.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The minutes it took and what its effects asked for.

    Raises
    ------
    RuleError
        If a thing names nothing.
    """
    if scope.rules(context) is None:
        return _refuse(events, NOTHING_TO_MAKE_WITH)

    held = scope.holdings(context)
    using: list[str] = []
    targets: list[str] = []
    if action.choice is not None and (
        not isinstance(action.choice, int) or isinstance(action.choice, bool)
    ):
        raise RuleError(f"`{action.choice!r}` is not a choice a question offered")
    for references, chosen in ((action.using, using), (action.targets, targets)):
        for reference in references:
            item = context.item_id(reference)
            if item is None:
                raise RuleError(f"`{reference}` is not an item that exists")
            if held.held(item) < 1:
                definition = scope.definition_of(context, item)
                if definition.kind != "fixture":
                    reason = f"You aren't carrying {definition.name}."
                elif _stands_here(context, item):
                    reason = f"You can't make anything with the {definition.name}."
                else:
                    reason = f"There is no {definition.name} here."
                return _refuse(events, reason)
            chosen.append(item)
    if not using and not targets:
        return _refuse(events, "Pick something to work with first.")

    key = (tuple(sorted(set(using))), tuple(sorted(set(targets))))
    if key in context.state.tried:
        return _refuse(events, TRIED_ALREADY)

    found = match(context, using, targets, held)
    if found:
        if action.choice is None and len(found) > 1:
            events.append(CraftChoose(_options(context, found)))
            return Result()
        at = 0 if action.choice is None else action.choice
        if not 0 <= at < len(found):
            return _refuse(events, "That isn't one of the choices.")
        chosen_one = found[at]
        if chosen_one.kinds is None:
            assert chosen_one.short is not None
            return _refuse(events, chosen_one.short.message)
        return _attempt(
            context, chosen_one.scoped, chosen_one.parts, chosen_one.kinds, events
        )

    context.state.tried.add(key)
    return _answer(context, key[0], key[1], events)


def _options(
    context: RuleContext, found: Sequence[Matched]
) -> tuple[dict[str, str | int], ...]:
    """The choices to offer between recipes that fit, without naming them.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    found : sequence of Matched
        The recipes whose roles fit, in content order.

    Returns
    -------
    tuple of dict
        `{index, verb?, prompt?, n?}`: the verb's name and its prompt, when the
        recipe has a verb, and `n`, counting from 1, on options a player could
        not tell apart (the same verb and prompt, or none): the first of those
        is 1, the next 2. Never the recipe. `index` counts every recipe that
        fits, short of materials or not.
    """
    options: list[dict[str, str | int]] = []
    for index, one in enumerate(found):
        row: dict[str, str | int] = {"index": index}
        named = scope.recipe_verb(context, one.scoped)
        if named is not None:
            row["verb"] = named[1].name
            if named[1].prompt is not None:
                row["prompt"] = named[1].prompt
        options.append(row)
    same: dict[tuple[object, object], list[dict[str, str | int]]] = {}
    for row in options:
        same.setdefault((row.get("verb"), row.get("prompt")), []).append(row)
    for group in same.values():
        if len(group) > 1:
            for number, row in enumerate(group, start=1):
                row["n"] = number
    return tuple(options)


def _answer(
    context: RuleContext,
    using: tuple[str, ...],
    targets: tuple[str, ...],
    events: list[Event],
) -> Result:
    """Answer an attempt that matched no recipe: a near miss, a fallback, or nothing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    using, targets : tuple of str
        The qualified ids selected in each role, sorted.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        A failed attempt's minutes, and the effects of what answered.
    """
    rules = scope.rules(context)
    assert rules is not None
    minutes = rules.try_minutes
    near = miss.near_miss(context, using, targets)
    if near is not None:
        lost = _lose(context, near.lost, events)
        events.append(Narrated(near.miss.say))
        events.append(CraftFailed(using, targets, lost))
        outcome = apply_all(
            near.miss.effects, context, source=near.scoped.id, crafted=True
        )
        events.extend(outcome.events)
        return Result(outcome, minutes)

    fell = miss.fall_back(context, using, targets)
    if fell is not None:
        fallback = fell.scoped.fallback
        lost = _lose(context, fell.lost, events)
        made = _make(context, fallback.output, fell.scoped.pack, events)
        events.append(Narrated(fallback.say or rules.nothing))
        events.append(CraftFailed(using, targets, lost, made=made))
        outcome = apply_all(
            fallback.effects, context, source=fell.scoped.id, crafted=True
        )
        events.extend(outcome.events)
        return Result(outcome, minutes)

    events.append(Narrated(rules.nothing))
    events.append(
        CraftFailed(using, targets, warmth=warmth.warmth(context, using, targets))
    )
    return Result(minutes=minutes)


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
        return _refuse(events, NOTHING_TO_MAKE_WITH, recipe=action.recipe)

    scoped = scope.find_recipe(context, action.recipe)
    if not _may_make(context, scoped.id):
        return _refuse(events, "You don't know how to make that.", recipe=scoped.id)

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
            f"You're missing: {missing}." if missing else "You haven't enough.",
            recipe=scoped.id,
        )

    result = _attempt(context, scoped, parts, chosen.kinds, events)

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


def _may_make(context: RuleContext, recipe: str) -> bool:
    """Whether Make is allowed for a recipe.

    The player may make what they know. Under `open` help the know-how list
    also shows the recipes they have had everything for but not yet made, and
    making one from that list is how it is learned, as in a recipe book.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    recipe : str
        Qualified recipe id.

    Returns
    -------
    bool
        The answer.
    """
    state = context.state
    if know.knows(state, recipe):
        return True
    return recipe in state.glimpsed and scope.help_level(context) == "open"


def _attempt(
    context: RuleContext,
    scoped: scope.Scoped,
    parts: Sequence[scope.Part],
    kinds: Sequence[str],
    events: list[Event],
) -> Result:
    """Try a recipe the selection fills: it works, or the moment or the dice fail it.

    It works when its `when` holds and its `chance`, if it has one, comes up.
    The `craft` stream is rolled only for a recipe that has a `chance`, so a
    plain recipe consumes nothing from it.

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
        What it took and did.
    """
    recipe = scoped.recipe
    moment = all_hold(recipe.when, context)
    if moment and (
        recipe.chance is None
        or context.state.rng.stream(CRAFT_STREAM).chance(recipe.chance)
    ):
        return _work(context, scoped, parts, kinds, events)
    return _fail(context, scoped, parts, kinds, moment, events)


def _fail(
    context: RuleContext,
    scoped: scope.Scoped,
    parts: Sequence[scope.Part],
    kinds: Sequence[str],
    moment: bool,
    events: list[Event],
) -> Result:
    """A recipe that fits did not work: say why, lose what the author says.

    The first `failsWhen` that applies decides. For a wrong moment that is the
    first whose `when` holds; for a lost roll it is the first with no `when`.
    When none applies nothing is lost and the game's generic line is said. The
    recipe is not learned, and the attempt is not recorded as tried, because
    the same attempt may work when the moment passes. A wrong moment is
    remembered, so the know-how card can say why from then on.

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
    moment : bool
        True when the recipe's `when` held and the dice failed it; False when
        the `when` itself did not hold.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The game's `tryMinutes`, and the failure's effects.
    """
    recipe = scoped.recipe
    rules = scope.rules(context)
    assert rules is not None
    if not moment:
        context.state.stopped.add(scoped.id)
    failure = next(
        (
            one
            for one in recipe.fails_when
            if (not one.when if moment else (one.when and all_hold(one.when, context)))
        ),
        None,
    )
    lost = (
        {}
        if failure is None
        else miss.lost_by_names(context, scoped, failure.lose, parts, kinds)
    )
    rows = _lose(context, lost, events)
    say = failure.say if failure is not None else None
    events.append(Narrated(say or rules.nothing))
    using = tuple(
        sorted({k for p, k in zip(parts, kinds, strict=True) if p.role == "using"})
    )
    targets = tuple(
        sorted({k for p, k in zip(parts, kinds, strict=True) if p.role == "target"})
    )
    events.append(CraftFailed(using, targets, rows, recipe=scoped.id))
    outcome = EffectOutcome()
    if failure is not None:
        outcome = apply_all(failure.effects, context, source=scoped.id, crafted=True)
        events.extend(outcome.events)
    return Result(outcome, rules.try_minutes)


def _lose(
    context: RuleContext, wanted: dict[str, int], events: list[Event]
) -> tuple[dict[str, str | int], ...]:
    """Use up what an attempt costs, as far as the player has it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    wanted : dict
        Qualified id to how many the attempt asks for.
    events : list of Event
        Accumulator.

    Returns
    -------
    tuple of dict
        `{item, qty}` rows for what was actually used up.
    """
    if not wanted:
        return ()
    player = context.state.protagonist
    held = scope.holdings(context)
    rows: list[dict[str, str | int]] = []
    for kind, qty in sorted(wanted.items()):
        qty = min(qty, held.held(kind))
        if qty > 0:
            _take(context, player, kind, qty, events)
            rows.append({"item": kind, "qty": qty})
    return tuple(rows)


def _make(
    context: RuleContext,
    outputs: Sequence[RecipeOutput],
    pack: str,
    events: list[Event],
) -> tuple[dict[str, str | int], ...]:
    """Put what a fallback makes into the pack or the world.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    outputs : sequence of RecipeOutput
        What it makes.
    pack : str
        The pack the fallback was written in.
    events : list of Event
        Accumulator.

    Returns
    -------
    tuple of dict
        `{item, qty}` and `{place, qty}` rows.
    """
    player = context.state.protagonist
    made: list[dict[str, str | int]] = []
    for output in outputs:
        if output.place is not None:
            fixture = context.library.resolve(output.place, "entities", within=pack)
            for _ in range(output.qty):
                world.place(context, fixture, None, events, made=True)
            made.append({"place": fixture, "qty": output.qty})
            continue
        assert output.item is not None
        item = context.library.resolve(output.item, "entities", within=pack)
        _change(player, item, output.qty, events)
        made.append({"item": item, "qty": output.qty})
    return tuple(made)


def _stands_here(context: RuleContext, kind: str) -> bool:
    """Whether an instance of a definition is at the player's location.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    kind : str
        Qualified entity id.

    Returns
    -------
    bool
        True if one is here, whether or not any recipe could use it.
    """
    return any(entity.definition == kind for entity in context.state.here())


def _refuse(events: list[Event], reason: str, *, recipe: str | None = None) -> Result:
    """Turn an attempt down before anything happens.

    Parameters
    ----------
    events : list of Event
        Accumulator.
    reason : str
        Why, for the player.
    recipe : str or None
        The recipe, for a `Make`.

    Returns
    -------
    Result
        No time, no effects.
    """
    events.append(CraftRefused(reason, recipe))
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
    state.think_at = None

    used: dict[str, int] = {}
    for part, kind in zip(parts, kinds, strict=True):
        if part.consumed:
            used[kind] = used.get(kind, 0) + part.qty
    for kind, qty in used.items():
        _take(context, player, kind, qty, events)
    for part, kind in zip(parts, kinds, strict=True):
        if not part.consumed:
            _wear(context, player, kind, events)

    made: list[dict[str, str | int]] = []
    for output in recipe.output:
        if output.place is not None:
            fixture = context.library.resolve(
                output.place, "entities", within=scoped.pack
            )
            for _ in range(output.qty):
                world.place(context, fixture, None, events, made=True)
            made.append({"place": fixture, "qty": output.qty})
            continue
        assert output.item is not None
        item = context.library.resolve(output.item, "entities", within=scoped.pack)
        _change(player, item, output.qty, events)
        made.append({"item": item, "qty": output.qty})

    events.append(
        CraftMade(
            recipe=scoped.id,
            name=recipe.name,
            used=tuple({"item": item, "qty": qty} for item, qty in used.items()),
            made=tuple(made),
            first_time=first_time,
        )
    )
    events.append(Narrated((recipe.say or YOU_MAKE).replace("{name}", recipe.name)))

    if first_time:
        state.make_with[scoped.id] = {
            part.index: kind for part, kind in zip(parts, kinds, strict=True)
        }
        know.learn(context, scoped.id, events)

    outcome = apply_all(recipe.effects, context, source=scoped.id, crafted=True)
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
    """Use some of a thing up: from the pack, the ground, or the body.

    A fixture is taken from where the player stands; an item from the pack
    first and then from the body. The rule for which copy goes first is the
    same for `Craft` and `Make`.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    player : EntityState
        Whose things.
    item : str
        Qualified entity id.
    qty : int
        How many.
    events : list of Event
        Accumulator.
    """
    state = context.state
    around = [
        entity
        for _key, entity in sorted(state.entities.items())
        if entity.definition == item
        and entity.location == state.location
        and entity.instance_id != state.player
    ]
    if around and scope.definition_of(context, item).kind == "fixture":
        for entity in around[:qty]:
            world.remove(context, entity, events, "consumed")
        return
    from_pack = min(player.inventory.get(item, 0), qty)
    if from_pack:
        _change(player, item, -from_pack, events)
    for _ in range(qty - from_pack):
        gear.unequip_item(player, item, context.library, events)
        _change(player, item, -1, events)


def _wear(
    context: RuleContext, player: EntityState, item: str, events: list[Event]
) -> None:
    """Spend one use of a tool, and break it when the last one goes.

    Only an item whose content sets `uses` wears. The count belongs to the copy
    in use: when it runs out that copy is gone, and the next starts fresh.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    player : EntityState
        Whose tool.
    item : str
        Qualified entity id of the tool.
    events : list of Event
        Accumulator.
    """
    props = scope.definition_of(context, item).item
    if props is None or props.uses is None:
        return
    left = player.uses_left.get(item, props.uses) - 1
    if left > 0:
        player.uses_left[item] = left
        return
    player.uses_left.pop(item, None)
    _take(context, player, item, 1, events)
    events.append(ItemWornOut(item))
