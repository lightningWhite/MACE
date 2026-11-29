"""The review, import, reload and brief routes (ADR-0012), dispatch and HTTP.

`test_wizard_review.py` holds what a change *is*. These hold what the routes
say about one: the grouping and wording a screen is drawn from, the status a
refusal carries, and that a file changed on disk is in before the reply is
made, for the dispatcher and the HTTP service alike.
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import write_pack
from mace.api.author import author_routes
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.studio import Desk, Studio

PACK: dict[str, Any] = {
    "locations.yml": {
        "locations": [
            {"id": "home", "name": "Home", "exits": [{"to": "castle"}]},
            {"id": "castle", "name": "The Castle", "description": "A big keep."},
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

BUNDLE = """\
changes:
  title: The chapel
  summary: A place to find the locket.
  objects:
    locations:
      - id: drowned-chapel
        why: Where beat 1's locket is found.
        value: {name: The Drowned Chapel, description: Water to the knees.}
      - id: castle
        why: Now hints at the chapel.
        value: {name: The Castle, description: Beyond the drowned chapel.}
story:
  beats:
    - id: find-locket
      title: Find the locket
      realizedBy: [locations/drowned-chapel]
"""

OTHER = """\
changes:
  title: A mill
  objects:
    locations:
      - id: mill
        why: Somewhere to grind the grain.
        value: {name: The Mill}
