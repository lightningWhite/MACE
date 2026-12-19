"""Effects — the changes content makes to the world.

An effect is a one-key mapping, like a condition, but where a condition asks a
question an effect answers with a change::

    effects:
      - {adjustStat: {actor: player, stat: hitpoints, delta: -8, reason: "the club"}}
      - {giveItem: {actor: player, item: fantasy.core:gold, qty: 1}}
      - {startCombat: {against: [gorm], canFlee: true}}

Effects replace the v0 magic-string modifiers and the `_attack_` sentinel: every
change a scene can make is a named, typed, validatable thing. Growing this
vocabulary is a deliberate, reviewable act (ADR-0003).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, ClassVar, Literal

from pydantic import BeforeValidator, Field, WithJsonSchema, model_validator

from mace.model.base import (
    AuthoredValue,
    ContentModel,
    EntityRef,
    Flag,
    FrontRef,
    GoodRef,
    Id,
    LocationRef,
    MarketRef,
    Name,
    QuestRef,
    RecipeRef,
    Ref,
    RegionRef,
    RouteRef,
    SceneRef,
    SlotName,
    Tag,
    VerbRef,
    unwrap_tagged,
)
from mace.model.conditions import Condition
from mace.model.text import Say

__all__ = [
    "Effect",
    "EffectPayload",
    "EffectTag",
]

EffectTag = Literal[
    "adjustNeed",
    "adjustStat",
    "advanceQuest",
    "advanceTime",
    "applyModifier",
    "attachAlly",
    "clearModifier",
    "closeRoute",
    "combatState",
    "damage",
    "dismissAlly",
    "endGame",
    "equip",
    "fireEvent",
    "giveItem",
    "learnRecipe",
    "learnVerb",
    "marketShock",
    "move",
    "openRoute",
    "place",
    "playScene",
    "raiseMax",
    "rest",
    "restart",
    "removeEntity",
    "replaceEntity",
    "reveal",
    "say",
    "setDisposition",
    "setFlag",
    "setLight",
    "setName",
    "setPressure",
    "setRouteTicks",
    "setStat",
    "setVar",
    "spawnEntity",
    "spawnFront",
    "startCombat",
    "takeItem",
    "tellNews",
    "transferContents",
    "unequip",
]


class EffectPayload(ContentModel):
    """Base class for the typed body of an effect."""


class AdjustStat(EffectPayload):
    """Move a stat or pool by a relative amount."""

    actor: EntityRef = "player"
    stat: Name
    delta: AuthoredValue
    reason: str | None = None


class AdjustNeed(EffectPayload):
    """Relieve or worsen hunger or thirst (docs/05 § Hunger and thirst).

    Negative `delta` relieves, positive worsens; the need is clamped to 0 to
    100. On a need the game has not turned on it does nothing, so a shared
    library's bread can carry it.

    Attributes
    ----------
    need : {'hunger', 'thirst'}
        Which need.
    delta : float or Expr
        How far to move it. A mouthful is about -10, a meal -35, a full supper
        or a long drink -100.
    reason : str or None
        What did it, carried on the `need.changed` event.
    """

    need: Literal["hunger", "thirst"]
    delta: AuthoredValue
    reason: str | None = None


class SetStat(EffectPayload):
    """Set a stat or pool to an absolute value."""

    actor: EntityRef = "player"
    stat: Name
    value: AuthoredValue


class RaiseMax(EffectPayload):
    """Permanently raise a stat's ceiling, on top of whatever it started at.

    Session state, not content — the troll this happened to grew; the next
    one spawned from the same definition hasn't. What "more fights," "more
    travel," or "chopping wood twenty times" all reduce to: some content
    decided a threshold was crossed and fired this. The engine doesn't know
    or care which activity earned it.
    """

    actor: EntityRef = "player"
    stat: Name
    amount: AuthoredValue


class SetDisposition(EffectPayload):
    """Change how an entity feels about the player."""

    actor: EntityRef
    to: Literal["friendly", "neutral", "hostile"]


class ApplyModifier(EffectPayload):
    """Apply a temporary stat modifier, the way a potion or a spell would.

    Exactly one clock runs it: `ticks` of world time, or `exchanges` of a
    fight. An `exchanges` modifier counts the exchange it was applied in,
    counts down once per exchange while a fight runs, and is removed when the
    fight ends whether or not it ran out. It can only be applied during a
    fight.

    Attributes
    ----------
    actor : str
        Who it lands on.
    stat : str
        The stat.
    add, mult : float or None
        A flat change, applied before the multiplier; either or both.
    ticks : int or None
        World ticks it lasts.
    exchanges : int or None
        Fight exchanges it lasts.
    stacks : bool
        When false, applying a modifier with the same `label` to the same
        stat of the same actor replaces the old one instead of adding to it —
        a move's debuff refreshes rather than compounding every cast. Needs a
        `label`, which is what identifies the thing being refreshed.
    label : str or None
        What the player sees it called.
    """

    actor: EntityRef = "player"
    stat: Name
    add: float | None = None
    mult: float | None = None
    ticks: int | None = Field(default=None, gt=0)
    exchanges: int | None = Field(default=None, gt=0)
    stacks: bool = True
    label: str | None = None

    @model_validator(mode="after")
    def _needs_a_change(self) -> ApplyModifier:
        """A modifier must change something, for a stated length of time."""
        if self.add is None and self.mult is None:
            raise ValueError("applyModifier needs `add`, `mult`, or both")
        if (self.ticks is None) == (self.exchanges is None):
            raise ValueError(
                "applyModifier needs exactly one of `ticks` (world time) or "
                "`exchanges` (a fight's length)"
            )
        if not self.stacks and not self.label:
            raise ValueError("applyModifier with `stacks: false` needs a `label`")
        return self


class ClearModifier(EffectPayload):
    """Take every modifier with a given label off an actor.

    Attributes
    ----------
    label : str
        Which modifiers, by the label they were applied with.
    actor : str
        Whose. The player by default.
    """

    actor: EntityRef = "player"
    label: str


#: The states a fight can put on a combatant. What each does is engine rule,
#: documented in docs/07-combat.md § Combat states.
CombatStateName = Literal["obscured", "warded", "hastened"]


class ApplyCombatState(EffectPayload):
    """Put a fight-scoped state on a combatant for some exchanges.

    Attributes
    ----------
    state : {'obscured', 'warded', 'hastened'}
        `obscured`: attacks against the actor have a seeded 50% chance to
        miss outright. `warded`: damage the actor takes is halved.
        `hastened`: the actor's reaction windows are half again as long.
    exchanges : int
        How many exchanges it lasts, counting the one it was applied in. It
        ends with the fight at the latest. Only valid during a fight.
    actor : str
        Who it lands on; the player by default, `opponent` for the enemy.
    """

    state: CombatStateName
    exchanges: int = Field(gt=0)
    actor: EntityRef = "player"


class ItemTransfer(EffectPayload):
    """Give an actor items, or take them away."""

    actor: EntityRef = "player"
    item: EntityRef
    qty: int = Field(default=1, ge=1)


class LearnRecipe(EffectPayload):
    """Teach the player a recipe, without their having discovered it.

    From a castaway's journal, a fisherman, a salvaged manual. Quiet when the
    player already knows it. Says nothing beyond a `recipe.learned` event; a
    scene that wants to say more says it.

    Attributes
    ----------
    recipe : str
        The recipe to teach.
    """

    shorthand_field: ClassVar[str] = "recipe"

    recipe: RecipeRef


class LearnVerb(EffectPayload):
    """Unhide a verb that started with `known: false`.

    Quiet when the player already has it. A scene that wants to say more says
    it.

    Attributes
    ----------
    verb : str
        The verb to teach.
    """

    shorthand_field: ClassVar[str] = "verb"

    verb: VerbRef


class Place(EffectPayload):
    """Set a fixture down: what a recipe's `place` output does, open to scenes.

    Not transient, unlike `spawnEntity`'s default: a fire set down stays
    where it was lit when the player walks away.

    Attributes
    ----------
    entity : str
        The fixture's definition.
    at : str or None
        Where. None is the player's location.
    made : bool
        Whether it counts as something the player made, so the place view and
        the map list it. A recipe's own `place` effect always does; elsewhere
        it is off unless this says so.
    """

    shorthand_field: ClassVar[str] = "entity"

    entity: EntityRef
    at: LocationRef | None = None
    made: bool = False


class RemoveEntity(EffectPayload):
    """Take an entity out of the world.

    Attributes
    ----------
    entity : str or None
        An instance id, or a definition: the one at the player's location if
        there is one, else the first anywhere. None means the entity this
        effect belongs to, which only an entity's own `env` response has.
    """

    shorthand_field: ClassVar[str] = "entity"

    entity: EntityRef | None = None


class ReplaceEntity(EffectPayload):
    """Swap an entity for another, in the same place.

    Attributes
    ----------
    entity : str or None
        Which, as for `removeEntity`.
    with_ : str
        The definition that takes its place, with a fresh lifespan if it has
        one. Written `with` in content.
    """

    entity: EntityRef | None = None
    with_: EntityRef = Field(alias="with")


class Equip(EffectPayload):
    """Put on or wield an item the actor holds, dressing them for the scene.

    Gives nothing: the actor must already carry the item (a `giveItem` just
    before it will do). Whatever was in the item's `equipSlot` goes back in
    the pack. Quiet — a scene that wants to say so, says so.

    Attributes
    ----------
    item : str
        The item to equip. Must have an `equipSlot`.
    actor : str
        Who. The player by default.
    """

    item: EntityRef
    actor: EntityRef = "player"


class Unequip(EffectPayload):
    """Take something off, back into the pack.

    Attributes
    ----------
    slot : str or None
        Empty this slot.
    item : str or None
        Or take this item off, wherever it is worn. Exactly one of the two.
    actor : str
        Who. The player by default.
    """

    slot: SlotName | None = None
    item: EntityRef | None = None
    actor: EntityRef = "player"

    @model_validator(mode="after")
    def _one_target(self) -> Unequip:
        """Say which slot, or which item — not both, not neither."""
        if (self.slot is None) == (self.item is None):
            raise ValueError("unequip needs exactly one of `slot` or `item`")
        return self


class TransferContents(EffectPayload):
    """Move everything in one container or actor into another."""

    source: EntityRef = Field(alias="from")
    target: EntityRef = Field(alias="to")


class MoveActor(EffectPayload):
    """Put an actor somewhere else, without travelling there."""

    actor: EntityRef = "player"
    to: LocationRef


class SetFlag(EffectPayload):
    """Set or clear a boolean flag on an entity."""

    entity: EntityRef
    flag: Flag
    value: bool = True


class SetName(EffectPayload):
    """Give an entity a new display name, for this playthrough.

    The reveal: the foundling who was "the stranger" learns they are Edran.
    Only the name the *player is shown* changes — in the character sheet, in
    fight narration, in prompts that name the entity. The content is not
    touched, and the entity's id and everything keyed on it are unchanged.

    Attributes
    ----------
    name : str
        The new name.
    actor : str
        Whose name. Defaults to the player.
    """

    name: str = Field(min_length=1)
    actor: EntityRef = "player"


class SetVar(EffectPayload):
    """Set a game variable, readable from expressions as `vars.name`."""

    name: SlotName
    value: AuthoredValue


class Reveal(EffectPayload):
    """Make a location known, so it appears on the map and in travel menus."""

    location: LocationRef


class AdvanceQuest(EffectPayload):
    """Move a quest to a given stage, or to its next one."""

    quest: QuestRef
    stage: Id | None = None


class StartCombat(EffectPayload):
    """Hand control to the combat system.

    A fight is not a scene and does not nest inside one: it takes over until
    it ends, and then plays whichever of `onWin`, `onLose`, and `onFlee`
    applies. Writing all three is how a fight has consequences rather than
    just an outcome — the bridge you can now cross, the debt you now owe, the
    twenty yards of road you gave up running.

    Attributes
    ----------
    against : tuple of str
        Who to fight. Repeat one to get several of it.
    can_flee : bool
        Whether running is allowed at all.
    surprise : bool
        Whether the fight opens already at melee distance, whatever the
        player has armed. An ambush doesn't wait for a bow to come up
        (docs/07-combat.md § Range) — without it, a fight opens at the edge
        of the player's own weapon, which assumes they saw it coming.
    on_win, on_lose, on_flee : str or None
        Scenes played after the fight. `onLose` is what a game with
        `deathIsPermanent: false` uses instead of ending; without one, losing
        leaves the vital pool empty and the game's own lose conditions decide.
    """

    against: tuple[EntityRef, ...] = Field(min_length=1)
    can_flee: bool = True
    surprise: bool = False
    on_win: SceneRef | None = None
    on_lose: SceneRef | None = None
    on_flee: SceneRef | None = None

    @model_validator(mode="before")
    @classmethod
    def _expand_single_opponent(cls, value: Any) -> Any:
        """Accept `against: troll` for the common one-opponent fight."""
        if isinstance(value, Mapping) and isinstance(value.get("against"), str):
            return {**value, "against": [value["against"]]}
        return value


class AttachAlly(EffectPayload):
    """Add an entity to the player's party, optionally until a condition holds."""

    entity: EntityRef
    until: Condition | None = None


