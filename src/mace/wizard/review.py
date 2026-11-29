"""Review: everything that changed since the author last looked.

`.mace/reviewed/` holds a copy of the pack's content files **as the author last
approved them**, at the same relative paths. The review is the difference
between that copy and the project, one entry per *object* — a collection and an
id, `locations/drowned-chapel` — and each can be accepted (copied into the
baseline), rejected (the baseline's copy put back) or edited like anything
else. See docs/decisions/0012-claude-as-collaborator.md, which this module
implements, and which gives the three rules that make it hold together:

* The author's own edits through the wizard are approved as they are saved.
  `Project` records every object it writes (`Project.authored`), and
  `Project.save` calls `approve` for exactly those. An object that changed on
  disk from outside is not in that set, so saving some *other* object never
  approves it.
* No baseline means everything is approved: `ensure_baseline` copies the
  current files the first time a project is opened without one.
* Unreviewed changes are live. Nothing here blocks anything.

Comparison is by parsed value, never by text, so a whitespace or comment-only
edit is not a change. Accepting is by object, never by file, so accepting one
object does not approve its neighbours in the same file.

The baseline covers the content files and `pack.yml` (as one object, `pack/pack`)
and the `game:` manifest (`game/game`). It does not cover collections no model
covers yet, the story sketch, or the authoring sidecar.

Everything is plain Python over a `Project`: no threads, no watching, so it
runs in a browser tab the same as in a terminal.
"""

from __future__ import annotations

import re
import shutil
from collections.abc import Iterable, Mapping, MutableMapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from mace.content import ContentError, load_pack_manifest
from mace.content.discovery import TOOLING_DIR, content_files
from mace.content.library import COLLECTION_MODELS
from mace.content.validation import Problem
from mace.content.writing import load_document, write_document
from mace.model.jsonschema import UNMODELLED_COLLECTIONS
from mace.wizard.changes import (
    CHANGES_KEY,
    CHANGES_PATH,
    ChangeLog,
    Rejection,
    read_bundle,
    read_log,
)
from mace.wizard.project import (
    GAME_KEY,
    PACK_FILE,
    Project,
    plain,
    ref_of,
    refs_in,
)
from mace.wizard.story import KEBAB

__all__ = [
    "REVIEWED_PATH",
    "Change",
    "ImportResult",
    "accept",
    "accept_all",
    "approve",
    "ensure_baseline",
    "has_baseline",
    "import_bundle",
    "pending",
    "read_changes",
    "reject",
    "resolve",
    "to_review",
]

#: The baseline, relative to the pack root.
REVIEWED_PATH = Path(TOOLING_DIR) / "reviewed"

#: The manifest is one object as far as review goes.
PACK_REF = "pack/pack"


@dataclass(frozen=True, slots=True)
class Change:
    """One object that differs from what the author last approved.

    Attributes
    ----------
    ref : str
        `collection/id`. The manifest is `pack/pack`, the game block
        `game/game`.
    kind : str
        `added`, `changed` or `removed`.
    before : mapping or None
        The approved version, as authored (None for an added object).
    after : mapping or None
        The version in the project (None for a removed object).
    home : str
        The file it lives in (or lived in, for a removed object), relative to
        the pack root.
    name : str
        What to call it: its `name`, or its id.
    noun : str
        What it is, in a word: `place`, `character`, `item`.
    why : str
        The reason recorded in `.mace/changes.yml`, or an empty string.
    beats : tuple of str
        Ids of the story beats it serves, as far as the story says.
    """

    ref: str
    kind: str
    before: Mapping[str, Any] | None
    after: Mapping[str, Any] | None
    home: str
    name: str
    noun: str
    why: str = ""
    beats: tuple[str, ...] = ()

    @property
    def collection(self) -> str:
        """The collection part of the reference.

        Returns
        -------
        str
            `locations`, `entities`, ...
        """
        return self.ref.partition("/")[0]

    @property
    def local_id(self) -> str:
        """The id part of the reference.

        Returns
        -------
        str
            The object's local id.
        """
        return self.ref.partition("/")[2]

    def record(self) -> dict[str, Any]:
        """The change as JSON-safe data, for a front-end to draw.

        Returns
        -------
        dict
            Every field.
        """
        return {
            "ref": self.ref,
            "kind": self.kind,
            "before": self.before,
            "after": self.after,
            "home": self.home,
            "name": self.name,
            "noun": self.noun,
            "why": self.why,
            "beats": list(self.beats),
        }


