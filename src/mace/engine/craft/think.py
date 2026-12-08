"""Thinking, and the recipe book that open help keeps.

`Think` is how a stuck player asks the game for a nudge without being told
the answer (docs/15-crafting.md § How much the game helps). The first think
says how many things they could make that they have not thought of. At
`guided` and `open` help a second names a thing at hand that is part of one,
and a third says what to do with it. The recipe it points at is the easiest
first (lowest `needsSkill`, then content order), so the help is the same on
every replay. When a current quest stage `aims` at recipes, the ones that lead
toward an aim come first, nearest first, and the thought may say which aim.

The engine sends data and the front-end phrases it: nothing here is flavour.
"""

from __future__ import annotations

from mace.engine.actions import Think
from mace.engine.context import RuleContext
from mace.engine.craft import aim, know, scope
from mace.engine.craft.make import Plan, plan
from mace.engine.craft.warmth import label
from mace.engine.craft.work import NOTHING_TO_MAKE_WITH, Result
from mace.engine.events import CraftRefused, CraftThought, Event

__all__ = ["glimpse", "makeable", "think"]

#: The last step: later thoughts say the same as this one.
LAST_STEP = 3


def makeable(context: RuleContext) -> list[Plan]:
    """The recipes the player has not discovered and could make from what is at hand.

    What is at hand is the pack, what is worn, and the fixtures around. A
    recipe counts when it is not known, not `secret` and every part
    is held in enough number. `when` and `chance` are ignored, so the answer
    does not change with the weather.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of Plan
        In the order the help should point at them: the lowest `needsSkill`,
        then content order. (`needsSkill` arrives with practice, in step 7;
        until then every recipe asks for 0 and the order is content order.)
    """
    held = scope.holdings(context)
    found = []
    for scoped in scope.recipes_in_scope(context):
        if know.knows(context.state, scoped.id) or scoped.recipe.secret:
            continue
        planned = plan(context, scoped, held)
        if planned.ready:
            found.append(planned)
    return found


def glimpse(context: RuleContext) -> None:
    """Remember the recipes the player has had everything for.

    Open help lists these as not yet made. It is tracked at every help level,
    so switching to `open` later shows what was held before.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    """
    if scope.rules(context) is None:
        return
    state = context.state
    held = scope.holdings(context)
    for scoped in scope.recipes_in_scope(context):
        if (
            scoped.id in state.glimpsed
            or scoped.recipe.secret
            or know.knows(state, scoped.id)
        ):
            continue
        if plan(context, scoped, held).ready:
            state.glimpsed.add(scoped.id)


def think(context: RuleContext, _action: Think, events: list[Event]) -> Result:
    """Sit and think.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    _action : Think
        The action; it carries nothing.
    events : list of Event
        Accumulator.

    Returns
    -------
    Result
        The game's `thinkMinutes`, however much the thought gave away.
    """
    found = scope.rules(context)
    if found is None:
        events.append(CraftRefused("", NOTHING_TO_MAKE_WITH))
        return Result()

    state = context.state
    held = scope.holdings(context)
    at_hand = tuple((kind, held.held(kind)) for kind in held.kinds())
    if state.think_at != at_hand:
        state.think_step = 0
    state.think_at = at_hand
    state.think_step = min(state.think_step + 1, LAST_STEP)

    options = makeable(context)
    toward = None
    leaning = aim.closure(context)
    if leaning:
        # Stable, so what the story is not aiming at keeps its usual order.
        options.sort(
            key=lambda planned: leaning.get(planned.scoped.id, (len(leaning) + 99, ""))[
                0
            ]
        )
    part = name = role = hint = hint_from = lacking = None
    pointing = scope.help_level(context) != "strict" and state.think_step >= 2
    if pointing and leaning and not any(one.scoped.id in leaning for one in options):
        # The story is aiming somewhere and nothing toward it can be made yet:
        # do not point at unrelated recipes, say what is lacking.
        lacking, toward = _lacking(context, leaning, held)
    elif pointing and options:
        chosen = options[0]
        first = next(one for one in chosen.parts if one.using is not None)
        part = first.using
        assert part is not None
        role = first.part.role
        name = scope.definition_of(context, part).name
        if leaning.get(chosen.scoped.id, (0, ""))[0] >= 1:
            aimed = scope.find_recipe(context, leaning[chosen.scoped.id][1])
            toward = aimed.recipe.name
        if state.think_step >= LAST_STEP:
            recipe = chosen.scoped.recipe
            named = scope.recipe_verb(context, chosen.scoped)
            if recipe.hint is not None:
                hint, hint_from = recipe.hint, "recipe"
            elif named is not None and named[1].prompt is not None:
                hint, hint_from = named[1].prompt, "verb"
            else:
                hint_from = "generic"
    events.append(
        CraftThought(len(options), part, name, role, hint, hint_from, toward, lacking)
    )
    return Result(minutes=found.think_minutes)


def _lacking(
    context: RuleContext,
    leaning: dict[str, tuple[int, str]],
    held: scope.Holdings,
) -> tuple[str | None, str | None]:
    """What stands between the player and an aim, followed down to what to find.

    Starts at the first aimed recipe and looks at its parts not at hand. If
    any of them is something a recipe in the closure makes (by item or tag,
    the first such recipe in content order, never one already visited), the
    first such part is a step still to take, so go into its recipe and look
    again. Only when every missing part is one nothing makes does it stop, at
    the first of them: a raw material to go and find, and the answer. Made
    parts come first so the answer points at the start of a chain (the
    tinder for a fire), not at the fuel its last step burns.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    leaning : dict
        The aim closure: recipe id to `(distance, aim)`.
    held : Holdings
        What is at hand.

    Returns
    -------
    tuple of (str or None, str or None)
        The label of that part (None if the author gave an item part no label,
        so no item is named), and the name of the aim when the recipe it
        belongs to is not the aim itself.
    """
    recipes = {one.id: one for one in scope.recipes_in_scope(context)}
    first = next((one for one in aim.aims(context) if one in leaning), None)
    if first is None:
        return None, None

    def at_hand(part: scope.Part) -> bool:
        return any(scope.provides(context, part, kind) for kind in held.kinds())

    visited = {first}
    current = recipes[first]

    def maker_of(part: scope.Part) -> scope.Scoped | None:
        return next(
            (
                one
                for one in recipes.values()
                if one.id in leaning
                and one.id not in visited
                and any(
                    scope.provides(context, part, kind)
                    for kind in aim.outputs(context, one)
                )
            ),
            None,
        )

    while True:
        lacking = [
            part for part in scope.parts_of(context, current) if not at_hand(part)
        ]
        if not lacking:
            return None, None
        made = next(
            ((part, found) for part in lacking if (found := maker_of(part))), None
        )
        if made is not None:
            missing, maker = made
        else:
            missing, maker = lacking[0], None
        if maker is None:
            said = label(current, missing)
            toward = None
            if current.id != first:
                toward = recipes[first].recipe.name
            return said, toward
        visited.add(maker.id)
        current = maker
