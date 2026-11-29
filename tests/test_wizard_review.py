"""Review, import and reload from outside (ADR-0012, ADR-0013 point 6).

The pack here is written by hand as text, with a comment on a key nobody will
touch, because the promises are about what survives: a neighbour in the same
file, a comment, the author's own unsaved work.
"""

import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

from mace.content import ContentError
from mace.wizard import review
from mace.wizard.changes import CHANGES_PATH, read_log
from mace.wizard.project import Project
from mace.wizard.share import backup_project, export_pack, restore_open_project
from mace.wizard.studio import Studio
from mace.wizard.tasks import review as task_list

PACK = """\
id: tiny
name: Tiny
version: 0.1.0
kind: game
maceVersion: ^0.1
"""

GAME = """\
game:
  name: Tiny
  player: {entity: hero, startLocation: home}
  winConditions:
    - atLocation: {location: castle}
"""

PLACES = """\
# Where things are.
locations:
  - id: home
    name: Home
    description: Six houses and a well.  # keep this note
    exits: [{to: castle, route: road}]

  - id: castle
    name: The Castle

routes:
  - id: road
    from: home
    to: castle
    ticks: 6
"""

PEOPLE = """\
entities:
  - id: hero
    kind: actor
    name: Hero
    playable: true
    stats:
      hitpoints: {base: 20, max: 20}
      stamina: {base: 10, max: 10}
      charisma: {base: 30}
  - id: gold
    kind: item
    name: Gold
    item: {baseValue: 1}
"""


def make(tmp_path: Path) -> Path:
    root = tmp_path / "tiny"
    root.mkdir()
    (root / "pack.yml").write_text(PACK)
    (root / "game.yml").write_text(GAME)
    (root / "places.yml").write_text(PLACES)
    (root / "people.yml").write_text(PEOPLE)
    return root


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make(tmp_path)


@pytest.fixture
def studio(root: Path) -> Studio:
    return Studio.open(root)


def held(project: Project, collection: str, local_id: str) -> Mapping[str, Any]:
    found = project.get(collection, local_id)
    assert found is not None, f"no {collection}/{local_id}"
    return found


def refs(project: Project) -> dict[str, str]:
    return {one.ref: one.kind for one in review.pending(project)}


def outside(root: Path, name: str, old: str, new: str) -> None:
    """Edit a pack file the way another program would."""
    path = root / name
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


# ── The baseline ──────────────────────────────────────────────────────────


def test_baseline_is_made_the_first_time_a_studio_opens(root: Path) -> None:
    assert not (root / ".mace" / "reviewed").exists()
    project = Studio.open(root).project

    reviewed = root / ".mace" / "reviewed"
    assert (reviewed / "places.yml").read_text() == PLACES
    assert (reviewed / "pack.yml").read_text() == PACK
    assert review.pending(project) == []


def test_reading_a_project_does_not_write_a_baseline(root: Path) -> None:
    project = Project.open(root)
    assert review.pending(project) == []
    assert not (root / ".mace").exists()


def test_the_baseline_is_not_another_pack(root: Path) -> None:
    from mace.content.discovery import find_packs

    Studio.open(root)
    assert find_packs(root) == [root]


def test_an_existing_baseline_is_left_alone(root: Path) -> None:
    Studio.open(root)
    outside(root, "places.yml", "The Castle", "The Fortress")
    again = Studio.open(root).project
    assert refs(again) == {"locations/castle": "changed"}


def test_export_leaves_the_baseline_out_and_backup_keeps_it(
    studio: Studio, tmp_path: Path
) -> None:
    exported = export_pack(studio.project, tmp_path / "out")
    with zipfile.ZipFile(exported) as archive:
        assert not [one for one in archive.namelist() if ".mace" in one]
    backed = backup_project(studio.project, tmp_path / "out")
    with zipfile.ZipFile(backed) as archive:
        assert ".mace/reviewed/places.yml" in archive.namelist()


# ── Seeing the difference ────────────────────────────────────────────────


