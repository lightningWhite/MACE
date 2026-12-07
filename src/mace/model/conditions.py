"""Conditions — the questions content asks about the world.

A condition is a one-key mapping whose key names the question and whose body
supplies the arguments::

    when:
      - {hasItem: {actor: player, item: fantasy.core:gold, qty: 10}}
      - {weather: [rain, storm]}
      - {expr: "world.day > 7"}

A list of conditions is ANDed; `all`, `any`, and `not` cover the rest. Every
tag in the vocabulary has a typed body, so a misspelled field is a load-time
error rather than a condition that quietly never fires. See
docs/04-schema-reference.md and ADR-0003.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BeforeValidator, Field, WithJsonSchema, model_validator

from mace.model.base import (
    ContentModel,
    EntityRef,
    ExpressionField,
    Flag,
    GoodRef,
    Id,
    LocationRef,
    MarketRef,
    Name,
    QuestRef,
    RecipeRef,
    SceneRef,
    Tag,
    WeatherRef,
    one_or_many_schema,
    unwrap_tagged,
)

__all__ = [
    "Condition",
    "ConditionPayload",
    "ConditionTag",
    "Conditions",
]

ConditionTag = Literal[
    "all",
    "any",
    "atLocation",
    "chance",
    "dayPart",
    "expr",
    "flag",
    "hasItem",
    "holding",
    "knowsRecipe",
    "nearby",
    "not",
    "priceOf",
    "questComplete",
    "questFailed",
    "questStage",
    "scenePlayed",
    "season",
    "statAtLeast",
    "statAtMost",
    "weather",
    "weatherTag",
]


class ConditionPayload(ContentModel):
    """Base class for the typed body of a condition."""


class HasItem(ConditionPayload):
    """The actor carries at least `qty` of an item."""

    actor: EntityRef = "player"
    item: EntityRef
    qty: int = Field(default=1, ge=1)


class Holding(ConditionPayload):
    """The player carries an item, by tag or by name.

    Like `hasItem`, but able to ask for "a blade" without naming which. Worn
    and wielded gear counts as held.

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
    def _one_of_tag_and_item(self) -> Holding:
        """Ask for a tag or an item, not both and not neither."""
        if (self.tag is None) == (self.item is None):
            raise ValueError("`holding` needs exactly one of `tag` and `item`")
        return self


class Nearby(ConditionPayload):
    """Something is at the player's location, by tag or by name.

    What a verb's `needs` asks to know a fire is near, and what a recipe's
    `when` asks to know there is a roof overhead.

    Attributes
    ----------
    tag : str or None
        Anything here carrying this tag.
    entity : str or None
        One particular entity. Exactly one of `tag` and `entity`.
    """

    tag: Tag | None = None
    entity: EntityRef | None = None

    @model_validator(mode="after")
    def _one_of_tag_and_entity(self) -> Nearby:
        """Ask for a tag or an entity, not both and not neither."""
        if (self.tag is None) == (self.entity is None):
            raise ValueError("`nearby` needs exactly one of `tag` and `entity`")
        return self


class AtLocation(ConditionPayload):
    """The actor is at a location."""

    actor: EntityRef = "player"
    location: LocationRef


class FlagIs(ConditionPayload):
    """An entity's boolean flag has a given value."""

    entity: EntityRef
    flag: Flag
    is_: bool = Field(default=True, alias="is")


class StatCompare(ConditionPayload):
    """An actor's effective stat is at or beyond a threshold."""

    actor: EntityRef = "player"
    stat: Name
    value: float


class QuestAtStage(ConditionPayload):
    """A quest is currently at a given stage."""

    quest: QuestRef
    stage: Id


class KnowsRecipe(ConditionPayload):
    """The player knows a recipe: they discovered it, or were taught it."""

    shorthand_field: ClassVar[str] = "recipe"

    recipe: RecipeRef


class ScenePlayed(ConditionPayload):
    """A scene has played at some point in this playthrough.

    True from the moment the scene is entered, for the rest of the game — so
    a scene need not set a flag just to be remembered. A scene whose own
    `when` failed (and played its `else`) has not played.
    """

    shorthand_field: ClassVar[str] = "scene"

    scene: SceneRef


class QuestOutcome(ConditionPayload):
    """A quest has completed, or failed."""

    shorthand_field: ClassVar[str] = "quest"

    quest: QuestRef


class Chance(ConditionPayload):
    """A weighted coin flip on the surrounding content's RNG stream."""

    shorthand_field: ClassVar[str] = "probability"

    probability: float = Field(ge=0.0, le=1.0)


class ExprCondition(ConditionPayload):
    """An author expression, parsed at load time."""

    shorthand_field: ClassVar[str] = "expression"

    expression: ExpressionField

    def authored(self) -> Any:
        # The one shorthand the base class cannot render: an expression's bare
        # form is its source text, not the `{expr: ...}` wrapper a bare
        # `Expression` renders to everywhere else.
        return self.expression.source


