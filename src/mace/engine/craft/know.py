"""Know-how: the recipes this player has learned.

Known recipes are session state, never written back to content. A recipe is
known when it was discovered at the Workbench, taught by a `learnRecipe`
effect, or marked `known: true` in content.
"""

from __future__ import annotations

from mace.content import Library
from mace.content.ids import qualify
from mace.engine.context import RuleContext
from mace.engine.events import Event, RecipeLearned
from mace.engine.state import GameState

__all__ = ["knows", "learn", "learn_verb", "starting_recipes"]


def starting_recipes(library: Library, pack_id: str) -> list[str]:
    """The recipes a new playthrough already knows.

    Parameters
    ----------
    library : Library
        The loaded content.
    pack_id : str
        The game pack.

    Returns
    -------
    list of str
        Qualified recipe ids marked `known: true`, in content order.
    """
    return [
        qualify(pack.id, local_id)
        for pack in library.reachable(pack_id).packs
        for local_id, recipe in pack.recipes.items()
        if recipe.known
    ]


def knows(state: GameState, recipe_id: str) -> bool:
    """Whether the player knows a recipe.

    Parameters
    ----------
    state : GameState
        The playthrough.
    recipe_id : str
        Qualified recipe id.

    Returns
    -------
    bool
        The answer.
    """
    return recipe_id in state.known_recipes


def learn(context: RuleContext, recipe_id: str, events: list[Event]) -> bool:
    """Teach the player a recipe, once.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    recipe_id : str
        Qualified recipe id.
    events : list of Event
        Accumulator; a `recipe.learned` is added when it is new.

    Returns
    -------
    bool
        True if the player did not know it before.
    """
    if knows(context.state, recipe_id):
        return False
    pack_id, _, local_id = recipe_id.partition(":")
    recipe = context.library.pack(pack_id).recipes[local_id]
    context.state.known_recipes.append(recipe_id)
    context.state.think_at = None
    events.append(RecipeLearned(recipe_id, recipe.name))
    return True


def learn_verb(context: RuleContext, verb_id: str) -> bool:
    """Unhide a verb, once.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb_id : str
        Qualified verb id.

    Returns
    -------
    bool
        True if the verb was not already available to the player: it had
        `known: false` and nothing had taught it yet.
    """
    # Teaching a hidden verb teaches the one that hides it.
    verb_id = context.library.verb_shadowing(context.state.pack).get(verb_id, verb_id)
    pack_id, _, local_id = verb_id.partition(":")
    verb = context.library.pack(pack_id).verbs[local_id]
    state = context.state
    if verb.known or verb_id in state.known_verbs:
        return False
    state.known_verbs.append(verb_id)
    return True
