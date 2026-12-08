"""Which things at the Workbench are of any use, and which go together.

Under `guided` help the Workbench greys out what no recipe and no verb
fallback could ever use, so a player is not offered a pocketful of
beach-litter to guess at. Under `open` help it also says which things share a
recipe, so picking one can light up what goes with it.

Both are decided here, from the content, and sent as data. The grouping is
opaque by design: a thing carries the indices of the recipes it belongs to,
and a front-end only intersects them. It never learns a recipe's id or name.
It does reveal which things the player holds share some recipe, which is the
whole point of the highlight and is why it is sent under `open` help only
(docs/15-crafting.md § Which things are of use).

Nothing here changes the playthrough.
"""

from __future__ import annotations

from collections.abc import Sequence

from mace.engine.context import RuleContext
from mace.engine.craft import miss
from mace.engine.craft.scope import (
    parts_of,
    provides,
    recipes_in_scope,
    usable,
    usable_verb,
    verbs_in_scope,
)

__all__ = ["groups", "of_use"]


def groups(context: RuleContext, kinds: Sequence[str]) -> dict[str, tuple[int, ...]]:
    """The recipes each thing could be a part of, as opaque indices.

    Considered are the recipes that are not `secret` and whose verb the player
    can use at the Workbench, known ones too. The index is the recipe's
    position among those, in content order, so it is the same on every replay
    and says nothing about which recipe it is.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    kinds : sequence of str
        The qualified ids of the things to look at.

    Returns
    -------
    dict
        Each kind to the indices, ascending, of the recipes it fills a part of.
    """
    found: dict[str, list[int]] = {kind: [] for kind in kinds}
    at = 0
    for scoped in recipes_in_scope(context):
        if scoped.recipe.secret:
            continue
        if usable_verb(context, scoped) is None:
            continue
        parts = parts_of(context, scoped)
        for kind in kinds:
            if any(provides(context, part, kind) for part in parts):
                found[kind].append(at)
        at += 1
    return {kind: tuple(indices) for kind, indices in found.items()}


def of_use(context: RuleContext, kinds: Sequence[str]) -> set[str]:
    """The things some recipe or fallback could use.

    A thing is of use when a recipe (not `secret`, verb usable at the
    Workbench) names it as an input or tool by item or tag, or when the
    fallback of a verb the player can use, that makes something or says
    something, could be answering a guess that has it in it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    kinds : sequence of str
        The qualified ids of the things to look at.

    Returns
    -------
    set of str
        The kinds that are of use.
    """
    useful = {kind for kind, indices in groups(context, kinds).items() if indices}
    # What a near miss expects in a wrong guess is there to teach: not junk.
    for scoped in recipes_in_scope(context):
        if scoped.recipe.secret or usable_verb(context, scoped) is None:
            continue
        useful.update(
            kind
            for part in miss.extras(context, scoped)
            for kind in kinds
            if provides(context, part, kind)
        )
    for verb_id, verb in verbs_in_scope(context):
        if not usable(context, verb_id, verb):
            continue
        pack = verb_id.partition(":")[0]
        for fallback in verb.fallbacks:
            if not fallback.output and not fallback.say:
                continue
            useful.update(
                kind for kind in kinds if miss.covers(context, pack, fallback, kind)
            )
    return useful