class WeatherIs(ConditionPayload):
    """The current weather is one of these conditions."""

    shorthand_field: ClassVar[str] = "conditions"

    conditions: tuple[WeatherRef, ...] = Field(min_length=1)


class WeatherTagIs(ConditionPayload):
    """The current weather carries one of these tags — `wet`, `cold`, `dark`."""

    shorthand_field: ClassVar[str] = "tags"

    tags: tuple[Tag, ...] = Field(min_length=1)


class SeasonIs(ConditionPayload):
    """The calendar is in one of these seasons."""

    shorthand_field: ClassVar[str] = "seasons"

    seasons: tuple[Id, ...] = Field(min_length=1)


class DayPartIs(ConditionPayload):
    """The world clock is in one of these parts of the day."""

    shorthand_field: ClassVar[str] = "parts"

    parts: tuple[Id, ...] = Field(min_length=1)


class PriceIs(ConditionPayload):
    """A market is charging more, or less, than a good is ordinarily worth.

    The comparison is against the item's own `baseValue`, so the number an
    author writes means the same thing in every market and in every pack:
    `above: 1.5` is half again the going rate. Prices are bounded to a quarter
    of base and four times it, so nothing outside that range is worth asking
    about.

    Attributes
    ----------
    good : str
        Which good.
    market : str or None
        Which market. None is the market where the player is standing, which
        is what a merchant talking about its own prices means.
    above, below : float or None
        Multiples of `baseValue`. Both may be given, for a band.
    """

    good: GoodRef
    market: MarketRef | None = None
    above: float | None = Field(default=None, gt=0.0)
    below: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _asks_something(self) -> PriceIs:
        """A price condition with no bound is true everywhere."""
        if self.above is None and self.below is None:
            raise ValueError("a price condition needs `above`, `below`, or both")
        return self


class ConditionGroup(ConditionPayload):
    """A group of conditions, for `all` and `any`."""

    shorthand_field: ClassVar[str] = "conditions"

    conditions: tuple[Condition, ...] = Field(min_length=1)


class ConditionNegation(ConditionPayload):
    """A single negated condition."""

    shorthand_field: ClassVar[str] = "condition"
    shorthand_wraps_mapping: ClassVar[bool] = True

    condition: Condition


#: The typed body each condition tag expects.
CONDITION_PAYLOADS: dict[ConditionTag, type[ConditionPayload]] = {
    "all": ConditionGroup,
    "any": ConditionGroup,
    "atLocation": AtLocation,
    "chance": Chance,
    "dayPart": DayPartIs,
    "expr": ExprCondition,
    "flag": FlagIs,
    "hasItem": HasItem,
    "holding": Holding,
    "knowsRecipe": KnowsRecipe,
    "nearby": Nearby,
    "not": ConditionNegation,
    "priceOf": PriceIs,
    "questComplete": QuestOutcome,
    "questFailed": QuestOutcome,
    "questStage": QuestAtStage,
    "scenePlayed": ScenePlayed,
    "season": SeasonIs,
    "statAtLeast": StatCompare,
    "statAtMost": StatCompare,
    "weather": WeatherIs,
    "weatherTag": WeatherTagIs,
}


class Condition(ContentModel):
    """One authored condition: a tag naming the question, and its typed body.

    Attributes
    ----------
    tag : ConditionTag
        Which question is being asked.
    payload : ConditionPayload
        The arguments, validated against the body type registered for `tag`.
    """

    tag: ConditionTag
    payload: ConditionPayload

    @model_validator(mode="before")
    @classmethod
    def _unwrap(cls, value: Any) -> Any:
        """Turn the authored `{tag: body}` mapping into tag and payload."""
        tag, body = unwrap_tagged(
            value, kind="condition", vocabulary=tuple(CONDITION_PAYLOADS)
        )
        payload = CONDITION_PAYLOADS[tag]  # type: ignore[index]
        return {"tag": tag, "payload": payload.model_validate(body)}

    def authored(self) -> Any:
        return {self.tag: self.payload.authored()}


def _as_condition_list(value: Any) -> Any:
    """Accept a single condition where a list of conditions is expected.

    A description line's `when` takes one condition and a scene's `when` takes
    several; authors should not have to remember which. A lone condition
    becomes a one-element list, and a list is ANDed as usual.

    Parameters
    ----------
    value : object
        The raw YAML value.

    Returns
    -------
    object
        A sequence of conditions.
    """
    if isinstance(value, Mapping) or isinstance(value, Condition):
        return [value]
    return value


#: A list of conditions, ANDed. Accepts a single condition as shorthand.
Conditions = Annotated[
    tuple[Condition, ...],
    BeforeValidator(_as_condition_list),
    WithJsonSchema(one_or_many_schema("Condition")),
]

ConditionGroup.model_rebuild()
ConditionNegation.model_rebuild()
