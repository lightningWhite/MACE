"""Verbs — the action a recipe is named for.

A verb is content rather than a hard-coded word, which is what lets a survival
game have *lash* and *whittle*, a sci-fi game *solder*, and an alchemy game
*distil*. Since ADR-0022 the Workbench no longer asks the player to pick one:
they use some things on others. A recipe may still name a verb, and the verb
gives the button its words when two recipes want the same parts ("Shred" or
"Cut"). Gathering (docs/plans/crafting.md step 9) will offer `for: gather`
verbs as ways of searching a place.

See docs/15-crafting.md § Verbs and docs/decisions/0022-use-this-on-that.md.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from mace.model.base import ContentModel, Id
from mace.model.conditions import Conditions

__all__ = ["Verb", "VerbUse"]

#: Where a verb is used. Crafting does not read it any more: a recipe's verb is
#: a word, not a gate. Gathering will (step 9).
VerbUse = Literal["craft", "gather", "both"]


class Verb(ContentModel):
    """A named action.

    Attributes
    ----------
    id : str
        The verb's id, unique within its pack.
    name : str
        The word: "Lash". What a choice between two recipes is labelled with.
    prompt : str or None
        A longer phrasing: "Bind them together". Think's hint when a recipe
        names this verb and has no `hint` of its own.
    needs : tuple of Condition
        When a gathering verb can be tried at all. Crafting ignores it: a
        recipe's own `when` gates a recipe.
    cannot : str or None
        Why a gathering verb is disabled, said to the player.
    minutes : int
        How long a gathering attempt with this verb costs.
    known : bool
        Whether the player starts with the verb. A verb with `known: false` is
        hidden until an effect teaches it.
    for_ : {'craft', 'gather', 'both'}
        Written `for` in content. Only gathering reads it.
    """

    id: Id
    name: str
    prompt: str | None = None
    needs: Conditions = ()
    cannot: str | None = None
    minutes: int = Field(default=10, ge=0)
    known: bool = True
    for_: VerbUse = Field(default="craft", alias="for")
