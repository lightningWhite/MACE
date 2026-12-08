"""Quests — the middle layer between a scene and the end of the game.

A game can get by with `game.winConditions` alone. A game that feels like it
has a plot needs stages: something to be doing now, a journal line saying what,
and a way to fail it that is not death.
"""

from __future__ import annotations

from pydantic import Field

from mace.model.base import ContentModel, Id, RecipeRef
from mace.model.conditions import Conditions
from mace.model.effects import Effect

__all__ = [
    "Quest",
    "QuestStage",
]


class QuestStage(ContentModel):
    """One step of a quest.

    Attributes
    ----------
    id : str
        Stage id, referenced by the `questStage` condition.
    journal : str
        What the player reads in the quest log while this stage is current.
    complete : tuple of Condition
        Conditions that advance to the next stage.
    fail : tuple of Condition or None
        Conditions that fail the whole quest.
    on_enter : tuple of Effect
        Effects fired when this stage becomes current.
    deadline_ticks : int or None
        Fails the quest once this stage has been current for this many ticks.
        Shorthand for a tick-count `fail` condition, checked alongside `fail`
        (either one failing the quest is enough).
    aims : tuple of str
        The recipes this stage is about (docs/15-crafting.md § Think). While
        the stage is current, `Think` points at what leads toward them before
        anything else, and may say "it might help toward a campfire". An aim
        is a name the story has already given the player, so the name is
        safe to say.
    """

    id: Id
    journal: str
    complete: Conditions = Field(min_length=1)
    fail: Conditions | None = None
    on_enter: tuple[Effect, ...] = ()
    deadline_ticks: int | None = Field(default=None, gt=0)
    aims: tuple[RecipeRef, ...] = ()


class Quest(ContentModel):
    """An objective with stages, a journal, and consequences."""

    id: Id
    name: str
    summary: str | None = None
    hidden_until: Conditions | None = None
    stages: tuple[QuestStage, ...] = Field(min_length=1)
    on_complete: tuple[Effect, ...] = ()
    on_fail: tuple[Effect, ...] = ()
