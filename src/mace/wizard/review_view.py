"""The Review screen as data: what changed, grouped by the beat it serves.

`mace.wizard.review` knows what a change *is*; this module reads one for a
person. Each side of a change (what the author approved, what is there now) is
given as compact YAML text, and as the wizard's own English where there is
some to give: the object's description lines with their conditions spelled
out, and for what is there now the preview's facts. A changed object also
carries a field-level list of what is different. Nothing here decides
anything; the browser draws it, the way the terminal draws the same changes.

See docs/decisions/0012-claude-as-collaborator.md.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import yaml

from mace.content import ContentError
from mace.wizard import review
from mace.wizard.flows import FLOWS
from mace.wizard.project import GAME_KEY, Collision
from mace.wizard.review import PACK_REF, Change

if TYPE_CHECKING:  # pragma: no cover — types only
    from mace.wizard.studio import Studio

__all__ = ["UNTIED", "collision_view", "compact", "readable", "review_screen"]

#: The heading for changes that serve no beat. Sorted last.
UNTIED = "Not tied to a beat"

#: Longest one-line rendering of a field's value.
WIDTH = 160

#: How each kind of change reads in a label, before the noun.
WORDS = {"added": "new", "changed": "changed", "removed": "removed"}


def compact(value: Any, *, block: bool = False) -> str:
    """A value as compact YAML, for reading.

    Parameters
    ----------
    value : object
        Anything authored.
    block : bool
        Lay mappings out one key per line rather than on one line.

    Returns
    -------
    str
        The text. `(not set)` for None. One line, cut with an ellipsis, unless
        `block`.
    """
    if value is None:
        return "(not set)"
    if not block and isinstance(value, list) and len(value) == 1:
        # A description is a list of one line far more often than not, and
        # `['…']` reads as code to somebody who has never seen YAML.
        if isinstance(value[0], str):
            value = value[0]
    text = yaml.safe_dump(
        value,
        default_flow_style=False if block else True,
        sort_keys=False,
        width=10**6,
    ).strip()
    if text.endswith("\n..."):
        text = text[:-4].strip()
    text = text.removesuffix("...").strip()
    if not block and len(text) > WIDTH:
        return text[: WIDTH - 1] + "…"
    return text


def readable(value: Any, studio: Studio | None = None, field: str | None = None) -> str:
    """A field's value as plain English-ish lines, never as a Python repr.

    A list of strings is one line each; a mapping is `key: value` per line; a
    description is its lines with their conditions spelled out the way the
    preview says them (that needs `studio`; without it the condition is shown
    as it was written).

    Parameters
    ----------
    value : object
        Anything authored.
    studio : Studio or None
        The open pack, for the conditions' English.
    field : str or None
        The field the value belongs to, which decides how a list of mappings
        reads (a `description` is lines of prose with conditions).

    Returns
    -------
    str
        Lines separated by newlines. `(not set)` for None.
    """
    if value is None:
        return "(not set)"
    if field == "description":
        lines = _described(studio, value)
        if lines:
            return "\n".join(
                (
                    line["text"]
                    if line["when"] == "always"
                    else f"{line['text']} (if {line['when']})"
                )
                for line in lines
            )
    return _lines(value)


def _inline(value: Any) -> str:
    """A value that has to sit on one line: after a `key:` or in a list item.

    Parameters
    ----------
    value : object
        Anything authored.

    Returns
    -------
    str
        Scalars as themselves, lists as `a, b, c`, mappings as `k: v; k: v`.
    """
    if value is None:
        return "(not set)"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return "; ".join(f"{key}: {_inline(inner)}" for key, inner in value.items())
    if isinstance(value, Sequence):
        return ", ".join(_inline(inner) for inner in value)
    return str(value)


def _lines(value: Any) -> str:
    """The multi-line reading of a value; see `readable`.

    Parameters
    ----------
    value : object
        Anything authored.

    Returns
    -------
    str
        Lines separated by newlines.
    """
    if isinstance(value, Mapping):
        return "\n".join(f"{key}: {_inline(inner)}" for key, inner in value.items())
    if isinstance(value, Sequence) and not isinstance(value, str):
        return "\n".join(_inline(item) for item in value)
    return _inline(value)


def review_screen(studio: Studio) -> dict[str, Any]:
    """Everything waiting for review, grouped for the screen.

    Parameters
    ----------
    studio : Studio
        The open pack.

    Returns
    -------
    dict
        `count`, `changed` (every reference, for the chart to mark) and
        `groups`: one per beat in story order, then `Not tied to a beat`,
        each `{beat, title, changes}`. A change is the `Change` record
        (without its raw before and after) plus `label` (`new place`),
        `diff` (`[{field, was, now}]` for a changed object), and `was` /
        `now`, each `{text, reads, facts}` or None.
    """
    project = studio.project
    changes = review.pending(project)
    titles = {one.id: one.title for one in project.story.beats}
    loaded = project.compile() if changes else None
    groups: list[dict[str, Any]] = []
    for one in changes:
        beat = one.beats[0] if one.beats else None
        if not groups or groups[-1]["beat"] != beat:
            groups.append(
                {
                    "beat": beat,
                    "title": titles.get(beat, beat) if beat else UNTIED,
                    "changes": [],
                }
            )
        groups[-1]["changes"].append(_one(studio, one, loaded))
    return {
        "count": len(changes),
        "changed": [one.ref for one in changes],
        "groups": groups,
    }


def _one(studio: Studio, change: Change, loaded: Any) -> dict[str, Any]:
    """One change, rendered.

    Parameters
    ----------
    studio : Studio
        The open pack.
    change : Change
        The change.
    loaded : Loaded or None
        The compiled pack, built once for the whole screen.

    Returns
    -------
    dict
        See `review_screen`.
    """
    record = change.record()
    record.pop("before")
    record.pop("after")
    return {
        **record,
        "label": f"{WORDS[change.kind]} {change.noun}",
        "editable": _editable(change),
        "diff": _diff(change, studio),
        "was": _side(studio, change, change.before, None),
        "now": _side(studio, change, change.after, loaded),
    }


def _editable(change: Change) -> bool:
    """Whether the object has an ordinary editor to open.

    Parameters
    ----------
    change : Change
        The change.

    Returns
    -------
    bool
        False for the manifest, a removed object, and a collection nothing
        authors yet.
    """
    if change.ref == PACK_REF or change.kind == "removed":
        return False
    return change.collection == GAME_KEY or change.collection in FLOWS


def collision_view(one: Collision, studio: Studio | None = None) -> dict[str, Any]:
    """A collision, with both versions given for reading.

    Parameters
    ----------
    one : Collision
        An object changed both here and outside the wizard.
    studio : Studio or None
        The open pack, for the English of a description's conditions.

    Returns
    -------
    dict
        The collision's `ref`, `mine` and `theirs`, plus `mineText` and
        `theirsText` (YAML, or `(deleted)`) and `fields`, the
        `{field, mine, theirs}` that differ when both versions exist.
    """
    both = isinstance(one.mine, Mapping) and isinstance(one.theirs, Mapping)
    fields = []
    if both:
        mine, theirs = one.mine, one.theirs
        fields = [
            {
                "field": str(key),
                "mine": readable(mine.get(key), studio, str(key)),
                "theirs": readable(theirs.get(key), studio, str(key)),
            }
            for key in [*mine, *(k for k in theirs if k not in mine)]
            if mine.get(key) != theirs.get(key)
        ]
    return {
        **one.record(),
        "mineText": "(deleted)" if one.mine is None else compact(one.mine, block=True),
        "theirsText": (
            "(deleted)" if one.theirs is None else compact(one.theirs, block=True)
        ),
        "fields": fields,
    }


def _diff(change: Change, studio: Studio) -> list[dict[str, str]]:
    """What differs between the two versions of a changed object.

    Parameters
    ----------
    change : Change
        The change.
    studio : Studio
        The open pack, for the English of conditions.

    Returns
    -------
    list of dict
        `{field, was, now}` per field that differs, each value read as lines
        (`readable`), never as a repr.
        Empty unless the object was changed.
    """
    if change.kind != "changed":
        return []
    before, after = change.before or {}, change.after or {}
    return [
        {
            "field": str(key),
            "was": readable(before.get(key), studio, str(key)),
            "now": readable(after.get(key), studio, str(key)),
        }
        for key in [*before, *(k for k in after if k not in before)]
        if before.get(key) != after.get(key)
    ]


def _side(
    studio: Studio, change: Change, value: Mapping[str, Any] | None, loaded: Any
) -> dict[str, Any] | None:
    """One version of an object, for reading.

    Parameters
    ----------
    studio : Studio
        The open pack, for its English.
    change : Change
        The change the version belongs to.
    value : mapping or None
        The version as authored; None where there was none.
    loaded : Loaded or None
        The compiled pack when this is the version in the project, so its
        preview can say what the engine will make of it. None for an
        approved version, which is read from its own description.

    Returns
    -------
    dict or None
        `text` (YAML), `reads` (`[{text, when}]`) and `facts`
        (`[{label, value}]`), or None where there was no such version.
    """
    if value is None:
        return None
    body = {k: v for k, v in value.items() if k != "id"}
    reads: list[dict[str, str]] = []
    facts: list[dict[str, str]] = []
    if loaded is not None and change.collection in FLOWS:
        try:
            shown = studio.preview(change.collection, change.local_id, loaded)
        except (ContentError, KeyError):  # pragma: no cover — defensive
            shown = None
        if shown is not None and shown["built"]:
            reads = [
                {"text": str(line["text"]), "when": str(line["when"])}
                for line in shown["lines"]
            ]
            facts = [
                {"label": str(fact["label"]), "value": str(fact["value"])}
                for fact in shown["facts"][:6]
            ]
    if not reads:
        reads = _described(studio, value.get("description"))
    return {"text": compact(body, block=True), "reads": reads, "facts": facts}


def _described(studio: Studio | None, description: Any) -> list[dict[str, str]]:
    """Read a raw `description` field in English.

    Parameters
    ----------
    studio : Studio or None
        The open pack, for the conditions' English.
    description : object
        A string, or a list of strings and `{text, when}` lines.

    Returns
    -------
    list of dict
        `{text, when}` per line; empty for anything else.
    """
    if isinstance(description, str):
        return [{"text": description, "when": "always"}]
    if not isinstance(description, Sequence):
        return []
    lines: list[dict[str, str]] = []
    for item in description:
        if isinstance(item, str):
            lines.append({"text": item, "when": "always"})
        elif isinstance(item, Mapping) and "text" in item:
            when = item.get("when")
            try:
                said = (
                    studio.say("conditions", when if isinstance(when, list) else [when])
                    if when and studio is not None
                    else _inline(when) if when else "always"
                )
            except (ContentError, ValueError, TypeError, KeyError):
                said = _inline(when)
            lines.append({"text": str(item["text"]), "when": said})
    return lines
