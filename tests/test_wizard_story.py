"""The story layer: a plan kept beside the build, and stubs that become real.

What is worth guarding: a story round-trips through `.mace/story.yml` without
disturbing anything else; a wrong story is a problem on the wizard's list and
never a refusal (and never a `mace validate` error); a stub offered in a
picker is made real through the ordinary creation path the moment it is
chosen, and content never ends up holding `stub:`; and planning backwards,
being pure, can be driven with no disk at all.
"""

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from conftest import game_pack
from mace.content.validation import Severity
from mace.model.jsonschema import story_schema
from mace.wizard.dependencies import analyze_project
from mace.wizard.flows import LOCATION
from mace.wizard.planning import parse_stub, plan_start, plan_step
from mace.wizard.project import Project
from mace.wizard.query import Catalog, Query
from mace.wizard.story import (
    Beat,
    Story,
    Stub,
    chart_join,
    problems,
    realize,
    summary,
)
from mace.wizard.tasks import State, review
from test_cli_author import drive


@pytest.fixture
def project(tmp_path: Path) -> Project:
    return Project.open(game_pack(tmp_path), tmp_path)


def story_of(*beats: Beat, stubs: tuple[Stub, ...] = ()) -> Story:
    return Story(pitch="p", goal="g", beats=beats, stubs=stubs)


# ── The model and the file ────────────────────────────────────────────────────


def test_no_file_is_an_empty_story_and_saving_writes_nothing(project: Project) -> None:
    assert project.story.empty
    assert project.save() == []
    assert not (project.root / ".mace" / "story.yml").exists()


def test_a_story_round_trips_through_its_file(project: Project) -> None:
    story = story_of(
        Beat(id="cross", title="Cross", after=("pay",), realized_by=("scenes/x",)),
        Beat(id="pay", title="Pay"),
        stubs=(Stub(id="ferryman", kind="character", name="Ferryman", notes="grumpy"),),
    )
    project.tell(story)

    assert [str(path) for path in project.save()] == [".mace/story.yml"]
    written = yaml.safe_load((project.root / ".mace" / "story.yml").read_text())
    assert written["story"]["formatVersion"] == 1
    assert written["story"]["beats"][0]["realizedBy"] == ["scenes/x"]

    reopened = Project.open(project.root, project.root.parent)
    assert reopened.story == story


def test_saving_only_writes_when_the_story_changed(project: Project) -> None:
    project.tell(story_of())
    project.save()
    project.tell(story_of())  # identical
    assert project.save() == []


def test_a_story_that_will_not_load_is_never_overwritten(project: Project) -> None:
    path = project.root / ".mace" / "story.yml"
    path.parent.mkdir(exist_ok=True)
    path.write_text("story:\n  stubs:\n    - {id: x, kind: dragon, name: X}\n")

    broken = Project.open(project.root, project.root.parent)
    assert broken.story.empty and broken.story_error
    assert any("could not be read" in one.message for one in broken.report().problems)

    broken.tell(story_of())
    broken.save()
    assert "dragon" in path.read_text()


def test_saving_the_story_keeps_the_authors_comments(project: Project) -> None:
    path = project.root / ".mace" / "story.yml"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        "# my story, my notes\n"
        "story:\n"
        "  formatVersion: 1\n"
        "  pitch: p  # keep it short\n"
        "  goal: g\n"
        "  beats:\n"
        "    # the first thing\n"
        "    - id: cross\n"
        "      title: Cross  # not yet\n"
        "    - id: pay\n"
        "      title: Pay\n"
    )
    opened = Project.open(project.root, project.root.parent)
    edited = opened.story.model_copy(update={"goal": "a better goal"})
    opened.tell(edited)
    assert [str(one) for one in opened.save()] == [".mace/story.yml"]

    text = path.read_text()
    for kept in (
        "# my story, my notes",
        "# keep it short",
        "# the first thing",
        "# not yet",
    ):
        assert kept in text
    assert yaml.safe_load(text)["story"]["goal"] == "a better goal"
    assert Project.open(project.root, project.root.parent).story == edited


