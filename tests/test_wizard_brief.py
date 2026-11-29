"""The brief: complete against the code, deterministic, and useful.

The test that matters most is coverage, the same discipline as the builders'
and the language's: a condition or effect tag, a content collection, or a
field the brief does not describe is something Claude would have to guess at,
and a guess is how an invalid pack gets written. The vocabulary is generated,
so these tests mostly prove the generation reaches everything.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from mace.content.library import COLLECTION_MODELS
from mace.model.conditions import CONDITION_PAYLOADS
from mace.model.effects import EFFECT_PAYLOADS
from mace.model.jsonschema import content_schema
from mace.wizard import brief as briefing
from mace.wizard.brief import BUNDLE_EXAMPLE, CHANGES_EXAMPLE, brief
from mace.wizard.changes import Bundle, ChangeLog, read_bundle, read_log
from mace.wizard.project import Project
from mace.wizard.story import Beat, Story, Stub

REPO = Path(__file__).resolve().parent.parent
PACKS = REPO / "packs"
GAME = PACKS / "games" / "peasants-quest"
SCHEMAS = REPO / "schemas"

STORY = """\
story:
  formatVersion: 1
  pitch: The river has flooded the only road out of Millbrook.
  goal: Reach the far shore.
  beats:
    - id: find-the-locket
      title: Find his daughter's locket
      notes: Somewhere dry, he hopes.
    - id: cross-the-river
      title: Cross the river
      after: [find-the-locket]
      realizedBy: [quests/the-kings-summons]
  stubs:
    - id: ferryman
      kind: character
      name: Old Tam
      notes: Greedy, but fair.
    - id: chapel
      kind: place
      name: The Drowned Chapel
      becomes: locations/fenmoor
