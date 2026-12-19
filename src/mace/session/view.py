"""The view-model: everything a front-end may look at that no event carries.

Events are things that *happened*. They are the whole story of a playthrough
and they are useless for drawing a panel, because a panel is a standing fact:
the pack in your hands, the quests in your journal, the map of what you know.
A client that rebuilt those by accumulating events would be keeping a second
copy of the world, and the first thing a second copy does is disagree with the
first.

So this is the other half of architecture boundary 4. A front-end renders the
event stream, and reads a projection for the things that stand. Like the debug
overlay it is a *projection*: it reads content and state, returns a
description, and changes nothing. Nothing is emitted because somebody is
looking, and a playthrough with a map open replays byte-identically to one
without it.

Two things it deliberately does not do. It never advances the weather —
reading never draws (`mace.engine.world.observe`), so a region the player has
not been near shows the sky it had when they last looked at it, which is also
the only honest thing to draw on a fogged map. And it never mentions a place
the player has not heard of: fog of war is a fact about the projection, not a
CSS class the client is trusted to apply.

See docs/10-clients-and-interface.md § The player interface.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

from mace.content import ContentError, Library
from mace.content.ids import split
from mace.engine import craft
from mace.engine.conditions import all_hold
from mace.engine.context import RuleContext
from mace.engine.economy.trade import Stall, look
from mace.engine.environment import (
    exposure_band,
    exposure_relief,
    exposure_status,
    exposure_trend,
    present_hazards,
)
from mace.engine.needs import NEEDS, band_of, rule_for
from mace.engine.protection import protection
from mace.engine.state import EntityState, GameState, Outcome, QuestStatus
from mace.engine.stats import effective, pool_bounds
from mace.engine.step import context_for, equippable, is_weapon, worn
from mace.engine.world import climate_of, observe
from mace.model import Entity, Location, MapFeature, Quest, Route
from mace.model.effects import AdjustNeed
from mace.model.entity import use_verb

__all__ = [
    "Atlas",
    "BenchThing",
    "Card",
    "CardPart",
    "Carried",
    "Entry",
    "Feature",
    "Gauge",
    "HazardNow",
    "Place",
    "Road",
    "Sheet",
    "Shelter",
    "Stall",
    "Underway",
    "View",
    "Workbench",
    "Worn",
    "view",
]

#: What a location is to the player. `here` and `visited` are earned; `known`
#: is somewhere they have only been told about. Anywhere else is not in the
#: projection at all.
STANDING = ("here", "visited", "known")


@dataclass(frozen=True, slots=True)
class Gauge:
    """One stat of the protagonist's, as it reads right now.

    Attributes
    ----------
    stat : str
        The stat's name, as content spells it.
    value : float
        The effective value — stored, modified, and clamped.
    maximum : float or None
        The cap, where the author set one.
    role : {'vital', 'effort', 'ability'}
        Which of the two pools the game's rules name this as, or neither.
        Content decides; a front-end only has to know that two of these go
        beside a heart and a lightning bolt and the rest go in a list.
    """

    stat: str
    value: float
    maximum: float | None
    role: str

    def record(self) -> dict[str, Any]:
        """The gauge, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "stat": self.stat,
            "value": self.value,
            "maximum": self.maximum,
            "role": self.role,
        }


@dataclass(frozen=True, slots=True)
class Carried:
    """One stack of one thing in the player's pack.

    Attributes
    ----------
    item : str
        Qualified content id.
    name : str
        What to call it.
    qty : int
        How many.
    value : float or None
        The item's price anchor, where it has one.
    use : str or None
        The word for using it ("Eat", "Drink", "Use"), or None when it has no
        `use`. A front-end offers the `use` action under that word; it never
        reads content to find out whether it may.
    wear : str or None
        The equipment slot it goes in, or None when it cannot be put on or
        wielded. The web groups by this.
    equip : str or None
        The word for putting it on ("Wear", or "Wield" for a weapon), or None
        when it cannot be put on right now (no slot, or it is already the one
        in its slot). A front-end offers the `equip` action under that word.
    """

    item: str
    name: str
    qty: int
    value: float | None
    use: str | None = None
    wear: str | None = None
    equip: str | None = None

    def record(self) -> dict[str, Any]:
        """The stack, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "item": self.item,
            "name": self.name,
            "qty": self.qty,
            "value": self.value,
            "use": self.use,
            "wear": self.wear,
            "equip": self.equip,
        }


@dataclass(frozen=True, slots=True)
class Worn:
    """One thing the player has on or in hand.

    Attributes
    ----------
    item : str
        Qualified content id. What an `unequip` action names.
    name : str
        What to call it.
    slot : str
        The equipment slot it fills.
    wielded : bool
        Whether it is a weapon held rather than clothing worn, so a front-end
        can say "wielded" or "worn" without reading content.
    """

    item: str
    name: str
    slot: str
    wielded: bool

    def record(self) -> dict[str, Any]:
        """The worn thing, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "item": self.item,
            "name": self.name,
            "slot": self.slot,
            "wielded": self.wielded,
        }


@dataclass(frozen=True, slots=True)
class Entry:
    """One quest, as the journal shows it.

    Attributes
    ----------
    quest : str
        Qualified content id.
    name : str
        The quest's title.
    summary : str or None
        Its one-line description.
    status : {'active', 'complete', 'failed'}
        Where it stands. Hidden quests are not entries — the journal is what
        the player knows.
    stage : str or None
        The current stage's id.
    journal : str or None
        What that stage says to read.
    started_at_tick : int or None
        When it became active, which is what a deadline counts from.
    """

    quest: str
    name: str
    summary: str | None
    status: str
    stage: str | None
    journal: str | None
    started_at_tick: int | None

    def record(self) -> dict[str, Any]:
        """The entry, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "quest": self.quest,
            "name": self.name,
            "summary": self.summary,
            "status": self.status,
            "stage": self.stage,
            "journal": self.journal,
            "startedAtTick": self.started_at_tick,
        }


@dataclass(frozen=True, slots=True)
class Place:
    """One node of the map the player can see.

    Attributes
    ----------
    location : str
        Qualified content id.
    name : str
        What to call it.
    standing : {'here', 'visited', 'known'}
        How well the player knows it.
    region : str or None
        Qualified region id.
    weather : str or None
        Qualified id of the condition last seen over it.
    sky : str or None
        What to call that condition.
    indoors : bool
        Whether it is under a roof.
    choice : int or None
        The option currently on offer that goes here, if one is. This is what
        makes a map something you can travel by rather than a picture of one:
        only the engine knows that "Take the north road" is the option that
        walks to Hagan's Castle, and a front-end that matched prompts to
        places by their wording would be guessing at content.
    prices : dict
        Good id to the last unit price the player was quoted here. Only prices
        they have personally seen, which is what makes shading a map by them
        honest — a price overlay drawn from what the engine knows would be a
        map that told the player where to go.
    x, y : float or None
        Authored map coordinates. None means the client lays it out itself,
        which is what `mapPosition` being optional is for.
    elevation : float or None
        The place's region's height above the map's baseline, or None where
        it has no region. Unlike prices, this is never a spoiler — it is
        drawn on the map unconditionally.
    made_here : tuple of Made
        What the player made and set down here and that still stands (a
        campfire, a lean-to), grouped by name with a count, in the order of
        each one's first instance id. Empty almost everywhere, and always empty
        for a place the player has only heard of. Things that burnt out or were
        removed are not here.
    """

    location: str
    name: str
    standing: str
    region: str | None
    weather: str | None
    sky: str | None
    indoors: bool
    choice: int | None
    prices: dict[str, int]
    x: float | None
    y: float | None
    elevation: float | None
    made_here: tuple[Made, ...] = ()

    def record(self) -> dict[str, Any]:
        """The place, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "location": self.location,
            "name": self.name,
            "standing": self.standing,
            "region": self.region,
            "weather": self.weather,
            "sky": self.sky,
            "indoors": self.indoors,
            "choice": self.choice,
            "prices": dict(self.prices),
            "x": self.x,
            "y": self.y,
            "elevation": self.elevation,
            "madeHere": [one.record() for one in self.made_here],
        }


