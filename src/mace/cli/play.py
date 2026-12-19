"""The terminal front-end: turn events into prose, and typing into actions.

This is the whole of what a front-end does. It never asks the engine what the
state is; it renders the events it is handed and sends back an action. The web
client will do the same thing with the same events and a different set of
pixels, which is the point of the arrangement.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TextIO

from mace.cli.character import STATUS_WORDS, character_screen, need_line
from mace.cli.create import ask
from mace.cli.howto import how_to_play
from mace.cli.map import draw
from mace.cli.timing import Keypress, raw_terminal_available, read_key
from mace.cli.words import STAND_WORDS, counted, on_the_road
from mace.cli.workbench import workbench
from mace.content import ContentError, load_best_effort
from mace.engine.actions import (
    Action,
    ChangeCombatMode,
    ChangeCraftingHelp,
    ChangeSpeed,
    Choose,
    Respond,
)
from mace.engine.creation import Character
from mace.engine.creation import offer as creation_offer
from mace.engine.events import Event
from mace.session import Fixture, SaveError, Session, View, choose_game
from mace.session import load as load_save
from mace.session import write as write_save

__all__ = ["Renderer", "keys_for", "play"]

#: Keys that adjust distance instead of answering — never alnum, so they can
#: never collide with a response `keys_for` bound (docs/07-combat.md § Range).
#: `+`/`=` share a key on most layouts, likewise `-`/`_`, so both work. `+`
#: opens the distance (gives ground) and `-` closes it (steps in) — the
#: opposite of the sign `moveBy` itself carries on the wire, where positive
#: closes; this dict is the one place that gets translated to the other.
MOVE_KEYS: dict[str, float] = {"+": -1.0, "=": -1.0, "-": 1.0, "_": 1.0}

#: Printed once, at the top.
RULE = "─" * 64

#: What each outcome of an exchange is called, and why it went that way.
#: Naming the *reason* is what turns an outcome into learning — "-8 hp" teaches
#: nobody anything, and learning is the entire point of tempo combat.
RESULTS: dict[str, str] = {
    "counter": "Clean counter",
    "absorbed": "Taken on the guard",
    "glancing": "Glancing",
    "clean": "Caught square",
}

#: How the timing half of an exchange is described, by precision.
TIMING: tuple[tuple[float, str], ...] = (
    (0.9, "perfectly timed"),
    (0.6, "well timed"),
    (0.3, "a shade early"),
    (0.0, "mistimed"),
)

#: How an event of each kind is prefixed. Anything absent is not shown: an
#: event a player has no use for is noise, and the engine emits some that exist
#: for tests and debuggers rather than for readers.
ASIDES = {
    "stat.changed": "  ",
    "inventory.changed": "  ",
    "quest.updated": "  ",
    "location.revealed": "  ",
    "settings.speed-changed": "  ",
    "settings.combat-mode-changed": "  ",
    "settings.crafting-help-changed": "  ",
    "recipe.learned": "  ",
    "craft.refused": "  ",
    "craft.thought": "  ",
    "item.wornOut": "  ",
    "engine.unsupported": "  ! ",
    "engine.rule-failed": "  ! ",
}


#: Waking, in words: the engine's `rest.interrupted` codes. A code with no
#: words says nothing (`ended`: the game over has said it). Each is the line
#: with a blank for the detail, and the line for when there is none. The same as
#: `WAKINGS` in `web/src/transcript.ts`; the engine only ever says the code.
REST_WAKINGS: dict[str, tuple[str, str] | None] = {
    "hurt": ("You wake hurting.", "You wake hurting."),
    "exposure": (
        "You wake shivering: the weather is getting to you.",
        "You wake shivering: the weather is getting to you.",
    ),
    "protection": (
        "You wake shivering: the {} has given out.",
        "You wake shivering: what was keeping the weather off has given out.",
    ),
    "weather": (
        "You wake as the {} comes in.",
        "You wake: the weather has turned.",
    ),
    "hunger": ("You wake, starving.", "You wake, starving."),
    "thirst": ("You wake, dying of thirst.", "You wake, dying of thirst."),
    "encounter": ("Something wakes you.", "Something wakes you."),
    "scene": ("You wake with a start.", "You wake with a start."),
    "ended": None,
}

#: What a rest that ran its course says, by the day part it reached.
RESTED = {"dawn": "You sleep until first light."}


def _rest_line(event: Any) -> str | None:
    """Say how a rest until morning ended.

    Parameters
    ----------
    event : Event
        A `rest.interrupted` or `rest.ended` event.

    Returns
    -------
    str or None
        The line, or None when there is nothing to add.
    """
    payload = event.payload()
    if event.kind == "rest.ended":
        reason = str(payload["reason"])
        return RESTED.get(reason, f"You rest until {reason}.")
    detail = payload["detail"]
    code = str(payload["reason"])
    if code not in REST_WAKINGS:
        return "You wake."
    words = REST_WAKINGS[code]
    if words is None:
        return None
    named, plain = words
    return plain if detail is None else named.format(str(detail))


#: How many ticks a single action must move the clock before the transcript
#: says so. One tick is the ordinary rhythm of play, not a skip.
TIME_SKIP_TICKS = 2


def _duration(minutes: int) -> str:
    """Say how long a stretch of world time was, the way a person would.

    Parameters
    ----------
    minutes : int
        World minutes.

    Returns
    -------
    str
        "45 minutes", "an hour", "20 hours", "3 days".
    """
    if minutes < 60:
        return f"{minutes} minutes"
    hours = round(minutes / 60)
    if hours <= 1:
        return "an hour"
    if hours < 48:
        return f"{hours} hours"
    return f"{round(hours / 24)} days"


def _time_marker(batch: list[Event]) -> str:
    """The quiet line that says time passed, from a batch's `world.time`.

    Parameters
    ----------
    batch : list of Event
        One step's events.

    Returns
    -------
    str
        For example `— 20 hours pass · Day 2, dawn —`.
    """
    stamp = next(e for e in batch if e.kind == "world.time").payload()
    road = any(e.kind == "travel.leg" for e in batch)
    how = (
        f"{_duration(stamp['minutes'])} on the road"
        if road
        else (f"{_duration(stamp['minutes'])} pass")
    )
    return f"— {how} · Day {stamp['day']}, {stamp['dayPart']} —"


def _weather_loops(batch: list[Event]) -> set[int]:
    """Find the weather lines that only go round in a circle.

    On a long road the sky can close over, break up and close over again in
    one step, and said line by line that is the same sentences twice over. A
    sky that comes back to a condition it already had in this step says
    nothing of the way round: the latest line for that condition stands (its
    words and intensity are current), and the loop before it is left unsaid.
    Where the sky ended up is still where the last line says it did.

    Parameters
    ----------
    batch : list of Event
        One step's events.

    Returns
    -------
    set of int
        The indices of the `weather.changed` events to leave unsaid.
    """
    kept: list[tuple[int, str]] = []
    dropped: set[int] = set()
    for index, event in enumerate(batch):
        if event.kind != "weather.changed":
            continue
        condition = str(event.payload()["condition"])
        seen = next(
            (at for at, (_, held) in enumerate(kept) if held == condition), None
        )
        if seen is None:
            kept.append((index, condition))
            continue
        dropped.update(held for held, _ in kept[seen:])
        del kept[seen:]
        kept.append((index, condition))
    return dropped


def _time_plan(
    batch: list[Event], looped: frozenset[int] | set[int] = frozenset()
) -> tuple[int | None, set[int]]:
    """Decide where the time marker goes and which weather lines it replaces.

    A skip (a rest, a long scene) runs the weather tick by tick, and said line
    by line that reads as nonsense. So a skip says time passed, then only
    where the weather ended up. A journey keeps its weather, which is part of
    the road, and just closes with the marker.

    Parameters
    ----------
    batch : list of Event
        One step's events.
    looped : set of int
        Weather lines `_weather_loops` already dropped; the skip folds what
        survives, so it can never fold the last line away.

    Returns
    -------
    tuple
        The index to put the marker before (or None), and the indices to
        leave unsaid.
    """
    clock = [
        (i, e)
        for i, e in enumerate(batch)
        if e.kind == "world.time" and e.payload()["elapsed"] >= TIME_SKIP_TICKS
    ]
    if not clock:
        return None, set()
    stamp_at = clock[0][0]
    if any(e.kind == "travel.leg" for e in batch):
        return stamp_at + 1, set()
    weather = [
        i
        for i, e in enumerate(batch)
        if e.kind == "weather.changed" and e.payload()["text"] and i not in looped
    ]
    if not weather:
        return stamp_at, set()
    return weather[0], set(weather[:-1])


@dataclass(slots=True)
class Renderer:
    """Turns events into lines on a terminal.

    Parameters
    ----------
    out : TextIO
        Where to write.
    interactive : bool
        Whether to honour `pause`. A recorded or piped session should not stop
        and wait for a keypress nobody is there to give.
    units : str
        `"celsius"` or `"fahrenheit"` — the scale the status line reads
        temperature in, converting from whatever a `world.status` event's own
        `temperatureUnit` says the number was written in.
    player : str or None
        The protagonist's instance id. When set, a gain or loss in anybody
        else's pack goes unsaid: a scene that hands the peddler two gold is
        telling the engine, not the player, and "+2 gold" in the player's log
        reads as money they didn't get.
    """

    out: TextIO
    interactive: bool = True
    fighting: bool = False
    units: str = "fahrenheit"
    player: str | None = None
    #: Set the moment `combat.begin` is shown, cleared the moment `play`'s own
    #: loop has gated on it once — see the note beside where it is read there.
    #: Never true for a fight resumed mid-exchange from a save: that one skips
    #: `combat.begin` entirely, the same as the web client's `Fight.began`
    #: staying the same object across exchanges in `App.tsx`'s `absorb`.
    awaiting_start: bool = False
    #: How to ask the playthrough how the player stands against the weather
    #: (`exposureStatus`), for the status line. The engine decides; this only
    #: words it.
    exposure_status: Callable[[], str | None] | None = None
    #: How to ask the playthrough for its view, once per standing line, for what
    #: stands here (`view.here`) and how the player stands against the weather.
    #: The engine decides both; this only words them. When set it is used
    #: instead of `exposure_status`.
    looking: Callable[[], View] | None = None
    #: What the player had when last asked for an answer, so a staggered
    #: exchange can say "you had 3" (`combat.resolve` only knows the stamina
    #: left afterwards), and how many answers failed that way this fight.
    had: float = 0.0
    staggered: int = 0
    #: In auto mode nobody chose the answers, so nobody is advised about them.
    auto: bool = False
    #: Instance id to name for everyone in the fight, from `combat.begin`, so
    #: "the troll is winded" can say who without reaching into the engine.
    names: dict[str, str] = field(default_factory=dict)

    def show(self, events: Iterable[Event]) -> None:
        """Render a step's events in order.

        Parameters
        ----------
        events : iterable of Event
            What happened.
        """
        batch = list(events)
        # A deal at a stall says what it was in one line of its own, so the
        # two pack changes it is made of would only say it again in pieces.
        traded = any(event.kind == "trade.done" for event in batch)
        looped = _weather_loops(batch)
        marker_at, dropped = _time_plan(batch, looped)
        dropped = dropped | looped
        # A rest woken by a need says so itself ("You wake, starving."), so the
        # `need.changed` that woke it is not said first.
        woken = {
            str(event.payload()["reason"])
            for event in batch
            if event.kind == "rest.interrupted"
        }
        dropped = dropped | {
            index
            for index, event in enumerate(batch)
            if event.kind == "need.changed"
            and event.payload()["need"] in woken
            and event.payload()["band"] == 3
        }
        for index, event in enumerate(batch):
            if index == marker_at:
                self.line("")
                self.line(_time_marker(batch))
            if index in dropped:
                continue
            if traded and event.kind == "inventory.changed":
                continue
            if (
                self.fighting
                and event.kind == "stat.changed"
                and event.payload()["actor"] == self.player
                and _spent_after(batch, index)
            ):
                # Using an item mid-fight: the pool it moved is the point of
                # using it, and `combat.resolve` does not mention it.
                aside = _describe(event.kind, event.payload())
                self.line(f"{ASIDES['stat.changed']}{aside}")
                continue
            self.show_one(event)
        if marker_at == len(batch):
            self.line("")
            self.line(_time_marker(batch))

    def show_one(self, event: Event) -> None:
        """Render one event.

        Parameters
        ----------
        event : Event
            What happened.
        """
        payload = event.payload()

        if (
            event.kind in {"inventory.changed", "stat.changed"}
            and self.player is not None
            and payload["actor"] != self.player
        ):
            return

        if event.kind == "narrate":
            self.line(str(payload["text"]))
            if payload["pause"] and self.interactive:
                self.wait()
            return

        if event.kind == "choices":
            self.menu(payload["options"])
            return

        if event.kind == "moved" and payload["ticks"]:
            self.line("")
            return

        if event.kind == "travel.leg":
            if payload["text"]:
                cue = f" · {payload['time']}" if payload.get("time") else ""
                self.line(f"{payload['text']}{cue}")
            return

        if event.kind == "travel.interrupted":
            self.line("")
            return

        if event.kind in ("rest.interrupted", "rest.ended"):
            words = _rest_line(event)
            if words is not None:
                self.line("")
                self.line(words)
            return

        if event.kind == "need.changed":
            self.line(f"  {need_line(payload)}")
            return

        if event.kind == "weather.changed":
            if payload["text"]:
                self.line("")
                self.line(str(payload["text"]))
            return

        if event.kind == "trade.haggled":
            self.line("")
            self.line(f"  {_haggling(payload)}")
            return

        if event.kind == "trade.done":
            self.line(f"  {_deal(payload)}")
            return

        if event.kind == "trade.stall":
            # The prices are in the menu; what the menu cannot say is why a
            # merchant has stopped buying, and that is their purse.
            if payload["purse"] is not None:
                self.line("")
                self.line(f"  {payload['name']} has {payload['purse']} to spend.")
            return

        if event.kind == "world.status" and not self.fighting:
            self.status(payload)
            return

        if event.kind == "combat.begin":
            self.fighting = True
            self.awaiting_start = True
            self.staggered = 0
            self.auto = payload["mode"] == "auto"
            self.names = {c["actor"]: c["name"] for c in payload["combatants"]}
            self.line("")
            self.line(RULE)
            against = ", ".join(
                c["name"] for c in payload["combatants"] if c["side"] == "enemy"
            )
            self.line(f"  Fighting: {against}")
            for c in payload["combatants"]:
                if c["side"] != "enemy":
                    continue
                if c.get("description"):
                    self.line(f"  {c['name']}: {c['description']}")
                if c.get("wielding"):
                    self.line(f"    Armed with: {c['wielding']}")
            for entry in payload["matrix"]:
                answers = " or ".join(entry["beatenBy"]) or "nothing you have"
                self.line(f"    {entry['type']:<10} beaten by {answers}")
            self.line(RULE)
            return

        if event.kind == "combat.tell":
            self.line("")
            self.line(f"  {payload['text']}")
            if payload["opening"]:
                who = self.names.get(str(payload["attacker"]), "It")
                self.line(f"  {who} is winded — your opening!")
            elif payload["type"]:
                self.line(f"  ({payload['type']})")
            return

        if event.kind == "combat.responses":
            self.had = float(payload["stamina"])
            return

        if event.kind == "combat.resolve":
            self.exchange(payload)
            return

        if event.kind == "combat.state":
            self.line(f"  {self.state_line(payload)}")
            return

        if event.kind == "combat.routed":
            self.line(f"  {payload['text'] or payload['name'] + ' breaks and runs.'}")
            return

        if event.kind == "combat.end":
            self.fighting = False
            self.finish(payload)
            return

        if self.fighting and event.kind in {"stat.changed", "world.status"}:
            # `combat.resolve` already says what an exchange cost and why, and
            # the standing line has nothing new to say inside a fight. Both
            # are still emitted; a fight is simply not where they belong.
            return

        if event.kind == "game.over":
            self.line("")
            self.line(RULE)
            self.line("You won." if payload["outcome"] == "won" else "You lost.")
            self.line(RULE)
            return

        if event.kind == "craft.failed":
            # What was said is the narration beside it; only the engine's
            # warmer-or-colder answer is added here.
            if "warmth" in payload:
                self.line(f"  {warmth(payload['warmth'])}")
            return

        aside = ASIDES.get(event.kind)
        if aside is not None:
            self.line(f"{aside}{_describe(event.kind, payload)}")

    def state_line(self, payload: dict[str, Any]) -> str:
        """Say what a combat state did.

        Parameters
        ----------
        payload : dict
            The fields of a `combat.state` event.

        Returns
        -------
        str
            One line, naming the combatant the way the fight's own lines do.
        """
        who = self.names.get(str(payload["actor"]), "Someone")
        state = payload["state"]
        if payload["phase"] == "begin":
            count = payload["exchanges"]
            if not count:
                return f"{who} is {state}."
            span = f"{count} exchange{'' if count == 1 else 's'}"
            return f"{who} is {state} for {span}."
        if payload["phase"] == "trigger":
            return f"{who} is {state}: the blow goes wide."
        return f"{who} is no longer {state}."

    def menu(self, options: list[dict[str, Any]]) -> None:
        """Print the options on offer.

        Parameters
        ----------
        options : list of dict
            The option records from a `choices` event.
        """
        self.line("")
        if not options:
            self.line("  There is nothing to do here.")
            return
        for index, option in enumerate(options, start=1):
            if option["available"]:
                self.line(f"  {index}. {option['prompt']}")
            else:
                hint = f"  {option['hint']}" if option["hint"] else ""
                self.line(f"  {index}. {option['prompt']}  (unavailable){hint}")

    def exchange(self, payload: dict[str, Any]) -> None:
        """Say how one exchange went, and why.

        Attribution is what turns an outcome into learning: "Clean counter —
        you read the overhead" tells a player what to do again, and "-8 hp"
        does not.

        Parameters
        ----------
        payload : dict
            The fields of a `combat.resolve` event.
        """
        if payload.get("opening"):
            if payload["response"] == "press":
                hit = (
                    "Critical opening" if payload["critical"] else "Your opening lands"
                )
                dealt = _number(payload["damageDealt"])
                self.line(f"  You press the attack. {hit} for {dealt}.")
            else:
                self.line("  You catch your breath, and nothing comes.")
            return
        result = RESULTS.get(str(payload["result"]), str(payload["result"]))
        if payload.get("staggered"):
            if not self.auto and (
                self.player is None or payload["defender"] == self.player
            ):
                self.staggered += 1
            answer = str(payload["response"]).split(":")[-1].capitalize()
            needs = _number(float(payload["needed"]))
            # Auto mode never offered the player a menu, so what they had
            # going in was never reported; say only what the answer needed.
            why = (
                f"{answer} needs {needs}"
                if self.auto
                else f"{answer} needs {needs} stamina, you had {_number(self.had)}"
            )
            parts = [f"  {result} — Too tired — {why}."]
        else:
            read = "read" if payload["read"] == "correct" else "misread"
            timing = _timing(float(payload["precision"]))
            parts = [f"  {result} — you {read} it, {timing}."]
        if payload["damageTaken"]:
            parts.append(f"You take {_number(payload['damageTaken'])}.")
        if payload["damageDealt"]:
            hit = "Critical opening" if payload["critical"] else "Your opening lands"
            parts.append(f"{hit} for {_number(payload['damageDealt'])}.")
        if payload["feint"] and payload["read"] != "correct":
            parts.append("It was a feint.")
        self.line(" ".join(parts))

    def finish(self, payload: dict[str, Any]) -> None:
        """Say how a fight ended.

        Parameters
        ----------
        payload : dict
            The fields of a `combat.end` event.
        """
        told = {
            "won": "You are still standing.",
            "lost": "You are not.",
            "fled": "You are away, and it is behind you.",
        }
        self.line("")
        self.line(f"  {told.get(str(payload['outcome']), str(payload['outcome']))}")
        fled = [str(one["name"]) for one in payload["fates"] if one["fate"] == "fled"]
        if fled:
            seen = {name: fled.count(name) for name in fled}
            said = ", ".join(f"{n} ×{c}" if c > 1 else n for n, c in seen.items())
            self.line(f"  {said} fled.")
        for taken in payload["spoils"]:
            self.line(f"    +{taken['qty']} {_local(str(taken['item']))}")
        if self.staggered:
            self.line("")
            self.line(
                f"  {self.staggered} answer{'s' * (self.staggered != 1)} failed "
                "because you were out of stamina. Recover when it runs low, eat "
                "before a fight, and rest before setting out. Swinging tires an "
                "enemy too: when it is winded, press the attack."
            )
        self.staggered = 0

    def status(self, payload: dict[str, Any]) -> None:
        """Print the standing line: when it is, where you are, what the sky is doing.

        This is the whole visible payoff of the world simulation. A player who
        never sees `Day 3 · dusk · Fenmoor · light rain` has no way to know
        that waiting a day was a decision they could have made.

        Parameters
        ----------
        payload : dict
            The fields of a `world.status` event.
        """
        seen = self.looking() if self.looking is not None else None
        road = seen.atlas.journey if seen is not None else None
        parts = [f"Day {payload['day']}", str(payload["dayPart"])]
        if road is not None and road.on_road:
            parts.append(on_the_road(road))
        elif payload["place"]:
            parts.append(str(payload["place"]))
        if payload["sky"]:
            sky = str(payload["sky"])
            if payload["indoors"]:
                sky += ", outside"
            parts.append(sky)
        temperature = _temperature(
            payload.get("temperature"),
            str(payload.get("temperatureUnit", "celsius")),
            self.units,
        )
        if temperature is not None:
            parts.append(temperature)
        if seen is not None:
            standing = seen.sheet.exposure_status
        elif self.exposure_status is not None:
            standing = self.exposure_status()
        else:
            standing = None
        if standing in STATUS_WORDS:
            parts.append(STATUS_WORDS[standing])
        self.line("")
        self.line(f"  {' · '.join(parts)}")
        standing_here = here_line(seen.here) if seen is not None else None
        if standing_here is not None:
            self.line(f"  {standing_here}")

    def line(self, text: str) -> None:
        """Write one line.

        Parameters
        ----------
        text : str
            What to write.
        """
        print(text, file=self.out)

    def wait(self) -> None:
        """Hold until the player is ready, where there is a player to wait for."""
        try:
            input("")
        except EOFError:  # pragma: no cover — piped input ends
            self.interactive = False


def here_line(fixtures: Sequence[Fixture]) -> str | None:
    """Say what stands here, on one line.

    Parameters
    ----------
    fixtures : sequence of Fixture
        `view.here`.

    Returns
    -------
    str or None
        `Here: Campfire · Lean-To (you're under it)`, or None when there is
        nothing to say.
    """
    if not fixtures:
        return None
    named = []
    for one in fixtures:
        text = counted(one.name, one.count)
        word = STAND_WORDS.get(one.note or "")
        named.append(text if word is None else f"{text} ({word})")
    return f"Here: {' · '.join(named)}"


def _temperature(value: float | None, source: str, target: str) -> str | None:
    """Convert and format a temperature reading for the status line.

    Parameters
    ----------
    value : float or None
        A `world.status` or `weather.changed` event's `temperature`. None
        where the region has no climate.
    source : str
        The scale it was written in — the same event's `temperatureUnit`.
    target : str
        The scale the player asked to read it in.

    Returns
    -------
    str or None
        `"46°F"`, or None where there is nothing to show.
    """
    if value is None:
        return None
    if source == target:
        converted = value
    elif target == "fahrenheit":
        converted = value * 9 / 5 + 32
    else:
        converted = (value - 32) * 5 / 9
    suffix = "°F" if target == "fahrenheit" else "°C"
    return f"{round(converted)}{suffix}"


def _spent_after(batch: list[Event], index: int) -> bool:
    """Whether a stat change is the effect of an item the player then spent.

    `spend_item` emits an item's stat changes and then the pack change that
    consumes it, with nothing between; a fight's own pool changes are
    followed by `combat.resolve` instead.

    Parameters
    ----------
    batch : list of Event
        The step's events.
    index : int
        Position of the `stat.changed` event.

    Returns
    -------
    bool
        True if the run of stat changes it belongs to ends in the player's
        pack losing an item.
    """
    for event in batch[index:]:
        if event.kind == "stat.changed":
            continue
        return event.kind == "inventory.changed" and event.payload()["delta"] < 0
    return False


def _describe(kind: str, payload: dict[str, Any]) -> str:
    """Phrase a side-effect event as a short aside.

    Parameters
    ----------
    kind : str
        The event kind.
    payload : dict
        Its fields.

    Returns
    -------
    str
        A line a player can read.
    """
    if kind == "stat.changed":
        delta = payload["delta"]
        sign = "+" if delta > 0 else ""
        reason = f" ({payload['reason']})" if payload["reason"] else ""
        return f"{sign}{_number(delta)} {payload['stat']}{reason}"
    if kind == "inventory.changed":
        delta = payload["delta"]
        sign = "+" if delta > 0 else ""
        return f"{sign}{delta} {_local(str(payload['item']))}"
    if kind == "quest.updated":
        journal = payload["journal"]
        if journal:
            return f"Journal: {journal}"
        return f"Quest {payload['status']}: {_local(str(payload['quest']))}"
    if kind == "location.revealed":
        return f"You have heard of {_local(str(payload['location']))}."
    if kind == "settings.speed-changed":
        speed = payload["timePressure"]
        if speed == 1:
            return "Speed set to 1 — the fight as written."
        faster = "faster" if speed > 1 else "slower"
        return f"Speed set to {speed:g} — {speed:g}x {faster} from here on."
    if kind == "settings.combat-mode-changed":
        mode = payload["combatMode"] or "as the game sets it"
        return f"Combat mode set to {mode}, from the next fight on."
    if kind == "settings.crafting-help-changed":
        level = payload["level"] or "as the game sets it"
        return f"Crafting help set to {level}."
    if kind == "craft.thought":
        return thought(payload)
    if kind == "item.wornOut":
        return f"The {_local(str(payload['item']))} is worn out."
    if kind == "recipe.learned":
        return f"You know how to make {payload['name']} now."
    if kind == "craft.refused":
        return str(payload["reason"])
    if kind == "engine.unsupported":
        return f"{payload['feature']} is not in the engine yet ({payload['arrives']})."
    return str(payload.get("message", payload))


#: Small counts, said as a person would. Larger ones are written as digits.
NUMBER_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight")


def thought(payload: dict[str, Any]) -> str:
    """Phrase what the player worked out when they sat and thought.

    The engine sends only the count, and from the second think a thing at hand
    and from the third what to do with it; the wording is the front-end's.

    Parameters
    ----------
    payload : dict
        A `craft.thought` event's fields.

    Returns
    -------
    str
        What the player reads.
    """
    count = int(payload["count"])
    if count == 0:
        line = "You turn over what you have. Nothing comes to mind."
    else:
        words = NUMBER_WORDS[count] if count < len(NUMBER_WORDS) else str(count)
        things = "thing" if count == 1 else "things"
        verb = "is" if count == 1 else "are"
        line = (
            f"You turn over what you have. There {verb} {words} {things} here "
            "you haven't thought of yet."
        )
    if "part" in payload:
        line += f" The {str(payload['name']).lower()} keeps catching your eye."
    if "hintFrom" in payload:
        hint = str(payload.get("hint", ""))
        if payload["hintFrom"] == "verb":
            hint = f"You could {hint[:1].lower()}{hint[1:]}."
        elif payload["hintFrom"] == "generic":
            name = str(payload["name"]).lower()
            hint = (
                f"You could use the {name} on something."
                if payload.get("role") == "using"
                else f"You could use something on the {name}."
            )
        line += f" {hint}"
    if "lacking" in payload:
        line += f" You'd need {payload['lacking']}."
    if "toward" in payload:
        line += f" It might be a step toward the {str(payload['toward']).lower()}."
    return line


def warmth(payload: dict[str, Any]) -> str:
    """Phrase the engine's warmer-or-colder answer to a guess.

    The engine sends the kind, and for `closer` the description of the first
    part still missing; the wording is the front-end's.

    Parameters
    ----------
    payload : dict
        The `warmth` field of a `craft.failed` event.

    Returns
    -------
    str
        What the player reads.
    """
    if payload["kind"] == "closer":
        part = payload.get("part")
        wants = f"It still wants {part}." if part else "It wants something more."
        return f"You're onto something. {wants}"
    if payload["kind"] == "swapped":
        return "These belong together, but the other way round."
    return "Something here is getting in the way."


def _deal(payload: dict[str, Any]) -> str:
    """Say a deal at a stall as the one thing it was.

    Parameters
    ----------
    payload : dict
        A `trade.done` event's fields.

    Returns
    -------
    str
        "Bought 1 bread for 2 coin", or "Sold ..." for the other direction.
    """
    verb = "Sold" if payload["sell"] else "Bought"
    item = _local(str(payload["item"]))
    return f"{verb} {payload['qty']} {item} for {payload['coin']} coin."


def _haggling(payload: dict[str, Any]) -> str:
    """Say how a push went, without printing a spread at the player.

    Parameters
    ----------
    payload : dict
        A `trade.haggled` event's fields.

    Returns
    -------
    str
        A line a player can read.
    """
    who = payload["name"]
    said = " You mention what it costs elsewhere." if payload["leverage"] else ""
    if payload["result"] == "gave":
        return f"{who} comes down a little.{said}"
    if payload["result"] == "soured":
        return f"{who} has heard enough, and it will cost you.{said}"
    return f"{who} does not move.{said}"


def _timing(precision: float) -> str:
    """Put a word to how well an answer was timed.

    Parameters
    ----------
    precision : float
        0 to 1, from a `combat.resolve` event.

    Returns
    -------
    str
        The word.
    """
    for threshold, word in TIMING:
        if precision >= threshold:
            return word
    return TIMING[-1][1]  # pragma: no cover — the last threshold is zero


def _number(value: float) -> str:
    """Render a number without a pointless decimal point.

    Parameters
    ----------
    value : float
        The number.

    Returns
    -------
    str
        `8` rather than `8.0`.
    """
    return str(int(value)) if float(value).is_integer() else str(value)


def _local(qualified: str) -> str:
    """Strip the pack from a qualified id for display.

    Parameters
    ----------
    qualified : str
        A qualified content id.

    Returns
    -------
    str
        The local part.
    """
    return qualified.split(":", 1)[-1]


def keys_for(options: Sequence[tuple[str, str]]) -> dict[str, tuple[str, str]]:
    """Bind a key to each response, without content having to name one.

    A move's `key` would be presentation leaking into content — a browser
    binds a button, a screen reader binds nothing. So the terminal picks:
    first free letter of the *label*, and failing that a digit.

    Parameters
    ----------
    options : sequence of tuple
        Response and label, in presentation order.

    Returns
    -------
    dict
        Key to the response and label it stands for, in offer order.
    """
    bound: dict[str, tuple[str, str]] = {}
    for index, (response, label) in enumerate(options, start=1):
        letter = next(
            (c for c in label.lower() if c.isalnum() and c not in bound),
            str(index)[-1],
        )
        bound[letter] = (response, label)
    return bound


def _marked(key: str, label: str) -> str:
    """Show a response with its key marked, wherever in the word it fell.

    Parameters
    ----------
    key : str
        The bound character.
    label : str
        What the response is called.

    Returns
    -------
    str
        `[d]odge`, or `s[t]rike` when the obvious letter was taken.
    """
    at = label.lower().index(key)
    return f"{label[:at]}[{key}]{label[at + 1 :]}"


def fight(renderer: Renderer, session: Session, timed: bool) -> Action | None:
    """Collect the player's answer to a telegraphed move.

    Two presentations of one window. Timed, a key is read against a monotonic
    deadline and the elapsed milliseconds go into the action; untimed, a line
    is read and the engine fixes precision. Both send the same
    `combat.input` action, so the engine never learns which terminal it was
    talking to.

    Parameters
    ----------
    renderer : Renderer
        For prompting.
    session : Session
        The playthrough, whose pending tell is what needs answering.
    timed : bool
        Whether to run the clock.

    Returns
    -------
    Action or None
        The response, or None to stop playing.
    """
    combat = session.state.combat
    assert combat is not None and combat.tell is not None
    offered = next(
        (
            event.payload()
            for event in reversed(session.events)
            if event.kind == "combat.responses"
        ),
        None,
    )
    if offered is None:  # pragma: no cover — a live fight always offers them
        return None
    tell = next(
        (
            event.payload()
            for event in reversed(session.events)
            if event.kind == "combat.tell"
        ),
        None,
    )

    options = [
        (str(option["response"]), str(option["label"])) for option in offered["options"]
    ]
    bound = keys_for(options)
    tired = {
        str(option["response"]): float(option["cost"])
        for option in offered["options"]
        if not option["affordable"]
    }
    opening = bool(offered.get("opening"))
    for foe in () if opening else offered.get("foes", ()):
        name = renderer.names.get(str(foe["actor"]), "It")
        if foe["winded"]:
            renderer.line(f"  {name} is winded.")
        elif foe["tired"]:
            renderer.line(f"  {name} is tiring.")
    renderer.line("")
    renderer.line(
        "  "
        + "   ".join(
            _marked(key, label)
            + (f" (too tired: needs {_number(tired[r])})" if r in tired else "")
            for key, (r, label) in bound.items()
        )
    )
    # The same reading as the web meter: winded once any answer is out of
    # reach, exhausted once none is.
    costs = [float(o["cost"]) for o in offered["options"] if o["cost"] > 0]
    stamina = float(offered["stamina"])
    if not stamina or (costs and stamina < min(costs)):
        winded = "  exhausted"
    elif costs and stamina < max(costs):
        winded = "  winded"
    else:
        winded = ""
    stats = (
        f"  stamina {_number(offered['stamina'])}/{_number(offered['staminaMax'])}"
        f"{winded}"
        f"   momentum ×{offered['momentum']}"
        + (f"   streak {offered['streak']}" if offered["streak"] else "")
    )
    if tell is not None and not opening:
        stats += f"   distance {_number(float(tell['distance']))}ft [+/-]"
    renderer.line(stats)

    # An opening has no clock, in any mode: it is a decision, not a reflex.
    if not timed or opening:
        return _untimed(renderer, bound)
    return _timed(renderer, bound, combat.tell.window_ms)


def _untimed(renderer: Renderer, bound: dict[str, tuple[str, str]]) -> Action | None:
    """Read an answer with no clock running.

    A trailing `+N` or `-N` moves before answering — `d -2` steps in while
    dodging, `block +1` gives ground while blocking. The response itself
    still has to be one of `bound`; a bare `+2` or `-1` with nothing else is
    not an answer, the same as any other unrecognized line.

    Parameters
    ----------
    renderer : Renderer
        For complaining.
    bound : dict
        Key to response and label.

    Returns
    -------
    Action or None
        The response, or None to stop playing.
    """
    while True:
        try:
            typed = input("\n> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return None
        if typed in {"q", "quit", "exit"}:
            return None
        if typed in {"?", "help"}:
            # No clock runs here, so reading is free.
            for line in how_to_play():
                renderer.line(line)
            continue
        typed, move_by = _split_move(typed)
        chosen = bound.get(typed[:1]) or next(
            (pair for pair in bound.values() if typed in {pair[0], pair[1].lower()}),
            None,
        )
        if chosen is not None:
            return Respond(chosen[0], move_by=move_by)
        names = ", ".join(label for _r, label in bound.values())
        renderer.line(
            f"  One of: {names}, `+N`/`-N` to move, `?` for help, or `q` to stop."
        )


def _split_move(typed: str) -> tuple[str, float | None]:
    """Pull a trailing signed number off a typed line, if there is one.

    `+` opens the distance and `-` closes it, the same as the move keys
    (docs/07-combat.md § Range) — the opposite of `moveBy`'s own sign on the
    wire, where positive closes, so the parsed number is negated here.

    Parameters
    ----------
    typed : str
        The whole line, already stripped and lowercased.

    Returns
    -------
    tuple
        What's left to match as a response, and the feet requested — None
        when nothing trailed.
    """
    parts = typed.rsplit(None, 1)
    if len(parts) == 2 and parts[1] and parts[1][0] in "+-":
        try:
            return parts[0], -float(parts[1])
        except ValueError:
            pass
    return typed, None


def _timed(
    renderer: Renderer, bound: dict[str, tuple[str, str]], window_ms: int
) -> Action | None:
    """Read an answer against a monotonic deadline.

    A key that is not one of the answers or a movement key still spends the
    window — hesitating over the keyboard is hesitating, and a terminal that
    quietly gave the time back would be a kinder window than the browser's,
    which is the one thing a second front-end must never be. `+`/`-` are the
    exception: they adjust distance and keep the window open, spending real
    time without ending the turn, so footwork and an answer can share one
    countdown (docs/07-combat.md § Range).

    Parameters
    ----------
    renderer : Renderer
        For prompting.
    bound : dict
        Key to response and label.
    window_ms : int
        How long the window is open.

    Returns
    -------
    Action or None
        The response, or None to stop playing.
    """
    renderer.out.write("\n> ")
    renderer.out.flush()
    try:
        pressed: Keypress = read_key(window_ms, move_keys=MOVE_KEYS)
    except (EOFError, KeyboardInterrupt):  # pragma: no cover — a real terminal
        return None
    renderer.line("")

    if pressed.key in {"q", "\x03", "\x04"}:
        return None
    chosen = bound.get(pressed.key or "")
    if chosen is None:
        # Nothing, or the wrong key. Either way the window is spent, and the
        # engine is told exactly how much of it went by.
        renderer.line("  (too slow)" if pressed.key is None else "  (fumbled)")
        return Respond("recover", pressed.elapsed_ms, move_by=pressed.move_by or None)
    return Respond(chosen[0], pressed.elapsed_ms, move_by=pressed.move_by or None)


def _speed_command(typed: str, renderer: Renderer, session: Session) -> Action | None:
    """Handle a `speed` command typed at the ordinary menu prompt.

    Only reachable outside a fight — `choose` is never called during one —
    so there is no need to check for a fight in progress here; `ChangeSpeed`
    would refuse it anyway if there somehow were one.

    Parameters
    ----------
    typed : str
        What the player typed, already stripped and lowercased.
    renderer : Renderer
        For showing the current speed or complaining about a bad one.
    session : Session
        The playthrough, for the speed in effect right now.

    Returns
    -------
    Action or None
        A `ChangeSpeed` to perform, or None to keep asking.
    """
    rest = typed[len("speed") :].strip()
    if not rest:
        current = session.state.time_pressure
        renderer.line(
            f"  Speed is {current:g} — like a video player: `speed 2` plays "
            "twice as fast (half the window), `speed 0.5` plays at half "
            "speed (twice the window)."
        )
        return None
    try:
        value = float(rest)
    except ValueError:
        renderer.line(f"  `{rest}` is not a number.")
        return None
    return ChangeSpeed(value)


def _combat_command(typed: str, renderer: Renderer, session: Session) -> Action | None:
    """Handle a `combat` command typed at the ordinary menu prompt.

    Parameters
    ----------
    typed : str
        What the player typed, already stripped and lowercased.
    renderer : Renderer
        For showing the current mode or complaining about a bad one.
    session : Session
        The playthrough, for the mode in effect right now.

    Returns
    -------
    Action or None
        A `ChangeCombatMode` to perform, or None to keep asking.
    """
    rest = typed[len("combat") :].strip()
    if not rest:
        current = session.state.combat_mode or "as the game sets it"
        renderer.line(
            f"  Combat mode is {current} — `combat reflex`, `combat "
            "tactical`, `combat auto`, or `combat default` to hand it back "
            "to the game. Takes effect on the next fight."
        )
        return None
    mode = None if rest == "default" else rest
    if mode is not None and mode not in {"reflex", "tactical", "auto"}:
        renderer.line(
            f"  `{rest}` is not a combat mode; use reflex, tactical, auto, "
            "or default."
        )
        return None
    return ChangeCombatMode(mode)


def _crafting_command(
    typed: str, renderer: Renderer, session: Session
) -> Action | None:
    """Handle a `crafting` command typed at the ordinary menu prompt.

    Parameters
    ----------
    typed : str
        What the player typed, already stripped and lowercased.
    renderer : Renderer
        For showing the current level or complaining about a bad one.
    session : Session
        The playthrough, for the level in effect right now.

    Returns
    -------
    Action or None
        A `ChangeCraftingHelp` to perform, or None to keep asking.
    """
    rest = typed[len("crafting") :].strip()
    if not rest:
        bench = session.view().workbench
        current = "off" if bench is None else bench.help
        renderer.line(
            f"  Crafting help is {current} — `crafting strict`, `crafting "
            "guided`, `crafting open`, or `crafting default` to hand it back "
            "to the game."
        )
        return None
    level = None if rest == "default" else rest
    if level is not None and level not in {"strict", "guided", "open"}:
        renderer.line(
            f"  `{rest}` is not a crafting help level; use strict, guided, "
            "open, or default."
        )
        return None
    return ChangeCraftingHelp(level)


class Redraw:
    """Stands in for an action when the world moved without one.

    The Workbench's time can start an encounter or a fight; `choose` hands
    this back so the main loop looks at the session afresh rather than asking
    about a menu that is no longer there.
    """


REDRAW = Redraw()


def choose(renderer: Renderer, session: Session) -> Action | Redraw | None:
    """Ask the player what to do next.

    Parameters
    ----------
    renderer : Renderer
        For prompting and complaining.
    session : Session
        The playthrough, whose pending options are what may be chosen.

    Returns
    -------
    Action or Redraw or None
        The action, `REDRAW` when the Workbench changed what is pending, or
        None to stop playing.
    """
    while True:
        count = len(session.offered)
        try:
            typed = input("\n> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return None

        if typed in {"q", "quit", "exit"}:
            return None
        if typed in {"m", "map"}:
            renderer.line("")
            for line in draw(session.view().atlas):
                renderer.line(line)
            continue
        if typed in {"c", "character", "sheet"}:
            for line in character_screen(session.view().sheet):
                renderer.line(line)
            continue
        if typed in {"?", "help"}:
            for line in how_to_play():
                renderer.line(line)
            continue
        if typed in {"w", "workbench", "craft"}:
            if session.view().workbench is None:
                renderer.line("  There is nothing to make things with here.")
            else:
                if workbench(renderer, session):
                    return REDRAW
            continue
        if typed == "speed" or typed.startswith("speed "):
            action = _speed_command(typed, renderer, session)
            if action is not None:
                return action
            continue
        if typed == "combat" or typed.startswith("combat "):
            action = _combat_command(typed, renderer, session)
            if action is not None:
                return action
            continue
        if typed == "crafting" or typed.startswith("crafting "):
            action = _crafting_command(typed, renderer, session)
            if action is not None:
                return action
            continue
        if not typed:
            continue
        if not typed.isdigit():
            renderer.line(
                "  Type the number of what you want to do, `m` for the map, "
                "`c` for your character, `speed`/`combat`/`crafting` to change "
                "settings, `?` for how to fight, or `q` to stop."
            )
            continue

        chosen = int(typed)
        if 1 <= chosen <= count:
            return Choose(chosen - 1)
        renderer.line(f"  Pick a number between 1 and {count}.")


def play(
    paths: list[Path],
    *,
    pack_id: str | None = None,
    seed: str = "mace",
    combat_mode: str | None = None,
    time_pressure: float = 1.0,
    character: Character | None = None,
    save: Path | None = None,
    resume: Path | None = None,
    units: str = "fahrenheit",
    out: TextIO | None = None,
) -> int:
    """Load some packs and play one of them.

    Parameters
    ----------
    paths : list of Path
        Directories to load packs from.
    pack_id : str or None
        Which game to play. Optional when exactly one game was loaded.
    seed : str
        The session seed. The same seed and the same choices replay identically.
    combat_mode : str or None
        Override the game's default combat presentation.
    time_pressure : float
        A playback-speed multiplier for reflex combat's clock, same as
        `mace play`'s `--speed`: 1.0 is the fight as written, 2.0 plays it
        twice as fast (half the window), 0.5 plays it at half speed (twice
        the window).
    character : Character or None
        Skip character creation and start as this. None asks, for a game that
        has something to ask.
    save : Path or None
        Where to write the playthrough when it ends, however it ends.
    resume : Path or None
        A save to carry on from. Its seed, combat mode and character are the
        session's, so the arguments that would have set those are ignored.
    units : str
        `"celsius"` or `"fahrenheit"` — the scale the status line reads
        temperature in, converting from whatever the climate is written in.
    out : TextIO or None
        Where to write. Defaults to standard output.

    Returns
    -------
    int
        The process exit code.
    """
    stream = out or sys.stdout
    interactive = sys.stdin.isatty()
    renderer = Renderer(stream, interactive=interactive, units=units)

    try:
        loaded = load_best_effort(*paths)
        for problem in loaded.problems:
            # A pack or object elsewhere that will not build should not stop
            # playing this one — same reasoning as `mace dev`. `mace validate`
            # is the strict gate.
            print(f"warning {problem}", file=sys.stderr)
        library = loaded.library
        if resume is not None:
            session, drift = load_save(resume, library)
            for line in drift:
                print(f"warning {line}", file=sys.stderr)
        else:
            chosen = choose_game(library, pack_id)
            if character is None and creation_offer(library, chosen).asks_anything:
                character = ask(library, chosen, stream, interactive=interactive)
            session = Session.begin(
                library,
                chosen,
                seed=seed,
                combat_mode=combat_mode,
                time_pressure=time_pressure,
                character=character,
            )
    except (ContentError, SaveError) as error:
        print(f"error   {error}", file=sys.stderr)
        return 1

    # A window that cannot be measured fairly is worse than no window at all,
    # so a piped or unsupported terminal drops to the untimed presentation
    # rather than pretending to run a clock.
    timed = raw_terminal_available()
    if session.state.combat_mode == "reflex" and not timed:
        renderer.line("  (no timed input available here — playing combat untimed)")

    renderer.player = session.view().sheet.entity
    renderer.looking = session.view
    renderer.line(RULE)
    renderer.line(
        "  (`m` for the map, `c` for your character, `speed`/`combat` to change "
        "settings, `q` to stop)"
    )
    if session.view().workbench is not None:
        renderer.line("  (`w` for the Workbench, to make things from what you carry)")
    if resume is not None:
        # The replay already happened, in silence: re-reading a whole
        # playthrough is not resuming it. What the player needs is the world
        # they are standing in, which is the last step's events.
        renderer.fighting = session.state.combat is not None
        renderer.line(f"  Resumed — {len(session.log)} actions replayed.")
    renderer.show(session.events)

    while session.playing:
        combat = session.state.combat
        if combat is not None and combat.tell is not None:
            reflex = timed and combat.mode == "reflex"
            # The fight's own header and its first tell are already on the
            # screen — `renderer.show` above printed them — so nothing here
            # is unread yet. Only the reflex clock has anything to protect a
            # reader from starting early; tactical and untimed fights have no
            # window to spend just standing here.
            if renderer.awaiting_start:
                renderer.awaiting_start = False
                if reflex and renderer.interactive:
                    renderer.line("")
                    renderer.line("  Press Enter to begin the fight.")
                    renderer.wait()
            action = fight(renderer, session, reflex)
        else:
            asked = choose(renderer, session)
            if isinstance(asked, Redraw):
                continue
            action = asked
        if action is None:
            renderer.line("\nUntil next time.")
            break
        session.perform(action)
        renderer.show(session.events)

    return _keep(session, save, renderer)


def _keep(session: Session, save: Path | None, renderer: Renderer) -> int:
    """Write the playthrough down, if the player asked for that.

    Parameters
    ----------
    session : Session
        The playthrough, ended or abandoned.
    save : Path or None
        Where to write it.
    renderer : Renderer
        For saying where it went.

    Returns
    -------
    int
        The process exit code.
    """
    if save is None:
        return 0
    try:
        written = write_save(session, save)
    except SaveError as error:
        print(f"error   {error}", file=sys.stderr)
        return 1
    renderer.line(f"  Saved to {written}.")
    return 0
