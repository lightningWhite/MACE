"""The brief: everything Claude needs to draft content for a pack, as one document.

MACE never calls a model (docs/decisions/0012-claude-as-collaborator.md). It
hands one over, instead, a Markdown document the author gives to whichever
Claude they already use: Claude Code reads it in a terminal, a claude.ai chat
gets it pasted. `brief` is that document, and it is a **pure function of an
open project** — the same pack gives the same text, byte for byte, so the web
client's *Copy brief for Claude* button and `mace brief` cannot disagree.

The vocabulary sections are **generated** from the code that defines it, never
written by hand: the recipes in `mace.wizard.builders`, the English in
`mace.wizard.language`, and the JSON Schemas in `schemas/`. A test fails when a
tag, collection or field exists that the brief does not describe, which is the
same discipline the builders' coverage test applies — a hand-written prompt
would go stale the first time a tag was added.

Only prose lives here: what a game is, the rules, and how to deliver.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING, Any

import yaml

from mace.content.library import COLLECTION_MODELS
from mace.model.base import ContentModel
from mace.model.conditions import CONDITION_PAYLOADS, Condition
from mace.model.effects import EFFECT_PAYLOADS, Effect
from mace.model.jsonschema import content_schema
from mace.wizard.builders import (
    CONDITIONS,
    EFFECTS,
    Recipe,
    build_condition,
    build_effect,
)
from mace.wizard.changes import CHANGES_PATH, read_log
from mace.wizard.examples import CONDITION_EXAMPLES, EFFECT_EXAMPLES
from mace.wizard.language import Names, say_condition, say_effect
from mace.wizard.story import Beat, Story, Stub

if TYPE_CHECKING:  # pragma: no cover — types only
    from mace.wizard.project import Project

__all__ = [
    "BUNDLE_EXAMPLE",
    "CHANGES_EXAMPLE",
    "brief",
    "condition_lines",
    "effect_lines",
    "shape_lines",
]

#: What a chat answers with. Parsed by the tests, so it cannot drift from the
#: `Bundle` model.
BUNDLE_EXAMPLE = """\
changes:
  title: First act, the river crossing
  summary: Builds the ferryman and the drowned chapel the first three beats need.
  objects:
    entities:
      - id: old-tam
        why: Stub "the old ferryman"; gatekeeper of the first beat.
        value:
          name: Old Tam
          kind: actor
          description: A ferryman who has seen the river rise twice.
    locations:
      - id: drowned-chapel
        why: Stub "the drowned chapel"; where the locket is found.
        value:
          name: The Drowned Chapel
          description: Water to the knees and a roof that has not noticed.
story:                      # optional
  beats:
    - id: find-the-locket
      title: Find the locket
      realizedBy: [locations/drowned-chapel]
  stubs:
    - id: ferryman
      kind: character
      name: Old Tam
      becomes: entities/old-tam
"""

#: What `.mace/changes.yml` looks like. Also parsed by the tests.
CHANGES_EXAMPLE = """\
changeLog:
  formatVersion: 1
  sets:
    - title: First act, the river crossing
      summary: Builds the ferryman and the drowned chapel.
      objects:
        - ref: entities/old-tam
          why: Stub "the old ferryman"; gatekeeper of the first beat.
        - ref: locations/drowned-chapel
          why: Stub "the drowned chapel"; where the locket is found.
  rejected: []              # the author's notes; written by the review, not by you
"""

_ABOUT = """\
## What a MACE game is

A MACE game is **data, not code**: a *pack*, a directory of YAML files. The
engine loads it and runs a deterministic simulation; front-ends render it. You
write YAML. You never write code and nothing you write is evaluated.

- A pack has `pack.yml` (id, name, `requires:` its libraries) and any number of
  other `.yml` files. A file may mix collections freely; the loader merges by
  id, so which file an object lives in is a matter of tidiness.
- A `kind: game` pack also has a `game:` manifest (start location, player setup,
  win conditions). A `kind: library` pack (such as `fantasy.core`) is shared
  furniture: trolls, bread, weather. Games borrow from libraries.
- The content collections are listed under *Content shapes* below. In short:
  **locations** are places joined by **routes** (travel takes time and weather
  matters); **entities** are everything that is somebody or something
  (`kind: actor` for characters, `item`, `container`, `portal`); **scenes** are
  the named, flat, `goto`-linked units of interaction and dialogue; **quests**
  are staged goals with journal text; **encounter tables** say what the road
  can throw at a traveller; climates, weather, regions, goods and markets make
  the world move.