def test_the_schema_accepts_what_the_model_writes_and_rejects_nonsense() -> None:
    check = Draft202012Validator(story_schema())
    good = {"story": story_of(Beat(id="a-b", title="A")).authored()}
    assert not list(check.iter_errors(good))
    assert list(
        check.iter_errors({"story": {"beats": [{"id": "Bad Id", "title": "x"}]}})
    )
    assert list(
        check.iter_errors({"story": {"stubs": [{"id": "a", "kind": "x", "name": "n"}]}})
    )
    on_disk = json.loads(
        (Path(__file__).parent.parent / "schemas" / "story.schema.json").read_text()
    )
    assert on_disk == story_schema()


# ── Reading the story ─────────────────────────────────────────────────────────


def test_the_tree_nests_by_after_and_survives_a_cycle() -> None:
    story = story_of(
        Beat(id="end", title="End", after=("mid",)),
        Beat(id="start", title="Start"),
        Beat(id="mid", title="Mid", after=("start",)),
    )
    assert [(d, b.id) for d, b in story.tree()] == [
        (0, "start"),
        (1, "mid"),
        (2, "end"),
    ]

    loop = story_of(
        Beat(id="a", title="A", after=("b",)), Beat(id="b", title="B", after=("a",))
    )
    assert {b.id for _, b in loop.tree()} == {"a", "b"}


def test_removing_a_beat_releases_the_beats_that_followed_it() -> None:
    story = story_of(Beat(id="a", title="A"), Beat(id="b", title="B", after=("a",)))
    assert story.without_beat("a").beat("b").after == ()  # type: ignore[union-attr]


def test_the_summary_counts_what_is_built_and_made() -> None:
    story = story_of(
        Beat(id="a", title="A", realized_by=("scenes/x",)),
        Beat(id="b", title="B"),
        Beat(id="c", title="C"),
        stubs=(
            Stub(id="s", kind="item", name="S", becomes="entities/s"),
            Stub(id="t", kind="item", name="T"),
        ),
    )
    assert summary(story) == "3 beats, 2 not built · 2 stubs, 1 made"
    assert summary(Story()) == "nothing yet"


# ── Problems ──────────────────────────────────────────────────────────────────


def test_problems_grade_what_is_unfinished_against_what_is_broken(
    project: Project,
) -> None:
    project.tell(
        story_of(
            Beat(id="a", title="A", after=("ghost",), realized_by=("locations/home",)),
            Beat(id="b", title="B", after=("c",)),
            Beat(id="c", title="C", after=("b",), realized_by=("scenes/gone",)),
            stubs=(Stub(id="f", kind="character", name="Ferryman"),),
        )
    )
    found = {(one.object_id, one.severity, one.field) for one in problems(project)}

    assert ("a", Severity.WARNING, "after") in found  # missing beat
    assert ("b", Severity.WARNING, "after") in found  # cycle
    assert ("c", Severity.WARNING, "after") in found
    assert ("b", Severity.NOTE, "realizedBy") in found  # not built
    assert ("c", Severity.NOTE, "realizedBy") in found  # points at nothing
    assert ("f", Severity.NOTE, "becomes") in found  # unmade stub
    assert not any(
        one.object_id == "a" and one.field == "realizedBy" for one in problems(project)
    )


def test_story_problems_are_on_the_wizards_list_but_not_the_validators(
    project: Project,
) -> None:
    from mace.content.validation import validate_library

    project.tell(story_of(Beat(id="a", title="A")))

    assert any(one.collection == "story" for one in project.report().problems)
    library = project.compile().library
    assert not any(
        one.collection == "story" for one in validate_library(library).problems
    )


def test_the_task_list_has_a_story_row_that_tracks_the_plan(project: Project) -> None:
    assert review(project).story.state is State.EMPTY  # type: ignore[union-attr]
    project.tell(story_of(Beat(id="a", title="A")))
    row = review(project).story
    assert row is not None and row.state is State.STARTED
    assert row.summary == "1 beat, 1 not built"

    project.tell(story_of(Beat(id="a", title="A", realized_by=("locations/home",))))
    assert review(project).story.state is State.DONE  # type: ignore[union-attr]
    # It is a row of its own: the sections and their percentage are untouched.
    assert all(task.section.id != "story" for task in review(project).tasks)


# ── Stubs in pickers, made real on first use ──────────────────────────────────


FERRYMAN = Stub(
    id="ferryman", kind="character", name="Ferryman", notes="grumpy, owes a debt"
)
COIN = Stub(id="coin", kind="item", name="Coin of Passage")
DOCK = Stub(id="dock", kind="place", name="Old Dock")


