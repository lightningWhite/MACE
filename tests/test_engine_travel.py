"""Travel as a process: legs, waypoints, weather, and being stopped partway.

The point of routes having a length is that a journey is something that
happens rather than something that resolves. What has to be true for that to
pay off: bad weather costs real hours, a waypoint on the road is met whether
you chose it or not, a journey that stops can be carried on or turned back,
and a bridge with a troll on it keeps stopping you until you deal with it.
"""

from pathlib import Path
from typing import Any

import yaml

from conftest import game_pack
from mace.content import load_library
from mace.engine.actions import Choose
from mace.engine.step import StepResult, begin, step

REPO_ROOT = Path(__file__).resolve().parent.parent

WET = [
    {"id": "clear", "name": "clear"},
    {"id": "slog", "name": "heavy going", "travelMultiplier": 2.0, "tags": ["wet"]},
    {
        "id": "storm",
        "name": "storm",
        "travelMultiplier": 2.0,
        "blocksTravel": True,
        "tags": ["wet"],
    },
]


def road_pack(
    root: Path,
    *,
    route: dict[str, Any] | None = None,
    locations: list[dict[str, Any]] | None = None,
    regions: list[dict[str, Any]] | None = None,
    weather: str | None = None,
    extra_entities: list[dict[str, Any]] | None = None,
    extra_world: dict[str, Any] | None = None,
) -> Any:
    """A pack with one road worth walking.

    Parameters
    ----------
    root : Path
        Where to write it.
    route : dict or None
        Fields to merge into the road.
    locations : list or None
        Locations, replacing the defaults.
    regions : list or None
        Regions, replacing the single flat `valley` default.
    weather : str or None
        A condition to pin over the starting location.
    extra_entities : list or None
        Entities to add alongside the default protagonist and coin.
    extra_world : dict or None
        More top-level world content (tables, scenes) to merge in.

    Returns
    -------
    Library
        The loaded library.
    """
    road: dict[str, Any] = {
        "id": "road",
        "name": "The Road",
        "from": "home",
        "to": "castle",
        "ticks": 6,
        "legDescriptions": ["The road goes on."],
    }
    road.update(route or {})

    home: dict[str, Any] = {
        "id": "home",
        "name": "Home",
        "region": "valley",
        "exits": [{"to": "castle", "route": "road"}],
    }
    if weather is not None:
        home["climate"] = {"condition": weather}

    people: list[dict[str, Any]] = [
        {
            "id": "hero",
            "kind": "actor",
            "name": "Hero",
            "playable": True,
            "stats": {
                "hitpoints": {"base": 20, "max": 20},
                "stamina": {"base": 10, "max": 10},
            },
        },
        {"id": "gold", "kind": "item", "name": "Gold", "item": {"baseValue": 1}},
        *(extra_entities or []),
    ]

    game_pack(
        root,
        game={
            "world": {"startRegion": "valley", "startTick": 20},
            # Reaching the castle must not end the game: several of these
            # tests walk the road back again.
            "winConditions": [{"flag": {"entity": "hero", "flag": "mustered"}}],
        },
        world={
            "entities": people,
            "weatherConditions": WET,
            "climates": [
                {
                    "id": "still",
                    "seasons": [
                        {
                            "id": "spring",
                            "weights": [{"condition": "clear", "weight": 1}],
                        }
                    ],
                    "transitions": [
                        {"source": "clear", "target": "clear", "weight": 1}
                    ],
                }
            ],
            "regions": regions or [{"id": "valley", "climate": "still"}],
            "routes": [road],
            "locations": locations
            or [
                home,
                {"id": "castle", "name": "The Castle", "region": "valley"},
                {"id": "bridge", "name": "The Bridge", "region": "valley"},
            ],
            **(extra_world or {}),
        },
    )
    return load_library(root)


def kinds(result: Any) -> list[str]:
    """The kinds of one step's events.

    Parameters
    ----------
    result : StepResult
        A step.

    Returns
    -------
    list of str
        Event kinds, in order.
    """
    return [event.kind for event in result.events]


