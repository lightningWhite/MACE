"""Routes — the road between two places, and the time it costs.

The single most important upgrade over the v0 `links` list: a route has a
length in ticks, a terrain, waypoints you pass through, and its own encounter
table. Travel is resolved leg by leg, so a journey that starts at dusk finishes
in the dark, and that matters.
"""

from __future__ import annotations

from pydantic import Field

from mace.model.base import (
    ContentModel,
    EncounterRef,
    Id,
    LocationRef,
    TerrainRef,
)
from mace.model.conditions import Conditions
from mace.model.text import Description

__all__ = [
    "Route",
    "Waypoint",
]


class Waypoint(ContentModel):
    """A place passed through on the way to somewhere else.

    Attributes
    ----------
    location : str
        A real location definition — waypoints are locations.
    at_tick : int or None
        How far into the journey it is reached. Defaults to even spacing.
    stop_if : tuple of Condition or None
        Conditions that force a stop here, such as a bridge with a troll on it.
    encounters : str or None
        A waypoint-specific table, rolled in addition to the route's.
    barred_text : str or None
        Said when `stop_if` stops the journey here: what is in the way, in
        the author's words ("A troll squats in the middle of the span, and he
        is not moving."). Without it the engine names whoever is standing
        here, or says only that the way is barred.
    """

    location: LocationRef
    at_tick: int | None = Field(default=None, ge=0)
    stop_if: Conditions | None = None
    encounters: EncounterRef | None = None
    barred_text: str | None = None


class Route(ContentModel):
    """A connection between two locations, with a length."""

    id: Id
    name: str | None = None
    origin: LocationRef = Field(alias="from")
    destination: LocationRef = Field(alias="to")
    bidirectional: bool = True
    ticks: int = Field(gt=0)

    terrain: TerrainRef | None = None
    waypoints: tuple[Waypoint, ...] = ()
    encounters: EncounterRef | None = None

    description: Description | None = None
    leg_descriptions: Description | None = None

    when: Conditions | None = None
    danger_level: int | None = Field(default=None, ge=0, le=10)

    #: How much trade this road carries against an ordinary road's one. A
    #: highway between two cities is a 2; a goat path somebody's cousin walks
    #: with a sack is a 0.2. Zero is a road nothing is carried along at all,
    #: which is a different thing from a road that is shut — this one was
    #: never a trade route.
    trade_capacity: float = Field(default=1.0, ge=0.0)
