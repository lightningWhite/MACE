"""Publishing: the layout a public games repository holds.

One implementation (`mace.wizard.share.published_pack`) serves the browser's
`POST /published` and the terminal's `mace publish`. The test that matters is
the one that they agree to the byte.
"""

import base64
import json
from pathlib import Path

import pytest

from conftest import write_pack
from mace.cli.main import main
from mace.content import ContentError
from mace.wizard.project import Project
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.share import GAMES_INDEX, merge_games_index, publish_to_directory
from mace.wizard.studio import Desk, Studio
from test_wizard_routes import PACK


def desk_for(root: Path) -> Desk:
    return Desk(Studio.open(root, root.parent), root=root.parent, search=root.parent)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=PACK)


@pytest.fixture
def desk(root: Path) -> Desk:
    return desk_for(root)


def tree(directory: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(directory)): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def test_the_index_lists_each_games_files_and_manifest_fields(desk: Desk) -> None:
    reply = dispatch(desk, "POST", "/published", {})
    (entry,) = json.loads(reply["index"])["games"]
    assert entry == reply["entry"]
    assert list(entry) == [
        "id",
        "name",
        "version",
        "description",
        "license",
        "requires",
        "files",
    ]
    assert entry["id"] == "tiny"
    assert entry["files"] == sorted(one["path"] for one in reply["files"])
    assert "pack.yml" in entry["files"]
    assert reply["index"].endswith("}\n")


def test_a_second_game_joins_the_index_in_order_and_a_republish_replaces(
    desk: Desk,
) -> None:
    first = merge_games_index(None, {"id": "aaa", "name": "Aaa", "files": []})
    reply = dispatch(desk, "POST", "/published", {"index": first})
    ids = [one["id"] for one in json.loads(reply["index"])["games"]]
    assert ids == ["aaa", "tiny"]
    again = dispatch(desk, "POST", "/published", {"index": reply["index"]})
    assert again["index"] == reply["index"]


@pytest.mark.parametrize(
    "bad", ["not json", "[]", '{"games": 3}', '{"games": [1]}', '{"games": [{}]}']
)
def test_an_index_that_is_not_ours_is_refused(desk: Desk, bad: str) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/published", {"index": bad})
    assert caught.value.status == 422
    assert "left alone" in str(caught.value)


def test_errors_block_publishing_in_both_places(root: Path, tmp_path: Path) -> None:
    (root / "locations.yml").write_text(
        "locations: [{id: a, exits: [{to: nowhere}]}]\n"
    )
    with pytest.raises(RouteError) as caught:
        dispatch(desk_for(root), "POST", "/published", {})
    assert caught.value.status == 400
    games = tmp_path / "games"
    games.mkdir()
    assert main(["publish", str(root), str(games), "--packs", str(root.parent)]) == 1
    assert list(games.iterdir()) == []


def test_the_terminal_and_the_route_write_the_same_bytes(
    root: Path, tmp_path: Path, desk: Desk
) -> None:
    games = tmp_path / "games"
    games.mkdir()
    existing = merge_games_index(None, {"id": "aaa", "name": "Aaa", "files": []})
    (games / GAMES_INDEX).write_text(existing)
    code = main(["publish", str(root), str(games), "--packs", str(root.parent)])
    assert code == 0

    reply = dispatch(desk, "POST", "/published", {"index": existing})
    expected = {
        f"tiny/{one['path']}": base64.b64decode(one["data"]) for one in reply["files"]
    }
    expected[GAMES_INDEX] = reply["index"].encode()
    assert tree(games) == expected
    assert not any(".mace" in name for name in expected)


def test_republishing_removes_files_the_game_no_longer_has(
    root: Path, tmp_path: Path
) -> None:
    games = tmp_path / "games"
    games.mkdir()
    extra = root / "extra.yml"
    extra.write_text("{}\n")
    publish_to_directory(Project.open(root, root.parent), games)
    assert (games / "tiny" / "extra.yml").exists()
    extra.unlink()
    publish_to_directory(Project.open(root, root.parent), games)
    assert not (games / "tiny" / "extra.yml").exists()
    listed = json.loads((games / GAMES_INDEX).read_text())["games"][0]["files"]
    assert "extra.yml" not in listed


def test_a_foreign_index_is_never_overwritten(root: Path, tmp_path: Path) -> None:
    games = tmp_path / "games"
    games.mkdir()
    (games / GAMES_INDEX).write_text("hello\n")
    with pytest.raises(ContentError, match="left alone"):
        publish_to_directory(Project.open(root, root.parent), games)
    assert (games / GAMES_INDEX).read_text() == "hello\n"
    assert not (games / "tiny").exists()


def test_a_missing_directory_is_an_error(root: Path, tmp_path: Path) -> None:
    assert main(["publish", str(root), str(tmp_path / "nowhere")]) == 1