"""


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=PACK)


@pytest.fixture
def desk(root: Path) -> Desk:
    return Desk(Studio.open(root, root.parent))


@pytest.fixture
def client(desk: Desk) -> TestClient:
    app = FastAPI()
    app.include_router(author_routes(desk))
    return TestClient(app)


def outside(root: Path, old: str, new: str) -> None:
    """Edit locations.yml the way another program would."""
    path = root / "locations.yml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def changes(frame: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        one["ref"]: one
        for group in frame["screen"]["groups"]
        for one in group["changes"]
    }


def imported(desk: Desk, text: str = BUNDLE) -> dict[str, Any]:
    return dispatch(desk, "POST", "/import-changes", {"text": text})


def rename(desk: Desk, location: str, name: str) -> None:
    dispatch(
        desk,
        "POST",
        "/answers",
        {
            "collection": "locations",
            "object": location,
            "step": "location.name",
            "value": name,
        },
    )


# ── The review list ──────────────────────────────────────────────────────


def test_an_untouched_pack_has_nothing_to_review(desk: Desk) -> None:
    frame = dispatch(desk, "GET", "/review")
    assert frame["desk"]["toReview"] == 0
    assert frame["screen"] == {"count": 0, "changed": [], "groups": []}
    assert "reloaded" not in frame["desk"]


def test_import_then_review_groups_by_beat_with_why(desk: Desk) -> None:
    done = imported(desk)
    assert done["screen"]["imported"]["added"] == ["locations/drowned-chapel"]
    assert done["screen"]["imported"]["replaced"] == ["locations/castle"]
    assert done["desk"]["toReview"] == 2

    listed = dispatch(desk, "GET", "/review")
    screen = listed["screen"]
    assert screen["count"] == 2
    assert [g["title"] for g in screen["groups"]] == [
        "Find the locket",
        "Not tied to a beat",
    ]
    assert screen["groups"][0]["beat"] == "find-locket"
    assert screen["groups"][1]["beat"] is None
    assert sorted(screen["changed"]) == [
        "locations/castle",
        "locations/drowned-chapel",
    ]

    chapel = changes(listed)["locations/drowned-chapel"]
    assert chapel["kind"] == "added"
    assert chapel["noun"] == "place"
    assert chapel["label"] == "new place"
    assert chapel["name"] == "The Drowned Chapel"
    assert chapel["why"] == "Where beat 1's locket is found."
    assert chapel["home"] == "locations.yml"
    assert chapel["was"] is None
    assert chapel["now"]["text"].startswith("name: The Drowned Chapel")
    assert {"text": "Water to the knees.", "when": "always"} in chapel["now"]["reads"]

    castle = changes(listed)["locations/castle"]
    assert castle["kind"] == "changed"
    assert castle["diff"] == [
        {
            "field": "description",
            "was": "A big keep.",
            "now": "Beyond the drowned chapel.",
        }
    ]
    assert castle["was"]["reads"][0]["text"] == "A big keep."


def test_accept_one_then_all(desk: Desk) -> None:
    imported(desk)
    one = dispatch(desk, "POST", "/review/accept", {"refs": ["locations/castle"]})
    assert one["screen"]["accepted"] == ["locations/castle"]
    assert one["desk"]["toReview"] == 1
    assert list(changes(one)) == ["locations/drowned-chapel"]

    rest = dispatch(desk, "POST", "/review/accept-all")
    assert rest["screen"]["accepted"] == ["locations/drowned-chapel"]
    assert rest["desk"]["toReview"] == 0
    assert rest["screen"]["groups"] == []


def test_reject_puts_it_back_saves_and_keeps_the_note(desk: Desk, root: Path) -> None:
    imported(desk)
    gone = dispatch(
        desk,
        "POST",
        "/review/reject",
        {"refs": ["locations/castle", "locations/drowned-chapel"], "note": "too soggy"},
    )
    assert sorted(gone["screen"]["rejected"]) == [
        "locations/castle",
        "locations/drowned-chapel",
    ]
    assert gone["desk"]["toReview"] == 0
    assert gone["dirty"] == []  # saved, as the terminal does
    text = (root / "locations.yml").read_text()
    assert "drowned-chapel" not in text
    assert "A big keep." in text
    assert "too soggy" in (root / ".mace" / "changes.yml").read_text()
    assert "too soggy" in dispatch(desk, "GET", "/brief")["text"]


def test_reject_without_a_note_is_fine(desk: Desk) -> None:
    imported(desk, OTHER)
    gone = dispatch(desk, "POST", "/review/reject", {"refs": ["locations/mill"]})
    assert gone["screen"]["rejected"] == ["locations/mill"]
    assert gone["screen"]["count"] == 0


def test_a_judgement_needs_refs(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/review/accept", {})
    assert caught.value.status == 422


# ── Import and brief ─────────────────────────────────────────────────────


def test_a_malformed_bundle_is_a_400_and_writes_nothing(desk: Desk, root: Path) -> None:
    before = (root / "locations.yml").read_text()
    for text in ("this: is not a bundle", "changes: [", ""):
        with pytest.raises(RouteError) as caught:
            imported(desk, text)
        assert caught.value.status == 400
        assert "not a bundle" in caught.value.detail
    assert (root / "locations.yml").read_text() == before
    assert dispatch(desk, "GET", "/review")["screen"]["count"] == 0


def test_the_brief_is_text(desk: Desk) -> None:
    text = dispatch(desk, "GET", "/brief")["text"]
    assert text.startswith("# MACE brief for `tiny`")


def test_review_routes_need_an_open_pack(root: Path) -> None:
    empty = Desk(studio=None, root=root.parent, search=root.parent)
    for method, path in (("GET", "/review"), ("GET", "/brief")):
        with pytest.raises(RouteError) as caught:
            dispatch(empty, method, path)
        assert caught.value.status == 409


# ── Reload from outside ──────────────────────────────────────────────────


def test_a_file_changed_outside_is_in_before_the_reply(desk: Desk, root: Path) -> None:
    dispatch(desk, "GET", "")
    outside(root, "The Castle", "The Fortress")
    frame = dispatch(desk, "GET", "")
    assert frame["desk"]["reloaded"] == {"files": ["locations.yml"], "collisions": []}
    assert frame["desk"]["toReview"] == 1
    # Said once: the next frame has nothing new to tell.
    assert "reloaded" not in dispatch(desk, "GET", "")["desk"]


def test_a_read_that_is_not_a_frame_still_takes_it_in(desk: Desk, root: Path) -> None:
    outside(root, "The Castle", "The Fortress")
    dispatch(desk, "GET", "/map")
    frame = dispatch(desk, "GET", "")
    assert frame["desk"]["reloaded"]["files"] == ["locations.yml"]


def collide(desk: Desk, root: Path) -> dict[str, Any]:
    rename(desk, "castle", "My Castle")
    outside(root, "The Castle", "Their Castle")
    return dispatch(desk, "GET", "")


def test_a_collision_is_reported_until_it_is_settled(desk: Desk, root: Path) -> None:
    frame = collide(desk, root)
    (one,) = frame["desk"]["reloaded"]["collisions"]
    assert one["ref"] == "locations/castle"
    assert one["mine"]["name"] == "My Castle"
    assert one["theirs"]["name"] == "Their Castle"
    assert one["fields"] == [
        {"field": "name", "mine": "My Castle", "theirs": "Their Castle"}
    ]
    assert "name: My Castle" in one["mineText"]
    # Still there on the next frame, though the files were said already.
    again = dispatch(desk, "GET", "")["desk"]["reloaded"]
    assert again["files"] == []
    assert len(again["collisions"]) == 1


def test_saving_with_a_collision_is_a_plain_409(desk: Desk, root: Path) -> None:
    collide(desk, root)
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/save")
    assert caught.value.status == 409
    assert "nothing was saved" in caught.value.detail
    assert "keep mine or keep theirs" in caught.value.detail
    assert "locations/castle" in caught.value.detail
    assert "Their Castle" in (root / "locations.yml").read_text()


@pytest.mark.parametrize("keep", ["mine", "theirs"])
def test_resolving_lets_it_save(desk: Desk, root: Path, keep: str) -> None:
    collide(desk, root)
    settled = dispatch(
        desk, "POST", "/resolve", {"ref": "locations/castle", "keep": keep}
    )
    assert "reloaded" not in settled["desk"]
    saved = dispatch(desk, "POST", "/save")
    assert saved["dirty"] == []
    text = (root / "locations.yml").read_text()
    assert ("My Castle" if keep == "mine" else "Their Castle") in text


def test_resolving_nothing_is_a_400(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/resolve", {"ref": "locations/castle", "keep": "mine"})
    assert caught.value.status == 400


def test_a_file_that_changes_under_a_save_is_a_plain_409(
    desk: Desk, root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mace.wizard import routes

    rename(desk, "home", "Hearth")
    # The race: the file moves after the door has been passed.
    monkeypatch.setattr(routes, "refreshed", lambda *_: None)
    outside(root, "The Castle", "The Fortress")
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/save")
    assert caught.value.status == 409
    assert "changed outside the wizard" in caught.value.detail


def test_restoring_over_the_open_pack_goes_through_the_refresh_door(
    root: Path,
) -> None:
    desk = Desk(Studio.open(root, root.parent), root=root.parent, search=root.parent)
    backup = dispatch(desk, "POST", "/backup", {"inline": True})
    outside(root, "The Castle", "Their Castle")
    dispatch(desk, "GET", "")
    rename(desk, "castle", "My Castle")

    back = dispatch(desk, "POST", "/restore", {"data": backup["data"], "replace": True})
    assert back == {"done": True, "id": "tiny"}

    # Not thrown away silently: the unsaved edit is a collision to ask about.
    frame = dispatch(desk, "GET", "")
    (one,) = frame["desk"]["reloaded"]["collisions"]
    assert one["ref"] == "locations/castle"
    assert one["mine"]["name"] == "My Castle"
    assert one["theirs"]["name"] == "The Castle"


# ── HTTP ─────────────────────────────────────────────────────────────────


def test_http_review_import_accept_reject_brief(client: TestClient) -> None:
    bad = client.post("/api/author/import-changes", json={"text": "nope: 1"})
    assert bad.status_code == 400
    assert "not a bundle" in bad.json()["detail"]

    good = client.post("/api/author/import-changes", json={"text": BUNDLE})
    assert good.status_code == 200
    assert good.json()["desk"]["toReview"] == 2

    listed = client.get("/api/author/review").json()
    assert listed["screen"]["count"] == 2

    accepted = client.post(
        "/api/author/review/accept", json={"refs": ["locations/castle"]}
    ).json()
    assert accepted["screen"]["accepted"] == ["locations/castle"]

    rejected = client.post(
        "/api/author/review/reject",
        json={"refs": ["locations/drowned-chapel"], "note": "no"},
    ).json()
    assert rejected["desk"]["toReview"] == 0

    client.post("/api/author/import-changes", json={"text": OTHER})
    every = client.post("/api/author/review/accept-all").json()
    assert every["screen"]["accepted"] == ["locations/mill"]

    assert client.get("/api/author/brief").json()["text"].startswith("# MACE brief")


def test_http_reload_collision_and_409(client: TestClient, root: Path) -> None:
    client.post(
        "/api/author/answers",
        json={
            "collection": "locations",
            "object": "castle",
            "step": "location.name",
            "value": "My Castle",
        },
    )
    outside(root, "The Castle", "Their Castle")
    frame = client.get("/api/author").json()
    assert frame["desk"]["reloaded"]["collisions"][0]["ref"] == "locations/castle"

    refused = client.post("/api/author/save")
    assert refused.status_code == 409
    assert "nothing was saved" in refused.json()["detail"]

    body = {"ref": "locations/castle", "keep": "theirs"}
    assert client.post("/api/author/resolve", json=body).status_code == 200
    assert client.post("/api/author/save").status_code == 200
    assert client.post("/api/author/resolve", json=body).status_code == 400


# ── Reading a change without reading Python ───────────────────────────────


def test_readable_never_shows_a_python_repr() -> None:
    from mace.wizard.review_view import readable

    assert readable(None) == "(not set)"
    assert readable(["Grey walls rise.", "Rain on slate."]) == (
        "Grey walls rise.\nRain on slate."
    )
    assert readable({"strength": 4, "sneaky": True}) == "strength: 4\nsneaky: yes"
    assert readable({"to": "castle", "cost": ["a", "b"]}) == "to: castle\ncost: a, b"
    assert readable([{"to": "castle", "days": 2}]) == "to: castle; days: 2"
    for shown in (
        readable(["a", "b"]),
        readable({"k": ["a"], "j": {"x": 1}}),
        readable([{"x": [1, 2]}]),
    ):
        assert "[" not in shown and "{" not in shown and "'" not in shown


WALLS = """\
changes:
  title: Walls
  objects:
    locations:
      - id: castle
        why: Say more about it.
        value:
          name: The Castle
          description:
            - Grey walls rise out of the mist.
            - text: Torches burn in the arrow slits.
              when: {timeOfDay: night}
      - id: home
        why: A second way out.
        value:
          name: Home
          exits:
            - to: castle
            - to: home