def test_outside_edits_are_pending_by_object(root: Path, studio: Studio) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    outside(
        root,
        "people.yml",
        "  - id: gold",
        "  - id: ferryman\n    kind: actor\n    name: Old Tam\n  - id: gold",
    )
    (root / "places.yml").write_text(
        (root / "places.yml")
        .read_text()
        .replace(
            "routes:\n  - id: road\n    from: home\n    to: castle\n    ticks: 6\n", ""
        )
    )
    assert studio.refresh().files

    found = {one.ref: one for one in review.pending(studio.project)}
    assert {key: one.kind for key, one in found.items()} == {
        "locations/castle": "changed",
        "entities/ferryman": "added",
        "routes/road": "removed",
    }
    castle = found["locations/castle"]
    assert castle.before == {"id": "castle", "name": "The Castle"}
    assert castle.after == {"id": "castle", "name": "The Fortress"}
    assert castle.home == "places.yml"
    assert found["entities/ferryman"].noun == "character"
    assert found["entities/ferryman"].name == "Old Tam"


def test_a_removed_object_is_pending_too(root: Path, studio: Studio) -> None:
    (root / "places.yml").write_text(PLACES.split("routes:")[0])
    studio.refresh()
    assert refs(studio.project) == {"routes/road": "removed"}
    (removed,) = review.pending(studio.project)
    assert removed.before is not None and removed.before["ticks"] == 6
    assert removed.after is None


def test_whitespace_and_comment_edits_are_not_changes(
    root: Path, studio: Studio
) -> None:
    text = PLACES.replace("# Where things are.", "# Where things are, more or less.")
    text = text.replace("name: Home", "name:   Home").replace(
        "exits: [{to: castle, route: road}]",
        "exits:\n      - {to: castle, route: road}",
    )
    (root / "places.yml").write_text(text)
    assert studio.refresh().files == ("places.yml",)
    assert review.pending(studio.project) == []


def test_a_game_manifest_change_is_a_change(root: Path, studio: Studio) -> None:
    outside(root, "game.yml", "name: Tiny", "name: Tinier")
    studio.refresh()
    assert refs(studio.project) == {"game/game": "changed"}


def test_the_manifest_is_one_object(root: Path, studio: Studio) -> None:
    outside(root, "pack.yml", "version: 0.1.0", "version: 0.2.0")
    studio.refresh()
    assert refs(studio.project) == {"pack/pack": "changed"}
    assert studio.project.manifest.version == "0.2.0"
    review.reject(studio.project, ["pack/pack"])
    assert (root / "pack.yml").read_text() == PACK
    assert review.pending(studio.project) == []


# ── Accepting ────────────────────────────────────────────────────────────


def test_accepting_one_object_does_not_approve_its_neighbour(
    root: Path, studio: Studio
) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    outside(root, "places.yml", "name: Home", "name: Hearth")
    studio.refresh()
    assert refs(studio.project) == {
        "locations/castle": "changed",
        "locations/home": "changed",
    }

    assert review.accept(studio.project, ["locations/castle"]) == ["locations/castle"]

    assert refs(studio.project) == {"locations/home": "changed"}
    approved = yaml.safe_load((root / ".mace/reviewed/places.yml").read_text())
    names = {one["id"]: one["name"] for one in approved["locations"]}
    assert names == {"home": "Home", "castle": "The Fortress"}


def test_accept_all(root: Path, studio: Studio) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    outside(root, "game.yml", "name: Tiny", "name: Tinier")
    studio.refresh()
    assert len(review.accept_all(studio.project)) == 2
    assert review.pending(studio.project) == []


def test_accepting_an_addition_and_a_removal(root: Path, studio: Studio) -> None:
    outside(
        root,
        "people.yml",
        "  - id: gold",
        "  - id: ferryman\n    kind: actor\n    name: Old Tam\n  - id: gold",
    )
    (root / "places.yml").write_text(PLACES.split("routes:")[0])
    studio.refresh()
    review.accept_all(studio.project)
    approved = yaml.safe_load((root / ".mace/reviewed/people.yml").read_text())
    assert "ferryman" in [one["id"] for one in approved["entities"]]
    approved = yaml.safe_load((root / ".mace/reviewed/places.yml").read_text())
    assert "routes" not in approved or not approved["routes"]