# ── The baseline ───────────────────────────────────────────────────────────


def has_baseline(project: Project) -> bool:
    """Whether this pack has a review baseline yet.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    bool
        True when `.mace/reviewed/` exists.
    """
    return (project.root / REVIEWED_PATH).is_dir()


def ensure_baseline(project: Project) -> bool:
    """Make the current files the baseline, if there is none.

    The rule is that no baseline means everything is approved, so an existing
    game does not open to a hundred and forty changes. Copies from disk, not
    from memory: what the baseline records is what was last *on disk and
    approved*.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    bool
        Whether a baseline was just made.
    """
    if has_baseline(project):
        return False
    target = project.root / REVIEWED_PATH
    target.mkdir(parents=True)
    for path in [project.root / PACK_FILE, *content_files(project.root)]:
        if path.is_file():
            landing = target / path.relative_to(project.root)
            landing.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, landing)
            _APPROVED.pop(landing, None)
    return True


class _Baseline:
    """The baseline's documents, edited an object at a time."""

    def __init__(self, root: Path) -> None:
        self.root = root / REVIEWED_PATH
        self.docs: dict[Path, MutableMapping[str, Any]] = {}
        self.changed: set[Path] = set()
        if not self.root.is_dir():
            return
        for path in sorted(self.root.rglob("*")):
            if (
                path.is_file()
                and path.suffix in {".yml", ".yaml"}
                and path.relative_to(self.root) != PACK_FILE
            ):
                try:
                    body = load_document(path)
                except ContentError:
                    continue
                if isinstance(body, MutableMapping):
                    self.docs[path.relative_to(self.root)] = body

    def index(self) -> dict[str, tuple[Any, Path]]:
        """Every approved object, by reference.

        Returns
        -------
        dict
            Reference to (the object as plain data, its file).
        """
        return refs_in(self.docs)

    def _find(self, ref: str) -> tuple[Path, list[Any], int] | None:
        """Where one approved object sits.

        Parameters
        ----------
        ref : str
            `collection/id`.

        Returns
        -------
        tuple or None
            The file, the list it is in, and its position.
        """
        collection, _, local_id = ref.partition("/")
        for home, body in self.docs.items():
            entries = body.get(collection)
            if isinstance(entries, list):
                for position, entry in enumerate(entries):
                    if isinstance(entry, Mapping) and str(entry.get("id")) == local_id:
                        return home, entries, position
        return None

    def put(self, ref: str, value: Any, home: Path) -> None:
        """Make the baseline hold an object, replacing its old version.

        Parameters
        ----------
        ref : str
            `collection/id`.
        value : object
            The object as plain data.
        home : Path
            The file the working copy lives in; where a new object goes, and
            where a moved one is moved to.
        """
        collection = ref.partition("/")[0]
        found = None if collection == GAME_KEY else self._find(ref)
        if collection == GAME_KEY:
            where = next((h for h, body in self.docs.items() if GAME_KEY in body), home)
            self._doc(where)[GAME_KEY] = value
            self.changed.add(where)
            return
        if found is not None and found[0] == home:
            found[1][found[2]] = value
            self.changed.add(home)
            return
        if found is not None:
            self.remove(ref)
        body = self._doc(home)
        entries = body.get(collection)
        if not isinstance(entries, list):
            entries = []
            body[collection] = entries
        entries.append(value)
        self.changed.add(home)

    def remove(self, ref: str) -> None:
        """Take an object out of the baseline.

        Parameters
        ----------
        ref : str
            `collection/id`.
        """
        collection = ref.partition("/")[0]
        if collection == GAME_KEY:
            for home, body in self.docs.items():
                if GAME_KEY in body:
                    del body[GAME_KEY]
                    self.changed.add(home)
            return
        found = self._find(ref)
        if found is not None:
            del found[1][found[2]]
            self.changed.add(found[0])

    def _doc(self, home: Path) -> MutableMapping[str, Any]:
        """One baseline document, started if there is none.

        Parameters
        ----------
        home : Path
            The file, relative to the baseline.

        Returns
        -------
        mutable mapping
            The document.
        """
        if home not in self.docs:
            self.docs[home] = {}
        return self.docs[home]

    def save(self) -> None:
        """Write the documents that changed."""
        for home in sorted(self.changed):
            write_document(self.root / home, self.docs[home])
            _APPROVED.pop(self.root / home, None)
        self.changed.clear()


