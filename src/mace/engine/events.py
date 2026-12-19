"""Events: everything the engine has to say, in the order it happened.

A front-end's whole job is turning these into characters or pixels. The CLI
prints `narrate` and waits on `pause`; the browser will animate the same event.
Neither reaches into engine state to find out what happened, which is what lets
one engine drive a terminal, a browser, and eventually a server.

Every event renders to a plain JSON-safe record, because the golden replay
tests compare recorded event streams and a second implementation of this engine
has to be able to produce the same ones.
See docs/02-architecture.md § Boundary 3.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

__all__ = [
    "CharacterCreated",
    "ChoiceOffered",
    "ChoicesOffered",
    "CombatBegan",
    "CombatEnded",
    "CombatModeChanged",
    "CombatResolved",
    "CombatStateChanged",
    "CombatRouted",
    "CombatTell",
    "CraftChoose",
    "CraftFailed",
    "CraftThought",
    "CraftingHelpChanged",
    "CraftMade",
    "CraftRefused",
    "EncounterFired",
    "EntityExpired",
    "EntityPlaced",
    "EntityRemoved",
    "Event",
    "FlagChanged",
    "GameOver",
    "Haggled",
    "NewsHeard",
    "PricesShocked",
    "LocationRevealed",
    "InventoryChanged",
    "ItemWornOut",
    "Moved",
    "Narrated",
    "QuestUpdated",
    "RecipeLearned",
    "RestEnded",
    "RestInterrupted",
    "ResponseOffered",
    "RouteChanged",
    "RuleFailed",
    "SceneEntered",
    "StallOpened",
    "Traded",
    "TravelInterrupted",
    "TravelLeg",
    "StatChanged",
    "MaxRaised",
    "NeedChanged",
    "SpeedChanged",
    "TimePassed",
    "Unsupported",
    "VariableChanged",
    "WorldEvent",
    "FrontMoved",
    "WeatherChanged",
    "WorldStatus",
    "records",
]


@dataclass(frozen=True, slots=True)
class Event:
    """Base class for everything the engine emits."""

    kind: ClassVar[str] = "event"

    def payload(self) -> dict[str, Any]:
        """The event's fields, without its kind.

        Returns
        -------
        dict
            JSON-safe values.
        """
        return {}

    def record(self) -> dict[str, Any]:
        """The event as it appears in a golden file.

        Returns
        -------
        dict
            The kind, then the payload.
        """
        return {"kind": self.kind, **self.payload()}

    def wire(self) -> dict[str, Any]:
        """The event as a front-end receives it.

        Returns
        -------
        dict
            The same as `record` unless an event has presentation-only fields
            the golden files should not pin (see `ChoiceOffered.item`).
        """
        return self.record()


@dataclass(frozen=True, slots=True)
class CharacterCreated(Event):
    """The protagonist was made before the first tick.

    Emitted only when the player answered something — a game that offers
    neither backgrounds nor creation points opens on its first line of prose,
    the way it always did.

    Attributes
    ----------
    background : str or None
        The qualified background chosen.
    spend : dict
        Stat name to creation points put into it.
    """

    kind: ClassVar[str] = "character.created"
    background: str | None = None
    spend: Mapping[str, int] = field(default_factory=dict)

    def payload(self) -> dict[str, Any]:
        return {
            "background": self.background,
            "spend": {name: self.spend[name] for name in sorted(self.spend)},
        }


@dataclass(frozen=True, slots=True)
class Narrated(Event):
    """A line of prose.

    Attributes
    ----------
    text : str
        What the player reads.
    pause : bool
        Whether the front-end waits before going on. Where the beats fall is
        the author's call; how to wait is the front-end's.
    role : str
        What kind of line this is, for a front-end that wants to read
        differently from a place being named than from someone speaking:
        `location` (a place's own name), `description` (what it looks
        like), `introduction` (the game's opening), or `say` — everything
        else, the majority case, and the default. Not a style hint; a front
        end is free to render every role identically.
    """

    kind: ClassVar[str] = "narrate"
    text: str
    pause: bool = False
    role: str = "say"

    def payload(self) -> dict[str, Any]:
        return {"text": self.text, "pause": self.pause, "role": self.role}


@dataclass(frozen=True, slots=True)
class ChoiceOffered:
    """One option in a `choices` event.

    Attributes
    ----------
    prompt : str
        The option text.
    available : bool
        Whether it can be taken.
    hint : str or None
        Why not, when it cannot.
    item : tuple of str, or None
        `(kind, item id)` when the option is about something carried: kind is
        `use`, `equip` or `unequip`. A front-end with a pack leaves these out
        of its story menu and offers them there; the engine keeps offering
        them because a terminal has no pack.
    """

    prompt: str
    available: bool = True
    hint: str | None = None
    item: tuple[str, str] | None = None

    def record(self) -> dict[str, Any]:
        """The option as it appears in a golden file.

        Returns
        -------
        dict
            JSON-safe values. The item mark is presentation, not simulation,
            and is left out; `wire` carries it.
        """
        return {"prompt": self.prompt, "available": self.available, "hint": self.hint}

    def wire(self) -> dict[str, Any]:
        """The option as a front-end receives it.

        Returns
        -------
        dict
            `record`, plus `item: {kind, id}` when the option is about
            something carried.
        """
        found = self.record()
        if self.item is not None:
            found["item"] = {"kind": self.item[0], "id": self.item[1]}
        return found


@dataclass(frozen=True, slots=True)
class ChoicesOffered(Event):
    """The game is waiting for the player to pick something.

    Attributes
    ----------
    scene : str
        The qualified id of the scene offering them.
    options : tuple of ChoiceOffered
        The options, in presentation order. The index into this tuple is what
        a `Choose` action names.
    """

    kind: ClassVar[str] = "choices"
    scene: str
    options: tuple[ChoiceOffered, ...] = ()

    def payload(self) -> dict[str, Any]:
        return {
            "scene": self.scene,
            "options": [option.record() for option in self.options],
        }

    def wire(self) -> dict[str, Any]:
        """The event as a front-end receives it.

        Returns
        -------
        dict
            `record`, with each option's item mark added where it has one.
        """
        return {
            "kind": self.kind,
            "scene": self.scene,
            "options": [option.wire() for option in self.options],
        }


@dataclass(frozen=True, slots=True)
class SceneEntered(Event):
    """A scene began.

    Attributes
    ----------
    scene : str
        Its qualified id.
    """

    kind: ClassVar[str] = "scene.entered"
    scene: str

    def payload(self) -> dict[str, Any]:
        return {"scene": self.scene}


@dataclass(frozen=True, slots=True)
class Moved(Event):
    """The player is somewhere else.

    Attributes
    ----------
    origin : str or None
        Where they were.
    destination : str
        Where they are.
    route : str or None
        The route travelled, if they walked rather than were moved.
    ticks : int
        How long it took.
    """

    kind: ClassVar[str] = "moved"
    origin: str | None
    destination: str
    route: str | None = None
    ticks: int = 0

    def payload(self) -> dict[str, Any]:
        return {
            "from": self.origin,
            "to": self.destination,
            "route": self.route,
            "ticks": self.ticks,
        }


@dataclass(frozen=True, slots=True)
class EncounterFired(Event):
    """Something happened on the road, or in a room the player lingered in.

    Emitted before whatever it turned into — the scene, or the fight — so a
    debug overlay can show the roll next to its consequence. A player-facing
    front-end has no reason to render this at all: the encounter *is* the
    scene that follows.

    Attributes
    ----------
    table : str
        Qualified id of the table that produced it.
    entry : str
        The entry's id.
    chance : float
        The effective chance it was rolled against, after anti-clumping.
    where : str or None
        Qualified id of the location or route it happened on.
    """

    kind: ClassVar[str] = "encounter"
    table: str
    entry: str
    chance: float = 0.0
    where: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "table": self.table,
            "entry": self.entry,
            "chance": self.chance,
            "where": self.where,
        }


@dataclass(frozen=True, slots=True)
class TravelLeg(Event):
    """One stretch of a journey went by.

    Attributes
    ----------
    route : str
        Qualified route id.
    leg : int
        Which leg of the road this was, counting from one.
    of : int
        How many legs the road has, before weather lengthens it.
    waypoint : str or None
        A place reached on this leg, if one was.
    text : str or None
        A line of road flavor, chosen for the hour and the weather.
    time : str or None
        The wall-clock time (`HH:MM`) at the end of the leg, so repeated legs
        read as the road going by.
    """

    kind: ClassVar[str] = "travel.leg"
    route: str
    leg: int
    of: int
    waypoint: str | None = None
    text: str | None = None
    time: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "leg": self.leg,
            "of": self.of,
            "waypoint": self.waypoint,
            "text": self.text,
            "time": self.time,
        }


@dataclass(frozen=True, slots=True)
class RestInterrupted(Event):
    """A rest until morning was cut short by something turning against you.

    The events of the tick that did it come first, as usual. The engine says
    *why* as a code; the words ("You wake shivering: the fire is out.") are a
    front-end's.

    Attributes
    ----------
    reason : str
        Why. `hurt` (the vital pool took damage), `exposure` (exposure began to
        bite), `protection` (a fire or roof here stopped keeping the weather
        off), `weather` (a hazard now gets through with at least half its weight),
        `hunger` or `thirst` (that need entered band 3, where it starts to
        hurt), `encounter`, `scene` (something is asking the player a question), or
        `ended` (the game is over). A world event wakes the sleeper only
        through what it does, never by announcing itself.
    tick : int
        The tick it happened on.
    slept : int
        How many ticks of the rest had passed.
    detail : str or None
        What it was, where there is a name for it: the source of protection
        that failed, or the weather that came in.
    """

    kind: ClassVar[str] = "rest.interrupted"
    reason: str
    tick: int
    slept: int = 0
    detail: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "tick": self.tick,
            "slept": self.slept,
            "detail": self.detail,
        }


@dataclass(frozen=True, slots=True)
class RestEnded(Event):
    """A rest ran its course and the day part it was waiting for began.

    Attributes
    ----------
    reason : str
        The day part reached (`dawn`).
    tick : int
        The tick it began on.
    slept : int
        How many ticks the rest took.
    """

    kind: ClassVar[str] = "rest.ended"
    reason: str
    tick: int
    slept: int = 0

    def payload(self) -> dict[str, Any]:
        return {"reason": self.reason, "tick": self.tick, "slept": self.slept}


@dataclass(frozen=True, slots=True)
class TravelInterrupted(Event):
    """A journey stopped partway, and can be carried on later.

    Attributes
    ----------
    route : str
        Qualified route id.
    at : str
        Where the player is now — the waypoint they were stopped at.
    destination : str
        Where they were going.
    remaining : float
        How much road is left, in route ticks.
    reason : str or None
        What stopped them.
    """

    kind: ClassVar[str] = "travel.interrupted"
    route: str
    at: str
    destination: str
    remaining: float = 0.0
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "at": self.at,
            "destination": self.destination,
            "remaining": self.remaining,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class TimePassed(Event):
    """The world clock moved.

    Attributes
    ----------
    tick : int
        The new tick.
    day : int
        Which day that is.
    day_part : str
        Which part of it.
    season : str
        Which season the calendar says it is.
    elapsed : int
        How many ticks passed.
    minutes : int
        How much world time that was, in minutes — what a tick is worth is the
        game's decision, so a front-end saying "an hour passes" cannot work it
        out for itself.
    """

    kind: ClassVar[str] = "world.time"
    tick: int
    day: int
    day_part: str
    season: str = ""
    elapsed: int = 0
    minutes: int = 0

    def payload(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "day": self.day,
            "dayPart": self.day_part,
            "season": self.season,
            "elapsed": self.elapsed,
            "minutes": self.minutes,
        }


@dataclass(frozen=True, slots=True)
class FrontMoved(Event):
    """A weather system formed, crossed into a region, or died.

    Mostly for the map view and for debugging: the *player's* experience of a
    front is the omen it throws ahead of itself and the weather it brings, not
    a notification that one exists. A front-end that shows this as a message
    has misread the whole layer.

    Attributes
    ----------
    front : str
        The front's session id.
    definition : str
        Qualified id of the front's content definition.
    phase : str
        `formed`, `moved`, or `faded`.
    at : str
        The region it is over.
    ahead : str or None
        The region it is heading for.
    intensity : float
        0 to 1, decaying with age.
    """

    kind: ClassVar[str] = "weather.front"
    front: str
    definition: str
    phase: str = "formed"
    at: str = ""
    ahead: str | None = None
    intensity: float = 0.0

    def payload(self) -> dict[str, Any]:
        return {
            "front": self.front,
            "definition": self.definition,
            "phase": self.phase,
            "at": self.at,
            "ahead": self.ahead,
            "intensity": self.intensity,
        }


@dataclass(frozen=True, slots=True)
class WeatherChanged(Event):
    """The sky over a region started doing something else.

    Emitted when the condition changes, never every tick. Weather that is
    doing what it was doing is not news, and a front-end that had to filter
    a message a tick would end up inventing this rule for itself.

    Attributes
    ----------
    region : str
        The region's qualified id.
    condition : str
        The new condition's qualified id.
    name : str
        What to call it — "light snow".
    intensity : float
        0 to 1.
    tags : tuple of str
        `wet`, `cold`, `dark`.
    visibility : float
        0 to 1, the multiplier on the day part's light.
    temperature : float or None
        Now, at this region's elevation.
    temperature_unit : str
        The scale `temperature` is written in — `"celsius"` or `"fahrenheit"`,
        the governing climate's own `temperatureUnit`.
    text : str or None
        The condition's own line, when the author wrote one.
    """

    kind: ClassVar[str] = "weather.changed"
    region: str
    condition: str
    name: str = ""
    intensity: float = 0.0
    tags: tuple[str, ...] = ()
    visibility: float = 1.0
    temperature: float | None = None
    temperature_unit: str = "celsius"
    text: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "region": self.region,
            "condition": self.condition,
            "name": self.name,
            "intensity": self.intensity,
            "tags": list(self.tags),
            "visibility": self.visibility,
            "temperature": self.temperature,
            "temperatureUnit": self.temperature_unit,
            "text": self.text,
        }


@dataclass(frozen=True, slots=True)
class WorldStatus(Event):
    """Where and when the player is, for a status line.

    The one event that is a projection rather than a happening. A front-end
    needs to render `Day 3 · dusk · Fenmoor · light rain` somewhere permanent,
    and the alternative — letting the UI reach into engine state for it — is
    the boundary this whole event protocol exists to hold. It is emitted after
    every action, so the line is never stale.

    Attributes
    ----------
    tick : int
        World time.
    day : int
        Which day.
    day_part : str
        Which part of it.
    season : str
        Which season.
    time : str
        The wall-clock reading.
    location : str or None
        Qualified id of where the player is.
    place : str
        What that place is called.
    region : str or None
        Qualified id of the region it is in.
    weather : str or None
        Qualified id of the condition in force.
    sky : str
        What to call the weather. Empty where there is none.
    temperature : float or None
        Now.
    temperature_unit : str
        The scale `temperature` is written in — `"celsius"` or `"fahrenheit"`,
        the governing climate's own `temperatureUnit`.
    light : float
        The day part's light after the weather has had its share, 0 to 1.
    indoors : bool
        Whether the player is under a roof.
    exposure : float
        0 to 1. What standing out in it has cost the player so far. A number
        here rather than a word on purpose: how to say it is the front-end's
        business, and the player should never see the number itself.
    """

    kind: ClassVar[str] = "world.status"
    tick: int
    day: int
    day_part: str
    season: str
    time: str
    location: str | None = None
    place: str = ""
    region: str | None = None
    weather: str | None = None
    sky: str = ""
    temperature: float | None = None
    temperature_unit: str = "celsius"
    light: float = 1.0
    indoors: bool = False
    exposure: float = 0.0

    def payload(self) -> dict[str, Any]:
        return {
            "tick": self.tick,
            "day": self.day,
            "dayPart": self.day_part,
            "season": self.season,
            "time": self.time,
            "location": self.location,
            "place": self.place,
            "region": self.region,
            "weather": self.weather,
            "sky": self.sky,
            "temperature": self.temperature,
            "temperatureUnit": self.temperature_unit,
            "light": self.light,
            "indoors": self.indoors,
            "exposure": self.exposure,
        }


@dataclass(frozen=True, slots=True)
class StatChanged(Event):
    """A stat or pool moved.

    Attributes
    ----------
    actor : str
        The entity's instance id.
    stat : str
        Which stat.
    delta : float
        How much it moved, after clamping — so a heal that overflows reports
        what actually happened rather than what was asked for.
    value : float
        Where it ended up.
    reason : str or None
        What did it, for the front-end to show.
    """

    kind: ClassVar[str] = "stat.changed"
    actor: str
    stat: str
    delta: float
    value: float
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "actor": self.actor,
            "stat": self.stat,
            "delta": self.delta,
            "value": self.value,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class NeedChanged(Event):
    """Hunger or thirst crossed into another band, either way.

    Never per tick: a need that is climbing inside one band is not news. The
    engine says which band as a number; the words ("peckish", "starving") are
    a front-end's.

    Attributes
    ----------
    need : str
        `hunger` or `thirst`.
    band : int
        The band it is in now, 0 to 3.
    from_band : int
        The band it was in.
    reason : str or None
        What moved it, when an `adjustNeed` effect named a reason.
    """

    kind: ClassVar[str] = "need.changed"
    need: str
    band: int
    from_band: int
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        shown: dict[str, Any] = {
            "need": self.need,
            "band": self.band,
            "from": self.from_band,
        }
        if self.reason is not None:
            shown["reason"] = self.reason
        return shown


@dataclass(frozen=True, slots=True)
class MaxRaised(Event):
    """A stat's ceiling grew, permanently, for this playthrough.

    Distinct from `StatChanged`, which is about the current value moving —
    this is about how far it can move. Content decides what earns it; the
    engine only reports that it happened.

    Attributes
    ----------
    actor : str
        The entity's instance id.
    stat : str
        Which stat.
    amount : float
        How much the ceiling grew by.
    max : float
        Where the ceiling stands now.
    """

    kind: ClassVar[str] = "stat.max-raised"
    actor: str
    stat: str
    amount: float
    max: float

    def payload(self) -> dict[str, Any]:
        return {
            "actor": self.actor,
            "stat": self.stat,
            "amount": self.amount,
            "max": self.max,
        }


@dataclass(frozen=True, slots=True)
class SpeedChanged(Event):
    """The reflex clock's playback speed changed, from here on.

    Only what comes after this point in the log runs at the new speed — an
    exchange already resolved keeps the window it was actually answered
    inside, the same way a stat change from three ticks ago does not
    retroactively change what an old choice cost
    (docs/10-clients-and-interface.md § Accessibility).

    Attributes
    ----------
    time_pressure : float
        The new multiplier. 1.0 is the fight as written, 2.0 plays it twice
        as fast, 0.5 plays it at half speed.
    """

    kind: ClassVar[str] = "settings.speed-changed"
    time_pressure: float

    def payload(self) -> dict[str, Any]:
        return {"timePressure": self.time_pressure}


@dataclass(frozen=True, slots=True)
class CombatModeChanged(Event):
    """How combat is played changed, from the next fight on.

    Never touches a fight already under way — `ChangeCombatMode` is refused
    mid-fight, the same as every action but `look`.

    Attributes
    ----------
    combat_mode : str or None
        `reflex`, `tactical`, or `auto`. `None` hands the choice back to the
        game's own `game.rules.combatMode` default.
    """

    kind: ClassVar[str] = "settings.combat-mode-changed"
    combat_mode: str | None

    def payload(self) -> dict[str, Any]:
        return {"combatMode": self.combat_mode}


@dataclass(frozen=True, slots=True)
class InventoryChanged(Event):
    """Something was gained or lost.

    Attributes
    ----------
    actor : str
        The entity's instance id.
    item : str
        The item's qualified content id.
    delta : int
        How many were gained, or lost as a negative.
    quantity : int
        How many are held now.
    """

    kind: ClassVar[str] = "inventory.changed"
    actor: str
    item: str
    delta: int
    quantity: int

    def payload(self) -> dict[str, Any]:
        return {
            "actor": self.actor,
            "item": self.item,
            "delta": self.delta,
            "quantity": self.quantity,
        }


@dataclass(frozen=True, slots=True)
class CraftMade(Event):
    """Something was made, by trying it or by remaking it.

    Attributes
    ----------
    recipe : str
        The qualified recipe id.
    name : str
        The recipe's name, carried so a front-end need not look it up.
    used : tuple of dict
        What was consumed: `{item, qty}` rows, in the order the recipe lists
        its parts. Tools that are kept are not here.
    made : tuple of dict
        What appeared in the pack: `{item, qty}` rows.
    first_time : bool
        Whether this is how the player came to know the recipe.
    """

    kind: ClassVar[str] = "craft.made"
    recipe: str
    name: str
    used: tuple[Mapping[str, Any], ...]
    made: tuple[Mapping[str, Any], ...]
    first_time: bool

    def payload(self) -> dict[str, Any]:
        return {
            "recipe": self.recipe,
            "name": self.name,
            "used": [dict(row) for row in self.used],
            "made": [dict(row) for row in self.made],
            "firstTime": self.first_time,
        }


@dataclass(frozen=True, slots=True)
class CraftChoose(Event):
    """More than one recipe fits what was selected: the player must say which.

    Nothing has happened and no time has passed. The front-end shows the
    options and sends the `Craft` again with the `choice` the player made.

    Attributes
    ----------
    options : tuple of dict
        One per recipe whose roles the selection fills, in content order and
        whether or not the player carries enough: `{index, verb?, prompt?, n?}`.
        `verb` is the name of the recipe's verb and `prompt` the verb's longer
        phrasing, each left out when there is none. `n`, counting from 1, is
        present only on options with the same verb and prompt (or none), so a
        front-end can tell them apart ("Lash (one way)", "Lash (another way)").
        Never the recipe's id or name, which would give away something
        undiscovered.
    """

    kind: ClassVar[str] = "craft.choose"
    options: tuple[Mapping[str, Any], ...]

    def payload(self) -> dict[str, Any]:
        return {"options": [dict(one) for one in self.options]}


@dataclass(frozen=True, slots=True)
class CraftFailed(Event):
    """An attempt did not work, and cost its time.

    Either nothing matched, or a recipe matched and the moment or the dice
    were against it, or a near miss or a craft fallback answered. What was
    said is a separate `say` event.

    Attributes
    ----------
    using : tuple of str
        The qualified ids of what was used, sorted: what was selected for a
        Craft, what Make chose for a Make.
    targets : tuple of str
        The qualified ids of what was worked on, likewise.
    lost : tuple of dict
        What the attempt used up: `{item, qty}` rows. Left as an empty list
        when nothing was.
    recipe : str or None
        The recipe, when the attempt was at a recipe that matched or was being
        made. Left out of the payload when None.
    made : tuple of dict
        What a craft fallback made: `{item, qty}` or `{place, qty}` rows. Left
        out of the payload when empty.
    warmth : mapping or None
        The engine's "warmer or colder" answer to a guess that matched nothing
        the author wrote for, under `guided` and `open` help only:
        `{kind, part?}` where `kind` is `closer` (with `part`, the label of
        the first thing still missing), `swapped` or `extra`. Data only; the
        front-end phrases it. Left out of the payload when None.
    """

    kind: ClassVar[str] = "craft.failed"
    using: tuple[str, ...]
    targets: tuple[str, ...]
    lost: tuple[Mapping[str, Any], ...] = ()
    recipe: str | None = None
    made: tuple[Mapping[str, Any], ...] = ()
    warmth: Mapping[str, Any] | None = None

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "using": list(self.using),
            "targets": list(self.targets),
            "lost": [dict(row) for row in self.lost],
        }
        if self.recipe is not None:
            found["recipe"] = self.recipe
        if self.made:
            found["made"] = [dict(row) for row in self.made]
        if self.warmth is not None:
            found["warmth"] = dict(self.warmth)
        return found


@dataclass(frozen=True, slots=True)
class CraftThought(Event):
    """The player sat and thought about what they could make.

    Carries data only: the front-end phrases it ("There are two things here
    you haven't thought of yet", "The vine keeps catching your eye").

    Attributes
    ----------
    count : int
        How many things not yet discovered could be made with what is at hand.
    part : str or None
        The qualified id of a thing at hand that is part of one of them, from
        the second think on and only at `guided` or `open` help.
    name : str or None
        Its name.
    role : str or None
        `using` or `target`: which side of the recipe the thing named by `part` is
        on, so a front-end can say "use the X on something" or "use something
        on the X".
    hint : str or None
        What to do with it: the recipe's `hint` or the verb's `prompt`, from
        the third think on.
    hint_from : str or None
        `recipe`, `verb`, or `generic` when the recipe offers neither and the
        front-end phrases the hint from `role` and `name`.
    lacking : str or None
        When a quest stage aims somewhere and nothing leading toward it can be
        made yet: the label (never the item's name) of the first part not at
        hand of the nearest recipe that leads toward the aim.
    toward : str or None
        The name of the recipe a current quest stage aims at, when the thing
        named by `part` is for making something that leads toward it (not when
        the chosen recipe is the aim itself). Only ever an aim: the story has told
        the player about it already.
    """

    kind: ClassVar[str] = "craft.thought"
    count: int
    part: str | None = None
    name: str | None = None
    role: str | None = None
    hint: str | None = None
    hint_from: str | None = None
    toward: str | None = None
    lacking: str | None = None

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {"count": self.count}
        if self.part is not None:
            found["part"] = self.part
            found["name"] = self.name
            found["role"] = self.role
        if self.hint_from is not None:
            if self.hint is not None:
                found["hint"] = self.hint
            found["hintFrom"] = self.hint_from
        if self.toward is not None:
            found["toward"] = self.toward
        if self.lacking is not None:
            found["lacking"] = self.lacking
        return found


@dataclass(frozen=True, slots=True)
class CraftingHelpChanged(Event):
    """How much the game helps at the Workbench changed.

    Attributes
    ----------
    level : str or None
        `strict`, `guided`, or `open`. `None` hands the choice back to the
        game's own `game.rules.crafting.help`.
    """

    kind: ClassVar[str] = "settings.crafting-help-changed"
    level: str | None

    def payload(self) -> dict[str, Any]:
        return {"level": self.level}


@dataclass(frozen=True, slots=True)
class CraftRefused(Event):
    """An attempt was turned down before anything happened: no time, no loss.

    Attributes
    ----------
    reason : str
        Why, in the player's terms: what the engine itself found wanting, such
        as too few of something, a missing part, or a guess already made.
    recipe : str or None
        The recipe, when the refusal was a `Make`.
    """

    kind: ClassVar[str] = "craft.refused"
    reason: str
    recipe: str | None = None

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {"reason": self.reason}
        if self.recipe is not None:
            found["recipe"] = self.recipe
        return found


@dataclass(frozen=True, slots=True)
class RecipeLearned(Event):
    """The player came to know how to make something.

    Attributes
    ----------
    recipe : str
        The qualified recipe id.
    name : str
        The recipe's name.
    """

    kind: ClassVar[str] = "recipe.learned"
    recipe: str
    name: str

    def payload(self) -> dict[str, Any]:
        return {"recipe": self.recipe, "name": self.name}


@dataclass(frozen=True, slots=True)
class EntityExpired(Event):
    """An entity's lifespan ran out.

    Says what happened and nothing more: a content `lifespan.say` is a
    separate `say` event, and only when the player is there to see it.

    Attributes
    ----------
    entity : str
        The instance that ran out.
    definition : str
        Its qualified definition id.
    becomes : str or None
        The qualified definition that took its place, if any.
    at : str or None
        The location it was at.
    """

    kind: ClassVar[str] = "entity.expired"
    entity: str
    definition: str
    becomes: str | None = None
    at: str | None = None

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {"entity": self.entity, "definition": self.definition}
        if self.becomes is not None:
            found["becomes"] = self.becomes
        if self.at is not None:
            found["at"] = self.at
        return found


@dataclass(frozen=True, slots=True)
class EntityPlaced(Event):
    """An entity instance was set down in the world.

    By a recipe's `place` output, the `place` effect, or the replacement half
    of `replaceEntity`.

    Attributes
    ----------
    entity : str
        The qualified definition.
    instance : str
        The new instance's id.
    at : str or None
        The location it stands at.
    """

    kind: ClassVar[str] = "entity.placed"
    entity: str
    instance: str
    at: str | None = None

    def payload(self) -> dict[str, Any]:
        return {"entity": self.entity, "instance": self.instance, "at": self.at}


@dataclass(frozen=True, slots=True)
class EntityRemoved(Event):
    """An entity instance left the world.

    Not for a lifespan running out, which is `entity.expired`.

    Attributes
    ----------
    entity : str
        The qualified definition.
    instance : str
        The instance that went.
    at : str or None
        Where it stood.
    why : str
        `removed` by an effect, `replaced` by `replaceEntity`, or `consumed`
        by a recipe that used it up.
    """

    kind: ClassVar[str] = "entity.removed"
    entity: str
    instance: str
    at: str | None = None
    why: str = "removed"

    def payload(self) -> dict[str, Any]:
        return {
            "entity": self.entity,
            "instance": self.instance,
            "at": self.at,
            "why": self.why,
        }


@dataclass(frozen=True, slots=True)
class ItemWornOut(Event):
    """A tool's last use was spent, and the copy is gone.

    Attributes
    ----------
    item : str
        The qualified item id.
    """

    kind: ClassVar[str] = "item.wornOut"
    item: str

    def payload(self) -> dict[str, Any]:
        return {"item": self.item}


@dataclass(frozen=True, slots=True)
class StallOpened(Event):
    """A merchant laid its prices out.

    Carries the whole price list rather than a reference to one, because a
    price is a fact about a moment: what the shelf held when the player asked.
    A front-end that went and looked it up again a second later would be
    drawing a different market from the one the player is standing in.

    Attributes
    ----------
    merchant : str
        The merchant's instance id — what a `trade` action is addressed to.
    name : str
        What to call them. Carried rather than looked up, because resolving an
        instance id to a name is reaching into state, which is the one thing a
        front-end may not do.
    market : str
        Qualified market id. Empty for a caravan, which deals for nowhere.
    mobile : bool
        Whether this is a caravan carrying its own prices.
    currency : str
        Qualified item id trade is settled in.
    purse : int or None
        What the merchant can pay out. None is bottomless — a stall backed by
        a whole town is not somebody whose pockets can be emptied.
    goods : tuple of dict
        One row per good: id, name, unit prices, shelf, and what the player
        already carries.
    """

    kind: ClassVar[str] = "trade.stall"
    merchant: str
    market: str
    currency: str
    name: str = ""
    mobile: bool = False
    purse: int | None = None
    goods: tuple[Mapping[str, Any], ...] = ()

    def payload(self) -> dict[str, Any]:
        return {
            "merchant": self.merchant,
            "name": self.name,
            "market": self.market,
            "mobile": self.mobile,
            "currency": self.currency,
            "purse": self.purse,
            "goods": [dict(row) for row in self.goods],
        }


@dataclass(frozen=True, slots=True)
class Haggled(Event):
    """The player pushed on a price, and something came of it.

    Attributes
    ----------
    merchant : str
        The merchant's instance id.
    name : str
        What to call them.
    result : {'gave', 'held', 'soured'}
        Which of the three things happened.
    swing : float
        How far the bill has been moved in the player's favour. Negative
        after a souring.
    pushes : int
        How many times the player has pressed.
    leverage : bool
        Whether they had a better price elsewhere to point at, and did.
    """

    kind: ClassVar[str] = "trade.haggled"
    merchant: str
    name: str
    result: str
    swing: float
    pushes: int
    leverage: bool = False

    def payload(self) -> dict[str, Any]:
        return {
            "merchant": self.merchant,
            "name": self.name,
            "result": self.result,
            "swing": round(self.swing, 4),
            "pushes": self.pushes,
            "leverage": self.leverage,
        }


@dataclass(frozen=True, slots=True)
class Traded(Event):
    """Goods and coin changed hands.

    The `inventory.changed` events beside this one say what moved; this says
    what the deal *was*, which is the thing a journal or a ledger wants and
    cannot reconstruct from two stack sizes.

    Attributes
    ----------
    merchant : str
        The merchant's instance id.
    market : str
        Qualified market id.
    good : str
        Qualified good id.
    item : str
        Qualified item id.
    qty : int
        Units, always positive.
    sell : bool
        Whether the player was the one handing goods over.
    coin : int
        Whole currency that changed hands.
    """

    kind: ClassVar[str] = "trade.done"
    merchant: str
    market: str
    good: str
    item: str
    qty: int
    sell: bool
    coin: int

    def payload(self) -> dict[str, Any]:
        return {
            "merchant": self.merchant,
            "market": self.market,
            "good": self.good,
            "item": self.item,
            "qty": self.qty,
            "sell": self.sell,
            "coin": self.coin,
        }


@dataclass(frozen=True, slots=True)
class FlagChanged(Event):
    """A flag was raised or cleared.

    Attributes
    ----------
    entity : str
        The entity's instance id.
    flag : str
        Which flag.
    value : bool
        Its new value.
    """

    kind: ClassVar[str] = "flag.changed"
    entity: str
    flag: str
    value: bool

    def payload(self) -> dict[str, Any]:
        return {"entity": self.entity, "flag": self.flag, "value": self.value}


@dataclass(frozen=True, slots=True)
class VariableChanged(Event):
    """A game variable was set.

    Attributes
    ----------
    name : str
        The variable.
    value : object
        Its new value.
    """

    kind: ClassVar[str] = "var.changed"
    name: str
    value: Any

    def payload(self) -> dict[str, Any]:
        return {"name": self.name, "value": self.value}


@dataclass(frozen=True, slots=True)
class LocationRevealed(Event):
    """A place the player did not know about is now on the map.

    Attributes
    ----------
    location : str
        Its qualified id.
    """

    kind: ClassVar[str] = "location.revealed"
    location: str

    def payload(self) -> dict[str, Any]:
        return {"location": self.location}


@dataclass(frozen=True, slots=True)
class RouteChanged(Event):
    """A road closed, reopened, or got longer.

    The aftermath of a world event is what separates it from a weather
    condition: a landslide that shuts a pass for the rest of the game leaves
    the map permanently different, and the map view has to know.

    Attributes
    ----------
    route : str
        Qualified route id.
    closed : bool
        Whether it is shut.
    ticks : int or None
        Its length now, if something changed it.
    reason : str or None
        What to tell a player who tries it.
    """

    kind: ClassVar[str] = "route.changed"
    route: str
    closed: bool = False
    ticks: int | None = None
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "closed": self.closed,
            "ticks": self.ticks,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class PricesShocked(Event):
    """Something has moved what a class of goods is worth, somewhere.

    A front-end has no reason to render this as prose — the merchant's own
    remark is where a player hears about it, and the price itself is where
    they feel it. It exists so a debug overlay, a journal, and a second
    implementation of this engine can all see the same world changing.

    Attributes
    ----------
    region, market : str or None
        Qualified ids narrowing where it landed.
    category, good : str or None
        What it landed on.
    mult : float
        What it does to a price at its peak.
    ticks : int
        How long it takes to fade to nothing.
    reason : str or None
        What to call it.
    """

    kind: ClassVar[str] = "market.shocked"
    mult: float
    ticks: int
    region: str | None = None
    market: str | None = None
    category: str | None = None
    good: str | None = None
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "region": self.region,
            "market": self.market,
            "category": self.category,
            "good": self.good,
            "mult": self.mult,
            "ticks": self.ticks,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class QuestUpdated(Event):
    """A quest started, advanced, finished, or failed.

    Attributes
    ----------
    quest : str
        Its qualified id.
    status : str
        `hidden`, `active`, `complete`, or `failed`.
    stage : str or None
        The current stage.
    journal : str or None
        What to write in the journal.
    """

    kind: ClassVar[str] = "quest.updated"
    quest: str
    status: str
    stage: str | None = None
    journal: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "quest": self.quest,
            "status": self.status,
            "stage": self.stage,
            "journal": self.journal,
        }


@dataclass(frozen=True, slots=True)
class WorldEvent(Event):
    """A world event moved through one beat of its life.

    The narration that comes with it arrives as ordinary `narrate` events, on
    purpose. An omen surfaced as a system message is not an omen; there is no
    pressure bar, and the player should never see a number. This event is for
    the map, the journal, and the debug overlay.

    Attributes
    ----------
    event : str
        Qualified id of the event.
    phase : str
        `building`, `omen`, `imminent`, `onset`, or `aftermath`.
    region : str or None
        Where it happened.
    visible : bool
        Whether the player was somewhere they would have noticed.
    """

    kind: ClassVar[str] = "world.event"
    event: str
    phase: str
    region: str | None = None
    visible: bool = True

    def payload(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "phase": self.phase,
            "region": self.region,
            "visible": self.visible,
        }


@dataclass(frozen=True, slots=True)
class NewsHeard(Event):
    """Something that happened out of sight has reached the player.

    News carries its age, because a rumour three days old and two regions away
    should arrive imperfect — which is free atmosphere and makes the player's
    information feel like a medieval world's rather than like a notification.

    Attributes
    ----------
    event : str
        Qualified id of what happened.
    days_old : int
        How long ago, in days.
    region : str or None
        Where it happened.
    """

    kind: ClassVar[str] = "world.news"
    event: str
    days_old: int = 0
    region: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "daysOld": self.days_old,
            "region": self.region,
        }


# ── Combat ────────────────────────────────────────────────────────────────────
#
# Four events carry a whole fight, and between them they say everything a
# front-end needs without it ever asking the engine what the state is. The CLI
# renders `combat.tell` as a line of text with a keypress deadline; the browser
# renders the same event as a shrinking bar with the sweet zone marked. Same
# event, same engine, same fairness — which is the point of the arrangement.


@dataclass(frozen=True, slots=True)
class CombatBegan(Event):
    """A fight started.

    Attributes
    ----------
    combat : str
        The fight's session id, which also names its random stream.
    mode : str
        `reflex`, `tactical`, or `auto`.
    combatants : tuple of tuple
        Instance id, name, side, profile id, the opening value and cap of
        `game.rules.vitalPool` — the same pool the character sheet already
        shows for the player, published here for everyone in the fight so a
        front-end can draw a monster's hitpoints without inventing a name for
        them — and `reads`: what the player's own familiarity with this
        opponent's profile has earned them, empty for a stranger. `stat.changed`
        carries every update after this; this is only where the bar starts.
    can_flee : bool
        Whether running is allowed at all.
    matrix : tuple of tuple
        Move type to the defense types that beat it, for every attack anyone
        in this fight can throw. Published rather than left for a front-end to
        work out, because the matrix is *content* and a UI that reconstructed
        it would be reconstructing content. It is not a spoiler: a player
        learns the matrix in five minutes and then spends the rest of the game
        learning enemies, which is where the depth is. What a tell withholds
        is which move is coming, not what would beat it.
    vital_pool : str
        Which stat `combatants`' opening values are of. Named once here
        rather than per combatant, since it is one game-wide rule, not a
        per-entity choice.
    """

    kind: ClassVar[str] = "combat.begin"
    combat: str
    mode: str = "tactical"
    combatants: tuple[
        tuple[str, str, str, str, float, float, tuple[str, ...], str, str], ...
    ] = ()
    can_flee: bool = True
    matrix: tuple[tuple[str, tuple[str, ...]], ...] = ()
    vital_pool: str = ""

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "mode": self.mode,
            "combatants": [
                {
                    "actor": actor,
                    "name": name,
                    "side": side,
                    "profile": profile,
                    "vital": {
                        "stat": self.vital_pool,
                        "value": value,
                        "maximum": maximum,
                        "role": "vital",
                    },
                    "reads": list(reads),
                    "description": description or None,
                    "wielding": wielding or None,
                }
                for (
                    actor,
                    name,
                    side,
                    profile,
                    value,
                    maximum,
                    reads,
                    description,
                    wielding,
                ) in self.combatants
            ],
            "canFlee": self.can_flee,
            "matrix": [
                {"type": move, "beatenBy": list(answers)}
                for move, answers in self.matrix
            ],
        }


@dataclass(frozen=True, slots=True)
class CombatTell(Event):
    """Something is winding up, and the defender has `windowMs` to answer.

    The prose is the tell. `type` names the move's type only when the
    telegraph was legible — that is the whole of what a low `tellClarity`
    costs a reader, and a front-end that shows the type regardless has given
    the difficulty dial away.

    Attributes
    ----------
    combat : str
        The fight's session id.
    attacker, defender : str
        Instance ids.
    move : str
        Qualified move id. For the debug overlay; a player-facing UI should
        read the prose instead.
    type : str
        The move's type, or empty when the tell was not legible.
    text : str
        The telegraph, as the player reads it.
    window_ms : int
        How long the defender has, their speed already accounted for.
    clear : bool
        Whether the telegraph was legible.
    distance : float
        Feet between attacker and defender right now, for a front-end that
        wants to show how far the answer's own `moveBy` has to close or open
        (docs/07-combat.md § Range).
    opening : bool
        Not a windup at all: `attacker` is winded, has stopped to catch its
        breath, and the player has an opening (docs/07-combat.md §
        Resources). `text` is the line saying so, `move` and `type` are
        empty, `windowMs` is 0 — there is no clock — and the answers on
        offer are `press` and `recover`.
    """

    kind: ClassVar[str] = "combat.tell"
    combat: str
    attacker: str
    defender: str
    move: str
    type: str = ""
    text: str = ""
    window_ms: int = 0
    clear: bool = True
    distance: float = 0.0
    opening: bool = False

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "attacker": self.attacker,
            "defender": self.defender,
            "move": self.move,
            "type": self.type,
            "text": self.text,
            "windowMs": self.window_ms,
            "clear": self.clear,
            "distance": self.distance,
            "opening": self.opening,
        }


@dataclass(frozen=True, slots=True)
class ResponseOffered(Event):
    """The engine is waiting for the player's answer, and here is what they have.

    The combat counterpart of `choices`, and it exists for the same reason:
    without it a front-end would have to reach into engine state to find out
    what the player can do, which is the boundary this protocol holds. It
    carries stamina and momentum too, because those are the resources being
    managed and a UI has to show them somewhere permanent.

    Attributes
    ----------
    combat : str
        The fight's session id.
    options : tuple of tuple
        Response name and label, in presentation order. A `combat.input`
        action names the response; the label is what to call it. Both, for the
        same reason `choices` carries a prompt: only the engine knows that
        `use:fantasy.core:healing-draught` is called "Healing Draught", and a
        front-end that worked it out would be reading content.
    stamina : float
        What the player has left to spend.
    stamina_max : float
        The ceiling of that pool, so a UI can show it as a fraction.
    costs : tuple of tuple
        One `(cost, regain)` per option, in the same order: the stamina the
        answer would spend, and the stamina `recover` would give back. Both
        are zero for items and equipment. An answer is affordable when
        `stamina >= cost`; an unaffordable one is still pressable (the choice
        is the player's) but staggers: it fails whatever the read and timing.
    momentum : float
        The damage multiplier a streak has earned, 1.0 at rest.
    streak : int
        Consecutive correct reads.
    weapon_range : tuple of float
        `(min, max, sweetMin, sweetMax)` in feet — whatever `strike` reads
        right now, bare hands or a weapon. Published so a front-end can draw
        the band `moveBy` is spent moving inside, the same way `windowMs`
        lets it draw the timing door (docs/07-combat.md § Range).
    foes : tuple of tuple
        One `(actor, stamina, tired, winded)` per opponent still standing:
        its effort pool as a share of its ceiling (1.0 when it has none),
        whether it is below `TIRED_BELOW` of it, and whether it cannot
        afford its cheapest attack. Display only — it is what lets a UI say
        the troll is flagging before it stops to breathe.
    opening : bool
        This is the beat a winded enemy gives the player rather than an
        answer to a windup: the options are `press` and `recover`, and no
        clock runs, in any mode.
    """

    kind: ClassVar[str] = "combat.responses"
    combat: str
    options: tuple[tuple[str, str], ...] = ()
    stamina: float = 0.0
    stamina_max: float = 0.0
    costs: tuple[tuple[float, float], ...] = ()
    momentum: float = 1.0
    streak: int = 0
    weapon_range: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    foes: tuple[tuple[str, float, bool, bool], ...] = ()
    opening: bool = False

    def payload(self) -> dict[str, Any]:
        low, high, sweet_low, sweet_high = self.weapon_range
        return {
            "combat": self.combat,
            "options": [
                {
                    "response": response,
                    "label": label,
                    "cost": cost,
                    "regain": regain,
                    "affordable": self.stamina >= cost,
                }
                for (response, label), (cost, regain) in zip(
                    self.options,
                    self.costs or ((0.0, 0.0),) * len(self.options),
                    strict=True,
                )
            ],
            "stamina": self.stamina,
            "staminaMax": self.stamina_max,
            "momentum": self.momentum,
            "streak": self.streak,
            "weaponRange": {
                "min": low,
                "max": high,
                "sweetMin": sweet_low,
                "sweetMax": sweet_high,
            },
            "foes": [
                {"actor": actor, "stamina": share, "tired": tired, "winded": winded}
                for actor, share, tired, winded in self.foes
            ],
            "opening": self.opening,
        }


@dataclass(frozen=True, slots=True)
class CombatResolved(Event):
    """One exchange resolved, and here is why it went the way it did.

    Every field a front-end needs to say "Clean parry — you read the thrust"
    rather than "-8 hp". Attribution is what turns an outcome into learning,
    and learning is the entire design target.

    Attributes
    ----------
    combat : str
        The fight's session id.
    exchange : int
        Which exchange this was, counting from one.
    attacker, defender : str
        Instance ids.
    move : str
        Qualified id of what was thrown.
    response : str
        What the defender answered with.
    read : str
        `correct` or `wrong`. A staggered answer reads `wrong` (it did not
        answer the move) — `staggered` says why.
    staggered : bool
        The defender chose a defense they could not afford, so it failed
        whatever the read and timing. Outcomes are unchanged by this flag; it
        only explains them.
    needed : float
        The stamina the chosen answer costs; 0 for `recover` and `caught`.
        Set against what `combat.responses` said they had, enough to say
        "Parry needs 8, you had 3".
    result : str
        `counter`, `absorbed`, `glancing`, or `clean`.
    precision : float
        How well it was timed, 0 to 1.
    damage_taken, damage_dealt : float
        What landed, each way.
    critical : bool
        Whether the opening was a critical one.
    momentum : float
        The defender's damage multiplier after this exchange.
    stamina : float
        What the defender has left.
    feint : bool
        Whether the windup meant nothing.
    distance : float
        Feet between attacker and defender after this exchange's `moveBy`
        resolved — the same number `combat.tell` carried before it, updated.
    move_by : float
        Feet the defender actually closed (positive) or opened (negative),
        after their own speed clamped what was asked for.
    opening : bool
        This resolved a winded enemy's opening rather than a windup:
        `response` is `press` (a free hit, `result` `counter`) or `recover`
        (`result` `rest`), `move` is empty, and nothing was taken.
    """

    kind: ClassVar[str] = "combat.resolve"
    combat: str
    exchange: int
    attacker: str
    defender: str
    move: str
    response: str
    read: str = "wrong"
    staggered: bool = False
    needed: float = 0.0
    result: str = "clean"
    precision: float = 0.0
    damage_taken: float = 0.0
    damage_dealt: float = 0.0
    critical: bool = False
    momentum: float = 1.0
    stamina: float = 0.0
    feint: bool = False
    distance: float = 0.0
    move_by: float = 0.0
    opening: bool = False

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "exchange": self.exchange,
            "attacker": self.attacker,
            "defender": self.defender,
            "move": self.move,
            "response": self.response,
            "read": self.read,
            "staggered": self.staggered,
            "needed": self.needed,
            "result": self.result,
            "precision": self.precision,
            "damageTaken": self.damage_taken,
            "damageDealt": self.damage_dealt,
            "critical": self.critical,
            "momentum": self.momentum,
            "stamina": self.stamina,
            "feint": self.feint,
            "distance": self.distance,
            "moveBy": self.move_by,
            "opening": self.opening,
        }


@dataclass(frozen=True, slots=True)
class CombatStateChanged(Event):
    """A fight-scoped state began, fired, or ended on a combatant.

    Attributes
    ----------
    combat : str
        The fight's session id.
    actor : str
        Instance id of whoever has the state.
    state : str
        `obscured`, `warded`, or `hastened`.
    phase : str
        `begin` when it lands (or is refreshed), `trigger` when it did
        something this exchange (an obscured defender's attacker missed), and
        `end` when it lapses or the fight does.
    exchanges : int
        On `begin`, how many exchanges it will last; otherwise 0.
    """

    kind: ClassVar[str] = "combat.state"
    combat: str
    actor: str
    state: str
    phase: str
    exchanges: int = 0

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "actor": self.actor,
            "state": self.state,
            "phase": self.phase,
            "exchanges": self.exchanges,
        }


@dataclass(frozen=True, slots=True)
class CombatRouted(Event):
    """A foe has had enough and is leaving the fight alive.

    Attributes
    ----------
    combat : str
        The fight's session id.
    actor : str
        Instance id of the foe that broke.
    name : str
        Its display name.
    text : str or None
        The profile's `routText`, or None for the front-end's own wording.
    """

    kind: ClassVar[str] = "combat.routed"
    combat: str
    actor: str
    name: str
    text: str | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "actor": self.actor,
            "name": self.name,
            "text": self.text,
        }


@dataclass(frozen=True, slots=True)
class CombatEnded(Event):
    """The fight is over.

    Attributes
    ----------
    combat : str
        The fight's session id.
    outcome : str
        `won`, `lost`, or `fled`.
    exchanges : int
        How many it took. The measure the acceptance test is read off: a
        skilled player finishes a troll in eight where a novice takes
        twenty-five.
    spoils : tuple of tuple
        Qualified item id and quantity taken from the defeated.
    fates : tuple of tuple
        For each enemy, `(actor, name, fate)`: `fell` (defeated), `fled`
        (routed) or `standing` (the fight ended with it still on its feet).
    """

    kind: ClassVar[str] = "combat.end"
    combat: str
    outcome: str
    exchanges: int = 0
    spoils: tuple[tuple[str, int], ...] = ()
    fates: tuple[tuple[str, str, str], ...] = ()

    def payload(self) -> dict[str, Any]:
        return {
            "combat": self.combat,
            "outcome": self.outcome,
            "exchanges": self.exchanges,
            "spoils": [{"item": item, "qty": qty} for item, qty in self.spoils],
            "fates": [
                {"actor": actor, "name": name, "fate": fate}
                for actor, name, fate in self.fates
            ],
        }


@dataclass(frozen=True, slots=True)
class GameOver(Event):
    """The playthrough ended.

    Attributes
    ----------
    outcome : str
        `won` or `lost`.
    reason : str or None
        What ended it.
    """

    kind: ClassVar[str] = "game.over"
    outcome: str
    reason: str | None = None

    def payload(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "reason": self.reason}


@dataclass(frozen=True, slots=True)
class Unsupported(Event):
    """Content asked for something this version of the engine cannot do yet.

    Emitted rather than raised, so a pack written against the finished design
    still plays as far as it can. A front-end may show it, log it, or ignore
    it; what it must not do is pretend the thing happened.

    Attributes
    ----------
    feature : str
        What was asked for.
    arrives : str
        Which phase brings it.
    """

    kind: ClassVar[str] = "engine.unsupported"
    feature: str
    arrives: str

    def payload(self) -> dict[str, Any]:
        return {"feature": self.feature, "arrives": self.arrives}


@dataclass(frozen=True, slots=True)
class RuleFailed(Event):
    """A condition or effect could not be evaluated.

    A condition that cannot be answered is a content bug, and answering `false`
    quietly is how a game ends up unplayable three hours in. It is reported
    instead, loudly, with the content that caused it.

    Attributes
    ----------
    message : str
        What went wrong.
    where : str or None
        The content that caused it.
    """

    kind: ClassVar[str] = "engine.rule-failed"
    message: str
    where: str | None = None

    def payload(self) -> dict[str, Any]:
        return {"message": self.message, "where": self.where}


def records(events: tuple[Event, ...] | list[Event]) -> list[dict[str, Any]]:
    """Render a stream of events for a golden file.

    Parameters
    ----------
    events : sequence of Event
        The stream.

    Returns
    -------
    list of dict
        One JSON-safe record per event.
    """
    return [event.record() for event in events]
