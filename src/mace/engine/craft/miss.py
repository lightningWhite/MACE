"""Attempts that match no recipe: near misses and craft fallbacks.

A near miss is an attempt the author anticipated, matched as exactly as a
recipe is: against the recipe's parts, without those it lists as `missing`,
with those it lists as `extraUsing` and `extraTargets` added to their roles, and with
the roles turned round when it is `swapped` (docs/15-crafting.md § Near misses
and waste). A fallback catches
whole families of wrong guesses by what they are made of and which role each
plays, so the author need not anticipate each one (§ Fallbacks).

Both only answer an attempt that matched no recipe. Nothing here changes the
playthrough: each returns what applies and what it costs, and `work` carries
it out.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from mace.content import ContentError
from mace.engine.context import RuleContext
from mace.engine.craft.matching import fit
from mace.engine.craft.scope import (
    Part,
    Scoped,
    ScopedFallback,
    definition_of,
    fallbacks_in_scope,
    parts_in,
    parts_of,
    recipes_in_scope,
)
from mace.model import CraftFallback, FallbackMatch, NearMiss, RoleMatch

__all__ = [
    "Fell",
    "fallback_matches",
    "Near",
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
    """A craft fallback that fits the attempt.

    Attributes
    ----------
    scoped : ScopedFallback
        The fallback, with where it lives.
    lost : dict
        Qualified item id to how many it uses up.
    """

    scoped: ScopedFallback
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
        True when it is a tag or item one of the part's options names.
    """
    for option in part.options:
        if option.tag is not None and option.tag == name:
            return True
        if option.item is None:
            continue
        try:
            if (
                context.library.resolve(name, "entities", within=scoped.pack)
                == option.item
            ):
                return True
        except ContentError:
            continue
    return False


def near_miss(
    context: RuleContext, using: Sequence[str], targets: Sequence[str]
) -> Near | None:
    """Find the first near miss the attempt fits.

    Recipes are tried in content order, and a recipe's near misses in the
    order written, so the first written wins.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    using, targets : sequence of str
        The qualified ids selected in each role.

    Returns
    -------
    Near or None
        The near miss, or None when none fits.
    """
    for scoped in recipes_in_scope(context):
        recipe = scoped.recipe
        whole = parts_of(context, scoped)
        for miss in recipe.near_misses:
            kept = [
                part
                for part in whole
                if not any(names(context, scoped, part, name) for name in miss.missing)
            ]
            if miss.swapped:
                kept = [
                    replace(part, role="target" if part.role == "using" else "using")
                    for part in kept
                ]
            parts = [*kept]
            for role, rows in (
                ("using", miss.extra_using),
                ("target", miss.extra_targets),
            ):
                for part, row in zip(
                    parts_in(context, scoped, rows, role, len(parts) + 1),
                    rows,
                    strict=True,
                ):
                    parts.append(replace(part, consumed=bool(row.consumed)))
            assigned = fit(context, parts, using, targets)
            if assigned is None:
                continue
            return Near(
                scoped, miss, lost_by_names(context, scoped, miss.lose, parts, assigned)
            )
    return None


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
    context: RuleContext, using: Sequence[str], targets: Sequence[str]
) -> Fell | None:
    """Find the first craft fallback the attempt fits.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    using, targets : sequence of str
        The qualified ids selected in each role.

    Returns
    -------
    Fell or None
        The fallback and what it uses up, or None when none fits.
    """
    pools = {"using": sorted(set(using)), "target": sorted(set(targets))}
    for scoped in fallbacks_in_scope(context):
        fallback = scoped.fallback
        found: dict[str, list[str]] = {}
        fits = True
        for role, match in (("using", fallback.using), ("target", fallback.targets)):
            kinds = pools[role]
            if match is None:
                found[role] = kinds
                continue
            matched = [kind for kind in kinds if _is(context, scoped.pack, match, kind)]
            found[role] = matched
            if match.if_all is not None:
                fits = fits and bool(kinds) and len(matched) == len(kinds)
            else:
                fits = fits and bool(matched)
        if not fits:
            continue
        # What can be used up is what the player carries or wears: a fixture
        # around is part of the world, not of the guess's cost.
        lost: dict[str, int] = {}
        for role in ("using", "target"):
            rule = _loss(fallback, role)
            usable = [
                kind
                for kind in pools[role]
                if definition_of(context, kind).kind != "fixture"
            ]
            if rule == "all":
                lost.update({kind: 1 for kind in usable})
            elif rule == "one":
                first = next((kind for kind in found[role] if kind in usable), None)
                if first is not None:
                    lost[first] = 1
        return Fell(scoped, lost)
    return None


def _loss(fallback: CraftFallback, role: str) -> str:
    """What a fallback uses up in one role.

    Parameters
    ----------
    fallback : CraftFallback
        The fallback.
    role : str
        `using` or `target`.

    Returns
    -------
    str
        `all`, `one` or `none`.
    """
    loss = fallback.lose
    if isinstance(loss, str):
        return loss
    return loss.using if role == "using" else loss.targets


def _is(context: RuleContext, pack: str, role: RoleMatch, kind: str) -> bool:
    """Whether a thing is what a fallback asks about in a role.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    pack : str
        The pack the fallback was written in.
    role : RoleMatch
        The role's question.
    kind : str
        Qualified entity id.

    Returns
    -------
    bool
        True when it carries the tag, or is the item.
    """
    match: FallbackMatch | None = (
        role.if_all if role.if_all is not None else role.if_any
    )
    assert match is not None
    if match.tag is not None:
        return match.tag in definition_of(context, kind).tags
    assert match.item is not None
    return context.library.resolve(match.item, "entities", within=pack) == kind


def fallback_matches(
    context: RuleContext, scoped: ScopedFallback, role: str, kind: str
) -> bool:
    """Whether a thing is what a fallback asks about in a role.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : ScopedFallback
        The fallback.
    role : str
        `using` or `target`.
    kind : str
        Qualified entity id.

    Returns
    -------
    bool
        False when the fallback does not ask about that role.
    """
    match = scoped.fallback.using if role == "using" else scoped.fallback.targets
    return match is not None and _is(context, scoped.pack, match, kind)