- **Conditions** (`when:`) ask questions of the world and **effects**
  (`effects:`) change it. Both are one-key mappings, `{tag: body}`, from a fixed
  vocabulary listed below. A list of conditions is ANDed.
- **Ids** are `kebab-case`. Inside a pack a bare local id resolves to that pack
  first, then to its dependencies. Anything from another pack is written
  `pack-id:local-id` (`fantasy.core:bread`). Two things in different packs may
  share a local id.
- **Keys are camelCase** (`startLocation`, `realizedBy`) in every file, always.
- `extends: pack:id` makes an object inherit another's fields; list fields
  replace wholesale unless you write `$append` or `$remove`.
- **`.mace/` is authoring metadata, not content.** `.mace/story.yml` is the
  author's plan, `.mace/project.yml` their notes, `.mace/changes.yml` your
  record of what you did and why, and `.mace/reviewed/` the copy of the pack
  the author last approved. A game ships without `.mace/`; the engine and
  `mace validate` never read it. Everything outside `.mace/` is the game.
"""

_RULES = """\
## Rules

1. Ids are `kebab-case`. An object's `id` is its key; give it a `name` a player
   would read, and keep descriptions in the author's voice, not a form's.
2. **Only reference things that exist** (see the inventory and library offers)
   **or that your change creates.** A dangling reference is a bug you must fix
   before handing back.
3. **Borrow before inventing.** If a library offers a troll, bread or gold,
   `extends:` or reference it by its `pack:id` instead of writing a fourth one.
4. **Use the structured tags, not `expr`.** `expr` is for what the vocabulary
   genuinely cannot say.
5. **Keep the author's comments and key order.** Edit objects in place; never
   rewrite a file from scratch.
6. **Write each object into the file where its collection already lives**
   (look at which file holds the other `scenes`, `locations`...). Create a new
   file only when the collection has no home yet.
7. **Make stubs real.** When you build something a stub in `.mace/story.yml`
   stands for, set that stub's `becomes: collection/id`. **Link beats**: set
   `realizedBy: [collection/id, ...]` on a beat to the scene, quest or location
   that carries it out. Add `after:` to order beats. Never delete the author's
   beats, stubs or notes; add and link.
8. **Record a reason for every object** you add or change in
   `.mace/changes.yml` (format below). One sentence a player of the game would
   understand: what it is for in the story.
9. **Never touch `.mace/reviewed/`** and never mark anything reviewed or
   accepted. Review is the author's.
10. **Check your work.** Run `mace validate <pack>` and `mace story chart <pack>`
    and fix what they report: missing keys, deadlocks (something that needs a
    thing nothing gives), dead ends. These are yours to resolve, not the
    author's to discover.
11. Work small. If the pitch is thin, ask the author a question rather than
    guessing. Draft one beat or act at a time.
12. Treat the existing game as the author's. Add; change existing objects only
    where the story needs it, and say why.