# ── Reading the difference ─────────────────────────────────────────────────


def _working(project: Project) -> dict[str, tuple[Any, Path]]:
    """Every object the project holds, by reference.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    dict
        Reference to (the object as plain data, its file). Includes the
        manifest, read from disk because the project holds it as a model.
    """
    found = refs_in(project.documents)
    manifest = project.root / PACK_FILE
    if manifest.is_file():
        found[PACK_REF] = (_read_plain(manifest), PACK_FILE)
    return found


def _read_plain(path: Path) -> Any:
    """Read a file as plain data, or None if it will not read.

    Parameters
    ----------
    path : Path
        The file.

    Returns
    -------
    object
        Its value.
    """
    try:
        return yaml.safe_load(path.read_text())
    except (yaml.YAMLError, OSError):
        return None


#: Approved documents as plain data, by file, with the size and mtime they
#: were read at. The task list asks what is waiting for review on every
#: screen, and re-parsing the whole baseline each time cost about half a
#: second natively and several under WebAssembly. The baseline only moves
#: when something is accepted, which rewrites the file and changes its stamp.
_APPROVED: dict[Path, tuple[tuple[int, int], Mapping[str, Any]]] = {}


def _approved_documents(root: Path) -> dict[Path, Mapping[str, Any]]:
    """The baseline's content documents as plain data, read through a cache.

    Parameters
    ----------
    root : Path
        The project directory.

    Returns
    -------
    dict
        File (relative to the baseline) to its plain body.
    """
    base = root / REVIEWED_PATH
    found: dict[Path, Mapping[str, Any]] = {}
    if not base.is_dir():
        return found
    for path in sorted(base.rglob("*")):
        if (
            not path.is_file()
            or path.suffix not in {".yml", ".yaml"}
            or path.relative_to(base) == PACK_FILE
        ):
            continue
        status = path.stat()
        stamp = (status.st_size, status.st_mtime_ns)
        cached = _APPROVED.get(path)
        if cached is None or cached[0] != stamp:
            try:
                body = load_document(path)
            except ContentError:
                _APPROVED.pop(path, None)
                continue
            if not isinstance(body, Mapping):
                _APPROVED.pop(path, None)
                continue
            cached = (stamp, plain(body))
            _APPROVED[path] = cached
        found[path.relative_to(base)] = cached[1]
    return found


def _baseline_index(project: Project) -> dict[str, tuple[Any, Path]]:
    """Every approved object, including the manifest.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    dict
        Reference to (the object as plain data, its file).
    """
    found = refs_in(_approved_documents(project.root))
    approved = project.root / REVIEWED_PATH / PACK_FILE
    if approved.is_file():
        found[PACK_REF] = (_read_plain(approved), PACK_FILE)
    return found


def pending(project: Project) -> list[Change]:
    """Everything that differs from the baseline, one entry per object.

    An object with unsaved wizard edits is left out: the author made that
    change themselves, and it is approved when they save it.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    list of Change
        In story order (beats first, then the rest), then by reference. Empty
        when the project has no baseline yet.
    """
    if not has_baseline(project):
        # No baseline means everything is approved. Making one is the front
        # end's job, when it opens the project (`Studio.open`): a read must
        # not write into a pack nobody asked to author.
        return []
    before = _baseline_index(project)
    after = _working(project)
    log = read_changes(project)
    whys: dict[str, str] = {}
    for one in log.sets:
        for changed in one.objects:
            whys[changed.ref] = changed.why  # later sets overwrite earlier

    found: list[Change] = []
    for ref in sorted({*before, *after}):
        if ref in project.authored:
            continue
        was, now = before.get(ref), after.get(ref)
        if (was and now) and was[0] == now[0]:
            continue
        value = (now or was)[0]  # type: ignore[index]
        kind = "added" if was is None else "removed" if now is None else "changed"
        collection = ref.partition("/")[0]
        found.append(
            Change(
                ref=ref,
                kind=kind,
                before=None if was is None else was[0],
                after=None if now is None else now[0],
                home=str((now or was)[1]),  # type: ignore[index]
                name=_name_of(ref, value),
                noun=_noun_of(collection, value),
                why=whys.get(ref, ""),
                beats=_beats_for(project, ref, value),
            )
        )
    order = {one.id: place for place, one in enumerate(project.story.beats)}
    found.sort(
        key=lambda one: (
            order.get(one.beats[0], len(order)) if one.beats else len(order) + 1,
            one.ref,
        )
    )
    return found