def legs(result: Any) -> list[dict[str, Any]]:
    """The travel-leg events of one step.

    Parameters
    ----------
    result : StepResult
        A step.

    Returns
    -------
    list of dict
        Their payloads.
    """
    return [e.payload() for e in result.events if e.kind == "travel.leg"]


def moved(result: StepResult) -> dict[str, Any] | None:
    """The arrival event of one step, if it arrived.

    Parameters
    ----------
    result : StepResult
        A step.

    Returns
    -------
    dict or None
        The payload of the `moved` event.
    """
    for event in result.events:
        if event.kind == "moved":
            return event.payload()
    return None


# ── Legs ─────────────────────────────────────────────────────────────────────


def test_a_journey_is_walked_leg_by_leg(tmp_path: Path) -> None:
    library = road_pack(tmp_path)
    result = begin(library, "tiny")
    result = step(result.state, Choose(0), library)

    assert [leg["leg"] for leg in legs(result)] == [1, 2, 3, 4, 5, 6]
    assert all(leg["of"] == 6 for leg in legs(result))
    assert result.state.location == "tiny:castle"


def test_time_is_reported_once_for_the_whole_journey(tmp_path: Path) -> None:
    """Six legs is one `world.time`, not six: three hours went by, not six halves."""
    library = road_pack(tmp_path)
    result = begin(library, "tiny")
    result = step(result.state, Choose(0), library)
    assert kinds(result).count("world.time") == 1
    assert moved(result) == {
        "from": "tiny:home",
        "to": "tiny:castle",
        "route": "tiny:road",
        "ticks": 6,
    }


def test_an_exit_with_no_route_is_a_doorway_not_a_road(tmp_path: Path) -> None:
    library = road_pack(
        tmp_path,
        locations=[
            {
                "id": "home",
                "name": "Home",
                "region": "valley",
                "exits": [{"to": "castle"}],
            },
            {"id": "castle", "name": "The Castle", "region": "valley"},
        ],
    )
    result = begin(library, "tiny")
    result = step(result.state, Choose(0), library)
    assert legs(result) == []
    assert result.state.location == "tiny:castle"


# ── Weather ──────────────────────────────────────────────────────────────────


def test_bad_weather_makes_the_road_longer(tmp_path: Path) -> None:
    """A six-tick road at a two-times multiplier is twelve ticks of walking."""
    fair = road_pack(tmp_path / "fair")
    result = step(begin(fair, "tiny").state, Choose(0), fair)
    assert moved(result) == {
        "from": "tiny:home",
        "to": "tiny:castle",
        "route": "tiny:road",
        "ticks": 6,
    }

    foul = road_pack(tmp_path / "foul", weather="slog")
    result = step(begin(foul, "tiny").state, Choose(0), foul)
    assert moved(result) is not None
    assert moved(result)["ticks"] == 12  # type: ignore[index]
    # The road is still six legs long. It just took twice as long to walk.
    assert [leg["leg"] for leg in legs(result)] == [1, 2, 3, 4, 5, 6]


def test_climbing_into_the_mountains_makes_the_road_longer(tmp_path: Path) -> None:
    """A road gaining 1000 units of elevation costs extra, on top of weather."""
    flat = road_pack(tmp_path / "flat")
    result = step(begin(flat, "tiny").state, Choose(0), flat)
    assert moved(result) is not None
    assert moved(result)["ticks"] == 6  # type: ignore[index]

    climbing = road_pack(
        tmp_path / "climbing",
        regions=[
            {"id": "foothills", "climate": "still", "elevation": 0},
            {"id": "summit", "climate": "still", "elevation": 1000},
        ],
        locations=[
            {
                "id": "home",
                "name": "Home",
                "region": "foothills",
                "exits": [{"to": "castle", "route": "road"}],
            },
            {"id": "castle", "name": "The Castle", "region": "summit"},
        ],
    )
    result = step(begin(climbing, "tiny").state, Choose(0), climbing)
    assert moved(result) is not None
    # 1.0 + 1000/1000 == 2.0, so the six-tick road takes twelve.
    assert moved(result)["ticks"] == 12  # type: ignore[index]


