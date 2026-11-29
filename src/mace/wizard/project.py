"""The Project: a pack being written, rather than a pack being played.

A `Library` is finished content — immutable, validated, and useless to an
author halfway through a sentence. A `Project` is the other thing: the raw
authored mappings, editable, compiled on demand, and perfectly willing to be
wrong for a while.

Three rules shape it.

**The YAML is canonical.** Objects are held as the mappings an author wrote,
not as validated models, so an object the models would reject is still
something the wizard can hold, show, and let you fix. Compiling is something
that happens *to* the raw content, repeatedly, and never something the raw
content has to survive.

**Every object stays in its file, in its place, with its comments.** The
project holds the *loaded documents*, not detached copies of the objects in
them, and an edit mutates the document. So an author who organised their world
into `locations.yml` and `people.yml` keeps that arrangement, objects keep the
order they were written in, and the paragraph of explanation at the top of the
file is still there afterwards. Rebuilding a file from its objects — the
obvious implementation — is precisely what loses that paragraph, because it
belongs to the document rather than to anything in it.

**Compiling never touches the disk.** `compile()` builds from what is in
memory, so "playtest from anywhere, unsaved changes included" is true rather
than approximately true.

See docs/09-authoring-and-wizard.md and open question 8.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Iterator, Mapping, MutableMapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from mace.content import ContentError, Library, load_pack_manifest
from mace.content.discovery import (
    MANIFEST_NAME,
    TOOLING_DIR,
    content_files,
    find_packs,
)
from mace.content.library import COLLECTION_MODELS
from mace.content.loader import Loaded, compile_pack, load_library
from mace.content.tolerance import collecting
from mace.content.validation import Report, as_problem, validate_library
from mace.content.writing import document, load_document, reconcile, write_document
from mace.model import Pack
from mace.model.jsonschema import UNMODELLED_COLLECTIONS
from mace.wizard import story as storylayer
from mace.wizard.notes import ProjectNotes
from mace.wizard.story import STORY_KEY, STORY_PATH, Story

__all__ = [
    "NOTES_PATH",
    "Collision",
    "DiskChanges",
    "Project",
    "Reloaded",
    "plain",
    "refs_in",
    "ref_of",
]

#: Where the story sidecar lives, as a `Path`, to compare against `dirty`.
STORY_FILE = Path(STORY_PATH)

#: Where the authoring sidecar lives, relative to the pack root.
NOTES_PATH = Path(TOOLING_DIR) / "project.yml"

#: The key the sidecar's body sits under, matching how `game:` works.
NOTES_KEY = "project"

#: A content file's top-level key for the game manifest.
GAME_KEY = "game"

#: The manifest, which is tracked for outside changes like a content file.
PACK_FILE = Path(MANIFEST_NAME)

#: How recently a file must have been written for its timestamp to be
#: distrusted. A filesystem's clock can be coarser than two edits in a row, so
#: a file that changed this close to when we last looked is compared by its
#: content rather than by its size and time.
RACY_NS = 2_000_000_000


def plain(value: Any) -> Any:
    """Turn a round-trip document value into plain dicts, lists and scalars.

    Comparing by this is what lets whitespace and comment-only edits not count
    as changes: a `CommentedMap` and the `dict` of the same keys are equal, but
    a plain value is also safe to hold on to while the document moves on.

    Parameters
    ----------
    value : object
        Anything out of a loaded document.

    Returns
    -------
    object
        The same data with no YAML machinery attached.
    """
    if isinstance(value, Mapping):
        return {str(key): plain(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(one) for one in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    if isinstance(value, str):
        return str(value)
    return value


def ref_of(collection: str, local_id: str) -> str:
    """The reference an object goes by in review and in the change log.

    Parameters
    ----------
    collection : str
        The collection.
    local_id : str
        The object's local id.

    Returns
    -------
    str
        `collection/id`.
    """
    return f"{collection}/{local_id}"


@dataclass(frozen=True, slots=True)
class DiskChanges:
    """Which tracked files differ from what the project last read or wrote.

    Attributes
    ----------
    changed : tuple of Path
        Files whose content is different now.
    added : tuple of Path
        Files that were not there before.
    removed : tuple of Path
        Files that were, and are gone.
    """

    changed: tuple[Path, ...] = ()
    added: tuple[Path, ...] = ()
    removed: tuple[Path, ...] = ()

    @property
    def files(self) -> tuple[Path, ...]:
        """Every file involved, sorted.

        Returns
        -------
        tuple of Path
            Changed, added and removed together.
        """
        return tuple(sorted({*self.changed, *self.added, *self.removed}))

    def __bool__(self) -> bool:
        return bool(self.files)


@dataclass(frozen=True, slots=True)
class Collision:
    """An object the author has unsaved edits to, which also changed on disk.

    The project keeps the author's version in memory until it is resolved, so
    nothing is lost by not answering; but it will not save over the other one
    silently either.

    Attributes
    ----------
    ref : str
        `collection/id`, or `story/story` for the story sketch.
    mine : object
        The author's version, as plain data (None: they deleted it).
    theirs : object
        What is on disk now (None: it was deleted there).
    """

    ref: str
    mine: Any
    theirs: Any

    def record(self) -> dict[str, Any]:
        """The collision as JSON-safe data.

        Returns
        -------
        dict
            `ref`, `mine` and `theirs`.
        """
        return {"ref": self.ref, "mine": self.mine, "theirs": self.theirs}


@dataclass(frozen=True, slots=True)
class Reloaded:
    """What a reload found.

    Attributes
    ----------
    files : tuple of str
        The files that changed, relative to the pack root.
    collisions : tuple of Collision
        Every collision still waiting for an answer.
    """

    files: tuple[str, ...] = ()
    collisions: tuple[Collision, ...] = ()

    def record(self) -> dict[str, Any]:
        """The result as JSON-safe data.

        Returns
        -------
        dict
            `files` and `collisions`.
        """
        return {
            "files": list(self.files),
            "collisions": [one.record() for one in self.collisions],
        }


@dataclass(slots=True)
class Held:
    """One authored object, and the file it belongs in.

    `data` is the object *inside* its document rather than a copy of it, so
    editing it and dumping the document is how a change reaches disk.

    Attributes
    ----------
    data : mapping
        Exactly what the author wrote, `extends` and merge sentinels included.
    home : Path
        The file it is written to, relative to the pack root.
    """

    data: MutableMapping[str, Any]
    home: Path


@dataclass(slots=True)
class Project:
    """A pack open for editing.

    Attributes
    ----------
    root : Path
        The pack directory.
    manifest : Pack
        The pack's `pack.yml`.
    documents : dict
        File, relative to the pack root, to the document read from it —
        comments, key order, and quoting included. This is what gets written
        back; `objects` indexes into it.
    objects : dict
        Collection name to local id to the object held there.
    unmodelled : dict
        Collections no model covers yet, kept exactly as written so a later
        phase can model them without an author losing work in the meantime.
    game : mapping or None
        The `game:` manifest's raw body, read from and written to its document.
    game_home : Path
        Which file the game manifest is written to.
    notes : ProjectNotes
        The authoring sidecar.
    story : Story
        The plan, from `.mace/story.yml`. Empty when there is no such file.
    story_error : str or None
        Why `story.yml` could not be read, when it could not. While this is
        set the file is never written, so a hand-edit that tripped the reader
        is not overwritten by an empty story.
    dependencies : Library
        The packs this one builds on, already loaded.
    unreadable : list of ContentError
        Files that would not parse. They are left exactly as they are — the
        wizard cannot edit what it cannot read — but they are reported on
        every compile, because an author who is never told is an author who
        wonders why their new location does not exist.
    dirty : set of Path
        Files changed since the last save, relative to the pack root.
    authored : set of str
        `collection/id` of every object written through `put`, `drop` or
        `set_game` since the last save: the author's own unsaved edits. Saving
        approves exactly these in the review baseline (docs/decisions/0012),
        and reloading protects exactly these from being overwritten.
    collisions : list of Collision
        Objects with unsaved edits that also changed on disk, awaiting
        `resolve`. Saving is refused while there are any.
    """

    root: Path
    manifest: Pack
    documents: dict[Path, MutableMapping[str, Any]] = field(default_factory=dict)
    objects: dict[str, dict[str, Held]] = field(default_factory=dict)
    unmodelled: dict[str, tuple[Any, ...]] = field(default_factory=dict)
    game_home: Path = Path("game.yml")
    notes: ProjectNotes = field(default_factory=ProjectNotes)
    story: Story = field(default_factory=Story)
    story_error: str | None = None
    dependencies: Library = field(default_factory=lambda: Library(()))
    unreadable: list[ContentError] = field(default_factory=list)
    dirty: set[Path] = field(default_factory=set)
    authored: set[str] = field(default_factory=set)
    collisions: list[Collision] = field(default_factory=list)
    _stat: dict[Path, tuple[int, int, str, bool]] = field(default_factory=dict)
    _synced: dict[str, tuple[Any, Path]] = field(default_factory=dict)

    # ── Opening and creating ──────────────────────────────────────────────

    @classmethod
    def open(cls, root: Path, *search: Path) -> Project:
        """Read a pack off disk, ready to edit.

        Parameters
        ----------
        root : Path
            The pack directory.
        *search : Path
            Where this pack's dependencies live. Loaded best-effort: a
            dependency that will not compile is a problem to report, not a
            reason the author cannot open their own work.

        Returns
        -------
        Project
            The pack, held as raw authored mappings.

        Raises
        ------
        ContentError
            If there is no readable `pack.yml`. Everything else is survivable;
            not knowing which pack this is, is not.
        """
        manifest = load_pack_manifest(root)
        project = cls(
            root=root,
            manifest=manifest,
            dependencies=_dependencies(manifest, root, search),
        )
        project._read()
        return project

    @classmethod
    def create(
        cls,
        root: Path,
        *search: Path,
        pack_id: str,
        name: str,
        kind: str = "game",
        requires: Mapping[str, str] | None = None,
    ) -> Project:
        """Start a new pack on disk.

        Parameters
        ----------
        root : Path
            The directory to create. Must not already be a pack.
        *search : Path
            Where dependencies live.
        pack_id : str
            The pack's namespaced id.
        name : str
            Its human-readable title.
        kind : str
            `game` or `library`.
        requires : mapping or None
            Pack id to version range.

        Returns
        -------
        Project
            The new, empty project, already written to disk.

        Raises
        ------
        ContentError
            If the directory is already a pack.
        """
        if (root / MANIFEST_NAME).exists():
            raise ContentError(f"{root} is already a pack", path=root)
        manifest = Pack.model_validate(
            {
                "id": pack_id,
                "name": name,
                "version": "0.1.0",
                "kind": kind,
                "maceVersion": "^0.1",
                "requires": [
                    {"id": needed, "version": version}
                    for needed, version in sorted((requires or {}).items())
                ],
            }
        )
        root.mkdir(parents=True, exist_ok=True)
        write_document(root / MANIFEST_NAME, manifest.authored())
        project = cls(
            root=root,
            manifest=manifest,
            dependencies=_dependencies(manifest, root, search),
        )
        project.save()
        return project

    def _read(self) -> None:
        """Load every content file into raw held objects."""
        for path in content_files(self.root):
            try:
                body = load_document(path)
            except ContentError as error:
                # A file that will not parse is a file the wizard cannot edit.
                # It stays on disk untouched and is reported on every compile,
                # which is the only honest thing to do with content it cannot
                # read: silently skipping it would leave the author wondering
                # why the locations they wrote do not exist.
                self.unreadable.append(error)
                continue
            if not isinstance(body, MutableMapping):
                continue
            self.documents[path.relative_to(self.root)] = body
        self._index()
        self.notes = _read_notes(self.root)
        self.story, self.story_error = _read_story(self.root)
        self._remember_disk()

    def _index(self) -> None:
        """Index every held document's objects, from scratch."""
        self.objects.clear()
        self.unmodelled.clear()
        for home, body in self.documents.items():
            for collection, entries in body.items():
                if collection == GAME_KEY:
                    self.game_home = home
                elif collection in UNMODELLED_COLLECTIONS:
                    kept = self.unmodelled.get(collection, ())
                    self.unmodelled[collection] = (*kept, *(entries or ()))
                elif collection in COLLECTION_MODELS:
                    self._hold(str(collection), entries, home)

    def _hold(self, collection: str, body: Any, home: Path) -> None:
        """Index one file's objects for a collection.

        Parameters
        ----------
        collection : str
            The collection.
        body : object
            The file's value for it.
        home : Path
            The file, relative to the pack root.
        """
        if not isinstance(body, list):
            return
        held = self.objects.setdefault(collection, {})
        for entry in body:
            # Mutable, because editing an object means editing the one sitting
            # in its document. A read-only mapping in a content file would be
            # something the wizard could show and never change.
            if isinstance(entry, MutableMapping) and "id" in entry:
                held.setdefault(str(entry["id"]), Held(entry, home))

    # ── Editing ───────────────────────────────────────────────────────────

    def put(self, collection: str, authored: Mapping[str, Any]) -> str:
        """Add or replace one object.

        Parameters
        ----------
        collection : str
            Which collection it belongs to.
        authored : mapping
            The object, as it would be written. Needs an `id`.

        Returns
        -------
        str
            The object's local id.

        Raises
        ------
        ContentError
            If the collection is unknown or the object has no id.
        """
        if collection not in COLLECTION_MODELS:
            raise ContentError(f"`{collection}` is not a content collection")
        if "id" not in authored:
            raise ContentError("every definition needs an `id`", collection=collection)

        local_id = str(authored["id"])
        held = self.objects.setdefault(collection, {})
        existing = held.get(local_id)

        if existing is not None:
            # Mutate the object that is already in the document, so a comment
            # on a key the author did not touch is still there afterwards.
            _overwrite(existing.data, authored)
            self.dirty.add(existing.home)
            self.authored.add(ref_of(collection, local_id))
            return local_id

        home = self._home_for(collection)
        entries = self._collection(home, collection)
        fresh = document(authored)
        entries.append(fresh)
        _space_before(entries)
        held[local_id] = Held(fresh, home)
        self.dirty.add(home)
        self.authored.add(ref_of(collection, local_id))
        return local_id

    def drop(self, collection: str, local_id: str) -> bool:
        """Remove one object.

        Parameters
        ----------
        collection : str
            Which collection.
        local_id : str
            The object's id.

        Returns
        -------
        bool
            Whether there was one to remove.
        """
        held = self.objects.get(collection, {})
        gone = held.pop(local_id, None)
        if gone is None:
            return False
        entries = self.documents.get(gone.home, {}).get(collection)
        if isinstance(entries, list):
            entries[:] = [entry for entry in entries if entry is not gone.data]
        self.dirty.add(gone.home)
        self.authored.add(ref_of(collection, local_id))
        return True

    def get(self, collection: str, local_id: str) -> Mapping[str, Any] | None:
        """Look up one object as it was authored.

        Parameters
        ----------
        collection : str
            Which collection.
        local_id : str
            The object's id.

        Returns
        -------
        mapping or None
            The authored object, or None.
        """
        held = self.objects.get(collection, {}).get(local_id)
        return None if held is None else held.data

    def lineage(
        self, collection: str, local_id: str
    ) -> tuple[tuple[Mapping[str, Any], ...], Any]:
        """An object and everything it inherits from, in lookup order.

        `extends` is resolved by the loader, which means it does not exist as
        far as the raw mappings are concerned — and an author who wrote
        `extends: fantasy.core:soldier` and never wrote `kind` has still said
        their character is an actor. Anything asking what an object *is*
        rather than what its file *says* needs this.

        The chain stops at the first ancestor that lives in a dependency,
        because a compiled definition already has its own inheritance resolved.

        Parameters
        ----------
        collection : str
            Which collection.
        local_id : str
            The object's id in this pack.

        Returns
        -------
        tuple of (tuple of mapping, object or None)
            The authored mappings, nearest first, and the compiled ancestor
            that ends the chain, if there is one.
        """
        chain: list[Mapping[str, Any]] = []
        seen: set[str] = set()
        current = self.objects.get(collection, {}).get(local_id)
        while current is not None and local_id not in seen:
            seen.add(local_id)
            chain.append(current.data)
            parent = current.data.get("extends")
            if not isinstance(parent, str):
                return tuple(chain), None
            pack_id, _, local_id = parent.rpartition(":")
            if pack_id not in {"", self.manifest.id}:
                return tuple(chain), self._from_dependency(collection, parent)
            current = self.objects.get(collection, {}).get(local_id)
            if current is None:
                return tuple(chain), self._from_dependency(collection, parent)
        return tuple(chain), None

    def _from_dependency(self, collection: str, reference: str) -> Any:
        """Look a reference up in the packs this one builds on.

        Parameters
        ----------
        collection : str
            Which collection.
        reference : str
            The reference, qualified or bare.

        Returns
        -------
        object or None
            The compiled definition, or None when nothing matches.
        """
        pack_id, _, local_id = reference.rpartition(":")
        for pack in self.dependencies.packs:
            if pack_id in {"", pack.id}:
                found = pack.collection(collection).get(local_id)
                if found is not None:
                    return found
        return None

    def effective(self, collection: str, local_id: str, key: str) -> Any:
        """What an object holds for one top-level field, inheritance included.

        Parameters
        ----------
        collection : str
            Which collection.
        local_id : str
            The object's id.
        key : str
            The authored key.

        Returns
        -------
        object
            The value, or None when neither the object nor its ancestors set
            it. The model's own default is deliberately not applied here —
            callers that want it know which model they are looking at.
        """
        chain, ancestor = self.lineage(collection, local_id)
        for data in chain:
            if key in data:
                return data[key]
        return None if ancestor is None else getattr(ancestor, key, None)

    def ids(self, collection: str) -> list[str]:
        """Every local id in one collection, sorted.

        Parameters
        ----------
        collection : str
            Which collection.

        Returns
        -------
        list of str
            Local ids, sorted — a menu wants alphabetical even though a file
            keeps the author's own order.
        """
        return sorted(self.objects.get(collection, {}))

    @property
    def game(self) -> Mapping[str, Any] | None:
        """The `game:` manifest, as it was authored.

        Returns
        -------
        mapping or None
            The manifest body, or None for a pack that has none yet.
        """
        held = self.documents.get(self.game_home)
        found = None if held is None else held.get(GAME_KEY)
        return found if isinstance(found, Mapping) else None

    def set_game(self, authored: Mapping[str, Any]) -> None:
        """Replace the `game:` manifest.

        Parameters
        ----------
        authored : mapping
            The manifest, as it would be written.
        """
        body = self._file(self.game_home)
        existing = body.get(GAME_KEY)
        if isinstance(existing, MutableMapping):
            _overwrite(existing, authored)
        else:
            body[GAME_KEY] = dict(authored)
        self.dirty.add(self.game_home)
        self.authored.add(ref_of(GAME_KEY, GAME_KEY))

    def drop_game(self) -> bool:
        """Remove the `game:` manifest.

        Returns
        -------
        bool
            Whether there was one to remove.
        """
        body = self.documents.get(self.game_home)
        if body is None or GAME_KEY not in body:
            return False
        del body[GAME_KEY]
        self.dirty.add(self.game_home)
        self.authored.add(ref_of(GAME_KEY, GAME_KEY))
        return True

    def remember(self, notes: ProjectNotes) -> None:
        """Replace the authoring sidecar.

        Parameters
        ----------
        notes : ProjectNotes
            The new sidecar.
        """
        self.notes = notes
        self.dirty.add(NOTES_PATH)

    def tell(self, story: Story) -> None:
        """Replace the story, marking it for saving only if it changed.

        Parameters
        ----------
        story : Story
            The new story.
        """
        if story == self.story:
            return
        self.story = story
        self.dirty.add(STORY_FILE)

    # ── Compiling and checking ────────────────────────────────────────────

    def compile(self) -> Loaded:
        """Build what is held, without touching the disk.

        Returns
        -------
        Loaded
            A library containing this pack and its dependencies, and every
            object that would not build.
        """
        tolerance = collecting()
        pack = compile_pack(
            self.manifest,
            self.root,
            {
                collection: {name: held.data for name, held in objects.items()}
                for collection, objects in self.objects.items()
            },
            self.unmodelled,
            self.game,
            self.dependencies,
            tolerance,
            homes={
                name: self.root / held.home
                for objects in self.objects.values()
                for name, held in objects.items()
            },
            game_path=self.root / self.game_home,
        )
        library = Library((*self.dependencies.packs, pack))
        return Loaded(library, (*self.unreadable, *tolerance.problems))

    def report(self) -> Report:
        """Everything wrong with the project right now.

        Load failures first, then the validator's own findings. Never raises
        and never blocks: an author must be able to stop mid-thought.

        Returns
        -------
        Report
            The live problem list.
        """
        loaded = self.compile()
        problems = [as_problem(error) for error in loaded.problems]
        problems.extend(
            problem
            for problem in validate_library(loaded.library).problems
            if problem.pack == self.manifest.id
        )
        problems.extend(storylayer.problems(self))
        return Report(tuple(problems))

    # ── Saving ────────────────────────────────────────────────────────────

    def save(self) -> list[Path]:
        """Write every changed file, and nothing else.

        Only touching what changed is what lets the wizard edit a pack full of
        hand-written comments without flattening the parts it never went near.

        Returns
        -------
        list of Path
            The files written, relative to the pack root.
        """
        if self.collisions:
            raise ContentError(
                "some objects were changed both here and outside the wizard — "
                "choose which to keep first: "
                + ", ".join(one.ref for one in self.collisions)
            )
        for home in sorted(self.dirty):
            if self._stale(home):
                raise ContentError(
                    f"{home} changed on disk since it was read — refresh first, "
                    "or the changes made outside the wizard would be overwritten",
                    path=self.root / home,
                )
        written: list[Path] = []
        for home in sorted(self.dirty):
            if home == STORY_FILE:
                if self.story_error:
                    continue
                write_document(
                    self.root / STORY_FILE, self._story_document()
                )
            elif home == NOTES_PATH:
                write_document(
                    self.root / NOTES_PATH, {NOTES_KEY: self.notes.authored()}
                )
            else:
                write_document(self.root / home, self.documents[home])
            written.append(home)
            self._stat[home] = _fingerprint(self.root / home)
        self.dirty.clear()
        self._sync()
        if self.authored:
            from mace.wizard import review  # noqa: PLC0415 — import cycle

            review.approve(self, self.authored)
            self.authored.clear()
        return written

    def _stale(self, home: Path) -> bool:
        """Whether a file about to be written is not what was last read.

        Parameters
        ----------
        home : Path
            The file, relative to the pack root.

        Returns
        -------
        bool
            True when it exists, was read or written before, and differs now.
        """
        before = self._stat.get(home)
        path = self.root / home
        if before is None or not path.is_file():
            return False
        return _differs(path, before)

    # ── Changes from outside ──────────────────────────────────────────────

    def _tracked(self) -> list[Path]:
        """Every file that, changing under the project, matters to it.

        Returns
        -------
        list of Path
            Relative to the pack root: content files, the manifest, the story
            and the authoring sidecar, where they exist.
        """
        found = [path.relative_to(self.root) for path in content_files(self.root)]
        for extra in (PACK_FILE, STORY_FILE, NOTES_PATH):
            if (self.root / extra).is_file():
                found.append(extra)
        return found

    def _remember_disk(self) -> None:
        """Take note of what every tracked file looks like now."""
        self._stat = {home: _fingerprint(self.root / home) for home in self._tracked()}
        self._sync()

    def _sync(self) -> None:
        """Remember what each object looked like when disk and memory agreed."""
        self._synced = {
            ref_of(collection, local_id): (plain(held.data), held.home)
            for collection, entries in self.objects.items()
            for local_id, held in entries.items()
        }
        if self.game is not None:
            self._synced[ref_of(GAME_KEY, GAME_KEY)] = (
                plain(self.game),
                self.game_home,
            )

    def changed_on_disk(self) -> DiskChanges:
        """Which tracked files differ from what this project last read or wrote.

        Cheap when nothing changed: size and modification time first, and a
        content hash only when those differ (or are too fresh to trust).
        Files that were rewritten with the same content are not changes.

        Returns
        -------
        DiskChanges
            Changed, added and removed files.
        """
        here = set(self._tracked())
        changed = [
            home
            for home in sorted(here & self._stat.keys())
            if _differs(self.root / home, self._stat[home])
        ]
        return DiskChanges(
            changed=tuple(changed),
            added=tuple(sorted(here - self._stat.keys())),
            removed=tuple(sorted(self._stat.keys() - here)),
        )

    def reload(self) -> Reloaded:
        """Re-read the files that changed on disk.

        An object the author has unsaved edits to which also changed on disk
        is a collision: the author's version stays in memory, the other one is
        recorded, and `resolve` picks. Everything else simply becomes what
        the disk says. Does nothing, cheaply, when nothing changed.

        Returns
        -------
        Reloaded
            The files that changed and every collision awaiting an answer.
        """
        found = self.changed_on_disk()
        if not found:
            return Reloaded((), tuple(self.collisions))
        every = set(found.files)
        special = {PACK_FILE, STORY_FILE, NOTES_PATH}
        content = {home for home in every if home not in special}

        mine = {ref: self._current(ref) for ref in self.authored}
        fresh: dict[Path, MutableMapping[str, Any]] = {}
        for home in sorted(content):
            path = self.root / home
            self.unreadable = [one for one in self.unreadable if one.path != path]
            if not path.is_file():
                continue
            try:
                body = load_document(path)
            except ContentError as error:
                # Mid-write, or just wrong: keep what we hold, say so, and let
                # the next change pick it up once it reads.
                self.unreadable.append(error)
                continue
            if isinstance(body, MutableMapping):
                fresh[home] = body
        unparsed = {
            home
            for home in content
            if home not in fresh and (self.root / home).is_file()
        }
        content -= unparsed

        theirs = refs_in(fresh)
        for ref in sorted(self.authored):
            before = self._synced.get(ref)
            there = theirs.get(ref)
            touched = there is not None or (before is not None and before[1] in content)
            if not touched:
                continue
            outside = None if there is None else there[0]
            if outside == (None if before is None else before[0]):
                continue  # something else in that file changed, not this
            if outside == mine[ref]:
                continue  # the two agree
            self.collisions = [one for one in self.collisions if one.ref != ref]
            self.collisions.append(Collision(ref, mine[ref], outside))

        for home in content:
            if home in fresh:
                self.documents[home] = fresh[home]
            else:
                self.documents.pop(home, None)
            self.dirty.discard(home)
        self._index()
        for ref, value in mine.items():
            if self._current(ref) != value:
                self._apply(ref, value)
        for ref in [one for one, (_, home) in self._synced.items() if home in content]:
            del self._synced[ref]
        self._synced.update(theirs)

        if PACK_FILE in every and (self.root / PACK_FILE).is_file():
            try:
                self.manifest = load_pack_manifest(self.root)
            except ContentError:
                pass  # the old one stays; a manifest that will not read is not ours
        if NOTES_PATH in every and NOTES_PATH not in self.dirty:
            self.notes = _read_notes(self.root)
        if STORY_FILE in every:
            self._reload_story()
        for home in every:
            if (self.root / home).is_file():
                self._stat[home] = _fingerprint(self.root / home)
            else:
                self._stat.pop(home, None)
        return Reloaded(
            tuple(str(home) for home in sorted(every)), tuple(self.collisions)
        )

    def _story_document(self) -> Any:
        """The story as it should be written, in the file's own words.

        The story is held as a model, so a save would otherwise render it from
        nothing and lose every comment the author wrote in `story.yml`. The
        file as it stands is read in round-trip mode and brought up to date.

        Returns
        -------
        object
            The document to write, comments of the existing file attached.
        """
        body = {STORY_KEY: self.story.authored()}
        try:
            existing = load_document(self.root / STORY_FILE)
        except ContentError:
            return body
        return reconcile(existing, body) if existing is not None else body

    def _reload_story(self) -> None:
        """Re-read `story.yml`, unless the author has unsaved story edits."""
        story, error = _read_story(self.root)
        if STORY_FILE not in self.dirty:
            self.story, self.story_error = story, error
            return
        if error is None and story != self.story:
            self.collisions = [
                one for one in self.collisions if one.ref != "story/story"
            ]
            self.collisions.append(
                Collision("story/story", self.story.authored(), story.authored())
            )

    def _current(self, ref: str) -> Any:
        """What the project holds for one reference, as plain data.

        Parameters
        ----------
        ref : str
            `collection/id`.

        Returns
        -------
        object
            The object, or None when there is none.
        """
        collection, _, local_id = ref.partition("/")
        if collection == GAME_KEY:
            return None if self.game is None else plain(self.game)
        found = self.get(collection, local_id)
        return None if found is None else plain(found)

    def _apply(self, ref: str, value: Any) -> None:
        """Make the project hold some plain data for a reference.

        Parameters
        ----------
        ref : str
            `collection/id`.
        value : object
            The object, or None to remove it.
        """
        collection, _, local_id = ref.partition("/")
        if collection == GAME_KEY:
            if value is None:
                self.drop_game()
            else:
                self.set_game(value)
        elif value is None:
            self.drop(collection, local_id)
        else:
            self.put(collection, value)

    def resolve(self, ref: str, keep: str) -> None:
        """Answer one collision.

        Parameters
        ----------
        ref : str
            Which object (`collection/id`).
        keep : str
            `mine` keeps the author's version, to be written on the next save;
            `theirs` takes what is on disk, which then counts as a change
            made outside the wizard.

        Raises
        ------
        ContentError
            If there is no such collision, or `keep` is neither answer.
        """
        found = next((one for one in self.collisions if one.ref == ref), None)
        if found is None:
            raise ContentError(f"nothing to resolve for `{ref}`")
        if keep not in {"mine", "theirs"}:
            raise ContentError("keep `mine` or `theirs`")
        self.collisions = [one for one in self.collisions if one.ref != ref]
        if keep == "mine":
            return
        if ref == "story/story":
            self.story, self.story_error = _read_story(self.root)
            self.dirty.discard(STORY_FILE)
            return
        self._apply(ref, found.theirs)
        self.authored.discard(ref)

    def _home_for(self, collection: str) -> Path:
        """Which file a new object of some collection should join.

        Wherever the author already keeps that collection, when they keep it in
        one place — a pack whose scenes live in `story.yml` should not sprout a
        `scenes.yml` the first time the wizard adds one. Split across several
        files, there is no right answer and a file named for the collection is
        the least surprising one.

        Parameters
        ----------
        collection : str
            The collection.

        Returns
        -------
        Path
            The file, relative to the pack root.
        """
        homes = {held.home for held in self.objects.get(collection, {}).values()}
        if len(homes) == 1:
            return homes.pop()
        return Path(f"{collection}.yml")

    def _file(self, home: Path) -> MutableMapping[str, Any]:
        """The document for one file, started if there is not one yet.

        Parameters
        ----------
        home : Path
            The file, relative to the pack root.

        Returns
        -------
        mutable mapping
            The document.
        """
        found = self.documents.get(home)
        if found is None:
            found = document()
            self.documents[home] = found
        return found

    def _collection(self, home: Path, collection: str) -> list[Any]:
        """The list one collection's objects live in, started if it is absent.

        Parameters
        ----------
        home : Path
            The file, relative to the pack root.
        collection : str
            The collection.

        Returns
        -------
        list
            The list inside the document, which new objects are appended to so
            they land after what the author already wrote.
        """
        body = self._file(home)
        entries = body.get(collection)
        if not isinstance(entries, list):
            entries = []
            body[collection] = entries
        return entries

    def each(self) -> Iterator[tuple[str, str, Mapping[str, Any]]]:
        """Every object in the project.

        Yields
        ------
        tuple of (str, str, mapping)
            Collection, local id, and the authored object.
        """
        for collection in COLLECTION_MODELS:
            for local_id, held in sorted(self.objects.get(collection, {}).items()):
                yield collection, local_id, held.data


