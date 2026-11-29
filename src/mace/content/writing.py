"""Reading and writing authored content without eating the comments.

`ruamel.yaml` is imported inside the functions rather than at the top of the
file, which is worth the small ugliness: it is an *authoring* dependency, and
`import mace.content` is on the path to playing a game. Under Pyodide that is
a wheel the player would download to run a browser tab that never writes a
pack. Reading content needs pyyaml; only writing it needs this.

Everything the wizard saves goes through here, so how MACE renders a pack is
one decision in one place rather than a habit spread across a dozen flows.

The whole reason this is not two lines of `yaml.safe_dump` is that a content
pack is mostly *explanation*. `fantasy.core/combat.yml` opens with nine lines
saying why the counter matrix is content rather than engine code, and
`peasants-quest/encounters.yml` explains why `$append` keeps the atmosphere
entries. A tool that ate those the first time it touched a file would be a tool
people stopped opening — and the wizard is meant to be the primary way games
get made, not a thing you use once and then go back to a text editor.

So reading and writing both go through `ruamel.yaml` in round-trip mode, and
the objects the wizard holds are the *same objects* it read, comments attached.
Editing one in place and dumping its document back leaves everything else in
the file exactly as it was.

What does not survive is cosmetic and small: hand-aligned columns collapse to
one space, redundant braces inside a flow sequence go away
(`[{hasItem: ...}]` becomes `[hasItem: ...]`), and a flow mapping the author
wrapped by hand comes back on one line. Across every file in `packs/` that is
about a tenth of the lines, no comments, and — checked by a test — no change of
meaning anywhere.
"""

from __future__ import annotations

import io
from collections.abc import Mapping, MutableMapping, MutableSequence, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mace.content.errors import ContentError

if TYPE_CHECKING:
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap

__all__ = ["document", "dump", "load_document", "reconcile", "write_document"]

#: How wide a line may get before the dumper folds it. Effectively unlimited:
#: prose is the bulk of a content file, and a sentence wrapped mid-word is much
#: harder to read and to diff than a long one.
WIDTH = 4096

#: Indentation matching how the shipped packs are written — a sequence item
#: sits two spaces in from its key. Chosen by measuring: it is what makes a
#: re-dump of `packs/` come back as nearly the same bytes.
INDENT = {"mapping": 2, "sequence": 4, "offset": 2}


def _writer() -> YAML:
    """Build a round-tripping YAML handler.

    Fresh each time rather than shared: `YAML` carries mutable state, and a
    handler used from two places at once is a bug nobody would find.

    Returns
    -------
    YAML
        A handler that preserves comments, quoting, and key order.
    """
    from ruamel.yaml import YAML  # noqa: PLC0415

    handler = YAML()
    handler.preserve_quotes = True
    handler.width = WIDTH
    handler.indent(**INDENT)
    return handler


def load_document(path: Path) -> Any:
    """Read one content file, keeping its comments attached.

    Parameters
    ----------
    path : Path
        The file to read.

    Returns
    -------
    object
        The parsed document — mappings come back as `CommentedMap`, which is a
        `dict` and validates like one. `None` for an empty file.

    Raises
    ------
    ContentError
        If the file is not readable or not valid YAML.
    """
    from ruamel.yaml.error import YAMLError  # noqa: PLC0415

    try:
        return _writer().load(path.read_text())
    except YAMLError as error:
        raise ContentError(f"is not valid YAML: {error}", path=path) from error
    except OSError as error:
        raise ContentError(f"could not be read: {error}", path=path) from error


def document(body: Mapping[str, Any] | None = None) -> CommentedMap:
    """Start a new content document.

    Parameters
    ----------
    body : mapping or None
        Initial contents.

    Returns
    -------
    CommentedMap
        An empty document that can carry comments once it has any.
    """
    from ruamel.yaml.comments import CommentedMap  # noqa: PLC0415

    return CommentedMap(body or {})


def dump(body: Mapping[str, Any]) -> str:
    """Render one content file.

    Parameters
    ----------
    body : mapping
        Collection name to its list of authored objects. A document that came
        from `load_document` keeps its comments; a plain dict has none to keep.

    Returns
    -------
    str
        YAML text, ready to write.
    """
    out = io.StringIO()
    _writer().dump(_plain(body), out)
    return out.getvalue()