class DismissAlly(EffectPayload):
    """Remove an entity from the player's party."""

    entity: EntityRef


def _one_to_list(value: Any) -> Any:
    """Accept a single id where a list of ids is expected.

    Parameters
    ----------
    value : object
        The raw YAML value.

    Returns
    -------
    object
        A one-element list for a bare string; anything else unchanged.
    """
    return [value] if isinstance(value, str) else value


IdList = Annotated[
    tuple[Id, ...],
    BeforeValidator(_one_to_list),
    WithJsonSchema(
        {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]}
    ),
]


class WaitUntil(ContentModel):
    """Where a wait ends: the next time the clock reaches a day part or season.

    Exactly one of the two. The wait ends on the first tick that *starts* a
    listed day part (or season): if the clock is already inside one, that is
    the next time it comes round, not now. A wait is capped at one full day
    (one full year for seasons), so a name no calendar part carries cannot
    hang the clock.

    Attributes
    ----------
    day_part : tuple of str or None
        Day part ids, as `dayPart` conditions name them. One id may be written
        bare: `dayPart: night`.
    season : tuple of str or None
        Season ids.
    """

    day_part: IdList | None = Field(default=None, min_length=1)
    season: IdList | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _one_target(self) -> WaitUntil:
        """A wait ends at a day part or a season, not both and not neither."""
        if (self.day_part is None) == (self.season is None):
            raise ValueError("`until` needs exactly one of `dayPart` or `season`")
        return self