def _fingerprint(path: Path) -> tuple[int, int, str, bool]:
    """What a file looks like, for noticing that it changed.

    Parameters
    ----------
    path : Path
        The file.

    Returns
    -------
    tuple
        Modification time (ns), size, a content hash, and whether the file was
        written too recently for its timestamp to be trusted.
    """
    info = path.stat()
    digest = hashlib.sha1(path.read_bytes(), usedforsecurity=False).hexdigest()
    racy = abs(time.time_ns() - info.st_mtime_ns) < RACY_NS
    return info.st_mtime_ns, info.st_size, digest, racy


def _differs(path: Path, before: tuple[int, int, str, bool]) -> bool:
    """Whether a file's content is not what it was when last fingerprinted.

    Parameters
    ----------
    path : Path
        The file.
    before : tuple
        Its earlier `_fingerprint`.

    Returns
    -------
    bool
        True when the content differs.
    """
    info = path.stat()
    if not before[3] and (info.st_mtime_ns, info.st_size) == before[:2]:
        return False
    return _fingerprint(path)[2] != before[2]


def refs_in(
    documents: Mapping[Path, Mapping[str, Any]],
) -> dict[str, tuple[Any, Path]]:
    """Every object in some documents, by reference, as plain data.

    Parameters
    ----------
    documents : mapping
        File to its document.

    Returns
    -------
    dict
        Reference to (the object, the file). The first of a duplicated id wins,
        as it does when the project holds them.
    """
    found: dict[str, tuple[Any, Path]] = {}
    for home, body in documents.items():
        for collection, entries in body.items():
            if collection == GAME_KEY:
                found.setdefault(ref_of(GAME_KEY, GAME_KEY), (plain(entries), home))
            elif collection in COLLECTION_MODELS and isinstance(entries, list):
                for entry in entries:
                    if isinstance(entry, Mapping) and "id" in entry:
                        found.setdefault(
                            ref_of(str(collection), str(entry["id"])),
                            (plain(entry), home),
                        )
    return found