@dataclass(frozen=True, slots=True)
class Feature:
    """A river, a forest or the like, drawn under the places on the map.

    Purely presentational: nothing here changes what the player can do.

    Attributes
    ----------
    feature : str
        Qualified content id.
    name : str or None
        What the map labels it, if the author named it.
    kind : str
        `river`, `forest`, ... — a free word. A front-end styles the ones it
        knows and draws the rest plainly.
    shape : {'line', 'area'}
        Resolved from the kind when the author did not say.
    points : tuple of tuple of float
        `(x, y)` pairs in the same coordinates as a place's `x` and `y`.
    """

    feature: str
    name: str | None
    kind: str
    shape: str
    points: tuple[tuple[float, float], ...]

    def record(self) -> dict[str, Any]:
        """The feature, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "feature": self.feature,
            "name": self.name,
            "kind": self.kind,
            "shape": self.shape,
            "points": [[x, y] for x, y in self.points],
        }


@dataclass(frozen=True, slots=True)
class Road:
    """One edge of the map: a route between two places the player knows.

    Attributes
    ----------
    route : str
        Qualified content id.
    name : str or None
        What the road is called, where it is called anything.
    origin, destination : str
        Qualified location ids, as the route was written.
    bidirectional : bool
        Whether it can be walked the other way.
    ticks : int
        How long it is now — the authored length, unless something has
        lengthened or shortened it. Weather is *not* in this number: what a
        storm does to a journey is the engine's to work out when the player
        sets off.
    closed : bool
        Whether it is shut.
    reason : str or None
        What to tell a player who tries it.
    """

    route: str
    name: str | None
    origin: str
    destination: str
    bidirectional: bool
    ticks: int
    closed: bool
    reason: str | None

    def record(self) -> dict[str, Any]:
        """The road, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "route": self.route,
            "name": self.name,
            "from": self.origin,
            "to": self.destination,
            "bidirectional": self.bidirectional,
            "ticks": self.ticks,
            "closed": self.closed,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class Underway:
    """A road part-walked.

    Attributes
    ----------
    route : str
        Qualified route id.
    origin, destination : str
        Qualified location ids, in the direction of travel — which may be the
        reverse of the way the route was written.
    walked : float
        How far along, in route ticks. Fractional: bad weather makes a tick of
        walking worth less than a tick of road.
    ticks : int
        How long the road is.
    blocked_at : str or None
        A waypoint still stopping the player.
    name : str or None
        The road's own name ("The Long Sand"), when it has one.
    origin_name, destination_name : str
        What to call the two ends.
    on_road : bool
        Whether the player is out on the open road. False while they are
        standing at a waypoint — a bridge, a ford — which is a place with a
        name of its own and is where the place view says they are.
    stage : {'setting-out', 'midway', 'nearly'}
        How far along, in thirds, as a code: the front-end says "a little
        way out of Haverford", "halfway to Qal-Serith", "nearly at
        Qal-Serith".
    """

    route: str
    origin: str
    destination: str
    walked: float
    ticks: int
    blocked_at: str | None
    name: str | None = None
    origin_name: str = ""
    destination_name: str = ""
    on_road: bool = True
    stage: str = "setting-out"

    def record(self) -> dict[str, Any]:
        """The journey, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "route": self.route,
            "from": self.origin,
            "to": self.destination,
            "walked": self.walked,
            "ticks": self.ticks,
            "blockedAt": self.blocked_at,
            "name": self.name,
            "fromName": self.origin_name,
            "toName": self.destination_name,
            "onRoad": self.on_road,
            "stage": self.stage,
        }


@dataclass(frozen=True, slots=True)
class Fixture:
    """One kind of thing standing where the player is, worth saying so.

    Attributes
    ----------
    name : str
        What to call it.
    note : {'under', 'beside'} or None
        How the player stands to it, from the fixture's own `stand`. A code,
        not words: the front-end says "you're under it". None when content
        says nothing.
    count : int
        How many of it stand here. Two campfires are one entry with 2.
    """

    name: str
    note: str | None
    count: int = 1

    def record(self) -> dict[str, Any]:
        """The fixture, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {"name": self.name, "note": self.note, "count": self.count}


@dataclass(frozen=True, slots=True)
class Made:
    """One kind of thing the player made and left standing at a place.

    Attributes
    ----------
    name : str
        What to call it.
    count : int
        How many of it.
    """

    name: str
    count: int = 1

    def record(self) -> dict[str, Any]:
        """The entry, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {"name": self.name, "count": self.count}


@dataclass(frozen=True, slots=True)
class Atlas:
    """The map, as much of it as the player has earned.

    Attributes
    ----------
    here : str or None
        Where the player is standing. None while they are out on a road
        (`Underway.on_road`), though not at a waypoint on one.
    places : tuple of Place
        Every location they know about, in id order.
    roads : tuple of Road
        Every route between two places they know about, in id order. A road to
        somewhere unheard-of is not drawn: it would be an arrow pointing at
        the thing fog of war exists to withhold.
    journey : Underway or None
        The road being walked, if one is.
    features : tuple of Feature
        Rivers, forests and the like near somewhere the player knows, in id
        order. A feature is shown whole when any known place with a position
        lies within `FEATURE_REACH` of it, and not at all otherwise — so a
        coast is not drawn until the player has heard of somewhere on it.
        Only the world map carries any; a hub's small map has none.
    """

    here: str | None
    places: tuple[Place, ...]
    roads: tuple[Road, ...]
    journey: Underway | None
    features: tuple[Feature, ...] = ()

    def record(self) -> dict[str, Any]:
        """The atlas, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "here": self.here,
            "places": [place.record() for place in self.places],
            "roads": [road.record() for road in self.roads],
            "journey": None if self.journey is None else self.journey.record(),
            "features": [feature.record() for feature in self.features],
        }


