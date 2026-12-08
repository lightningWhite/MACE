"""Recipes — what is used, what it is used on, and what comes out.

A recipe is discovered rather than looked up: the player picks some things to
*use* and some to use them *on*, and tries. The first time one works it becomes
know-how, and from then on it is one tap. The engine's matching is exact about
what each thing is for and which role it plays (docs/15-crafting.md § Matching),
which is what keeps a guess a real guess.

See docs/15-crafting.md § Recipes and ADR-0022.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from mace.model.base import ContentModel, EntityRef, Id, Tag, VerbRef
from mace.model.conditions import Conditions
from mace.model.effects import Effect

__all__ = [
    "Failure",
    "NearMiss",
    "PartOption",
    "Recipe",
    "RecipeOutput",
    "RecipePart",
    "Role",
    "refuse_on_key",
]

#: Which side of "use these on those" a thing is on.
Role = Literal["using", "target"]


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


def refuse_on_key(value: Any) -> Any:
    """Say what to write instead of `on:`.

    YAML 1.1 reads an unquoted `on:` as the boolean key `True`, so an author who
    writes the player's words ("use these on those") gets an unhelpful "extra
    inputs" error. The role is `targets`.

    Parameters
    ----------
    value : object
        What a model is about to validate.

    Returns
    -------
    object
        `value`, unchanged.

    Raises
    ------
    ValueError
        If it is a mapping with the key `on` (or the boolean YAML made of it).
    """
    if isinstance(value, dict) and (True in value or "on" in value):
        raise ValueError("write `targets:`, not `on:` (YAML reads `on` as true)")
    return value


class PartOption(ContentModel):
    """One of the alternatives for a part: an item, or anything with a tag.

    Attributes
    ----------
    item : str or None
        One particular item.
    tag : str or None
        Anything carrying this tag. Exactly one of `item` and `tag`.
    """

    item: EntityRef | None = None
    tag: Tag | None = None

    @model_validator(mode="after")
    def _one_of_item_and_tag(self) -> PartOption:
        """An option is one particular item, or anything with a tag."""
        if (self.item is None) == (self.tag is None):
            raise ValueError("an option needs exactly one of `item` and `tag`")
        return self


class RecipePart(ContentModel):
    """One part a recipe asks for, in the `using` or the `targets` list.

    Attributes
    ----------
    item : str or None
        One particular item.
    tag : str or None
        Anything carrying this tag. Prefer tags: an author who writes
        `{tag: sharp-stone}` once lets a flint shard, a broken shell and an
        obsidian flake all serve.
    any_of : tuple of PartOption
        Alternatives: any one of these will do. Written `anyOf`. A bare name is
        a tag, `anyOf: [tinder, dry-grass]`. Exactly one of `item`, `tag` and
        `anyOf`.
    qty : int
        How many. The player selects *kinds*; the recipe takes this many from
        what they carry.
    label : str or None
        How the know-how card names the part: "a sharp stone". Defaults to
        the tag with hyphens as spaces, or the item's name, or for `anyOf` its
        options' names joined with "or".
    consumed : bool or None
        Whether the part is used up. Absent means the default: what is used
        on something is, what is used is not. A twig used on a fire is
        `consumed: true`.
    """

    item: EntityRef | None = None
    tag: Tag | None = None
    any_of: tuple[PartOption, ...] = Field(default=(), json_schema_extra=or_name_items)
    qty: int = Field(default=1, ge=1)
    label: str | None = None
    consumed: bool | None = None

    _any_of_names = field_validator("any_of", mode="before")(names_rows("tag"))

    @model_validator(mode="after")
    def _one_way_to_say_it(self) -> RecipePart:
        """A part is an item, a tag, or a list of alternatives."""
        said = (self.item is not None) + (self.tag is not None) + bool(self.any_of)
        if said != 1:
            raise ValueError("a part needs exactly one of `item`, `tag` and `anyOf`")
        return self

    def options(self) -> tuple[PartOption, ...]:
        """Everything that would fill the part, as options.

        Returns
        -------
        tuple of PartOption
            The one item or tag as a single option, or the alternatives.
        """
        if self.any_of:
            return self.any_of
        return (PartOption(item=self.item, tag=self.tag),)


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

    It is matched exactly, against the recipe's parts without those listed in
    `missing`, plus those listed in `extra`, and only on an attempt that
    matches no recipe.

    Attributes
    ----------
    missing : tuple of str
        Parts of the recipe left out, named by `tag` or `item` as written (in
        either list).
    extra_using : tuple of RecipePart
        Written `extraUsing`. Things used that the recipe does not use. A bare
        name is a tag: `extraUsing: [green-wood]`.
    extra_targets : tuple of RecipePart
        Written `extraTargets`. Things worked on that the recipe does not use.
    swapped : bool
        The right things in the wrong roles: every part's role is turned round
        (what the recipe uses is selected as the thing worked on, and the other
        way about) before the guess is matched. Combines with `missing`.
    say : str
        The reaction. This is the hint.
    lose : tuple of str
        Which selected things are used up, named as in `missing` (or as one
        of `extra`). Default none.
    effects : tuple of Effect
        Anything else: a burned hand, a stat drop.
    """

    missing: tuple[str, ...] = ()
    extra_using: tuple[RecipePart, ...] = Field(
        default=(), json_schema_extra=or_name_items
    )
    extra_targets: tuple[RecipePart, ...] = Field(
        default=(), json_schema_extra=or_name_items
    )
    swapped: bool = False
    say: str
    lose: tuple[str, ...] = ()
    effects: tuple[Effect, ...] = ()

    _extra_names = field_validator("extra_using", "extra_targets", mode="before")(
        names_rows("tag")
    )


class Recipe(ContentModel):
    """A way of making something.

    Attributes
    ----------
    id : str
        The recipe's id, unique within its pack.
    name : str
        What the player sees once they know the recipe.
    verb : str or None
        Optional. The action in a word, for the button that tells two recipes
        with the same parts apart, and for Think's hint. It gates nothing.
    using : tuple of RecipePart
        What the player works with: the knife, the flint. Not used up by
        default.
    targets : tuple of RecipePart
        What they work on: the husk, the tinder. Used up by default. At least
        one part in `using` and `targets` together.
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
        verb's `prompt`, and without a verb to "You could use the X on
        something."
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
    verb: VerbRef | None = None
    using: tuple[RecipePart, ...] = ()
    targets: tuple[RecipePart, ...] = ()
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

    @model_validator(mode="before")
    @classmethod
    def _not_on(cls, value: Any) -> Any:
        """Refuse the key `on`, and say what to write."""
        return refuse_on_key(value)

    @model_validator(mode="after")
    def _something_to_work_with(self) -> Recipe:
        """A recipe asks for at least one part, used or worked on."""
        if not self.using and not self.targets:
            raise ValueError("a recipe needs at least one part in `using` or `targets`")
        return self
