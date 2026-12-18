"""`mace.balance`: measuring a fight at four skill levels.

The claim worth testing is the one docs/07-combat.md makes about its own
numbers: skill is monotone (knowing the enemy never hurts), a trivially weak
enemy is beaten by anyone who knows the game, and a measurement is
reproducible.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from conftest import write_pack
from mace.balance import SKILLS, PlayerOverrides, hostile_enemies, measure
from mace.content import Library, Severity, load_library, validate_paths


def fighter(ident: str, hp: int, **extra: Any) -> dict[str, Any]:
    """A hostile actor with its own combat profile.

    Parameters
    ----------
    ident : str
        Entity id; its profile is `<id>-style`.
    hp : int
        Hitpoints.
    **extra
        Further entity fields.

    Returns
    -------
    dict
        The entity.
    """
    return {
        "id": ident,
        "kind": "actor",
        "name": ident.title(),
        "disposition": "hostile",
        "stats": {
            "hitpoints": {"base": hp, "max": hp},
            "stamina": {"base": 40, "max": 40},
            "strength": {"base": 50},
            "speed": {"base": 50},
        },
        "combat": {"profile": f"{ident}-style"},
        **extra,
    }


def arena_pack(root: Path, **wallop: Any) -> Path:
    """A game with a hero, a trivially weak twig, and a real brute.

    Parameters
    ----------
    root : Path
        Where to write it.
    **wallop
        Extra fields for the brute's swing, for the validation note.

    Returns
    -------
    Path
        The pack directory.
    """
    swing = {
        "type": "slash",
        "tell": "It swings.",
        "windupMs": 1000,
        "counters": ["block"],
        "cost": 5,
    }
    content: dict[str, Any] = {
        "moves": [
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {"id": "poke", **swing, "damage": {"min": 1, "max": 1}},
            {"id": "wallop", **swing, "damage": {"min": 12, "max": 12}, **wallop},
        ],
        "combatProfiles": [
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "twig-style",
                "moves": ["guard", "poke"],
                "patterns": [{"sequence": ["poke"]}],
            },
            {
                "id": "brute-style",
                "moves": ["guard", "wallop"],
                "patterns": [{"sequence": ["wallop"]}],
            },
        ],
        "entities": [
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 40, "max": 40},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            fighter("twig", 3),
            fighter("brute", 40),
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
        ],
        "locations": [{"id": "yard", "name": "The Yard", "exits": []}],
    }
    manifest = {
        "name": "Arena",
        "player": {"entity": "hero", "startLocation": "yard"},
        "rules": {"combatMode": "reflex"},
        "winConditions": [{"flag": {"entity": "hero", "flag": "done"}}],
    }
    return write_pack(
        root,
        "arena",
        kind="game",
        files={"world.yml": content, "game.yml": {"game": manifest}},
    )


@pytest.fixture
def library(tmp_path: Path) -> Library:
    return load_library(arena_pack(tmp_path))


def test_a_game_with_hostile_actors_lists_them(library: Library) -> None:
    assert hostile_enemies(library, "arena") == ["arena:twig", "arena:brute"]


def test_a_trivially_weak_enemy_loses_to_a_veteran(library: Library) -> None:
    report = measure(library, "arena", [["twig"]], runs=20)
    assert report.fights[0].skills["veteran"].win_rate >= 0.95
    assert report.fights[0].skills["expert"].win_rate == 1.0


def test_skill_is_monotone(library: Library) -> None:
    report = measure(library, "arena", [["brute"]], runs=40)
    rates = [report.fights[0].skills[name].win_rate for name in SKILLS]
    assert rates == sorted(rates), rates
    assert rates[-1] > rates[0], "skill must matter against a real enemy"


def test_a_measurement_is_reproducible(library: Library) -> None:
    first = measure(library, "arena", [["brute"]], runs=10).record()
    second = measure(library, "arena", [["brute"]], runs=10).record()
    assert first == second


def test_no_enemies_named_measures_every_hostile_actor(library: Library) -> None:
    report = measure(library, "arena", runs=3)
    assert [f.label for f in report.fights] == ["arena:twig", "arena:brute"]


def test_group_fights_and_a_table_and_json(library: Library) -> None:
    report = measure(library, "arena", [["twig", "twig"]], runs=3)
    assert report.fights[0].enemies == ("arena:twig", "arena:twig")
    assert "arena:twig,arena:twig" in report.format()
    json.dumps(report.record())


def test_overrides_raise_the_ceiling_not_just_the_pool(library: Library) -> None:
    report = measure(
        library, "arena", [["twig"]], PlayerOverrides(hitpoints=90, strength=70), runs=3
    )
    assert report.player["hitpoints"] == 90
    assert report.player["strength"] == 70
    left = report.fights[0].skills["expert"].mean_hp_left
    # an expert wins untouched, so more than 40 left proves 90 was not clamped
    assert left is not None and left > 40


def test_more_hitpoints_never_hurt(library: Library) -> None:
    thin = measure(library, "arena", [["brute"]], runs=30).fights[0]
    thick = measure(
        library, "arena", [["brute"]], PlayerOverrides(hitpoints=120), runs=30
    ).fights[0]
    assert thick.skills["novice"].win_rate >= thin.skills["novice"].win_rate


def test_an_unknown_enemy_is_an_error_not_a_zero(library: Library) -> None:
    with pytest.raises(ValueError, match="not an actor"):
        measure(library, "arena", [["ghost"]], runs=1)


def test_the_library_is_left_as_it_was(library: Library) -> None:
    measure(library, "arena", [["twig"]], runs=1)
    assert "zz-balance-arena" not in library.pack("arena").locations


def test_a_short_sweet_band_is_noted_not_warned(tmp_path: Path) -> None:
    root = arena_pack(
        tmp_path,
        range={"min": 0.0, "max": 3.0, "sweetMin": 0.5, "sweetMax": 2.0},
    )
    report = validate_paths(root)
    found = [p for p in report.problems if "rarely land" in p.message]
    assert [p.object_id for p in found] == ["wallop"]
    assert found[0].severity is Severity.NOTE


def answer_pack(root: Path, guard: str, duck: str) -> Path:
    """The brute's arena again, with the hero's two answers renamed.

    Parameters
    ----------
    root : Path
        Where to write it.
    guard, duck : str
        The defense types of the answer that beats the brute's swing and of
        the one that does not.

    Returns
    -------
    Path
        The pack directory.
    """
    content: dict[str, Any] = {
        "moves": [
            {"id": "guard", "kind": "defense", "type": guard, "cost": 4},
            {"id": "duck", "kind": "defense", "type": duck, "cost": 3},
            {
                "id": "wallop",
                "type": "slash",
                "tell": "It swings.",
                "windupMs": 1000,
                "counters": [guard],
                "cost": 5,
                "damage": {"min": 12, "max": 12},
            },
        ],
        "combatProfiles": [
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "brute-style",
                "moves": ["wallop"],
                "patterns": [{"sequence": ["wallop"]}],
            },
        ],
        "entities": [
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 40, "max": 40},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            fighter("brute", 40),
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
        ],
        "locations": [{"id": "yard", "name": "The Yard", "exits": []}],
    }
    manifest = {
        "name": "Arena",
        "player": {"entity": "hero", "startLocation": "yard"},
        "rules": {"combatMode": "reflex"},
        "winConditions": [{"flag": {"entity": "hero", "flag": "done"}}],
    }
    return write_pack(
        root,
        "arena",
        kind="game",
        files={"world.yml": content, "game.yml": {"game": manifest}},
    )


def test_a_wrong_read_is_one_of_the_players_own_answers(tmp_path: Path) -> None:
    """Renaming a game's answers must not change what a fight measures.

    The simulated player's wrong reads used to come from a fixed list of
    fantasy answers, so a game whose answers were its own (a paddle's
    `bow-into-it`, a cockpit's `ease-back`) had every wrong read refused and
    retried for free, and a novice looked as good as an expert.
    """
    plain = load_library(answer_pack(tmp_path / "plain", "block", "dodge"))
    own = load_library(answer_pack(tmp_path / "own", "tack", "jibe"))
    first = measure(plain, "arena", [["brute"]], runs=20).record()
    second = measure(own, "arena", [["brute"]], runs=20).record()
    assert first["fights"] == second["fights"]
