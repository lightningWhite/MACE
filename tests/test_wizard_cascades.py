"""The effect cascade authors what the engine now says."""

from __future__ import annotations

from typing import Any

import pytest

from mace.wizard.builders import EFFECTS, build_effect
from mace.wizard.query import Query


def recipe(tag: str) -> Any:
    return next(one for one in EFFECTS if one.tag == tag)


def test_a_modifier_can_last_exchanges_and_refuse_to_stack() -> None:
    built = build_effect(
        recipe("applyModifier"),
        {"stat": "speed", "add": -2, "exchanges": 3, "label": "Chill", "stacks": False},
    )
    assert built["applyModifier"]["exchanges"] == 3
    assert built["applyModifier"]["stacks"] is False


def test_a_modifier_needs_exactly_one_clock() -> None:
    with pytest.raises(ValueError):
        build_effect(
            recipe("applyModifier"),
            {"stat": "speed", "add": 1, "ticks": 4, "exchanges": 2},
        )
    with pytest.raises(ValueError):
        build_effect(recipe("applyModifier"), {"stat": "speed", "add": 1})


def test_time_can_pass_until_a_day_part_or_a_season() -> None:
    wait = build_effect(recipe("advanceTime"), {"until.dayPart": ["night"]})
    assert wait == {"advanceTime": {"until": {"dayPart": ["night"]}}}
    season = build_effect(recipe("advanceTime"), {"until.season": ["winter"]})
    assert season["advanceTime"]["until"] == {"season": ["winter"]}
    assert build_effect(recipe("advanceTime"), {"ticks": 4}) == {
        "advanceTime": {"ticks": 4}
    }
    with pytest.raises(ValueError):
        build_effect(recipe("advanceTime"), {"ticks": 4, "until.dayPart": ["night"]})


def test_unequip_can_empty_a_slot() -> None:
    built = build_effect(recipe("unequip"), {"slot": "mainHand"})
    assert built == {"unequip": {"slot": "mainHand"}}


def test_the_opponent_is_offered_where_a_fight_effect_names_an_actor() -> None:
    for tag in ("combatState", "applyModifier", "clearModifier", "adjustStat"):
        ask = next(one for one in recipe(tag).asks if one.key == "actor")
        query = ask.field.options
        assert isinstance(query, Query) and query.fight
    built = build_effect(
        recipe("combatState"),
        {"state": "obscured", "exchanges": 2, "actor": "opponent"},
    )
    assert built["combatState"]["actor"] == "opponent"
