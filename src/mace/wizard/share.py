"""Handing a pack to somebody, and taking one from them.

A pack is a directory of YAML and nothing else, so sharing one is a zip. What
makes this a module rather than two lines of `shutil` is the two rules on
either side of the exchange.

**Errors block an export.** Saving is never blocked — an author has to be able
to stop mid-thought — but handing somebody a pack that will not load is a
different thing, and this is the one place the wizard is allowed to say no.
Warnings and notes do not block: a road with no encounters is an opinion, not
a fault.

**An imported pack is untrusted.** Content packs are community input, which
docs/02 says to treat as such, and a zip is the classic way to be handed a
path that escapes where you meant to put it. So every entry is checked against
the destination before anything is written, and an archive that is not a pack
is refused before it can leave a directory of loose files behind.

Importing does not merge, remix, or rename. It puts somebody else's pack
beside yours, and then `requires` is how you build on it — which is the
mechanism packs already have and the reason `fantasy.core` exists.

One thing an archive never carries: `.mace/`. That directory is the author's
own — where their playtest setup and their notes-to-self live — and it is not
part of the pack. The loader already ignores it and so does the wizard; an
export that shipped it would be handing somebody a copy of the reminders you
left yourself at midnight.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO, TYPE_CHECKING, Any

import yaml

from mace.content import ContentError
from mace.content.discovery import MANIFEST_NAME, content_files
from mace.content.validation import Severity
from mace.model import Pack
from mace.wizard.project import NOTES_PATH, Project, Reloaded

if TYPE_CHECKING:  # pragma: no cover
    from mace.wizard.studio import Studio

__all__ = [
    "GAMES_INDEX",
    "MANIFEST_NAME",
    "MAX_ARCHIVE_BYTES",
    "MAX_ARCHIVE_ENTRIES",
    "Published",
    "backup_project",
    "export_pack",
    "extract_archive",
    "import_pack",
    "merge_games_index",
    "publish_to_directory",
    "published_pack",
    "read_manifest",
    "restore_open_project",
    "restore_project",
    "unused_id",
]

#: The most a project zip may unpack to. A game is kilobytes of YAML; this is
#: generous for one with a lot of prose and tight enough that a zip bomb is
#: refused rather than filling a tab's storage.
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024

#: The most entries a project zip may hold, for the same reason.
MAX_ARCHIVE_ENTRIES = 5000


def export_pack(project: Project, into: Path | None = None) -> Path:
    """Write a pack out as one file somebody else can open.

    Unsaved changes are saved first, because an export that silently left an
    author's last twenty minutes on the floor would be worse than no export.

    Parameters
    ----------
    project : Project
        The pack to write out.
    into : Path or None
        The directory to write into. None writes beside the pack.

    Returns
    -------
    Path
        The archive.

    Raises
    ------
    ContentError
        If the pack has errors, naming them. Warnings and notes do not block.
    """
    project.save()
    report = project.report()
    errors = [one for one in report.problems if one.severity is Severity.ERROR]
    if errors:
        listed = "; ".join(str(one) for one in errors[:3])
        more = f" (and {len(errors) - 3} more)" if len(errors) > 3 else ""
        raise ContentError(
            f"this pack will not load, so it cannot be handed to anybody: "
            f"{listed}{more}",
            pack=project.manifest.id,
        )

    where = (into or project.root.parent).resolve()
    where.mkdir(parents=True, exist_ok=True)
    archive = where / f"{project.manifest.id}-{project.manifest.version}.zip"

    root = project.root.resolve()
    private = root / NOTES_PATH.parent
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as writing:
        writing.write(root / MANIFEST_NAME, MANIFEST_NAME)
        for path in content_files(root):
            if path.resolve().is_relative_to(private):
                continue
            if path.resolve().relative_to(root).parts[0] == ".claude":
                continue  # Claude Code's kit is authoring, not the pack
            writing.write(path, str(path.resolve().relative_to(root)))
    return archive


def read_manifest(archive: Path) -> Pack:
    """What pack an archive holds, without unpacking it anywhere.

    Parameters
    ----------
    archive : Path
        The zip.

    Returns
    -------
    Pack
        Its manifest.

    Raises
    ------
    ContentError
        If it is not a readable pack archive.
    """
    try:
        with zipfile.ZipFile(archive) as opened:
            body = yaml.safe_load(opened.read(MANIFEST_NAME))
    except (OSError, KeyError, zipfile.BadZipFile, yaml.YAMLError) as error:
        raise ContentError(
            f"{archive} is not a MACE pack: {error}", path=archive
        ) from error

    try:
        return Pack.model_validate(body)
    except ValueError as error:
        raise ContentError(
            f"{archive} has a `pack.yml` that will not load: {error}", path=archive
        ) from error


def import_pack(archive: Path, into: Path, *, overwrite: bool = False) -> Path:
    """Unpack somebody else's pack beside yours.

    Parameters
    ----------
    archive : Path
        The zip.
    into : Path
        The directory packs live in. The pack lands in `into/<pack-id>`.
    overwrite : bool
        Whether to replace a pack of that id that is already there. False
        refuses, because quietly overwriting somebody's work is not a thing a
        tool should do on a keystroke. True replaces it outright rather than
        unpacking over the top: a file the new version dropped would otherwise
        stay on disk and go on being loaded, which is a pack that is neither
        the old one nor the new one.

    Returns
    -------
    Path
        The pack directory.

    Raises
    ------
    ContentError
        If it is not a pack, if one of that id is already there, or if the
        archive tries to write outside where it was told to.
    """
    manifest = read_manifest(archive)
    root = (into / manifest.id).resolve()
    if root.exists() and not overwrite:
        raise ContentError(
            f"`{manifest.id}` is already at {root} — move it, or import over it "
            "on purpose",
            pack=manifest.id,
            path=root,
        )

    with zipfile.ZipFile(archive) as opened:
        for name in opened.namelist():
            _inside(root, name, str(archive), archive)
        if root.exists():
            shutil.rmtree(root)
        root.mkdir(parents=True)
        opened.extractall(root)
    return root


def _inside(root: Path, name: str, label: str, archive: Path | None) -> None:
    """Refuse an archive entry that would land outside where it was told to.

    The classic zip attack, and worth spelling out rather than trusting a
    library to have handled: a content pack is untrusted community input
    (docs/02, boundary 5), and `../../.ssh/authorized_keys` is a perfectly
    legal name inside a zip file.

    Parameters
    ----------
    root : Path
        Where the pack is going.
    name : str
        The entry's name.
    label : str
        What to call the zip in the error.
    archive : Path or None
        The zip, for the error, when it is a file.

    Raises
    ------
    ContentError
        If the entry escapes.
    """
    landing = (root / name).resolve()
    if landing == root or root in landing.parents:
        return
    raise ContentError(
        f"{label} holds `{name}`, which would be written outside the pack "
        "directory. Refusing it.",
        path=archive,
    )


def backup_project(project: Project, into: Path | None = None) -> Path:
    """Write the whole project out as one file, `.mace/` and all.

    Unlike `export_pack` this is the author's own copy, not something handed to
    anybody: it carries their notes, pitch and review baseline, and nothing
    blocks it. A project with errors is exactly the one that most wants a
    backup. Unsaved changes are saved first, for the same reason an export does.

    Parameters
    ----------
    project : Project
        The project to back up.
    into : Path or None
        The directory to write into. None writes beside the project.

    Returns
    -------
    Path
        The archive, named `<id>-backup.zip`.

    Raises
    ------
    ContentError
        If the changes could not be saved first.
    """
    try:
        project.save()
    except OSError as error:
        raise ContentError(f"could not save before backing up: {error}") from error

    where = (into or project.root.parent).resolve()
    where.mkdir(parents=True, exist_ok=True)
    archive = where / f"{project.manifest.id}-backup.zip"

    root = project.root.resolve()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as writing:
        for path in sorted(root.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                writing.write(path, path.relative_to(root).as_posix())
    return archive


def unused_id(into: Path, wanted: str) -> str:
    """A pack id that is not taken in a projects directory.

    Parameters
    ----------
    into : Path
        The directory projects live in.
    wanted : str
        The id the pack came with.

    Returns
    -------
    str
        `wanted` if it is free, otherwise `wanted-2`, `wanted-3`, and so on.
    """
    if not (into / wanted).exists():
        return wanted
    count = 2
    while (into / f"{wanted}-{count}").exists():
        count += 1
    return f"{wanted}-{count}"


def restore_project(
    archive: Path,
    into: Path,
    *,
    overwrite: bool = False,
    keep_both: bool = False,
) -> Path:
    """Unpack a project backup into a projects directory, `.mace/` included.

    The archive is untrusted: every entry is checked before anything is
    written, absolute paths and `..` are refused, and the total size and entry
    count are capped. It is unpacked beside its destination and moved into
    place, so an archive that fails halfway leaves nothing behind.

    Parameters
    ----------
    archive : Path
        The zip.
    into : Path
        The directory projects live in.
    overwrite : bool
        Replace a project of the same id already there, outright.
    keep_both : bool
        Unpack beside it under a free id (`<id>-2`), rewriting the manifest's
        `id` so the two do not collide. The copy's own references to itself
        (`<id>:thing`, in its content and its `.mace/` files) are rewritten to
        the new id; nothing else is touched. Wins over `overwrite`.

    Returns
    -------
    Path
        The project directory.

    Raises
    ------
    ContentError
        If it is not a pack, if one of that id is already there and neither
        flag was given, if an entry escapes, or if it is too large.
    """
    manifest = read_manifest(archive)
    into = into.resolve()
    into.mkdir(parents=True, exist_ok=True)

    target_id = manifest.id
    if keep_both:
        target_id = unused_id(into, manifest.id)
    destination = into / target_id
    if destination.exists() and not overwrite:
        raise ContentError(
            f"`{manifest.id}` is already here — replace it, or keep both",
            pack=manifest.id,
            path=destination,
        )

    staging = into / f".restoring-{target_id}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir()
    try:
        extract_archive(archive, staging)
        if target_id != manifest.id:
            _rename(staging / MANIFEST_NAME, manifest.id, target_id)
            _retarget(staging, manifest.id, target_id)
        if destination.exists():
            shutil.rmtree(destination)
        staging.rename(destination)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return destination


def restore_open_project(studio: Studio, archive: Path) -> Reloaded:
    """Restore a backup over the pack the studio has open, through its reload.

    The backup replaces the project on disk (its `.mace/` too, so its review
    baseline comes back with it) and the studio then *refreshes* rather than
    reopening, so an object with unsaved edits that the backup also changed is
    a collision to ask about instead of something silently thrown away.

    Parameters
    ----------
    studio : Studio
        The open pack.
    archive : Path
        The backup zip. It must be this pack's.

    Returns
    -------
    Reloaded
        What changed, and any collisions.

    Raises
    ------
    ContentError
        If the archive is not a backup of the open pack, or cannot be unpacked.
    """
    root = studio.project.root
    manifest = read_manifest(archive)
    if manifest.id != studio.project.manifest.id:
        raise ContentError(
            f"that backup is of `{manifest.id}`, not `{studio.project.manifest.id}`"
        )
    restore_project(archive, root.parent, overwrite=True)
    return studio.refresh()


def extract_archive(
    archive: Path | IO[bytes],
    root: Path,
    *,
    max_bytes: int | None = None,
    max_entries: int | None = None,
) -> None:
    """Unpack an archive into an empty directory, defensively.

    Parameters
    ----------
    archive : Path or file object
        The zip.
    root : Path
        Where it goes.
    max_bytes : int or None
        The most it may unpack to (default `MAX_ARCHIVE_BYTES`). Counted as bytes
        are written, not trusted from the header.
    max_entries : int or None
        The most entries it may hold (default `MAX_ARCHIVE_ENTRIES`).

    Raises
    ------
    ContentError
        If an entry escapes `root`, is absolute, or the archive is too big, or
        is not a zip at all.
    """
    root = root.resolve()
    written = 0
    max_bytes = MAX_ARCHIVE_BYTES if max_bytes is None else max_bytes
    max_entries = MAX_ARCHIVE_ENTRIES if max_entries is None else max_entries
    label = str(archive) if isinstance(archive, Path) else "this archive"
    where = archive if isinstance(archive, Path) else None
    try:
        opened = zipfile.ZipFile(archive)
    except zipfile.BadZipFile as error:
        raise ContentError(f"this is not a zip file: {error}") from error
    with opened:
        entries = opened.infolist()
        if len(entries) > max_entries:
            raise ContentError(f"{label} holds too many files to be a project")
        for entry in entries:
            name = entry.filename
            if name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name):
                raise ContentError(
                    f"{label} holds `{name}`, an absolute path. Refusing it.",
                    path=where,
                )
            if ".." in name.replace("\\", "/").split("/"):
                raise ContentError(
                    f"{label} holds `{name}`, which would be written outside "
                    "the project directory. Refusing it.",
                    path=where,
                )
            _inside(root, name, label, where)
        for entry in entries:
            landing = root / entry.filename
            if entry.is_dir():
                landing.mkdir(parents=True, exist_ok=True)
                continue
            landing.parent.mkdir(parents=True, exist_ok=True)
            with opened.open(entry) as source, landing.open("wb") as sink:
                while chunk := source.read(64 * 1024):
                    written += len(chunk)
                    if written > max_bytes:
                        raise ContentError(
                            f"{label} unpacks to too much to be a project"
                        )
                    sink.write(chunk)


def _rename(manifest: Path, old: str, new: str) -> None:
    """Change a manifest's `id` line in place, leaving its comments alone.

    Parameters
    ----------
    manifest : Path
        The `pack.yml`.
    old, new : str
        The id it has and the id it should have.

    Raises
    ------
    ContentError
        If no top-level `id:` line says `old`.
    """
    text = manifest.read_text(encoding="utf-8")
    pattern = re.compile(
        r"^id:\s*[\"']?" + re.escape(old) + r"[\"']?\s*$", re.MULTILINE
    )
    changed, count = pattern.subn(f"id: {new}", text, count=1)
    if count == 0:
        raise ContentError(f"cannot find the `id: {old}` line to rename")
    manifest.write_text(changed, encoding="utf-8")


def _retarget(root: Path, old: str, new: str) -> None:
    """Point a copied pack's references to itself at its new id.

    The rewrite is textual, so comments and layout survive. It only touches a
    namespaced id (`old:thing`) that is not part of a longer word, which leaves
    a key like `pack-old: x` and a reference into another pack alone. Only YAML
    files are read; the pack's own copy is all that is changed.

    Parameters
    ----------
    root : Path
        The unpacked copy.
    old, new : str
        The id the references have and the id they should have.
    """
    pattern = re.compile(r"(?<![\w.:-])" + re.escape(old) + r":(?=[A-Za-z0-9])")
    for path in sorted(root.rglob("*")):
        if path.suffix not in (".yml", ".yaml") or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        changed = pattern.sub(f"{new}:", text)
        if changed != text:
            path.write_text(changed, encoding="utf-8")


# ── Publishing ───────────────────────────────────────────────────────────────

#: The index a `mace-games` repository carries at its root. See
#: docs/11-library-and-community.md ("Published games").
GAMES_INDEX = "games.json"


@dataclass(frozen=True)
class Published:
    """A game laid out for a public games repository.

    One implementation of the layout, used by the browser (through
    `POST /published`) and by `mace publish`, so the two cannot drift.

    Attributes
    ----------
    id : str
        The game's id; its files go under `<id>/`.
    entry : dict
        Its entry in `games.json`: `id`, `name`, `version`, `description`,
        `license`, `requires` and `files` (the sorted paths under `<id>/`).
    files : list of (str, bytes)
        What Share would carry, sorted by path. Never `.mace/`.
    index : str
        The whole `games.json` text, this entry merged into the one it was
        given.
    """

    id: str
    entry: dict[str, Any]
    files: list[tuple[str, bytes]]
    index: str


def published_pack(project: Project, existing_index: str | None = None) -> Published:
    """Lay a pack out for publishing: Share's files, plus its `games.json`.

    Follows `export_pack`'s rules exactly, because it is that function's zip
    read back: errors block it and `.mace/` never goes.

    Parameters
    ----------
    project : Project
        The pack.
    existing_index : str or None
        The `games.json` already in the games repository, or None if there is
        not one yet.

    Returns
    -------
    Published
        The layout.

    Raises
    ------
    ContentError
        If the pack has errors, or `existing_index` is not something this
        module wrote (so it is never overwritten).
    """
    files: list[tuple[str, bytes]] = []
    with tempfile.TemporaryDirectory() as scratch:
        archive = export_pack(project, Path(scratch))
        with zipfile.ZipFile(archive) as reading:
            for info in sorted(reading.infolist(), key=lambda one: one.filename):
                if not info.is_dir():
                    files.append((info.filename, reading.read(info)))
    manifest = project.manifest
    entry: dict[str, Any] = {
        "id": manifest.id,
        "name": manifest.name,
        "version": str(manifest.version),
        "description": manifest.description,
        "license": manifest.license,
        "requires": [
            {"id": need.id, "version": str(need.version)} for need in manifest.requires
        ],
        "files": [path for path, _ in files],
    }
    return Published(
        manifest.id, entry, files, merge_games_index(existing_index, entry)
    )


def merge_games_index(existing: str | None, entry: dict[str, Any]) -> str:
    """Put one game's entry into a `games.json`, replacing any of the same id.

    Parameters
    ----------
    existing : str or None
        The current text, or None for a new index.
    entry : dict
        The game's entry; its `id` says which one it replaces.

    Returns
    -------
    str
        The new text: games sorted by id, two-space indent, trailing newline.

    Raises
    ------
    ContentError
        If `existing` is not an index of this shape. It is left alone rather
        than guessed at.
    """
    games: list[dict[str, Any]] = []
    if existing is not None:
        try:
            parsed = json.loads(existing)
            listed = parsed["games"]
            if not isinstance(listed, list) or not all(
                isinstance(one, dict) and isinstance(one.get("id"), str)
                for one in listed
            ):
                raise ValueError("no games list")
        except (ValueError, KeyError, TypeError) as error:
            raise ContentError(
                f"{GAMES_INDEX} in your published games is not something MACE "
                "wrote, so it was left alone."
            ) from error
        games = listed
    kept = [one for one in games if one["id"] != entry["id"]]
    ordered = sorted([*kept, entry], key=lambda one: str(one["id"]))
    return json.dumps({"games": ordered}, indent=2, ensure_ascii=False) + "\n"


def publish_to_directory(project: Project, directory: Path) -> Published:
    """Write a pack's published layout into a local clone of a games repo.

    `<directory>/<id>/` is made to hold exactly Share's files (files that are
    no longer part of the game are removed) and `<directory>/games.json` is
    updated. Nothing is written if the pack has errors or the existing
    `games.json` is not one MACE wrote.

    Parameters
    ----------
    project : Project
        The pack.
    directory : Path
        The clone's root.

    Returns
    -------
    Published
        What was written.

    Raises
    ------
    ContentError
        As `published_pack`, or if `directory` does not exist.
    """
    if not directory.is_dir():
        raise ContentError(f"{directory} is not a directory")
    index_path = directory / GAMES_INDEX
    existing = index_path.read_text(encoding="utf-8") if index_path.exists() else None
    made = published_pack(project, existing)
    game = directory / made.id
    if game.exists():
        shutil.rmtree(game)
    for path, data in made.files:
        landing = game / path
        landing.parent.mkdir(parents=True, exist_ok=True)
        landing.write_bytes(data)
    index_path.write_text(made.index, encoding="utf-8")
    return made
