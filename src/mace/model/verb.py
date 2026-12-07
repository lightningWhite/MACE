"""Verbs — the things a player does to a selection at the Workbench.

A verb is content rather than a hard-coded word, which is what lets a survival
game have *lash* and *whittle*, a sci-fi game *solder*, and an alchemy game
*distil*. A recipe names exactly one verb; a verb names nothing back.

See docs/15-crafting.md § Verbs.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from mace.model.base import ContentModel, Id
from mace.model.conditions import Conditions

__all__ = ["Verb", "VerbUse"]

#: Where a verb shows. Only `craft` does anything until gathering lands
#: (docs/plans/crafting.md step 9); the other two are accepted so a pack can be
#: written for the finished design.
VerbUse = Literal["craft", "gather", "both"]


class Verb(ContentModel):
    """Something the player can do to what they have selected.

    Attributes
    ----------
    id : str
        The verb's id, unique within its pack.
    name : str
        The button's label: "Lash".
    prompt : str or None
        A longer phrasing for the confirm line: "Bind them together".
    needs : tuple of Condition
        When the verb can be tried at all. A verb whose needs are not met is
        shown but disabled, with `cannot` as the reason.
    cannot : str or None
        Why the verb is disabled, said to the player.
    minutes : int
        How long a *failed* attempt with this verb costs. A successful attempt
        costs its recipe's `minutes` instead.
    known : bool
        Whether the player starts with the verb. A verb with `known: false` is
        hidden until an effect teaches it.
    for_ : {'craft', 'gather', 'both'}
        Whether the verb shows on the Workbench, as a way of gathering, or
        both. Written `for` in content.
    say : str or None
        What is narrated when no recipe matches. "Nothing comes of it." when
        absent. Per verb, because "You strike them together. Nothing." and
        "You bind them together. It falls apart." read better than one line.
    """

    id: Id
    name: str
    prompt: str | None = None
    needs: Conditions = ()
    cannot: str | None = None
    minutes: int = Field(default=10, ge=0)
    known: bool = True
    for_: VerbUse = Field(default="craft", alias="for")
    say: str | None = None
