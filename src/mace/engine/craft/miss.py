"""Attempts that match no recipe: near misses and verb fallbacks.

A near miss is an attempt the author anticipated, matched as exactly as a
recipe is: against the recipe's inputs and tools, without those it lists as
`missing` and with those it lists as `extra` (docs/15-crafting.md § Near
misses and waste). A fallback catches whole families of wrong guesses on a
verb, so the author need not anticipate each one (§ Fallbacks).

Both only answer an attempt that matched no recipe. Nothing here changes the
playthrough: each returns what applies and what it costs, and `work` carries
it out.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from mace.content import ContentError
from mace.engine.context import RuleContext
from mace.engine.craft.matching import fit
from mace.engine.craft.scope import (
    Part,
    Scoped,
    definition_of,
    parts_of,
    recipes_in_scope,
    resolve_verb,
)
from mace.model import Fallback, FallbackMatch, NearMiss, RecipeInput

__all__ = [
    "Fell",
    "Near",
    "covers",
    "extras",
    "fall_back",
    "lost_by_names",
    "names",
    "near_miss",
]


@dataclass(frozen=True, slots=True)
class Near:
    """A near miss that fits the attempt.

    Attributes
    ----------
    scoped : Scoped
        The recipe it belongs to.
    miss : NearMiss
        The reaction.
    lost : dict
        Qualified item id to how many the near miss uses up: the quantity the
        recipe asks of each part it names in `lose`. The caller caps it at
        what is held.
    """

    scoped: Scoped
    miss: NearMiss
    lost: dict[str, int]


@dataclass(frozen=True, slots=True)
class Fell:
    """A verb fallback that fits the attempt.

    Attributes
    ----------
    fallback : Fallback
        The fallback.
    lost : dict
        Qualified item id to how many it uses up.
    """

    fallback: Fallback
    lost: dict[str, int]


def names(context: RuleContext, scoped: Scoped, part: Part, name: str) -> bool:
    """Whether a name written in a recipe's content refers to a part.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe the name was written in.
    part : Part
        The part.
    name : str
        A `tag`, or an `item` reference, as the author wrote it.

    Returns
    -------
    bool
        True when it is the part's tag, or the item the part names.
    """
    if part.tag is not None and part.tag == name:
        return True
    if part.item is None:
        return False
    try:
        return (
            context.library.resolve(name, "entities", within=scoped.pack) == part.item
        )
    except ContentError:
        return False


def near_miss(context: RuleContext, verb: str, selection: Sequence[str]) -> Near | None:
    """Find the first near miss the attempt fits.

    Recipes are tried in content order, and a recipe's near misses in the
    order written, so the first written wins.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb : str
        The qualified verb id the attempt used.
    selection : sequence of str
        The qualified ids of the things selected.

    Returns
    -------
    Near or None
        The near miss, or None when none fits.
    """
    for scoped in recipes_in_scope(context):
        recipe = scoped.recipe
        whole = parts_of(context, scoped)
        for miss in recipe.near_misses:
            wanted = resolve_verb(context, miss.verb or recipe.verb, scoped.pack)
            if wanted != verb:
                continue
            kept = [
                part
                for part in whole
                if not any(names(context, scoped, part, name) for name in miss.missing)
            ]
            extra = [
                _extra(context, scoped, row, index)
                for index, row in enumerate(miss.extra, start=len(whole) + 1)
            ]
            parts = [*kept, *extra]
            assigned = fit(context, parts, selection)
            if assigned is None:
                continue
            return Near(
                scoped, miss, lost_by_names(context, scoped, miss.lose, parts, assigned)
            )
    return None


def _extra(context: RuleContext, scoped: Scoped, row: RecipeInput, index: int) -> Part:
    """Turn a near miss's `extra` row into a part.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.
    row : RecipeInput
        What was written.
    index : int
        A position after the recipe's own parts.

    Returns
    -------
    Part
        A part that is selected and not used up, unless `consumed` says so.
    """
    item = (
        None
        if row.item is None
        else context.library.resolve(row.item, "entities", within=scoped.pack)
    )
    if row.label is not None:
        label = row.label
    elif item is not None:
        label = definition_of(context, item).name
    else:
        assert row.tag is not None
        label = row.tag.replace("-", " ")
    return Part(index, item, row.tag, row.qty, label, bool(row.consumed), False)


def lost_by_names(
    context: RuleContext,
    scoped: Scoped,
    wanted: Sequence[str],
    parts: Sequence[Part],
    assigned: Sequence[str],
) -> dict[str, int]:
    """What an author's `lose` list uses up.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe the names were written in.
    wanted : sequence of str
        The names, each a `tag` or `item` as the recipe wrote it.
    parts : sequence of Part
        The parts the attempt was fitted to.
    assigned : sequence of str
        The kind filling each.

    Returns
    -------
    dict
        Qualified id to the quantity the recipe asks of the named parts. A name
        that is not among the parts loses nothing. The caller caps it at what
        is held; a fixture named here is removed like anything else.
    """
    lost: dict[str, int] = {}
    for name in wanted:
        for part, kind in zip(parts, assigned, strict=True):
            if names(context, scoped, part, name):
                lost[kind] = lost.get(kind, 0) + part.qty
                break
    return lost


def fall_back(
    context: RuleContext,
    verb_pack: str,
    fallbacks: Sequence[Fallback],
    selection: Sequence[str],
) -> Fell | None:
    """Find the first verb fallback the attempt fits.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb_pack : str
        The pack that defines the verb, which its bare references resolve in.
    fallbacks : sequence of Fallback
        The verb's, in order.
    selection : sequence of str
        The qualified ids of the things selected.

    Returns
    -------
    Fell or None
        The fallback and what it uses up, or None when none fits.
    """
    kinds = sorted(set(selection))
    for fallback in fallbacks:
        if fallback.if_all is not None:
            match = fallback.if_all
            found = [kind for kind in kinds if _is(context, verb_pack, match, kind)]
            fits = len(found) == len(kinds)
        else:
            assert fallback.if_any is not None
            match = fallback.if_any
            found = [kind for kind in kinds if _is(context, verb_pack, match, kind)]
            fits = bool(found)
        if not fits:
            continue
        # What can be used up is what the player carries or wears: a fixture
        # around is part of the world, not of the guess's cost.
        usable = [
            kind for kind in kinds if definition_of(context, kind).kind != "fixture"
        ]
        if fallback.lose == "all":
            lost = {kind: 1 for kind in usable}
        elif fallback.lose == "one":
            first = next((kind for kind in found if kind in usable), None)
            lost = {} if first is None else {first: 1}
        else:
            lost = {}
        return Fell(fallback, lost)
    return None


def _is(context: RuleContext, pack: str, match: FallbackMatch, kind: str) -> bool:
    """Whether a thing is what a fallback asks about.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    pack : str
        The pack the verb was written in.
    match : FallbackMatch
        The tag or item.
    kind : str
        Qualified entity id.

    Returns
    -------
    bool
        True when it carries the tag, or is the item.
    """
    if match.tag is not None:
        return match.tag in definition_of(context, kind).tags
    assert match.item is not None
    return context.library.resolve(match.item, "entities", within=pack) == kind


def covers(context: RuleContext, verb_pack: str, fallback: Fallback, kind: str) -> bool:
    """Whether a fallback could answer an attempt that includes a thing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb_pack : str
        The pack that defines the verb, which its bare references resolve in.
    fallback : Fallback
        The fallback.
    kind : str
        Qualified entity id.

    Returns
    -------
    bool
        True when the thing is what the fallback asks about: it could be
        part of a selection that fallback catches.
    """
    match = fallback.if_all if fallback.if_all is not None else fallback.if_any
    assert match is not None
    return _is(context, verb_pack, match, kind)


def extras(context: RuleContext, scoped: Scoped) -> list[Part]:
    """The things a recipe's near misses expect to find in a wrong guess.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    list of Part
        One per `extra` row of each near miss, in the order written.
    """
    start = len(parts_of(context, scoped)) + 1
    return [
        _extra(context, scoped, row, start)
        for miss in scoped.recipe.near_misses
        for row in miss.extra
    ]