@dataclass(frozen=True, slots=True)
class HazardNow:
    """One hazard the weather is bringing right now.

    Attributes
    ----------
    tag : str
        The hazard's tag.
    say : str
        What to call it: the hazard's own `say`, else its tag.
    kept_off : float
        The combined share protection keeps off it, 0 to 1.
    biting : bool
        Whether any of it gets through.
    """

    tag: str
    say: str
    kept_off: float
    biting: bool

    def record(self) -> dict[str, Any]:
        """The hazard, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "tag": self.tag,
            "say": self.say,
            "keptOff": round(self.kept_off, 4),
            "biting": self.biting,
        }


@dataclass(frozen=True, slots=True)
class Shelter:
    """One thing keeping hazards off the player.

    Attributes
    ----------
    kind : {'indoors', 'location', 'fixture', 'worn'}
        What sort of thing it is.
    name : str
        What to call it.
    protects : dict of str to float
        Hazard tag to the share this one keeps off.
    """

    kind: str
    name: str
    protects: dict[str, float]

    def record(self) -> dict[str, Any]:
        """The source, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "kind": self.kind,
            "name": self.name,
            "protects": {tag: round(share, 4) for tag, share in self.protects.items()},
        }


@dataclass(frozen=True, slots=True)
class NeedNow:
    """One need the game has turned on (hunger or thirst), as it stands.

    Attributes
    ----------
    need : str
        `hunger` or `thirst`.
    value : float
        0 to 100. Front-ends word the band; the number is not for the player.
    band : int
        0 to 3, the rule's bands. From 2 it costs stats; from 3 it costs the
        vital pool.
    say : str
        What the rule calls itself in damage lines.
    relieved_by : tuple of str
        The names of carried items whose `use` relieves it, by item id.
    """

    need: str
    value: float
    band: int
    say: str
    relieved_by: tuple[str, ...] = ()

    def record(self) -> dict[str, Any]:
        """The need, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "need": self.need,
            "value": round(self.value, 2),
            "band": self.band,
            "say": self.say,
            "relievedBy": list(self.relieved_by),
        }


@dataclass(frozen=True, slots=True)
class Sheet:
    """The character panel.

    Attributes
    ----------
    entity : str
        The protagonist's instance id.
    name : str
        Who they are.
    background : str or None
        The qualified background they were made with.
    stats : tuple of Gauge
        Vitals first, then effort, then abilities in name order.
    exposure : float
        0 to 1. What standing out in the weather has cost them. A number here
        on purpose: how to say it is the front-end's business, and the player
        should never see the number itself.
    protection : dict of str to float or None
        Per hazard in the game's order, the share kept off, 0 to 1 (0
        included). None when `exposure` is not among the game's survival
        systems, and then every field below is absent from `record()`.
    hazards : tuple of HazardNow
        The hazards present right now, in the game's order.
    sheltered_by : tuple of Shelter
        What is keeping hazards off, in the engine's fixed order.
    exposure_trend : {'rising', 'easing', 'steady'} or None
        Which way the next tick moves exposure, by the rule the engine
        applies. Steady once the game is over.
    exposure_band : int or None
        0 to 4, how to word exposure; band 3 starts where damage does.
    exposure_status : {'none', 'sheltered', 'recovering', 'exposed', 'hurting'} or None
        How the player stands, decided beside the band so no front-end has to.
    hazard_say : dict of str to str or None
        Every hazard's words, so a source can name what it keeps off.
    needs : tuple of NeedNow
        Hunger then thirst, for each the game turns on. Empty (and the key
        absent from `record()`) when neither is.
    """

    entity: str
    name: str
    background: str | None
    stats: tuple[Gauge, ...]
    exposure: float
    protection: dict[str, float] | None = None
    hazards: tuple[HazardNow, ...] = ()
    sheltered_by: tuple[Shelter, ...] = ()
    exposure_trend: str | None = None
    exposure_band: int | None = None
    exposure_status: str | None = None
    hazard_say: dict[str, str] | None = None
    needs: tuple[NeedNow, ...] = ()

    def record(self) -> dict[str, Any]:
        """The sheet, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        shown: dict[str, Any] = {
            "entity": self.entity,
            "name": self.name,
            "background": self.background,
            "stats": [gauge.record() for gauge in self.stats],
            "exposure": self.exposure,
        }
        if self.protection is not None:
            shown["protection"] = {
                tag: round(share, 4) for tag, share in self.protection.items()
            }
            shown["hazards"] = [hazard.record() for hazard in self.hazards]
            shown["shelteredBy"] = [one.record() for one in self.sheltered_by]
            shown["exposureTrend"] = self.exposure_trend
            shown["exposureBand"] = self.exposure_band
            shown["exposureStatus"] = self.exposure_status
            shown["hazardSay"] = dict(self.hazard_say or {})
        if self.needs:
            shown["needs"] = [one.record() for one in self.needs]
        return shown


@dataclass(frozen=True, slots=True)
class View:
    """Everything standing, at one moment of one playthrough.

    Attributes
    ----------
    pack : str
        The game being played.
    tick : int
        World time.
    outcome : {'playing', 'won', 'lost'}
        Whether it is still running.
    ended_because : str or None
        What ended it.
    sheet : Sheet
        The character panel.
    carried : tuple of Carried
        The pack, in item-id order.
    worn : tuple of Worn
        What the player has on or in hand, in slot order. Not part of the
        pack: an item moves from one to the other when it is put on.
    journal : tuple of Entry
        Quests the player knows about, active ones first.
    atlas : Atlas
        The map.
    submap : Atlas or None
        The small map of wherever the player is standing, when that place has
        one — a hub's interior places, or the hub itself seen from inside one
        of them. None everywhere else.
    stall : Stall or None
        The prices in front of the player, when they are dealing with a
        merchant. A standing fact for exactly as long as they are standing at
        the counter, so a shop panel is a projection like every other panel
        rather than a client accumulating `trade.stall` events.
    time_pressure : float
        The reflex clock's speed in effect right now. `ChangeSpeed` moves it
        mid-log; a front-end that only watched for `settings.speed-changed`
        would miss whatever changed before it connected — reconnecting, or
        resuming a save that changed it partway through — so this is a
        projection rather than something only the event carries.
    combat_mode : str or None
        How combat is played right now, for the same reason.
    workbench : Workbench or None
        The Workbench, when the game has crafting on. None otherwise, and
        then absent from the record altogether, so a game without crafting
        sends exactly what it always did.
    here : tuple of Fixture
        What stands where the player is and is worth saying so (docs/15
        § "What stands here"), in instance-id order. Empty on a road.
    """

    pack: str
    tick: int
    outcome: str
    ended_because: str | None
    sheet: Sheet
    carried: tuple[Carried, ...]
    journal: tuple[Entry, ...]
    atlas: Atlas
    time_pressure: float
    combat_mode: str | None
    worn: tuple[Worn, ...] = ()
    submap: Atlas | None = None
    stall: Stall | None = None
    workbench: Workbench | None = None
    here: tuple[Fixture, ...] = ()

    def record(self) -> dict[str, Any]:
        """The whole view, JSON-safe.

        Returns
        -------
        dict
            camelCase fields, ready for an HTTP response. `workbench` is only
            present when the game has crafting on.
        """
        recorded = {
            "pack": self.pack,
            "tick": self.tick,
            "outcome": self.outcome,
            "endedBecause": self.ended_because,
            "sheet": self.sheet.record(),
            "carried": [stack.record() for stack in self.carried],
            "worn": [one.record() for one in self.worn],
            "journal": [entry.record() for entry in self.journal],
            "atlas": self.atlas.record(),
            "submap": None if self.submap is None else self.submap.record(),
            "stall": None if self.stall is None else self.stall.record(),
            "timePressure": self.time_pressure,
            "combatMode": self.combat_mode,
            "here": [one.record() for one in self.here],
        }
        if self.workbench is not None:
            recorded["workbench"] = self.workbench.record()
        return recorded


