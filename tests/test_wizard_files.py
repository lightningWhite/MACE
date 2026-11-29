"""The `/files` routes: a project out as files, and files from outside in.

They are what Save to GitHub and Pull are made of (ADR-0014). The client does
the talking to GitHub; these only read and write the project directory, and
write it through the same reload an edit from Claude Code takes.
"""

import base64
from pathlib import Path
from typing import Any

import pytest

from conftest import write_pack
from mace.wizard.routes import MAX_FILES, RouteError, dispatch
from mace.wizard.studio import Desk, Studio
from test_wizard_routes import PACK


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=PACK)


@pytest.fixture
def desk(root: Path) -> Desk:
    return Desk(Studio.open(root, root.parent), root=root.parent, search=root.parent)


def b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


def sent(desk: Desk, **body: Any) -> dict[str, Any]:
    return dispatch(desk, "POST", "/files", body)


def rename(desk: Desk, name: str) -> None:
    dispatch(
        desk,
        "POST",
        "/answers",
        {
            "collection": "locations",
            "object": "castle",
            "step": "location.name",
            "value": name,
        },
    )


def test_the_listing_carries_every_file_with_mace(desk: Desk) -> None:
    reply = dispatch(desk, "GET", "/files")
    paths = {one["path"] for one in reply["files"]}
    assert reply["id"] == "tiny"
    assert {"pack.yml", "locations.yml", "game.yml"} <= paths
    assert any(path.startswith(".mace/reviewed/") for path in paths)


def test_the_listing_saves_unsaved_edits_first(desk: Desk, root: Path) -> None:
    rename(desk, "The Fortress")
    assert "The Fortress" not in (root / "locations.yml").read_text()
    reply = dispatch(desk, "GET", "/files")
    text = next(one for one in reply["files"] if one["path"] == "locations.yml")
    assert "The Fortress" in base64.b64decode(text["data"]).decode()


def test_the_disk_listing_saves_nothing(desk: Desk, root: Path) -> None:
    rename(desk, "The Fortress")
    reply = dispatch(desk, "GET", "/files/disk")
    text = next(one for one in reply["files"] if one["path"] == "locations.yml")
    assert "The Fortress" not in base64.b64decode(text["data"]).decode()
    assert "The Fortress" not in (root / "locations.yml").read_text()
    assert dispatch(desk, "GET", "")["dirty"] == ["locations.yml"]


def test_published_files_leave_mace_behind(desk: Desk) -> None:
    reply = dispatch(desk, "POST", "/published", {})
    paths = {one["path"] for one in reply["files"]}
    assert "pack.yml" in paths
    assert not any(path.startswith(".mace") for path in paths)
    assert reply["manifest"]["name"]


def test_written_files_arrive_as_changes_to_review(desk: Desk, root: Path) -> None:
    dispatch(desk, "GET", "")
    theirs = (root / "locations.yml").read_text().replace("The Castle", "The Keep")
    frame = sent(desk, files=[{"path": "locations.yml", "data": b64(theirs)}])
    assert (root / "locations.yml").read_text() == theirs
    assert frame["desk"]["reloaded"]["files"] == ["locations.yml"]
    assert frame["desk"]["toReview"] == 1
    assert frame["screen"]["written"] == ["locations.yml"]


def test_an_edit_made_on_both_sides_is_a_question_not_an_overwrite(
    desk: Desk, root: Path
) -> None:
    rename(desk, "My Castle")
    theirs = (root / "locations.yml").read_text().replace("The Castle", "Their Castle")
    frame = sent(desk, files=[{"path": "locations.yml", "data": b64(theirs)}])
    (collision,) = frame["desk"]["reloaded"]["collisions"]
    assert collision["ref"] == "locations/castle"
    assert collision["mine"]["name"] == "My Castle"
    assert collision["theirs"]["name"] == "Their Castle"


def test_deleted_files_are_removed(desk: Desk, root: Path) -> None:
    (root / "extra.txt").write_text("notes\n")
    sent(desk, deleted=["extra.txt"])
    assert not (root / "extra.txt").exists()


def test_new_subdirectories_are_made(desk: Desk, root: Path) -> None:
    sent(desk, files=[{"path": ".mace/reviewed/x.yml", "data": b64("a: 1\n")}])
    assert (root / ".mace/reviewed/x.yml").read_text() == "a: 1\n"