def test_descending_costs_nothing_extra(tmp_path: Path) -> None:
    """Coming down the mountain isn't rewarded, but it isn't punished either."""
    library = road_pack(
        tmp_path,
        regions=[
            {"id": "summit", "climate": "still", "elevation": 2000},
            {"id": "foothills", "climate": "still", "elevation": 0},
        ],
        locations=[
            {
                "id": "home",
                "name": "Home",
                "region": "summit",
                "exits": [{"to": "castle", "route": "road"}],
            },
            {"id": "castle", "name": "The Castle", "region": "foothills"},
        ],
    )
    result = step(begin(library, "tiny").state, Choose(0), library)
    assert moved(result) is not None
    assert moved(result)["ticks"] == 6  # type: ignore[index]


def test_a_closed_road_cannot_be_set_out_on(tmp_path: Path) -> None:
    library = road_pack(tmp_path, weather="storm")
    result = begin(library, "tiny")
    result = step(result.state, Choose(0), library)
    assert kinds(result) == ["engine.rule-failed"]
    assert "the road is closed" in result.events[0].payload()["message"]
    assert result.state.location == "tiny:home"


# ── Waypoints ────────────────────────────────────────────────────────────────


def test_a_waypoint_is_met_whether_you_chose_it_or_not(tmp_path: Path) -> None:
    library = road_pack(
        tmp_path, route={"waypoints": [{"location": "bridge", "atTick": 3}]}
    )
    result = begin(library, "tiny")
    result = step(result.state, Choose(0), library)

    stops = [leg["waypoint"] for leg in legs(result) if leg["waypoint"]]
    assert stops == ["tiny:bridge"]
    assert result.state.location == "tiny:castle"


def test_waypoints_with_no_tick_are_spaced_evenly(tmp_path: Path) -> None:
    library = road_pack(
        tmp_path,
        route={"ticks": 6, "waypoints": [{"location": "bridge"}]},
    )
    result = step(begin(library, "tiny").state, Choose(0), library)
    reached = [leg for leg in legs(result) if leg["waypoint"]]
    assert reached and reached[0]["leg"] == 3


def test_a_waypoint_is_mirrored_when_the_road_is_walked_the_other_way(
    tmp_path: Path,
) -> None:
    """The bridge is three ticks from home whichever end you started at."""
    library = road_pack(
        tmp_path,
        route={"waypoints": [{"location": "bridge", "atTick": 2}]},
        locations=[
            {
                "id": "home",
                "name": "Home",
                "region": "valley",
                "exits": [{"to": "castle", "route": "road"}],
            },
            {
                "id": "castle",
                "name": "The Castle",
                "region": "valley",
                "exits": [{"to": "home", "route": "road"}],
            },
            {"id": "bridge", "name": "The Bridge", "region": "valley"},
        ],
    )
    result = step(begin(library, "tiny").state, Choose(0), library)
    outbound = [leg["leg"] for leg in legs(result) if leg["waypoint"]]
    assert outbound == [2]

    back = step(result.state, Choose(0), library)
    homeward = [leg["leg"] for leg in legs(back) if leg["waypoint"]]
    assert homeward == [4]


# ── Being stopped ────────────────────────────────────────────────────────────


def barred(
    tmp_path: Path, *, barred_text: str | None = None, guard: bool = False
) -> Any:
    """A road with a bridge on it that will not let you past.

    Parameters
    ----------
    tmp_path : Path
        Where to write the pack.
    barred_text : str or None
        The waypoint's `barredText`, if it has one.
    guard : bool
        Whether somebody (an actor, Old Mag) stands at the bridge beside the
        gate.

    Returns
    -------
    Library
        The loaded library.
    """
    stop: dict[str, Any] = {
        "location": "bridge",
        "atTick": 3,
        "stopIf": [{"flag": {"entity": "gate", "flag": "open", "is": False}}],
    }
    if barred_text is not None:
        stop["barredText"] = barred_text
    extra = [{"id": "gate", "kind": "fixture", "name": "The Gate"}]
    if guard:
        extra.append({"id": "mag", "kind": "actor", "name": "Old Mag"})
    return road_pack(
        tmp_path,
        route={"waypoints": [stop]},
        locations=[
            {
                "id": "home",
                "name": "Home",
                "region": "valley",
                "exits": [{"to": "castle", "route": "road"}],
            },
            {"id": "castle", "name": "The Castle", "region": "valley"},
            {
                "id": "bridge",
                "name": "The Bridge",
                "region": "valley",
                "entities": ["gate", "mag"] if guard else ["gate"],
            },
        ],
        extra_entities=extra,
    )


