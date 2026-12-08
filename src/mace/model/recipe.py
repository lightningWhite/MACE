"""Recipes — what goes in, what verb is done to it, and what comes out.

A recipe is discovered rather than looked up: the player selects things, picks
a verb, and tries. The first time one works it becomes know-how, and from then
on it is one tap. The engine's matching is exact (docs/15-crafting.md § Matching
is exact), which is what keeps a guess a real guess.

See docs/15-crafting.md § Recipes.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import Field, field_validator, model_validator

from mace.model.base import ContentModel, EntityRef, Id, Tag, VerbRef
from mace.model.conditions import Conditions
from mace.model.effects import Effect

__all__ = ["Failure", "NearMiss", "Recipe", "RecipeInput", "RecipeOutput"]


def names_rows(key: str) -> Callable[[Any], Any]:
    """Accept a bare name where a row is expected, as a row with that key.

    Lets `extra: [green-wood]` mean `extra: [{tag: green-wood}]`, which is what
    a form with one line per name can write.

    Parameters
    ----------
    key : str
        The row's field a bare name stands for.

    Returns
    -------
    Callable
        A before-validator for a list of rows.
    """

    def convert(value: Any) -> Any:
        if isinstance(value, list | tuple):
            return [{key: one} if isinstance(one, str) else one for one in value]
        return value

    return convert


def or_name_items(schema: dict[str, Any]) -> None:
    """Widen the JSON Schema of a list of rows so a row may be a bare name.

    Parameters
    ----------
    schema : dict
        The field's schema, changed in place.
    """
    schema["items"] = {"anyOf": [{"type": "string"}, schema["items"]]}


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


class Failure(ContentModel):
    """The right attempt at the wrong moment, or at an unlucky one.

    Attributes
    ----------
    when : tuple of Condition
        What is true of the moment that spoils it. Absent, the failure answers
        a lost `chance` roll instead: the recipe's own `when` held, and the
        dice did not. The first that applies is used.
    lose : tuple of str
        The parts of the recipe that are used up, named by their `tag` or
        `item` as the recipe wrote them. Each loses the quantity the recipe
        asks for, as far as the player has it. Default nothing.
    say : str
        What is narrated.
    effects : tuple of Effect
        Anything else: a burned hand, a stat drop.
    """

    when: Conditions = ()
    lose: tuple[str, ...] = ()
    say: str
    effects: tuple[Effect, ...] = ()


class NearMiss(ContentModel):
    """An attempt the author anticipated: close to a recipe, with a reaction.

    It is matched exactly, against the recipe's inputs and tools without
    those listed in `missing`, plus those listed in `extra`, and only on an
    attempt that matches no recipe.

    Attributes
    ----------
    missing : tuple of str
        Parts of the recipe left out, named by `tag` or `item` as written.
    extra : tuple of RecipeInput
        Things selected that the recipe does not use. A bare name is a tag:
        `extra: [green-wood]`.
    verb : str or None
        A different verb from the recipe's. Default the recipe's own.
    say : str
        The reaction. This is the hint.
    lose : tuple of str
        Which selected things are used up, named as in `missing` (or as one
        of `extra`). Default none.
    effects : tuple of Effect
        Anything else: a burned hand, a stat drop.
    """

    missing: tuple[str, ...] = ()
    extra: tuple[RecipeInput, ...] = Field(default=(), json_schema_extra=or_name_items)
    verb: VerbRef | None = None
    say: str
    lose: tuple[str, ...] = ()
    effects: tuple[Effect, ...] = ()

    _extra_names = field_validator("extra", mode="before")(names_rows("tag"))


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
    when : tuple of Condition
        What must be true of the moment: weather, place, time of day, a stat.
        Not something the player selects.
    cannot : str or None
        Why `when` does not hold, said on the know-how card once it has
        stopped the player.
    chance : float or None
        0 to 1. Absent means it always works when everything else is right.
        Rolled on the `craft` stream, and only when present.
    fails_when : tuple of Failure
        What is lost and said when the moment is wrong, or the roll is lost.
    near_misses : tuple of NearMiss
        Reactions to attempts that are almost this recipe.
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
    when: Conditions = ()
    cannot: str | None = None
    chance: float | None = Field(default=None, ge=0, le=1)
    fails_when: tuple[Failure, ...] = ()
    near_misses: tuple[NearMiss, ...] = ()
    minutes: int = Field(default=30, ge=0)
    hint: str | None = None
    output: tuple[RecipeOutput, ...] = Field(min_length=1)
    effects: tuple[Effect, ...] = ()
    say: str | None = None
    known: bool = False
    secret: bool = False
    tags: tuple[Tag, ...] = ()
