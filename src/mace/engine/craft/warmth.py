"""Warmer and colder: the engine's answer to a guess nothing was written for.

When an attempt matches no recipe, no near miss and no fallback, the world
used to say only "nothing comes of it". Under `guided` and `open` help it can
say a little more, without handing over the recipe: this is getting
somewhere, these go together but not like that, something is in the way
(docs/15-crafting.md § Warmer and colder, ADR-0021).

Only data comes out of here. The front-end phrases it, and the part is named by
the recipe's own `label` (the description an author wrote), never by the item,
so "something to strike it with" does not become "flint".

Nothing here changes the playthrough.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import combinations
from typing import Any

from mace.engine.context import RuleContext
from mace.engine.craft import know
from mace.engine.craft.matching import assignments, fit
from mace.engine.craft.scope import (
    Part,
    Scoped,
    help_level,
    parts_of,
    provides,
    recipes_in_scope,
    usable_verb,
)

__all__ = ["label", "warmth"]


def warmth(
    context: RuleContext, verb_id: str, selection: Sequence[str]
) -> Mapping[str, Any] | None:
    """How near a guess is to something that can be made.

    Considered are the recipes the player has not discovered, that are not
    `secret`, and whose verb they can use at the Workbench, in content order.
    The first for which one of these holds answers, tried in this order within
    a recipe:

    1. the same verb, and the selection fills some of the recipe's parts and
       nothing else (a proper subset, by fit): `closer`, naming the first part
       it leaves unfilled;
    2. a different verb, and the selection fills every part exactly:
       `wrong-verb`;
    3. the same verb, and the selection holds everything the recipe asks for
       and more: `extra`.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb_id : str
        The qualified verb id the attempt used.
    selection : sequence of str
        The qualified ids of the things selected.

    Returns
    -------
    mapping or None
        `{kind}` or, for `closer`, `{kind, part}` where `part` is the label of
        the first missing part, left out when the author gave it none and it
        would be the item's name. None under `strict` help and when nothing is
        near.
    """
    if help_level(context) == "strict":
        return None
    kinds = sorted(set(selection))
    for scoped in recipes_in_scope(context):
        recipe = scoped.recipe
        if recipe.secret or know.knows(context.state, scoped.id):
            continue
        its_verb = usable_verb(context, scoped)
        if its_verb is None:
            continue
        parts = parts_of(context, scoped)
        same = its_verb == verb_id
        if same:
            missing = _first_missing(context, parts, kinds)
            if missing is not None:
                found: dict[str, Any] = {"kind": "closer"}
                named = label(scoped, missing)
                if named is not None:
                    found["part"] = named
                return found
        elif fit(context, parts, kinds) is not None:
            return {"kind": "wrong-verb"}
        if same and _holds_all(context, parts, kinds):
            return {"kind": "extra"}
    return None


def _first_missing(
    context: RuleContext, parts: Sequence[Part], kinds: Sequence[str]
) -> Part | None:
    """The first part a selection leaves unfilled, if it fills only some.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts, in card order.
    kinds : sequence of str
        The selection.

    Returns
    -------
    Part or None
        When some proper subset of the parts is filled by exactly the
        selection, the first part outside the largest such subset. None when
        no subset fits.
    """
    for size in range(len(parts) - 1, 0, -1):
        for chosen in combinations(range(len(parts)), size):
            subset = [parts[at] for at in chosen]
            if fit(context, subset, kinds) is not None:
                return next(part for at, part in enumerate(parts) if at not in chosen)
    return None


def _holds_all(
    context: RuleContext, parts: Sequence[Part], kinds: Sequence[str]
) -> bool:
    """Whether the selection could fill every part, with something to spare.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts.
    kinds : sequence of str
        The selection.

    Returns
    -------
    bool
        True when every part has something selected to fill it. A selection
        that fills them with nothing over is an exact match, and answered
        before it got here.
    """
    candidates = [
        [kind for kind in kinds if provides(context, part, kind)] for part in parts
    ]
    return all(candidates) and next(assignments(parts, candidates), None) is not None


def label(scoped: Scoped, part: Part) -> str | None:
    """What to call a part without giving the item away.

    Parameters
    ----------
    scoped : Scoped
        The recipe.
    part : Part
        One of its parts.

    Returns
    -------
    str or None
        The author's `label`; the tag's own words for a part that names a tag;
        None for an item part the author left unlabelled, whose label would be
        the item's name.
    """
    rows = [*scoped.recipe.inputs, *scoped.recipe.tools]
    if rows[part.index - 1].label is not None or part.item is None:
        return part.label
    return None
