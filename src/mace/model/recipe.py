"""Recipes — what goes in, what verb is done to it, and what comes out.

A recipe is discovered rather than looked up: the player selects things, picks
a verb, and tries. The first time one works it becomes know-how, and from then
on it is one tap. The engine's matching is exact (docs/15-crafting.md § Matching
is exact), which is what keeps a guess a real guess.

See docs/15-crafting.md § Recipes.
"""

from __future__ import annotations

from pydantic import Field, model_validator

from mace.model.base import ContentModel, EntityRef, Id, Tag, VerbRef
from mace.model.effects import Effect

__all__ = ["Recipe", "RecipeInput", "RecipeOutput"]


class RecipeInput(ContentModel):
    """One part a recipe asks for: an input, or a tool.

    Attributes
    ----------
    item : str or None
        One particular item.
    tag : str or None
        Anything carrying this tag. Exactly one of `item` and `tag`. Prefer
        tags: an author who writes `{tag: sharp-stone}` once lets a flint
        shard, a broken shell and an obsidian flake all serve.
    qty : int
        How many. The player selects *kinds*; the recipe takes this many from
        what they carry.
    label : str or None
        How the know-how card names the part: "a sharp stone". Defaults to
        the tag with hyphens as spaces, or the item's name.
    consumed : bool or None
        Whether the part is used up. Absent means the default: an input is,
        a tool is not.
    """

    item: EntityRef | None = None
    tag: Tag | None = None
    qty: int = Field(default=1, ge=1)
    label: str | None = None
    consumed: bool | None = None

    @model_validator(mode="after")
    def _one_of_item_and_tag(self) -> RecipeInput:
        """A part is one particular item, or anything with a tag."""
        if (self.item is None) == (self.tag is None):
            raise ValueError("a part needs exactly one of `item` and `tag`")
        return self


class RecipeOutput(ContentModel):
    """One thing a recipe makes.

    Attributes
    ----------
    item : str or None
        The item that goes into the player's pack.
    place : str or None
        A fixture set down at the player's location: a fire, a shelter, a
        snare. Exactly one of `item` and `place`.
    qty : int
        How many.
    """

    item: EntityRef | None = None
    place: EntityRef | None = None
    qty: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def _one_of_item_and_place(self) -> RecipeOutput:
        """An output goes in the pack, or is set down where the player stands."""
        if (self.item is None) == (self.place is None):
            raise ValueError("an output needs exactly one of `item` and `place`")
        return self


class Recipe(ContentModel):
    """A way of making something.

    Attributes
    ----------
    id : str
        The recipe's id, unique within its pack.
    name : str
        What the player sees once they know the recipe.
    verb : str
        The verb that makes it. Exactly one.
    inputs : tuple of RecipeInput
        What goes in, and is used up by default. At least one.
    tools : tuple of RecipeInput
        What must be selected but is not used up by default: the knife, the
        anvil.
    minutes : int
        How long it takes when it works.
    hint : str or None
        What guided help says to do with a part it names. Defaults to the
        verb's `prompt`.
    output : tuple of RecipeOutput
        What comes out. At least one.
    effects : tuple of Effect
        Anything else that happens on success: a quest advances, a stat drops
        from the effort.
    say : str or None
        Narrated on success. `{name}` is the recipe's name. "You make {name}."
        when absent.
    known : bool
        Whether the player starts knowing it.
    secret : bool
        Never counted by the hint. For easter eggs.
    tags : tuple of str
        Free-form grouping for the know-how list: `fire`, `shelter`.
    """

    id: Id
    name: str
    verb: VerbRef
    inputs: tuple[RecipeInput, ...] = Field(min_length=1)
    tools: tuple[RecipeInput, ...] = ()
    minutes: int = Field(default=30, ge=0)
    hint: str | None = None
    output: tuple[RecipeOutput, ...] = Field(min_length=1)
    effects: tuple[Effect, ...] = ()
    say: str | None = None
    known: bool = False
    secret: bool = False
    tags: tuple[Tag, ...] = ()