class AdvanceTime(EffectPayload):
    """Push the world clock forward — resting, waiting, a long conversation.

    Attributes
    ----------
    ticks : int or None
        A fixed number of ticks.
    until : WaitUntil or None
        Or wait until a day part or season begins:
        `until: {dayPart: [night]}`. Exactly one of `ticks` and `until`.
    hold_needs : bool
        A montage: for this skip the hero is assumed fed and watered, so
        hunger and thirst neither rise nor harm (docs/05). Everything else
        per tick — weather, exposure, events, quests — runs as ever.
    """

    ticks: int | None = Field(default=None, gt=0)
    until: WaitUntil | None = None
    hold_needs: bool = False

    @model_validator(mode="after")
    def _one_length(self) -> AdvanceTime:
        """Time passes for a number of ticks or until something, not both."""
        if (self.ticks is None) == (self.until is None):
            raise ValueError("`advanceTime` needs exactly one of `ticks` or `until`")
        return self


class Rest(EffectPayload):
    """Sit out the weather: clear exposure, refill pools, and lose the hours.

    The cost of rest is time, and time is not free — it runs down quest
    deadlines, moves weather fronts, and lets event pressure keep rising. That
    is what makes "shelter here until it passes, or push on cold" a real
    decision rather than a button.

    Attributes
    ----------
    ticks : int
        How long it takes. The clock advances by this, one tick at a time, so
        the world happens around the sleeper.
    pools : tuple of str
        Which pools to refill. Empty refills every pool the actor has a
        maximum for, which is what an author usually means.
    fraction : float
        How much of each pool's range a full rest restores.
    """

    ticks: int = Field(default=8, gt=0)
    pools: tuple[Name, ...] = ()
    fraction: float = Field(default=1.0, ge=0.0, le=1.0)