@pytest.mark.parametrize(
    "bad",
    [
        "../evil.yml",
        "a/../../evil.yml",
        "/etc/passwd",
        "C:/evil.yml",
        "a\\..\\b.yml",
        "",
        ".",
        "a//b.yml",
        "./a.yml",
        "a/\0b",
    ],
)
def test_paths_outside_the_project_are_refused_and_nothing_is_written(
    desk: Desk, root: Path, bad: str
) -> None:
    before = sorted(p.name for p in root.parent.rglob("*"))
    with pytest.raises(RouteError) as caught:
        sent(
            desk,
            files=[
                {"path": "ok.yml", "data": b64("a: 1\n")},
                {"path": bad, "data": b64("x")},
            ],
        )
    assert caught.value.status == 422
    assert not (root / "ok.yml").exists()
    assert sorted(p.name for p in root.parent.rglob("*")) == before
    with pytest.raises(RouteError):
        sent(desk, deleted=[bad])


def test_a_path_through_a_symlink_out_is_refused(
    desk: Desk, root: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "link").symlink_to(outside)
    with pytest.raises(RouteError) as caught:
        sent(desk, files=[{"path": "link/evil.yml", "data": b64("x")}])
    assert caught.value.status == 422
    assert not (outside / "evil.yml").exists()


def test_caps_are_enforced(
    desk: Desk, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    many = [{"path": f"f{i}.yml", "data": b64("a")} for i in range(MAX_FILES + 1)]
    with pytest.raises(RouteError) as caught:
        sent(desk, files=many)
    assert caught.value.status == 413
    monkeypatch.setattr("mace.wizard.routes.MAX_FILE_BYTES", 4)
    with pytest.raises(RouteError) as caught:
        sent(desk, files=[{"path": "big.yml", "data": b64("12345")}])
    assert caught.value.status == 413
    assert not (root / "big.yml").exists()
    monkeypatch.setattr("mace.wizard.routes.MAX_TOTAL_BYTES", 6)
    with pytest.raises(RouteError) as caught:
        sent(
            desk,
            files=[
                {"path": "a.yml", "data": b64("1234")},
                {"path": "b.yml", "data": b64("1234")},
            ],
        )
    assert caught.value.status == 413


def test_bad_base64_and_extra_fields_are_refused(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        sent(desk, files=[{"path": "a.yml", "data": "***"}])
    assert caught.value.status == 422
    with pytest.raises(RouteError) as caught:
        sent(desk, files=[{"path": "a.yml", "data": b64("x"), "mode": "755"}])
    assert caught.value.status == 422


def test_a_project_that_is_not_here_is_written_and_opened(
    desk: Desk, root: Path
) -> None:
    files = [
        {"path": name, "data": base64.b64encode((root / name).read_bytes()).decode()}
        for name in ("pack.yml", "locations.yml", "people.yml", "game.yml")
    ]
    pack = (root / "pack.yml").read_text().replace("id: tiny", "id: tiny-two")
    files[0]["data"] = b64(pack)
    frame = sent(desk, pack="tiny-two", files=files)
    assert (root.parent / "tiny-two" / "pack.yml").is_file()
    assert frame["pack"]["id"] == "tiny-two"


def test_a_project_that_does_not_open_is_not_left_behind(
    desk: Desk, root: Path
) -> None:
    with pytest.raises(RouteError) as caught:
        sent(desk, pack="junk", files=[{"path": "notes.txt", "data": b64("hi")}])
    assert caught.value.status == 400
    assert not (root.parent / "junk").exists()


def test_a_project_that_exists_but_is_not_open_must_be_opened_first(
    desk: Desk, root: Path
) -> None:
    (root.parent / "other").mkdir()
    with pytest.raises(RouteError) as caught:
        sent(desk, pack="other", files=[])
    assert caught.value.status == 409


def test_a_bad_project_id_is_refused(desk: Desk) -> None:
    for bad in ("../x", "A", "a/b", ""):
        with pytest.raises(RouteError) as caught:
            sent(desk, pack=bad, files=[])
        assert caught.value.status == 422


def test_nothing_open_is_a_409(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    for method, path, body in (
        ("GET", "/files", None),
        ("POST", "/files", {"files": []}),
        ("POST", "/published", {}),
    ):
        with pytest.raises(RouteError) as caught:
            dispatch(empty, method, path, body)
        assert caught.value.status == 409