"""


@pytest.fixture(scope="module")
def project() -> Project:
    return Project.open(GAME, PACKS)


@pytest.fixture(scope="module")
def text(project: Project) -> str:
    return brief(project)


@pytest.fixture
def storied(tmp_path: Path) -> Project:
    """A temporary copy of peasants-quest with a story sketch and a log."""
    root = tmp_path / "peasants-quest"
    shutil.copytree(GAME, root)
    (root / ".mace").mkdir(exist_ok=True)
    (root / ".mace" / "story.yml").write_text(STORY)
    return Project.open(root, PACKS)


# ── Coverage ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("tag", sorted(CONDITION_PAYLOADS))
def test_every_condition_tag_is_described(text: str, tag: str) -> None:
    assert f"- `{tag}`:" in text, (
        f"the brief does not describe the `{tag}` condition. Add an example "
        "to mace.wizard.examples."
    )


@pytest.mark.parametrize("tag", sorted(EFFECT_PAYLOADS))
def test_every_effect_tag_is_described(text: str, tag: str) -> None:
    assert f"- `{tag}`:" in text, (
        f"the brief does not describe the `{tag}` effect. Add an example to "
        "mace.wizard.examples."
    )


def test_every_tags_body_keys_are_listed() -> None:
    schema = content_schema()["$defs"]
    lines = briefing.condition_lines() + briefing.effect_lines()
    by_tag = {line.split("`")[1]: line for line in lines}
    classes = [*CONDITION_PAYLOADS.items(), *EFFECT_PAYLOADS.items()]
    for tag, cls in classes:
        for key in schema[cls.__name__].get("properties", {}):
            assert key in by_tag[tag], f"`{tag}` does not list its `{key}` key"


@pytest.mark.parametrize("collection", sorted(COLLECTION_MODELS))
def test_every_collection_has_a_section(text: str, collection: str) -> None:
    assert f"### `{collection}`" in text


def test_every_field_of_every_shape_is_described() -> None:
    """Each property in the content schema gets a line under its shape."""
    skip = {"Condition", "Effect", "Pack"}
    skip |= {cls.__name__ for cls in CONDITION_PAYLOADS.values()}
    skip |= {cls.__name__ for cls in EFFECT_PAYLOADS.values()}
    missing = []
    for name, definition in content_schema()["$defs"].items():
        if name in skip:
            continue
        lines = briefing.shape_lines(name)
        for key in definition.get("properties", {}):
            if not any(line.startswith(f"- `{key}") for line in lines):
                missing.append(f"{name}.{key}")
    assert not missing, f"the brief leaves out: {missing}"


def test_the_game_manifest_has_a_section(text: str) -> None:
    assert "### `game` (`Game`)" in text


def test_every_nested_shape_the_collections_reach_is_in_the_brief(text: str) -> None:
    defs = content_schema()["$defs"]
    roots = {
        ref
        for schema in content_schema()["properties"].values()
        for ref in briefing._references(schema)
    }
    reached: set[str] = set()
    queue = list(roots)
    skip = {"Condition", "Effect", "Pack"}
    skip |= {cls.__name__ for cls in CONDITION_PAYLOADS.values()}
    skip |= {cls.__name__ for cls in EFFECT_PAYLOADS.values()}
    while queue:
        name = queue.pop()
        if name in reached or name in skip:
            continue
        reached.add(name)
        queue.extend(briefing._references(defs[name]))
    for name in reached:
        assert f"`{name}`" in text, f"the brief never shows the `{name}` shape"


def test_the_story_and_change_formats_are_described(text: str) -> None:
    for model in (Story, Beat, Stub):
        for key in briefing._keys(model):
            assert f"`{key}`" in text, f"story key `{key}` is not in the brief"
    for key in briefing._keys(ChangeLog):
        assert key in CHANGES_EXAMPLE
    for key in ("changes", "title", "summary", "objects", "id", "why", "value"):
        assert f"{key}:" in BUNDLE_EXAMPLE
    assert "story:" in BUNDLE_EXAMPLE
    for key in ("pitch", "goal"):
        assert f"`{key}`" in text


# ── The two formats parse, and the schemas accept them ──────────────────────


def test_the_bundle_example_is_a_valid_bundle() -> None:
    bundle = read_bundle(BUNDLE_EXAMPLE)

    assert isinstance(bundle, Bundle)
    assert [one.ref for one in bundle.change_set().objects] == [
        "entities/old-tam",
        "locations/drowned-chapel",
    ]
    schema = json.loads((SCHEMAS / "bundle.schema.json").read_text())
    Draft202012Validator(schema).validate(yaml.safe_load(BUNDLE_EXAMPLE))


def test_the_changes_example_is_a_valid_log() -> None:
    log, error = read_log(CHANGES_EXAMPLE)

    assert error is None
    assert log.sets[0].objects[0].ref == "entities/old-tam"
    schema = json.loads((SCHEMAS / "changes.schema.json").read_text())
    Draft202012Validator(schema).validate(yaml.safe_load(CHANGES_EXAMPLE))


def test_a_wrong_changes_file_reads_as_empty_with_a_reason() -> None:
    log, error = read_log("changeLog: {sets: [{nonsense: 1}]}")

    assert not log.sets
    assert error


def test_a_bad_bundle_is_refused_with_a_message() -> None:
    with pytest.raises(ValueError):
        read_bundle("changes: {summary: no title}")
    with pytest.raises(ValueError):
        read_bundle("{ [")


# ── What the document says ──────────────────────────────────────────────────


def test_the_brief_is_deterministic(project: Project) -> None:
    assert brief(project) == brief(project)
    assert brief(Project.open(GAME, PACKS)) == brief(project)


def test_it_inventories_the_pack(text: str) -> None:
    for fragment in ("`captain-orin` (Captain Orin)", "`troll-bridge`", "`gorm`"):
        assert fragment in text
    assert "**quests**: `the-kings-summons`" in text


def test_it_lists_what_the_libraries_offer(text: str) -> None:
    assert "### `fantasy.core`" in text
    assert "`bridge-troll` (Bridge Troll)" in text
    assert "### `mace.core`" in text


def test_it_carries_the_rules_and_both_delivery_routes(text: str) -> None:
    for fragment in (
        "mace validate",
        "mace story chart",
        ".mace/changes.yml",
        ".mace/reviewed/",
        "kebab-case",
        "`becomes:",
        "`realizedBy:",
        "Route A",
        "Route B",
        "```yaml\nchanges:",
        "changeLog:",
    ):
        assert fragment in text, fragment


def test_a_pack_with_no_story_asks_for_one(text: str) -> None:
    assert "There is no story sketch yet" in text


def test_it_renders_the_story_readably(storied: Project) -> None:
    text = brief(storied)

    assert "**Pitch:** The river has flooded the only road out of Millbrook." in text
    assert "**Goal:** Reach the far shore." in text
    assert "- `find-the-locket`: Find his daughter's locket." in text
    assert "  - `cross-the-river`: Cross the river. after: find-the-locket." in text
    assert "realizedBy: quests/the-kings-summons" in text
    assert "`ferryman` (character): Old Tam, NOT MADE YET." in text
    assert "`chapel` (place): The Drowned Chapel, becomes `locations/fenmoor`." in text
    assert "Greedy, but fair." in text


def test_it_includes_the_dependency_chart_and_problems(storied: Project) -> None:
    text = brief(storied)

    assert "GOAL  win the game" in text
    assert "Problems right now" in text
    assert "ferryman" in text.split("Problems right now")[1].split("\n## ")[0]


def test_rejection_notes_reach_the_next_draft(tmp_path: Path) -> None:
    root = tmp_path / "peasants-quest"
    shutil.copytree(GAME, root)
    (root / ".mace").mkdir(exist_ok=True)
    (root / ".mace" / "changes.yml").write_text(
        "changeLog:\n"
        "  sets:\n"
        "    - title: First act\n"
        "      objects: [{ref: entities/old-tam, why: gatekeeper}]\n"
        "  rejected:\n"
        "    - {ref: entities/old-tam, note: make the ferryman greedier}\n"
    )

    text = brief(Project.open(root, PACKS))

    assert "make the ferryman greedier" in text
    assert "`entities/old-tam`" in text
    assert "First act (1 objects)" in text


def test_a_broken_changes_file_does_not_stop_the_brief(tmp_path: Path) -> None:
    root = tmp_path / "peasants-quest"
    shutil.copytree(GAME, root)
    (root / ".mace").mkdir(exist_ok=True)
    (root / ".mace" / "changes.yml").write_text("changeLog: [unclosed")

    assert "first draft" in brief(Project.open(root, PACKS))


def test_the_brief_stays_a_reasonable_size(text: str) -> None:
    assert len(text) < 60_000


def test_the_cli_prints_and_writes_the_brief(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mace.cli.main import main

    assert main(["brief", str(GAME), "--packs", str(PACKS)]) == 0
    printed = capsys.readouterr().out
    assert printed.startswith("# MACE brief for `peasants-quest`")

    target = tmp_path / "brief.md"
    assert main(["brief", str(GAME), "--packs", str(PACKS), "-o", str(target)]) == 0
    assert target.read_text() == printed


def test_the_cli_refuses_a_missing_pack(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mace.cli.main import main

    assert main(["brief", str(tmp_path / "nope")]) == 1
    assert "error" in capsys.readouterr().err


def test_the_docs_show_the_same_bundle_the_brief_does() -> None:
    reference = (REPO / "docs" / "04-schema-reference.md").read_text()

    assert BUNDLE_EXAMPLE.rstrip() in reference
