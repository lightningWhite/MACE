"""Worn gear: equipping outside and inside a fight, armour, and passive effects.

Rides on the brawl pack from `test_engine_combat`: a hero against a thug whose
swing is a flat six, here with a mail shirt, a dagger and a ring of shadows in
the pack and a club in hand.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from mace.content import Library
from mace.engine.actions import Choose
from mace.engine.combat.fight import responses_for
from mace.engine.combat.roster import fighter_for
from mace.engine.conditions import RuleError
from mace.engine.effects import apply_all
from mace.engine.rehearsal import SETUP_TAGS
from mace.engine.state import CombatState, GameState
from mace.engine.stats import effective
from mace.engine.step import begin, context_for, step
from mace.model import Effect
from mace.model.entity import ItemProps
from test_engine_combat import answer, brawl_pack, resolved
from test_engine_combat_states import tray

MAIL = {
    "id": "mail",
    "kind": "item",
    "name": "Mail Shirt",
    "item": {"equipSlot": "body", "armor": 3},
}
DAGGER = {
    "id": "dagger",
    "kind": "item",
    "name": "Dagger",
    "item": {"equipSlot": "mainHand", "damage": {"min": 2, "max": 2}},
}
RING = {
    "id": "ring",
    "kind": "item",
    "name": "Ring of Shadows",
    "item": {"equipSlot": "finger", "worn": {"states": ["obscured"]}},
}
BAND = {
    "id": "band",
    "kind": "item",
    "name": "Band of Might",
    "item": {
        "equipSlot": "finger",
        "worn": {"modify": [{"stat": "strength", "add": 10}]},
    },
}


def gear_pack(root: Path, *, hero_hp: float = 400) -> Library:
    """The brawl with the gear in the hero's pack.

    Parameters
    ----------
    root : Path
        Where to write it.
    hero_hp : float
        The hero's hitpoints.

    Returns
    -------
    Library
        The loaded pack.
    """
    overrides = tray(MAIL, DAGGER, RING, BAND, hero_hp=hero_hp)
    for entity in overrides["entities"]:
        if entity["id"] == "hero":
            entity["inventory"] = [
                {"item": one["id"], "qty": 1} for one in (MAIL, DAGGER, RING, BAND)
            ]
    return brawl_pack(root, **overrides)


def prompts(state: GameState) -> list[str]:
    """What the out-of-combat menu offers.

    Parameters
    ----------
    state : GameState
        The playthrough.

    Returns
    -------
    list of str
        The option prompts.
    """
    assert state.pending is not None
    return [option.prompt for option in state.pending.options]


def pick(state: GameState, library: Library, prompt: str) -> Any:
    """Take the menu option with this prompt.

    Parameters
    ----------
    state : GameState
        The playthrough.
    library : Library
        The pack.
    prompt : str
        The option's text.

    Returns
    -------
    StepResult
        The step.
    """
    return step(state, Choose(prompts(state).index(prompt)), library)


def fight(library: Library, *, dressed: tuple[str, ...] = ()) -> GameState:
    """Dress the hero from the menu, then pick the fight.

    Parameters
    ----------
    library : Library
        The pack.
    dressed : tuple of str
        Menu prompts to take first.

    Returns
    -------
    GameState
        The playthrough, a fight on.
    """
    state = begin(library, "brawl", seed="gear").state
    for prompt in dressed:
        pick(state, library, prompt)
    pick(state, library, "Start something")
    assert state.combat is not None
    return state


def hero_in(state: GameState, library: Library) -> Any:
    """The hero as the fight sees them.

    Parameters
    ----------
    state : GameState
        The playthrough, a fight on.
    library : Library
        The pack.

    Returns
    -------
    Fighter
        The resolved fighter.
    """
    assert state.combat is not None
    context = context_for(library, state)
    return fighter_for(state.combat.combatants[0], context, cache={})


# ── The model ─────────────────────────────────────────────────────────────────


def test_worn_gear_needs_a_slot() -> None:
    with pytest.raises(ValidationError, match="equipSlot"):
        ItemProps.model_validate({"worn": {"states": ["obscured"]}})
    ItemProps.model_validate({"equipSlot": "finger", "worn": {"states": ["obscured"]}})


def test_two_items_may_share_a_slot(tmp_path: Path) -> None:
    gear_pack(tmp_path)  # ring and band both go on a finger; it loads


# ── Out of a fight ────────────────────────────────────────────────────────────


def test_the_menu_offers_wielding_wearing_and_taking_off(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    offered = prompts(state)
    assert "Wear Mail Shirt" in offered
    assert "Wield Dagger" in offered
    assert "Wear Ring of Shadows" in offered
    assert "Take off Club" in offered
    assert "Wield Club" not in offered

    pick(state, library, "Wear Mail Shirt")
    assert state.protagonist.equipment["body"] == "brawl:mail"
    assert "brawl:mail" not in state.protagonist.inventory
    offered = prompts(state)
    assert "Wear Mail Shirt" not in offered
    assert "Take off Mail Shirt" in offered

    pick(state, library, "Take off Mail Shirt")
    assert "body" not in state.protagonist.equipment
    assert state.protagonist.inventory["brawl:mail"] == 1
    assert "Wear Mail Shirt" in prompts(state)


def test_taking_a_slot_puts_the_old_occupant_back_in_the_pack(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    pick(state, library, "Wield Dagger")
    assert state.protagonist.equipment["mainHand"] == "brawl:dagger"
    assert state.protagonist.inventory["brawl:club"] == 1
    assert "Wield Club" in prompts(state)


def test_worn_armour_cuts_the_damage_taken(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)

    def first_blow(*dressed: str) -> float:
        state = fight(library, dressed=dressed)
        taken = resolved(answer(state, library, "recover"))["damageTaken"]
        assert isinstance(taken, float)
        return taken

    bare = first_blow()
    mailed = first_blow("Wear Mail Shirt")
    assert bare > 0
    assert mailed == pytest.approx(bare - 3)


def test_armour_is_not_the_weapon(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    me = hero_in(fight(library, dressed=("Wear Mail Shirt",)), library)
    assert me.weapon == "brawl:club"
    assert me.weapon_damage.min == 4
    assert me.armor == 3


def test_worn_modifiers_hold_while_worn(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    context = context_for(library, state)
    hero = state.protagonist

    def strength() -> float:
        return effective(context.definition(hero), hero, "strength")

    before = strength()
    pick(state, library, "Wear Band of Might")
    assert strength() == before + 10
    pick(state, library, "Take off Band of Might")
    assert strength() == before


# ── In a fight ────────────────────────────────────────────────────────────────


def test_a_fight_offers_putting_on_and_taking_off_with_readable_names(
    tmp_path: Path,
) -> None:
    library = gear_pack(tmp_path)
    state = fight(library)
    context = context_for(library, state)
    assert isinstance(state.combat, CombatState)
    offered = responses_for(hero_in(state, library), state.combat, context)
    assert "equip:brawl:ring" in offered
    assert "equip:brawl:mail" in offered
    assert "unequip:brawl:club" in offered

    result = answer(state, library, "recover")
    labels = {
        option["response"]: option["label"]
        for event in result.events
        if event.kind == "combat.responses"
        for option in event.payload()["options"]
    }
    assert labels["equip:brawl:ring"] == "Put on Ring of Shadows"
    assert labels["equip:brawl:dagger"] == "Wield Dagger"
    assert labels["unequip:brawl:club"] == "Take off Club"


def ring_run(library: Library) -> list[tuple[str, bool, float]]:
    """Put the ring on, recover for twenty exchanges, take it off, and go on.

    Parameters
    ----------
    library : Library
        The pack.

    Returns
    -------
    list of tuple
        Per exchange: the ring's state phases, whether a blow was turned
        aside, and the damage taken.
    """
    state = fight(library)
    rows: list[tuple[str, bool, float]] = []
    result = answer(state, library, "equip:brawl:ring")
    for index in range(40):
        phases = [
            e.payload()["phase"]
            for e in result.events
            if e.kind == "combat.state" and e.payload()["state"] == "obscured"
        ]
        landed = resolved(result)
        if not landed["opening"]:
            rows.append(("/".join(phases), "trigger" in phases, landed["damageTaken"]))
        if index == 19:
            result = answer(state, library, "unequip:brawl:ring")
        else:
            result = answer(state, library, "recover")
    return rows


def test_a_ring_put_on_mid_fight_turns_blows_until_it_comes_off(
    tmp_path: Path,
) -> None:
    library = gear_pack(tmp_path)
    rows = ring_run(library)

    # Put on this exchange: the blow already meets the ring.
    assert rows[0][0].startswith("begin")
    ends = [i for i, row in enumerate(rows) if "end" in row[0]]
    assert len(ends) == 1
    stop = ends[0]
    on, off = rows[:stop], rows[stop + 1 :]
    missed = [row for row in on if row[1]]
    assert 3 < len(missed) < 17
    assert all(row[2] == 0.0 for row in missed)
    assert all(row[2] > 0.0 for row in on if not row[1])
    # Taking it off ends the state, and nothing turns a blow after that.
    assert off
    assert not any(row[1] for row in off)
    assert all(row[2] > 0.0 for row in off)
    # Same seed, same ring: a replay turns aside exactly the same blows.
    assert rows == ring_run(library)


def test_a_worn_state_starts_with_the_fight(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    pick(state, library, "Wear Ring of Shadows")
    result = pick(state, library, "Start something")
    begun = [e.payload() for e in result.events if e.kind == "combat.state"]
    assert [(p["state"], p["phase"], p["exchanges"]) for p in begun] == [
        ("obscured", "begin", 0)
    ]


def test_armour_put_on_mid_fight_takes_effect_for_the_blow_that_was_coming(
    tmp_path: Path,
) -> None:
    library = gear_pack(tmp_path)
    bare = resolved(answer(fight(library), library, "recover"))["damageTaken"]
    mid = resolved(answer(fight(library), library, "equip:brawl:mail"))["damageTaken"]
    assert mid == pytest.approx(bare - 3)


# ── Effects ───────────────────────────────────────────────────────────────────


def test_equip_and_unequip_effects_dress_the_player(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    context = context_for(library, state)
    hero = state.protagonist

    apply_all(
        [
            Effect.model_validate({"equip": {"item": "mail"}}),
            Effect.model_validate({"equip": {"item": "dagger"}}),
        ],
        context,
        source="test",
    )
    assert hero.equipment == {"body": "brawl:mail", "mainHand": "brawl:dagger"}
    assert hero.inventory["brawl:club"] == 1

    unmail = Effect.model_validate({"unequip": {"slot": "body"}})
    apply_all([unmail], context, source="test")
    assert "body" not in hero.equipment
    undagger = Effect.model_validate({"unequip": {"item": "dagger"}})
    apply_all([undagger], context, source="test")
    assert hero.equipment == {}
    assert hero.inventory["brawl:dagger"] == 1


def test_equip_gives_nothing(tmp_path: Path) -> None:
    library = gear_pack(tmp_path)
    state = begin(library, "brawl", seed="gear").state
    context = context_for(library, state)
    state.protagonist.inventory.pop("brawl:mail")
    with pytest.raises(RuleError, match="no Mail Shirt"):
        apply_all(
            [Effect.model_validate({"equip": {"item": "mail"}})],
            context,
            source="test",
        )


def test_unequip_needs_exactly_one_target() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        Effect.model_validate({"unequip": {}})
    with pytest.raises(ValidationError, match="exactly one"):
        Effect.model_validate({"unequip": {"slot": "body", "item": "mail"}})


def test_a_rehearsal_setup_may_dress_the_player() -> None:
    assert {"equip", "unequip"} <= SETUP_TAGS
