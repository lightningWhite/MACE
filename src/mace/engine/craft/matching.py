"""Matching a selection to a recipe: exact, and deterministic.

A selection matches when every selected thing is used by the recipe and every
input and tool of the recipe is filled by something selected. Extras mean no
match (docs/15-crafting.md § Matching is exact). Quantities are not part of
the guess: the player selects kinds, and the recipe takes what it needs from
what they carry.

Several selected things may be able to fill a part, and one thing may be able
to fill two. The search tries assignments in a fixed order and takes the first
that works:

- the selection is sorted by qualified item id, so the order the player ticked
  things in changes nothing;
- parts are filled in the order the recipe lists them, inputs and then tools;
- the first part's choice varies slowest.

Recipes are tried in content order, and the first that fits wins.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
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

__all__ = ["Matched", "Short", "assignments", "fit", "match", "needed"]


@dataclass(frozen=True, slots=True)
class Matched:
    """A recipe the selection fills exactly, with what fills each part.

    Attributes
    ----------
    scoped : Scoped
        The recipe.
    parts : tuple of Part
        Its parts, in card order.
    kinds : tuple of str
        The qualified item id filling each part, in the same order.
    """

    scoped: Scoped
    parts: tuple[Part, ...]
    kinds: tuple[str, ...]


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


def assignments(
    parts: Sequence[Part],
    candidates: Sequence[Sequence[str]],
    held: Holdings | None = None,
) -> Iterator[tuple[str, ...]]:
    """Every way of filling the parts, in a fixed order.

    Parameters
    ----------
    parts : sequence of Part
        The parts.
    candidates : sequence of sequence of str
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
        for kind in candidates[at]:
            if held is not None and spent.get(kind, 0) + qty > held.held(kind):
                continue
            spent[kind] = spent.get(kind, 0) + qty
            chosen.append(kind)
            yield from fill(at + 1)
            chosen.pop()
            spent[kind] -= qty

    return fill(0)


def fit(
    context: RuleContext, parts: Sequence[Part], kinds: Sequence[str]
) -> tuple[str, ...] | None:
    """Fill a list of parts exactly, without counting what is held.

    The same exact rule as a recipe's: every selected kind is used and every
    part is filled by something selected. Quantities are not part of the guess,
    so nothing here asks whether enough is carried.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    parts : sequence of Part
        The parts to fill.
    kinds : sequence of str
        The qualified ids of the things selected.

    Returns
    -------
    tuple of str or None
        The kind filling each part, by the first assignment in the fixed order;
        None when no assignment uses exactly the selection.
    """
    chosen = sorted(set(kinds))
    candidates = [
        [kind for kind in chosen if provides(context, part, kind)] for part in parts
    ]
    if not all(candidates):
        return None
    for assigned in assignments(parts, candidates):
        if set(assigned) == set(chosen):
            return assigned
    return None


def match(
    context: RuleContext, verb: str, selection: Sequence[str], held: Holdings
) -> Matched | Short | None:
    """Find the recipe a selection and a verb make.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb : str
        The qualified verb id.
    selection : sequence of str
        The qualified ids of the things selected.
    held : Holdings
        What the player has.

    Returns
    -------
    Matched or Short or None
        The first recipe in content order that the selection fills and the
        player carries enough for; failing that, the first that it fills but
        for a shortage, which says what is short; failing that, None.
    """
    kinds = sorted(set(selection))
    shortage: Short | None = None

    for scoped in recipes_in_scope(context):
        if (
            context.library.resolve(scoped.recipe.verb, "verbs", within=scoped.pack)
            != verb
        ):
            continue
        parts = parts_of(context, scoped)
        candidates = [
            [kind for kind in kinds if provides(context, part, kind)] for part in parts
        ]
        if not all(candidates):
            continue

        first: tuple[str, ...] | None = None
        for assigned in assignments(parts, candidates):
            if set(assigned) != set(kinds):
                continue
            if first is None:
                first = assigned
            total = needed(parts, assigned)
            if all(held.held(kind) >= qty for kind, qty in total.items()):
                return Matched(scoped, parts, assigned)

        if first is not None and shortage is None:
            shortage = _short(context, parts, first, held)

    return shortage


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