class SpawnEntity(EffectPayload):
    """Put somebody, or something, into the world.

    What an encounter needs to introduce a person rather than a fight. A
    caravan on the road, a beggar at the gate, a body in the ditch: all of
    them are entities that were not there a moment ago, and until now the only
    thing that could make one appear was `startCombat`.

    Attributes
    ----------
    entity : str
        Which definition to make one of.
    at : str or None
        Where. None is wherever the player is, which is what an encounter
        means.
    transient : bool
        Whether it goes when the player does. True by default, because
        something met on the road is met on the road — a caravan that waited
        at that waypoint for the rest of the game would stop being a caravan,
        and a road that accumulated one per journey would be a crowd.
    """

    shorthand_field: ClassVar[str] = "entity"

    entity: EntityRef
    at: LocationRef | None = None
    transient: bool = True


class MarketShock(EffectPayload):
    """Move what a whole class of goods costs, somewhere, for a while.

    The other half of what makes an event worth simulating. A closed pass
    stops trade; an eruption or a siege does not stop it, it changes what
    people will pay — and the two together are what turn a world event into
    something a trader feels three towns away.

    Where it lands is narrowed by `region` or `market`, and what it lands on
    by `category` or `good`. Naming none of them is a shock to everything,
    everywhere, which is a plague.

    Attributes
    ----------
    region : str or None
        Only markets in this region. None is everywhere.
    market : str or None
        Only this market. Narrower than `region`, and both may be given.
    category : str or None
        Only goods with this `category` — `food`, `metal`.
    good : str or None
        Only this good.
    mult : float
        What it does to the price at its peak. Above 1 is a shortage, below 1
        a glut — an eruption is 2.5, a good harvest is 0.7.
    decay_ticks : int
        How long it takes to fade back to nothing, straight-line. Shocks
        recover, because a world that never recovers is a world where the
        player's only information is how long ago something happened.
    reason : str or None
        What to call it, for a debug overlay and a merchant's remark.
    """

    region: RegionRef | None = None
    market: MarketRef | None = None
    category: Tag | None = None
    good: GoodRef | None = None
    mult: float = Field(gt=0.0)
    decay_ticks: int = Field(gt=0)
    reason: str | None = None