def test_pickers_offer_only_the_stubs_that_fit_and_are_not_made(
    project: Project,
) -> None:
    project.tell(
        Story(
            stubs=(
                FERRYMAN,
                COIN,
                DOCK,
                Stub(id="o", kind="item", name="O", becomes="entities/o"),
            )
        )
    )
    catalog = Catalog(project)

    def stubs(query: Query) -> list[str]:
        return [o.value for o in query.options(catalog) if o.value.startswith("stub:")]

    assert stubs(Query("entities", where={"kind": "actor"})) == ["stub:ferryman"]
    assert stubs(Query("entities", where={"kind": "item"})) == ["stub:coin"]
    assert stubs(Query("entities")) == ["stub:ferryman", "stub:coin"]
    assert stubs(Query("locations")) == ["stub:dock"]
    assert stubs(Query("quests")) == []
    offered = next(
        o for o in Query("locations").options(catalog) if o.value == "stub:dock"
    )
    assert (offered.label, offered.note) == ("Old Dock", "not made yet")
    # Listings of what the pack holds never include a plan.
    assert stubs(Query("locations", scope="project")) == []


def test_choosing_a_stub_makes_the_real_thing_and_content_never_holds_the_stub(
    project: Project,
) -> None:
    project.tell(Story(stubs=(FERRYMAN, DOCK)))
    step = LOCATION.step("location.entities")

    step.write(project, ["stub:ferryman"], "home")

    assert project.get("locations", "home")["entities"] == ["ferryman"]  # type: ignore[index]
    made = project.get("entities", "ferryman")
    assert made is not None
    assert made["name"] == "Ferryman" and made["kind"] == "actor"
    assert "hitpoints" in made["stats"]  # the same starter stats `create` gives
    assert project.story.stub("ferryman").becomes == "entities/ferryman"  # type: ignore[union-attr]
    assert [n.text for n in project.notes.notes if n.about == "entities/ferryman"] == [
        "grumpy, owes a debt"
    ]
    assert "stub:" not in json.dumps(
        {
            c: {i: dict(h.data) for i, h in objs.items()}
            for c, objs in project.objects.items()
        }
    )
    # Made once: offered no more, and a second use reuses it.
    assert not [
        o
        for o in Query("entities").options(Catalog(project))
        if o.value.startswith("stub:")
    ]
    step.write(project, ["stub:ferryman", "gold"], "castle")
    assert project.get("locations", "castle")["entities"] == ["ferryman", "gold"]  # type: ignore[index]
    assert len(project.ids("entities")) == 3


def test_a_stub_for_a_place_becomes_a_location(project: Project) -> None:
    project.tell(Story(stubs=(DOCK,)))
    assert realize(project, "dock") == "locations/old-dock"
    assert project.get("locations", "old-dock")["name"] == "Old Dock"  # type: ignore[index]


def test_an_object_the_author_already_made_is_linked_not_duplicated(
    project: Project,
) -> None:
    project.tell(Story(stubs=(Stub(id="g", kind="item", name="Gold"),)))
    assert realize(project, "g") == "entities/gold"
    assert project.get("entities", "gold")["name"] == "Gold"  # type: ignore[index]
    assert project.notes.notes == ()


def test_a_value_that_merely_looks_like_a_stub_passes_through(project: Project) -> None:
    project.tell(Story(stubs=(FERRYMAN,)))
    step = LOCATION.step("location.description")
    step.write(project, "stub:nobody", "home")
    assert project.get("locations", "home")["description"] == "stub:nobody"  # type: ignore[index]
    assert project.get("entities", "ferryman") is None


def test_flag_stubs_are_never_offered_or_made(project: Project) -> None:
    project.tell(Story(stubs=(Stub(id="f", kind="flag", name="Paid"),)))
    assert not [
        o for o in Query("entities").options(Catalog(project)) if "stub" in o.value
    ]
    with pytest.raises(ValueError):
        realize(project, "f")


# ── Planning backwards ────────────────────────────────────────────────────────


