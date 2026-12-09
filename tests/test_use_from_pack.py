"""Eating from the pack: `use.verb`, the view's carried flags, First Night's crab.

A roast crab used to land in the pack and do nothing. These pin the other half:
the pack says what each stack offers (`use`, `wear`), the menu says it in the
item's own word, and `Use` from a real First Night frame eats it.
"""

from pathlib import Path
from typing import Any

import pytest

from mace.content import Library, load_library
from mace.engine.actions import Look, Use
from mace.model import ItemUse
from mace.model.entity import use_verb
from mace.session import Session

PACKS = Path(__file__).parent.parent / "packs"


@pytest.fixture(scope="module")
def shipped() -> Library:
    return load_library(PACKS)


def night_with(shipped: Library, items: dict[str, int]) -> Session:
    session = Session.begin(shipped, "first-night", seed="supper")
    session.state.protagonist.inventory.update(items)
    return session


def test_the_verb_defaults_to_use() -> None:
    effects = [{"say": "x"}]
    assert use_verb(ItemUse.model_validate({"effects": effects})) == "Use"
    assert (
        use_verb(ItemUse.model_validate({"effects": effects, "verb": "Eat"})) == "Eat"
    )


def test_carried_stacks_say_what_they_offer(shipped: Library) -> None:
    session = night_with(
        shipped, {"first-night:roast-crab": 1, "first-night:beach-cobble": 2}
    )
    stacks = {stack.name: stack for stack in session.view().carried}
    assert stacks["Roast Crab"].use == "Eat"
    assert stacks["Roast Crab"].wear is None
    assert stacks["Beach Cobble"].use is None
    assert stacks["Beach Cobble"].record()["use"] is None
    assert stacks["Beach Cobble"].record()["wear"] is None


def test_a_wearable_stack_carries_its_slot(shipped: Library) -> None:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    session.state.protagonist.inventory["fantasy.core:dagger"] = 1
    dagger = next(s for s in session.view().carried if s.item.endswith(":dagger"))
    assert dagger.wear == "mainHand"


def test_the_menu_offers_the_verb(shipped: Library) -> None:
    session = night_with(shipped, {"first-night:roast-crab": 1})
    session.perform(Look())
    assert any(prompt == "Eat Roast Crab" for prompt in session.offered)


def test_using_a_roast_crab_eats_it(shipped: Library) -> None:
    session = night_with(shipped, {"first-night:roast-crab": 1})
    player = session.state.protagonist
    player.pools["hitpoints"] = 10.0
    result = session.perform(Use("first-night:roast-crab"))
    assert "first-night:roast-crab" not in player.inventory
    assert player.pools["hitpoints"] == 14.0
    meal = [m for m in player.modifiers if m.label == "a hot meal"]
    assert [(m.stat, m.add, m.expires_at_tick) for m in meal] == [
        ("endurance", 20.0, session.state.tick + 6)
    ]
    said = [e.record() for e in result.events if e.record().get("kind") == "narrate"]
    assert said and "best thing" in str(said[0])


def test_cooking_does_not_eat(shipped: Library) -> None:
    recipes = shipped.pack("first-night").recipes
    for name in ("roast-crab", "scorch-crab"):
        assert " eaten" not in (recipes[name].say or "").replace("wants eating", "")
        assert not any("hot meal" in str(effect) for effect in recipes[name].effects)


def test_an_item_with_no_verb_still_offers_use(shipped: Library) -> None:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    assert any(stack.use == "Use" for stack in session.view().carried)
    assert "Use Bread" in session.offered


def test_using_what_you_do_not_carry_is_refused(shipped: Library) -> None:
    session = night_with(shipped, {})
    result = session.perform(Use("first-night:roast-crab"))
    assert any(e.kind == "engine.rule-failed" for e in result.events)


def test_use_is_refused_in_a_fight() -> None:
    from mace.engine.step import step  # noqa: PLC0415
    from test_engine_items import REPO_ROOT, in_a_fight  # noqa: PLC0415

    library = load_library(REPO_ROOT / "packs")
    result = in_a_fight(library)
    result = step(result.state, Use("fantasy.core:bread"), library)
    assert any(
        "middle of a fight" in e.payload().get("message", "")
        for e in result.events
        if e.kind == "engine.rule-failed"
    )


def a_pack_with_a_question(root: Path) -> Library:
    from conftest import game_pack  # noqa: PLC0415

    item: dict[str, Any] = {
        "use": {
            "consumed": True,
            "effects": [
                {"adjustStat": {"actor": "player", "stat": "hitpoints", "delta": 1}}
            ],
        }
    }
    game_pack(
        root,
        world={
            "entities": [
                {
                    "id": "hero",
                    "kind": "actor",
                    "name": "Hero",
                    "playable": True,
                    "stats": {"hitpoints": {"base": 5, "max": 20}},
                    "inventory": [{"item": "bread", "qty": 1}],
                },
                {"id": "bread", "kind": "item", "name": "Bread", "item": item},
            ],
            "locations": [
                {"id": "home", "name": "Home", "scenes": ["fork"]},
                {"id": "castle", "name": "The Castle"},
            ],
            "scenes": [
                {
                    "id": "fork",
                    "prompt": "Decide",
                    "choices": [
                        {
                            "prompt": "Left",
                            "effects": [{"setVar": {"name": "went", "value": "left"}}],
                        },
                        {
                            "prompt": "Right",
                            "effects": [{"setVar": {"name": "went", "value": "right"}}],
                        },
                    ],
                }
            ],
        },
    )
    return load_library(root / "tiny")


def test_a_scene_question_survives_eating(tmp_path: Path) -> None:
    """The pack can be opened mid-question; using bread must not eat the question."""
    from mace.engine.actions import Choose  # noqa: PLC0415
    from mace.engine.step import begin, step  # noqa: PLC0415

    library = a_pack_with_a_question(tmp_path)
    opened = begin(library, "tiny", seed="q")
    asked = step(opened.state, Choose(0), library)
    assert asked.state.pending is not None and asked.state.pending.scene == "tiny:fork"

    ate = step(asked.state, Use("bread"), library)
    assert "tiny:bread" not in ate.state.protagonist.inventory
    assert ate.state.pending is not None and ate.state.pending.scene == "tiny:fork"
    last = [e for e in ate.events if e.kind == "choices"][-1]
    assert [o["prompt"] for o in last.payload()["options"]] == ["Left", "Right"]

    chose = step(ate.state, Choose(1), library)
    assert chose.state.variables["went"] == "right"