def stopped_for(result: Any) -> str:
    """The reason the journey stopped, from its `travel.interrupted` event."""
    reason: str = next(
        e.payload()["reason"] for e in result.events if e.kind == "travel.interrupted"
    )
    return reason


def test_a_barred_way_with_nobody_there_says_only_that(tmp_path: Path) -> None:
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    # The gate is a fixture, not somebody: nobody to name.
    assert stopped_for(result) == "the way is barred"


def test_a_barred_way_names_who_is_standing_in_it(tmp_path: Path) -> None:
    library = barred(tmp_path, guard=True)
    result = step(begin(library, "tiny").state, Choose(0), library)
    assert stopped_for(result) == "Old Mag bars the way"

    onward = [
        index
        for event in result.events
        if event.kind == "choices"
        for index, option in enumerate(event.payload()["options"])
        if option["prompt"].startswith("Carry on")
    ][0]
    again = step(result.state, Choose(onward), library)
    assert stopped_for(again) == "Old Mag still bars the way"


def test_a_waypoints_barred_text_is_told_before_the_stop(tmp_path: Path) -> None:
    library = barred(tmp_path, barred_text="A gate of black iron, chained shut.")
    result = step(begin(library, "tiny").state, Choose(0), library)
    said = [
        (e.kind, e.payload().get("text"))
        for e in result.events
        if e.kind in {"narrate", "travel.interrupted"}
    ]
    told = said.index(("narrate", "A gate of black iron, chained shut."))
    stop = [kind for kind, _text in said].index("travel.interrupted")
    assert told < stop


def test_a_stop_condition_ends_the_journey_where_it_stands(tmp_path: Path) -> None:
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)

    assert "travel.interrupted" in kinds(result)
    assert result.state.location == "tiny:bridge"
    assert result.state.journey is not None
    assert result.state.journey.blocked_at == "tiny:bridge"


def test_an_interrupted_journey_offers_carrying_on_or_turning_back(
    tmp_path: Path,
) -> None:
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    prompts = [
        option["prompt"]
        for event in result.events
        if event.kind == "choices"
        for option in event.payload()["options"]
    ]
    assert "Carry on to The Castle" in prompts
    assert "Turn back to Home" in prompts


def test_carrying_on_while_still_barred_costs_nothing_and_gets_nowhere(
    tmp_path: Path,
) -> None:
    """Trying the bridge again while the troll is still owed is not a free pass."""
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    at = result.state.tick

    onward = [
        index
        for event in result.events
        if event.kind == "choices"
        for index, option in enumerate(event.payload()["options"])
        if option["prompt"].startswith("Carry on")
    ][0]
    result = step(result.state, Choose(onward), library)

    assert result.state.location == "tiny:bridge"
    assert result.state.tick == at
    assert "travel.interrupted" in kinds(result)


def test_once_the_way_clears_the_journey_carries_on(tmp_path: Path) -> None:
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    result.state.entities["tiny:gate"].flags.add("open")

    onward = [
        index
        for event in result.events
        if event.kind == "choices"
        for index, option in enumerate(event.payload()["options"])
        if option["prompt"].startswith("Carry on")
    ][0]
    result = step(result.state, Choose(onward), library)

    assert result.state.location == "tiny:castle"
    assert result.state.journey is None


