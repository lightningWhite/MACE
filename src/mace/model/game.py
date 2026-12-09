"""The game manifest — what turns a pack of content into something playable.

`game.yml` is the one file a game pack has that a library pack does not. It
names the protagonist, where they wake up, how fast time moves, which pools are
structural, and what winning and losing mean.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BeforeValidator, Field, WithJsonSchema

from mace.model.base import (
    BackgroundRef,
    CalendarRef,
    ContentModel,
    EntityRef,
    Id,
    LocationRef,
    Name,
    QuestRef,
    RegionRef,
    SceneRef,
    Tag,
)
from mace.model.conditions import Conditions
from mace.model.text import Say

__all__ = [
    "CombatMode",
    "CraftingHelp",
    "CraftingRules",
    "ExposureRules",
    "Game",
    "GameRules",
    "Hazard",
    "PlayerSetup",
    "WorldSetup",
]

CombatMode = Literal["reflex", "tactical", "auto"]
EconomyMode = Literal["simple", "market"]
CraftingHelp = Literal["strict", "guided", "open"]


class CraftingRules(ContentModel):
    """How crafting behaves in a game that has it (docs/15-crafting.md).

    Attributes
    ----------
    help : {'strict', 'guided', 'open'}
        How much the game helps a player who is stuck. The game sets the
        default and the player may change it.
    think_minutes : int
        How long sitting and thinking takes, in minutes. 0 for a gentler game.
    try_minutes : int
        How long a failed attempt takes, in minutes: a guess that works out to
        a near miss, a fallback, warmth or nothing, or a recipe that did not
        come off. A success costs its recipe's `minutes`.
    nothing : str
        What is said when an attempt matches nothing and nothing was written
        for it. The one place the generic "nothing comes of it" is authored.
    """

    help: CraftingHelp = "guided"
    think_minutes: int = Field(default=10, ge=0)
    try_minutes: int = Field(default=10, ge=0)
    nothing: str = "Nothing comes of it."


class Hazard(ContentModel):
    """One weather tag that exposure counts (`rules.exposure.hazards`).

    Attributes
    ----------
    say : str or None
        The reason shown when this hazard costs hitpoints. None shows the
        weather's own name, else "the cold".
    when : tuple of Condition
        When the hazard counts at all: the sun only burns in daylight. All must
        hold.
    weight : float
        How hard it bites compared with the others, above 0 and at most 10.
    """

    say: str | None = None
    when: Conditions = ()
    weight: float = Field(default=1.0, gt=0, le=10, allow_inf_nan=False)


def _default_hazards() -> dict[str, Hazard]:
    """The hazards a game gets when it does not list any.

    Returns
    -------
    dict
        `cold`, `wet` and `severe`, weight 1, in that order.
    """
    return {tag: Hazard() for tag in ("cold", "wet", "severe")}


class ExposureRules(ContentModel):
    """How the exposure survival system decides what hurts (docs/15 § Protection).

    Attributes
    ----------
    hazards : dict of str to Hazard
        The weather tags exposure counts. Listing any replaces the defaults
        (`cold`, `wet`, `severe`) entirely. Order breaks ties when naming the
        main cause of damage.
    """

    hazards: dict[Tag, Hazard] = Field(default_factory=_default_hazards)


def _crafting_switch(value: Any) -> Any:
    """Accept `true` and `false` where the crafting rules are expected.

    Parameters
    ----------
    value : object
        The raw YAML value.

    Returns
    -------
    object
        `CraftingRules()` for `true`, None for `false`, anything else as it
        came, for the model to validate.
    """
    if value is True:
        return CraftingRules()
    if value is False:
        return None
    return value


#: `game.rules.crafting`: absent or `false` is off, `true` is on with the
#: defaults, and a mapping is on with those settings.
CraftingSwitch = Annotated[
    CraftingRules | None,
    BeforeValidator(_crafting_switch),
    WithJsonSchema(
        {
            "description": (
                "Turns crafting on. `true` is on with the defaults, a mapping "
                "is on with those settings, absent or `false` is off."
            ),
            "anyOf": [{"type": "boolean"}, {"$ref": "#/$defs/CraftingRules"}],
        }
    ),
]


class PlayerSetup(ContentModel):
    """Who the player is and where they start.

    Attributes
    ----------
    entity : str
        An entity with `playable: true`.
    start_location : str
        Where the game opens.
    creation_points : int
        Points the player may spend on stats marked `customizable`.
    backgrounds : tuple of str
        Optional starting variants offered at character creation.
    """

    entity: EntityRef
    start_location: LocationRef
    creation_points: int = Field(default=0, ge=0)
    backgrounds: tuple[BackgroundRef, ...] = ()


class WorldSetup(ContentModel):
    """How time and place are configured at the start of a playthrough.

    Attributes
    ----------
    minutes_per_tick : int
        How much world time one tick represents. Sets the pace of everything:
        travel, weather, hunger, the seven days you have left.
    calendar : str or None
        The calendar governing days, seasons, and day parts.
    start_tick : int
        The tick the game opens on — dawn of day one, or mid-morning.
    start_season : str or None
        Which season the game opens in.
    start_region : str or None
        Which region seeds the weather model.
    """

    minutes_per_tick: int = Field(default=30, gt=0)
    calendar: CalendarRef | None = None
    start_tick: int = Field(default=0, ge=0)
    start_season: Id | None = None
    start_region: RegionRef | None = None


class GameRules(ContentModel):
    """The structural choices a game makes about its own simulation.

    Attributes
    ----------
    vital_pool : str
        The pool whose exhaustion means death.
    effort_pool : str
        The pool combat actions are paid from.
    combat_mode : {'reflex', 'tactical', 'auto'}
        The default combat presentation. The player may override it.
    death_is_permanent : bool
        Whether death ends the playthrough or returns to a scene.
    survival : tuple of str
        Which survival systems are on: `exposure`, `rest`, `hunger`, `thirst`.
        Exposure and rest are on by default because they are what give the
        weather model teeth; hunger and thirst are not, because not every
        world wants to be about rations. `[]` disables them all.
    economy : {'simple', 'market'}
        `simple` prices from each item's `value`; `market` runs the full
        supply-and-demand model.
    on_defeat : str or None
        A scene played after any lost fight that has no `onLose` of its own,
        including a road encounter's `combat:`. The game is still lost when a
        lose condition holds — usually the vital pool at zero — so this scene
        has to restore it (`setStat`/`adjustStat` on the vital pool, or
        `rest`) for a beaten player to carry on; `mace validate` warns when it
        does not. Without it a lost fight leaves the player at zero.
    currency : str or None
        The item trade is settled in. A `market` economy needs one, because a
        price the engine works out has to be paid in something the player can
        carry; a `simple` economy prices in whatever its scenes say it does
        and never asks. Genre-neutral: gold here, ration chits somewhere else.
    crafting : CraftingRules or None
        Whether the game has a Workbench. Absent or `false` is off — so no
        existing game grows one it does not need, even one that requires a
        library shipping recipes. `true` is on with the defaults; a mapping
        is on with those settings (docs/15-crafting.md § Engine shape).
    exposure : ExposureRules
        Which weather tags exposure counts, and how much each weighs
        (docs/15-crafting.md § Protection).
    rest_prompt : str or None
        The words of the menu option that rests until morning, offered at dusk
        and at night out of a fight (ADR-0023). Absent means the game does not
        offer it: existing games' menus stay as they were, and a game that
        wants the night passed for it writes the prompt ("Rest until
        morning").
    """

    vital_pool: Name = "hitpoints"
    effort_pool: Name = "stamina"
    combat_mode: CombatMode = "tactical"
    death_is_permanent: bool = False
    survival: tuple[Id, ...] = ("exposure", "rest")
    economy: EconomyMode = "simple"
    currency: EntityRef | None = None
    on_defeat: SceneRef | None = None
    crafting: CraftingSwitch = None
    exposure: ExposureRules = ExposureRules()
    rest_prompt: str | None = Field(default=None, min_length=1)


class Game(ContentModel):
    """The contents of a game pack's `game.yml`, under its `game:` key.

    Attributes
    ----------
    introduction : tuple of SayLine
        Narration shown once, first of all.
    opening_scene : str or None
        A scene played once at the start, after the introduction and the first
        look at the start location, before the first menu — for a game with
        no character creation to open on a scene. If the chosen background has
        an `openingScene` of its own, the background's is played instead.
    """

    name: str
    tagline: str | None = None
    authors: tuple[str, ...] = ()
    difficulty: Id | None = None
    estimated_minutes: int | None = Field(default=None, gt=0)
    introduction: Say = ()
    opening_scene: SceneRef | None = None

    player: PlayerSetup
    world: WorldSetup = WorldSetup()
    rules: GameRules = GameRules()

    quests: tuple[QuestRef, ...] = ()
    win_conditions: Conditions = ()
    lose_conditions: Conditions = ()
    on_win: SceneRef | None = None
    on_lose: SceneRef | None = None
