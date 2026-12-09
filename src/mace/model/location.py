"""Locations — the places a player can be.

A location is a place, not a node in a graph: the graph lives in `exits` and in
the routes those exits name. Waypoints on a route are ordinary locations too,
which is why the same model covers a village and the middle of a bridge.
"""

from __future__ import annotations

from mace.model.base import (
    ContentModel,
    EncounterRef,
    EntityRef,
    Flag,
    Id,
    LocationRef,
    Protection,
    Ref,
    RegionRef,
    RouteRef,
    SceneRef,
    WeatherRef,
)
from mace.model.conditions import Conditions
from mace.model.text import Description

__all__ = [
    "ClimateOverride",
    "Exit",
    "Location",
    "MapPosition",
]


class ClimateOverride(ContentModel):
    """A hard weather override for one place.

    It is always winter on the Dark Mountain, whatever the season is doing in
    the lowlands. This bypasses the climate model rather than biasing it.

    Attributes
    ----------
    condition : str or None
        The weather condition that always holds here.
    day_part : str or None
        A day part that always holds here — for caves and deep forest.
    locked : bool
        Whether the override resists weather fronts moving through.
    """

    condition: WeatherRef | None = None
    day_part: Id | None = None
    locked: bool = False


class MapPosition(ContentModel):
    """Where a location sits on the map view.

    Attributes
    ----------
    x, y : float
        Map coordinates. Optional overall — the layout engine can infer them.
    """

    x: float
    y: float


class Exit(ContentModel):
    """A way out of a location.

    Attributes
    ----------
    to : str
        The destination location.
    route : str or None
        The route taken. Omitted, the loader synthesizes a one-tick route.
    label : str or None
        Overrides the default "Travel to X".
    when : tuple of Condition or None
        Conditions gating the exit — a locked gate, a quest requirement.
    hidden_until : tuple of Condition or None
        Conditions revealing a secret passage.
    """

    to: LocationRef
    route: RouteRef | None = None
    label: str | None = None
    when: Conditions | None = None
    hidden_until: Conditions | None = None


class Location(ContentModel):
    """A place in the world."""

    id: Id
    extends: LocationRef | None = None
    name: str
    type: Id | None = None
    description: Description | None = None

    region: RegionRef | None = None
    biome: Ref | None = None
    climate: ClimateOverride | None = None
    indoors: bool = False
    #: Partial shelter anywhere in the place: the share of each exposure hazard
    #: kept off. `indoors` stays, and means full shelter from everything.
    shelter: Protection = {}

    visible: bool = True
    discovered: bool | None = None

    entities: tuple[EntityRef, ...] = ()
    scenes: tuple[SceneRef, ...] = ()
    on_arrive: SceneRef | None = None

    encounters: EncounterRef | None = None
    safe: bool = False

    exits: tuple[Exit, ...] = ()
    map_position: MapPosition | None = None
    flags: tuple[Flag, ...] = ()

    #: Another location this one is inside of — a castle's dungeon naming the
    #: castle. Never gets its own pin on the world map; belongs on its named
    #: hub's small map instead. `map_position` still applies, but as a
    #: position within that small map rather than on the world one. Exits,
    #: scenes, and entities are unaffected — this only changes where a place
    #: is drawn.
    submap_of: LocationRef | None = None

    @property
    def starts_discovered(self) -> bool:
        """Whether the player begins the game knowing this place exists.

        Returns
        -------
        bool
            `discovered` when the author set it, otherwise `visible`.
        """
        return self.visible if self.discovered is None else self.discovered
