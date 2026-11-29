"""The authoring dispatcher, with no web framework anywhere near it.

`tests/test_api_author.py` holds the HTTP contract. These prove the layer
underneath stands alone: the same replies and the same refusals from a plain
call, which is what lets a Pyodide worker serve them without a server.
"""

import subprocess
import sys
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
