"""Fight-scoped modifiers, combat states, offensive items, and `onDefeat`.

Everything here rides on the small brawl pack from `test_engine_combat`: a hero
with a tray of usable items against a thug whose swing is a flat six.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import write_pack
from mace.content import Severity, load_library, validate_library
from mace.engine.actions import Choose, Respond
from mace.engine.conditions import RuleError
from mace.engine.effects import apply_all
from mace.engine.state import GameState, Outcome
from mace.engine.step import StepResult, begin, context_for, step
from mace.model import Effect
from mace.model.effects import ApplyModifier
from test_engine_combat import answer, brawl_pack, kinds, resolved, start

REPO_ROOT = Path(__file__).resolve().parent.parent


def item(
    item_id: str, *effects: dict[str, Any], consumed: bool = True
) -> dict[str, Any]:
    """A usable item.

    Parameters
    ----------
    item_id : str
        Its id.
    *effects : dict
        What using it does.
    consumed : bool
        Whether using it uses it up.

    Returns
    -------
    dict
        The entity.
    """
    return {
        "id": item_id,
        "kind": "item",
        "name": item_id.title(),
        "item": {"use": {"effects": list(effects), "consumed": consumed}},
    }


def tray(
    *items: dict[str, Any], hero_hp: float = 400, thug_hp: float = 30
) -> dict[str, Any]:
    """Brawl overrides: a hero carrying some usable items.

    Parameters
    ----------
    *items : dict
        Usable items, as `item` builds them.
    hero_hp, thug_hp : float
        Hitpoints. The hero's default is high enough to take any number of
        flat sixes while a state runs its course.

    Returns
    -------
    dict
        Collections to hand `brawl_pack` as overrides.
    """
    return {
        "entities": [
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": hero_hp, "max": hero_hp},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
                "inventory": [{"item": one["id"], "qty": 9} for one in items],
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": thug_hp, "max": thug_hp},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
            *items,
        ]
    }


def use(state: GameState, library: Any, item_id: str) -> StepResult:
    """Spend the exchange using an item.

    Parameters
    ----------
    state : GameState
        The playthrough.
    library : Library
        The pack.
    item_id : str
        Local id of the item.

    Returns
    -------
    StepResult
        The step.
    """
    return answer(state, library, f"use:brawl:{item_id}")


def hero_mods(state: GameState) -> list[Any]:
    """The hero's modifiers right now.

    Parameters
    ----------
    state : GameState
        The playthrough.

    Returns
    -------
    list
        Modifier states.
    """
    return list(state.protagonist.modifiers)


# ── The model ─────────────────────────────────────────────────────────────────


def test_a_modifier_needs_exactly_one_clock() -> None:
    base = {"stat": "speed", "add": 5}
    with pytest.raises(ValidationError, match="exactly one"):
        ApplyModifier.model_validate(base)
    with pytest.raises(ValidationError, match="exactly one"):
        ApplyModifier.model_validate({**base, "ticks": 3, "exchanges": 3})
    assert ApplyModifier.model_validate({**base, "ticks": 3}).exchanges is None
    assert ApplyModifier.model_validate({**base, "exchanges": 3}).ticks is None


def test_a_modifier_that_does_not_stack_needs_a_label() -> None:
    with pytest.raises(ValidationError, match="label"):
        ApplyModifier.model_validate(
            {"stat": "speed", "add": 5, "ticks": 3, "stacks": False}
        )


# ── Fight-scoped modifiers ────────────────────────────────────────────────────


def test_an_exchange_modifier_counts_down_per_exchange_and_then_goes(
    tmp_path: Path,
) -> None:
    boost = item(
        "boost",
        {
            "applyModifier": {
                "stat": "strength",
                "add": 5,
                "exchanges": 2,
                "label": "Boosted",
            }
        },
    )
    library = brawl_pack(tmp_path, **tray(boost))
    state = start(library).state

    use(state, library, "boost")  # exchange 1: applied before it resolves
    assert len(hero_mods(state)) == 1
    answer(state, library, "recover")  # exchange 2: the last one it covers
    assert hero_mods(state) == []


def test_an_exchange_modifier_ends_with_the_fight(tmp_path: Path) -> None:
    boost = item(
        "boost",
        {"applyModifier": {"stat": "strength", "add": 5, "exchanges": 50}},
    )
    library = brawl_pack(tmp_path, **tray(boost, thug_hp=1))
    state = start(library).state

    result = use(state, library, "boost")
    assert state.combat is not None
    assert len(hero_mods(state)) == 1
    # Take the thug down so the fight ends with the modifier far from spent.
    while state.combat is not None and state.combat.outcome is None:
        result = answer(state, library, "block")
    assert "combat.end" in kinds(result) or state.combat is None
    assert hero_mods(state) == []


def test_a_modifier_that_stacks_adds_and_one_that_does_not_refreshes(
    tmp_path: Path,
) -> None:
    def modifier(stacks: bool) -> dict[str, Any]:
        return {
            "applyModifier": {
                "stat": "strength",
                "mult": 0.9,
                "exchanges": 5,
                "label": "Sapped",
                "stacks": stacks,
            }
        }

    sap, slap = item("sap", modifier(True)), item("slap", modifier(False))
    library = brawl_pack(tmp_path, **tray(sap, slap))
    state = start(library).state

    use(state, library, "sap")
    use(state, library, "sap")
    assert len(hero_mods(state)) == 2

    use(state, library, "slap")
    first = [m for m in hero_mods(state) if m.label == "Sapped"]
    # Replaced rather than added to: whatever carried that label on that stat
    # is gone, and one fresh modifier stands in its place.
    assert len(first) == 1 and first[0].source == "brawl:slap"
    use(state, library, "slap")
    again = [m for m in hero_mods(state) if m.label == "Sapped"]
    assert len(again) == 1
    assert again[0].expires_at_exchange > first[0].expires_at_exchange


def test_clear_modifier_removes_every_modifier_under_a_label(tmp_path: Path) -> None:
    hex_ = item(
        "hex",
        {
            "applyModifier": {
                "stat": "strength",
                "add": -5,
                "exchanges": 9,
                "label": "Hexed",
            }
        },
        {
            "applyModifier": {
                "stat": "speed",
                "add": -5,
                "exchanges": 9,
                "label": "Hexed",
            }
        },
        {
            "applyModifier": {
                "stat": "speed",
                "add": 1,
                "exchanges": 9,
                "label": "Other",
            }
        },
    )
    cure = item("cure", {"clearModifier": {"label": "Hexed"}})
    library = brawl_pack(tmp_path, **tray(hex_, cure))
    state = start(library).state

    use(state, library, "hex")
    assert {m.label for m in hero_mods(state)} == {"Hexed", "Other"}
    use(state, library, "cure")
    assert [m.label for m in hero_mods(state)] == ["Other"]


def test_an_exchange_modifier_cannot_be_applied_outside_a_fight(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    context = context_for(library, begin(library, "brawl").state)
    effect = Effect.model_validate(
        {"applyModifier": {"stat": "strength", "add": 1, "exchanges": 2}}
    )
    with pytest.raises(RuleError, match="during a fight"):
        apply_all([effect], context, source="test")


# ── Combat states ─────────────────────────────────────────────────────────────


def state_item(
    name: str, state: str, exchanges: int = 3, actor: str = "player"
) -> dict[str, Any]:
    return item(
        name, {"combatState": {"state": state, "exchanges": exchanges, "actor": actor}}
    )


def test_warded_halves_the_damage_taken(tmp_path: Path) -> None:
    control = item("water", {"say": "Glug."})
    ward = state_item("ward", "warded")
    library = brawl_pack(tmp_path, **tray(control, ward))

    plain = resolved(use(start(library).state, library, "water"))["damageTaken"]
    warded = resolved(use(start(library).state, library, "ward"))["damageTaken"]
    assert plain > 0
    assert warded == pytest.approx(plain / 2, abs=0.1)


def test_hastened_widens_the_window_by_half_again(tmp_path: Path) -> None:
    control = item("water", {"say": "Glug."})
    haste = state_item("haste", "hastened")
    library = brawl_pack(tmp_path, **tray(control, haste))

    def next_window(item_id: str) -> int:
        result = use(start(library).state, library, item_id)
        return int(
            next(
                e.payload()["windowMs"]
                for e in result.events
                if e.kind == "combat.tell"
            )
        )

    assert next_window("haste") == pytest.approx(next_window("water") * 1.5, abs=2)


def obscured_run(library: Any) -> list[tuple[str, bool, float]]:
    """Recover through thirty exchanges while obscured.

    Parameters
    ----------
    library : Library
        The pack.

    Returns
    -------
    list of tuple
        Per exchange: the kinds of state phases seen, whether a blow was
        turned aside, and the damage taken.
    """
    state = start(library).state
    rows: list[tuple[str, bool, float]] = []
    result = use(state, library, "fog")
    for _ in range(30):
        phases = [
            e.payload()["phase"]
            for e in result.events
            if e.kind == "combat.state" and e.payload()["state"] == "obscured"
        ]
        landed = resolved(result)
        if not landed["opening"]:
            rows.append(("/".join(phases), "trigger" in phases, landed["damageTaken"]))
        result = answer(state, library, "recover")
    return rows


def test_obscured_turns_about_half_the_blows_aside_deterministically(
    tmp_path: Path,
) -> None:
    fog = state_item("fog", "obscured", exchanges=40)
    library = brawl_pack(tmp_path, **tray(fog))

    rows = obscured_run(library)
    missed = [row for row in rows if row[1]]
    assert 5 < len(missed) < 25
    assert all(row[2] == 0.0 for row in missed)
    assert all(row[2] > 0.0 for row in rows if not row[1])
    # Same seed, same fog: a replay turns aside exactly the same blows.
    assert rows == obscured_run(library)


def test_a_state_says_when_it_begins_and_when_it_ends(tmp_path: Path) -> None:
    ward = state_item("ward", "warded", exchanges=2)
    library = brawl_pack(tmp_path, **tray(ward))
    state = start(library).state

    first = use(state, library, "ward")
    begun = [e.payload() for e in first.events if e.kind == "combat.state"]
    assert begun[0]["phase"] == "begin"
    assert begun[0]["state"] == "warded"
    assert begun[0]["exchanges"] == 2

    second = answer(state, library, "recover")
    ended = [e.payload() for e in second.events if e.kind == "combat.state"]
    assert [p["phase"] for p in ended] == ["end"]


def test_a_state_ends_with_the_fight(tmp_path: Path) -> None:
    ward = state_item("ward", "warded", exchanges=99)
    library = brawl_pack(tmp_path, **tray(ward, thug_hp=1))
    state = start(library).state

    use(state, library, "ward")
    seen: list[str] = []
    while state.combat is not None and state.combat.outcome is None:
        result = answer(state, library, "block")
        seen += [
            e.payload()["phase"] for e in result.events if e.kind == "combat.state"
        ]
    assert seen == ["end"]


def test_a_state_cannot_be_applied_outside_a_fight(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    context = context_for(library, begin(library, "brawl").state)
    effect = Effect.model_validate({"combatState": {"state": "warded", "exchanges": 2}})
    with pytest.raises(RuleError, match="during a fight"):
        apply_all([effect], context, source="test")


# ── Offensive spells ──────────────────────────────────────────────────────────


def test_a_fire_bolt_hurts_the_opponent_without_ending_the_fight(
    tmp_path: Path,
) -> None:
    bolt = item("fire-bolt", {"damage": {"actor": "opponent", "amount": 12}})
    library = brawl_pack(tmp_path, **tray(bolt))
    state = start(library).state

    result = use(state, library, "fire-bolt")
    thug = next(e for e in state.entities.values() if e.definition == "brawl:thug")
    assert thug.pools["hitpoints"] == 18
    assert "combat.end" not in kinds(result)
    # The exchange was spent on the spell, so the blow it was aimed at landed.
    assert resolved(result)["damageTaken"] > 0


def test_a_fire_bolt_can_finish_the_enemy(tmp_path: Path) -> None:
    bolt = item("fire-bolt", {"damage": {"actor": "opponent", "amount": 12}})
    library = brawl_pack(tmp_path, **tray(bolt, thug_hp=10))
    state = start(library).state

    result = use(state, library, "fire-bolt")
    ended = [e.payload() for e in result.events if e.kind == "combat.end"]
    assert ended and ended[-1]["outcome"] == "won"
    # It was dead before it could land the blow it was winding up.
    assert "combat.resolve" not in kinds(result)
    assert state.protagonist.pools["hitpoints"] == 400


def test_the_opponent_is_the_enemy_swinging_at_you_else_the_first_standing(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path, **tray())
    state = start(library).state
    context = context_for(library, state)
    thug = next(e for e in state.entities.values() if e.definition == "brawl:thug")
    assert context.actor("opponent") is thug

    assert state.combat is not None
    state.combat.tell = None
    assert context.actor("opponent") is thug

    state.combat = None
    assert context.actor("opponent") is None


# ── rules.onDefeat ────────────────────────────────────────────────────────────


def defeat_pack(root: Path, *, on_defeat: str | None, heal: bool) -> Any:
    """A brawl the hero cannot survive, on a game that loses at zero hitpoints.

    Parameters
    ----------
    root : Path
        Where to write it.
    on_defeat : str or None
        The manifest's `rules.onDefeat`.
    heal : bool
        Whether the `walk-it-off` scene restores hitpoints.

    Returns
    -------
    Library
        The loaded pack.
    """
    content = {
        "moves": [
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 60, "max": 60},
                "cost": 5,
            },
        ],
        "combatProfiles": [
            {"id": "hero-style", "moves": ["guard"]},
            {
                "id": "thug-style",
                "moves": ["swing"],
                "patterns": [{"sequence": ["swing"]}],
            },
        ],
        "entities": tray(hero_hp=20, thug_hp=300)["entities"],
        "locations": [
            {
                "id": "yard",
                "name": "The Yard",
                "scenes": ["pick-a-fight"],
                "entities": ["thug"],
                "exits": [],
            }
        ],
        "scenes": [
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [{"startCombat": {"against": "thug"}}],
            },
            {
                "id": "walk-it-off",
                "visible": False,
                "say": "You wake in the ditch, alive and ashamed.",
                "effects": (
                    [{"setStat": {"actor": "player", "stat": "hitpoints", "value": 10}}]
                    if heal
                    else [{"setFlag": {"entity": "player", "flag": "ashamed"}}]
                ),
            },
        ],
    }
    rules: dict[str, Any] = {}
    if on_defeat:
        rules["onDefeat"] = on_defeat
    manifest = {
        "name": "Defeat",
        "player": {"entity": "hero", "startLocation": "yard"},
        "rules": rules,
        "winConditions": [{"flag": {"entity": "hero", "flag": "done"}}],
        "loseConditions": [{"expr": "player.pools.hitpoints.current <= 0"}],
    }
    write_pack(
        root,
        "defeat",
        kind="game",
        files={"world.yml": content, "game.yml": {"game": manifest}},
    )
    return load_library(root / "defeat")


def lose_the_fight(library: Any) -> StepResult:
    result = step(begin(library, "defeat").state, Choose(0), library)
    for _ in range(10):
        if result.state.combat is None:
            break
        result = step(result.state, Respond("recover", 100), library)
    return result


def test_without_on_defeat_a_lost_fight_is_a_lost_game(tmp_path: Path) -> None:
    result = lose_the_fight(defeat_pack(tmp_path, on_defeat=None, heal=True))
    assert result.state.outcome is Outcome.LOST


def test_on_defeat_plays_after_a_lost_fight_and_can_make_it_a_setback(
    tmp_path: Path,
) -> None:
    result = lose_the_fight(defeat_pack(tmp_path, on_defeat="walk-it-off", heal=True))
    assert result.state.outcome is Outcome.PLAYING
    assert result.state.protagonist.pools["hitpoints"] == 10
    assert any(
        e.kind == "narrate" and "ditch" in e.payload()["text"] for e in result.events
    )


def test_on_defeat_that_leaves_the_player_at_zero_is_warned_about(
    tmp_path: Path,
) -> None:
    flagged = validate_library(
        defeat_pack(tmp_path / "a", on_defeat="walk-it-off", heal=False)
    )
    assert any(
        p.severity is Severity.WARNING and "onDefeat" in p.message
        for p in flagged.problems
    )
    healed = validate_library(
        defeat_pack(tmp_path / "b", on_defeat="walk-it-off", heal=True)
    )
    assert not any("onDefeat" in p.message for p in healed.problems)


def test_the_brief_lists_the_new_vocabulary() -> None:
    from mace.wizard.brief import effect_lines

    text = "\n".join(effect_lines())
    assert "`clearModifier`" in text
    assert "`combatState`" in text
    assert "exchanges" in text


def test_the_terminal_says_what_a_state_does() -> None:
    import io

    from mace.cli.play import Renderer
    from mace.engine.events import CombatStateChanged

    out = io.StringIO()
    renderer = Renderer(out, interactive=False, player="brawl:hero")
    renderer.names = {"brawl:hero": "Hero"}
    renderer.show(
        [
            CombatStateChanged("c#1", "brawl:hero", "warded", "begin", 3),
            CombatStateChanged("c#1", "brawl:hero", "warded", "end"),
        ]
    )
    assert out.getvalue().split("\n")[:-1] == [
        "  Hero is warded for 3 exchanges.",
        "  Hero is no longer warded.",
    ]