"""


def test_a_list_and_a_mapping_diff_read_as_lines(desk: Desk) -> None:
    imported(desk, WALLS)
    by_ref = changes(dispatch(desk, "GET", "/review"))
    castle = {one["field"]: one for one in by_ref["locations/castle"]["diff"]}
    assert castle["description"]["was"] == "A big keep."
    now = castle["description"]["now"].split("\n")
    assert now[0] == "Grey walls rise out of the mist."
    assert now[1].startswith("Torches burn in the arrow slits. (if ")
    assert "{" not in now[1] and "'" not in now[1]

    home = {one["field"]: one for one in by_ref["locations/home"]["diff"]}
    assert home["exits"]["was"] == "to: castle"
    assert home["exits"]["now"] == "to: castle\nto: home"


def test_a_bundle_missing_why_says_which_object_and_field(desk: Desk) -> None:
    text = """\
changes:
  title: Half done
  objects:
    locations:
      - id: drowned-chapel
        value: {name: The Drowned Chapel}
"""
    with pytest.raises(RouteError) as caught:
        imported(desk, text)
    assert caught.value.status == 400
    said = caught.value.detail
    assert "`locations/drowned-chapel`" in said
    assert "is missing `why`" in said
    assert "[type=" not in said and "\n" not in said


def test_other_bundle_mistakes_read_as_sentences(desk: Desk) -> None:
    nameless = (
        "changes:\n  title: T\n  objects:\n    locations:\n"
        "      - why: w\n        value: {}\n"
    )
    for text, wanted in (
        ("this: is not a bundle", "the bundle needs a `changes`"),
        ("changes:\n  summary: x\n", "the bundle needs a `changes.title`"),
        (nameless, "object 1 under `locations` is missing `id`"),
    ):
        with pytest.raises(RouteError) as caught:
            imported(desk, text)
        assert wanted in caught.value.detail
        assert "[type=" not in caught.value.detail