def _space_before(entries: list[Any]) -> None:
    """Put a blank line before the entry just appended.

    Cosmetic, and worth it: every pack in the repo separates its definitions
    with a blank line, and a wizard whose additions are visibly the tool's
    rather than the author's is a wizard people write around.

    Parameters
    ----------
    entries : list
        The collection's list, with the new entry already on the end.
    """
    spacer = getattr(entries, "yaml_set_comment_before_after_key", None)
    if spacer is not None and len(entries) > 1:
        spacer(len(entries) - 1, before="\n")


def _overwrite(target: MutableMapping[str, Any], incoming: Mapping[str, Any]) -> None:
    """Make one mapping hold exactly what another does, in place.

    In place rather than by replacement, because the object being edited is the
    one sitting in its document with its comments attached. A key the author
    did not touch keeps the note they wrote beside it; a key they removed takes
    its note with it, which is the right thing for a note about something that
    is no longer there.

    Parameters
    ----------
    target : mutable mapping
        The object in the document.
    incoming : mapping
        What it should hold now.
    """
    for key in [key for key in target if key not in incoming]:
        del target[key]
    for key, value in incoming.items():
        if target.get(key) != value:
            target[key] = value


def _dependencies(manifest: Pack, root: Path, search: tuple[Path, ...]) -> Library:
    """Load the packs a project builds on.

    Best-effort, and the project's own pack is excluded — a search path is
    usually `packs/`, which contains the project itself.

    Parameters
    ----------
    manifest : Pack
        The project's manifest.
    root : Path
        The project's directory, so it can be skipped.
    search : tuple of Path
        Where to look.

    Returns
    -------
    Library
        The dependency packs that loaded.
    """
    roots = [
        found
        for path in search
        for found in find_packs(path)
        if found.resolve() != root.resolve()
    ]
    if not roots:
        return Library(())
    tolerance = collecting()
    library = load_library(*roots, tolerance=tolerance)

    # Transitively: a pack that requires `fantasy.core` gets `mace.core` too,
    # because `fantasy.core` does. Keeping only the direct requirements loads
    # a library whose own references cannot be resolved, which surfaces as a
    # crash somewhere far from the cause.
    by_id = {pack.id: pack for pack in library.packs}
    needed: set[str] = set()
    frontier = [requirement.id for requirement in manifest.requires]
    while frontier:
        pack_id = frontier.pop()
        if pack_id in needed or pack_id not in by_id:
            continue
        needed.add(pack_id)
        frontier.extend(one.id for one in by_id[pack_id].manifest.requires)

    # In dependency order still, because that is the order `load_library`
    # returned them in and a `Library` promises it.
    return Library(tuple(pack for pack in library.packs if pack.id in needed))