def write_document(path: Path, body: Mapping[str, Any]) -> None:
    """Write one content file, making its directory if it is not there.

    Parameters
    ----------
    path : Path
        Where to write.
    body : mapping
        The document.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump(body))


def reconcile(old: Any, new: Any) -> Any:
    """Bring a loaded document up to date with new data, keeping its comments.

    For a file the wizard holds as a model rather than as the document it read
    (the story sketch), so a save has plain new data and the old text on disk.
    Mappings are updated key by key, and lists item by item, matching items
    that carry an `id` by id and the rest by position. Whatever has not changed
    is left as the same object, which is where its comments live.

    Parameters
    ----------
    old : object
        What `load_document` returned, or anything else when there is nothing
        to keep.
    new : object
        The data the file should now hold.

    Returns
    -------
    object
        `old`, edited in place, when the two have the same shape; otherwise
        `new`, made renderable.
    """
    if isinstance(old, MutableMapping) and isinstance(new, Mapping):
        for key in [one for one in old if one not in new]:
            del old[key]
        for key, value in new.items():
            if key not in old:
                old[key] = _plain(value)
                continue
            merged = reconcile(old[key], value)
            if merged is not old[key]:
                old[key] = merged
        return old
    if (
        isinstance(old, MutableSequence)
        and isinstance(new, Sequence)
        and not isinstance(new, str | bytes)
    ):
        spare = list(old)
        merged_items = []
        for index, value in enumerate(new):
            match = _claim(spare, value)
            if match is _NONE:
                match = (
                    old[index]
                    if index < len(old) and _unclaimed(spare, old[index])
                    else _NONE
                )
                if match is not _NONE:
                    spare = [one for one in spare if one is not match]
            merged_items.append(
                _plain(value) if match is _NONE else reconcile(match, value)
            )
        if len(merged_items) != len(old) or any(
            a is not b for a, b in zip(merged_items, old, strict=True)
        ):
            old[:] = merged_items
        return old
    return old if _same(old, new) else _plain(new)


_NONE = object()


def _claim(spare: list[Any], value: Any) -> Any:
    """Take the old list item that has the same `id` as a new one.

    Parameters
    ----------
    spare : list
        Old items not yet matched; the match is removed from it.
    value : object
        The new item.

    Returns
    -------
    object
        The old item, or `_NONE` when `value` has no id or none matches.
    """
    if not isinstance(value, Mapping) or "id" not in value:
        return _NONE
    for one in spare:
        if isinstance(one, Mapping) and one.get("id") == value["id"]:
            spare.remove(one)
            return one
    return _NONE


def _unclaimed(spare: list[Any], item: Any) -> bool:
    """Whether an old item is still free to be matched by position.

    Parameters
    ----------
    spare : list
        Old items not yet matched.
    item : object
        The candidate.

    Returns
    -------
    bool
        True if `item` is in `spare` and has no id to match by.
    """
    return any(one is item for one in spare) and not (
        isinstance(item, Mapping) and "id" in item
    )


def _same(old: Any, new: Any) -> bool:
    """Whether a loaded scalar already says what the new data says.

    Parameters
    ----------
    old, new : object
        The loaded and the new value.

    Returns
    -------
    bool
        True if they are equal and the same kind (`1` is not `True`).
    """
    return bool(old == new) and isinstance(old, bool) == isinstance(new, bool)


def _plain(value: Any) -> Any:
    """Reduce a value to something the dumper can render.

    Anything ruamel produced is left strictly alone — that is where the
    comments live. Only foreign shapes are converted, because a tuple or a set
    reaching the dumper comes out as a Python object tag and stops being
    content.

    Parameters
    ----------
    value : object
        Any authored value.

    Returns
    -------
    object
        The same thing, made of things YAML has a spelling for.
    """
    if value.__class__.__module__.startswith("ruamel.yaml"):
        return value
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, str | bytes):
        return value
    if isinstance(value, set | frozenset):
        return sorted(_plain(item) for item in value)
    if isinstance(value, Sequence):
        return [_plain(item) for item in value]
    return value