class CloseRoute(EffectPayload):
    """Shut a road, for a while or for good.

    The aftermath of an event is the thing that separates it from a weather
    condition: a landslide that closes a route for the rest of the game leaves
    the world permanently different, which is what an event is for.

    Attributes
    ----------
    route : str
        The road.
    permanent : bool
        Whether it stays shut. A temporary closure is lifted by `openRoute`,
        or by the event's own aftermath.
    reason : str or None
        What to tell a player who tries it.
    """

    shorthand_field: ClassVar[str] = "route"

    route: RouteRef
    permanent: bool = False
    reason: str | None = None


class OpenRoute(EffectPayload):
    """Reopen a road something closed."""

    shorthand_field: ClassVar[str] = "route"

    route: RouteRef


class SetRouteTicks(EffectPayload):
    """Change how long a road takes, for the rest of the game.

    Twelve lines of content and a detour that is genuinely longer now. This is
    how a world gets a memory.

    Attributes
    ----------
    route : str
        The road.
    ticks : int
        Its new length.
    """

    route: RouteRef
    ticks: int = Field(gt=0)


class SpawnFront(EffectPayload):
    """Put a weather system on the map, without waiting for one to form.

    An eruption's ash cloud is a front: it has an origin, a direction, and a
    life, and everything downwind of it gets the weather it brings.

    Attributes
    ----------
    front : str
        The kind of front.
    at : str
        The region it forms over.
    heading : tuple of str
        The regions it crosses. Empty walks the neighbour graph as usual.
    intensity : float or None
        Overrides the kind's own band.
    lifespan_ticks : int or None
        Overrides the kind's own lifespan.
    """

    front: FrontRef
    at: RegionRef
    heading: tuple[RegionRef, ...] = ()
    intensity: float | None = Field(default=None, ge=0.0, le=1.0)
    lifespan_ticks: int | None = Field(default=None, gt=0)


class DealDamage(EffectPayload):
    """Hurt whoever is in the way.

    Named `DealDamage` rather than `Damage` because a weapon's damage range is
    already `Damage`, and the generated JSON Schema keys its definitions by
    class name — two of them would collide and one would silently vanish.

    Attributes
    ----------
    actor : str or None
        One entity. Omitted with `in_region` set, everyone there.
    in_region : str or None
        A region. The player is hurt if they are in it.
    amount : float
        How much comes off the vital pool.
    reason : str or None
        What did it.
    """

    actor: EntityRef | None = None
    in_region: RegionRef | None = None
    amount: float = Field(gt=0.0)
    reason: str | None = None


class SetLight(EffectPayload):
    """Override how much light the sky gives, until something clears it."""

    shorthand_field: ClassVar[str] = "light"

    light: float | None = Field(default=None, ge=0.0, le=1.0)


class FireEvent(EffectPayload):
    """Make a world event happen now, whatever its own clock was doing.

    The third kind of event: one the story causes. A quest that wakes the
    mountain is this effect, and nothing else about the event changes.
    """

    shorthand_field: ClassVar[str] = "event"

    event: Ref