def _read_notes(root: Path) -> ProjectNotes:
    """Read the authoring sidecar, or start a fresh one.

    Parameters
    ----------
    root : Path
        The pack directory.

    Returns
    -------
    ProjectNotes
        What the wizard remembered, or defaults.
    """
    path = root / NOTES_PATH
    if not path.is_file():
        return ProjectNotes()
    try:
        document = yaml.safe_load(path.read_text())
    except yaml.YAMLError:
        return ProjectNotes()
    if not isinstance(document, Mapping):
        return ProjectNotes()
    try:
        return ProjectNotes.model_validate(document.get(NOTES_KEY) or {})
    except ValueError:
        # A sidecar from a future wizard, or one somebody hand-edited wrong.
        # It holds notes, not work: starting fresh loses nothing that matters.
        return ProjectNotes()


def _read_story(root: Path) -> tuple[Story, str | None]:
    """Read the story sidecar, or start an empty one.

    Parameters
    ----------
    root : Path
        The pack directory.

    Returns
    -------
    tuple of (Story, str or None)
        The story, and why it could not be read when it could not. An absent
        file is not a failure: it is a story nobody has begun.
    """
    path = root / STORY_FILE
    if not path.is_file():
        return Story(), None
    try:
        document = yaml.safe_load(path.read_text())
    except yaml.YAMLError as error:
        return Story(), f"not valid YAML: {str(error).splitlines()[0]}"
    if document is None:
        return Story(), None
    if not isinstance(document, Mapping):
        return Story(), "it is not a mapping"
    try:
        return Story.model_validate(document.get(STORY_KEY) or {}), None
    except ValidationError as error:
        first = error.errors()[0]
        where = ".".join(str(one) for one in first["loc"])
        return Story(), f"{where}: {first['msg']}"