# ── Rejecting ────────────────────────────────────────────────────────────


def test_reject_restores_each_kind(root: Path, studio: Studio) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    outside(
        root,
        "people.yml",
        "  - id: gold",
        "  - id: ferryman\n    kind: actor\n    name: Old Tam\n  - id: gold",
    )
    (root / "places.yml").write_text(
        (root / "places.yml").read_text().split("routes:")[0]
    )
    studio.refresh()
    assert len(refs(studio.project)) == 3

    done = review.reject(
        studio.project,
        ["locations/castle", "entities/ferryman", "routes/road"],
        note="make the ferryman greedier",
    )
    studio.save()

    assert len(done) == 3
    assert review.pending(studio.project) == []
    reread = Project.open(root)
    assert held(reread, "locations", "castle")["name"] == "The Castle"
    assert reread.get("entities", "ferryman") is None
    assert held(reread, "routes", "road")["ticks"] == 6
    # The comment on a key that was never touched is still in the file.
    assert "# keep this note" in (root / "places.yml").read_text()

    log = read_log((root / CHANGES_PATH).read_text())[0]
    assert {one.ref for one in log.rejected} == {
        "locations/castle",
        "entities/ferryman",
        "routes/road",
    }
    assert all(one.note == "make the ferryman greedier" for one in log.rejected)


def test_reject_without_a_note_records_nothing(root: Path, studio: Studio) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    studio.refresh()
    review.reject(studio.project, ["locations/castle"])
    assert not (root / CHANGES_PATH).exists()


# ── The author's own edits ───────────────────────────────────────────────


def test_a_wizard_save_approves_only_what_it_wrote(root: Path, studio: Studio) -> None:
    # Claude changes the castle, in the same file the author is about to edit.
    outside(root, "places.yml", "The Castle", "The Fortress")
    studio.refresh()

    studio.project.put("locations", {"id": "home", "name": "Hearth"})
    studio.save()

    assert refs(studio.project) == {"locations/castle": "changed"}
    # And what the author wrote is in the baseline.
    approved = yaml.safe_load((root / ".mace/reviewed/places.yml").read_text())
    names = {one["id"]: one["name"] for one in approved["locations"]}
    assert names == {"home": "Hearth", "castle": "The Castle"}


def test_new_and_deleted_objects_from_the_wizard_are_approved(
    studio: Studio,
) -> None:
    studio.project.put("locations", {"id": "mill", "name": "The Mill"})
    studio.project.drop("routes", "road")
    assert review.pending(studio.project) == []  # unsaved edits are the author's
    studio.save()
    assert review.pending(studio.project) == []
    assert studio.project.authored == set()


def test_game_edits_from_the_wizard_are_approved(studio: Studio) -> None:
    studio.project.set_game({**(studio.project.game or {}), "name": "Mine"})
    studio.save()
    assert review.pending(studio.project) == []


# ── Reload and collisions ────────────────────────────────────────────────


def test_nothing_changed_means_nothing_to_do(studio: Studio) -> None:
    assert not studio.project.changed_on_disk()
    assert studio.refresh().files == ()


def test_new_and_removed_files_are_noticed(root: Path, studio: Studio) -> None:
    (root / "extra.yml").write_text("locations:\n  - id: mill\n    name: The Mill\n")
    (root / "people.yml").unlink()
    changes = studio.project.changed_on_disk()
    assert [str(one) for one in changes.added] == ["extra.yml"]
    assert [str(one) for one in changes.removed] == ["people.yml"]
    studio.refresh()
    assert studio.project.get("locations", "mill") is not None
    assert studio.project.get("entities", "hero") is None
    assert not studio.project.changed_on_disk()