def test_planning_backwards_chains_beats_and_leaves_stubs() -> None:
    story = Story(goal="Reach the far shore")
    plan, prompt = plan_start(story)
    assert prompt.kind == "need" and "Reach the far shore" in prompt.text

    story, plan, prompt = plan_step(story, plan, "Get across the river")
    assert prompt.kind == "make" and "Added the beat" in prompt.note
    story, plan, prompt = plan_step(story, plan, "character the ferryman")
    story, plan, prompt = plan_step(story, plan, "item coin of passage")
    assert [(s.kind, s.name) for s in story.stubs] == [
        ("character", "Ferryman"),
        ("item", "Coin of passage"),
    ]
    assert story.stubs[0].notes == "Needed for “Get across the river”."

    story, plan, prompt = plan_step(story, plan, "")  # done with stubs
    assert prompt.kind == "need" and "Get across the river" in prompt.text
    story, plan, prompt = plan_step(story, plan, "Find a way to pay")
    story, plan, prompt = plan_step(story, plan, "")
    story, plan, prompt = plan_step(story, plan, "")  # blank stops
    assert prompt.kind == "done"

    # Each new beat is listed in `after` by the one it was needed for.
    assert story.beat("get-across-the-river").after == ("find-a-way-to-pay",)  # type: ignore[union-attr]
    assert story.beat("find-a-way-to-pay").after == ()  # type: ignore[union-attr]
    assert plan_step(story, plan, "more")[2].kind == "done"


def test_planning_can_start_from_a_beat_and_ids_stay_unique() -> None:
    story = Story(beats=(Beat(id="x", title="X"),))
    plan, prompt = plan_start(story, "x")
    assert "“X”" in prompt.text
    story, plan, _ = plan_step(story, plan, "X")
    assert [b.id for b in story.beats] == ["x", "x-2"]
    assert story.beat("x").after == ("x-2",)  # type: ignore[union-attr]
    assert plan_start(story, "nope")[0].target is None


def test_a_stub_answer_that_names_no_kind_is_explained_not_swallowed() -> None:
    story, plan, _ = plan_step(Story(), plan_start(Story())[0], "A beat")
    again, same, prompt = plan_step(story, plan, "the ferryman")
    assert again == story and same == plan
    assert "character, item, place" in prompt.note
    assert parse_stub("Location: the old dock") == ("place", "Old dock")
    assert parse_stub("item") is None


# ── The chart join ────────────────────────────────────────────────────────────


def test_a_beat_maps_to_the_chart_nodes_of_what_realizes_it(project: Project) -> None:
    project.tell(
        story_of(
            Beat(id="go", title="Go to the castle", realized_by=("locations/castle",)),
            Beat(id="idea", title="An idea"),
            Beat(id="dangling", title="Dangling", realized_by=("scenes/gone",)),
            stubs=(DOCK,),
        )
    )
    joined = chart_join(project.story, analyze_project(project))

    json.dumps(joined)  # JSON-safe
    by_id = {b["id"]: b for b in joined["beats"]}
    assert by_id["go"]["realized"] and by_id["go"]["nodes"] == ["place:tiny:castle"]
    assert by_id["idea"]["nodes"] == [] and not by_id["idea"]["realized"]
    assert by_id["dangling"]["nodes"] == []
    assert joined["stubs"] == [
        {"id": "dock", "kind": "place", "name": "Old Dock", "becomes": None}
    ]


# ── The Story screen ──────────────────────────────────────────────────────────


def test_the_story_screen_plans_backwards_and_the_plan_is_saved(
    project: Project,
) -> None:
    out = drive(
        project,
        "0",
        "g",
        "Win the day",
        "",
        "b",
        "Cross the river",
        "character the ferryman",
        "",
        "",
        "q",
        "s",
        "q",
    )

    assert "0. ○  Story" in out
    assert "Cross the river" in out and "not made yet" in out
    saved = yaml.safe_load((project.root / ".mace" / "story.yml").read_text())["story"]
    assert saved["goal"] == "Win the day"
    assert saved["beats"][0]["title"] == "Cross the river"
    assert saved["stubs"][0]["name"] == "Ferryman"


def test_the_story_screen_links_a_beat_to_content(project: Project) -> None:
    project.tell(story_of(Beat(id="a", title="Reach the castle")))
    out = drive(project, "0", "l", "1", "1", "2", "q", "q")  # 1 = locations, 2 = home

    assert "locations/home" in out
    assert project.story.beat("a").realized_by == ("locations/home",)  # type: ignore[union-attr]