def view(library: Library, state: GameState) -> View:
    """Project everything a front-end draws but no event tells it.

    Parameters
    ----------
    library : Library
        The loaded content.
    state : GameState
        The playthrough.

    Returns
    -------
    View
        The projection. Reading it changes nothing.
    """
    context = context_for(library, state)
    made = _made_by_place(context)
    return View(
        pack=state.pack,
        tick=state.tick,
        outcome=state.outcome.value,
        ended_because=state.ended_because,
        sheet=_sheet(context),
        carried=_carried(context),
        worn=_worn(context),
        journal=_journal(context),
        atlas=_atlas(context, made),
        submap=_submap(context, made),
        stall=_stall(context),
        time_pressure=state.time_pressure,
        combat_mode=state.combat_mode,
        workbench=_workbench(context),
        here=_here(context),
    )


def _worth_saying(definition: Entity, entity: EntityState) -> bool:
    """Whether a fixture is listed by the place view and marked on the map.

    The rule is in docs/15 § "What stands here": a visible fixture that keeps
    the weather off or burns down, whoever put it there, or that the player
    made and that has scenes to offer. An authored rock or heap is already in
    the place's text; ash with nothing left in it is not worth a line.

    Parameters
    ----------
    definition : Entity
        The fixture's content.
    entity : EntityState
        Its instance.

    Returns
    -------
    bool
        Whether to list it.
    """
    if definition.kind != "fixture" or not definition.visible:
        return False
    if definition.shelter or definition.lifespan is not None:
        return True
    return entity.made and bool(definition.scenes)


def _here(context: RuleContext) -> tuple[Fixture, ...]:
    """Project what stands where the player is.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of Fixture
        Fixtures worth saying so, equal ones counted, in the order of each
        one's first instance id.
    """
    if context.state.location is None:
        return ()
    groups: dict[tuple[str, str | None], int] = {}
    for entity in context.state.here():
        definition = context.definition(entity)
        if _worth_saying(definition, entity):
            key = (context.name_of(entity), definition.stand)
            groups[key] = groups.get(key, 0) + 1
    return tuple(Fixture(name, note, count) for (name, note), count in groups.items())


def _made_by_place(context: RuleContext) -> dict[str, tuple[Made, ...]]:
    """What the player made and left standing, by location, in one pass.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified location id to its `Made` entries, equal names counted and
        ordered by each one's first instance id.
    """
    counted: dict[str, dict[str, int]] = {}
    for _key, entity in sorted(context.state.entities.items()):
        if (
            entity.made
            and entity.location is not None
            and _worth_saying(context.definition(entity), entity)
        ):
            names = counted.setdefault(entity.location, {})
            name = context.name_of(entity)
            names[name] = names.get(name, 0) + 1
    return {
        where: tuple(Made(name, count) for name, count in names.items())
        for where, names in counted.items()
    }


def _stall(context: RuleContext) -> Stall | None:
    """The prices the player is being quoted, if they are at a counter.

    Reading this never moves a shelf — `trade.look` projects the market the
    way the weather is read without advancing it — so a client with the shop
    panel open replays identically to one without.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Stall or None
        The offer, or None when no stall is open.
    """
    trading = context.state.trading
    if trading is None:
        return None
    merchant = context.state.entities.get(trading)
    return None if merchant is None else look(context, merchant)


# ── The character panel ───────────────────────────────────────────────────────


def _sheet(context: RuleContext) -> Sheet:
    """Project the protagonist.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Sheet
        The character panel.
    """
    player = context.state.protagonist
    definition = context.definition(player)
    rules = context.game.rules
    roles = {rules.vital_pool: "vital", rules.effort_pool: "effort"}

    gauges = [
        Gauge(
            stat=name,
            value=effective(definition, player, name),
            maximum=_cap(definition, player, name),
            role=roles.get(name, "ability"),
        )
        for name in (definition.stats or {})
    ]
    order = {"vital": 0, "effort": 1, "ability": 2}
    gauges.sort(key=lambda gauge: (order[gauge.role], gauge.stat))

    sheet = Sheet(
        entity=player.instance_id,
        name=context.name_of(player),
        background=context.state.background,
        stats=tuple(gauges),
        exposure=player.exposure,
        needs=_needs(context),
    )
    if "exposure" not in rules.survival:
        return sheet

    # The same functions the exposure rule uses, so what is shown is what is
    # counted. Neither changes anything.
    protected = protection(context)
    observed = context.weather()
    present = present_hazards(context, observed, protected)
    over = context.state.outcome is not Outcome.PLAYING
    trend = (
        "steady"
        if over
        else exposure_trend(
            player.exposure, present, observed.intensity, exposure_relief(context)
        )
    )
    return replace(
        sheet,
        protection={tag: protected.of(tag) for tag in rules.exposure.hazards},
        hazards=tuple(
            HazardNow(
                tag=reading.tag,
                say=reading.say or reading.tag,
                kept_off=reading.protection,
                biting=reading.contribution > 0.0,
            )
            for reading in present
        ),
        sheltered_by=tuple(
            Shelter(one.kind, one.name, dict(one.shares)) for one in protected.sources
        ),
        exposure_trend=trend,
        exposure_band=exposure_band(player.exposure),
        exposure_status=exposure_status(
            player.exposure,
            present,
            trend,
            indoors=observed.sheltered,
            game_over=over,
        ),
        hazard_say={
            tag: hazard.say or tag for tag, hazard in rules.exposure.hazards.items()
        },
    )