def test_unsaved_edit_to_a_different_object_is_not_a_collision(
    root: Path, studio: Studio
) -> None:
    studio.project.put("locations", {"id": "home", "name": "Hearth"})
    outside(root, "places.yml", "The Castle", "The Fortress")

    found = studio.refresh()

    assert found.collisions == ()
    assert held(studio.project, "locations", "home")["name"] == "Hearth"  # mine, kept
    assert held(studio.project, "locations", "castle")["name"] == "The Fortress"
    studio.save()
    on_disk = Project.open(root)
    assert held(on_disk, "locations", "home")["name"] == "Hearth"
    assert held(on_disk, "locations", "castle")["name"] == "The Fortress"
    # The outside edit is still waiting for review; the author's own is not.
    assert refs(studio.project) == {"locations/castle": "changed"}


def collide(root: Path, studio: Studio):  # type: ignore[no-untyped-def]
    studio.project.put("locations", {"id": "castle", "name": "My Castle"})
    outside(root, "places.yml", "The Castle", "Their Castle")
    return studio.refresh()


def test_both_changing_one_object_is_a_collision(root: Path, studio: Studio) -> None:
    found = collide(root, studio)
    (one,) = found.collisions
    assert one.ref == "locations/castle"
    assert one.mine["name"] == "My Castle"
    assert one.theirs["name"] == "Their Castle"
    # Nothing is lost while the question is open, and nothing is saved over.
    assert held(studio.project, "locations", "castle")["name"] == "My Castle"
    with pytest.raises(ContentError, match="locations/castle"):
        studio.save()
    assert "Their Castle" in (root / "places.yml").read_text()


def test_keep_mine(root: Path, studio: Studio) -> None:
    collide(root, studio)
    review.resolve(studio.project, "locations/castle", keep="mine")
    assert studio.project.collisions == []
    studio.save()
    assert held(Project.open(root), "locations", "castle")["name"] == "My Castle"
    assert review.pending(studio.project) == []  # the author's own


def test_keep_theirs(root: Path, studio: Studio) -> None:
    collide(root, studio)
    review.resolve(studio.project, "locations/castle", keep="theirs")
    studio.save()
    assert held(Project.open(root), "locations", "castle")["name"] == "Their Castle"
    # Theirs is an outside change, so it is still to be reviewed.
    assert refs(studio.project) == {"locations/castle": "changed"}


def test_resolving_nothing_is_an_error(studio: Studio) -> None:
    with pytest.raises(ContentError):
        studio.resolve("locations/castle", "mine")


def test_saving_over_a_file_changed_underneath_is_refused(
    root: Path, studio: Studio
) -> None:
    studio.project.put("locations", {"id": "home", "name": "Hearth"})
    outside(root, "places.yml", "The Castle", "The Fortress")
    with pytest.raises(ContentError, match="changed on disk"):
        studio.save()


def test_a_file_that_stops_parsing_keeps_what_we_hold(
    root: Path, studio: Studio
) -> None:
    (root / "places.yml").write_text("locations: [unclosed\n")
    found = studio.refresh()
    assert found.files == ("places.yml",)
    assert studio.project.get("locations", "home") is not None
    assert studio.project.unreadable
    (root / "places.yml").write_text(PLACES.replace("The Castle", "The Keep"))
    studio.refresh()
    assert not studio.project.unreadable
    assert held(studio.project, "locations", "castle")["name"] == "The Keep"


def test_story_edits_from_outside_are_picked_up(root: Path, studio: Studio) -> None:
    (root / ".mace").mkdir(exist_ok=True)
    (root / ".mace/story.yml").write_text(
        "story:\n  formatVersion: 1\n  pitch: A river and a ferryman.\n"
    )
    studio.refresh()
    assert studio.project.story.pitch == "A river and a ferryman."


