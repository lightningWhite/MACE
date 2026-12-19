"""Wearing, wielding and taking off from the pack: `Equip` and `Unequip`.

The menu has always offered "Wield Dagger" and "Take off Reaping Hook"; a
front-end with a pack panel does the same through actions, so the story page
can leave those options out. These pin that both routes end the same way, that
the options say what they are about, and that the golden-recorded form of a
menu is unchanged by the marks.
"""

from pathlib import Path
from typing import Any

import pytest

from mace.content import Library, load_library
from mace.engine.actions import Choose, Equip, Look, Unequip, decode
from mace.session import Session

PACKS = Path(__file__).parent.parent / "packs"
DAGGER = "fantasy.core:dagger"


@pytest.fixture(scope="module")
def shipped() -> Library:
    return load_library(PACKS)


def begin(shipped: Library) -> Session:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    session.state.protagonist.inventory[DAGGER] = 1
    session.perform(Look())
    return session


def failed(result: object) -> list[str]:
    return [
        str(e.payload().get("message"))
        for e in result.events  # type: ignore[attr-defined]
        if e.kind == "engine.rule-failed"
    ]


def test_the_actions_decode_and_record() -> None:
    assert decode({"kind": "equip", "item": DAGGER}) == Equip(DAGGER)
    assert decode({"kind": "unequip", "item": DAGGER}) == Unequip(DAGGER)
    assert Equip(DAGGER).record() == {"kind": "equip", "item": DAGGER}
    assert Unequip(DAGGER).record() == {"kind": "unequip", "item": DAGGER}


def test_equip_wields_it_and_unequip_puts_it_back(shipped: Library) -> None:
    session = begin(shipped)
    player = session.state.protagonist
    result = session.perform(Equip(DAGGER))
    assert not failed(result)
    assert player.equipment["mainHand"] == DAGGER
    assert DAGGER not in player.inventory
    assert any("You wield the" in str(e.payload()) for e in result.events)
    assert [w.item for w in session.view().worn] == [DAGGER]
    assert session.view().worn[0].wielded is True

    result = session.perform(Unequip(DAGGER))
    assert not failed(result)
    assert "mainHand" not in player.equipment
    assert player.inventory[DAGGER] == 1
    assert session.view().worn == ()


def test_the_carried_stack_says_wield_or_wear(shipped: Library) -> None:
    session = begin(shipped)
    stack = next(s for s in session.view().carried if s.item == DAGGER)
    assert stack.equip == "Wield"
    assert stack.record()["equip"] == "Wield"
    session.perform(Equip(DAGGER))
    assert all(s.item != DAGGER for s in session.view().carried)


def test_it_matches_the_menu_path_exactly(shipped: Library) -> None:
    by_menu = begin(shipped)
    by_action = begin(shipped)
    index = list(by_menu.offered).index("Wield Dagger")
    menu = by_menu.perform(Choose(index))
    action = by_action.perform(Equip(DAGGER))

    def narrated(result: Any) -> list[dict[str, Any]]:
        return [e.record() for e in result.events if e.kind == "narrate"]

    assert narrated(menu) == narrated(action)
    assert by_menu.state.protagonist.equipment == by_action.state.protagonist.equipment
    assert by_menu.state.protagonist.inventory == by_action.state.protagonist.inventory
    assert by_menu.state.tick == by_action.state.tick

    index = list(by_menu.offered).index("Take off Dagger")
    menu = by_menu.perform(Choose(index))
    action = by_action.perform(Unequip(DAGGER))
    assert narrated(menu) == narrated(action)
    assert by_menu.state.protagonist.equipment == by_action.state.protagonist.equipment


def test_equipping_what_you_do_not_carry_is_refused(shipped: Library) -> None:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    session.state.protagonist.inventory.pop(DAGGER, None)
    assert "no Dagger" in failed(session.perform(Equip(DAGGER)))[0]


def test_equipping_what_has_no_slot_is_refused(shipped: Library) -> None:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    assert (
        "not something you can wear"
        in failed(session.perform(Equip("fantasy.core:bread")))[0]
    )


def test_equipping_what_is_already_on_is_refused(shipped: Library) -> None:
    session = begin(shipped)
    session.perform(Equip(DAGGER))
    session.state.protagonist.inventory[DAGGER] = 1  # a second one
    assert "already have" in failed(session.perform(Equip(DAGGER)))[0]


def test_taking_off_what_is_not_worn_is_refused(shipped: Library) -> None:
    session = begin(shipped)
    assert "not wearing" in failed(session.perform(Unequip(DAGGER)))[0]


def test_menu_options_about_items_carry_a_mark(shipped: Library) -> None:
    session = begin(shipped)
    session.perform(Equip(DAGGER))
    result = session.perform(Look())
    options = [e for e in result.events if e.kind == "choices"][-1].wire()["options"]
    marks = {o["prompt"]: o.get("item") for o in options}
    assert marks["Take off Dagger"] == {"kind": "unequip", "id": DAGGER}
    assert marks["Use Bread"] == {"kind": "use", "id": "fantasy.core:bread"}
    assert any(m is None for m in marks.values())  # places carry none
    session.perform(Unequip(DAGGER))
    options = [e for e in session.perform(Look()).events if e.kind == "choices"][
        -1
    ].wire()["options"]
    assert {o["prompt"]: o.get("item") for o in options}["Wield Dagger"] == {
        "kind": "equip",
        "id": DAGGER,
    }


def test_the_golden_form_of_a_menu_has_no_mark(shipped: Library) -> None:
    session = begin(shipped)
    result = session.perform(Look())
    event = [e for e in result.events if e.kind == "choices"][-1]
    assert all(
        set(o) == {"prompt", "available", "hint"} for o in event.record()["options"]
    )


def test_a_scene_question_survives_equipping(shipped: Library) -> None:
    session = Session.begin(shipped, "peasants-quest", seed="x")
    session.state.protagonist.inventory[DAGGER] = 1
    from mace.engine.state import PendingChoice, PendingChoices  # noqa: PLC0415

    kept = PendingChoices("peasants-quest:x", (PendingChoice(prompt="Left"),))
    session.state.pending = kept
    result = session.perform(Equip(DAGGER))
    assert session.state.pending is kept
    last = [e for e in result.events if e.kind == "choices"][-1]
    assert [o["prompt"] for o in last.payload()["options"]] == ["Left"]