class SetPressure(EffectPayload):
    """Nudge a pressure event toward its threshold, or back from it.

    An act-two beat that puts the volcano on the brink and lets the simulation
    deliver act three.

    Attributes
    ----------
    event : str
        The pressure event.
    value : float
        Its new accumulator, as a share of the threshold.
    """

    event: Ref
    value: float = Field(ge=0.0, le=1.0)


class TellNews(EffectPayload):
    """Pass on something that happened somewhere the player was not.

    Events fire whether or not anyone is watching, and a world where things
    only happen in your presence is not a world. News waits in a queue and
    arrives through ordinary channels — a traveller on the road, a rider, a
    refugee, an innkeeper — which is what this effect is for.

    Attributes
    ----------
    count : int
        How many items to pass on at once.
    max_days_old : int or None
        Ignore anything older. A rumour that has been going round for a month
        is not news any more.
    """

    shorthand_field: ClassVar[str] = "count"

    count: int = Field(default=1, ge=1)
    max_days_old: int | None = Field(default=None, ge=0)


class PlayScene(EffectPayload):
    """Run another scene."""

    shorthand_field: ClassVar[str] = "scene"

    scene: SceneRef


class SayEffect(EffectPayload):
    """Speak a line, without a scene of its own.

    Attributes
    ----------
    lines : Say
        The line or lines spoken. Reuses `Scene.say`'s shape, so a line may
        carry its own `when` and `pause`.
    """

    shorthand_field: ClassVar[str] = "lines"
    shorthand_wraps_mapping: ClassVar[bool] = True

    lines: Say


class NoArguments(EffectPayload):
    """An effect that takes nothing: `{restart: {}}`, `{endGame: {}}`."""

    @model_validator(mode="before")
    @classmethod
    def _accept_empty(cls, value: Any) -> Any:
        """Accept `{}`, `null`, and an omitted body alike."""
        return value if isinstance(value, Mapping) else {}


#: The typed body each effect tag expects.
EFFECT_PAYLOADS: dict[EffectTag, type[EffectPayload]] = {
    "adjustNeed": AdjustNeed,
    "adjustStat": AdjustStat,
    "advanceQuest": AdvanceQuest,
    "advanceTime": AdvanceTime,
    "applyModifier": ApplyModifier,
    "attachAlly": AttachAlly,
    "clearModifier": ClearModifier,
    "closeRoute": CloseRoute,
    "combatState": ApplyCombatState,
    "damage": DealDamage,
    "dismissAlly": DismissAlly,
    "endGame": NoArguments,
    "equip": Equip,
    "fireEvent": FireEvent,
    "giveItem": ItemTransfer,
    "learnRecipe": LearnRecipe,
    "learnVerb": LearnVerb,
    "marketShock": MarketShock,
    "move": MoveActor,
    "openRoute": OpenRoute,
    "place": Place,
    "playScene": PlayScene,
    "raiseMax": RaiseMax,
    "rest": Rest,
    "restart": NoArguments,
    "removeEntity": RemoveEntity,
    "replaceEntity": ReplaceEntity,
    "reveal": Reveal,
    "say": SayEffect,
    "setDisposition": SetDisposition,
    "setFlag": SetFlag,
    "setLight": SetLight,
    "setName": SetName,
    "setPressure": SetPressure,
    "setRouteTicks": SetRouteTicks,
    "setStat": SetStat,
    "setVar": SetVar,
    "spawnEntity": SpawnEntity,
    "spawnFront": SpawnFront,
    "startCombat": StartCombat,
    "takeItem": ItemTransfer,
    "tellNews": TellNews,
    "transferContents": TransferContents,
    "unequip": Unequip,
}


class Effect(ContentModel):
    """One authored effect: a tag naming the change, and its typed body.

    Attributes
    ----------
    tag : EffectTag
        Which change is being made.
    payload : EffectPayload
        The arguments, validated against the body type registered for `tag`.
    """

    tag: EffectTag
    payload: EffectPayload

    @model_validator(mode="before")
    @classmethod
    def _unwrap(cls, value: Any) -> Any:
        """Turn the authored `{tag: body}` mapping into tag and payload."""
        tag, body = unwrap_tagged(
            value, kind="effect", vocabulary=tuple(EFFECT_PAYLOADS)
        )
        payload = EFFECT_PAYLOADS[tag]  # type: ignore[index]
        return {"tag": tag, "payload": payload.model_validate(body)}

    def authored(self) -> Any:
        return {self.tag: self.payload.authored()}
