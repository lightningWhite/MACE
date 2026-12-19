"""Everything the shipped packs author can be authored without hand-editing YAML.

Walks every object of every collection of every pack under `packs/` and checks
that each key it carries is bound by some step of that collection's flow — or,
for a list of rows, by a step of that row's own sub-flow. A key no step binds is
one a person without an editor could never change, and worse, one a form could
silently drop on save.

The `KNOWN_UNBOUND` table is the honest list of what is still not authorable
and why. The test fails both ways: a new key nothing binds is a regression, and
an entry here that has since been fixed should be deleted.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from mace.content.library import COLLECTION_MODELS
from mace.wizard.fields import Repeat
from mace.wizard.flow import Flow, Step
from mace.wizard.flows import FLOWS, GAME
from mace.wizard.project import Project, plain

PACKS = Path(__file__).parent.parent / "packs"

#: Collection and key path, to the reason it cannot be authored in the wizard.
KNOWN_UNBOUND: dict[tuple[str, str], str] = {
    (
        "climates",
        "seasons[].weights",
    ): (
        "a list inside a list; a browser form cannot nest it. Authored through "
        "the flat `seasonWeights` step, which the model folds in — the nested "
        "form packs already use is preserved untouched when `seasons` is edited"
    ),
    (
        "entities",
        "shelter",
    ): (
        "step 4d built fixture `shelter` in the model and engine; the wizard "
        "has no step for it yet (docs/15, left for step 6 proper)"
    ),
    (
        "entities",
        "item.worn.protects",
    ): (
        "a garment's protection (Island Escape's palm cape) is the worn half "
        "of the same step 4d exposure work as fixture `shelter`; no wizard "
        "step yet (docs/15, left for step 6 proper)"
    ),
    (
        "locations",
        "shelter",
    ): (
        "a place's own shelter (Island Escape's caves) is the location half "
        "of the same step 4d exposure work as fixture `shelter`; no wizard "
        "step yet (docs/15, left for step 6 proper)"
    ),
    (
        "game",
        "rules.exposure",
    ): (
        "step 4d built `rules.exposure.hazards` in the model and engine; the "
        "wizard has no step for it yet (docs/15, left for step 6 proper)"
    ),
    (
        "game",
        "rules.hunger",
    ): (
        "the hunger tuning knobs (docs/05 'Hunger and thirst'); the survival "
        "checkbox is the on/off switch and there is no step for the numbers yet"
    ),
    (
        "game",
        "rules.thirst",
    ): ("the thirst tuning knobs, as `rules.hunger`; no wizard step yet"),
}


def _search() -> tuple[Path, ...]:
    return tuple(
        found
        for found in [*PACKS.iterdir(), *(PACKS / "games").iterdir()]
        if found.is_dir()
    )


def _pack_roots() -> list[Path]:
    return sorted(found.parent for found in PACKS.rglob("pack.yml"))


def _bindings(steps: tuple[Step, ...], strip: int) -> dict[tuple[str, ...], Step]:
    return {tuple(step.binding.path[strip:]): step for step in steps}


def _walk(
    value: Any,
    path: tuple[str, ...],
    bindings: dict[tuple[str, ...], Step],
    out: list[str],
    where: tuple[str, ...],
) -> None:
    step = bindings.get(path)
    if step is not None:
        field = step.field
        if isinstance(field, Repeat):
            rows = field.expand(value)
            inner = _bindings(tuple(field.steps), 0)
            if isinstance(rows, list):
                for row in rows:
                    if not isinstance(row, Mapping):
                        continue
                    for key, held in row.items():
                        _walk(held, (key,), inner, out, (*where, f"{path[-1]}[]"))
        return
    if any(b[: len(path)] == path and len(b) > len(path) for b in bindings):
        if isinstance(value, Mapping):
            for key, held in value.items():
                _walk(held, (*path, key), bindings, out, where)
        return
    out.append(".".join((*where, *path)))


def unbound_in(flow: Flow, authored: Mapping[str, Any], strip: int) -> list[str]:
    """Which keys of one authored object no step of its flow binds."""
    bindings = _bindings(flow.steps, strip)
    out: list[str] = []
    for key, value in authored.items():
        if key == "id":
            continue
        _walk(value, (key,), bindings, out, ())
    return out


def _found() -> dict[tuple[str, str], list[str]]:
    found: dict[tuple[str, str], list[str]] = {}
    for root in _pack_roots():
        project = Project.open(root, *_search())
        for collection, local_id, authored in project.each():
            flow = FLOWS.get(collection)
            assert flow is not None, f"{collection} has no flow"
            for key in unbound_in(flow, authored, 0):
                found.setdefault((collection, key), []).append(
                    f"{root.name}:{local_id}"
                )
        if project.game is not None:
            for key in unbound_in(GAME, project.game, 0):
                found.setdefault(("game", key), []).append(root.name)
    return found


def test_every_collection_has_a_flow() -> None:
    assert set(COLLECTION_MODELS) <= set(FLOWS)


def test_every_key_in_every_shipped_pack_is_bound_by_some_step() -> None:
    found = _found()
    surprises = {key: who for key, who in found.items() if key not in KNOWN_UNBOUND}
    assert not surprises, f"keys no wizard step binds: {surprises}"


def test_the_known_gaps_are_still_gaps() -> None:
    found = _found()
    mended = [key for key in KNOWN_UNBOUND if key not in found]
    assert not mended, f"fixed since — delete from KNOWN_UNBOUND: {mended}"


def test_every_row_field_round_trips_for_every_shipped_object() -> None:
    """Editing a list as rows and saving it back must change nothing."""
    for root in _pack_roots():
        project = Project.open(root, *_search())
        for collection, local_id, authored in project.each():
            flow = FLOWS[collection]
            for step in flow.steps:
                field = step.field
                if not isinstance(field, Repeat):
                    continue
                held = plain(authored.get(step.binding.path[0]))
                if held is None or len(step.binding.path) != 1:
                    continue
                rows = field.expand(held)
                again = field.expand(field.collapse(rows))
                assert plain(again) == plain(
                    rows
                ), f"{root.name}:{collection}/{local_id}.{step.id} changes on save"


def test_a_bare_line_stays_bare_and_a_conditional_one_stays_whole() -> None:
    from mace.wizard.fields import Lines

    field = Lines(pausable=True)
    stored = [
        "Plain.",
        {"text": "At night.", "when": [{"dayPart": ["night"]}], "pause": True},
    ]
    rows = field.expand(stored)
    assert rows[0] == {"text": "Plain."}
    assert field.collapse(rows) == stored


@pytest.mark.parametrize("collection", sorted(COLLECTION_MODELS))
def test_every_model_field_is_bound(collection: str) -> None:
    """Every field of every model has a step, bar the ones listed with a reason."""
    import types
    import typing

    from pydantic import BaseModel

    allowed = {
        (
            "entities",
            "custom",
        ): "free-form data for a game's own scenes; no shape to build a form from",
        (
            "entities",
            "shelter",
        ): "protection map; its wizard step comes with docs/15 step 6",
        (
            "entities",
            "item.worn.protects",
        ): "protection map; its wizard step comes with docs/15 step 6",
        (
            "locations",
            "shelter",
        ): "protection map; its wizard step comes with docs/15 step 6",
    }

    def submodel(annotation: Any) -> type[BaseModel] | None:
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            return annotation
        for arg in typing.get_args(annotation):
            found = submodel(arg)
            if found is not None:
                return found
        return None

    def camel(name: str) -> str:
        head, *rest = name.split("_")
        return head + "".join(part.title() for part in rest)

    flow = FLOWS[collection]
    bound = {tuple(step.binding.path) for step in flow.steps}
    gaps: list[str] = []

    def walk(model: type[BaseModel], prefix: tuple[str, ...]) -> None:
        for name, info in model.model_fields.items():
            path = (*prefix, info.alias or camel(name))
            if path == ("id",) or (collection, ".".join(path)) in allowed:
                continue
            if path in bound:
                continue
            if any(b[: len(path)] == path for b in bound):
                sub = submodel(info.annotation)
                if sub is not None:
                    walk(sub, path)
                continue
            gaps.append(".".join(path))

    walk(COLLECTION_MODELS[collection], ())
    del types
    assert not gaps, f"{collection}: model fields no step binds: {gaps}"


def test_every_game_manifest_field_is_bound() -> None:
    """The game manifest and its nested models are covered like a collection."""
    import typing

    from pydantic import BaseModel

    from mace.model.game import Game

    def submodel(annotation: Any) -> type[BaseModel] | None:
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            return annotation
        for arg in typing.get_args(annotation):
            found = submodel(arg)
            if found is not None:
                return found
        return None

    def camel(name: str) -> str:
        head, *rest = name.split("_")
        return head + "".join(part.title() for part in rest)

    allowed = {
        ("rules", "exposure"): (
            "`rules.exposure.hazards`: its wizard step comes with docs/15 step 6"
        ),
        ("rules", "hunger"): "tuning knobs, written in YAML; no wizard step yet",
        ("rules", "thirst"): "tuning knobs, written in YAML; no wizard step yet",
    }
    bound = {tuple(step.binding.path) for step in GAME.steps}
    gaps: list[str] = []

    def walk(model: type[BaseModel], prefix: tuple[str, ...]) -> None:
        for name, info in model.model_fields.items():
            path = (*prefix, info.alias or camel(name))
            if path in bound or path in allowed:
                continue
            if any(b[: len(path)] == path for b in bound):
                sub = submodel(info.annotation)
                if sub is not None:
                    walk(sub, path)
                continue
            gaps.append(".".join(path))

    walk(Game, ())
    assert not gaps, f"game manifest fields no step binds: {gaps}"


@pytest.mark.parametrize(
    "stored",
    [True, False, [{"flag": "met-troll"}], [{"dayPart": ["night"]}, {"flag": "x"}]],
)
def test_scene_visible_round_trips_bool_and_conditions(stored: Any) -> None:
    from mace.wizard.fields import Visibility

    field = Visibility()
    assert field.collapse(field.expand(stored)) == stored
    assert field.collapse([]) is None
    assert field.collapse([{"mode": "when"}]) is True


def test_the_scene_flow_authors_visible_as_a_rule() -> None:
    from mace.wizard.fields import Visibility

    step = FLOWS["scenes"].step("scene.visible")
    assert isinstance(step.field, Visibility)
    assert "else" in step.help
