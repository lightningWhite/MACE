"""What stands here, and what you made: the place view and the map.

docs/15-crafting.md § "What stands here" (step 4e, finding 5).
"""

from pathlib import Path
from typing import Any

from craft_support import ITEMS, act, library
from mace.cli.map import draw
from mace.cli.play import here_line
from mace.engine.actions import Choose, Craft, Interact, Wait
from mace.engine.state import GameState
from mace.engine.step import begin
from mace.session.view import Atlas, Fixture, Made, Place, view
from test_craft_world import CLIMATE, home

THINGS: list[dict[str, Any]] = [
    {
        "id": "fire",
        "kind": "fixture",
        "name": "Campfire",
        "stand": "beside",
        "shelter": {"cold": 0.8},
        "lifespan": {"ticks": 2, "becomes": "stub"},
    },
    {
        "id": "stub",
        "kind": "fixture",
        "name": "Stub",
        "shelter": {"cold": 0.2},
        "lifespan": {"ticks": 50},
    },
    {
        "id": "lean-to",
        "kind": "fixture",
        "name": "Lean-To",
        "stand": "under",
        "shelter": {"wet": 0.9},
    },
    {"id": "boulder", "kind": "fixture", "name": "Boulder"},
    {"id": "ash", "kind": "fixture", "name": "Ash"},
    {"id": "snare", "kind": "fixture", "name": "Snare", "scenes": ["s-nothing"]},
    {
        "id": "torch",
        "kind": "fixture",
        "name": "Torch",
        "lifespan": {"ticks": 2, "becomes": "stub"},
    },
    {
        "id": "secret",
        "kind": "fixture",
        "name": "Secret",
        "visible": False,
        "shelter": {"cold": 0.1},
    },
]

#: Scenes that set each thing down, as an author's scene would (made: false).
MAKERS = ["fire", "lean-to", "boulder", "ash", "snare", "secret", "torch"]


def opened(root: Path, here: tuple[str, ...] = ()) -> tuple[Any, GameState]:
    """A little world with scenes that set things down, and a recipe for a fire."""
    scenes: list[dict[str, Any]] = [
        {"id": f"make-{name}", "say": ["."], "effects": [{"place": name}]}
        for name in MAKERS
    ]
    scenes += [
        {"id": "s-nothing", "say": ["."], "effects": []},
        {
            "id": "claimed",
            "say": ["."],
            "effects": [{"place": {"entity": "lean-to", "made": True}}],
        },
        {
            "id": "to-meadow",
            "say": ["."],
            "effects": [{"place": {"entity": "fire", "at": "meadow"}}],
        },
        {"id": "douse", "say": ["."], "effects": [{"replaceEntity": {"with": "ash"}}]},
    ]
    lib = library(
        root,
        carrying={"vine": 4, "moss": 4},
        recipes=[
            {
                "id": "light",
                "name": "Light",
                "verb": "lash",
                "targets": [{"tag": "tinder"}],
                "output": [{"place": "fire"}],
            },
            {
                "id": "raise",
                "name": "Raise",
                "verb": "lash",
                "targets": [{"item": "vine", "qty": 2}],
                "output": [{"item": "frame"}],
                "effects": [{"place": "lean-to"}],
            },
        ],
        items=[*ITEMS, *THINGS],
        extra={
            **CLIMATE,
            "locations": [
                home(*here),
                {"id": "meadow", "name": "Meadow", "exits": [{"to": "home"}]},
                {"id": "cove", "name": "Cove", "region": "valley"},
                {"id": "castle", "name": "Castle"},
            ],
            "scenes": scenes,
        },
    )
    return lib, begin(lib, "tiny").state


def make(lib: Any, state: GameState, name: str) -> None:
    act(state, lib, Interact(f"make-{name}"))


def mine(state: GameState) -> dict[str, bool]:
    """Instance id to `made`, for everything but the hero."""
    return {
        key: one.made
        for key, one in sorted(state.entities.items())
        if key != "tiny:hero"
    }


