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
from dataclasses import replace
from itertools import combinations
from typing import Any

from mace.engine.context import RuleContext
from mace.engine.craft import know
from mace.engine.craft.matching import candidates, fit, fits_roles
from mace.engine.craft.scope import (
    Part,
    Scoped,
    help_level,
    parts_of,
    recipes_in_scope,
)

__all__ = ["label", "warmth"]


def warmth(
    context: RuleContext, using: Sequence[str], targets: Sequence[str]
) -> Mapping[str, Any] | None:
    """How near a guess is to something that can be made.

    Considered are the recipes the player has not discovered and that are not
    `secret`, in content order. The first for which one of these holds
    answers, tried in this order within a recipe:

    1. the selection fills some of the recipe's parts, each in its own role,
       and nothing else (a proper subset, by fit): `closer`, naming the first
       part it leaves unfilled;
    2. every thing selected fits the recipe and every part is filled, but some
       are in the wrong role: `swapped`;
    3. every part is filled in its own role, with something selected that
       fills no part besides: `extra`.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    using, targets : sequence of str
        The qualified ids selected in each role.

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
    for scoped in recipes_in_scope(context):
        recipe = scoped.recipe
        if recipe.secret or know.knows(context.state, scoped.id):
            continue
        parts = parts_of(context, scoped)
        missing = _first_missing(context, parts, using, targets)
        if missing is not None:
            found: dict[str, Any] = {"kind": "closer"}
            named = label(scoped, missing)
            if named is not None:
                found["part"] = named
            return found
        if _swapped(context, parts, using, targets):
            return {"kind": "swapped"}
        if _holds_all(context, parts, using, targets):
            return {"kind": "extra"}
    return None


def _first_missing(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
) -> Part | None:
    """The first part a selection leaves unfilled, if it fills only some.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts, in card order.
    using, targets : sequence of str
        The selection.

    Returns
    -------
    Part or None
        When some proper subset of the parts is filled by exactly the
        selection, the first part outside the largest such subset. None when
        no subset fits.
    """
    if not using and not targets:
        return None
    for size in range(len(parts) - 1, 0, -1):
        for chosen in combinations(range(len(parts)), size):
            subset = [parts[at] for at in chosen]
            if fit(context, subset, using, targets) is not None:
                return next(part for at, part in enumerate(parts) if at not in chosen)
    return None


def _swapped(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
) -> bool:
    """Whether the right things were selected, with some in the wrong role.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts.
    using, targets : sequence of str
        The selection.

    Returns
    -------
    bool
        True when, with the roles ignored, every selected thing fits a part
        and every part is filled; the caller has already ruled out the guess
        being right as it stands.
    """
    chosen = [*using, *targets]
    loose = [replace(part, role="using") for part in parts]
    return fits_roles(context, loose, chosen, ()) and not fits_roles(
        context, parts, using, targets
    )


def _holds_all(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
) -> bool:
    """Whether the selection fills every part in its role, with something to spare.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts.
    using, targets : sequence of str
        The selection.

    Returns
    -------
    bool
        True when every part has something selected in its role to fill it.
        A selection that fills them with nothing over is an exact match, and
        answered before it got here.
    """
    return all(candidates(context, parts, using, targets))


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
        The author's `label`; the tag's own words for a part that names only
        tags; None for a part with an item the author left unlabelled, whose
        label would be the item's name.
    """
    del scoped
    if part.authored or all(option.item is None for option in part.options):
        return part.label
    return None
