"""Playtest from a beat: "the beats before it are already done".

What is worth guarding: "done" is read only from the content a beat points at;
a beat with nothing machine-readable says so rather than being guessed at; the
setup is recorded with the session, so a rehearsal saves and replays to the
same place; it is applied quietly (no events, same random draws as a session
begun the ordinary way); and a game's own player-facing paths refuse it.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import game_pack
from mace.content import ContentError
from mace.engine.rehearsal import parse
from mace.session import Save, SaveError, Session, resume
from mace.wizard.beats import derive
from mace.wizard.notes import PlaytestSetup
from mace.wizard.playtest import start_from
from mace.wizard.project import Project
from mace.wizard.story import Beat, Story

WORLD: dict[str, Any] = {
    "scenes": [
        {
            "id": "meet-the-ferryman",
            "say": ["A ferryman waits."],
            "effects": [
                {"setFlag": {"entity": "hero", "flag": "met-ferryman"}},
                {"giveItem": {"item": "gold", "qty": 3}},
                {"say": {"text": "narration is not set up"}},
            ],
        }
    ],
    "quests": [
        {
            "id": "cross-over",
            "name": "Cross over",
            "stages": [
                {
                    "id": "ask",
                    "journal": "Ask.",
                    "complete": [{"flag": {"entity": "hero", "flag": "asked"}}],
                },
                {
                    "id": "pay",
                    "journal": "Pay.",
                    "complete": [{"flag": {"entity": "hero", "flag": "paid"}}],
                },
            ],
        }
    ],
}

STORY = Story(
    pitch="p",
    goal="g",
    beats=(
        Beat(id="meet", title="Meet", realized_by=("scenes/meet-the-ferryman",)),
        Beat(
            id="pay", title="Pay", after=("meet",), realized_by=("quests/cross-over",)
        ),
        Beat(id="mood", title="Mood", after=("meet",)),
        Beat(
            id="cross",
            title="Cross",
            after=("pay", "mood"),
            realized_by=("locations/castle",),
        ),
        Beat(id="alone", title="Alone"),
    ),
)


@pytest.fixture
def project(tmp_path: Path) -> Project:
    opened = Project.open(game_pack(tmp_path, world=WORLD), tmp_path)
    opened.tell(STORY)
    return opened


def test_a_beat_after_others_has_them_done(project: Project) -> None:
    library = project.compile().library
    found = derive(library, "tiny", STORY, "cross")
    assert found.playable
    assert found.start_at == "tiny:castle"
    tags = [next(iter(step)) for step in found.steps]
    assert tags == [
        "setFlag",
        "giveItem",  # the scene, the beat before the beat before
        "advanceQuest",
        "advanceQuest",  # the quest, taken to its last stage, then completed
    ]
    assert found.steps[0]["setFlag"]["entity"] == "tiny:hero"
    assert found.unlinked == ("Mood",)
    assert "Mood" in found.message


def test_a_beats_own_content_is_not_done(project: Project) -> None:
    library = project.compile().library
    found = derive(library, "tiny", STORY, "meet")
    assert not found.steps
    assert not found.playable


def test_a_beat_with_nothing_to_set_up_says_so_plainly(project: Project) -> None:
    library = project.compile().library
    found = derive(library, "tiny", STORY, "alone")
    assert not found.playable
    assert "isn't linked to anything the game can set up yet" in found.message
    with pytest.raises(ContentError, match="isn't linked"):
        start_from(project, PlaytestSetup(), beat="alone")


def test_an_unknown_beat_is_an_error(project: Project) -> None:
    with pytest.raises(ContentError):
        derive(project.compile().library, "tiny", STORY, "nope")


def test_a_cycle_or_missing_parent_does_not_loop() -> None:
    wrong = Story(
        beats=(
            Beat(id="a", title="A", after=("b",)),
            Beat(id="b", title="B", after=("a", "ghost")),
        )
    )
    # No project needed to see that the walk ends.
    from mace.wizard.beats import _before

    assert [one.id for one in _before(wrong, "a")] == ["b"]


def test_the_setup_is_in_force_before_the_first_frame(project: Project) -> None:
    session = start_from(project, PlaytestSetup(), beat="cross")
    state = session.state
    assert "met-ferryman" in state.protagonist.flags
    assert state.protagonist.inventory["tiny:gold"] == 5 + 3
    quest = state.quests["tiny:cross-over"]
    assert quest.status.value == "complete"
    assert session.start_at == "tiny:castle"
    assert len(session.setup) == 4
    # The place the beat points at replaces the form's start location.
    assert state.protagonist.location == "tiny:castle"


def test_the_setup_is_quiet_and_does_not_disturb_the_dice(project: Project) -> None:
    library = project.compile().library
    plain = Session.begin(library, "tiny", seed="s")
    rehearsed = Session.begin(
        library,
        "tiny",
        seed="s",
        setup=[{"setFlag": {"entity": "tiny:hero", "flag": "met-ferryman"}}],
    )
    assert [e.record() for e in rehearsed.events] == [e.record() for e in plain.events]


def test_a_rehearsal_saves_and_replays_to_the_same_place(project: Project) -> None:
    session = start_from(project, PlaytestSetup(), beat="pay")
    library = project.compile().library
    record = Save.of(session).record()
    assert len(record["setup"]) == 2
    again, _ = resume(Save.restore(record), library, rehearsal=True)
    assert again.setup == session.setup
    assert again.state.protagonist.flags == session.state.protagonist.flags
    assert again.state.protagonist.inventory == session.state.protagonist.inventory


def test_a_game_service_refuses_a_save_that_opens_with_a_setup(
    project: Project,
) -> None:
    session = start_from(project, PlaytestSetup(), beat="cross")
    record = Save.of(session).record()
    with pytest.raises(SaveError, match="playtest"):
        resume(Save.restore(record), project.compile().library)


def test_an_ordinary_save_has_no_setup_key(project: Project) -> None:
    session = Session.begin(project.compile().library, "tiny")
    assert "setup" not in Save.of(session).record()


def test_a_setup_may_only_set_state() -> None:
    with pytest.raises(ContentError, match="may only use"):
        parse([{"endGame": {}}])
    with pytest.raises(ContentError):
        parse([{"nonsense": {}}])


def test_a_setup_that_names_nothing_fails_the_start(project: Project) -> None:
    with pytest.raises(ContentError):
        Session.begin(
            project.compile().library,
            "tiny",
            setup=[{"setFlag": {"entity": "nobody", "flag": "x"}}],
        )
