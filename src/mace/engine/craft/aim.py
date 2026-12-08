"""What the story is aiming the player at, for `Think` to lean toward.

A quest stage may list `aims`: the recipes it is about. Anything the player
could make that leads toward one of those (it makes an ingredient, or an
ingredient's ingredient) is closer to the point than whatever else the bench
happens to allow, so `Think` points there first (docs/15-crafting.md § Think).

Nothing here changes the playthrough, and nothing here uses the clock or a
random stream.
"""

from __future__ import annotations

from mace.engine.context import RuleContext
from mace.engine.craft.scope import (
    Scoped,
    definition_of,
    parts_of,
    provides,
    recipes_in_scope,
)
from mace.engine.state import QuestStatus

__all__ = ["aims", "closure", "outputs"]


def aims(context: RuleContext) -> list[str]:
    """The recipes the current stages of the active quests aim at.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of str
        Qualified recipe ids, in quest-id order and then the order written,
        without repeats.
    """
    state = context.state
    found: list[str] = []
    for quest_id in sorted(state.quests):
        progress = state.quests[quest_id]
        if progress.status is not QuestStatus.ACTIVE or progress.stage is None:
            continue
        pack_id, _, local_id = quest_id.partition(":")
        quest = context.library.pack(pack_id).quests.get(local_id)
        if quest is None:
            continue
        for stage in quest.stages:
            if stage.id != progress.stage:
                continue
            for reference in stage.aims:
                recipe = context.library.resolve(reference, "recipes", within=pack_id)
                if recipe not in found:
                    found.append(recipe)
    return found


def closure(context: RuleContext) -> dict[str, tuple[int, str]]:
    """The aim closure: the aims, and what leads toward them.

    The aimed recipes themselves are at distance 0. A recipe is one step
    further than the nearest recipe it feeds, when something it makes (an item
    or a placed fixture) can fill one of that recipe's parts, by item or by
    tag. Secret recipes are not part of the chain.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified recipe id to `(distance, aim)`, where `aim` is the aimed
        recipe it leads toward by the shortest chain (the first listed on a
        tie). Empty when no current stage aims anywhere.
    """
    wanted = aims(context)
    if not wanted:
        return {}
    everything = [one for one in recipes_in_scope(context) if not one.recipe.secret]
    by_id = {one.id: one for one in everything}
    found: dict[str, tuple[int, str]] = {
        recipe: (0, recipe) for recipe in wanted if recipe in by_id
    }
    frontier = [by_id[recipe] for recipe in found]
    distance = 0
    while frontier:
        distance += 1
        coming: list[Scoped] = []
        for target in frontier:
            aim = found[target.id][1]
            parts = parts_of(context, target)
            for maker in everything:
                if maker.id in found:
                    continue
                if any(
                    provides(context, part, kind)
                    for kind in outputs(context, maker)
                    for part in parts
                ):
                    found[maker.id] = (distance, aim)
                    coming.append(maker)
        frontier = coming
    return found


def outputs(context: RuleContext, scoped: Scoped) -> list[str]:
    """The qualified ids of what a recipe makes: items and placed fixtures.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    list of str
        Qualified entity ids.
    """
    kinds = []
    for output in scoped.recipe.output:
        reference = output.item if output.item is not None else output.place
        assert reference is not None
        kind = context.library.resolve(reference, "entities", within=scoped.pack)
        definition_of(context, kind)
        kinds.append(kind)
    return kinds
