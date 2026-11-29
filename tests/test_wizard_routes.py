"""The authoring dispatcher, with no web framework anywhere near it.

`tests/test_api_author.py` holds the HTTP contract. These prove the layer
underneath stands alone: the same replies and the same refusals from a plain
call, which is what lets a Pyodide worker serve them without a server.
"""

import base64
import io
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest

from conftest import write_pack
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.studio import Desk, Studio

PACK: dict[str, Any] = {
    "locations.yml": {
        "locations": [
            {"id": "home", "name": "Home", "exits": [{"to": "castle"}]},
            {"id": "castle", "name": "The Castle"},
        ]
    },
    "people.yml": {
        "entities": [
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 10, "max": 10},
                    "stamina": {"base": 10, "max": 10},
                },
            },
        ]
    },
    "game.yml": {
        "game": {
            "name": "Tiny",
            "player": {"entity": "hero", "startLocation": "home"},
            "winConditions": [{"atLocation": {"location": "castle"}}],
        }
    },
}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=PACK)


@pytest.fixture
def desk(root: Path) -> Desk:
    return Desk(Studio.open(root, root.parent))


def test_a_desk_with_nothing_open_says_so(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    assert dispatch(empty, "GET", "") == {"open": False}


def test_nothing_open_is_a_409(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    with pytest.raises(RouteError) as caught:
        dispatch(empty, "GET", "/map")
    assert caught.value.status == 409


def test_open_a_project_then_read_the_desk(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    assert [g["id"] for g in dispatch(empty, "GET", "/games")["games"]] == ["tiny"]
    opened = dispatch(empty, "POST", "/open", {"pack": "tiny"})
    assert opened["pack"]["id"] == "tiny"
    assert dispatch(empty, "GET", "/games")["open"] == "tiny"


def test_a_section_screen_arrives_in_the_frame(desk: Desk) -> None:
    frame = dispatch(desk, "GET", "/objects/game")
    assert frame["screen"]
    assert "tasks" in frame or "desk" in frame


def test_an_answer_lands_and_dirties_the_project(desk: Desk) -> None:
    body = {
        "collection": "locations",
        "object": "home",
        "step": "location.name",
        "value": "Hearth",
    }
    after = dispatch(desk, "POST", "/answers", body)
    assert after["screen"]
    assert dispatch(desk, "POST", "/save")["screen"]["saved"]


def test_an_unknown_step_is_a_404(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(
            desk,
            "POST",
            "/answers",
            {"collection": "game", "step": "no-such-step", "value": 1},
        )
    assert caught.value.status == 404


def test_a_malformed_body_is_a_422(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/answers", {"collection": "game"})
    assert caught.value.status == 422


def test_a_missing_object_is_a_404_with_the_studios_words(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "GET", "/objects/location/nowhere")
    assert caught.value.status == 404
    assert caught.value.detail


def test_unknown_routes_and_methods(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "GET", "/nonsense")
    assert caught.value.status == 404
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "DELETE", "/map")
    assert caught.value.status == 405


def test_a_playtest_needs_somewhere_to_put_the_session(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/playtest", {})
    assert caught.value.status == 409


def test_the_dispatcher_does_not_import_a_web_framework() -> None:
    code = (
        "import sys, mace.wizard.routes\n"
        "bad = [m for m in ('fastapi', 'starlette', 'uvicorn') if m in sys.modules]\n"
        "sys.exit(','.join(bad) if bad else 0)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr or done.stdout


# ── Handing projects over and back ────────────────────────────────────────


@pytest.fixture
def projects(root: Path) -> Desk:
    """A desk with a games directory, the way a tab has one."""
    return Desk(Studio.open(root, root.parent), root=root.parent, search=root.parent)


def _names(reply: dict[str, Any]) -> list[str]:
    raw = base64.b64decode(reply["data"])
    return zipfile.ZipFile(io.BytesIO(raw)).namelist()


def test_an_inline_export_hands_back_the_zip_and_writes_nothing(
    projects: Desk, root: Path
) -> None:
    reply = dispatch(projects, "POST", "/export", {"inline": True})
    assert reply["name"] == "tiny-0.1.0.zip"
    assert "pack.yml" in _names(reply)
    assert not list(root.parent.glob("*.zip"))


def test_a_plain_export_still_writes_a_file(projects: Desk) -> None:
    reply = dispatch(projects, "POST", "/export", {})
    assert Path(reply["path"]).is_file()
    assert "data" not in reply


def test_an_inline_export_is_still_blocked_by_errors(projects: Desk) -> None:
    dispatch(
        projects,
        "POST",
        "/objects/locations",
        {"name": "Cellar", "answers": {"location.exits": [{"to": "sea"}]}},
    )
    with pytest.raises(RouteError) as refused:
        dispatch(projects, "POST", "/export", {"inline": True})
    assert refused.value.status == 400
    assert dispatch(projects, "POST", "/backup", {"inline": True})["data"]


def test_a_backup_comes_back_whole(projects: Desk) -> None:
    reply = dispatch(projects, "POST", "/backup", {"inline": True})
    assert reply["name"] == "tiny-backup.zip"
    assert "pack.yml" in _names(reply)


def test_restore_asks_before_replacing_then_replaces(
    projects: Desk, root: Path
) -> None:
    sent = dispatch(projects, "POST", "/backup", {"inline": True})
    asked = dispatch(projects, "POST", "/restore", {"data": sent["data"]})
    assert asked == {"done": False, "conflict": "tiny", "name": "tiny"}

    kept = dispatch(
        projects, "POST", "/restore", {"data": sent["data"], "keepBoth": True}
    )
    assert kept == {"done": True, "id": "tiny-2"}
    assert (root.parent / "tiny-2" / "pack.yml").is_file()

    replaced = dispatch(
        projects, "POST", "/restore", {"data": sent["data"], "replace": True}
    )
    assert replaced == {"done": True, "id": "tiny"}


def test_an_import_takes_a_shared_pack_without_any_notes(
    projects: Desk, root: Path
) -> None:
    sent = dispatch(projects, "POST", "/export", {"inline": True})
    done = dispatch(
        projects, "POST", "/import", {"data": sent["data"], "keepBoth": True}
    )
    assert done == {"done": True, "id": "tiny-2"}
    assert not (root.parent / "tiny-2" / ".mace").exists()


def test_a_bad_upload_is_a_400_or_422(projects: Desk) -> None:
    with pytest.raises(RouteError) as notzip:
        dispatch(
            projects,
            "POST",
            "/restore",
            {"data": base64.b64encode(b"not a zip").decode()},
        )
    assert notzip.value.status == 400
    with pytest.raises(RouteError) as notb64:
        dispatch(projects, "POST", "/restore", {"data": "***"})
    assert notb64.value.status == 422


# ── The dependency chart ──────────────────────────────────────────────────────


def _chart_desk(tmp_path: Path, win: list[dict[str, Any]] | None) -> Desk:
    """A desk over the tiny pack with different win conditions.

    Parameters
    ----------
    tmp_path : Path
        Scratch space.
    win : list of dict or None
        The `winConditions`, or None to leave them out.

    Returns
    -------
    Desk
        A desk with the pack open.
    """
    game: dict[str, Any] = dict(PACK["game.yml"]["game"])
    game.pop("winConditions")
    if win is not None:
        game["winConditions"] = win
    files = {**PACK, "game.yml": {"game": game}}
    root = write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=files)
    return Desk(Studio.open(root, root.parent))


def test_the_chart_runs_from_the_goal_back_to_what_opens(desk: Desk) -> None:
    chart = dispatch(desk, "GET", "/chart")
    assert chart["hasGoal"] is True
    nodes = {one["id"]: one for one in chart["nodes"]}
    assert nodes["goal"]["kind"] == "goal"
    castle = nodes["place:tiny:castle"]
    assert castle["where"] == {"collection": "locations", "id": "castle"}
    edge = {"from": "place:tiny:castle", "to": "goal", "alt": "False"}
    assert edge in chart["edges"]
    assert chart["dropped"] == [] and chart["unreadable"] == []


def test_a_key_nothing_gives_is_missing_and_still_opens(tmp_path: Path) -> None:
    desk = _chart_desk(tmp_path, [{"hasItem": {"item": "hero"}}])
    chart = dispatch(desk, "GET", "/chart")
    missing = [one for one in chart["nodes"] if one["status"] == "missing"]
    assert [one["id"] for one in missing] == ["item:tiny:hero"]
    assert missing[0]["where"] == {"collection": "entities", "id": "hero"}
    assert any(one["kind"] == "missing-key" for one in chart["problems"])


def test_a_game_with_no_win_conditions_says_so(tmp_path: Path) -> None:
    chart = dispatch(_chart_desk(tmp_path, None), "GET", "/chart")
    assert chart["hasGoal"] is False
    assert [one["id"] for one in chart["nodes"]] == ["goal"]


def test_the_chart_needs_an_open_pack(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    with pytest.raises(RouteError) as caught:
        dispatch(empty, "GET", "/chart")
    assert caught.value.status == 409


# ── The story ─────────────────────────────────────────────────────────────


def _edit(desk: Desk, op: str, **fields: Any) -> dict[str, Any]:
    return dispatch(desk, "POST", "/story", {"op": op, "fields": fields})


def test_an_empty_story_reads_as_nothing_yet(desk: Desk) -> None:
    reply = dispatch(desk, "GET", "/story")
    story = reply["screen"]
    assert story["summary"] == "nothing yet"
    assert story["beats"] == [] and story["stubs"] == []
    assert reply["desk"]["story"]["state"] == "empty"
    assert {one["collection"] for one in story["linkable"]} >= {"locations"}


def test_story_edits_land_and_mark_the_pack_dirty(desk: Desk) -> None:
    _edit(desk, "say", pitch="A tiny tale.", goal="Reach the castle")
    _edit(desk, "addBeat", title="Walk to the castle")
    _edit(desk, "addStub", kind="person", name="Gatekeeper", notes="guards it")
    reply = _edit(desk, "link", id="walk-to-the-castle", reference="locations/castle")
    story = reply["screen"]
    assert story["goal"] == "Reach the castle"
    assert story["beats"][0]["built"] is True
    assert story["stubs"][0]["kind"] == "character"
    assert any(path.endswith("story.yml") for path in reply["dirty"])
    assert reply["desk"]["story"]["summary"] == story["summary"]


def test_beats_nest_by_after_and_removal_lets_go(desk: Desk) -> None:
    _edit(desk, "addBeat", title="Arrive")
    _edit(desk, "addBeat", title="Set out", after=["arrive"])
    beats = dispatch(desk, "GET", "/story")["screen"]["beats"]
    assert [(one["id"], one["depth"]) for one in beats] == [
        ("arrive", 0),
        ("set-out", 1),
    ]
    _edit(desk, "editBeat", id="set-out", title="Leave home", notes="at dawn")
    reply = _edit(desk, "removeBeat", id="arrive")
    only = reply["screen"]["beats"]
    assert [(one["title"], one["after"], one["depth"]) for one in only] == [
        ("Leave home", [], 0)
    ]


def test_a_stub_can_be_edited_and_dropped(desk: Desk) -> None:
    _edit(desk, "addStub", kind="item", name="Rope")
    _edit(desk, "editStub", id="rope", name="Long rope", kind="quest")
    stub = dispatch(desk, "GET", "/story")["screen"]["stubs"][0]
    assert (stub["kind"], stub["name"]) == ("quest", "Long rope")
    assert _edit(desk, "removeStub", id="rope")["screen"]["stubs"] == []


@pytest.mark.parametrize(
    "op, fields",
    [
        ("dance", {}),
        ("addBeat", {"title": "  "}),
        ("removeBeat", {"id": "nope"}),
        ("addStub", {"kind": "dragon", "name": "Smaug"}),
        ("link", {"id": "x", "reference": "no"}),
    ],
)
def test_a_story_edit_that_makes_no_sense_is_a_400(
    desk: Desk, op: str, fields: dict[str, Any]
) -> None:
    _edit(desk, "addBeat", title="x")
    with pytest.raises(RouteError) as caught:
        _edit(desk, op, **fields)
    assert caught.value.status == 400


def test_planning_backwards_round_trips_its_state(desk: Desk) -> None:
    _edit(desk, "say", goal="Reach the castle")
    first = dispatch(desk, "POST", "/story/plan", {})
    assert first["screen"]["prompt"]["kind"] == "need"
    assert "Reach the castle" in first["screen"]["prompt"]["text"]
    plan = first["screen"]["plan"]
    asked = dispatch(
        desk, "POST", "/story/plan", {"plan": plan, "answer": "Find the road"}
    )
    assert asked["screen"]["prompt"]["kind"] == "make"
    assert asked["screen"]["beats"][0]["title"] == "Find the road"
    made = dispatch(
        desk,
        "POST",
        "/story/plan",
        {"plan": asked["screen"]["plan"], "answer": "place the crossroads"},
    )
    assert made["screen"]["stubs"][0]["name"] == "Crossroads"
    back = dispatch(desk, "POST", "/story/plan", {"plan": made["screen"]["plan"]})
    assert back["screen"]["prompt"]["kind"] == "need"
    done = dispatch(desk, "POST", "/story/plan", {"plan": back["screen"]["plan"]})
    assert done["screen"]["prompt"]["kind"] == "done"


def test_a_plan_state_nobody_gave_out_is_a_400(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/story/plan", {"plan": {"stage": "sideways"}})
    assert caught.value.status == 400


def test_marking_the_story_done_is_remembered(desk: Desk) -> None:
    _edit(desk, "addBeat", title="Only beat")
    assert _edit(desk, "done", value=True)["screen"]["done"] is True
    assert _edit(desk, "done", value=False)["screen"]["done"] is False


def test_the_chart_carries_the_plan_layer(desk: Desk) -> None:
    _edit(desk, "addBeat", title="Reach the castle")
    _edit(desk, "link", id="reach-the-castle", reference="locations/castle")
    plan = dispatch(desk, "GET", "/chart")["plan"]
    beat = plan["beats"][0]
    assert beat["realized"] is True
    assert "place:tiny:castle" in beat["nodes"]


def test_story_routes_need_an_open_pack(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    for method, path in (("GET", "/story"), ("POST", "/story/plan")):
        with pytest.raises(RouteError) as caught:
            dispatch(empty, method, path, {})
        assert caught.value.status == 409
