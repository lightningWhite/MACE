"""The wire for a playtest from a beat: one dispatcher, both engines.

`mace.wizard.routes` is what the FastAPI service and the in-tab Pyodide worker
both answer authoring requests with, so a request that works here works in
both. The Story screen carries each beat's setup; `POST /playtest` takes the
beat's id.
"""

from pathlib import Path

import pytest

from conftest import write_pack
from mace.session import Session
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.story import Beat, Story
from mace.wizard.studio import Desk, Studio

PACK = {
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

STORY = Story(
    beats=(
        Beat(id="start", title="Start", realized_by=("locations/home",)),
        Beat(
            id="arrive",
            title="Arrive",
            after=("start",),
            realized_by=("locations/castle",),
        ),
        Beat(id="loose", title="Loose"),
    )
)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    root = write_pack(tmp_path / "packs" / "tiny", "tiny", kind="game", files=PACK)
    opened = Desk(Studio.open(root, root.parent))
    assert opened.studio is not None
    opened.studio.project.tell(STORY)
    return opened


def test_the_story_says_what_each_beat_could_start_from(desk: Desk) -> None:
    beats = {
        one["id"]: one for one in dispatch(desk, "GET", "/story")["screen"]["beats"]
    }
    assert beats["arrive"]["rehearsal"]["playable"] is True
    assert beats["arrive"]["rehearsal"]["lines"]
    assert beats["arrive"]["rehearsal"]["startAt"] == "tiny:castle"
    assert beats["loose"]["rehearsal"]["playable"] is False
    assert "isn't linked" in beats["loose"]["rehearsal"]["message"]


def test_a_playtest_from_a_beat_opens_with_its_setup(desk: Desk) -> None:
    held: list[Session] = []

    def register(session: Session) -> str:
        held.append(session)
        return "one"

    opened = dispatch(desk, "POST", "/playtest", {"beat": "arrive"}, register=register)
    assert opened["session"] == "one"
    assert held[0].start_at == "tiny:castle"
    assert held[0].setup == ({"reveal": {"location": "tiny:home"}},)


def test_a_beat_with_nothing_to_set_up_is_refused_in_plain_words(desk: Desk) -> None:
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/playtest", {"beat": "loose"}, register=lambda s: "x")
    assert caught.value.status == 400
    assert "isn't linked to anything" in caught.value.detail

    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/playtest", {"beat": "ghost"}, register=lambda s: "x")
    assert caught.value.status == 400
