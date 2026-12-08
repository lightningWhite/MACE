"""Matching a selection to a recipe: exact about roles, open to alternatives.

The player selects things to *use* and things to use them *on*. A selection
matches a recipe when

- every thing selected as used fills some `using` part, and every thing
  selected as worked on fills some `targets` part (by item, tag or `anyOf`), and
- every part of the recipe is filled by something selected in its role.

A thing that fills no part means no match (docs/15-crafting.md § Matching), so
selecting everything reveals nothing. Several selected things may fill the same
part as alternatives (a tinder bundle and dry grass for "tinder"): the part
takes what it needs from the best of them, and the others are left alone.
Quantities are not part of the guess: the player selects kinds, and the recipe
takes what it needs from what they carry.

When one thing could fill two parts, or two things the same, the search tries
assignments in a fixed order and takes the first that is held in enough number:

- parts are filled in card order, what is used first and then what is worked on;
- each part tries its candidates best first, by the order Make uses
  (`preference`): in the pack before around before worn, the most held, the
  lowest `baseValue`, then item id;
- the first part's choice varies slowest.

Recipes are tried in content order. Every recipe whose roles the selection
fills is returned, short of materials or not, so the caller can ask the player
to choose between them and the question does not depend on what is carried.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass

from mace.engine.context import RuleContext
from mace.engine.craft.scope import (
    Holdings,
    Part,
    Scoped,
    definition_of,
    parts_of,
    provides,
    recipes_in_scope,
)

__all__ = [
    "Matched",
    "Short",
    "assignments",
    "candidates",
    "fit",
    "fits_roles",
    "match",
    "needed",
    "preference",
]


@dataclass(frozen=True, slots=True)
class Matched:
    """A recipe the selection fills, with what fills each part.

    Attributes
    ----------
    scoped : Scoped
        The recipe.
    parts : tuple of Part
        Its parts, in card order.
    kinds : tuple of str or None
        The qualified item id filling each part, in the same order; None when
        the roles fit but the player does not carry enough.
    short : Short or None
        What is short, when `kinds` is None.
    """

    scoped: Scoped
    parts: tuple[Part, ...]
    kinds: tuple[str, ...] | None
    short: Short | None = None


@dataclass(frozen=True, slots=True)
class Short:
    """A recipe the selection would fill, if the player carried more.

    Attributes
    ----------
    message : str
        What the engine says: "You'll need more kindling than that (3)."
    """

    message: str


def needed(parts: Sequence[Part], kinds: Sequence[str]) -> dict[str, int]:
    """How many of each kind an assignment takes in all.

    Parameters
    ----------
    parts : sequence of Part
        The parts.
    kinds : sequence of str
        The kind filling each, in the same order.

    Returns
    -------
    dict
        Qualified item id to the total its parts ask for.
    """
    total: dict[str, int] = {}
    for part, kind in zip(parts, kinds, strict=True):
        total[kind] = total.get(kind, 0) + part.qty
    return total


def preference(
    context: RuleContext, held: Holdings
) -> Callable[[str], tuple[int, int, float, str]]:
    """The order a part's alternatives are tried in, best first.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    held : Holdings
        What the player has.

    Returns
    -------
    Callable
        A sort key: what is in the pack before a fixture around before what is
        worn; then what the player has the most of; then the lowest
        `baseValue`; then the item id.
    """

    def rank(kind: str) -> tuple[int, int, float, str]:
        props = definition_of(context, kind).item
        value = 0.0 if props is None or props.base_value is None else props.base_value
        return (held.tier(kind), -held.held(kind), value, kind)

    return rank


def candidates(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
    key: Callable[[str], object] | None = None,
) -> list[list[str]]:
    """For each part, the selected things that could fill it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The parts.
    using, targets : sequence of str
        The qualified ids selected in each role.
    key : callable or None
        How to order each part's candidates; by item id when absent.

    Returns
    -------
    list of list of str
        Per part, in the part's role only, best first.
    """
    found = []
    for part in parts:
        pool = using if part.role == "using" else targets
        options = [kind for kind in sorted(set(pool)) if provides(context, part, kind)]
        if key is not None:
            options.sort(key=key)  # type: ignore[arg-type]
        found.append(options)
    return found


def fits_roles(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
) -> bool:
    """Whether a selection is something the parts could be filled from.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The parts.
    using, targets : sequence of str
        The qualified ids selected in each role.

    Returns
    -------
    bool
        True when every part has something selected in its role to fill it and
        every selected thing fills some part in its own role. Quantities are
        not asked.
    """
    if not all(candidates(context, parts, using, targets)):
        return False
    for role, pool in (("using", using), ("target", targets)):
        for kind in set(pool):
            if not any(
                part.role == role and provides(context, part, kind) for part in parts
            ):
                return False
    return True


def assignments(
    parts: Sequence[Part],
    options: Sequence[Sequence[str]],
    held: Holdings | None = None,
) -> Iterator[tuple[str, ...]]:
    """Every way of filling the parts, in a fixed order.

    Parameters
    ----------
    parts : sequence of Part
        The parts.
    options : sequence of sequence of str
        For each part, the kinds that may fill it, best first.
    held : Holdings or None
        When given, an assignment is only offered if what it asks of each kind
        is held. Checked as the search goes, so a dead end is dropped early.

    Yields
    ------
    tuple of str
        One kind per part. The first part's choice changes slowest, and each
        part's candidates are tried in the order given.
    """
    chosen: list[str] = []
    spent: dict[str, int] = {}

    def fill(at: int) -> Iterator[tuple[str, ...]]:
        if at == len(parts):
            yield tuple(chosen)
            return
        qty = parts[at].qty
        for kind in options[at]:
            if held is not None and spent.get(kind, 0) + qty > held.held(kind):
                continue
            spent[kind] = spent.get(kind, 0) + qty
            chosen.append(kind)
            yield from fill(at + 1)
            chosen.pop()
            spent[kind] -= qty

    return fill(0)


def fit(
    context: RuleContext,
    parts: Sequence[Part],
    using: Sequence[str],
    targets: Sequence[str],
) -> tuple[str, ...] | None:
    """Fill a list of parts from a selection, without counting what is held.

    The same rule as a recipe's: every selected thing fills a part in its role
    and every part is filled by something selected. Nothing here asks whether
    enough is carried.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The parts to fill.
    using, targets : sequence of str
        The qualified ids selected in each role.

    Returns
    -------
    tuple of str or None
        The kind filling each part, by the first assignment in the fixed order;
        None when the selection does not fit.
    """
    if not fits_roles(context, parts, using, targets):
        return None
    return next(assignments(parts, candidates(context, parts, using, targets)), None)


def match(
    context: RuleContext,
    using: Sequence[str],
    targets: Sequence[str],
    held: Holdings,
) -> list[Matched]:
    """Find the recipes a selection fills the roles of.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    using, targets : sequence of str
        The qualified ids of the things selected in each role.
    held : Holdings
        What the player has.

    Returns
    -------
    list of Matched
        Every recipe, in content order, whose parts the selection fills in
        their roles, whether or not the player carries enough: one they do not
        has `kinds` None and says what is `short`. The list does not change
        with what is held, so a `choice` indexes it stably.
    """
    rank = preference(context, held)
    found: list[Matched] = []

    for scoped in recipes_in_scope(context):
        parts = parts_of(context, scoped)
        if not fits_roles(context, parts, using, targets):
            continue
        options = candidates(context, parts, using, targets, rank)
        assigned = next(assignments(parts, options, held), None)
        if assigned is not None:
            found.append(Matched(scoped, parts, assigned))
        else:
            first = next(assignments(parts, options))
            found.append(
                Matched(scoped, parts, None, _short(context, parts, first, held))
            )
    return found


def _short(
    context: RuleContext, parts: Sequence[Part], assigned: Sequence[str], held: Holdings
) -> Short:
    """Say what is short, for the first kind in part order that is.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The recipe's parts.
    assigned : sequence of str
        The kind filling each.
    held : Holdings
        What the player has.

    Returns
    -------
    Short
        "You'll need more kindling than that (3)."
    """
    total = needed(parts, assigned)
    for kind in assigned:
        if held.held(kind) < total[kind]:
            name = definition_of(context, kind).name
            return Short(f"You'll need more {name} than that ({total[kind]}).")
    raise AssertionError("an assignment with no shortage is not short")
