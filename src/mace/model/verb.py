"""Verbs — the things a player does to a selection at the Workbench.

A verb is content rather than a hard-coded word, which is what lets a survival
game have *lash* and *whittle*, a sci-fi game *solder*, and an alchemy game
*distil*. A recipe names exactly one verb; a verb names nothing back.

See docs/15-crafting.md § Verbs.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from mace.model.base import ContentModel, EntityRef, Id, Tag
from mace.model.conditions import Conditions
from mace.model.effects import Effect
from mace.model.recipe import RecipeOutput, names_rows, or_name_items

__all__ = ["Fallback", "FallbackMatch", "Verb", "VerbUse"]

#: Where a verb shows. Only `craft` does anything until gathering lands
#: (docs/plans/crafting.md step 9); the other two are accepted so a pack can be
#: written for the finished design.
VerbUse = Literal["craft", "gather", "both"]


class FallbackMatch(ContentModel):
    """A kind of thing a fallback looks for in the selection.

    Attributes
    ----------
    tag : str or None
        Anything carrying this tag.
    item : str or None
        One particular item. Exactly one of `tag` and `item`.
    """

    tag: Tag | None = None
    item: EntityRef | None = None

    @model_validator(mode="after")
    def _one_of_tag_and_item(self) -> FallbackMatch:
        """A match is a tag, or one particular item."""
        if (self.tag is None) == (self.item is None):
            raise ValueError("a match needs exactly one of `tag` and `item`")
        return self


def _tag_name(schema: dict[str, Any]) -> None:
    """Widen the JSON Schema of an optional match so it may be a bare tag.

    Parameters
    ----------
    schema : dict
        The field's schema, changed in place.
    """
    inner = dict(schema)
    schema.clear()
    schema["anyOf"] = [{"type": "string"}, inner]


class Fallback(ContentModel):
    """What a verb does with a wrong guess that still should do something.

    Attributes
    ----------
    if_all : FallbackMatch or None
        Matches when every selected thing fits. Written `ifAll`. A bare name
        is a tag.
    if_any : FallbackMatch or None
        Matches when at least one does. Exactly one of `ifAll` and `ifAny`.
    output : tuple of RecipeOutput
        What it makes: often nothing, sometimes junk. A bare name is an item.
    lose : {'all', 'one', 'none'}
        What it uses up from the pack: one of each kind selected, one of the
        first that matched, or nothing. A fixture around is never used up.
    say : str or None
        What happens. The verb's `say` when absent.
    effects : tuple of Effect
        Anything else: a burned hand.
    """

    if_all: FallbackMatch | None = Field(default=None, json_schema_extra=_tag_name)
    if_any: FallbackMatch | None = Field(default=None, json_schema_extra=_tag_name)
    output: tuple[RecipeOutput, ...] = Field(
        default=(), json_schema_extra=or_name_items
    )
    lose: Literal["all", "one", "none"] = "none"
    say: str | None = None
    effects: tuple[Effect, ...] = ()

    _output_names = field_validator("output", mode="before")(names_rows("item"))

    @field_validator("if_all", "if_any", mode="before")
    @classmethod
    def _bare_tag(cls, value: Any) -> Any:
        """A bare name is a tag: `ifAll: food` means `ifAll: {tag: food}`."""
        return {"tag": value} if isinstance(value, str) else value

    @model_validator(mode="after")
    def _one_of_all_and_any(self) -> Fallback:
        """A fallback asks about every selected thing, or about any one."""
        if (self.if_all is None) == (self.if_any is None):
            raise ValueError("a fallback needs exactly one of `ifAll` and `ifAny`")
        return self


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
    fallbacks : tuple of Fallback
        What happens when no recipe or near miss matches but something still
        should, tried in order.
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
    fallbacks: tuple[Fallback, ...] = ()
    say: str | None = None