def to_review(project: Project) -> int:
    """How many changes are waiting.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    int
        The count.
    """
    return len(pending(project))


def _name_of(ref: str, value: Any) -> str:
    """What to call an object in a list.

    Parameters
    ----------
    ref : str
        Its reference.
    value : object
        The object.

    Returns
    -------
    str
        Its `name`, or its id.
    """
    if isinstance(value, Mapping) and value.get("name"):
        return str(value["name"])
    return ref.partition("/")[2]


def _noun_of(collection: str, value: Any) -> str:
    """What kind of thing an object is, in a word.

    Parameters
    ----------
    collection : str
        Its collection.
    value : object
        The object.

    Returns
    -------
    str
        `place`, `character`, `item`, ... from the wizard's own flows.
    """
    from mace.wizard.flows import FLOWS  # noqa: PLC0415 — heavy, and optional

    if collection == "entities" and isinstance(value, Mapping):
        kind = value.get("kind")
        if kind == "actor":
            return "character"
        if kind == "item":
            return "item"
    if collection == PACK_REF.partition("/")[0]:
        return "manifest"
    flow = FLOWS.get(collection)
    return flow.noun if flow is not None else collection


def _beats_for(project: Project, ref: str, value: Any) -> tuple[str, ...]:
    """Which beats an object serves.

    Through a beat's `realizedBy`, or through a stub the object became that
    a beat's title or notes mention (`stub:<id>` or the stub's name).

    Parameters
    ----------
    project : Project
        The open pack.
    ref : str
        The object's reference.
    value : object
        The object.

    Returns
    -------
    tuple of str
        Beat ids, in story order.
    """
    story = project.story
    stubs = [one for one in story.stubs if one.becomes == ref]
    found: list[str] = []
    for beat in story.beats:
        text = f"{beat.title} {beat.notes}".lower()
        if ref in beat.realized_by or any(
            f"stub:{one.id}" in text or one.name.lower() in text for one in stubs
        ):
            found.append(beat.id)
    return tuple(found)


def read_changes(project: Project) -> ChangeLog:
    """Read `.mace/changes.yml`, leniently.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    ChangeLog
        The log; empty when there is none or it will not read.
    """
    path = project.root / CHANGES_PATH
    text = path.read_text() if path.is_file() else None
    return read_log(text)[0]


def _write_log(project: Project, log: ChangeLog) -> None:
    """Write `.mace/changes.yml`.

    Parameters
    ----------
    project : Project
        The open pack.
    log : ChangeLog
        What it should hold.
    """
    write_document(project.root / CHANGES_PATH, {CHANGES_KEY: log.authored()})


# ── Accepting and rejecting ────────────────────────────────────────────────


def approve(project: Project, refs: Iterable[str]) -> None:
    """Copy objects, as the project holds them now, into the baseline.

    This is what accepting does, and what saving does for the author's own
    edits. It works object by object: a neighbour in the same file is not
    touched.

    Parameters
    ----------
    project : Project
        The open pack.
    refs : iterable of str
        `collection/id` of each object.
    """
    if not has_baseline(project):
        return
    baseline = _Baseline(project.root)
    working = _working(project)
    for ref in refs:
        if ref == PACK_REF:
            source = project.root / PACK_FILE
            landing = project.root / REVIEWED_PATH / PACK_FILE
            if source.is_file():
                shutil.copyfile(source, landing)
            continue
        collection = ref.partition("/")[0]
        if collection != GAME_KEY and (
            collection not in COLLECTION_MODELS or collection in UNMODELLED_COLLECTIONS
        ):
            continue
        now = working.get(ref)
        if now is None:
            baseline.remove(ref)
        else:
            baseline.put(ref, now[0], now[1])
    baseline.save()


