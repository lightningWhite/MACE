"""Thinking, and the recipe book that open help keeps.

`Think` is how a stuck player asks the game for a nudge without being told
the answer (docs/15-crafting.md § How much the game helps). The first think
says how many things they could make that they have not thought of. At
`guided` and `open` help a second names a thing at hand that is part of one,
and a third says what to do with it. The recipe it points at is the easiest
first (lowest `needsSkill`, then content order), so the help is the same on
every replay.

The engine sends data and the front-end phrases it: nothing here is flavour.
"""

from __future__ import annotations

from mace.engine.actions import Think
from mace.engine.context import RuleContext
from mace.engine.craft import know, scope
from mace.engine.craft.make import Plan, plan
from mace.engine.craft.work import NOTHING_TO_MAKE_WITH, Result
from mace.engine.events import CraftRefused, CraftThought, Event

__all__ = ["glimpse", "makeable", "think"]

#: The last step: later thoughts say the same as this one.
LAST_STEP = 3


def makeable(context: RuleContext) -> list[Plan]:
    """The recipes the player has not discovered and could make from what is at hand.

    What is at hand is the pack, what is worn, and the fixtures around. A
    recipe counts when it is not known, not `secret`, its verb is known and
    can be used at the Workbench, and every input and tool is held in enough
    number. `when` and `chance` are ignored, so the answer does not change with
    the weather.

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
        verb_id = context.library.resolve(
            scoped.recipe.verb, "verbs", within=scoped.pack
        )
        _, verb = scope.find_verb(context, verb_id)
        if not scope.usable(context, verb_id, verb):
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
    part = name = hint = hint_from = None
    if scope.help_level(context) != "strict" and state.think_step >= 2 and options:
        chosen = options[0]
        part = chosen.parts[0].using
        assert part is not None
        name = scope.definition_of(context, part).name
        if state.think_step >= LAST_STEP:
            recipe = chosen.scoped.recipe
            if recipe.hint is not None:
                hint, hint_from = recipe.hint, "recipe"
            else:
                verb_id = context.library.resolve(
                    recipe.verb, "verbs", within=chosen.scoped.pack
                )
                prompt = scope.find_verb(context, verb_id)[1].prompt
                if prompt is not None:
                    hint, hint_from = prompt, "verb"
    events.append(CraftThought(len(options), part, name, hint, hint_from))
    return Result(minutes=found.think_minutes)