def standing(lib: Any, state: GameState) -> dict[str, tuple[tuple[str, int], ...]]:
    """Location to what is marked there, as (name, count)."""
    return {
        p.location: tuple((m.name, m.count) for m in p.made_here)
        for p in view(lib, state).atlas.places
        if p.made_here
    }


# -- Where `made` comes from ---------------------------------------------------


def test_a_recipe_place_output_is_made_and_so_is_its_successor(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Craft(targets=("moss",)))
    [fire] = [k for k in state.entities if "fire" in k]
    assert state.entities[fire].made
    act(state, lib, Wait(3))
    assert [k for k in state.entities if "fire" in k] == []
    [stub] = [k for k in state.entities if "stub" in k]
    assert state.entities[stub].made  # becomes inherits
    assert standing(lib, state) == {"tiny:home": (("Stub", 1),)}


def test_a_place_effect_run_by_a_recipe_is_made(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Craft(targets=("vine", "vine")))
    assert mine(state) == {"tiny:lean-to": True}


def test_a_scene_place_is_not_made_unless_it_says_so(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    make(lib, state, "lean-to")
    assert mine(state) == {"tiny:lean-to": False}
    assert view(lib, state).atlas.places[0].made_here == ()
    act(state, lib, Interact("claimed"))
    assert mine(state) == {"tiny:lean-to": False, "tiny:lean-to#2": True}
    assert standing(lib, state) == {"tiny:home": (("Lean-To", 1),)}


def test_an_authored_fixture_burning_down_stays_not_made(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, here=("torch",))
    assert mine(state) == {"tiny:torch": False}
    act(state, lib, Wait(3))
    assert mine(state) == {"tiny:stub": False}
    assert standing(lib, state) == {}
    assert [(f.name, f.count) for f in view(lib, state).here] == [("Stub", 1)]


def test_replace_entity_inherits_made_either_way(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, here=("torch",))
    act(state, lib, Craft(targets=("moss",)))  # a made fire beside the torch
    assert mine(state) == {"tiny:fire": True, "tiny:torch": False}
    act(state, lib, Wait(3))  # both burn down
    assert mine(state) == {"tiny:stub": False, "tiny:stub#2": True}


def test_two_instances_of_one_definition_are_each_handled(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    make(lib, state, "torch")
    make(lib, state, "torch")
    act(state, lib, Craft(targets=("moss",)))
    act(state, lib, Craft(targets=("moss",)))
    act(state, lib, Wait(3))
    made = sorted(mine(state).values())
    assert made == [False, False, True, True]
    assert standing(lib, state) == {"tiny:home": (("Stub", 2),)}
    assert [(f.name, f.count) for f in view(lib, state).here] == [("Stub", 4)]


# -- The place list and the map -----------------------------------------------


def test_nothing_made_and_only_scenery_says_nothing(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, here=("boulder",))
    assert view(lib, state).here == ()
    assert standing(lib, state) == {}


def test_a_made_fire_is_here_and_on_the_map_until_it_burns_out(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Craft(targets=("moss",)))
    now = view(lib, state)
    assert now.here == (Fixture("Campfire", "beside", 1),)
    assert standing(lib, state) == {"tiny:home": (("Campfire", 1),)}
    state.entities["tiny:fire"].lifespan = 0
    act(state, lib, Wait(1))
    gone = view(lib, state)
    assert [f.name for f in gone.here] == ["Stub"]  # embers stand in its place


def test_a_made_thing_without_a_successor_vanishes(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Craft(targets=("moss",)))
    act(state, lib, Wait(3))
    act(state, lib, Wait(60))  # the stub burns out too
    assert view(lib, state).here == ()
    assert standing(lib, state) == {}


def test_the_stand_code_is_content_and_shelter_alone_says_nothing(
    tmp_path: Path,
) -> None:
    lib, state = opened(tmp_path)
    make(lib, state, "lean-to")
    make(lib, state, "fire")
    act(state, lib, Craft(targets=("moss",)))
    act(state, lib, Wait(3))  # fires become stubs, which have shelter but no stand
    now = view(lib, state)
    assert [(f.name, f.note, f.count) for f in now.here] == [
        ("Lean-To", "under", 1),
        ("Stub", None, 2),
    ]
    assert now.record()["here"][0] == {"name": "Lean-To", "note": "under", "count": 1}
    assert here_line(now.here) == "Here: Lean-To (you're under it) · Stub ×2"


def test_the_rule_for_what_is_listed(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, here=("boulder", "torch"))
    assert [one.name for one in view(lib, state).here] == ["Torch"]
    make(lib, state, "boulder")  # set down, but nothing to offer
    make(lib, state, "ash")
    assert [one.name for one in view(lib, state).here] == ["Torch"]
    make(lib, state, "secret")  # not visible
    assert [one.name for one in view(lib, state).here] == ["Torch"]
    act(state, lib, Interact("make-snare"))
    # a scene-placed snare is not "made", so its scenes do not earn a line
    assert [one.name for one in view(lib, state).here] == ["Torch"]


def test_a_made_thing_with_scenes_is_listed(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Interact("claimed"))
    assert [f.name for f in view(lib, state).here] == ["Lean-To"]


def test_the_map_marks_visited_places_only_and_survives_a_walk(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Craft(targets=("moss",)))  # a made fire at home
    act(state, lib, Choose(0))  # to the meadow, for real
    now = view(lib, state)
    assert now.here == ()
    assert standing(lib, state) == {"tiny:home": (("Campfire", 1),)}


def test_a_heard_of_place_does_not_show_what_stands_there(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    # a made fire set down at the meadow, which is only known from here
    from mace.engine.craft import place as world
    from mace.engine.step import context_for

    world.place(context_for(lib, state), "tiny:fire", "tiny:meadow", None, made=True)
    meadow = [p for p in view(lib, state).atlas.places if p.location == "tiny:meadow"]
    assert [p.standing for p in meadow] == ["known"]
    assert meadow[0].made_here == ()
    act(state, lib, Choose(0))
    visited = [p for p in view(lib, state).atlas.places if p.location == "tiny:meadow"]
    assert [m.name for m in visited[0].made_here] == ["Campfire"]


def test_place_at_another_location_is_marked_once_visited(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    act(state, lib, Interact("to-meadow"))
    assert standing(lib, state) == {}  # not made, and not visited
    assert view(lib, state).here == ()
    act(state, lib, Choose(0))
    assert [f.name for f in view(lib, state).here] == ["Campfire"]


def test_the_cli_map_appends_what_was_made() -> None:
    place = Place(
        location="a:b",
        name="Beach",
        standing="here",
        region=None,
        weather=None,
        sky=None,
        indoors=False,
        choice=None,
        prices={},
        x=None,
        y=None,
        elevation=None,
        made_here=(Made("Campfire", 2), Made("Lean-To", 1), Made("Snare", 1)),
    )
    text = "\n".join(draw(Atlas("a:b", (place,), (), None)))
    assert "Beach  — made here: Campfire ×2, Lean-To and Snare" in text


def test_the_cli_status_prints_one_here_line_from_one_view() -> None:
    import io

    from mace.cli.play import Renderer

    calls: list[int] = []

    class Seen:
        here = (Fixture("Campfire", None, 1), Fixture("Lean-To", "under", 2))

        class sheet:  # noqa: N801 — a stand-in for the sheet
            exposure_status = None

        class atlas:  # noqa: N801 — a stand-in for the map
            journey = None

    def looking() -> Any:
        calls.append(1)
        return Seen

    out = io.StringIO()
    renderer = Renderer(out, interactive=False)
    renderer.looking = looking
    status = {"day": 1, "dayPart": "dusk", "place": "Beach", "sky": None}
    renderer.status({**status, "indoors": False})
    assert "  Here: Campfire · Lean-To ×2 (you're under it)" in out.getvalue()
    assert calls == [1]
