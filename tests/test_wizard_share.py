"""Handing a pack to somebody, and taking one from them.

Two rules sit on either side of the exchange and neither is about zip files.
On the way out, a pack that will not load cannot be handed to anybody — the
one place the wizard says no, when saving never does. On the way in, the
archive is untrusted community input, so an entry that would land outside the
pack directory is refused before anything is written.

The third property is quieter and would be missed only once, by the author who
discovered their notes-to-self in somebody else's copy of their game.
"""

import shutil
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from conftest import write_pack
from mace.content import ContentError, load_library
from mace.content.validation import Severity
from mace.wizard.notes import Note
from mace.wizard.project import NOTES_PATH, Project
from mace.wizard.share import (
    backup_project,
    export_pack,
    import_pack,
    read_manifest,
    restore_project,
)

PACK: dict[str, Any] = {
    "locations.yml": {
        "locations": [
            {"id": "home", "name": "Home", "exits": [{"to": "castle"}]},
            {"id": "castle", "name": "The Castle", "exits": [{"to": "home"}]},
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
            }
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
def project(tmp_path: Path) -> Project:
    """A small, valid game pack, open in the wizard.

    Parameters
    ----------
    tmp_path : Path
        Pytest's directory.

    Returns
    -------
    Project
        The pack being authored.
    """
    root = write_pack(tmp_path / "packs", "tiny", kind="game", files=PACK)
    return Project.open(root, root.parent)


def names(archive: Path) -> set[str]:
    """What is in an archive.

    Parameters
    ----------
    archive : Path
        The zip.

    Returns
    -------
    set of str
        Entry names.
    """
    with zipfile.ZipFile(archive) as opened:
        return set(opened.namelist())


def test_an_export_is_the_pack_and_only_the_pack(project: Project) -> None:
    written = export_pack(project)
    assert written.name == "tiny-0.1.0.zip"
    assert names(written) == {"pack.yml", "locations.yml", "people.yml", "game.yml"}


def test_an_export_leaves_the_author_their_notes(project: Project) -> None:
    """`.mace/` is the author's, not the pack's.

    A playtest setup and a list of reminders left at midnight are not content,
    and somebody who is handed the game should not be handed those too.
    """
    project.remember(project.notes.model_copy(update={"notes": [Note(text="fix me")]}))
    written = export_pack(project)

    assert (project.root / NOTES_PATH).is_file()
    assert not any(name.startswith(".mace") for name in names(written))


def test_unsaved_work_goes_into_the_export(project: Project) -> None:
    """An export that left the last twenty minutes on the floor is worse than none."""
    project.put("locations", {"id": "tower", "name": "The Tower"})
    with zipfile.ZipFile(export_pack(project)) as opened:
        written = yaml.safe_load(opened.read("locations.yml"))
    assert "tower" in {one["id"] for one in written["locations"]}


def test_errors_block_an_export(project: Project) -> None:
    """The one place the wizard says no. Saving still does not."""
    project.put(
        "locations", {"id": "cellar", "name": "Cellar", "exits": [{"to": "sea"}]}
    )

    with pytest.raises(ContentError) as refused:
        export_pack(project)
    assert "cannot be handed to anybody" in str(refused.value)
    assert "sea" in str(refused.value)
    # Saving is never blocked, and the export saved before it looked.
    assert (project.root / "locations.yml").read_text().count("cellar") == 1


def test_advice_does_not_block_an_export(project: Project) -> None:
    """A shed nobody can leave is an opinion, not a fault."""
    project.put("locations", {"id": "shed", "name": "A Shed"})
    problems = project.report().problems

    assert problems and not any(one.severity is Severity.ERROR for one in problems)
    assert export_pack(project).is_file()


def test_a_pack_survives_the_round_trip(project: Project, tmp_path: Path) -> None:
    """The point of the whole exercise: somebody else can load what you sent."""
    archive = export_pack(project, tmp_path / "out")
    landed = import_pack(archive, tmp_path / "theirs")

    assert landed == (tmp_path / "theirs" / "tiny").resolve()
    library = load_library(tmp_path / "theirs")
    assert library.pack("tiny").manifest.name == "tiny"
    assert set(library.pack("tiny").locations) == {"home", "castle"}


def test_reading_a_manifest_unpacks_nothing(project: Project, tmp_path: Path) -> None:
    archive = export_pack(project, tmp_path / "out")
    manifest = read_manifest(archive)

    assert (manifest.id, manifest.version) == ("tiny", "0.1.0")
    assert list((tmp_path / "out").iterdir()) == [archive]


def test_a_zip_that_is_not_a_pack_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "holiday.zip"
    with zipfile.ZipFile(archive, "w") as writing:
        writing.writestr("photos.txt", "not a pack")

    with pytest.raises(ContentError, match="is not a MACE pack"):
        import_pack(archive, tmp_path / "packs")
    assert not (tmp_path / "packs").exists()


def test_a_file_that_is_not_a_zip_is_refused(tmp_path: Path) -> None:
    archive = tmp_path / "notes.zip"
    archive.write_text("dear diary")

    with pytest.raises(ContentError, match="is not a MACE pack"):
        import_pack(archive, tmp_path / "packs")


def test_an_entry_that_escapes_is_refused(tmp_path: Path) -> None:
    """The classic zip attack. A pack is untrusted input, so this is checked."""
    archive = tmp_path / "hostile.zip"
    with zipfile.ZipFile(archive, "w") as writing:
        writing.writestr("pack.yml", yaml.safe_dump(dict(MANIFEST)))
        writing.writestr("../../taken.yml", "locations: []")

    with pytest.raises(ContentError, match="outside the pack directory"):
        import_pack(archive, tmp_path / "packs")
    assert not (tmp_path / "taken.yml").exists()
    assert not (tmp_path / "packs" / "hostile").exists()


def test_importing_over_somebody_else_is_refused_by_default(
    project: Project, tmp_path: Path
) -> None:
    archive = export_pack(project, tmp_path / "out")
    into = tmp_path / "theirs"
    import_pack(archive, into)

    with pytest.raises(ContentError, match="is already at"):
        import_pack(archive, into)


def test_importing_over_a_pack_on_purpose_replaces_it(
    project: Project, tmp_path: Path
) -> None:
    """Replaces, rather than unpacks over the top.

    A file the new version dropped would otherwise stay on disk and go on
    being loaded — a pack that is neither the old one nor the new one.
    """
    archive = export_pack(project, tmp_path / "out")
    into = tmp_path / "theirs"
    landed = import_pack(archive, into)
    (landed / "stowaway.yml").write_text("locations: []")

    import_pack(archive, into, overwrite=True)
    assert not (landed / "stowaway.yml").exists()
    assert (landed / "game.yml").is_file()


MANIFEST = {
    "id": "hostile",
    "name": "hostile",
    "version": "0.1.0",
    "kind": "game",
    "maceVersion": "^0.1",
}


# ── Back up and restore ───────────────────────────────────────────────────


def hostile(path: Path, *entries: str) -> Path:
    """A project zip with a valid manifest and some extra entries.

    Parameters
    ----------
    path : Path
        Where to write it.
    *entries : str
        Extra entry names, each holding the word `pwned`.

    Returns
    -------
    Path
        The zip.
    """
    with zipfile.ZipFile(path, "w") as writing:
        writing.writestr("pack.yml", yaml.safe_dump(MANIFEST))
        for name in entries:
            writing.writestr(name, "pwned")
    return path


def test_a_backup_is_the_whole_project_notes_included(project: Project) -> None:
    project.remember(project.notes.model_copy(update={"notes": [Note(text="fix me")]}))
    written = backup_project(project)

    assert written.name == "tiny-backup.zip"
    assert str(NOTES_PATH) in names(written)
    assert {"pack.yml", "locations.yml", "game.yml"} <= names(written)


def test_errors_do_not_block_a_backup(project: Project) -> None:
    project.put(
        "locations", {"id": "cellar", "name": "Cellar", "exits": [{"to": "sea"}]}
    )
    with pytest.raises(ContentError):
        export_pack(project)
    assert backup_project(project).is_file()


def test_a_backup_restores_as_the_same_project(
    project: Project, tmp_path: Path
) -> None:
    project.remember(project.notes.model_copy(update={"notes": [Note(text="fix me")]}))
    archive = backup_project(project, tmp_path / "out")

    landed = restore_project(archive, tmp_path / "theirs")
    assert (landed / NOTES_PATH).is_file()
    reopened = Project.open(landed, project.root.parent)
    assert [one.text for one in reopened.notes.notes] == ["fix me"]


def test_restoring_over_a_project_asks_first(project: Project, tmp_path: Path) -> None:
    archive = backup_project(project, tmp_path / "out")
    into = tmp_path / "theirs"
    restore_project(archive, into)
    with pytest.raises(ContentError, match="already here"):
        restore_project(archive, into)


def test_restoring_on_purpose_replaces(project: Project, tmp_path: Path) -> None:
    archive = backup_project(project, tmp_path / "out")
    into = tmp_path / "theirs"
    landed = restore_project(archive, into)
    (landed / "stowaway.yml").write_text("locations: []")

    restore_project(archive, into, overwrite=True)
    assert not (landed / "stowaway.yml").exists()


def test_keeping_both_gives_the_copy_a_free_id(
    project: Project, tmp_path: Path
) -> None:
    archive = backup_project(project, tmp_path / "out")
    into = tmp_path / "theirs"
    restore_project(archive, into)

    second = restore_project(archive, into, keep_both=True)
    third = restore_project(archive, into, keep_both=True)
    assert (second.name, third.name) == ("tiny-2", "tiny-3")
    assert yaml.safe_load((second / "pack.yml").read_text())["id"] == "tiny-2"
    assert yaml.safe_load((into / "tiny" / "pack.yml").read_text())["id"] == "tiny"
    assert not [one for one in into.iterdir() if one.name.startswith(".")]


def test_keeping_both_rewrites_the_copys_references_to_itself(
    project: Project, tmp_path: Path
) -> None:
    into = tmp_path / "theirs"
    original = into / "tiny"
    shutil.copytree(project.root, original)
    (original / "refs.yml").write_text(
        "# see tiny:gate\nthings:\n  - id: x\n    to: tiny:gate\n"
        "    far: other:tiny:gate\n    near: [tiny:a, tiny:b]\n"
        "    pack: tiny\n    key-tiny: tiny:\n"
    )
    (original / ".mace").mkdir(exist_ok=True)
    (original / ".mace" / "story.yml").write_text(
        "story:\n  beats:\n    - becomes: tiny:gate\n"
    )
    archive = backup_project(Project.open(original, into), tmp_path / "out")

    copy = restore_project(archive, into, keep_both=True)

    text = (copy / "refs.yml").read_text()
    assert "to: tiny-2:gate" in text
    assert "[tiny-2:a, tiny-2:b]" in text
    assert "# see tiny-2:gate" in text
    assert "far: other:tiny:gate" in text
    assert "pack: tiny\n" in text and "key-tiny: tiny:\n" in text
    assert "tiny-2:gate" in (copy / ".mace" / "story.yml").read_text()
    assert "to: tiny:gate" in (original / "refs.yml").read_text()


@pytest.mark.parametrize(
    "name", ["../escape.yml", "a/../../escape.yml", "/tmp/escape.yml", "C:/escape.yml"]
)
def test_a_zip_slip_restore_is_refused_and_leaves_nothing(
    tmp_path: Path, name: str
) -> None:
    archive = hostile(tmp_path / "evil.zip", name)
    into = tmp_path / "projects"

    with pytest.raises(ContentError):
        restore_project(archive, into)
    assert not (tmp_path / "escape.yml").exists()
    assert list(into.iterdir()) == []


def test_a_restore_that_unpacks_too_much_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = hostile(tmp_path / "big.zip", "prose.yml")
    monkeypatch.setattr("mace.wizard.share.MAX_ARCHIVE_BYTES", 10)
    into = tmp_path / "projects"
    with pytest.raises(ContentError, match="too much"):
        restore_project(archive, into)
    assert list(into.iterdir()) == []


def test_a_restore_with_too_many_files_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive = hostile(tmp_path / "many.zip", "a.yml", "b.yml")
    monkeypatch.setattr("mace.wizard.share.MAX_ARCHIVE_ENTRIES", 2)
    with pytest.raises(ContentError, match="too many"):
        restore_project(archive, tmp_path / "projects")
