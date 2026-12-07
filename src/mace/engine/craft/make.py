"""Which parts Make uses.

A recipe that asks for "a sharp stone" by tag can often be filled more than one
way, and one tap of Make has to pick without quietly spending the obsidian
blade on a crude spear. The choice is a rule, so it is made here, and the
know-how card in the view-model reports it rather than working it out again.

The order, for a part nobody has chosen:

1. A pick the player made (`Make.using`) beats everything.
2. Then the choice remembered for this recipe, if it can still be filled.
3. What is in the pack, then a fixture around, and never something equipped
   unless nothing else fills the part.
4. What the player has the **most** of.
5. The lowest `baseValue`.
6. The first in the pack, by item id.

The parts are then filled in card order, and if that dead-ends (one stick
tagged for two parts, and only one stick) the search backs up and takes the
first complete assignment in the same preference order.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from mace.engine.context import RuleContext
from mace.engine.craft.matching import assignments
from mace.engine.craft.scope import (
    Holdings,
    Part,
    Scoped,
    definition_of,
    parts_of,
    provides,
)

__all__ = ["PartPlan", "Plan", "plan"]


@dataclass(frozen=True, slots=True)
class PartPlan:
    """What Make would do about one part.

    Attributes
    ----------
    part : Part
        The part.
    using : str or None
        The qualified item id it would use, or None when nothing fills it.
    alternatives : tuple of str
        Other items that could fill it and are held in enough number, best
        first. Empty when there is no choice to make.
    """

    part: Part
    using: str | None
    alternatives: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Plan:
    """What Make would do for a recipe, right now.

    Attributes
    ----------
    scoped : Scoped
        The recipe.
    parts : tuple of PartPlan
        One per part, in card order.
    kinds : tuple of str or None
        The item filling each part when every part can be filled at once, or
        None when something is missing.
    """

    scoped: Scoped
    parts: tuple[PartPlan, ...]
    kinds: tuple[str, ...] | None

    @property
    def ready(self) -> bool:
        """Whether every part can be filled at once.

        Returns
        -------
        bool
            True when Make would work.
        """
        return self.kinds is not None

    @property
    def missing(self) -> tuple[Part, ...]:
        """The parts nothing fills.

        Returns
        -------
        tuple of Part
            In card order. Empty when the recipe is ready.
        """
        return tuple(one.part for one in self.parts if one.using is None)


def plan(
    context: RuleContext,
    scoped: Scoped,
    held: Holdings,
    remembered: Mapping[int, str] | None = None,
    picks: Mapping[int, str] | None = None,
) -> Plan:
    """Work out what Make would use.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.
    held : Holdings
        What the player has.
    remembered : mapping or None
        The choices remembered for this recipe: card position to item id.
    picks : mapping or None
        The player's picks for this attempt, in the same shape.

    Returns
    -------
    Plan
        The parts, what fills them, and whether Make would work.
    """
    parts = parts_of(context, scoped)
    remembered = remembered or {}
    picks = picks or {}

    def rank(kind: str) -> tuple[int, int, float, str]:
        props = definition_of(context, kind).item
        value = 0.0 if props is None or props.base_value is None else props.base_value
        return (held.tier(kind), -held.held(kind), value, kind)

    ranked: list[list[str]] = []
    for part in parts:
        options = sorted(
            (kind for kind in held.kinds() if provides(context, part, kind)),
            key=rank,
        )
        ranked.append(options)

    preferred: list[list[str]] = []
    for part, options in zip(parts, ranked, strict=True):
        if part.index in picks:
            preferred.append([kind for kind in options if kind == picks[part.index]])
            continue
        remembered_kind = remembered.get(part.index)
        if remembered_kind in options:
            options = [remembered_kind, *(k for k in options if k != remembered_kind)]
        preferred.append(options)

    complete = next(assignments(parts, preferred, held), None)

    chosen: list[str | None]
    if complete is not None:
        chosen = list(complete)
    else:
        # Nothing fills every part at once. Show what would be used for as many
        # parts as can be filled, so the card can say what is missing.
        left = {kind: held.held(kind) for kind in held.kinds()}
        chosen = []
        for part, options in zip(parts, preferred, strict=True):
            pick = next((kind for kind in options if left[kind] >= part.qty), None)
            if pick is not None:
                left[pick] -= part.qty
            chosen.append(pick)

    planned = []
    for part, options, using in zip(parts, ranked, chosen, strict=True):
        alternatives = tuple(
            kind for kind in options if kind != using and held.held(kind) >= part.qty
        )
        planned.append(PartPlan(part, using, alternatives))
    return Plan(
        scoped,
        tuple(planned),
        None if complete is None else tuple(complete),
    )
