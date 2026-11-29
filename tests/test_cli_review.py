"""The terminal's Review and Import screens, driven by piped input."""

import builtins
import io
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from mace.cli.author import Stop, Wizard
from mace.wizard import review
from mace.wizard.changes import CHANGES_PATH, read_log
from mace.wizard.project import Project
from mace.wizard.studio import Studio
from test_wizard_review import BUNDLE, held, make

Typed = str | Callable[[], None]


def drive(project: Project, *typed: Typed) -> str:
    """Run the wizard against scripted answers; a callable runs as a side effect."""
    out = io.StringIO()
    wizard = Wizard(project, out, interactive=False)
    answers: Iterator[Typed] = iter(typed)

    def read(_prompt: str = "") -> str:
        item = next(answers)
        while callable(item):
            item()
            item = next(answers)
        return item

    original = builtins.input
    builtins.input = read  # type: ignore[assignment]
    try:
        wizard.home()
    except (Stop, StopIteration):
        pass
    finally:
        builtins.input = original
    return out.getvalue()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make(tmp_path)


@pytest.fixture
def project(root: Path) -> Project:
    return Studio.open(root).project


def test_import_review_accept_one_reject_one(root: Path, project: Project) -> None:
    pasted = BUNDLE.splitlines()
    shown = drive(
        project,
        "i",
        *pasted,
        ".",
        "r",
        "1",  # the drowned chapel: first, because a beat carries it
        "a",
        "2",  # now the ferryman or the castle, whichever sorts next
        "r",
        "too cheerful",
        "b",
        "q",
        "n",
    )
    assert "Imported: First act, the river crossing" in shown
    assert "2 new, 1 replaced; story: pitch, new beat `find-locket`" in shown
    assert "3 changes to review" in shown
    assert "Beat: Find the locket" in shown
    assert "Not tied to a beat" in shown
    assert "+ The Drowned Chapel" in shown
    assert "new place" in shown and "new character" in shown
    assert '"Where beat 3\'s locket is found."' in shown
    assert "~ The Castle" in shown and "changed place" in shown
    assert "Accepted The Drowned Chapel." in shown
    assert "Rejected" in shown

    left = {one.ref for one in review.pending(project)}
    assert "locations/drowned-chapel" not in left
    assert len(left) == 1
    log = read_log((root / CHANGES_PATH).read_text())[0]
    assert [one.note for one in log.rejected] == ["too cheerful"]
    # What was rejected is gone from the disk too, not only from memory.
    rejected = log.rejected[0].ref
    collection, _, local_id = rejected.partition("/")
    reread = Project.open(root)
    if rejected == "locations/castle":
        assert held(reread, collection, local_id)["name"] == "The Castle"
    else:
        assert reread.get(collection, local_id) is None


def test_the_task_list_shows_a_review_row_only_when_there_is_something(
    root: Path, project: Project
) -> None:
    quiet = drive(project, "q")
    assert "to review" not in quiet
    review.import_bundle(project, BUNDLE)
    busy = drive(project, "q")
    assert "Review" in busy and "3 changes to review" in busy


def test_a_change_shows_before_and_after(root: Path, project: Project) -> None:
    review.import_bundle(project, BUNDLE)
    shown = drive(project, "r", "3", "b", "b", "q")
    # Sorted: the chapel (it serves a beat), then the others by reference.
    assert "~ The Castle — changed place" in shown
    assert "was: (not set)" in shown
    assert "now: Beyond the drowned chapel." in shown


def test_accept_all(root: Path, project: Project) -> None:
    review.import_bundle(project, BUNDLE)
    shown = drive(project, "r", "A", "q")
    assert "Accepted all 3." in shown
    assert review.pending(project) == []


def test_editing_from_review_and_saving_approves(root: Path, project: Project) -> None:
    review.import_bundle(project, BUNDLE)
    shown = drive(project, "r", "1", "e", "1", "The Chapel", "b", "b", "q")
    assert "Saved; your own edit counts as reviewed." in shown
    assert "locations/drowned-chapel" not in {
        one.ref for one in review.pending(project)
    }
    assert (
        held(Project.open(root), "locations", "drowned-chapel")["name"] == "The Chapel"
    )


def test_opening_the_editor_and_changing_nothing_approves_nothing(
    root: Path, project: Project
) -> None:
    review.import_bundle(project, BUNDLE)
    shown = drive(project, "r", "1", "e", "b", "b", "q")
    assert "You changed nothing, so it is still waiting for review." in shown
    assert "locations/drowned-chapel" in {one.ref for one in review.pending(project)}


def test_import_from_a_file(root: Path, project: Project, tmp_path: Path) -> None:
    bundle = tmp_path / "bundle.yml"
    bundle.write_text(BUNDLE)
    shown = drive(project, "i", str(bundle), "q")
    assert "Imported: First act" in shown
    assert project.get("locations", "drowned-chapel") is not None


def test_a_malformed_bundle_says_so_and_writes_nothing(
    root: Path, project: Project
) -> None:
    shown = drive(project, "i", "this: [is not", ".", "q")
    assert "Nothing was written." in shown
    assert not (root / CHANGES_PATH).exists()


def test_changes_from_outside_are_noticed_on_the_next_screen(
    root: Path, project: Project
) -> None:
    def claude_edits() -> None:
        text = (root / "places.yml").read_text()
        (root / "places.yml").write_text(text.replace("The Castle", "The Fortress"))

    shown = drive(project, "v", claude_edits, "x", "q")
    assert "1 file changed outside the wizard — 1 change to review." in shown
    assert {one.ref for one in review.pending(project)} == {"locations/castle"}


def test_a_collision_asks_which_to_keep(root: Path, project: Project) -> None:
    project.put("locations", {"id": "castle", "name": "My Castle"})

    def claude_edits() -> None:
        text = (root / "places.yml").read_text()
        (root / "places.yml").write_text(text.replace("The Castle", "Their Castle"))

    shown = drive(project, claude_edits, "x", "t", "q", "n")
    assert "You and an outside edit both changed `locations/castle`." in shown
    assert held(project, "locations", "castle")["name"] == "Their Castle"
    assert project.collisions == []
