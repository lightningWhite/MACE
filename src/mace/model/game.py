"""The game manifest — what turns a pack of content into something playable.

`game.yml` is the one file a game pack has that a library pack does not. It
names the protagonist, where they wake up, how fast time moves, which pools are
structural, and what winning and losing mean.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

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
)
from mace.model.conditions import Conditions
from mace.model.text import Say

__all__ = [
    "CombatMode",
    "Game",
    "GameRules",
    "PlayerSetup",
    "WorldSetup",
]

CombatMode = Literal["reflex", "tactical", "auto"]
EconomyMode = Literal["simple", "market"]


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
    """

    vital_pool: Name = "hitpoints"
    effort_pool: Name = "stamina"
    combat_mode: CombatMode = "tactical"
    death_is_permanent: bool = False
    survival: tuple[Id, ...] = ("exposure", "rest")
    economy: EconomyMode = "simple"
    currency: EntityRef | None = None
    on_defeat: SceneRef | None = None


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