def _needs(context: RuleContext) -> tuple[NeedNow, ...]:
    """Project hunger and thirst, for the needs the game has turned on.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of NeedNow
        Hunger then thirst; empty when the game turns neither on.
    """
    player = context.state.protagonist
    shown = []
    for need in NEEDS:
        if need not in player.needs:
            continue
        rule = rule_for(context.game.rules, need)
        value = player.needs[need]
        shown.append(
            NeedNow(
                need=need,
                value=value,
                band=band_of(rule, value),
                say=rule.say,
                relieved_by=_relievers(context, need),
            )
        )
    return tuple(shown)


def _relievers(context: RuleContext, need: str) -> tuple[str, ...]:
    """Name the carried items whose `use` relieves a need.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    need : str
        `hunger` or `thirst`.

    Returns
    -------
    tuple of str
        The names, by item id. Only a
        top-level `adjustNeed` with a negative delta counts.
    """
    inventory = context.state.protagonist.inventory
    names = []
    for item in sorted(inventory):
        if inventory[item] <= 0:
            continue
        found = _entity(context, item)
        props = None if found is None else found.item
        if props is None or props.use is None:
            continue
        for effect in props.use.effects:
            body = effect.payload
            if (
                isinstance(body, AdjustNeed)
                and body.need == need
                and isinstance(body.delta, int | float)
                and body.delta < 0
            ):
                assert found is not None
                names.append(found.name)
                break
    return tuple(names)


def _cap(definition: Entity, state: EntityState, stat: str) -> float | None:
    """The ceiling worth showing for a stat, if there is one.

    A stat with no authored `max` still has a bound — abilities default to
    100 — but a front-end drawing `26/100` beside a stat nobody capped is
    inventing a scale. So the default is reported as no cap at all, *unless*
    play has actually grown it (`state.stat_caps`): once a session has earned
    a real number, showing it is reporting a fact rather than inventing one.

    Parameters
    ----------
    definition : Entity
        The content definition.
    state : EntityState
        The entity's session state.
    stat : str
        Which stat.

    Returns
    -------
    float or None
        The cap, or None where there is nothing authored or earned to show.
    """
    declared = (definition.stats or {}).get(stat)
    if declared is None:
        return None
    if declared.max is None and state.stat_caps.get(stat, 0.0) == 0.0:
        return None
    return pool_bounds(definition, state, stat)[1]


# ── The pack ──────────────────────────────────────────────────────────────────


def _carried(context: RuleContext) -> tuple[Carried, ...]:
    """Project the player's inventory.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of Carried
        One stack per item, in id order.
    """
    inventory = context.state.protagonist.inventory
    puttable = {item_id: found for item_id, found in equippable(context)}
    stacks = []
    for item in sorted(inventory):
        if inventory[item] <= 0:
            continue
        found = _entity(context, item)
        props = None if found is None else found.item
        stacks.append(
            Carried(
                item=item,
                name=item if found is None else found.name,
                qty=int(inventory[item]),
                value=None if props is None else props.base_value,
                use=(
                    None if props is None or props.use is None else use_verb(props.use)
                ),
                wear=None if props is None else props.equip_slot,
                equip=(
                    None
                    if item not in puttable
                    else "Wield" if is_weapon(puttable[item]) else "Wear"
                ),
            )
        )
    return tuple(stacks)


def _worn(context: RuleContext) -> tuple[Worn, ...]:
    """Project what the player has on or in hand.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of Worn
        One entry per filled slot, in slot order.
    """
    slots = {
        item_id: slot for slot, item_id in context.state.protagonist.equipment.items()
    }
    return tuple(
        Worn(
            item=item_id,
            name=definition.name,
            slot=slots[item_id],
            wielded=is_weapon(definition),
        )
        for item_id, definition in worn(context)
    )


# ── The Workbench ─────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class BenchThing:
    """One thing the player can put on the Workbench.

    Attributes
    ----------
    item : str
        Qualified content id. What a `craft` action names.
    name : str
        What to call it.
    qty : int
        How many the player has, pack and body together.
    equipped : bool
        Whether any of it is worn or wielded.
    as_using : tuple of int or None
        Under `guided` and `open` help, the opaque indices of the groups (a
        recipe, or a craft fallback that makes something) it could be *used*
        in. A front-end lights up what shares an index with what has been
        picked (`mace.session.highlight` is the rule); the indices are not
        recipe ids and mean nothing else. None at `strict`, and left out of
        the record.
    as_target : tuple of int or None
        The same for the groups it could be worked *on* in.
    """

    item: str
    name: str
    qty: int
    equipped: bool
    as_using: tuple[int, ...] | None = None
    as_target: tuple[int, ...] | None = None

    def record(self) -> dict[str, Any]:
        """The thing, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        found: dict[str, Any] = {
            "item": self.item,
            "name": self.name,
            "qty": self.qty,
            "equipped": self.equipped,
        }
        if self.as_using is not None:
            found["asUsing"] = list(self.as_using)
        if self.as_target is not None:
            found["asTarget"] = list(self.as_target)
        return found


@dataclass(frozen=True, slots=True)
class CardPart:
    """One part of a recipe on a know-how card.

    Attributes
    ----------
    index : int
        Its position on the card, counting from 1: what is used first, then
        what is worked on. What `Make.using` names.
    role : {'using', 'target'}
        Whether it is used, or worked on.
    label : str
        How the card names it: "a sharp stone".
    qty : int
        How many.
    consumed : bool
        Whether making the recipe uses it up.
    using : str or None
        The item Make would use, or None when nothing fills the part.
    using_name : str or None
        Its name.
    alternatives : tuple of dict
        Other held items that could fill it, `{item, name, qty}`, best first.
        More than none means the part can be swapped.
    """

    index: int
    role: str
    label: str
    qty: int
    consumed: bool
    using: str | None
    using_name: str | None
    alternatives: tuple[dict[str, Any], ...]

    def record(self) -> dict[str, Any]:
        """The part, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "index": self.index,
            "role": self.role,
            "label": self.label,
            "qty": self.qty,
            "consumed": self.consumed,
            "using": self.using,
            "usingName": self.using_name,
            "alternatives": [dict(one) for one in self.alternatives],
        }


