"""What Claude changed and why: `.mace/changes.yml`, and the chat bundle.

Both are **authoring metadata**, like `.mace/story.yml` (see
`mace.wizard.story`): a player can never observe them, `mace validate` never
reads them, and a game ships without them. They exist for the review that
follows a draft (docs/decisions/0012-claude-as-collaborator.md).

Two shapes live here.

`ChangeLog` is `.mace/changes.yml`: a record, one *change set* per piece of
work, of what was added or altered and the reason for each object. Claude Code
appends to it as it writes files; importing a bundle appends to it too. The
review screen reads it to put a `why` beside each change, and writes
`rejected` — the author's notes on drafts they turned down, which go into the
next brief.

`Bundle` is what a chat that cannot touch the disk hands back: one YAML
document the author pastes in. It carries the objects themselves, so importing
it does what Claude Code would have done by hand and then records the same
change set.

`read_log` is lenient — a hand-edited file that does not parse must not stop a
brief from being made.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import yaml
from pydantic import Field, ValidationError

from mace.model.base import ContentModel
from mace.wizard.story import KEBAB, REFERENCE, Beat, Stub

__all__ = [
    "CHANGES_KEY",
    "CHANGES_PATH",
    "FORMAT_VERSION",
    "Bundle",
    "BundleChanges",
    "BundleObject",
    "BundleStory",
    "ChangeLog",
    "ChangeSet",
    "ChangedObject",
    "Rejection",
    "read_bundle",
    "read_log",
]

#: The log's own version, so a later wizard can migrate an older one.
FORMAT_VERSION = 1

#: Where the log lives, relative to the pack root.
CHANGES_PATH = ".mace/changes.yml"

#: The key the log's body sits under in `.mace/changes.yml`.
CHANGES_KEY = "changeLog"


class ChangedObject(ContentModel):
    """One object a change set added or altered.

    Attributes
    ----------
    ref : str
        `collection/id` — `locations/drowned-chapel`.
    why : str
        The reason it exists or was changed, in a sentence an author can read
        in the review beside the object.
    """

    ref: str = Field(json_schema_extra={"pattern": REFERENCE})
    why: str


class ChangeSet(ContentModel):
    """One piece of work: a title, a summary, and what it touched.

    Attributes
    ----------
    title : str
        What it was, in a few words — "First act: the river crossing".
    summary : str
        A sentence or two on what it does for the story.
    objects : tuple of ChangedObject
        Every object it added or altered, each with a reason.
    """

    title: str
    summary: str = ""
    objects: tuple[ChangedObject, ...] = ()


class Rejection(ContentModel):
    """A draft the author turned down, and what they want instead.

    Written by the review screen, never by Claude. The brief repeats these so
    the next draft hears them without the author explaining twice.

    Attributes
    ----------
    ref : str
        `collection/id` of the object rejected.
    note : str
        What was wrong, or what to do instead — "make the ferryman greedier".
    """

    ref: str = Field(json_schema_extra={"pattern": REFERENCE})
    note: str = ""


class ChangeLog(ContentModel):
    """The contents of `.mace/changes.yml`, under its `changeLog:` key.

    Attributes
    ----------
    format_version : int
        The file format.
    sets : tuple of ChangeSet
        Each piece of work, oldest first. Claude appends one per delivery.
    rejected : tuple of Rejection
        The author's notes on rejected drafts. Claude reads these (through the
        brief) and never edits them.
    """

    format_version: int = FORMAT_VERSION
    sets: tuple[ChangeSet, ...] = ()
    rejected: tuple[Rejection, ...] = ()


class BundleObject(ContentModel):
    """One object in a chat bundle.

    Attributes
    ----------
    id : str
        Kebab-case local id, written into the object as its `id`.
    why : str
        The reason, recorded in `.mace/changes.yml`.
    value : mapping
        The object, exactly as it would be written in a pack file, minus the
        `id` (which is the key above).
    """

    id: str = Field(json_schema_extra={"pattern": KEBAB})
    why: str
    value: Mapping[str, Any] = Field(default_factory=dict)


class BundleStory(ContentModel):
    """Updates to the story sketch that ride along with a bundle.

    Beats and stubs are matched by id: a new id is added, an existing one is
    replaced. This is how a bundle sets `becomes` on a stub it made real and
    `realizedBy` on a beat it carried out.

    Attributes
    ----------
    pitch : str or None
        A new pitch, or None to leave it.
    goal : str or None
        A new goal, or None to leave it.
    beats : tuple of Beat
        Beats added or replaced.
    stubs : tuple of Stub
        Stubs added or replaced.
    """

    pitch: str | None = None
    goal: str | None = None
    beats: tuple[Beat, ...] = ()
    stubs: tuple[Stub, ...] = ()


class BundleChanges(ContentModel):
    """The `changes:` body of a bundle.

    Attributes
    ----------
    title : str
        What this delivery is.
    summary : str
        A sentence or two on what it does for the story.
    objects : mapping
        Collection name (`entities`, `locations`, ...) to the objects for it.
    """

    title: str
    summary: str = ""
    objects: Mapping[str, tuple[BundleObject, ...]] = Field(default_factory=dict)


class Bundle(ContentModel):
    """A chat's answer: one YAML document the author pastes into *Import changes*.

    Attributes
    ----------
    changes : BundleChanges
        The objects, with a title, a summary and a reason for each.
    story : BundleStory or None
        Optional updates to the story sketch.
    """

    changes: BundleChanges
    story: BundleStory | None = None

    def change_set(self) -> ChangeSet:
        """The record importing this bundle leaves in `.mace/changes.yml`.

        Returns
        -------
        ChangeSet
            Title, summary, and one entry per object.
        """
        return ChangeSet(
            title=self.changes.title,
            summary=self.changes.summary,
            objects=tuple(
                ChangedObject(ref=f"{collection}/{one.id}", why=one.why)
                for collection, objects in self.changes.objects.items()
                for one in objects
            ),
        )


def read_log(text: str | None) -> tuple[ChangeLog, str | None]:
    """Read `.mace/changes.yml`, tolerating a file that is wrong.

    Parameters
    ----------
    text : str or None
        The file's text, or None when there is no file.

    Returns
    -------
    tuple of (ChangeLog, str or None)
        The log (empty when there is none or it would not read) and why it
        would not read, when it would not.
    """
    if not text or not text.strip():
        return ChangeLog(), None
    try:
        document = yaml.safe_load(text)
        body = document.get(CHANGES_KEY) if isinstance(document, Mapping) else None
        if body is None:
            return ChangeLog(), None
        return ChangeLog.model_validate(body), None
    except (yaml.YAMLError, ValidationError, ValueError) as error:
        return ChangeLog(), str(error).splitlines()[0]


def read_bundle(text: str) -> Bundle:
    """Parse a pasted bundle.

    Parameters
    ----------
    text : str
        The YAML a chat answered with.

    Returns
    -------
    Bundle
        The bundle.

    Raises
    ------
    ValueError
        If it is not YAML, or not a bundle. The message says where.
    """
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"that is not YAML: {error}") from error
    try:
        return Bundle.model_validate(document)
    except ValidationError as error:
        raise ValueError(str(error)) from error
