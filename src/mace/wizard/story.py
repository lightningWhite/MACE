"""The story layer: what an author means to build, kept beside what they have built.

`.mace/story.yml` holds the plan — a pitch, a goal, the beats that lead to it,
and stubs for the people and things those beats need that do not exist yet. It
is **authoring metadata**, like `project.yml` (see `mace.wizard.notes`): a
player can never observe it, `mace validate` never reads it, and a game ships
without it. What it is for is the order authors actually work in, which is
rarely "write every location, then every character". See
docs/decisions/0011-story-first-authoring.md.

Three rules from that decision shape this module.

**Wrong is tolerated.** A beat that follows a beat that does not exist, a cycle
in `after`, a stub nobody has made: the story still loads, and each is a
problem on the wizard's list (`problems`), never a refusal. A plan is allowed
to be unfinished — that is what a plan is.

**A stub becomes a real object the first time something points at it.**
Pickers offer unmade stubs as `stub:ferryman`; the moment a step writes that
value, `realize` makes the real character through the very same path the
"new character" button uses, remembers it in `becomes`, and the content gets
the real id. Content never contains `stub:`.

**Everything here is pure data in, data out.** A `Story` is frozen; each edit
returns a new one, so the terminal and the browser share the logic and the
tests need no disk.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Literal

from pydantic import Field

from mace.content.discovery import TOOLING_DIR
from mace.content.validation import Problem, Severity
from mace.model.base import ContentModel

if TYPE_CHECKING:  # pragma: no cover — import cycles, types only
    from mace.wizard.dependencies import Analysis
    from mace.wizard.project import Project

__all__ = [
    "FORMAT_VERSION",
    "KEBAB",
    "REFERENCE",
    "STORY_KEY",
    "STORY_PATH",
    "STUB_PREFIX",
    "Beat",
    "Story",
    "Stub",
    "StubKind",
    "apply_edit",
    "chart_join",
    "problems",
    "realize",
    "realize_stubs",
    "stub_home",
    "stub_kinds_for",
    "summary",
]

#: The sidecar's own version, so a later wizard can migrate an older one.
FORMAT_VERSION = 1

#: Where the story lives, relative to the pack root.
STORY_PATH = f"{TOOLING_DIR}/story.yml"

#: The key the story's body sits under.
STORY_KEY = "story"

#: What a picker's value starts with when it stands for an unmade stub.
STUB_PREFIX = "stub:"

#: What an id looks like. Held in the JSON Schema only: a model that refused a
#: badly-spelled id would refuse the whole story over one beat, and a story is
#: allowed to be wrong (`problems` says so instead).
KEBAB = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"

#: What a link to content looks like: `collection/id`, the id qualified when it
#: belongs to a library. Schema-only, for the same reason.
REFERENCE = r"^[A-Za-z]+/[a-z0-9][a-z0-9:.-]*$"

StubKind = Literal["character", "item", "place", "quest", "flag"]

#: Where each kind of stub becomes real: the collection, and the task-list
#: section whose fixed fields it takes (`characters` means `kind: actor`).
_HOMES: dict[str, tuple[str, str | None]] = {
    "character": ("entities", "characters"),
    "item": ("entities", "items"),
    "place": ("locations", None),
    "quest": ("quests", None),
}


class Beat(ContentModel):
    """One thing that happens on the way to the goal.

    Attributes
    ----------
    id : str
        Kebab-case, unique in the story.
    title : str
        What the player does or what happens, in the author's words —
        "cross the river".
    notes : str
        Whatever the author wants to remember about it.
    after : tuple of str
        Ids of the beats that must come first. Planning backwards fills this
        in: asking what the player needs before a beat makes a new beat that
        this one lists here.
    realized_by : tuple of str
        The content that makes it real, as `collection/id` — a scene, a
        quest, a location. A beat with none is a promise, not yet kept.
    """

    id: str = Field(json_schema_extra={"pattern": KEBAB})
    title: str
    notes: str = ""
    after: tuple[str, ...] = Field(
        default=(),
        json_schema_extra={"items": {"type": "string", "pattern": KEBAB}},
    )
    realized_by: tuple[str, ...] = Field(
        default=(),
        json_schema_extra={"items": {"type": "string", "pattern": REFERENCE}},
    )


class Stub(ContentModel):
    """Something the story needs that nobody has made yet.

    Attributes
    ----------
    id : str
        Kebab-case, unique among stubs. This is what a picker offers as
        `stub:<id>`.
    kind : str
        `character`, `item`, `place`, `quest` or `flag` — which pickers offer
        it, and what it becomes.
    name : str
        What it is called. Becomes the real object's `name`, and its id.
    notes : str
        What the author knows about it so far. Carried to the real object's
        authoring note when it is made.
    becomes : str or None
        Once made, the real object, as `collection/id`. A stub with this set
        is no longer offered.
    """

    id: str = Field(json_schema_extra={"pattern": KEBAB})
    kind: StubKind
    name: str
    notes: str = ""
    becomes: str | None = Field(default=None, json_schema_extra={"pattern": REFERENCE})


class Story(ContentModel):
    """The contents of `.mace/story.yml`, under its `story:` key.

    Attributes
    ----------
    format_version : int
        The sidecar format.
    pitch : str
        The game in a few sentences. Read by authors, and by a collaborator
        who is asked to help — it is what makes "make me a ferryman" make
        sense.
    goal : str
        What winning is, in words. The game's real `winConditions` are
        content; this is the intention they have to live up to.
    beats : tuple of Beat
        The plan, in the order the author thought of it.
    stubs : tuple of Stub
        What the plan needs that does not exist yet.
    notes : str
        Things the author has decided that no beat or stub holds: what the
        world does while the player dawdles, what losing costs. The Creator's
        Guide writes here, a line per answer.
    """

    format_version: int = FORMAT_VERSION
    pitch: str = ""
    goal: str = ""
    notes: str = ""
    beats: tuple[Beat, ...] = ()
    stubs: tuple[Stub, ...] = ()

    # ── Reading ───────────────────────────────────────────────────────────

    @property
    def empty(self) -> bool:
        """Whether there is nothing here at all.

        Returns
        -------
        bool
            True for a story nobody has started.
        """
        return not (self.pitch or self.goal or self.notes or self.beats or self.stubs)

    def beat(self, beat_id: str) -> Beat | None:
        """Look a beat up.

        Parameters
        ----------
        beat_id : str
            Its id.

        Returns
        -------
        Beat or None
            The beat, or None.
        """
        return next((one for one in self.beats if one.id == beat_id), None)

    def stub(self, stub_id: str) -> Stub | None:
        """Look a stub up.

        Parameters
        ----------
        stub_id : str
            Its id.

        Returns
        -------
        Stub or None
            The stub, or None.
        """
        return next((one for one in self.stubs if one.id == stub_id), None)

    def unrealized(self) -> tuple[Stub, ...]:
        """The stubs nobody has made yet.

        Returns
        -------
        tuple of Stub
            Those with no `becomes`, in order.
        """
        return tuple(one for one in self.stubs if not one.becomes)

    def tree(self) -> tuple[tuple[int, Beat], ...]:
        """The beats as an indented tree, by `after`.

        A beat sits beneath the first beat it follows; beats that follow
        nothing are roots. Each appears once, so a beat that follows two shows
        under the first and a cycle cannot loop — the members of one are
        listed at the end as roots, where the author will see them.

        Returns
        -------
        tuple of (int, Beat)
            Depth and beat, in display order.
        """
        known = {one.id for one in self.beats}
        children: dict[str, list[Beat]] = {}
        roots: list[Beat] = []
        for one in self.beats:
            parent = next((p for p in one.after if p in known and p != one.id), None)
            if parent is None:
                roots.append(one)
            else:
                children.setdefault(parent, []).append(one)

        shown: list[tuple[int, Beat]] = []
        seen: set[str] = set()

        def walk(one: Beat, depth: int) -> None:
            if one.id in seen:
                return
            seen.add(one.id)
            shown.append((depth, one))
            for child in children.get(one.id, ()):
                walk(child, depth + 1)

        for one in roots:
            walk(one, 0)
        for one in self.beats:
            walk(one, 0)
        return tuple(shown)

    # ── Editing: each returns a new story ─────────────────────────────────

    def say(
        self,
        *,
        pitch: str | None = None,
        goal: str | None = None,
        notes: str | None = None,
    ) -> Story:
        """Change the pitch, the goal and/or the notes.

        Parameters
        ----------
        pitch : str or None
            The new pitch, or None to leave it.
        goal : str or None
            The new goal, or None to leave it.
        notes : str or None
            The new notes, or None to leave them.

        Returns
        -------
        Story
            The edited story.
        """
        return self.model_copy(
            update={
                "pitch": self.pitch if pitch is None else pitch.strip(),
                "goal": self.goal if goal is None else goal.strip(),
                "notes": self.notes if notes is None else notes.strip(),
            }
        )

    def with_beat(self, beat: Beat) -> Story:
        """Add a beat, or replace the one with its id.

        Parameters
        ----------
        beat : Beat
            The beat.

        Returns
        -------
        Story
            The edited story.
        """
        if self.beat(beat.id) is None:
            return self.model_copy(update={"beats": (*self.beats, beat)})
        return self.model_copy(
            update={
                "beats": tuple(beat if one.id == beat.id else one for one in self.beats)
            }
        )

    def without_beat(self, beat_id: str) -> Story:
        """Remove a beat, and stop any other beat following it.

        Parameters
        ----------
        beat_id : str
            The beat.

        Returns
        -------
        Story
            The edited story.
        """
        return self.model_copy(
            update={
                "beats": tuple(
                    one.model_copy(
                        update={"after": tuple(a for a in one.after if a != beat_id)}
                    )
                    for one in self.beats
                    if one.id != beat_id
                )
            }
        )

    def with_stub(self, stub: Stub) -> Story:
        """Add a stub, or replace the one with its id.

        Parameters
        ----------
        stub : Stub
            The stub.

        Returns
        -------
        Story
            The edited story.
        """
        if self.stub(stub.id) is None:
            return self.model_copy(update={"stubs": (*self.stubs, stub)})
        return self.model_copy(
            update={
                "stubs": tuple(stub if one.id == stub.id else one for one in self.stubs)
            }
        )

    def without_stub(self, stub_id: str) -> Story:
        """Remove a stub.

        Parameters
        ----------
        stub_id : str
            The stub.

        Returns
        -------
        Story
            The edited story.
        """
        return self.model_copy(
            update={"stubs": tuple(one for one in self.stubs if one.id != stub_id)}
        )

    def fresh_beat_id(self, title: str) -> str:
        """An id for a new beat that no other beat has.

        Parameters
        ----------
        title : str
            What the beat is called.

        Returns
        -------
        str
            `cross-the-river`, or `cross-the-river-2` when that is taken.
        """
        return _fresh(slug(title), {one.id for one in self.beats})

    def fresh_stub_id(self, name: str) -> str:
        """An id for a new stub that no other stub has.

        Parameters
        ----------
        name : str
            What the stub is called.

        Returns
        -------
        str
            `ferryman`, or `ferryman-2` when that is taken.
        """
        return _fresh(slug(name), {one.id for one in self.stubs})

    def authored(self) -> Any:
        """Render as the author would have written it.

        Returns
        -------
        object
            The mapping that goes under `story:`. The version is always
            written, so a later wizard can tell what it is reading.
        """
        rendered = super().authored()
        return {"formatVersion": self.format_version, **rendered}


def slug(text: str) -> str:
    """Turn words into a kebab-case id.

    The same rule `mace.wizard.flow.slug` uses for content, restated here
    because `flow` imports the project and the project imports this.

    Parameters
    ----------
    text : str
        What the author typed.

    Returns
    -------
    str
        `the-old-bridge`.
    """
    kept = [one.lower() if one.isalnum() else "-" for one in text]
    return "-".join(part for part in "".join(kept).split("-") if part) or "untitled"


def _fresh(base: str, taken: set[str]) -> str:
    """Make an id unique by numbering it.

    Parameters
    ----------
    base : str
        The id to start from.
    taken : set of str
        The ids in use.

    Returns
    -------
    str
        `base`, or `base-2`, `base-3`...
    """
    candidate, number = base, 2
    while candidate in taken:
        candidate = f"{base}-{number}"
        number += 1
    return candidate


# ── Stubs, offered and made real ──────────────────────────────────────────


def stub_home(kind: str) -> tuple[str, str | None] | None:
    """Where a kind of stub becomes real.

    Parameters
    ----------
    kind : str
        The stub's kind.

    Returns
    -------
    tuple or None
        The collection and the task-list section that fixes its fields, or
        None for a kind with no object to make (`flag`).
    """
    return _HOMES.get(kind)


def stub_kinds_for(collection: str, where: Mapping[str, Any]) -> frozenset[str]:
    """Which stub kinds a picker over this collection should offer.

    Parameters
    ----------
    collection : str
        What the picker lists.
    where : mapping
        Its filters. `{"kind": "item"}` wants item stubs only; no filter on
        `entities` wants either kind.

    Returns
    -------
    frozenset of str
        The kinds. Empty when no stub could fill this picker.
    """
    if collection == "locations":
        return frozenset({"place"})
    if collection == "quests":
        return frozenset({"quest"})
    if collection != "entities":
        return frozenset()
    wanted = where.get("kind")
    if wanted is None:
        return frozenset({"character", "item"})
    allowed = wanted if isinstance(wanted, tuple | list | set) else (wanted,)
    return frozenset(
        {"actor": "character", "item": "item"}[one]
        for one in allowed
        if one in {"actor", "item"}
    )


def realize(project: Project, stub_id: str) -> str:
    """Make a stub real, through the same path as a new object.

    The real object is made by `Studio.create`, which is what both the web
    form and the terminal's "new" use, so a character born from a stub has
    the same starter stats as one made on purpose. The stub's notes become
    the new object's authoring note, and its `becomes` is set so nothing
    offers it again.

    A stub whose real object already exists — the author made it by hand in
    the meantime — is linked rather than duplicated.

    Parameters
    ----------
    project : Project
        The open pack.
    stub_id : str
        Which stub.

    Returns
    -------
    str
        The real object's reference, `collection/id`.

    Raises
    ------
    KeyError
        If there is no such stub.
    ValueError
        If the stub's kind has nothing to make (`flag`).
    """
    from mace.wizard.notes import Note
    from mace.wizard.studio import Studio

    stub = project.story.stub(stub_id)
    if stub is None:
        raise KeyError(f"no stub `{stub_id}`")
    if stub.becomes:
        return stub.becomes
    home = stub_home(stub.kind)
    if home is None:
        raise ValueError(f"a `{stub.kind}` stub has no object to make")
    collection, section = home

    local_id = slug(stub.name)
    made_here = project.get(collection, local_id) is None
    if made_here:
        local_id = Studio(project).create(collection, stub.name, section=section)
    reference = f"{collection}/{local_id}"

    if made_here and stub.notes:
        notes = project.notes
        project.remember(
            notes.model_copy(
                update={"notes": (*notes.notes, Note(about=reference, text=stub.notes))}
            )
        )
    project.tell(
        project.story.with_stub(stub.model_copy(update={"becomes": reference}))
    )
    return reference


def realize_stubs(project: Project, value: Any) -> Any:
    """Replace every `stub:<id>` in an answer with the real thing's id.

    Walks the shapes an answer takes — a string, a list, a mapping, a repeat
    entry — and swaps only a string that is *exactly* an offered stub. A stub
    already made resolves to the object it became, so a stale picker still
    writes something real. Anything else, including a `stub:` for a stub that
    does not exist, passes through untouched.

    Parameters
    ----------
    project : Project
        The open pack.
    value : object
        The authored answer.

    Returns
    -------
    object
        The same answer with real ids in it.
    """
    if isinstance(value, str):
        if not value.startswith(STUB_PREFIX) or not project.story.stubs:
            return value
        stub = project.story.stub(value.removeprefix(STUB_PREFIX))
        if stub is None or stub_home(stub.kind) is None:
            return value
        reference = stub.becomes or realize(project, stub.id)
        return reference.partition("/")[2]
    if not project.story.stubs:
        return value
    if isinstance(value, Mapping):
        swapped = {key: realize_stubs(project, one) for key, one in value.items()}
        # Hand back the original when nothing changed: an authored mapping may
        # be a round-trip document whose comments a rebuilt dict would drop.
        same = all(swapped[key] is one for key, one in value.items())
        return value if same else swapped
    if isinstance(value, list | tuple):
        swapped_list = [realize_stubs(project, one) for one in value]
        same = all(a is b for a, b in zip(swapped_list, value, strict=True))
        return value if same else swapped_list
    return value


# ── Problems ──────────────────────────────────────────────────────────────


def problems(project: Project) -> list[Problem]:
    """What is unfinished or wrong in the story.

    Notes for what is merely not done yet — an unmade stub, a beat nothing
    realizes, a link to content that is gone — and warnings for what is
    broken: a beat that follows a beat that is not there, or a cycle. None of
    these is a content error, so none is ever raised by `mace validate`; they
    appear on the wizard's problem list only.

    Parameters
    ----------
    project : Project
        The open pack.

    Returns
    -------
    list of Problem
        Beat problems in beat order, then stub problems.
    """
    from mace.wizard.query import Catalog

    story = project.story
    pack = project.manifest.id
    found: list[Problem] = []

    def add(severity: Severity, message: str, object_id: str, field: str) -> None:
        found.append(Problem(severity, message, pack, None, "story", object_id, field))

    if project.story_error:
        add(
            Severity.WARNING,
            f"`{STORY_PATH}` could not be read ({project.story_error}); "
            "it is left as it is and edits to the story will not be saved",
            "story",
            "",
        )

    known = {one.id for one in story.beats}
    catalog = Catalog(project)
    for beat in story.beats:
        label = f"“{beat.title}”"
        for before in beat.after:
            if before not in known:
                add(
                    Severity.WARNING,
                    f"the beat {label} comes after `{before}`, which is not a beat",
                    beat.id,
                    "after",
                )
        if beat.id in _in_cycles(story):
            add(
                Severity.WARNING,
                f"the beat {label} is part of a loop: it ends up coming after itself",
                beat.id,
                "after",
            )
        if not beat.realized_by:
            add(
                Severity.NOTE,
                f"the beat {label} is not built yet — "
                "nothing in the game makes it happen",
                beat.id,
                "realizedBy",
            )
        for ref in beat.realized_by:
            collection, _, local = ref.partition("/")
            if not catalog.exists(local, collection):
                add(
                    Severity.NOTE,
                    f"the beat {label} points at `{ref}`, which is not there",
                    beat.id,
                    "realizedBy",
                )

    for stub in story.unrealized():
        add(
            Severity.NOTE,
            f"the {stub.kind} “{stub.name}” is planned but not made yet",
            stub.id,
            "becomes",
        )
    return found


def _in_cycles(story: Story) -> set[str]:
    """Which beats can reach themselves by following `after`.

    Parameters
    ----------
    story : Story
        The story.

    Returns
    -------
    set of str
        Ids of the beats on some loop.
    """
    after = {one.id: [a for a in one.after] for one in story.beats}
    looping: set[str] = set()
    for start in after:
        stack = list(after[start])
        seen: set[str] = set()
        while stack:
            here = stack.pop()
            if here == start:
                looping.add(start)
                break
            if here in seen or here not in after:
                continue
            seen.add(here)
            stack.extend(after[here])
    return looping


# ── Summaries and the chart join ──────────────────────────────────────────


def summary(story: Story) -> str:
    """The Story row of the task list, in a line.

    Parameters
    ----------
    story : Story
        The story.

    Returns
    -------
    str
        `3 beats, 2 not built · 4 stubs, 1 made`, or `nothing yet`.
    """
    if story.empty:
        return "nothing yet"
    parts = []
    if story.beats:
        count = len(story.beats)
        unbuilt = sum(1 for one in story.beats if not one.realized_by)
        parts.append(f"{count} beat{'s' if count != 1 else ''}, {unbuilt} not built")
    if story.stubs:
        count = len(story.stubs)
        made = count - len(story.unrealized())
        parts.append(f"{count} stub{'s' if count != 1 else ''}, {made} made")
    return " · ".join(parts) or "pitch and goal only"


def chart_join(story: Story, analysis: Analysis | None) -> dict[str, Any]:
    """Lay the plan over the dependency chart, for a chart that draws both.

    The dependency chart (`Analysis.record`) is what the content really needs;
    the story is what the author meant. Joining them says, for each beat, which
    chart nodes make it real, and for each stub which still stand for nothing —
    so a chart can draw the plan as one layer and the build as another and show
    where they meet.

    A beat's `realizedBy` link `collection/id` maps to every chart node whose
    id is about that object: `scene:<pack>:<id>`, `choice:<pack>:<id>:<n>`,
    `stage:<pack>:<id>/<stage>`, `place:<pack>:<id>`, `item:<pack>:<id>`.

    Parameters
    ----------
    story : Story
        The story.
    analysis : Analysis or None
        The dependency reading of the same project, or None when it could not
        be made — every beat then maps to no node.

    Returns
    -------
    dict
        JSON-safe: `beats` (each with `nodes`, the chart node ids it maps to),
        `edges` between beats (from the earlier to the later), and `stubs`.
    """
    nodes = (
        [] if analysis is None else [one["id"] for one in analysis.record()["nodes"]]
    )
    pack = "" if analysis is None else analysis.pack
    beats = []
    for beat in story.beats:
        mapped: list[str] = []
        for ref in beat.realized_by:
            local = ref.partition("/")[2]
            qualified = local if ":" in local else f"{pack}:{local}"
            for node in nodes:
                rest = node.partition(":")[2]
                if (
                    rest == qualified
                    or rest.startswith(f"{qualified}/")
                    or rest.startswith(f"{qualified}:")
                ) and node not in mapped:
                    mapped.append(node)
        beats.append(
            {
                "id": beat.id,
                "title": beat.title,
                "after": list(beat.after),
                "realizedBy": list(beat.realized_by),
                "realized": bool(beat.realized_by),
                "nodes": mapped,
            }
        )
    known = {one.id for one in story.beats}
    return {
        "pitch": story.pitch,
        "goal": story.goal,
        "beats": beats,
        "edges": [
            {"from": before, "to": beat.id}
            for beat in story.beats
            for before in beat.after
            if before in known
        ],
        "stubs": [
            {
                "id": one.id,
                "kind": one.kind,
                "name": one.name,
                "becomes": one.becomes,
            }
            for one in story.stubs
        ],
    }


# ── Edits from a client ───────────────────────────────────────────────────

#: The operations `apply_edit` knows, for a client that sends one at a time.
EDIT_OPS = (
    "say",
    "addBeat",
    "editBeat",
    "removeBeat",
    "addStub",
    "editStub",
    "removeStub",
    "link",
    "unlink",
)


def apply_edit(story: Story, op: str, fields: Mapping[str, Any]) -> Story:
    """Apply one small edit named by a client, and return the new story.

    The terminal's Story screen edits with the `Story` methods directly; the
    browser sends operations, and this is the one place they are turned into
    those same calls.

    Parameters
    ----------
    story : Story
        The story.
    op : str
        One of `EDIT_OPS`: `say` (`pitch`, `goal`, `notes`), `addBeat` (`title`,
        optional `notes`, `after`), `editBeat` (`id`, any of `title`, `notes`,
        `after`), `removeBeat` (`id`), `addStub` (`kind`, `name`, optional
        `notes`), `editStub` (`id`, any of `kind`, `name`, `notes`),
        `removeStub` (`id`), `link` (`id`, `reference`), `unlink` (`id`, and
        optionally the `reference` to drop; none drops them all).
    fields : mapping
        The operation's arguments.

    Returns
    -------
    Story
        The edited story.

    Raises
    ------
    ValueError
        When the operation is unknown or an argument is missing or wrong.
    """

    def text(key: str, *, need: bool = False) -> str | None:
        value = fields.get(key)
        if value is None:
            if need:
                raise ValueError(f"`{key}` is needed")
            return None
        if not isinstance(value, str):
            raise ValueError(f"`{key}` must be text")
        value = value.strip() if key in {"title", "name", "kind"} else value
        if need and not value:
            raise ValueError(f"`{key}` is needed")
        return value

    def texts(key: str) -> tuple[str, ...] | None:
        value = fields.get(key)
        if value is None:
            return None
        if not isinstance(value, list) or not all(isinstance(x, str) for x in value):
            raise ValueError(f"`{key}` must be a list of text")
        return tuple(dict.fromkeys(value))

    def beat_of() -> Beat:
        found = story.beat(text("id", need=True) or "")
        if found is None:
            raise ValueError(f"there is no beat `{fields.get('id')}`")
        return found

    def stub_of() -> Stub:
        found = story.stub(text("id", need=True) or "")
        if found is None:
            raise ValueError(f"there is no stub `{fields.get('id')}`")
        return found

    def kind_of(value: str) -> StubKind:
        from mace.wizard.planning import KIND_WORDS

        kind = KIND_WORDS.get(value.lower())
        if kind is None:
            raise ValueError("a stub is a character, item, place, quest or flag")
        return kind

    if op == "say":
        return story.say(pitch=text("pitch"), goal=text("goal"), notes=text("notes"))
    if op == "addBeat":
        title = text("title", need=True) or ""
        after = texts("after") or ()
        beat = Beat(
            id=story.fresh_beat_id(title),
            title=title,
            notes=text("notes") or "",
            after=after,
        )
        return story.with_beat(beat)
    if op == "editBeat":
        beat = beat_of()
        update: dict[str, Any] = {}
        if (new_title := text("title")) is not None:
            if not new_title:
                raise ValueError("`title` is needed")
            update["title"] = new_title
        if (new_notes := text("notes")) is not None:
            update["notes"] = new_notes
        if (new_after := texts("after")) is not None:
            update["after"] = tuple(one for one in new_after if one != beat.id)
        return story.with_beat(beat.model_copy(update=update))
    if op == "removeBeat":
        return story.without_beat(beat_of().id)
    if op == "addStub":
        name = text("name", need=True) or ""
        stub = Stub(
            id=story.fresh_stub_id(name),
            kind=kind_of(text("kind", need=True) or ""),
            name=name,
            notes=text("notes") or "",
        )
        return story.with_stub(stub)
    if op == "editStub":
        stub = stub_of()
        if stub.becomes:
            raise ValueError(f"it is already {stub.becomes}; edit that one instead")
        update = {}
        if (new_kind := text("kind")) is not None:
            update["kind"] = kind_of(new_kind)
        if (new_name := text("name")) is not None:
            if not new_name:
                raise ValueError("`name` is needed")
            update["name"] = new_name
        if (new_notes := text("notes")) is not None:
            update["notes"] = new_notes
        return story.with_stub(stub.model_copy(update=update))
    if op == "removeStub":
        return story.without_stub(stub_of().id)
    if op == "link":
        beat = beat_of()
        reference = text("reference", need=True) or ""
        if not re.match(REFERENCE, reference):
            raise ValueError("a link looks like `scenes/the-gate`")
        if reference in beat.realized_by:
            return story
        return story.with_beat(
            beat.model_copy(update={"realized_by": (*beat.realized_by, reference)})
        )
    if op == "unlink":
        beat = beat_of()
        dropped = text("reference")
        kept = (
            ()
            if dropped is None
            else tuple(one for one in beat.realized_by if one != dropped)
        )
        return story.with_beat(beat.model_copy(update={"realized_by": kept}))
    raise ValueError(f"`{op}` is not something a story can do")