def accept(project: Project, refs: Iterable[str]) -> list[str]:
    """Approve some pending changes.

    Parameters
    ----------
    project : Project
        The open pack.
    refs : iterable of str
        `collection/id` of each. Anything not pending is ignored.

    Returns
    -------
    list of str
        The references accepted.
    """
    wanted = set(refs)
    chosen = [one.ref for one in pending(project) if one.ref in wanted]
    approve(project, chosen)
    return chosen


def accept_all(project: Project) -> list[str]:
    """Approve every pending change.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    list of str
        The references accepted.
    """
    return accept(project, [one.ref for one in pending(project)])


def reject(project: Project, refs: Iterable[str], note: str | None = None) -> list[str]:
    """Put the approved version of some objects back.

    An added object is deleted, a removed one is recreated, a changed one gets
    its old value back, all through the project's ordinary write path so the
    comments elsewhere in the file survive. The project is left with unsaved
    changes: the caller saves, as it would after any edit. When a note is
    given it is recorded against each object in `.mace/changes.yml`, and the
    next brief repeats it.

    Parameters
    ----------
    project : Project
        The open pack.
    refs : iterable of str
        `collection/id` of each. Anything not pending is ignored.
    note : str or None
        Why, or what to do instead.

    Returns
    -------
    list of str
        The references rejected.
    """
    wanted = set(refs)
    chosen = [one for one in pending(project) if one.ref in wanted]
    for one in chosen:
        if one.ref == PACK_REF:
            _restore_manifest(project)
        elif one.collection == GAME_KEY:
            if one.before is None:
                project.drop_game()
            else:
                project.set_game(one.before)
        elif one.before is None:
            project.drop(one.collection, one.local_id)
        else:
            project.put(one.collection, one.before)
    if note and note.strip() and chosen:
        log = read_changes(project)
        project_note = tuple(
            Rejection(ref=one.ref, note=note.strip()) for one in chosen
        )
        _write_log(
            project, log.model_copy(update={"rejected": (*log.rejected, *project_note)})
        )
    return [one.ref for one in chosen]


def _restore_manifest(project: Project) -> None:
    """Put the approved `pack.yml` back, on disk, and re-read it.

    Parameters
    ----------
    project : Project
        The open pack.
    """
    shutil.copyfile(project.root / REVIEWED_PATH / PACK_FILE, project.root / PACK_FILE)
    project.manifest = load_pack_manifest(project.root)
    project.reload()


def resolve(project: Project, ref: str, keep: str = "mine") -> None:
    """Answer a collision found by `Project.reload`.

    Parameters
    ----------
    project : Project
        The open pack.
    ref : str
        The object (`collection/id`).
    keep : str
        `mine` or `theirs`.

    Raises
    ------
    ContentError
        If there is no such collision, or `keep` is neither answer.
    """
    project.resolve(ref, keep)


# ── Import (the chat route) ────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class ImportResult:
    """What importing a bundle did.

    Attributes
    ----------
    title : str
        The change set's title.
    summary : str
        Its summary.
    added : tuple of str
        References that were new.
    replaced : tuple of str
        References that existed and were replaced.
    story : tuple of str
        What changed in the story sketch, in words.
    problems : tuple of Problem
        What the validator says about the imported objects. Never blocks.
    """

    title: str
    summary: str
    added: tuple[str, ...]
    replaced: tuple[str, ...]
    story: tuple[str, ...]
    problems: tuple[Problem, ...]

    @property
    def refs(self) -> tuple[str, ...]:
        """Everything written.

        Returns
        -------
        tuple of str
            Added then replaced.
        """
        return (*self.added, *self.replaced)

    def record(self) -> dict[str, Any]:
        """The result as JSON-safe data.

        Returns
        -------
        dict
            Every field, problems as text.
        """
        return {
            "title": self.title,
            "summary": self.summary,
            "added": list(self.added),
            "replaced": list(self.replaced),
            "story": list(self.story),
            "problems": [str(one) for one in self.problems],
        }