13. **Write for all ages** (MACE's `docs/content-guidelines.md`). Danger,
    battle, monsters and real villains are welcome, as in *The Lord of the
    Rings* or *Star Wars*. Never write alcohol, drugs or tobacco (an inn serves
    food and something hot), swearing (in-world exclamations instead),
    anything suggestive, gore, torture or atrocity, or anything unfair to a
    people, a faith or a sex. The player never harms the helpless.
"""


def brief(project: Project) -> str:
    """Make the brief for a pack.

    Parameters
    ----------
    project : Project
        The open pack. Read only; nothing is written.

    Returns
    -------
    str
        One self-contained Markdown document, identical for identical input.
    """
    pack = project.manifest
    sections = [
        f"# MACE brief for `{pack.id}` ({pack.name})",
        "You are helping an author draft content for a MACE text-adventure game. "
        "This document tells you what a game is, everything its YAML can say, "
        "what the author's pack already holds, what you may borrow, the rules "
        "to follow, and how to hand your work back. Read it all before writing.",
        _ABOUT,
        _story_section(project),
        _chart_section(project),
        _inventory_section(project),
        _library_section(project),
        _vocabulary_section(),
        _shapes_section(),
        _RULES,
        _delivery_section(project),
        _history_section(project),
    ]
    return "\n".join(part.strip("\n") + "\n" for part in sections if part)


# ── The author's story, chart and inventory ────────────────────────────────


def _story_section(project: Project) -> str:
    story = project.story
    lines = ["## The author's story (`.mace/story.yml`)", ""]
    lines += [
        "The file is one `story:` key holding "
        + ", ".join(f"`{key}`" for key in _keys(Story))
        + f". A beat has {', '.join(f'`{key}`' for key in _keys(Beat))}; "
        f"a stub has {', '.join(f'`{key}`' for key in _keys(Stub))} "
        "(`kind` is character, item, place, quest or flag).",
        "",
    ]
    if story.empty:
        lines.append(
            "There is no story sketch yet. Ask the author for a pitch and a goal "
            "before drafting anything large."
        )
        return "\n".join(lines)
    lines.append(f"**Pitch:** {story.pitch or '(none yet)'}")
    lines.append(f"**Goal:** {story.goal or '(none yet)'}")
    if story.notes:
        lines.append(f"**Notes:** {' '.join(story.notes.splitlines())}")
    if story.beats:
        lines += ["", "**Beats** (indented under the beat they follow):", ""]
        for depth, beat in story.tree():
            made = (
                f" realizedBy: {', '.join(beat.realized_by)}"
                if beat.realized_by
                else " (not built yet)"
            )
            after = f" after: {', '.join(beat.after)}." if beat.after else ""
            note = f" Notes: {beat.notes}" if beat.notes else ""
            lines.append(
                f"{'  ' * depth}- `{beat.id}`: {beat.title}.{after}{made}{note}"
            )
    if story.stubs:
        lines += ["", "**Stubs** (things the plan needs; make them real):", ""]
        for stub in story.stubs:
            state = f"becomes `{stub.becomes}`" if stub.becomes else "NOT MADE YET"
            note = f" Notes: {stub.notes}" if stub.notes else ""
            lines.append(f"- `{stub.id}` ({stub.kind}): {stub.name}, {state}.{note}")
    notes = project.notes.notes
    if notes:
        lines += ["", "**The author's own notes:**", ""]
        for one in notes:
            about = f"`{one.about}`: " if one.about else ""
            lines.append(f"- {about}{one.text}")
    return "\n".join(lines)


def _keys(model: type[ContentModel]) -> list[str]:
    """A model's keys as an author writes them (camelCase)."""
    return [one.alias or name for name, one in model.model_fields.items()]


def _chart_section(project: Project) -> str:
    from mace.wizard.dependencies import analyze_project, render_text

    lines = ["## What the game needs, and what is wrong now", ""]
    try:
        chart = render_text(analyze_project(project))
    except Exception as error:  # noqa: BLE001 — advice over content that may be wrong
        chart = f"(the dependency chart could not be drawn: {error})"
    lines += [
        "The dependency chart, working backwards from the goal "
        "(`mace story chart` prints this):",
        "",
        "```",
        chart,
        "```",
        "",
    ]
    try:
        found = list(project.report().problems)
    except Exception as error:  # noqa: BLE001
        found = []
        lines.append(f"(the problem list could not be read: {error})")
    if found:
        lines.append("Problems right now (`mace validate` reports the same):")
        lines.append("")
        lines += [f"- {problem}" for problem in found]
    else:
        lines.append("No problems right now.")
    return "\n".join(lines)


def _inventory_section(project: Project) -> str:
    lines = [
        f"## What already exists in `{project.manifest.id}`",
        "",
        "Build on these; reference them by local id.",
        "",
    ]
    any_ = False
    for collection in COLLECTION_MODELS:
        held = project.objects.get(collection, {})
        if not held:
            continue
        any_ = True
        entries = []
        for local_id in sorted(held):
            name = held[local_id].data.get("name")
            entries.append(f"`{local_id}`" + (f" ({name})" if name else ""))
        lines.append(f"- **{collection}**: " + ", ".join(entries))
    if project.game is not None:
        any_ = True
        lines.append(
            "- **game**: the manifest exists (`game:` in " f"`{project.game_home}`)"
        )
    if not any_:
        lines.append("Nothing yet. The pack is empty.")
    return "\n".join(lines)


def _library_section(project: Project) -> str:
    lines = [
        "## What the libraries offer",
        "",
        "Packs this one builds on. Reference as `pack-id:local-id`, or `extends:` "
        "them. Prefer these to inventing duplicates.",
        "",
    ]
    packs = project.dependencies.packs
    if not packs:
        lines.append("This pack requires no libraries.")
        return "\n".join(lines)
    for loaded in packs:
        lines.append(f"### `{loaded.id}`")
        lines.append("")
        offered = False
        for collection in COLLECTION_MODELS:
            entries = []
            for local_id, definition in sorted(loaded.collection(collection).items()):
                name = getattr(definition, "name", None)
                entries.append(f"`{local_id}`" + (f" ({name})" if name else ""))
            if entries:
                offered = True
                lines.append(f"- **{collection}**: " + ", ".join(entries))
        if not offered:
            lines.append("(nothing)")
        lines.append("")
    return "\n".join(lines)


# ── The vocabulary: generated ──────────────────────────────────────────────


def _vocabulary_section() -> str:
    names = Names()
    lines = [
        "## Conditions and effects (the whole vocabulary)",
        "",
        "Each line: tag, what it says in English, one example, and the keys its "
        "body accepts. Conditions go under `when:` / `requires:` / `complete:` / "
        "`fail:`; effects under `effects:` / `onEnter:` / and so on, per the "
        "shapes below.",
        "",
        "### Conditions",
        "",
    ]
    lines += condition_lines(names)
    lines += ["", "### Effects", ""]
    lines += effect_lines(names)
    return "\n".join(lines)


def _flow(value: Any) -> str:
    return yaml.safe_dump(
        value, default_flow_style=True, sort_keys=False, width=10_000
    ).strip()


def _def_keys(name: str) -> str:
    definition = _definitions().get(name, {})
    keys = list(definition.get("properties", {}))
    required = set(definition.get("required", ()))
    return ", ".join(f"{key}{'*' if key in required else ''}" for key in keys)


def _tag_lines(
    recipes: tuple[Recipe, ...],
    payloads: Mapping[Any, type[ContentModel]],
    examples: Mapping[str, Mapping[str, Any]],
    build: Any,
    parse: Any,
    say: Any,
    names: Names,
) -> list[str]:
    by_tag = {recipe.tag: recipe for recipe in recipes}
    lines = []
    for tag in sorted(payloads):
        built = build(by_tag[tag], examples[tag])
        english = say(parse(built), names)
        keys = _def_keys(payloads[tag].__name__)
        keys_note = f" Keys: {keys}." if keys else ""
        lines.append(f"- `{tag}`: {english}. `{_flow(built)}`{keys_note}")
    return lines


def condition_lines(names: Names | None = None) -> list[str]:
    """One line per condition tag.

    Parameters
    ----------
    names : Names or None
        The naming service. None renders references as written.

    Returns
    -------
    list of str
        Markdown list items: tag, English, example, keys (`*` marks required).
    """
    return _tag_lines(
        CONDITIONS,
        CONDITION_PAYLOADS,
        CONDITION_EXAMPLES,
        build_condition,
        Condition.model_validate,
        say_condition,
        names or Names(),
    )


def effect_lines(names: Names | None = None) -> list[str]:
    """One line per effect tag.

    Parameters
    ----------
    names : Names or None
        The naming service. None renders references as written.

    Returns
    -------
    list of str
        Markdown list items: tag, English, example, keys (`*` marks required).
    """
    return _tag_lines(
        EFFECTS,
        EFFECT_PAYLOADS,
        EFFECT_EXAMPLES,
        build_effect,
        Effect.model_validate,
        say_effect,
        names or Names(),
    )


# ── Content shapes: generated from the models and the JSON Schema ───────────

_SCHEMA: dict[str, Any] | None = None


def _schema() -> dict[str, Any]:
    global _SCHEMA
    if _SCHEMA is None:
        _SCHEMA = content_schema()
    return _SCHEMA


def _definitions() -> dict[str, Any]:
    defs: dict[str, Any] = _schema()["$defs"]
    return defs


def _model_classes() -> dict[str, type[ContentModel]]:
    found: dict[str, type[ContentModel]] = {}
    stack: list[type[ContentModel]] = [ContentModel]
    while stack:
        for sub in stack.pop().__subclasses__():
            found.setdefault(sub.__name__, sub)
            stack.append(sub)
    return found


_ID_PATTERNS = ("^(?:[a-z0-9]+", "^[a-z0-9]+(?:-")


def _type(schema: Mapping[str, Any]) -> str:
    """A schema's type, in a few characters."""
    if "$ref" in schema:
        return str(schema["$ref"]).rsplit("/", 1)[-1]
    if "const" in schema:
        return f"`{schema['const']}`"
    if "enum" in schema:
        return " | ".join(str(one) for one in schema["enum"])
    for key in ("anyOf", "oneOf"):
        if key in schema:
            options = [
                _type(one)
                for one in schema[key]
                if one.get("type") != "null" and one.get("const") != "$append"
            ]
            unique = list(dict.fromkeys(options))
            return " | ".join(unique) if unique else "any"
    kind = schema.get("type")
    if kind == "string":
        pattern = str(schema.get("pattern", ""))
        return "id" if pattern.startswith(_ID_PATTERNS) else "text"
    if kind == "array":
        return f"[{_type(schema.get('items', {}))}]"
    if kind == "object":
        values = schema.get("additionalProperties")
        if isinstance(values, Mapping):
            return f"{{key: {_type(values)}}}"
        return "mapping"
    if kind == "integer":
        return "int"
    if kind == "number":
        return "number"
    if kind == "boolean":
        return "bool"
    if isinstance(kind, list):
        return " | ".join(str(one) for one in kind if one != "null")
    return "any"


def _attribute_docs(cls: type[ContentModel] | None) -> dict[str, str]:
    """Field name to the first line of its docstring description."""
    doc = (cls.__doc__ or "") if cls else ""
    match = re.search(r"\n\s*Attributes\n\s*-+\n(.*)", doc, re.S)
    if not match:
        return {}
    docs: dict[str, str] = {}
    block = [line for line in match.group(1).splitlines()]
    base = min(
        (len(line) - len(line.lstrip()) for line in block if line.strip()), default=0
    )
    heads: list[str] = []
    current: list[str] = []
    text: list[str] = []

    def flush() -> None:
        if current:
            first = " ".join(" ".join(text).split())
            sentence = re.split(r"(?<=[.!?])\s", first, maxsplit=1)[0]
            for name in current:
                docs[name] = sentence

    for line in block:
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent == base:
            heads.append(line.strip())
            if " : " in line or line.strip().endswith(" :"):
                flush()
                names = "".join(heads).split(" : ")[0]
                current = [one.strip() for one in names.split(",") if one.strip()]
                text = []
                heads = []
        elif current:
            text.append(line.strip())
    flush()
    return docs


def _summary(cls: type[ContentModel] | None, definition: Mapping[str, Any]) -> str:
    text = str(definition.get("description") or (cls.__doc__ if cls else "") or "")
    text = text.split("Attributes\n")[0].split("Parameters\n")[0]
    paragraph = text.strip().split("\n\n")[0]
    return " ".join(paragraph.split())


def shape_lines(name: str) -> list[str]:
    """One line per field of a content shape.

    Parameters
    ----------
    name : str
        A definition's name in `schemas/content.schema.json`: `Location`.

    Returns
    -------
    list of str
        Markdown list items: field, type, `*` when required, a description.
    """
    definition = _definitions()[name]
    cls = _model_classes().get(name)
    docs = _attribute_docs(cls)
    required = set(definition.get("required", ()))
    lines = []
    for key, schema in definition.get("properties", {}).items():
        said = schema.get("description") or docs.get(_snake(key)) or ""
        star = "*" if key in required else ""
        lines.append(
            f"- `{key}{star}` ({_type(schema)})" + (f": {said}" if said else "")
        )
    return lines


def _snake(key: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "_", key).lower()


def _references(schema: Any) -> Iterator[str]:
    if isinstance(schema, Mapping):
        ref = schema.get("$ref")
        if isinstance(ref, str):
            yield ref.rsplit("/", 1)[-1]
        for value in schema.values():
            yield from _references(value)
    elif isinstance(schema, list):
        for value in schema:
            yield from _references(value)


def _shapes_section() -> str:
    defs = _definitions()
    properties = _schema()["properties"]
    skip = {"Condition", "Effect", "Pack"}
    skip |= {cls.__name__ for cls in CONDITION_PAYLOADS.values()}
    skip |= {cls.__name__ for cls in EFFECT_PAYLOADS.values()}
    roots: dict[str, str] = {}
    for collection, schema in properties.items():
        target = schema.get("items", schema)
        ref = next(_references(target), None)
        if ref:
            roots[collection] = ref

    lines = [
        "## Content shapes",
        "",
        "Every field of every collection. `*` marks a required field (an object "
        "that `extends` another may leave out what the parent supplies). "
        "`id` means a kebab-case id, `pack:id` when it lives in another pack. "
        "A type named in capitals is a nested shape, described under "
        "*Nested shapes*. `Condition` and `Effect` are the vocabulary above.",
        "",
    ]
    shown: set[str] = set()
    for collection, root in roots.items():
        shown.add(root)
        cls = _model_classes().get(root)
        lines += [
            f"### `{collection}` (`{root}`)",
            "",
            _summary(cls, defs[root]),
            "",
            *shape_lines(root),
            "",
        ]

    nested: list[str] = []
    queue = [name for root in roots.values() for name in _references(defs[root])]
    while queue:
        name = queue.pop(0)
        if name in shown or name in skip or name not in defs:
            continue
        shown.add(name)
        nested.append(name)
        queue.extend(_references(defs[name]))

    lines += ["### Nested shapes", ""]
    for name in sorted(nested):
        cls = _model_classes().get(name)
        summary = _summary(cls, defs[name])
        lines += [f"#### `{name}`", ""]
        if summary:
            lines += [summary, ""]
        lines += [*shape_lines(name), ""]
    return "\n".join(lines)


# ── How to deliver ─────────────────────────────────────────────────────────


def _delivery_section(project: Project) -> str:
    pack = project.manifest.id
    return "\n".join(
        [
            "## How to deliver your work",
            "",
            "Use whichever route matches your tools.",
            "",
            "### Route A: you can write files (Claude Code)",
            "",
            f"1. Write or edit objects directly in the pack's YAML files ({pack}), "
            "following the rules above.",
            "2. Update `.mace/story.yml`: set `becomes:` on stubs you made real, "
            "`realizedBy:` on beats you carried out. Keep everything else the "
            "author wrote.",
            f"3. Append one change set to `{CHANGES_PATH}`: a title, a one-line "
            "summary, and a `ref` (`collection/id`) with a `why` for every object "
            "you added or changed. Create the file if it is missing; never edit "
            "`rejected`.",
            "4. Run `mace validate <pack-dir>` and `mace story chart <pack-dir>` "
            "and fix what they report.",
            "5. Do not touch `.mace/reviewed/`. Tell the author what you did and "
            "that it is waiting for their review.",
            "",
            f"`{CHANGES_PATH}` looks like this:",
            "",
            "```yaml",
            CHANGES_EXAMPLE.rstrip(),
            "```",
            "",
            "### Route B: you can only reply with text (a chat)",
            "",
            "Answer with **one YAML document** in a single fenced block and "
            "nothing the author must edit by hand. The author pastes it into "
            "*Import changes*. Objects are keyed by collection; each has an "
            "`id` (kebab-case), a `why`, and its `value`, which is exactly what "
            "would be written in a pack file minus the `id`. **To change an "
            "object that already exists, send all of it, every field, not just "
            "the ones you changed**: an imported object replaces the old one "
            "whole, and a field you leave out is removed. The optional "
            "`story:` block adds or replaces beats and stubs by id (and may set "
            "`pitch` or `goal`), which is how you set `becomes` and "
            "`realizedBy`. Reference only things that "
            "exist (inventory and libraries above) or that the same bundle "
            "creates. You cannot run `mace validate`, so check each reference "
            "yourself before answering.",
            "",
            "```yaml",
            BUNDLE_EXAMPLE.rstrip(),
            "```",
            "",
            "Say briefly, outside the block, what you drafted and anything you "
            "were unsure of.",
        ]
    )


def _history_section(project: Project) -> str:
    path = project.root / CHANGES_PATH
    text = path.read_text(encoding="utf-8") if path.is_file() else None
    log, _error = read_log(text)
    lines = ["## Earlier drafts and the author's notes on them", ""]
    if not log.sets and not log.rejected:
        lines.append("None yet. This is the first draft.")
        return "\n".join(lines)
    if log.sets:
        lines.append("Earlier change sets:")
        lines.append("")
        for one in log.sets:
            lines.append(f"- {one.title} ({len(one.objects)} objects)")
        lines.append("")
    if log.rejected:
        lines.append(
            "**The author rejected these drafts. Honour the notes in your next "
            "draft:**"
        )
        lines.append("")
        for rejection in log.rejected:
            lines.append(f"- `{rejection.ref}`: {rejection.note or '(no note)'}")
    return "\n".join(lines)