@dataclass(frozen=True, slots=True)
class Card:
    """One recipe the player knows, as the know-how list shows it.

    Attributes
    ----------
    recipe : str
        Qualified content id. What a `make` action names.
    name : str
        The recipe's name.
    tags : tuple of str
        Its grouping tags.
    parts : tuple of CardPart
        What it takes and what Make would use for each.
    ready : bool
        Whether Make would work right now.
    missing : tuple of str
        Labels of the parts nothing fills, with a count where it is over one.
    reason : str or None
        Why Make cannot be tried: the recipe's own `when` does not hold and has
        stopped the player before (the card says nothing about a `when` that
        has not yet).
    minutes : int
        How long it takes.
    made : bool
        False for a recipe the player has had everything for but not yet made,
        which only `open` help lists.
    """

    recipe: str
    name: str
    tags: tuple[str, ...]
    parts: tuple[CardPart, ...]
    ready: bool
    missing: tuple[str, ...]
    reason: str | None
    minutes: int
    made: bool = True

    def record(self) -> dict[str, Any]:
        """The card, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "recipe": self.recipe,
            "name": self.name,
            "tags": list(self.tags),
            "parts": [part.record() for part in self.parts],
            "ready": self.ready,
            "missing": list(self.missing),
            "reason": self.reason,
            "minutes": self.minutes,
            "made": self.made,
        }


@dataclass(frozen=True, slots=True)
class Workbench:
    """What the player can try, and what they already know how to make.

    Attributes
    ----------
    pack : tuple of BenchThing
        Everything the player carries or wears, in item-id order.
    around : tuple of BenchThing
        Fixtures at the player's location that some recipe or craft fallback
        names, by id or by tag, in id order. They are selected, matched and
        counted as the pack's things are.
    know_how : tuple of Card
        Every recipe the player knows, in content order, and under `open` help
        those they have had everything for but not yet made, marked. Matching
        and the choice of parts are the engine's; this only reports them.
    help : str
        How much the game helps right now: `strict`, `guided` or `open`.
    think_minutes : int
        What a Think costs, in minutes.
    help_chosen : str or None
        The player's own choice of help, when they have made one; None when
        the game's own `game.rules.crafting.help` is in force. `help` is the
        level in effect either way, so a settings screen can say which button
        is "as the game sets it" without working it out.
    """

    pack: tuple[BenchThing, ...]
    around: tuple[BenchThing, ...]
    know_how: tuple[Card, ...]
    help: str = "guided"
    think_minutes: int = 10
    help_chosen: str | None = None

    def record(self) -> dict[str, Any]:
        """The Workbench, JSON-safe.

        Returns
        -------
        dict
            camelCase fields.
        """
        return {
            "pack": [one.record() for one in self.pack],
            "around": [one.record() for one in self.around],
            "knowHow": [one.record() for one in self.know_how],
            "help": self.help,
            "thinkMinutes": self.think_minutes,
            "helpChosen": self.help_chosen,
        }


#: What a card says when a recipe's moment has stopped the player and the
#: recipe does not say why itself.
NOT_THE_MOMENT = "This isn't the moment for it."


def _workbench(context: RuleContext) -> Workbench | None:
    """Project the Workbench.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Workbench or None
        The projection, or None when the game has crafting off.
    """
    rules = craft.rules(context)
    if rules is None:
        return None

    held = craft.holdings(context)
    names = {kind: craft.definition_of(context, kind).name for kind in held.kinds()}
    level = craft.help_level(context)
    lights = craft.groups(context, held.kinds()) if level != "strict" else {}

    def thing(kind: str, qty: int, equipped: bool) -> BenchThing:
        using, targets = lights.get(kind, (None, None))
        return BenchThing(kind, names[kind], qty, equipped, using, targets)

    pack = tuple(
        thing(
            kind,
            held.carried.get(kind, 0) + held.worn.get(kind, 0),
            held.worn.get(kind, 0) > 0,
        )
        for kind in held.pack_kinds()
    )
    around = tuple(thing(kind, qty, False) for kind, qty in sorted(held.around.items()))

    state = context.state
    cards = []
    for scoped in craft.recipes_in_scope(context):
        made = craft.knows(state, scoped.id)
        if not made and not (
            level == "open" and scoped.id in state.glimpsed and not scoped.recipe.secret
        ):
            continue
        chosen = craft.plan(
            context, scoped, held, context.state.make_with.get(scoped.id)
        )
        parts = tuple(
            CardPart(
                index=one.part.index,
                role=one.part.role,
                label=one.part.label,
                qty=one.part.qty,
                consumed=one.part.consumed,
                using=one.using,
                using_name=None if one.using is None else names.get(one.using),
                alternatives=tuple(
                    {"item": item, "name": names[item], "qty": held.held(item)}
                    for item in one.alternatives
                ),
            )
            for one in chosen.parts
        )
        reason = None
        if scoped.id in state.stopped and not all_hold(scoped.recipe.when, context):
            reason = scoped.recipe.cannot or NOT_THE_MOMENT
        cards.append(
            Card(
                recipe=scoped.id,
                name=scoped.recipe.name,
                tags=scoped.recipe.tags,
                parts=parts,
                ready=chosen.ready and reason is None,
                missing=tuple(one.called for one in chosen.missing),
                reason=reason,
                minutes=scoped.recipe.minutes,
                made=made,
            )
        )
    return Workbench(
        pack,
        around,
        tuple(cards),
        help=level,
        think_minutes=rules.think_minutes,
        help_chosen=state.craft_help,
    )


# ── The journal ───────────────────────────────────────────────────────────────

#: Quests are listed by how much they want the player's attention.
QUEST_ORDER = {
    QuestStatus.ACTIVE: 0,
    QuestStatus.COMPLETE: 1,
    QuestStatus.FAILED: 2,
}


def _journal(context: RuleContext) -> tuple[Entry, ...]:
    """Project the quests the player knows about.

    A hidden quest is not an entry. The journal is what the player knows, and
    a greyed-out line saying "??? — hidden" tells them a secret exists, which
    is most of the secret.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of Entry
        Active quests first, then complete, then failed; by id within each.
    """
    entries = []
    for quest_id in sorted(context.state.quests):
        progress = context.state.quests[quest_id]
        if progress.status is QuestStatus.HIDDEN:
            continue
        found = _quest(context, quest_id)
        stage = None
        if found is not None and progress.stage is not None:
            stage = next(
                (one for one in found.stages if one.id == progress.stage), None
            )
        entries.append(
            Entry(
                quest=quest_id,
                name=quest_id if found is None else found.name,
                summary=None if found is None else found.summary,
                status=progress.status.value,
                stage=progress.stage,
                journal=None if stage is None else stage.journal,
                started_at_tick=progress.started_at_tick,
            )
        )
    entries.sort(
        key=lambda entry: (QUEST_ORDER[QuestStatus(entry.status)], entry.quest)
    )
    return tuple(entries)


# ── The map ───────────────────────────────────────────────────────────────────


def _atlas(context: RuleContext, made: dict[str, tuple[Made, ...]]) -> Atlas:
    """Project as much of the map as the player has earned.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    made : dict
        Location id to what the player made there, from `_made_by_place`.

    Returns
    -------
    Atlas
        Places, roads between them, and the road being walked.
    """
    state = context.state
    known = {
        qualified: definition
        for qualified, definition in _locations(context).items()
        if qualified in state.revealed and definition.submap_of is None
    }
    ways = _ways_out(context)
    seen_prices = _prices_seen(context)
    places = tuple(
        _place(context, qualified, known[qualified], ways, seen_prices, made)
        for qualified in sorted(known)
    )
    roads = tuple(
        road
        for road in (
            _road(context, qualified, definition)
            for qualified, definition in sorted(_routes(context).items())
        )
        if road is not None and road.origin in known and road.destination in known
    )
    journey = _underway(context)
    return Atlas(
        here=None if journey is not None and journey.on_road else state.location,
        places=places,
        roads=roads,
        journey=journey,
        features=_features(context, places),
    )


#: How near, in map units, a known place has to be to a river or a forest for
#: the player to have heard of it. Places on the authored maps sit tens of
#: units apart, so this is about one road's worth.
FEATURE_REACH = 40.0


def _features(context: RuleContext, places: tuple[Place, ...]) -> tuple[Feature, ...]:
    """The map features near enough to a known place to be on the player's map.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    places : tuple of Place
        The places the player knows, with their positions.

    Returns
    -------
    tuple of Feature
        In qualified-id order.
    """
    anchors = [
        (place.x, place.y)
        for place in places
        if place.x is not None and place.y is not None
    ]
    if not anchors:
        return ()
    found = {
        f"{pack.id}:{local}": definition
        for pack in context.library.packs
        for local, definition in pack.map_features.items()
    }
    return tuple(
        Feature(
            feature=qualified,
            name=definition.name,
            kind=definition.kind,
            shape=definition.drawn_as,
            points=tuple((point.x, point.y) for point in definition.points),
        )
        for qualified, definition in sorted(found.items())
        if any(_near(definition, at) for at in anchors)
    )


def _near(feature: MapFeature, at: tuple[float, float]) -> bool:
    """Whether a point is within reach of a feature, or inside an area.

    Parameters
    ----------
    feature : MapFeature
        The feature.
    at : tuple of float
        The point.

    Returns
    -------
    bool
        True when inside the outline of an area, or within `FEATURE_REACH` of
        the line (or of an area's edge).
    """
    points = [(point.x, point.y) for point in feature.points]
    edges = list(zip(points, points[1:], strict=False))
    if feature.drawn_as == "area":
        edges.append((points[-1], points[0]))
        if _inside(points, at):
            return True
    return any(_distance(at, start, end) <= FEATURE_REACH for start, end in edges)


def _distance(
    at: tuple[float, float], start: tuple[float, float], end: tuple[float, float]
) -> float:
    """Distance from a point to a line segment.

    Parameters
    ----------
    at, start, end : tuple of float
        The point and the segment's ends.

    Returns
    -------
    float
        The shortest distance.
    """
    dx, dy = end[0] - start[0], end[1] - start[1]
    span = dx * dx + dy * dy
    along = 0.0
    if span > 0:
        along = ((at[0] - start[0]) * dx + (at[1] - start[1]) * dy) / span
        along = max(0.0, min(1.0, along))
    return math.hypot(at[0] - (start[0] + along * dx), at[1] - (start[1] + along * dy))


def _inside(points: list[tuple[float, float]], at: tuple[float, float]) -> bool:
    """Whether a point is inside a polygon, by ray casting.

    Parameters
    ----------
    points : list of tuple of float
        The polygon's corners.
    at : tuple of float
        The point.

    Returns
    -------
    bool
        True when inside.
    """
    inside = False
    for (x1, y1), (x2, y2) in zip(points, [*points[1:], points[0]], strict=True):
        crosses = (y1 > at[1]) != (y2 > at[1])
        if crosses and at[0] < (x2 - x1) * (at[1] - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _submap_root(
    context: RuleContext, qualified: str, definition: Location
) -> str | None:
    """Which hub a location's `submapOf` names, resolved to a qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The location's own qualified id.
    definition : Location
        Its content.

    Returns
    -------
    str or None
        The hub's qualified id, or None where it names none or names
        something that doesn't resolve.
    """
    if definition.submap_of is None:
        return None
    pack, _ = split(qualified)
    within = pack or context.state.pack
    try:
        return context.library.resolve(definition.submap_of, "locations", within=within)
    except ContentError:
        return None


def _submap(context: RuleContext, made: dict[str, tuple[Made, ...]]) -> Atlas | None:
    """The small map of wherever the player is standing, if it has one.

    A location named by another location's `submapOf` never appears on the
    world map (`_atlas` filters it out) — it belongs here instead. Standing
    in a hub, or in one of its interior places, gets you that hub's small
    map; anywhere else, there is none.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    made : dict
        Location id to what the player made there, from `_made_by_place`.

    Returns
    -------
    Atlas or None
        The interior map, or None where the player's current location has no
        hub relationship at all.
    """
    state = context.state
    here = state.location
    if here is None:
        return None
    definitions = _locations(context)
    here_definition = definitions.get(here)
    if here_definition is None:
        return None

    root = _submap_root(context, here, here_definition)
    if root is None:
        has_children = any(
            _submap_root(context, qualified, definition) == here
            for qualified, definition in definitions.items()
        )
        root = here if has_children else None
    if root is None or root not in definitions:
        return None

    members = {
        qualified: definition
        for qualified, definition in definitions.items()
        if qualified == root or _submap_root(context, qualified, definition) == root
    }
    known = {
        qualified: definition
        for qualified, definition in members.items()
        if qualified in state.revealed
    }
    if root not in known:
        return None

    ways = _ways_out(context)
    seen_prices = _prices_seen(context)
    places = tuple(
        _place(context, qualified, known[qualified], ways, seen_prices, made)
        for qualified in sorted(known)
    )
    # The hub anchors its own interior map at the origin, distinct from
    # wherever `mapPosition` puts it on the world map — an author's interior
    # coordinates read as offsets from the entrance without needing a second
    # coordinate field.
    places = tuple(
        replace(place, x=0.0, y=0.0) if place.location == root else place
        for place in places
    )
    roads = tuple(
        road
        for road in (
            _road(context, qualified, definition)
            for qualified, definition in sorted(_routes(context).items())
        )
        if road is not None and road.origin in known and road.destination in known
    )
    journey = _underway(context)
    return Atlas(
        here=None if journey is not None and journey.on_road else state.location,
        places=places,
        roads=roads,
        journey=journey,
    )


def _ways_out(context: RuleContext) -> dict[str, int]:
    """Which offered option travels to which place.

    Only options that can actually be taken are here. An option the player
    cannot afford is worth showing on a menu, where the author's hint says
    why; it is not worth making a place on the map look reachable.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified location id to the index of the option that goes there. The
        first one wins, which is the one a player would reach for.
    """
    pending = context.state.pending
    if pending is None:
        return {}

    ways: dict[str, int] = {}
    for index, option in enumerate(pending.options):
        if option.travel is None or not option.available:
            continue
        ways.setdefault(context.qualify(option.travel, "locations"), index)
    return ways


def _prices_seen(context: RuleContext) -> dict[str, dict[str, int]]:
    """The player's price journal, keyed by *place* rather than by market.

    The engine records prices against the market that quoted them, because
    that is the thing that has them. A map draws places, and a player thinks
    in places, so the translation happens once here rather than in every
    front-end.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified location id to good id to the last price seen there.
    """
    from mace.engine.economy import prepare

    if not context.state.prices:
        return {}
    network = prepare(context.library)
    found: dict[str, dict[str, int]] = {}
    for market_id, quoted in context.state.prices.items():
        market = network.markets.get(market_id)
        if market is not None:
            found.setdefault(market.location, {}).update(quoted)
    return found


def _elevation_of(library: Library, region_id: str | None) -> float | None:
    """A region's height above the map's baseline, for the map to shade by.

    Parameters
    ----------
    library : Library
        The loaded content.
    region_id : str or None
        Qualified region id, or None where a place has no region.

    Returns
    -------
    float or None
        The region's `elevation`, or None where there is no region to ask.
    """
    if region_id is None:
        return None
    region, _climate, _home = climate_of(library, region_id)
    return region.elevation


def _place(
    context: RuleContext,
    qualified: str,
    definition: Location,
    ways: dict[str, int],
    seen_prices: dict[str, dict[str, int]],
    made: dict[str, tuple[Made, ...]],
) -> Place:
    """Project one location the player knows about.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The location's qualified id.
    definition : Location
        Its content.
    ways : dict
        Location id to the offered option that goes there.
    seen_prices : dict
        Location id to the prices the player has been quoted there.
    made : dict
        Location id to what the player made there, from `_made_by_place`.

    Returns
    -------
    Place
        The node.
    """
    state = context.state
    if qualified == state.location and not _on_the_road(context):
        standing = "here"
    elif qualified in state.visited:
        standing = "visited"
    else:
        standing = "known"

    seen = observe(
        context.library,
        state,
        context.clock,
        state.pack,
        definition,
        context.game.world.start_region,
    )
    return Place(
        location=qualified,
        name=definition.name,
        standing=standing,
        region=seen.region,
        weather=seen.qualified,
        sky=None if seen.condition is None else seen.condition.name,
        indoors=definition.indoors,
        choice=ways.get(qualified),
        prices=seen_prices.get(qualified, {}),
        x=None if definition.map_position is None else definition.map_position.x,
        y=None if definition.map_position is None else definition.map_position.y,
        elevation=_elevation_of(context.library, seen.region),
        made_here=() if standing == "known" else made.get(qualified, ()),
    )


def _road(context: RuleContext, qualified: str, definition: Route) -> Road | None:
    """Project one route.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The route's qualified id.
    definition : Route
        Its content.

    Returns
    -------
    Road or None
        The edge, or None if either end names nothing — which validation
        catches long before play, and a save replayed against edited content
        can still reach.
    """
    pack, _ = split(qualified)
    within = pack or context.state.pack
    try:
        origin = context.library.resolve(definition.origin, "locations", within=within)
        destination = context.library.resolve(
            definition.destination, "locations", within=within
        )
    except ContentError:
        return None

    happened = context.state.routes.get(qualified)
    return Road(
        route=qualified,
        name=definition.name,
        origin=origin,
        destination=destination,
        bidirectional=definition.bidirectional,
        ticks=(
            definition.ticks
            if happened is None or happened.ticks is None
            else happened.ticks
        ),
        closed=bool(happened is not None and happened.closed),
        reason=None if happened is None else happened.reason,
    )


def _underway(context: RuleContext) -> Underway | None:
    """Project the road being walked, if one is.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Underway or None
        The journey.
    """
    journey = context.state.journey
    if journey is None:
        return None
    found = _route(context, journey.route)
    happened = context.state.routes.get(journey.route)
    ticks = 0 if found is None else found.ticks
    if happened is not None and happened.ticks is not None:
        ticks = happened.ticks
    along = 0.0 if ticks <= 0 else journey.progress / ticks
    locations = _locations(context)

    def called(qualified: str) -> str:
        known = locations.get(qualified)
        return qualified if known is None else known.name

    return Underway(
        route=journey.route,
        origin=journey.origin,
        destination=journey.destination,
        walked=journey.progress,
        ticks=ticks,
        blocked_at=journey.blocked_at,
        name=None if found is None else found.name,
        origin_name=called(journey.origin),
        destination_name=called(journey.destination),
        on_road=_on_the_road(context),
        stage=(
            "setting-out" if along < 1 / 3 else "midway" if along < 2 / 3 else "nearly"
        ),
    )


def _on_the_road(context: RuleContext) -> bool:
    """Whether the player is out on the open road rather than standing somewhere.

    An encounter on the road leaves the player's location wherever it was
    last set (an end, or a waypoint already passed), so the location cannot
    say. The journey does: `at` and `blocked_at` are set only while the
    player is stopped at a waypoint.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    bool
        True when there is a journey and the player is not at a waypoint.
    """
    journey = context.state.journey
    return journey is not None and journey.blocked_at is None and journey.at is None


# ── Reaching into content ─────────────────────────────────────────────────────


def _locations(context: RuleContext) -> dict[str, Location]:
    """Every location in every loaded pack, by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified id to definition.
    """
    return {
        f"{pack.id}:{local}": definition
        for pack in context.library.packs
        for local, definition in pack.locations.items()
    }


def _routes(context: RuleContext) -> dict[str, Route]:
    """Every route in every loaded pack, by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified id to definition.
    """
    return {
        f"{pack.id}:{local}": definition
        for pack in context.library.packs
        for local, definition in pack.routes.items()
    }


def _entity(context: RuleContext, qualified: str) -> Entity | None:
    """Look up an entity definition by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The id.

    Returns
    -------
    Entity or None
        The definition, or None if it names nothing.
    """
    pack, local = split(qualified)
    if pack is None or pack not in context.library.by_id:
        return None
    return context.library.by_id[pack].entities.get(local)


def _quest(context: RuleContext, qualified: str) -> Quest | None:
    """Look up a quest definition by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The id.

    Returns
    -------
    Quest or None
        The definition, or None if it names nothing.
    """
    pack, local = split(qualified)
    if pack is None or pack not in context.library.by_id:
        return None
    return context.library.by_id[pack].quests.get(local)


def _route(context: RuleContext, qualified: str) -> Route | None:
    """Look up a route definition by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The id.

    Returns
    -------
    Route or None
        The definition, or None if it names nothing.
    """
    pack, local = split(qualified)
    if pack is None or pack not in context.library.by_id:
        return None
    return context.library.by_id[pack].routes.get(local)