def import_bundle(project: Project, text: str) -> ImportResult:
    """Write a chat's bundle into the pack, as Claude Code would have by hand.

    Each object goes through `Project.put`, so new ones land in the file where
    that collection already lives and existing ids are replaced in place. The
    optional `story:` block upserts beats and stubs by id. A change set with
    each object's reason is appended to `.mace/changes.yml`. The files are
    saved, and the imported objects are *not* approved: they show up in
    `pending` with their `why`.

    Problems in what was imported (a reference to something that does not
    exist, a field the models reject) are returned, not raised, because
    projects tolerate content that is still wrong.

    Parameters
    ----------
    project : Project
        The open pack.
    text : str
        The pasted YAML.

    Returns
    -------
    ImportResult
        What was written, and what is wrong with it.

    Raises
    ------
    ContentError
        If it is not a bundle, names a collection that does not exist, repeats
        an object, or the project has unresolved collisions. Nothing is
        written in any of those cases.
    """
    try:
        bundle = read_bundle(text)
    except ValueError as error:
        raise ContentError(f"that is not a bundle of changes: {error}") from error
    if project.collisions:
        raise ContentError(
            "resolve the changes made both here and outside first: "
            + ", ".join(one.ref for one in project.collisions)
        )

    writes: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for collection, objects in bundle.changes.objects.items():
        if collection not in COLLECTION_MODELS or collection in UNMODELLED_COLLECTIONS:
            raise ContentError(f"`{collection}` is not a collection a bundle can write")
        for one in objects:
            ref = ref_of(collection, one.id)
            if not re.fullmatch(KEBAB, one.id):
                raise ContentError(
                    f"`{one.id}` is not a kebab-case id (lowercase words joined by `-`)"
                )
            if ref in seen:
                raise ContentError(f"`{ref}` appears twice in the bundle")
            seen.add(ref)
            body = plain(one.value)
            if str(body.get("id", one.id)) != one.id:
                raise ContentError(f"`{ref}` has a value with a different `id`")
            writes.append(
                (
                    collection,
                    {"id": one.id, **{k: v for k, v in body.items() if k != "id"}},
                )
            )
    if bundle.story is not None and project.story_error:
        raise ContentError(
            f"the story sketch cannot be read ({project.story_error}), so a "
            "bundle with a `story:` block cannot be applied to it"
        )

    added: list[str] = []
    replaced: list[str] = []
    for collection, authored in writes:
        ref = ref_of(collection, authored["id"])
        (
            replaced if project.get(collection, authored["id"]) is not None else added
        ).append(ref)
        project.put(collection, authored)
    # Written by someone else, so not the author's own edit: leaving these in
    # `authored` would have the save below approve them.
    project.authored -= seen

    story = project.story
    notes: list[str] = []
    if bundle.story is not None:
        given = bundle.story
        if given.pitch is not None and given.pitch != story.pitch:
            story = story.say(pitch=given.pitch)
            notes.append("pitch")
        if given.goal is not None and given.goal != story.goal:
            story = story.say(goal=given.goal)
            notes.append("goal")
        for beat in given.beats:
            fresh = "new" if story.beat(beat.id) is None else "updated"
            notes.append(f"{fresh} beat `{beat.id}`")
            story = story.with_beat(beat)
        for stub in given.stubs:
            fresh = "new" if story.stub(stub.id) is None else "updated"
            notes.append(f"{fresh} stub `{stub.id}`")
            story = story.with_stub(stub)
        project.tell(story)

    project.save()
    log = read_changes(project)
    _write_log(
        project, log.model_copy(update={"sets": (*log.sets, bundle.change_set())})
    )

    problems = tuple(
        one
        for one in project.report().problems
        if one.collection is not None
        and ref_of(one.collection, one.object_id or "") in seen
    )
    return ImportResult(
        title=bundle.changes.title,
        summary=bundle.changes.summary,
        added=tuple(added),
        replaced=tuple(replaced),
        story=tuple(notes),
        problems=problems,
    )