def test_turning_back_walks_the_road_again(tmp_path: Path) -> None:
    """Turning round is a decision with a cost, not an undo."""
    library = barred(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    at_bridge = result.state.tick

    back = [
        index
        for event in result.events
        if event.kind == "choices"
        for index, option in enumerate(event.payload()["options"])
        if option["prompt"].startswith("Turn back")
    ][0]
    result = step(result.state, Choose(back), library)

    assert result.state.location == "tiny:home"
    assert result.state.tick > at_bridge
    assert result.state.journey is None


# ── The shipped game ─────────────────────────────────────────────────────────


def test_the_bridge_on_the_north_road_is_a_waypoint() -> None:
    """You do not choose to visit the Old Bridge; it is in the way."""
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="mace")
    result = step(result.state, Choose(3), library)

    assert result.state.location == "peasants-quest:troll-bridge"
    assert result.state.journey is not None
    assert result.state.journey.destination == "peasants-quest:hagans-castle"


# ── Terrain ──────────────────────────────────────────────────────────────────


def terrain_pack(tmp_path: Path, *, weather: str, surface: dict[str, Any]) -> Any:
    """A road with a named surface, under a pinned condition.

    Parameters
    ----------
    tmp_path : Path
        Where to write the pack.
    weather : str
        The condition pinned over home.
    surface : dict
        The terrain definition.

    Returns
    -------
    Library
        The loaded library.
    """
    library = road_pack(
        tmp_path,
        weather=weather,
        route={
            "id": "road",
            "from": "home",
            "to": "castle",
            "ticks": 4,
            "terrain": surface["id"],
        },
    )
    del library

    path = tmp_path / "tiny" / "terrains.yml"
    path.write_text(yaml.safe_dump({"terrains": [surface]}, sort_keys=False))
    return load_library(tmp_path)


def test_terrain_multiplies_on_top_of_the_weather(tmp_path: Path) -> None:
    """Rain on a paved road is an inconvenience; rain on a track is mud."""
    good = terrain_pack(
        tmp_path / "good",
        weather="slog",
        surface={
            "id": "paved",
            "travelMultiplier": 1.0,
            "inWeather": [{"tag": "wet", "multiplier": 1.0}],
        },
    )
    bad = terrain_pack(
        tmp_path / "bad",
        weather="slog",
        surface={
            "id": "track",
            "travelMultiplier": 1.0,
            "inWeather": [{"tag": "wet", "multiplier": 2.0}],
        },
    )

    quick = moved(step(begin(good, "tiny").state, Choose(0), good))
    slow = moved(step(begin(bad, "tiny").state, Choose(0), bad))
    assert quick is not None and slow is not None
    assert slow["ticks"] > quick["ticks"]


def test_only_the_worst_weather_tag_counts(tmp_path: Path) -> None:
    """A wet, cold, windy night should be bad, not impossible."""
    library = terrain_pack(
        tmp_path,
        weather="slog",
        surface={
            "id": "track",
            "travelMultiplier": 1.0,
            "inWeather": [
                {"tag": "wet", "multiplier": 2.0},
                {"tag": "cold", "multiplier": 3.0},
            ],
        },
    )
    surface = library.pack("tiny").terrains["track"]
    assert surface.cost(("wet", "cold")) == 3.0
    assert surface.cost(()) == 1.0


# ── Legs that say something new ──────────────────────────────────────────────


def test_a_leg_never_says_what_the_last_leg_said(tmp_path: Path) -> None:
    """Drawn with replacement, two lines on a road repeat about half the time."""
    library = road_pack(
        tmp_path,
        route={
            "ticks": 40,
            "legDescriptions": ["Stones.", "Mud.", "Bracken."],
        },
    )
    result = step(begin(library, "tiny").state, Choose(0), library)
    told = [leg["text"] for leg in legs(result)]
    assert len(told) == 40
    assert all(a != b for a, b in zip(told, told[1:], strict=False))
    assert set(told) == {"Stones.", "Mud.", "Bracken."}


