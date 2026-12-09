"""Rest until morning: `Wait(until=...)` and the menu option that offers it (ADR-0023).

The rest is the ordinary wait run tick by tick with a question asked after
each: has something turned against the sleeper? These tests pin each answer,
what an uninterrupted rest does, the cap, the menu, and that a recorded rest
replays to the same stopping point.
"""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
import yaml

from mace.content import Library, load_library
from mace.engine.actions import Wait, decode
from mace.engine.events import Event
from mace.engine.protection import Protected
from mace.engine.state import GameState, Outcome
from mace.engine.step import (  # noqa: PLC2701
    StepResult,
    _can_rest,
    _Standing,
    _why_rest_stopped,
    begin,
    context_for,
    step,
)

REPO = Path(__file__).resolve().parent.parent
FIXTURE = REPO / "tests" / "golden_craft" / "rest-test"
PROMPT = "Rest until morning"

Edit = Callable[[dict[str, Any], dict[str, Any]], None]


def build(tmp_path: Path, edit: Edit | None = None) -> Library:
    """Load the rest-test pack, edited.

    Parameters
    ----------
    tmp_path : Path
        Where to put the copy.
    edit : callable or None
        Called with the `game` mapping and the `world` file's mapping to change
        in place.

    Returns
    -------
    Library
        The core library and the edited pack.
    """
    root = tmp_path / "rest-test"
    shutil.copytree(FIXTURE, root)
    if edit is not None:
        game_file = root / "game.yml"
        world_file = root / "world.yml"
        game = yaml.safe_load(game_file.read_text())
        world = yaml.safe_load(world_file.read_text())
        edit(game["game"], world)
        game_file.write_text(yaml.safe_dump(game))
        world_file.write_text(yaml.safe_dump(world))
    return load_library(REPO / "packs" / "mace.core", root)


def kinds(result: StepResult) -> list[str]:
    """The kinds of event a step produced, in order."""
    return [event.kind for event in result.events]


def stop(result: StepResult) -> dict[str, Any] | None:
    """The `rest.interrupted` payload of a step, if it had one."""
    found = [e for e in result.events if e.kind == "rest.interrupted"]
    return found[0].payload() if found else None


def begun(library: Library) -> GameState:
    """Open the playthrough."""
    return begin(library, "rest-test", seed="rest").state


def test_the_action_is_recorded_with_its_until_and_a_plain_wait_is_unchanged() -> None:
    assert Wait(until="dawn").record() == {"kind": "wait", "until": "dawn"}
    assert Wait(3).record() == {"kind": "wait", "ticks": 3}
    assert decode({"kind": "wait", "until": "dawn"}) == Wait(until="dawn")


def test_the_menu_offers_it_at_dusk_and_at_night_but_not_by_day(tmp_path: Path) -> None:
    library = build(tmp_path)
    dusk = begin(library, "rest-test", seed="a")
    assert PROMPT in [o.prompt for o in dusk.state.pending.options]  # type: ignore[union-attr]

    def at(tick: int) -> Library:
        return build(
            tmp_path / f"t{tick}",
            lambda game, world: game["world"].update(startTick=tick),
        )

    for tick, offered in ((20, False), (40, True), (58, False), (60, False)):
        started = begin(at(tick), "rest-test", seed="a")
        options = [o.prompt for o in started.state.pending.options]  # type: ignore[union-attr]
        assert (PROMPT in options) is offered, tick


def test_a_game_that_does_not_name_the_prompt_does_not_offer_it(tmp_path: Path) -> None:
    library = build(tmp_path, lambda game, world: game["rules"].pop("restPrompt"))
    started = begin(library, "rest-test", seed="a")
    assert started.state.pending is not None
    assert started.state.pending.options == ()


def test_the_game_words_its_own_prompt(tmp_path: Path) -> None:
    library = build(
        tmp_path,
        lambda game, world: game["rules"].update(restPrompt="Sleep until the light"),
    )
    started = begin(library, "rest-test", seed="a")
    assert started.state.pending is not None
    assert [o.prompt for o in started.state.pending.options] == [
        "Sleep until the light"
    ]