def test_restoring_a_backup_over_the_open_pack_goes_through_refresh(
    root: Path, studio: Studio, tmp_path: Path
) -> None:
    backup = backup_project(studio.project, tmp_path / "bk")
    outside(root, "places.yml", "The Castle", "The Fortress")
    studio.refresh()
    review.accept_all(studio.project)
    studio.project.put("entities", {"id": "gold", "kind": "item", "name": "My Gold"})

    found = restore_open_project(studio, backup)

    assert "places.yml" in found.files
    assert held(studio.project, "locations", "castle")["name"] == "The Castle"
    assert found.collisions == ()
    # Unsaved work on an object the backup did not change survives the restore.
    assert held(studio.project, "entities", "gold")["name"] == "My Gold"
    assert review.pending(studio.project) == []  # the backup carried its baseline


def test_restore_with_unsaved_edit_to_a_changed_object_asks(
    root: Path, studio: Studio, tmp_path: Path
) -> None:
    outside(root, "places.yml", "The Castle", "The Fortress")
    studio.refresh()
    studio.save()
    backup = backup_project(studio.project, tmp_path / "bk")
    outside(root, "places.yml", "The Fortress", "The Keep")
    studio.refresh()
    studio.project.put("locations", {"id": "castle", "name": "Mine"})

    found = restore_open_project(studio, backup)

    assert [one.ref for one in found.collisions] == ["locations/castle"]
    assert held(studio.project, "locations", "castle")["name"] == "Mine"


def test_restoring_someone_elses_backup_is_refused(
    studio: Studio, tmp_path: Path
) -> None:
    (tmp_path / "x").mkdir()
    other = Studio.open(make(tmp_path / "x"))
    other.project.manifest = other.project.manifest.model_copy(update={"id": "other"})
    (other.project.root / "pack.yml").write_text(PACK.replace("id: tiny", "id: other"))
    backup = backup_project(other.project, tmp_path / "bk")
    with pytest.raises(ContentError, match="not `tiny`"):
        restore_open_project(studio, backup)


# ── Import ───────────────────────────────────────────────────────────────

BUNDLE = """\
changes:
  title: First act, the river crossing
  summary: Builds the ferryman and the chapel.
  objects:
    entities:
      - id: ferryman
        why: Stub "the old ferryman"; gatekeeper of beat 1.
        value: {kind: actor, name: Old Tam}
    locations:
      - id: drowned-chapel
        why: Where beat 3's locket is found.
        value: {name: The Drowned Chapel}
      - id: castle
        why: Now hints at the chapel.
        value: {name: The Castle, description: Beyond the drowned chapel.}
story:
  pitch: A ferryman and a locket.
  beats:
    - id: find-locket
      title: Find the locket
      realizedBy: [locations/drowned-chapel]
  stubs:
    - id: ferryman
      kind: character
      name: the old ferryman
      becomes: entities/ferryman
"""


def test_importing_a_bundle(root: Path, studio: Studio) -> None:
    result = review.import_bundle(studio.project, BUNDLE)

    assert result.title == "First act, the river crossing"
    assert result.added == ("entities/ferryman", "locations/drowned-chapel")
    assert result.replaced == ("locations/castle",)
    assert "new beat `find-locket`" in result.story

    reread = Project.open(root)
    assert held(reread, "entities", "ferryman")["name"] == "Old Tam"
    # New objects join the file where that collection already lives.
    assert "drowned-chapel" in (root / "places.yml").read_text()
    assert "ferryman" in (root / "people.yml").read_text()
    assert reread.story.pitch == "A ferryman and a locket."
    beat, stub = reread.story.beat("find-locket"), reread.story.stub("ferryman")
    assert beat is not None and stub is not None
    assert beat.realized_by == ("locations/drowned-chapel",)
    assert stub.becomes == "entities/ferryman"

    log = read_log((root / CHANGES_PATH).read_text())[0]
    (one,) = log.sets
    assert one.title == "First act, the river crossing"
    assert {o.ref for o in one.objects} == {
        "entities/ferryman",
        "locations/drowned-chapel",
        "locations/castle",
    }