def test_a_road_with_one_line_has_no_choice_but_to_repeat_it(tmp_path: Path) -> None:
    library = road_pack(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    assert {leg["text"] for leg in legs(result)} == {"The road goes on."}


# ── Setting out, and being stopped on the road ───────────────────────────────


def on_the_road(tmp_path: Path) -> Any:
    """A road with a description whose first leg meets someone who asks a question.

    Parameters
    ----------
    tmp_path : Path
        Where to write the pack.

    Returns
    -------
    Library
        The loaded library.
    """
    return road_pack(
        tmp_path,
        route={
            "description": ["The last fields end at a line of white stones."],
            "encounters": "ambush",
        },
        extra_world={
            "encounterTables": [
                {
                    "id": "ambush",
                    "chance": 1.0,
                    "entries": [{"id": "asks", "weight": 1, "scene": "asks"}],
                }
            ],
            "scenes": [
                {
                    "id": "asks",
                    "visible": False,
                    "say": ["Someone blocks the way."],
                    "choices": [{"prompt": "Push past", "goto": "quiet"}],
                },
                {"id": "quiet", "visible": False, "say": ["It lets you by."]},
            ],
        },
    )


def test_the_road_is_described_before_anything_happens_on_it(tmp_path: Path) -> None:
    library = on_the_road(tmp_path)
    result = step(begin(library, "tiny").state, Choose(0), library)
    said = [
        event.payload()["text"] for event in result.events if event.kind == "narrate"
    ]
    assert said[:2] == [
        "The last fields end at a line of white stones.",
        "Someone blocks the way.",
    ]
    order = kinds(result)
    assert order.index("travel.leg") < order.index("encounter")


def test_a_player_stopped_by_an_encounter_is_on_the_road(tmp_path: Path) -> None:
    from mace.session import Session

    library = on_the_road(tmp_path)
    session = Session.begin(library, "tiny")
    session.perform(Choose(0))

    assert session.state.location == "tiny:home"
    view = session.view()
    journey = view.atlas.journey
    assert journey is not None
    assert (journey.name, journey.origin_name, journey.destination_name) == (
        "The Road",
        "Home",
        "The Castle",
    )
    assert journey.on_road
    assert journey.stage == "setting-out"
    # The map does not also say they are standing at the place they left.
    assert view.atlas.here is None
    assert [p.standing for p in view.atlas.places if p.location == "tiny:home"] == [
        "visited"
    ]
    session.perform(Choose(session.offered.index("Push past")))
    prompts = session.offered
    assert "Carry on to The Castle" in prompts
    assert "Turn back to Home" in prompts


def test_a_player_stopped_at_a_waypoint_is_at_the_waypoint(tmp_path: Path) -> None:
    from mace.session import Session

    library = barred(tmp_path)
    session = Session.begin(library, "tiny")
    session.perform(Choose(0))

    view = session.view()
    assert view.atlas.journey is not None
    assert not view.atlas.journey.on_road
    assert view.atlas.here == "tiny:bridge"


def test_past_a_waypoint_an_encounter_finds_you_on_the_road(tmp_path: Path) -> None:
    from mace.session import Session

    library = road_pack(
        tmp_path,
        route={
            "waypoints": [{"location": "bridge", "atTick": 2}],
            "encounters": "ambush",
        },
        extra_world={
            "encounterTables": [
                {
                    "id": "ambush",
                    "chance": 1.0,
                    # Only once the bridge is behind: the first legs are quiet.
                    "entries": [
                        {
                            "id": "asks",
                            "weight": 1,
                            "scene": "asks",
                            "when": [{"atLocation": {"location": "bridge"}}],
                        }
                    ],
                }
            ],
            "scenes": [
                {
                    "id": "asks",
                    "visible": False,
                    "say": ["Someone blocks the way."],
                    "choices": [{"prompt": "Push past", "goto": "quiet"}],
                },
                {"id": "quiet", "visible": False, "say": ["It lets you by."]},
            ],
        },
    )
    session = Session.begin(library, "tiny")
    session.perform(Choose(0))
    for _ in range(12):
        journey = session.state.journey
        if journey is not None and "tiny:bridge" in journey.passed:
            break
        for prompt in ("Push past", "Carry on to The Castle"):
            if prompt in session.offered:
                session.perform(Choose(session.offered.index(prompt)))
                break
    journey = session.state.journey
    assert journey is not None and "tiny:bridge" in journey.passed
    assert session.state.location == "tiny:bridge"
    under = session.view().atlas.journey
    assert under is not None and under.on_road
    assert session.view().atlas.here is None