def test_it_is_not_offered_in_a_fight(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    context = context_for(library, state)
    assert _can_rest(context)
    state.combat = cast(Any, object())
    assert not _can_rest(context)


def test_a_rest_with_nothing_wrong_runs_to_dawn(tmp_path: Path) -> None:
    def calm(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []

    library = build(tmp_path, calm)
    state = begun(library)
    assert state.tick == 36
    result = step(state, Wait(until="dawn"), library)
    assert result.state.tick == 58
    assert stop(result) is None
    ended = [e for e in result.events if e.kind == "rest.ended"]
    assert [e.payload() for e in ended] == [{"reason": "dawn", "tick": 58, "slept": 22}]
    time = next(e for e in result.events if e.kind == "world.time")
    assert time.payload()["elapsed"] == 22
    assert time.payload()["dayPart"] == "dawn"


def test_a_rest_at_dawn_is_capped_at_a_day(tmp_path: Path) -> None:
    def morning(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []
        game["world"]["startTick"] = 58

    library = build(tmp_path, morning)
    result = step(begun(library), Wait(until="dawn"), library)
    # The next dawn, not zero ticks and not forever.
    assert result.state.tick == 58 + 48
    assert kinds(result).count("rest.ended") == 1


def test_an_unknown_day_part_is_refused(tmp_path: Path) -> None:
    library = build(tmp_path)
    result = step(begun(library), Wait(until="teatime"), library)
    assert kinds(result) == ["engine.rule-failed"]
    assert result.state.tick == 36


def test_hurt_by_the_cold_wakes_the_sleeper(tmp_path: Path) -> None:
    library = build(tmp_path)
    result = step(begun(library), Wait(until="dawn"), library)
    why = stop(result)
    assert why == {"reason": "hurt", "tick": 43, "slept": 7, "detail": None}
    assert result.state.tick == 43
    # The tick's own events are still there, before the waking.
    assert kinds(result)[-4:] == [
        "world.time",
        "rest.interrupted",
        "choices",
        "world.status",
    ]
    assert any(e.kind == "stat.changed" for e in result.events)


def test_the_fire_going_out_wakes_the_sleeper_and_names_it(tmp_path: Path) -> None:
    library = build(tmp_path)
    session_state = begun(library)
    made = step(
        session_state,
        decode(
            {
                "kind": "craft",
                "using": ["flint-and-steel"],
                "targets": ["tinder", "stick"],
            }
        ),
        library,
    )
    assert "craft.made" in kinds(made)
    result = step(made.state, Wait(until="dawn"), library)
    why = stop(result)
    assert why is not None
    assert why["reason"] == "protection"
    assert why["detail"] == "Campfire"
    assert any(e.kind == "entity.expired" for e in result.events)
    assert result.state.tick == 37 + 6


def test_a_fire_that_lasts_the_night_carries_the_rest_to_dawn(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    for record in (
        {"kind": "craft", "using": ["flint-and-steel"], "targets": ["tinder", "stick"]},
        {"kind": "wait", "until": "dawn"},
        {"kind": "craft", "using": ["stick"], "targets": ["embers"]},
        {"kind": "wait", "until": "dawn"},
    ):
        result = step(state, decode(record), library)
    assert "rest.ended" in kinds(result)
    assert result.state.tick == 58
    assert result.state.protagonist.exposure == 0.0


def test_the_weather_turning_wakes_the_sleeper(tmp_path: Path) -> None:
    def turns(game: dict[str, Any], world: dict[str, Any]) -> None:
        # Fine to begin with; the cold comes in when the front arrives.
        world["weatherConditions"].insert(0, {"id": "fine", "name": "fine weather"})
        climate = world["climates"][0]
        climate["seasons"][0]["weights"] = [
            {"condition": "fine", "weight": 1},
            {"condition": "raw", "weight": 1},
        ]
        climate["transitions"] = [
            {"source": "fine", "target": "raw", "weight": 1},
            {"source": "raw", "target": "raw", "weight": 1},
        ]

    library = build(tmp_path, turns)
    state = begun(library)
    state.weather["rest-test:coast"].condition = "rest-test:fine"
    assert not context_for(library, state).weather().tags
    result = step(state, Wait(until="dawn"), library)
    why = stop(result)
    assert why is not None, kinds(result)
    assert why["reason"] == "weather"
    assert why["detail"] == "raw weather"
    assert why["slept"] < 22


def test_something_turning_up_wakes_the_sleeper(tmp_path: Path) -> None:
    def prowler(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []
        world["locations"][0]["encounters"] = "night-table"
        world["encounterTables"] = [
            {
                "id": "night-table",
                "chance": 1.0,
                "entries": [{"id": "quiet", "weight": 1, "scene": "footsteps"}],
            }
        ]
        world["scenes"] = [
            {
                "id": "footsteps",
                "visible": False,
                "say": ["Footsteps, out in the dark."],
            }
        ]

    library = build(tmp_path, prowler)
    result = step(begun(library), Wait(until="dawn"), library)
    assert stop(result) == {
        "reason": "encounter",
        "tick": 37,
        "slept": 1,
        "detail": None,
    }


def test_a_question_asked_in_the_night_wakes_the_sleeper(tmp_path: Path) -> None:
    def asks(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []
        world["locations"][0]["encounters"] = "night-table"
        world["encounterTables"] = [
            {
                "id": "night-table",
                "chance": 1.0,
                "entries": [{"id": "knock", "weight": 1, "scene": "knock"}],
            }
        ]
        world["scenes"] = [
            {
                "id": "knock",
                "visible": False,
                "say": ["Someone is knocking at the rocks."],
                "choices": [
                    {"prompt": "Answer", "effects": [{"say": "Nobody there."}]},
                    {"prompt": "Lie still", "effects": [{"say": "It stops."}]},
                ],
            }
        ]

    library = build(tmp_path, asks)
    result = step(begun(library), Wait(until="dawn"), library)
    assert stop(result) is not None
    assert result.state.pending is not None
    assert result.state.pending.scene != ""
    # The question is the menu now; resting is not on it.
    assert PROMPT not in [o.prompt for o in result.state.pending.options]


def test_a_world_event_announcing_itself_does_not_wake_the_sleeper(
    tmp_path: Path,
) -> None:
    def gale(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []
        world["pressureEvents"] = [
            {
                "id": "gale",
                "name": "The Gale",
                "scope": "region",
                "regions": ["coast"],
                "pressure": {"ratePerTick": 0.25},
                "onset": {"announce": ["The gale breaks over the camp."]},
                "activeTicks": 3,
            }
        ]

    library = build(tmp_path, gale)
    result = step(begun(library), Wait(until="dawn"), library)
    # It is in the story as the rest runs, and wakes nobody: only what it does
    # (weather that bites, a fight, a question) would.
    assert any(e.kind == "world.event" for e in result.events)
    assert any(
        e.kind == "narrate" and "gale breaks" in e.payload()["text"]
        for e in result.events
    )
    assert stop(result) is None
    assert result.state.tick == 58


def test_the_game_ending_in_the_night_is_reported_as_such(tmp_path: Path) -> None:
    def frail(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["entities"][0]["stats"]["hitpoints"] = {"base": 0.3, "max": 1}
        game["loseConditions"] = [{"expr": "player.pools.hitpoints.current <= 0"}]

    library = build(tmp_path, frail)
    result = step(begun(library), Wait(until="dawn"), library)
    assert result.state.outcome is Outcome.LOST
    assert stop(result) is not None
    assert stop(result)["reason"] == "ended"  # type: ignore[index]
    assert "game.over" in kinds(result)


def test_a_rest_that_reaches_dawn_counts_as_rest_when_the_game_has_it(
    tmp_path: Path,
) -> None:
    def resting(game: dict[str, Any], world: dict[str, Any]) -> None:
        game["rules"]["survival"] = ["exposure", "rest"]
        world["weatherConditions"][0]["tags"] = []

    library = build(tmp_path, resting)
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 10.0
    result = step(state, Wait(until="dawn"), library)
    assert "rest.ended" in kinds(result)
    assert result.state.protagonist.pools["hitpoints"] == 30.0
    assert any(
        e.kind == "stat.changed" and e.payload()["reason"] == "rest"
        for e in result.events
    )


def test_the_menu_option_is_the_same_rest(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    via_wait = step(state, Wait(until="dawn"), library)
    other = begun(library)
    prompts = [o.prompt for o in other.pending.options]  # type: ignore[union-attr]
    via_menu = step(
        other, decode({"kind": "choose", "option": prompts.index(PROMPT)}), library
    )
    assert [e.record() for e in via_wait.events if e.kind != "choices"] == [
        e.record() for e in via_menu.events if e.kind != "choices"
    ]


def test_the_same_log_stops_in_the_same_place_every_time(tmp_path: Path) -> None:
    library = build(tmp_path)
    log: list[dict[str, Any]] = [
        {"kind": "craft", "using": ["flint-and-steel"], "targets": ["tinder", "stick"]},
        {"kind": "wait", "until": "dawn"},
        {"kind": "craft", "using": ["stick"], "targets": ["embers"]},
        {"kind": "wait", "until": "dawn"},
    ]

    def play() -> list[list[dict[str, Any]]]:
        state = begin(library, "rest-test", seed="again").state
        out: list[list[dict[str, Any]]] = []
        for record in log:
            result = step(state, decode(record), library)
            out.append([event_record(e) for e in result.events])
        return out

    first, second = play(), play()
    assert first == second
    assert any(e["kind"] == "rest.interrupted" for batch in first for e in batch)


def event_record(event: Event) -> dict[str, Any]:
    """An event as a record."""
    return event.record()


@pytest.mark.parametrize("seed", ["a", "b", "c"])
def test_a_rest_never_runs_past_its_dawn(tmp_path: Path, seed: str) -> None:
    library = build(tmp_path / seed)
    state = begin(library, "rest-test", seed=seed).state
    result = step(state, Wait(until="dawn"), library)
    # No fire: the cold wakes them at the tick it hurts, or else it is dawn.
    woke = stop(result)
    if woke is None:
        assert result.state.tick == 58
        assert kinds(result).count("rest.ended") == 1
    else:
        assert woke["tick"] == result.state.tick < 58


def test_exposure_beginning_to_bite_is_its_own_reason(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    state.pending = None  # a rest is not begun with a question open
    context = context_for(library, state)
    calm = _Standing(30.0, 0, frozenset(), Protected(), None)
    worse = _Standing(30.0, 1, frozenset(), Protected(), None)
    assert _why_rest_stopped(context, [], calm, worse) == ("exposure", None)
    # Already exposed when the rest began: not news until it is worse.
    assert _why_rest_stopped(context, [], worse, worse) is None
    hurting = _Standing(30.0, 2, frozenset(), Protected(), None)
    assert _why_rest_stopped(context, [], worse, hurting) == ("exposure", None)


def night_watch(*, advance: bool = False) -> Edit:
    """A quest that needs the night and then the morning, in an otherwise calm pack.

    Parameters
    ----------
    advance : bool
        Whether entering the second stage moves the clock three ticks.

    Returns
    -------
    callable
        An edit for `build`.
    """

    def edit(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"][0]["tags"] = []
        entering: list[dict[str, Any]] = (
            [{"advanceTime": {"ticks": 3}}] if advance else []
        )
        world["quests"] = [
            {
                "id": "night-watch",
                "name": "Night Watch",
                "stages": [
                    {
                        "id": "dark",
                        "journal": "Wait for dark.",
                        "complete": [{"dayPart": ["night"]}],
                    },
                    {
                        "id": "light",
                        "journal": "Wait for light.",
                        "onEnter": entering,
                        "complete": [{"dayPart": ["dawn"]}],
                    },
                ],
            }
        ]
        game["quests"] = ["night-watch"]
        game["winConditions"] = [{"questComplete": "night-watch"}]

    return edit


def test_a_quest_stage_that_completes_mid_rest_is_seen_and_a_win_is_told_after_dawn(
    tmp_path: Path,
) -> None:
    library = build(tmp_path, night_watch())
    result = step(begun(library), Wait(until="dawn"), library)
    quest = [e.payload() for e in result.events if e.kind == "quest.updated"]
    assert [q["status"] for q in quest] == ["active", "complete"]
    assert [q["stage"] for q in quest][0] == "light"
    ordered = kinds(result)
    assert ordered.index("rest.ended") < ordered.index("game.over")
    assert result.state.outcome is Outcome.WON


def test_a_quest_that_moves_the_clock_mid_rest_does_not_carry_it_past_dawn(
    tmp_path: Path,
) -> None:
    library = build(tmp_path, night_watch(advance=True))
    result = step(begun(library), Wait(until="dawn"), library)
    assert result.state.tick == 58
    ended = [e.payload() for e in result.events if e.kind == "rest.ended"]
    assert ended == [{"reason": "dawn", "tick": 58, "slept": 22}]


def resting(start: int | None = None, **rules: Any) -> Edit:
    """A calm pack where the `rest` survival rule is on.

    Parameters
    ----------
    start : int or None
        Where the clock starts, if not at dusk.
    **rules : Any
        Further `game.rules`.

    Returns
    -------
    callable
        An edit for `build`.
    """

    def edit(game: dict[str, Any], world: dict[str, Any]) -> None:
        game["rules"]["survival"] = ["exposure", "rest"]
        game["rules"].update(rules)
        world["weatherConditions"][0]["tags"] = []
        if start is not None:
            game["world"]["startTick"] = start

    return edit


def test_a_short_rest_refills_a_fraction(tmp_path: Path) -> None:
    library = build(tmp_path, resting(start=52))
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 2.0
    result = step(state, Wait(until="dawn"), library)
    assert [e.payload()["slept"] for e in result.events if e.kind == "rest.ended"] == [
        6
    ]
    # Six ticks of an eight-tick night: three quarters of the range.
    assert result.state.protagonist.pools["hitpoints"] == pytest.approx(24.5)


def test_an_interrupted_rest_refills_nothing(tmp_path: Path) -> None:
    def cold(game: dict[str, Any], world: dict[str, Any]) -> None:
        game["rules"]["survival"] = ["exposure", "rest"]

    library = build(tmp_path, cold)
    state = begun(library)
    state.protagonist.pools["stamina"] = 1.0
    result = step(state, Wait(until="dawn"), library)
    assert stop(result) is not None
    assert result.state.protagonist.pools["stamina"] == 1.0
    assert not any(
        e.kind == "stat.changed" and e.payload()["reason"] == "rest"
        for e in result.events
    )


def test_a_game_lost_on_the_dawn_tick_is_not_undone_by_the_refill(
    tmp_path: Path,
) -> None:
    def doomed(game: dict[str, Any], world: dict[str, Any]) -> None:
        resting()(game, world)
        game["loseConditions"] = [{"dayPart": ["dawn"]}]

    library = build(tmp_path, doomed)
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 5.0
    result = step(state, Wait(until="dawn"), library)
    assert result.state.outcome is Outcome.LOST
    assert stop(result) is not None
    assert stop(result)["reason"] == "ended"  # type: ignore[index]
    assert "rest.ended" not in kinds(result)
    assert result.state.protagonist.pools["hitpoints"] == 5.0


def test_damage_on_the_dawn_tick_still_ends_the_rest_at_dawn_with_no_refill(
    tmp_path: Path,
) -> None:
    def last_tick(game: dict[str, Any], world: dict[str, Any]) -> None:
        game["rules"]["survival"] = ["exposure", "rest"]
        game["world"]["startTick"] = 57

    library = build(tmp_path, last_tick)
    state = begun(library)
    state.protagonist.exposure = 0.9
    state.protagonist.pools["hitpoints"] = 10.0
    result = step(state, Wait(until="dawn"), library)
    assert stop(result) is None
    assert "rest.ended" in kinds(result)
    assert result.state.protagonist.pools["hitpoints"] < 10.0


def test_a_wait_until_without_the_menu_option_is_a_plain_wait_with_no_refill(
    tmp_path: Path,
) -> None:
    def quiet(game: dict[str, Any], world: dict[str, Any]) -> None:
        resting()(game, world)
        game["rules"].pop("restPrompt")

    library = build(tmp_path, quiet)
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 2.0
    result = step(state, Wait(until="dawn"), library)
    assert result.state.tick == 58
    assert "rest.ended" in kinds(result)
    assert result.state.protagonist.pools["hitpoints"] == 2.0


def test_only_a_night_rest_to_dawn_refills(tmp_path: Path) -> None:
    library = build(tmp_path, resting(start=20))  # by day
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 2.0
    by_day = step(state, Wait(until="dawn"), library)
    assert "rest.ended" in kinds(by_day)
    assert by_day.state.protagonist.pools["hitpoints"] == 2.0

    library = build(tmp_path / "dusk", resting())
    state = begun(library)
    state.protagonist.pools["hitpoints"] = 2.0
    to_night = step(state, Wait(until="night"), library)
    assert "rest.ended" in kinds(to_night)
    assert to_night.state.protagonist.pools["hitpoints"] == 2.0


def turning(*, roofed: bool) -> Edit:
    """Fine weather that turns raw mid-rest, with or without a fire kept up.

    Parameters
    ----------
    roofed : bool
        Whether a long-lived fire keeps off most of the cold.

    Returns
    -------
    callable
        An edit for `build`.
    """

    def edit(game: dict[str, Any], world: dict[str, Any]) -> None:
        world["weatherConditions"].insert(0, {"id": "fine", "name": "fine weather"})
        climate = world["climates"][0]
        climate["seasons"][0]["weights"] = [
            {"condition": "fine", "weight": 1},
            {"condition": "raw", "weight": 1},
        ]
        climate["transitions"] = [
            {"source": "fine", "target": "raw", "weight": 1},
            {"source": "raw", "target": "raw", "weight": 1},
        ]
        if roofed:
            world["locations"][0]["entities"] = ["banked-fire"]

    return edit


def test_weather_that_mostly_does_not_get_through_does_not_wake_the_sleeper(
    tmp_path: Path,
) -> None:
    library = build(tmp_path, turning(roofed=True))
    state = begun(library)
    state.weather["rest-test:coast"].condition = "rest-test:fine"
    result = step(state, Wait(until="dawn"), library)
    assert any(e.kind == "weather.changed" for e in result.events)
    assert stop(result) is None
    assert result.state.tick == 58

    library = build(tmp_path / "bare", turning(roofed=False))
    state = begun(library)
    state.weather["rest-test:coast"].condition = "rest-test:fine"
    result = step(state, Wait(until="dawn"), library)
    assert stop(result) is not None
    assert stop(result)["reason"] == "weather"  # type: ignore[index]
