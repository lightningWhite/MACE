"""Craft fallbacks — what a wrong guess still turns into.

In Breath of the Wild, cooking the wrong things makes "Dubious Food". A craft
fallback catches a whole family of wrong guesses by what they are made of and
which role each plays (a fish used *in* a fire is not a fire used *on* a
fish), so an author need not anticipate each one. It lives beside recipes, in
the pack's `craftFallbacks`.

See docs/15-crafting.md § Fallbacks and ADR-0022.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field, field_validator, model_validator

from mace.model.base import ContentModel, EntityRef, Id, Tag
from mace.model.effects import Effect
from mace.model.recipe import RecipeOutput, names_rows, or_name_items, refuse_on_key

__all__ = ["CraftFallback", "FallbackMatch", "Loss", "RoleLoss", "RoleMatch"]

#: What a fallback uses up from one role: one of each kind selected, one of the
#: first that matched, or nothing.
LossKind = Literal["all", "one", "none"]


def _bare_tag_schema(schema: dict[str, Any]) -> None:
    """Widen the JSON Schema of an optional match so it may be a bare tag.

    Parameters
    ----------
    schema : dict
        The field's schema, changed in place.
    """
    inner = dict(schema)
    schema.clear()
    schema["anyOf"] = [{"type": "string"}, inner]


class FallbackMatch(ContentModel):
    """A kind of thing a fallback looks for.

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


class RoleMatch(ContentModel):
    """What a fallback asks about the things selected in one role.

    Attributes
    ----------
    if_all : FallbackMatch or None
        Written `ifAll`. Matches when something was selected in the role and
        every thing selected there fits. A bare name is a tag.
    if_any : FallbackMatch or None
        Written `ifAny`. Matches when at least one thing selected in the role
        fits. Exactly one of `ifAll` and `ifAny`.
    """

    if_all: FallbackMatch | None = Field(
        default=None, json_schema_extra=_bare_tag_schema
    )
    if_any: FallbackMatch | None = Field(
        default=None, json_schema_extra=_bare_tag_schema
    )

    @model_validator(mode="before")
    @classmethod
    def _bare(cls, value: Any) -> Any:
        """A bare name stands for `ifAll` of that tag; `ifAll: food` likewise."""
        if isinstance(value, str):
            return {"ifAll": {"tag": value}}
        if isinstance(value, dict):
            return {
                key: (
                    {"tag": one}
                    if key in ("ifAll", "ifAny", "if_all", "if_any")
                    and isinstance(one, str)
                    else one
                )
                for key, one in value.items()
            }
        return value

    @model_validator(mode="after")
    def _one_of_all_and_any(self) -> RoleMatch:
        """A role is asked about as a whole, or about any one thing in it."""
        if (self.if_all is None) == (self.if_any is None):
            raise ValueError("a role needs exactly one of `ifAll` and `ifAny`")
        return self


class RoleLoss(ContentModel):
    """What a fallback uses up, said separately for each role.

    Attributes
    ----------
    using : {'all', 'one', 'none'}
        What it uses up of the things used.
    targets : {'all', 'one', 'none'}
        What it uses up of the things worked on.
    """

    using: LossKind = "none"
    targets: LossKind = "none"

    @model_validator(mode="before")
    @classmethod
    def _not_on(cls, value: Any) -> Any:
        """Refuse the key `on`, and say what to write."""
        return refuse_on_key(value)


#: `lose: all` for both roles, or `lose: {using: none, targets: all}` role by role.
Loss = LossKind | RoleLoss


class CraftFallback(ContentModel):
    """What a guess that matched nothing else still does.

    At least one of `using` and `targets` must be asked about; a role left out is
    not asked, so anything (or nothing) may be selected there.

    Attributes
    ----------
    id : str
        The fallback's id, unique within its pack.
    name : str or None
        A note to the author: what it catches. The player never sees it.
    using : RoleMatch or None
        What the things used must be like.
    targets : RoleMatch or None
        What the things worked on must be like.
    output : tuple of RecipeOutput
        What it makes: often nothing, sometimes junk. A bare name is an item.
    lose : {'all', 'one', 'none'} or RoleLoss
        What it uses up from the pack: one of each kind selected, one of the
        first that matched, or nothing; for both roles, or per role. A fixture
        around is never used up.
    say : str or None
        What happens. `game.rules.crafting.nothing` when absent.
    effects : tuple of Effect
        Anything else: a burned hand.
    """

    id: Id
    name: str | None = None
    using: RoleMatch | None = None
    targets: RoleMatch | None = None
    output: tuple[RecipeOutput, ...] = Field(
        default=(), json_schema_extra=or_name_items
    )
    lose: Loss = "none"
    say: str | None = None
    effects: tuple[Effect, ...] = ()

    _output_names = field_validator("output", mode="before")(names_rows("item"))

    @model_validator(mode="before")
    @classmethod
    def _not_on(cls, value: Any) -> Any:
        """Refuse the key `on`, and say what to write."""
        return refuse_on_key(value)

    @model_validator(mode="after")
    def _asks_something(self) -> CraftFallback:
        """A fallback asks about at least one role."""
        if self.using is None and self.targets is None:
            raise ValueError("a fallback needs `using`, `targets`, or both")
        return self
