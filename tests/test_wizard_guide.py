"""The Creator's Guide, story shapes and sparks.

What is worth guarding: the guide is a pure state machine whose state survives
a JSON round trip, so a half-finished guide can be picked up; answering a step
again replaces what the first answer wrote rather than piling on; shapes merge
into a story without clobbering it and are the same structure in every flavour
(the genre-neutral rule); and sparks are deterministic, so "another" is just
the next seed.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from conftest import game_pack
from mace.wizard.generators import FLAVOURS
from mace.wizard.guide import (
    GUIDE,
    SHAPES,
    SPARKS,
    GuideState,
    Prompt,
    apply_shape,
    guide_start,
    guide_step,
    shape_outline,
    spark,
)
from mace.wizard.project import Project
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.story import Beat, Story, Stub
from mace.wizard.studio import Desk, Studio
from test_cli_author import drive

ANSWERS = {
    "who": "A ferry-hand's apprentice who needs a debt cleared",
    "ending": "The ferry is hers",
    "obstacle": "The creditor owns every boat",
    "places": "The landing, The counting-house, The fair green",
    "faces": "Orla - the clerk, secretly kind; Mr Venn - the creditor",
    "push-back": "The river is rising",
    "losing": "The creditor takes the ferry",
}


def run_through(story: Story) -> tuple[Story, GuideState, Prompt]:
    """Answer every step, with a beat and a stub for the planning one."""
    state, prompt = guide_start(story)
    for one in GUIDE:
        assert prompt.id == one.id
        if one.id == "take":
            for typed in ("Find the ledger", "place the archive", "", ""):
                story, state, prompt = guide_step(story, state, typed)
        else:
            story, state, prompt = guide_step(story, state, ANSWERS[one.id])
    return story, state, prompt


# ── The guide ─────────────────────────────────────────────────────────────


def test_there_are_eight_prompts_each_with_help_and_an_example() -> None:
    assert len(GUIDE) == 8
    assert len({one.id for one in GUIDE}) == 8
    for one in GUIDE:
        assert one.question and one.help and one.example and one.feeds_text


def test_a_full_run_fills_the_whole_story() -> None:
    story, state, prompt = run_through(Story())

    assert prompt.kind == "done" and state.step == len(GUIDE)
    assert "mace brief" in prompt.text
    assert story.goal == "The ferry is hers"
    assert story.pitch.startswith("A ferry-hand's apprentice")
    assert "Standing in the way: The creditor owns every boat." in story.pitch
    assert "Orla and Mr Venn" in story.pitch
    assert [one.title for one in story.beats] == ["Find the ledger"]
    kinds = {(one.kind, one.name) for one in story.stubs}
    assert ("place", "The fair green") in kinds
    assert ("character", "Orla") in kinds and ("place", "Archive") in kinds
    assert "The world pushes back: The river is rising." in story.notes
    assert "Losing costs: The creditor takes the ferry." in story.notes


def test_the_planning_step_is_planning_backwards() -> None:
    story = Story()
    state, _ = guide_start(story)
    story, state, _ = guide_step(story, state, "Someone")
    story, state, _ = guide_step(story, state, "Win the day")
    story, state, prompt = guide_step(story, state, "Something")
    assert prompt.id == "take" and "Win the day" in prompt.text


def test_skip_moves_on_and_writes_nothing() -> None:
    story = Story()
    state, _ = guide_start(story)
    again, state, prompt = guide_step(story, state, "", move="skip")
    assert again == story and prompt.id == "ending"
    again, state, prompt = guide_step(story, state, "   ")
    assert again == story and prompt.id == "obstacle"


def test_skipping_the_planning_step_leaves_no_beats() -> None:
    story = Story()
    state, _ = guide_start(story)
    for _ in range(3):
        story, state, prompt = guide_step(story, state, "", move="skip")
    assert prompt.id == "take"
    story, state, prompt = guide_step(story, state, "", move="skip")
    assert prompt.id == "places" and not story.beats


def test_back_goes_back_and_answering_again_replaces() -> None:
    story = Story()
    state, _ = guide_start(story)
    story, state, _ = guide_step(story, state, "A first try")
    story, state, prompt = guide_step(story, state, "", move="skip")
    story, state, prompt = guide_step(story, state, "", move="back")
    assert prompt.id == "ending"
    story, state, prompt = guide_step(story, state, "", move="back")
    assert prompt.id == "who"
    story, state, prompt = guide_step(story, state, "A second try")
    assert story.pitch == "A second try."


def test_answering_places_again_replaces_its_stubs_and_keeps_others() -> None:
    story = Story().with_stub(Stub(id="mine", kind="place", name="Mine"))
    story, state, _ = guide_step(story, GuideState(step=4), "Inn, Mill")
    assert {one.name for one in story.stubs} == {"Mine", "Inn", "Mill"}
    story, _, _ = guide_step(story, GuideState(step=4, said=state.said), "Barn")
    assert {one.name for one in story.stubs} == {"Mine", "Barn"}


def test_back_from_done_reopens_the_last_step_and_the_first_stays_put() -> None:
    story, state, _ = run_through(Story())
    story, state, prompt = guide_step(story, state, "", move="back")
    assert prompt.id == "losing"
    first, _ = guide_start(Story())
    _, _, prompt = guide_step(Story(), first, "", move="back")
    assert prompt.id == "who"


def test_the_state_round_trips_through_json_and_resumes() -> None:
    story = Story()
    state, _ = guide_start(story)
    story, state, _ = guide_step(story, state, ANSWERS["who"])
    story, state, _ = guide_step(story, state, ANSWERS["ending"])
    resumed = GuideState.read(json.loads(json.dumps(state.record())))
    assert resumed == state
    state2, prompt = guide_start(story, resumed)
    assert prompt.id == "obstacle" and state2.step == 2
    # A state mid-planning resumes mid-planning.
    story, state, _ = guide_step(story, state, ANSWERS["obstacle"])
    story, state, _ = guide_step(story, state, "Find the ledger")
    again = GuideState.read(json.loads(json.dumps(state.record())))
    assert again.plan is not None and again.plan.stage == "make"


@pytest.mark.parametrize(
    "raw",
    [
        "nope",
        {"step": 99},
        {"step": "1"},
        {"step": 1, "said": {"nonsense": "x"}},
        {"step": 1, "said": {"who": 3}},
        {"step": 3, "plan": {"stage": "sideways", "target": None}},
    ],
)
def test_a_state_nobody_gave_out_is_refused(raw: Any) -> None:
    with pytest.raises(ValueError):
        GuideState.read(raw)


def test_list_answers_read_names_and_notes() -> None:
    story, _, _ = guide_step(
        Story(),
        GuideState(step=5),
        "Orla - the clerk, kind to a fault\nMr Venn: the creditor",
    )
    notes = {one.name: one.notes for one in story.stubs}
    assert notes == {"Orla": "the clerk, kind to a fault", "Mr Venn": "the creditor"}


def test_a_stub_planning_already_made_is_not_made_twice() -> None:
    story = Story().with_stub(Stub(id="orla", kind="character", name="Orla"))
    story, _, _ = guide_step(story, GuideState(step=5), "orla, Venn")
    assert [one.name for one in story.stubs] == ["Orla", "Venn"]


# ── Shapes ────────────────────────────────────────────────────────────────


def test_there_are_five_shapes() -> None:
    assert [one.id for one in SHAPES] == [
        "fetch-chain",
        "locked-valley",
        "race-against-time",
        "three-clues",
        "escort",
    ]


@pytest.mark.parametrize("shape", [one.id for one in SHAPES])
def test_every_shape_applies_and_has_a_connected_spine(shape: str) -> None:
    story = apply_shape(Story(), shape, seed="one")
    ids = {one.id for one in story.beats}
    text = story.goal + "".join(b.title for b in story.beats)

    assert len(story.beats) >= 4 and story.stubs and story.goal
    assert all(set(one.after) <= ids for one in story.beats)
    assert any(not one.after for one in story.beats)
    assert "{" not in text and all("{" not in one.name for one in story.stubs)


@pytest.mark.parametrize("shape", [one.id for one in SHAPES])
def test_a_shape_is_the_same_structure_in_every_flavour(shape: str) -> None:
    """A flavour is a naming palette. The shape is not a genre idea."""
    structures = set()
    for flavour in FLAVOURS:
        story = apply_shape(Story(), shape, flavour.id, "one")
        index = {one.id: n for n, one in enumerate(story.beats)}
        structures.add(
            (
                tuple(tuple(index[a] for a in one.after) for one in story.beats),
                tuple((one.kind, one.notes) for one in story.stubs),
            )
        )
    assert len(structures) == 1


def test_shapes_are_deterministic_and_seeds_differ() -> None:
    a = apply_shape(Story(), "escort", "frontier", "one")
    assert a == apply_shape(Story(), "escort", "frontier", "one")
    assert a != apply_shape(Story(), "escort", "frontier", "two")


def test_a_shape_merges_without_clobbering() -> None:
    mine = Story(
        pitch="Mine",
        goal="My goal",
        notes="Mine too",
        beats=(Beat(id="hear-who-has-the-lantern", title="Mine"),),
        stubs=(Stub(id="orla-the-ferrywoman", kind="character", name="Mine"),),
    )
    story = apply_shape(mine, "fetch-chain", seed=0)
    again = apply_shape(story, "fetch-chain", seed=0)

    assert (story.pitch, story.goal, story.notes) == ("Mine", "My goal", "Mine too")
    assert story.beats[0].title == "Mine" and story.stubs[0].name == "Mine"
    assert len(again.beats) == 1 + 4 + 4
    assert len({one.id for one in again.beats}) == len(again.beats)
    assert len({one.id for one in again.stubs}) == len(again.stubs)
    known = {b.id for b in again.beats}
    assert all(set(one.after) <= known for one in again.beats)


def test_an_unknown_shape_or_flavour_says_what_there_is() -> None:
    with pytest.raises(KeyError, match="escort"):
        apply_shape(Story(), "heist")
    with pytest.raises(KeyError, match="frontier"):
        apply_shape(Story(), "escort", "cyberpunk")


def test_an_outline_names_roles_not_names() -> None:
    card = shape_outline(SHAPES[0])
    assert card["beats"][0]["title"].startswith("Hear who has [")
    assert card["beats"][-1]["after"]


# ── Sparks ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("flavour", [one.id for one in FLAVOURS])
def test_every_flavour_has_at_least_25_distinct_sparks(flavour: str) -> None:
    lines = SPARKS[flavour]
    assert len(lines) >= 25 and len(set(lines)) == len(lines)


def test_sparks_are_deterministic_and_seeds_differ() -> None:
    assert spark("frontier", 4) == spark("frontier", 4)
    assert spark("frontier", "4") == spark("frontier", 4)
    assert len({spark("stations", n) for n in range(12)}) > 5
    assert spark(None, 1) in SPARKS["settled-land"]


def test_an_unknown_spark_flavour_is_a_key_error() -> None:
    with pytest.raises(KeyError, match="settled-land"):
        spark("western", 0)


# ── Routes ────────────────────────────────────────────────────────────────


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    root = game_pack(tmp_path)
    return Desk(Studio.open(root, tmp_path))


def test_the_guide_over_the_dispatcher_round_trips_and_marks_dirty(desk: Desk) -> None:
    first = dispatch(desk, "POST", "/story/guide", {})
    assert first["screen"]["prompt"]["id"] == "who"
    assert first["screen"]["prompt"]["total"] == 8
    second = dispatch(
        desk,
        "POST",
        "/story/guide",
        {"state": first["screen"]["guide"], "answer": "A wanderer"},
    )
    assert second["screen"]["pitch"] == "A wanderer."
    assert second["screen"]["prompt"]["id"] == "ending"
    assert any(path.endswith("story.yml") for path in second["dirty"])
    back = dispatch(
        desk,
        "POST",
        "/story/guide",
        {"state": second["screen"]["guide"], "move": "back"},
    )
    assert back["screen"]["prompt"]["id"] == "who"


def test_a_guide_can_be_resumed_without_answering(desk: Desk) -> None:
    first = dispatch(desk, "POST", "/story/guide", {})
    second = dispatch(
        desk,
        "POST",
        "/story/guide",
        {"state": first["screen"]["guide"], "answer": "A wanderer"},
    )
    again = dispatch(
        desk,
        "POST",
        "/story/guide",
        {"state": second["screen"]["guide"], "move": "resume"},
    )
    assert again["screen"]["prompt"]["id"] == "ending"
    assert again["screen"]["pitch"] == "A wanderer."


def test_a_bad_guide_state_or_move_is_a_400(desk: Desk) -> None:
    for body in ({"state": {"step": 99}}, {"state": {"step": 1}, "move": "sideways"}):
        with pytest.raises(RouteError) as caught:
            dispatch(desk, "POST", "/story/guide", body)
        assert caught.value.status == 400


def test_shapes_are_listed_and_applied(desk: Desk) -> None:
    listed = dispatch(desk, "GET", "/story/shapes")
    assert len(listed["shapes"]) == 5
    assert {one["id"] for one in listed["flavours"]} == {one.id for one in FLAVOURS}
    reply = dispatch(
        desk,
        "POST",
        "/story/shape",
        {"shape": "locked-valley", "flavour": "stations", "seed": 3},
    )
    assert len(reply["screen"]["beats"]) == 5 and reply["screen"]["stubs"]
    assert any(path.endswith("story.yml") for path in reply["dirty"])
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/story/shape", {"shape": "nope"})
    assert caught.value.status == 400
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/story/shape", {})
    assert caught.value.status == 422


def test_a_spark_is_a_route_and_another_is_the_next_seed(desk: Desk) -> None:
    one = dispatch(desk, "POST", "/story/spark", {"flavour": "frontier", "seed": 1})
    assert one["spark"] == spark("frontier", 1)
    assert dispatch(desk, "POST", "/story/spark", {})["spark"] == spark(None, 0)
    with pytest.raises(RouteError) as caught:
        dispatch(desk, "POST", "/story/spark", {"flavour": "western"})
    assert caught.value.status == 400


def test_the_notes_reach_the_screen(desk: Desk) -> None:
    dispatch(
        desk, "POST", "/story", {"op": "say", "fields": {"notes": "Floods in spring"}}
    )
    assert dispatch(desk, "GET", "/story")["screen"]["notes"] == "Floods in spring"


# ── The terminal ──────────────────────────────────────────────────────────


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project.open(game_pack(tmp_path), tmp_path)


def test_the_terminal_suggests_the_guide_and_runs_it(project: Project) -> None:
    out = drive(
        project,
        "0",
        "G",
        "A wanderer",
        "A crown",
        "",  # the obstacle, skipped
        "",  # planning backwards: nothing needed
        "Inn",
        "",
        "",
        "",
        "q",  # out of the story screen
        "s",
        "q",
    )
    assert "start with [G]" in out
    assert "THE CREATOR'S GUIDE" in out and "mace brief" in out
    saved = yaml.safe_load((project.root / ".mace" / "story.yml").read_text())["story"]
    assert saved["goal"] == "A crown"
    assert saved["pitch"].startswith("A wanderer.")


def test_the_terminal_applies_a_shape_only_when_confirmed(project: Project) -> None:
    drive(project, "0", "s", "5", "1", "n", "q", "q")
    assert project.story.empty
    drive(project, "0", "s", "5", "2", "y", "q", "q")
    assert len(project.story.beats) == 4


def test_the_terminal_shows_sparks_until_q(project: Project) -> None:
    out = drive(project, "0", "k", "frontier", "", "", "q", "q")
    assert out.count("✦") == 3
    assert spark("frontier", 1)[1:] in out