def test_imported_objects_are_pending_with_their_why_and_beat(
    studio: Studio,
) -> None:
    review.import_bundle(studio.project, BUNDLE)
    found = {one.ref: one for one in review.pending(studio.project)}
    assert {key: one.kind for key, one in found.items()} == {
        "entities/ferryman": "added",
        "locations/drowned-chapel": "added",
        "locations/castle": "changed",
    }
    chapel = found["locations/drowned-chapel"]
    assert chapel.why == "Where beat 3's locket is found."
    assert chapel.beats == ("find-locket",)
    assert found["locations/castle"].why == "Now hints at the chapel."
    # The stub made the ferryman real; the beat's text does not name it, so it
    # is not tied to a beat, and sorts after the ones that are.
    assert found["entities/ferryman"].beats == ()
    assert [one.ref for one in review.pending(studio.project)][0] == (
        "locations/drowned-chapel"
    )


def test_a_later_change_set_wins_the_why(studio: Studio) -> None:
    review.import_bundle(studio.project, BUNDLE)
    review.import_bundle(
        studio.project,
        "changes:\n  title: Again\n  objects:\n    locations:\n"
        "      - {id: castle, why: Reworded., value: {name: The Keep}}\n",
    )
    found = {one.ref: one for one in review.pending(studio.project)}
    assert found["locations/castle"].why == "Reworded."


def test_importing_reports_problems_without_refusing(studio: Studio) -> None:
    result = review.import_bundle(
        studio.project,
        "changes:\n  title: Wrong\n  objects:\n    locations:\n"
        "      - id: nowhere\n        why: A road to nothing.\n"
        "        value: {name: Nowhere, exits: [{to: missing-place}]}\n",
    )
    assert result.added == ("locations/nowhere",)
    assert result.problems
    assert studio.project.get("locations", "nowhere") is not None


@pytest.mark.parametrize(
    "text",
    [
        "this: [is not",
        "- just\n- a list\n",
        "changes: {summary: no title}\n",
        "changes:\n  title: T\n  objects:\n    dragons:\n"
        "      - {id: a, why: w, value: {}}\n",
        "changes:\n  title: T\n  objects:\n    locations:\n"
        "      - {id: Not Kebab, why: w, value: {}}\n",
        "changes:\n  title: T\n  objects:\n    locations:\n"
        "      - {id: a, why: w, value: {}}\n      - {id: a, why: w, value: {}}\n",
        "changes:\n  title: T\n  objects:\n    locations:\n"
        "      - {id: a, why: w, value: {id: b}}\n",
    ],
)
def test_a_malformed_bundle_writes_nothing(
    root: Path, studio: Studio, text: str
) -> None:
    before = {p.name: p.read_text() for p in root.glob("*.yml")}
    with pytest.raises(ContentError):
        review.import_bundle(studio.project, text)
    assert {p.name: p.read_text() for p in root.glob("*.yml")} == before
    assert not (root / CHANGES_PATH).exists()
    assert not studio.project.dirty


def test_a_bad_object_late_in_a_bundle_writes_nothing_before_it(
    root: Path, studio: Studio
) -> None:
    text = (
        "changes:\n  title: T\n  objects:\n    locations:\n"
        "      - {id: good, why: w, value: {name: Good}}\n"
        "      - {id: Bad Id, why: w, value: {}}\n"
    )
    with pytest.raises(ContentError):
        review.import_bundle(studio.project, text)
    assert studio.project.get("locations", "good") is None
    assert "good" not in (root / "places.yml").read_text()


def test_import_does_not_approve_the_authors_other_unsaved_work_wrongly(
    studio: Studio,
) -> None:
    studio.project.put("locations", {"id": "home", "name": "Hearth"})
    review.import_bundle(studio.project, BUNDLE)
    pending = refs(studio.project)
    assert "locations/home" not in pending  # the author's own, saved with it
    assert "locations/drowned-chapel" in pending


# ── The task list ────────────────────────────────────────────────────────


def test_the_task_list_counts_what_is_waiting(root: Path, studio: Studio) -> None:
    assert task_list(studio.project).to_review == 0
    review.import_bundle(studio.project, BUNDLE)
    assert task_list(studio.project).to_review == 3
    review.accept_all(studio.project)
    assert task_list(studio.project).to_review == 0
