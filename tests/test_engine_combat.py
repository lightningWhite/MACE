"""Tempo combat: the arithmetic, the loop, and the claim it all exists for.

The claim is in docs/07-combat.md and it is falsifiable:

> A player who has fought three trolls beats the fourth more reliably than a
> player who hasn't — with an identical character sheet.

Most of what follows is machinery, but `test_reading_an_enemy_wins_fights` is
the acceptance test. If it ever fails, the system has failed and the tuning
constants are the thing to argue about, not the test.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import write_pack
from mace.content import Library, load_library
from mace.engine.actions import ChangeCombatMode, ChangeSpeed, Choose, Respond, Travel
from mace.engine.combat import fight as combat
from mace.engine.combat import resolution, roster
from mace.engine.combat.resolution import Outcome
from mace.engine.combat.roster import UNARMED, UNARMED_RANGE
from mace.engine.conditions import RuleError
from mace.engine.state import GameState
from mace.engine.step import StepResult, begin, context_for, spawn, step

# ── The arithmetic ────────────────────────────────────────────────────────────


def test_speed_widens_the_window_and_nothing_else() -> None:
    """Stats widen the door; the player still has to walk through it."""
    assert resolution.window_ms(1400, 50) == 1400
    assert resolution.window_ms(1400, 70) == 1540
    assert resolution.window_ms(1400, 30) == 1260


def test_speed_widens_the_step_the_same_way_it_widens_the_window() -> None:
    assert resolution.move_step(3.0, 50) == 3.0
    assert resolution.move_step(3.0, 70) == 3.3
    assert resolution.move_step(3.0, 30) == 2.7
    assert resolution.move_step(3.0, -150) == 0.0


def test_the_sweet_spot_sits_late() -> None:
    """The reflex asked for is holding your nerve, not twitching early."""
    window = 1000
    assert resolution.precision_of(750, window) == 1.0
    assert resolution.precision_of(0, window) == 0.0
    assert resolution.precision_of(375, window) < resolution.precision_of(700, window)


def test_a_move_cannot_connect_outside_its_band() -> None:
    assert resolution.range_factor(2.0, 3.0, 5.0, 3.5, 4.5) == 0.0
    assert resolution.range_factor(6.0, 3.0, 5.0, 3.5, 4.5) == 0.0


def test_the_sweet_spot_of_a_range_is_flat() -> None:
    """Inside `[sweetMin, sweetMax]` a move is equally good anywhere in it."""
    assert resolution.range_factor(3.5, 3.0, 5.0, 3.5, 4.5) == 1.0
    assert resolution.range_factor(4.0, 3.0, 5.0, 3.5, 4.5) == 1.0
    assert resolution.range_factor(4.5, 3.0, 5.0, 3.5, 4.5) == 1.0


def test_range_effectiveness_ramps_toward_the_edges() -> None:
    close = resolution.range_factor(3.2, 3.0, 5.0, 3.5, 4.5)
    closer_to_min = resolution.range_factor(3.05, 3.0, 5.0, 3.5, 4.5)
    assert 0.0 < closer_to_min < close < 1.0

    far = resolution.range_factor(4.8, 3.0, 5.0, 3.5, 4.5)
    closer_to_max = resolution.range_factor(4.95, 3.0, 5.0, 3.5, 4.5)
    assert 0.0 < closer_to_max < far < 1.0


def test_no_roll_decides_a_read_or_a_timing() -> None:
    """The guarantee that makes practice worth it, checked as a signature.

    There is nowhere to put a seed, which is the point: a player who reads and
    times perfectly cannot lose to dice.
    """
    for _ in range(2):
        assert resolution.outcome_of(correct=True, precision=1.0) is Outcome.COUNTER
        assert resolution.outcome_of(correct=True, precision=0.0) is Outcome.ABSORBED
        assert resolution.outcome_of(correct=False, precision=1.0) is Outcome.GLANCING
        assert resolution.outcome_of(correct=False, precision=0.0) is Outcome.CLEAN


def test_a_right_read_timed_late_beats_a_wrong_read_timed_well() -> None:
    """The ordering the four outcomes promise, at the worst defense there is."""
    worst_mitigation = 0.5
    absorbed = resolution.damage_taken(
        10.0, Outcome.ABSORBED, precision=0.0, mitigation=worst_mitigation
    )
    glancing = resolution.damage_taken(
        10.0, Outcome.GLANCING, precision=1.0, mitigation=0.0
    )
    assert absorbed < glancing


def test_a_counter_takes_nothing() -> None:
    assert (
        resolution.damage_taken(20.0, Outcome.COUNTER, precision=0.6, mitigation=0.0)
        == 0.0
    )


def test_guessing_costs_more_than_knowing() -> None:
    assert resolution.stamina_cost(8.0, correct=False) > resolution.stamina_cost(
        8.0, correct=True
    )


def test_momentum_builds_on_reads_and_a_clean_hit_takes_it_all() -> None:
    momentum = 0
    for _ in range(5):
        momentum = resolution.momentum_after(momentum, Outcome.COUNTER)
    assert resolution.multiplier(momentum) == max(resolution.MOMENTUM_LADDER)
    assert resolution.momentum_after(momentum, Outcome.CLEAN) == 0


def test_elapsed_times_are_quantized_for_replay() -> None:
    """Two machines that read 812 ms and 814 ms must resolve the same exchange."""
    assert resolution.quantize(812) == resolution.quantize(814)
    assert resolution.quantize(-5) == 0


def test_skill_lifts_a_sloppy_answer_but_never_to_a_clean_one() -> None:
    sloppy = 0.2
    assert resolution.eased(sloppy, 0.0) == sloppy
    assert sloppy < resolution.eased(sloppy, 100.0) < 1.0


# ── Time pressure ─────────────────────────────────────────────────────────────


def test_the_clock_can_be_asked_to_press_less_hard() -> None:
    """docs/10 § Accessibility: reflex mode for people who want it slower."""
    assert resolution.window_ms(1400, 50, 2.0) == 2800
    assert resolution.window_ms(1400, 50, 0.5) == 700


def test_a_wider_window_is_not_an_easier_one_to_aim_at() -> None:
    """The setting is a longer door, not a bigger target.

    Precision is measured against the window the player was actually given,
    so the sweet spot stays three quarters of the way through whatever they
    were given. Otherwise a slower clock would quietly be an easier fight.
    """
    for window in (700, 1400, 2800):
        assert resolution.precision_of(int(window * 0.75), window) == 1.0
        assert resolution.precision_of(int(window * 0.25), window) < 0.05


# ── A fight, end to end ───────────────────────────────────────────────────────


def brawl_pack(root: Path, *, mode: str = "reflex", **overrides: Any) -> Library:
    """A pack with one fighter, one enemy, and one move each way.

    Parameters
    ----------
    root : Path
        Where to write it.
    mode : str
        The game's default combat mode.
    **overrides
        Collections to replace wholesale.

    Returns
    -------
    Library
        The loaded library.
    """
    content: dict[str, Any] = {
        "moves": [
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "cost": 5,
            },
        ],
        "combatProfiles": [
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "thug-style",
                "moves": ["guard", "swing"],
                "tellClarity": 0.6,
                "patterns": [{"sequence": ["swing"]}],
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
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "description": "A big man with a split lip and nowhere to be.",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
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
                "effects": [
                    {
                        "startCombat": {
                            "against": "thug",
                            "onWin": "you-won",
                            "onFlee": "you-ran",
                        }
                    }
                ],
            },
            {"id": "you-won", "visible": False, "say": "He stays down."},
            {"id": "you-ran", "visible": False, "say": "You run."},
        ],
    }
    content.update(overrides)
    manifest = {
        "name": "Brawl",
        "player": {"entity": "hero", "startLocation": "yard"},
        "rules": {"combatMode": mode},
        "winConditions": [{"flag": {"entity": "hero", "flag": "done"}}],
    }
    write_pack(
        root,
        "brawl",
        kind="game",
        files={"world.yml": content, "game.yml": {"game": manifest}},
    )
    return load_library(root / "brawl")


def start(library: Library, seed: str = "brawl") -> StepResult:
    """Begin a brawl and pick the fight.

    Parameters
    ----------
    library : Library
        The loaded pack.
    seed : str
        The session seed.

    Returns
    -------
    StepResult
        The step that started the fight.
    """
    result = begin(library, "brawl", seed=seed)
    return step(result.state, Choose(0), library)


def answer(
    state: GameState,
    library: Library,
    response: str,
    *,
    share: float = 0.75,
    move_by: float | None = None,
) -> StepResult:
    """Answer whatever is currently telegraphed.

    Parameters
    ----------
    state : GameState
        The playthrough.
    library : Library
        The loaded pack.
    response : str
        What to answer with.
    share : float
        Where in the window to commit, as a share of it. 0.75 is the sweet
        spot; anything else is deliberately worse.
    move_by : float or None
        Feet to close or open alongside the answer.

    Returns
    -------
    StepResult
        The step.
    """
    tell = state.combat.tell if state.combat else None
    assert tell is not None
    return step(
        state,
        Respond(response, int(tell.window_ms * share), move_by),
        library,
    )


def kinds(result: StepResult) -> list[str]:
    """The kinds of a step's events, in order.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    list of str
        Event kinds.
    """
    return [event.kind for event in result.events]


def resolved(result: StepResult) -> dict[str, Any]:
    """The payload of a step's `combat.resolve` event.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    dict
        The payload.
    """
    return next(e.payload() for e in result.events if e.kind == "combat.resolve")


def began(result: StepResult) -> dict[str, Any]:
    """The payload of a step's `combat.begin` event.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    dict
        The payload.
    """
    return next(e.payload() for e in result.events if e.kind == "combat.begin")


def reads_for(result: StepResult, actor: str) -> list[str]:
    """One combatant's `reads` lines out of a step's `combat.begin` event.

    Parameters
    ----------
    result : StepResult
        The step.
    actor : str
        Qualified instance id.

    Returns
    -------
    list of str
        Its reads, empty if there are none.
    """
    combatant = next(c for c in began(result)["combatants"] if c["actor"] == actor)
    reads: list[str] = combatant["reads"]
    return reads


def test_combat_begin_says_who_you_face_and_what_they_wield(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    combatants = {c["name"]: c for c in began(start(library))["combatants"]}

    thug = combatants["Thug"]
    assert thug["description"] == "A big man with a split lip and nowhere to be."
    assert thug["wielding"] is None  # bare-handed
    hero = combatants["Hero"]
    assert hero["description"] is None
    assert hero["wielding"] == "Club"


def test_a_fight_telegraphs_before_it_asks(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    assert "combat.begin" in kinds(result)
    assert kinds(result).index("combat.tell") < kinds(result).index("combat.responses")


def test_the_menu_is_replaced_by_the_fight(tmp_path: Path) -> None:
    """A list of roads to walk down in the middle of a fight would be a lie."""
    library = brawl_pack(tmp_path)
    result = start(library)
    assert "choices" not in kinds(result)
    assert result.state.pending is None


def test_everything_but_looking_waits_until_the_fight_is_over(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    refused = step(result.state, Choose(0), library)
    assert any(
        e.payload().get("message", "").startswith("you are in the middle")
        for e in refused.events
        if e.kind == "engine.rule-failed"
    )


def test_a_right_read_timed_well_takes_nothing_and_hits_back(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    result = answer(result.state, library, "block")
    payload = resolved(result)
    assert payload["result"] == "counter"
    assert payload["damageTaken"] == 0.0
    assert payload["damageDealt"] > 0.0


def test_a_wrong_read_timed_well_still_hurts_less_than_a_bad_one(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    sharp = answer(start(library).state, library, "dodge")
    sloppy = answer(start(library).state, library, "dodge", share=0.05)
    assert resolved(sharp)["result"] == "glancing"
    assert resolved(sloppy)["result"] == "clean"
    assert resolved(sharp)["damageTaken"] < resolved(sloppy)["damageTaken"]


# ── Relative-to-player values ────────────────────────────────────────────────


def test_a_moves_relative_damage_resolves_against_the_players_own_hitpoints(
    tmp_path: Path,
) -> None:
    """A move's `damage` authored `relativeToPlayer` rolls off the player's cap.

    `swing` is authored to deal half the player's own max hitpoints, every
    time, regardless of who is wearing them. Hero opens at 40 hitpoints, so a
    fully unmitigated hit should land for exactly 20 — the `_incoming` path,
    which reads `move.damage`, not `defender.weapon_damage`.
    """
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {
                    "min": {"relativeToPlayer": {"stat": "hitpoints", "factor": 0.5}},
                    "max": {"relativeToPlayer": {"stat": "hitpoints", "factor": 0.5}},
                },
                "cost": 5,
            },
        ],
    )
    result = start(library)
    # "dodge" is not in `swing.counters`, and a rushed answer reads as CLEAN —
    # full, unmitigated damage.
    result = answer(result.state, library, "dodge", share=0.05)
    payload = resolved(result)
    assert payload["result"] == "clean"
    assert payload["damageTaken"] == 20.0


def test_a_weapons_relative_damage_resolves_against_the_players_own_hitpoints(
    tmp_path: Path,
) -> None:
    """An item's `damage` authored `relativeToPlayer` reaches the `_opening` path.

    The club is authored to deal a quarter of the player's own max hitpoints
    on a clean counter — a different read site (`defender.weapon_damage`)
    than a move's own damage.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {
                        "min": {
                            "relativeToPlayer": {"stat": "hitpoints", "factor": 0.25}
                        },
                        "max": {
                            "relativeToPlayer": {"stat": "hitpoints", "factor": 0.25}
                        },
                    },
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = answer(start(library).state, library, "block")
    payload = resolved(result)
    assert payload["result"] == "counter"
    assert payload["damageDealt"] > 0.0


def test_a_stat_base_relative_to_the_player_resolves_once_at_spawn(
    tmp_path: Path,
) -> None:
    """A monster's `hitpoints.base` set to 3x the player's own resolves once.

    A later change to the player's own hitpoints *cap* must not retroactively
    rescale an already-spawned monster — only a freshly spawned one should
    reflect the new number.
    """
    entities = [
        {
            "id": "hero",
            "kind": "actor",
            "name": "Hero",
            "playable": True,
            "stats": {
                "hitpoints": {"base": 40, "max": 40},
                "stamina": {"base": 30, "max": 30},
                "strength": {"base": 50},
                "speed": {"base": 50},
            },
            "combat": {"profile": "hero-style"},
            "equipment": {"mainHand": "club"},
        },
        {
            "id": "thug",
            "kind": "actor",
            "name": "Thug",
            "stats": {
                "hitpoints": {
                    "base": {"relativeToPlayer": {"stat": "hitpoints", "factor": 3}},
                    "max": 200,
                },
                "stamina": {"base": 30, "max": 30},
                "strength": {"base": 50},
                "speed": {"base": 50},
            },
            "combat": {"profile": "thug-style"},
            "inventory": [{"item": "purse", "qty": 3}],
        },
        {
            "id": "club",
            "kind": "item",
            "name": "Club",
            "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
        },
        {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
    ]
    library = brawl_pack(tmp_path, entities=entities)
    opened = begin(library, "brawl", seed="brawl")
    state = opened.state
    context = context_for(library, state)
    location = state.protagonist.location

    first_id = spawn("thug", context, location)
    assert state.entities[first_id].pools["hitpoints"] == 120.0

    # Growing the player's own cap (the `raiseMax` mechanism) must not
    # rescale the monster already spawned against the old cap...
    state.protagonist.stat_caps["hitpoints"] = 360.0
    assert state.entities[first_id].pools["hitpoints"] == 120.0

    # ...but a monster spawned fresh afterward should reflect the new cap.
    second_id = spawn("thug", context, location)
    assert state.entities[second_id].pools["hitpoints"] == 1200.0


def test_committing_after_the_window_is_simply_too_late(tmp_path: Path) -> None:
    """Late is not slow. An answer that lands after the blow was never made."""
    library = brawl_pack(tmp_path)
    result = answer(start(library).state, library, "block", share=1.5)
    assert resolved(result)["precision"] == 0.0
    assert resolved(result)["result"] == "absorbed"


def test_an_answer_the_fighter_does_not_have_is_refused(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    refused = step(result.state, Respond("pirouette", 700), library)
    assert any(e.kind == "engine.rule-failed" for e in refused.events)


def test_winning_takes_what_the_loser_carried(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    for _ in range(40):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
    ended = next(e for e in result.events if e.kind == "combat.end")
    assert ended.payload()["outcome"] == "won"
    assert result.state.protagonist.inventory["brawl:purse"] == 3


def test_the_winning_scene_plays_afterwards(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    for _ in range(40):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
    assert "He stays down." in [
        e.payload()["text"] for e in result.events if e.kind == "narrate"
    ]


def routing_pack(root: Path, *, rout_text: str | None) -> Library:
    """Two foes: a skulker that runs when hurt, and a thug that never does.

    Parameters
    ----------
    root : Path
        Where to write it.
    rout_text : str or None
        The skulker's `routText`.

    Returns
    -------
    Library
        The loaded library.
    """
    stats = {
        "hitpoints": {"base": 30, "max": 30},
        "stamina": {"base": 30, "max": 30},
        "strength": {"base": 50},
        "speed": {"base": 50},
    }
    skulker_style: dict[str, Any] = {
        "id": "skulker-style",
        "moves": ["guard", "swing"],
        "patterns": [{"sequence": ["swing"]}],
        "fleeThreshold": 0.99,
    }
    if rout_text is not None:
        skulker_style["routText"] = rout_text
    return brawl_pack(
        root,
        combatProfiles=[
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "thug-style",
                "moves": ["guard", "swing"],
                "patterns": [{"sequence": ["swing"]}],
            },
            skulker_style,
        ],
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {**stats, "hitpoints": {"base": 400, "max": 400}},
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": stats,
                "combat": {"profile": "thug-style"},
            },
            {
                "id": "skulker",
                "kind": "actor",
                "name": "Skulker",
                "stats": stats,
                "combat": {"profile": "skulker-style"},
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
        ],
        locations=[
            {
                "id": "yard",
                "name": "The Yard",
                "scenes": ["pick-a-fight"],
                "entities": ["thug", "skulker"],
                "exits": [],
            }
        ],
        scenes=[
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [
                    {
                        "startCombat": {
                            "against": ["skulker", "thug"],
                            "onWin": "you-won",
                        }
                    }
                ],
            },
            {"id": "you-won", "visible": False, "say": "Done."},
        ],
    )


def fight_out(library: Library) -> list[Any]:
    """Block every blow until the fight is over; return every event."""
    result = start(library)
    seen = list(result.events)
    for _ in range(200):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
        seen.extend(result.events)
    return seen


def test_a_foe_that_breaks_is_announced_once_with_the_authors_line(
    tmp_path: Path,
) -> None:
    library = routing_pack(tmp_path, rout_text="The skulker bolts.")
    seen = fight_out(library)
    routs = [e.payload() for e in seen if e.kind == "combat.routed"]
    assert len(routs) == 1
    assert routs[0]["name"] == "Skulker"
    assert routs[0]["text"] == "The skulker bolts."


def test_a_rout_without_text_carries_null(tmp_path: Path) -> None:
    seen = fight_out(routing_pack(tmp_path, rout_text=None))
    routs = [e.payload() for e in seen if e.kind == "combat.routed"]
    assert len(routs) == 1 and routs[0]["text"] is None


def test_an_empty_rout_text_is_the_same_as_none(tmp_path: Path) -> None:
    seen = fight_out(routing_pack(tmp_path, rout_text=""))
    routs = [e.payload() for e in seen if e.kind == "combat.routed"]
    assert len(routs) == 1 and routs[0]["text"] is None


def test_opponent_skips_a_foe_that_has_fled(tmp_path: Path) -> None:
    library = routing_pack(tmp_path, rout_text=None)
    result = start(library)
    for _ in range(200):
        fight = result.state.combat
        assert fight is not None
        if any(c.routed for c in fight.combatants):
            break
        result = answer(result.state, library, "block")
    assert fight is not None
    fled = next(c for c in fight.combatants if c.routed)
    foe = context_for(library, result.state).opponent()
    assert foe is not None
    assert foe is not result.state.entities.get(fled.actor)


def test_the_end_of_a_fight_says_who_fell_and_who_fled(tmp_path: Path) -> None:
    seen = fight_out(routing_pack(tmp_path, rout_text=None))
    ended = next(e for e in seen if e.kind == "combat.end").payload()
    assert ended["outcome"] == "won"
    fates = {one["name"]: one["fate"] for one in ended["fates"]}
    assert fates == {"Skulker": "fled", "Thug": "fell"}


def test_a_players_time_pressure_widens_every_window(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)

    windows = {}
    for pressure in (0.5, 1.0, 2.0):
        opened = begin(library, "brawl", seed="brawl", time_pressure=pressure)
        result = step(opened.state, Choose(0), library)
        tell = result.state.combat.tell if result.state.combat else None
        assert tell is not None
        windows[pressure] = tell.window_ms

    assert windows[0.5] > windows[1.0] > windows[2.0]
    assert windows[0.5] == pytest.approx(windows[1.0] * 2, rel=0.01)
    assert windows[2.0] == pytest.approx(windows[1.0] / 2, rel=0.01)


def test_the_clock_cannot_be_pressed_out_of_existence(tmp_path: Path) -> None:
    """A setting that reached zero would divide the window away entirely."""
    library = brawl_pack(tmp_path)
    opened = begin(library, "brawl", seed="brawl", time_pressure=0.0)
    result = step(opened.state, Choose(0), library)
    tell = result.state.combat.tell if result.state.combat else None
    assert tell is not None
    assert tell.window_ms > 0


def test_leaving_the_clock_alone_changes_nothing(tmp_path: Path) -> None:
    """The default has to be inert, or every golden file is a lie."""
    library = brawl_pack(tmp_path)
    plain = step(begin(library, "brawl", seed="brawl").state, Choose(0), library)
    asked = step(
        begin(library, "brawl", seed="brawl", time_pressure=1.0).state,
        Choose(0),
        library,
    )
    assert [event.record() for event in plain.events] == [
        event.record() for event in asked.events
    ]


# ── Changing the pace mid-game ──────────────────────────────────────────────


def test_speed_can_change_before_the_next_fight(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)

    plain = step(begin(library, "brawl", seed="brawl").state, Choose(0), library)
    tell = plain.state.combat.tell if plain.state.combat else None
    assert tell is not None
    plain_window = tell.window_ms

    opened = begin(library, "brawl", seed="brawl")
    changed = step(opened.state, ChangeSpeed(2.0), library)
    assert changed.state.time_pressure == 2.0
    assert [event.kind for event in changed.events] == [
        "settings.speed-changed",
        "world.status",
    ]

    fought = step(changed.state, Choose(0), library)
    fought_tell = fought.state.combat.tell if fought.state.combat else None
    assert fought_tell is not None
    assert fought_tell.window_ms == pytest.approx(plain_window / 2, rel=0.01)


def test_speed_cannot_be_set_outside_its_bounds(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    opened = begin(library, "brawl", seed="brawl")
    refused = step(opened.state, ChangeSpeed(20.0), library)
    assert any(
        e.kind == "engine.rule-failed" and "between" in str(e.payload()["message"])
        for e in refused.events
    )
    assert refused.state.time_pressure == 1.0


def test_combat_mode_can_change_before_the_next_fight(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path, mode="reflex")
    opened = begin(library, "brawl", seed="brawl")
    changed = step(opened.state, ChangeCombatMode("tactical"), library)
    assert changed.state.combat_mode == "tactical"
    assert [event.kind for event in changed.events] == [
        "settings.combat-mode-changed",
        "world.status",
    ]

    fought = step(changed.state, Choose(0), library)
    began = next(e for e in fought.events if e.kind == "combat.begin")
    assert began.payload()["mode"] == "tactical"


def test_combat_mode_rejects_anything_that_is_not_a_mode(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    opened = begin(library, "brawl", seed="brawl")
    refused = step(opened.state, ChangeCombatMode("berserk"), library)
    assert any(
        e.kind == "engine.rule-failed"
        and "not a combat mode" in str(e.payload()["message"])
        for e in refused.events
    )
    assert refused.state.combat_mode is None


def test_settings_cannot_change_mid_fight(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    refused = step(result.state, ChangeSpeed(2.0), library)
    assert any(
        e.payload().get("message", "").startswith("you are in the middle")
        for e in refused.events
        if e.kind == "engine.rule-failed"
    )
    assert refused.state.time_pressure == 1.0


def test_a_fight_never_moves_the_world_clock(tmp_path: Path) -> None:
    """Combat happens inside a tick; its clock is milliseconds, not hours."""
    library = brawl_pack(tmp_path)
    result = start(library)
    before = result.state.tick
    for _ in range(40):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
    assert result.state.tick == before


def test_a_defeated_enemy_that_the_fight_found_stays_where_it_was(
    tmp_path: Path,
) -> None:
    """A fight tidies away what it made and leaves alone what it found."""
    library = brawl_pack(tmp_path)
    result = start(library)
    assert "brawl:thug" in result.state.entities
    for _ in range(40):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
    assert "brawl:thug" in result.state.entities


def test_fighting_something_standing_here_does_not_conjure_a_second_one(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    thugs = [
        entity
        for entity in result.state.entities.values()
        if entity.definition == "brawl:thug"
    ]
    assert len(thugs) == 1


def test_repeating_a_reference_makes_another_of_it(tmp_path: Path) -> None:
    """`against: [wolf, wolf]` is two wolves, not one wolf twice."""
    library = brawl_pack(
        tmp_path,
        scenes=[
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [{"startCombat": {"against": ["thug", "thug", "thug"]}}],
            }
        ],
    )
    result = start(library)
    assert result.state.combat is not None
    assert len(result.state.combat.standing("enemy")) == 3


def test_a_correct_read_teaches_the_weapon_and_the_enemy(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = answer(start(library).state, library, "block")
    player = result.state.protagonist
    assert player.skills["brawl:club"] > 0.0
    assert player.familiarity["brawl:thug-style"] == 1


# ── Gear and range ────────────────────────────────────────────────────────────


def fighter(library: Library, tmp_path: Path) -> roster.Fighter:
    """The player's `Fighter`, freshly resolved at the start of a brawl.

    Parameters
    ----------
    library : Library
        The loaded pack.
    tmp_path : Path
        Unused — present so callers read like every other test here.

    Returns
    -------
    Fighter
        The player's fighter, as `fighter_for` would build it for the first
        exchange.
    """
    del tmp_path
    result = start(library)
    context = context_for(library, result.state)
    assert context.state.combat is not None
    combatant = next(
        c for c in context.state.combat.combatants if c.actor == context.state.player
    )
    return roster.fighter_for(combatant, context, cache={})


def test_a_weapons_range_becomes_the_fighters_weapon_range(tmp_path: Path) -> None:
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 4},
                    "range": {"min": 3, "max": 5, "sweetMin": 3.5, "sweetMax": 4.5},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    fought = fighter(library, tmp_path)
    assert fought.weapon == "brawl:club"
    assert fought.weapon_range.min == 3
    assert fought.weapon_range.max == 5


def test_a_fight_opens_at_the_edge_of_the_players_own_weapon(tmp_path: Path) -> None:
    """A fight's starting distance comes from whatever the player has armed.

    Not the weapon's hard `max` — that's the point at which it's already
    down to zero effectiveness, and starting a fight there would mean every
    fighter's first exchange opens with a useless weapon. `sweetMax`, the
    far edge of where it's still fully effective, is what "at range" means
    here (docs/07-combat.md § Range).

    `swing` is given a wide range so the thug never has a reason to close
    in — this test is isolated to the engagement rule, not the separate
    "an enemy moves toward what it can reach" behavior.
    """
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": {"min": 0, "max": 100, "sweetMin": 0, "sweetMax": 100},
                "cost": 5,
            },
        ],
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "bow"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "bow",
                "kind": "item",
                "name": "Bow",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 9},
                    "range": {"min": 10, "max": 80, "sweetMin": 20, "sweetMax": 40},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    fight = result.state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    hero = next(c for c in fight.combatants if c.side == "player")
    assert abs(thug.position - hero.position) == 40.0


def test_a_surprise_attack_opens_at_melee_regardless_of_the_players_weapon(
    tmp_path: Path,
) -> None:
    """`surprise: true` skips the player's own weapon entirely.

    Same bow-wielding hero as the fight-opens-at-range test, but the scene
    marks this one an ambush — there was no time to bring the bow up, so it
    opens at the melee default instead of the bow's own sweet spot.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "bow"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "bow",
                "kind": "item",
                "name": "Bow",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 9},
                    "range": {"min": 10, "max": 80, "sweetMin": 20, "sweetMax": 40},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
        scenes=[
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [
                    {
                        "startCombat": {
                            "against": "thug",
                            "surprise": True,
                            "onWin": "you-won",
                            "onFlee": "you-ran",
                        }
                    }
                ],
            },
            {"id": "you-won", "visible": False, "say": "He stays down."},
            {"id": "you-ran", "visible": False, "say": "You run."},
        ],
    )
    result = start(library)
    fight = result.state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    hero = next(c for c in fight.combatants if c.side == "player")
    assert abs(thug.position - hero.position) == UNARMED_RANGE.sweet_max


def test_a_weapon_with_no_range_falls_back_to_the_unarmed_default(
    tmp_path: Path,
) -> None:
    """A club with no `range` authored is still a weapon — just melee by default."""
    library = brawl_pack(tmp_path)
    fought = fighter(library, tmp_path)
    assert fought.weapon == "brawl:club"
    assert fought.weapon_range == UNARMED_RANGE


def test_bare_hands_fall_back_to_the_unarmed_range(tmp_path: Path) -> None:
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    fought = fighter(library, tmp_path)
    assert fought.weapon is None
    assert fought.weapon_damage == UNARMED
    assert fought.weapon_range == UNARMED_RANGE


def test_an_exhausted_weapon_stops_counting_as_gear(tmp_path: Path) -> None:
    """`ammo: 0` left in state drops a weapon out of `_gear` entirely.

    The player is still holding the spent rock — nothing here unequips it —
    but it can no longer be `weapon`/`weapon_damage`/`weapon_range`, the same
    as if the slot were empty.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "rock"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "rock",
                "kind": "item",
                "name": "Rock",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 2, "max": 5},
                    "ammo": 1,
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    context = context_for(library, result.state)
    result.state.protagonist.ammo["brawl:rock"] = 0
    combatant = next(
        c
        for c in context.state.combat.combatants  # type: ignore[union-attr]
        if c.actor == context.state.player
    )
    fought = roster.fighter_for(combatant, context, cache={})
    assert fought.weapon is None
    assert fought.weapon_damage == UNARMED
    assert fought.weapon_range == UNARMED_RANGE


def test_a_landed_counter_spends_the_weapon_that_dealt_it(tmp_path: Path) -> None:
    """`ammo` actually counts down when a counter reads `weapon_damage`.

    A rock thrown for a clean counter is the one shot it had — `state.ammo`
    should show it spent afterward, and the next roster resolution should
    already have dropped the hero back to bare hands.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "rock"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "rock",
                "kind": "item",
                "name": "Rock",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 2, "max": 5},
                    "ammo": 1,
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    result = answer(result.state, library, "block")
    payload = resolved(result)
    assert payload["result"] == "counter"
    assert result.state.protagonist.ammo["brawl:rock"] == 0

    context = context_for(library, result.state)
    combatant = next(
        c
        for c in context.state.combat.combatants  # type: ignore[union-attr]
        if c.actor == context.state.player
    )
    fought = roster.fighter_for(combatant, context, cache={})
    assert fought.weapon is None
    assert fought.weapon_damage == UNARMED
    assert fought.weapon_range == UNARMED_RANGE


def test_retreating_can_pull_an_attack_out_of_its_own_range(tmp_path: Path) -> None:
    """Range is re-checked at resolution, not just when the move was chosen.

    `swing`'s band covers melee engagement, so it telegraphs normally — the
    enemy never needs to close in. Retreating far enough while answering
    pulls the defender back out of that band before the exchange resolves,
    so even a wrong, badly-timed read takes no damage. This is what a
    ranged weapon's owner actually does with `moveBy`: open the gap on a
    dodge instead of trusting the dodge alone.
    """
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": {"min": 0, "max": 5, "sweetMin": 1, "sweetMax": 3},
                "cost": 5,
            },
        ],
    )
    result = answer(start(library).state, library, "dodge", share=0.05, move_by=-1000.0)
    payload = resolved(result)
    assert payload["result"] == "clean"
    assert payload["damageTaken"] == 0.0


def test_a_weapon_out_of_its_own_range_cannot_open_a_counter(tmp_path: Path) -> None:
    """Distance moving past a weapon's reach still zeroes out its opening.

    A fight opens with the player's weapon already at the edge of its own
    sweet spot — that's what sets the starting distance in the first place —
    so a fresh fight can never start with your own weapon already out of its
    own range. To exercise the gate, this stands in for movement that
    doesn't exist yet (`moveBy`) by pushing the thug out past the pike's
    `max` by hand between the fight opening and the answer.

    `block` is `swing`'s correct counter, answered well, so this would
    ordinarily be a clean counter with an opening.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Pike",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 4},
                    "range": {"min": 6, "max": 10, "sweetMin": 7, "sweetMax": 9},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    state = start(library).state
    fight = state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    thug.position += 50.0  # well past the pike's `max` of 10
    result = answer(state, library, "block")
    payload = resolved(result)
    assert payload["result"] == "counter"
    assert payload["damageDealt"] == 0.0


# ── Weapon switching ─────────────────────────────────────────────────────────


def two_weapon_pack(tmp_path: Path) -> Library:
    """A brawl where the hero starts with a club and a dagger in the pack.

    Returns
    -------
    Library
        The loaded library.
    """
    return brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
                "inventory": [{"item": "dagger", "qty": 1}],
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
            {
                "id": "dagger",
                "kind": "item",
                "name": "Dagger",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 2, "max": 5},
                    "range": {"min": 1, "max": 3, "sweetMin": 1.5, "sweetMax": 2.5},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )


def test_a_spare_weapon_in_the_pack_is_offered(tmp_path: Path) -> None:
    library = two_weapon_pack(tmp_path)
    result = start(library)
    offered = began_responses(result)
    assert "equip:brawl:dagger" in offered
    assert "equip:brawl:club" not in offered  # already wielding it


def test_nothing_is_offered_with_no_spare_weapon(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    offered = began_responses(result)
    assert not any(response.startswith("equip:") for response in offered)


def began_responses(result: StepResult) -> list[str]:
    """The response names on offer after a step, from `combat.responses`.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    list of str
        Response names, in offer order.
    """
    offered = next(
        (e.payload() for e in result.events if e.kind == "combat.responses"), None
    )
    assert offered is not None
    return [str(option["response"]) for option in offered["options"]]


def test_switching_costs_the_exchange_and_changes_the_weapon(tmp_path: Path) -> None:
    """Drawing the dagger lands the coming move unanswered, then it's equipped."""
    library = two_weapon_pack(tmp_path)
    result = start(library)
    result = step(result.state, Respond("equip:brawl:dagger"), library)
    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert any("draw the Dagger" in text for text in narrated)

    resolved_payload = next(
        e.payload() for e in result.events if e.kind == "combat.resolve"
    )
    assert resolved_payload["response"] == "caught"

    protagonist = result.state.protagonist
    assert protagonist.equipment["mainHand"] == "brawl:dagger"
    assert protagonist.inventory.get("brawl:dagger", 0) == 0
    assert protagonist.inventory.get("brawl:club", 0) == 1


def test_equipping_changes_what_strike_reads(tmp_path: Path) -> None:
    library = two_weapon_pack(tmp_path)
    result = start(library)
    result = step(result.state, Respond("equip:brawl:dagger"), library)
    context = context_for(library, result.state)
    combatant = next(
        c
        for c in result.state.combat.combatants  # type: ignore[union-attr]
        if c.actor == context.state.player
    )
    fought = roster.fighter_for(combatant, context, cache={})
    assert fought.weapon == "brawl:dagger"
    assert fought.weapon_range.max == 3


def test_switching_to_something_not_carried_is_refused(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    result = step(result.state, Respond("equip:brawl:club"), library)
    assert any(e.kind == "engine.rule-failed" for e in result.events)


# ── Movement ──────────────────────────────────────────────────────────────────


def rooted_pack(tmp_path: Path) -> Library:
    """A brawl whose thug swings equally well at any distance up to 40 ft.

    The movement tests below are about the *player's* footwork; a thug whose
    own band is the melee default would step in or out on its next beat
    (ADR-0016) and muddy what they measure.

    Parameters
    ----------
    tmp_path : Path
        Where to write it.

    Returns
    -------
    Library
        The loaded library.
    """
    return brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": {"min": 0, "max": 40, "sweetMin": 0, "sweetMax": 40},
                "cost": 5,
            },
        ],
    )


def test_closing_shrinks_the_distance(tmp_path: Path) -> None:
    library = rooted_pack(tmp_path)
    state = start(library).state
    fight = state.combat
    assert fight is not None
    before = fight.combatants[0].position - fight.combatants[1].position
    answer(state, library, "block", move_by=1.0)
    after = fight.combatants[0].position - fight.combatants[1].position
    assert abs(after) < abs(before)


def test_opening_widens_the_distance(tmp_path: Path) -> None:
    library = rooted_pack(tmp_path)
    state = start(library).state
    fight = state.combat
    assert fight is not None
    before = fight.combatants[0].position - fight.combatants[1].position
    answer(state, library, "block", move_by=-1.0)
    after = fight.combatants[0].position - fight.combatants[1].position
    assert abs(after) > abs(before)


def test_movement_is_clamped_by_speed(tmp_path: Path) -> None:
    """`moveBy` beyond `BASE_MOVE_STEP` at neutral speed goes no further."""
    library = rooted_pack(tmp_path)
    state = start(library).state
    fight = state.combat
    assert fight is not None
    before = abs(fight.combatants[0].position - fight.combatants[1].position)
    answer(state, library, "block", move_by=1000.0)
    after = abs(fight.combatants[0].position - fight.combatants[1].position)
    assert before - after == pytest.approx(combat.BASE_MOVE_STEP)


def test_closing_cannot_walk_through_the_attacker(tmp_path: Path) -> None:
    """Distance floors at zero rather than crossing to the other side."""
    library = rooted_pack(tmp_path)
    state = start(library).state
    fight = state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    hero = next(c for c in fight.combatants if c.side == "player")
    thug.position = hero.position + 1.0  # closer than one full step
    answer(state, library, "block", move_by=1000.0)
    assert abs(thug.position - hero.position) == 0.0


def test_no_move_by_leaves_the_distance_unchanged(tmp_path: Path) -> None:
    library = rooted_pack(tmp_path)
    state = start(library).state
    fight = state.combat
    assert fight is not None
    before = fight.combatants[0].position - fight.combatants[1].position
    answer(state, library, "block")
    after = fight.combatants[0].position - fight.combatants[1].position
    assert after == before


def short_reach_pack(tmp_path: Path, **reach: float) -> Library:
    """A brawl whose thug only reaches 0-4 ft, sweet 0.5-1.5 ft.

    Parameters
    ----------
    tmp_path : Path
        Where to write it.
    **reach
        Overrides for the swing's range band.

    Returns
    -------
    Library
        The loaded library.
    """
    band = {"min": 0, "max": 4, "sweetMin": 0.5, "sweetMax": 1.5, **reach}
    return brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": band,
                "cost": 5,
            },
        ],
    )


def test_a_short_reach_enemy_at_the_edge_of_its_band_closes_in(
    tmp_path: Path,
) -> None:
    """Fights open at 3 ft; a 1.5 ft sweet band is at 0.2 effectiveness there.

    The swing is reachable but near-worthless, so the thug walks to the sweet
    band's midpoint (1 ft) and only then telegraphs (ADR-0016).
    """
    result = start(short_reach_pack(tmp_path))
    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert any("closes the distance" in text for text in narrated)
    fight = result.state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    hero = next(c for c in fight.combatants if c.side == "player")
    assert abs(thug.position - hero.position) == 1.0
    assert "combat.tell" in kinds(result)


def test_an_enemy_already_in_its_band_spends_no_beat_on_footwork(
    tmp_path: Path,
) -> None:
    """Inside the sweet band the thug telegraphs at once, without moving."""
    result = start(short_reach_pack(tmp_path, sweetMin=2.5, sweetMax=3.5, max=5))
    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert not any("closes the distance" in t or "gives ground" in t for t in narrated)
    assert "combat.tell" in kinds(result)


def test_an_enemy_follows_a_retreating_player_until_it_runs_dry(
    tmp_path: Path,
) -> None:
    """A player stepping out every exchange cannot pin the enemy for free.

    The enemy follows at the same speed and for the same `MOVE_COST` the
    player pays to step, and it still telegraphs once it has closed. What
    bounds the chase is the enemy's pool: its follow-up swings and its steps
    drain it until it is winded, which hands the retreater an opening. The
    retreat never leaves the enemy stuck at the edge of its band.
    """
    library = short_reach_pack(tmp_path)
    state = start(library).state
    follows = 0
    for _ in range(12):
        fight = state.combat
        assert fight is not None and fight.tell is not None
        if fight.tell.opening:
            break
        result = answer(state, library, "block", move_by=-3.0)
        state = result.state
        narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
        follows += any("closes the distance" in t for t in narrated)
    assert follows >= 4
    assert state.combat is not None and state.combat.tell is not None
    assert state.combat.tell.opening


def test_an_enemy_closes_the_distance_before_it_can_telegraph(tmp_path: Path) -> None:
    """A bow opens a fight well past a melee-only enemy's reach.

    The thug's `swing` has no `range` of its own, so it falls back to the
    melee default — nowhere near the bow's 40 ft engagement. Rather than
    telegraph something that could never land, the thug spends its meter
    turns closing in instead, narrated each time, until it's finally close
    enough for `swing` to reach.
    """
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "bow"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "bow",
                "kind": "item",
                "name": "Bow",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 9},
                    "range": {"min": 10, "max": 80, "sweetMin": 20, "sweetMax": 40},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert any("closes the distance" in text for text in narrated)
    assert "combat.tell" in kinds(result)

    fight = result.state.combat
    assert fight is not None
    thug = next(c for c in fight.combatants if c.side == "enemy")
    hero = next(c for c in fight.combatants if c.side == "player")
    assert abs(thug.position - hero.position) <= UNARMED_RANGE.max


def test_an_enemy_gives_ground_when_already_too_close(tmp_path: Path) -> None:
    """A move whose `min` sits past melee engagement makes the enemy retreat.

    The default melee engagement (3 ft) is closer than `swing`'s `min` of
    8 ft here — a reach weapon whose wielder needs room to use it — so the
    thug backs off instead of closing in, the opposite beat of the
    bow-vs-melee case.
    """
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": {"min": 8, "max": 20, "sweetMin": 10, "sweetMax": 15},
                "cost": 5,
            },
        ],
    )
    result = start(library)
    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert any("gives ground" in text for text in narrated)
    assert "combat.tell" in kinds(result)


def test_a_winded_enemy_catches_its_breath_before_it_can_afford_to_retreat(
    tmp_path: Path,
) -> None:
    """Retreating costs effort, and an enemy with none left can't afford it.

    Same setup as the reach-weapon retreat above, except the thug starts
    almost out of stamina. Rather than retreat on credit — which is what
    would let a kiting archer backpedal for the length of the fight for
    free — its first beat is spent standing and catching its breath instead,
    the same fallback as having no attack to draw at all. `RECOVER_REGEN`
    outstrips `MOVE_COST`, so that one rest leaves it able to afford real
    retreats afterward — the mechanism throttles kiting into a rhythm of
    running and resting, it does not forbid it outright.
    """
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "range": {"min": 8, "max": 20, "sweetMin": 10, "sweetMax": 15},
                "cost": 5,
            },
        ],
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 1, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    thug_id = "brawl:thug"
    changes = [
        e.payload()
        for e in result.events
        if e.kind == "stat.changed"
        and e.payload()["actor"] == thug_id
        and e.payload()["stat"] == "stamina"
    ]
    # The very first thing that happens to its stamina is a gain — catching
    # its breath — not a spend it could never have covered.
    assert changes
    assert changes[0]["delta"] > 0

    narrated = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert any("gives ground" in text for text in narrated)


# ── What a fight tells you about the other side ─────────────────────────────


def test_a_stranger_gets_no_read(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    assert reads_for(result, "brawl:thug") == []


def test_full_familiarity_gives_exact_numbers(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    opened = begin(library, "brawl", seed="brawl")
    opened.state.protagonist.familiarity["brawl:thug-style"] = 40
    result = step(opened.state, Choose(0), library)
    assert reads_for(result, "brawl:thug") == ["Strength 50.", "Speed 50."]


def test_partial_familiarity_gives_a_qualitative_read(tmp_path: Path) -> None:
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 80},
                    "speed": {"base": 20},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "club",
                "kind": "item",
                "name": "Club",
                "item": {"equipSlot": "mainHand", "damage": {"min": 4, "max": 4}},
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    opened = begin(library, "brawl", seed="brawl")
    opened.state.protagonist.familiarity["brawl:thug-style"] = 1
    result = step(opened.state, Choose(0), library)
    assert reads_for(result, "brawl:thug") == ["Hits hard.", "Slow."]


def test_fleeing_costs_effort_whether_or_not_it_works(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    before = result.state.protagonist.pools["stamina"]
    result = step(result.state, Respond("flee", 700), library)
    assert result.state.protagonist.pools["stamina"] < before


def _offered(result: StepResult) -> list[str]:
    """The response names a step left on offer.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    list of str
        The `response` of each option, in presentation order.
    """
    event = next(e for e in result.events if e.kind == "combat.responses")
    return [str(option["response"]) for option in event.payload()["options"]]


def test_fleeing_is_not_offered_when_content_forbids_it(tmp_path: Path) -> None:
    library = brawl_pack(
        tmp_path,
        scenes=[
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [{"startCombat": {"against": "thug", "canFlee": False}}],
            }
        ],
    )
    assert "flee" not in _offered(start(library))


def test_an_enemy_with_no_effort_left_still_gets_answered(tmp_path: Path) -> None:
    """At zero effort a defense fails automatically; it does not vanish."""
    library = brawl_pack(tmp_path)
    result = start(library)
    result.state.protagonist.pools["stamina"] = 0.0
    result = answer(result.state, library, "block")
    assert resolved(result)["result"] == "clean"


def test_recovering_gives_effort_back_and_takes_the_hit(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    result.state.protagonist.pools["stamina"] = 5.0
    result = answer(result.state, library, "recover")
    payload = resolved(result)
    assert payload["result"] == "clean"
    assert result.state.protagonist.pools["stamina"] > 5.0


# ── Modes ─────────────────────────────────────────────────────────────────────


def test_tactical_mode_needs_no_clock(tmp_path: Path) -> None:
    """No time is measured, and reading still decides the fight."""
    library = brawl_pack(tmp_path, mode="tactical")
    result = start(library)
    result = step(result.state, Respond("block"), library)
    assert resolved(result)["precision"] == pytest.approx(resolution.TACTICAL_PRECISION)
    assert resolved(result)["result"] == "counter"


def test_tactical_mode_reads_the_tells_less_legibly(tmp_path: Path) -> None:
    """It gives up the execution half of skill, so the reading half is harder."""
    timed = brawl_pack(tmp_path / "timed", mode="reflex")
    untimed = brawl_pack(tmp_path / "untimed", mode="tactical")

    def legible(library: Library) -> int:
        return sum(
            next(
                e.payload()["clear"]
                for e in start(library, seed=f"clarity{i}").events
                if e.kind == "combat.tell"
            )
            for i in range(60)
        )

    assert legible(untimed) < legible(timed)


def test_auto_mode_plays_the_whole_fight_in_one_step(tmp_path: Path) -> None:
    """Nobody is waiting for a keypress, so there is nothing to wait for."""
    library = brawl_pack(tmp_path, mode="auto")
    result = start(library)
    assert result.state.combat is None
    assert "combat.end" in kinds(result)
    assert "combat.responses" not in kinds(result)


def test_a_fight_that_never_ends_is_stopped(tmp_path: Path) -> None:
    """Content that cannot hurt anybody produces a draw rather than a hang."""
    library = brawl_pack(
        tmp_path,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 0},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "counters": ["block"],
                "cost": 0,
            },
        ],
        combatProfiles=[
            {"id": "hero-style", "moves": ["guard"]},
            {
                "id": "thug-style",
                "moves": ["guard", "swing"],
                "patterns": [{"sequence": ["swing"]}],
            },
        ],
    )
    result = begin(library, "brawl", seed="stale")
    result = step(result.state, Choose(0), library)
    # Neither side can land anything, so neither side can end it: `recover`
    # never opens an opening, and `swing` carries no damage.
    for _ in range(combat.MAX_EXCHANGES + 5):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "recover")
    assert result.state.combat is None
    ended = next(e for e in result.events if e.kind == "combat.end")
    assert ended.payload()["outcome"] == "fled"


def two_fighters(library: Library) -> tuple[roster.Fighter, roster.Fighter]:
    """The hero's and thug's `Fighter`, freshly resolved at the start of a brawl.

    Parameters
    ----------
    library : Library
        The loaded pack.

    Returns
    -------
    tuple
        Hero, then thug.
    """
    result = start(library)
    context = context_for(library, result.state)
    assert context.state.combat is not None
    combatants = {c.actor: c for c in context.state.combat.combatants}
    hero = roster.fighter_for(combatants["brawl:hero"], context, cache={})
    thug = roster.fighter_for(combatants["brawl:thug"], context, cache={})
    return hero, thug


def test_auto_move_stays_put_when_already_in_range(tmp_path: Path) -> None:
    """`auto` mode is a baseline, not an optimizer — it doesn't chase the sweet
    spot when it's already somewhere the weapon works."""
    library = brawl_pack(tmp_path)
    hero, thug = two_fighters(library)
    assert combat._auto_move(hero, thug) == 0.0


def test_auto_move_closes_when_too_far(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    hero, thug = two_fighters(library)
    thug.combatant.position = hero.combatant.position + 100.0
    assert combat._auto_move(hero, thug) == float("inf")


def test_auto_move_opens_when_too_close(tmp_path: Path) -> None:
    """A reach weapon's `min` can make an auto-played defender back off too."""
    library = two_weapon_pack(tmp_path)
    result = start(library)
    # The hero's club has no `range` of its own — swap in the dagger, whose
    # `min` of 1 ft a distance of 0 sits below.
    result.state.protagonist.equipment["mainHand"] = "brawl:dagger"
    context = context_for(library, result.state)
    assert context.state.combat is not None
    combatants = {c.actor: c for c in context.state.combat.combatants}
    armed = roster.fighter_for(combatants["brawl:hero"], context, cache={})
    thug = roster.fighter_for(combatants["brawl:thug"], context, cache={})
    thug.combatant.position = armed.combatant.position
    assert combat._auto_move(armed, thug) == float("-inf")


def test_a_full_auto_fight_moves_the_player_back_out_of_melee(tmp_path: Path) -> None:
    """A bow-wielder's own `auto`-played answers retreat once the thug closes in.

    Same bow-vs-melee-default shape as the enemy-movement tests: the fight
    opens at 40 ft, so the thug spends several turns closing before `swing`
    is even in range. Once it is, the hero — armed with a bow whose `min` is
    10 ft — is now defending at melee distance, which is exactly the
    scenario `_auto_move` exists for, and this is `auto` mode playing the
    player's side too, not a hand-picked position.
    """
    library = brawl_pack(
        tmp_path,
        mode="auto",
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "bow"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "inventory": [{"item": "purse", "qty": 3}],
            },
            {
                "id": "bow",
                "kind": "item",
                "name": "Bow",
                "item": {
                    "equipSlot": "mainHand",
                    "damage": {"min": 4, "max": 9},
                    "range": {"min": 10, "max": 80, "sweetMin": 20, "sweetMax": 40},
                },
            },
            {"id": "purse", "kind": "item", "name": "Purse", "item": {}},
        ],
    )
    result = start(library)
    resolves = [e.payload() for e in result.events if e.kind == "combat.resolve"]
    hero_resolves = [p for p in resolves if p["defender"] == "brawl:hero"]
    assert hero_resolves
    assert any(p["moveBy"] != 0.0 for p in hero_resolves)


# ── The acceptance test ───────────────────────────────────────────────────────


COUNTERS = {
    "overhead": "dodge",
    "sweep": "jump",
    "grapple": "strike",
    "feint": "strike",
    "slash": "block",
    "thrust": "parry",
}


def play_a_troll(library: Library, seed: str, *, reads: float, aims: float) -> str:
    """Fight Gorm with a given amount of skill, and report how it went.

    Parameters
    ----------
    library : Library
        The shipped packs.
    seed : str
        The session seed, which also seeds the simulated player.
    reads : float
        The chance the player picks the right counter — what they *know*.
    aims : float
        How tightly they hit the sweet spot, 0 to 1 — what they can *do*.

    Returns
    -------
    str
        `won`, `lost`, or `fled`.
    """
    import random  # noqa: PLC0415 — a simulated player, never the engine

    dice = random.Random(seed)
    result = begin(library, "peasants-quest", seed=seed)
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)
    result = step(
        result.state, _named(result, "Refuse, and put a hand on your hook"), library
    )

    for _ in range(200):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        if fight.tell.opening:
            result = step(result.state, Respond("press"), library)
            continue
        pack_id, local = fight.tell.move.split(":")
        move = library.pack(pack_id).moves[local]
        right = COUNTERS.get(move.type)
        if right is not None and dice.random() < reads:
            response = right
        else:
            response = dice.choice(["block", "parry", "jump", "dodge"])
        ideal = (3 * fight.tell.window_ms) // 4
        slop = int((1.0 - aims) * fight.tell.window_ms * 0.5)
        drift = dice.randint(-slop, slop) if slop else 0
        result = step(result.state, Respond(response, max(0, ideal + drift)), library)

    ended = [e for e in result.events if e.kind == "combat.end"]
    if ended:
        return str(ended[-1].payload()["outcome"])
    return "lost"


def _named(result: StepResult, prompt: str) -> Choose:
    """Choose the offered option with a given prompt.

    Parameters
    ----------
    result : StepResult
        The step that offered it.
    prompt : str
        The option's text.

    Returns
    -------
    Choose
        The action.
    """
    assert result.state.pending is not None
    prompts = [option.prompt for option in result.state.pending.options]
    return Choose(prompts.index(prompt))


REPO_ROOT = Path(__file__).resolve().parent.parent


def test_reading_an_enemy_wins_fights() -> None:
    """The acceptance test for the whole system, on the shipped troll.

    Two simulated players with an *identical character sheet*: one who has
    learned what beats an overhead and one who has not. If knowing does not
    win more fights, tempo combat has failed and the constants in
    `mace.engine.combat.resolution` are the thing to argue about — not this
    test.
    """
    library = load_library(REPO_ROOT / "packs")
    rounds = 24
    novice = sum(
        play_a_troll(library, f"n{i}", reads=0.30, aims=0.25) == "won"
        for i in range(rounds)
    )
    veteran = sum(
        play_a_troll(library, f"n{i}", reads=0.90, aims=0.85) == "won"
        for i in range(rounds)
    )
    assert veteran > novice + rounds // 3, (
        f"knowing the troll won {veteran}/{rounds} and not knowing it won "
        f"{novice}/{rounds}; the gap is what the whole system is for"
    )


def test_perfect_play_takes_no_damage_at_all() -> None:
    """The guarantee, on real content: reads and timing beat dice outright."""
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="flawless")
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)
    result = step(
        result.state, _named(result, "Refuse, and put a hand on your hook"), library
    )
    full = result.state.protagonist.pools["hitpoints"]

    for _ in range(60):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        if fight.tell.opening:
            result = step(result.state, Respond("press"), library)
            continue
        pack_id, local = fight.tell.move.split(":")
        move = library.pack(pack_id).moves[local]
        result = step(
            result.state,
            Respond(move.counters[0], (3 * fight.tell.window_ms) // 4),
            library,
        )

    assert result.state.protagonist.pools["hitpoints"] == full


def test_the_shipped_troll_takes_about_eight_exchanges_to_beat() -> None:
    """The number docs/07-combat.md promises, checked against the real pack."""
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="eight")
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)
    result = step(
        result.state, _named(result, "Refuse, and put a hand on your hook"), library
    )
    for _ in range(60):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        if fight.tell.opening:
            result = step(result.state, Respond("press"), library)
            continue
        pack_id, local = fight.tell.move.split(":")
        move = library.pack(pack_id).moves[local]
        result = step(
            result.state,
            Respond(move.counters[0], (3 * fight.tell.window_ms) // 4),
            library,
        )
    ended = next(e for e in result.events if e.kind == "combat.end")
    assert ended.payload()["outcome"] == "won"
    assert 5 <= ended.payload()["exchanges"] <= 12


def test_a_fight_draws_only_from_its_own_stream() -> None:
    """A forty-exchange fight must not change which encounter comes later."""
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="streams")
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)
    before = dict(result.state.rng.positions())
    result = step(
        result.state, _named(result, "Refuse, and put a hand on your hook"), library
    )
    for _ in range(20):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        result = answer(result.state, library, "dodge")

    after = result.state.rng.positions()
    moved = {name for name in after if after[name] != before.get(name, 0)}
    assert moved == {"combat.combat#1"}, moved


def test_a_fight_replays_identically() -> None:
    library = load_library(REPO_ROOT / "packs")

    def run() -> list[Any]:
        result = begin(library, "peasants-quest", seed="twice")
        result = step(result.state, Travel("hagans-castle"), library)
        result = step(result.state, _named(result, "Speak to the troll"), library)
        result = step(
            result.state,
            _named(result, "Refuse, and put a hand on your hook"),
            library,
        )
        stream = list(result.records())
        for _ in range(20):
            fight = result.state.combat
            if fight is None or fight.tell is None:
                break
            result = answer(result.state, library, "dodge")
            stream.extend(result.records())
        return stream

    assert run() == run()


def test_an_answer_with_no_fight_is_refused() -> None:
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="nofight")
    result = step(result.state, Respond("dodge", 500), library)
    assert any(e.kind == "engine.rule-failed" for e in result.events)


def test_the_engine_never_calls_random_during_a_fight() -> None:
    """Every draw comes from the seeded source, or replay is a lie."""
    import random  # noqa: PLC0415

    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="pure")
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)

    original = random.random
    random.random = _forbidden
    try:
        result = step(
            result.state,
            _named(result, "Refuse, and put a hand on your hook"),
            library,
        )
        for _ in range(10):
            if result.state.combat is None or result.state.combat.tell is None:
                break
            result = answer(result.state, library, "dodge")
    finally:
        random.random = original


def _forbidden(*_args: Any, **_kwargs: Any) -> float:
    """Stand in for `random.random` so a direct call is a test failure.

    Returns
    -------
    float
        Never; it always raises.

    Raises
    ------
    AssertionError
        Always.
    """
    raise AssertionError("the engine called `random` directly")


def test_combat_state_finds_and_counts_its_combatants(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    fight = result.state.combat
    assert fight is not None
    assert fight.find("brawl:hero") is not None
    assert fight.find("nobody") is None
    assert len(fight.standing("player")) == 1


def test_a_fight_cannot_be_started_against_something_absent(
    tmp_path: Path,
) -> None:
    library = brawl_pack(tmp_path)
    result = start(library)
    fight = result.state.combat
    assert fight is not None
    from mace.engine.step import _context  # noqa: PLC0415

    game = library.pack("brawl").game
    assert game is not None
    context = _context(library, result.state, game)
    with pytest.raises(RuleError, match="cannot fight"):
        combat.begin(context, ["nobody-at-all"], [])


# ── Allies and orders ─────────────────────────────────────────────────────────


def escort_pack(root: Path) -> Library:
    """A pack with an escort you can take along and two things to fight.

    Parameters
    ----------
    root : Path
        Where to write it.

    Returns
    -------
    Library
        The loaded library.
    """
    return brawl_pack(
        root,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 60, "max": 60},
                    "stamina": {"base": 40, "max": 40},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "escort",
                "kind": "actor",
                "name": "Escort",
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "thug-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 30, "max": 30},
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
        ],
        locations=[
            {
                "id": "yard",
                "name": "The Yard",
                "scenes": ["hire", "pick-a-fight"],
                "entities": ["escort"],
                "exits": [],
            }
        ],
        scenes=[
            {
                "id": "hire",
                "prompt": "Hire the escort",
                "effects": [{"attachAlly": {"entity": "escort"}}],
            },
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [{"startCombat": {"against": ["thug", "thug"]}}],
            },
        ],
    )


def test_an_ally_fights_on_the_players_side(tmp_path: Path) -> None:
    library = escort_pack(tmp_path)
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)  # hire
    result = step(result.state, Choose(1), library)  # fight
    fight = result.state.combat
    assert fight is not None
    assert {c.actor for c in fight.standing("player")} == {
        "brawl:hero",
        "brawl:escort",
    }


def test_an_ally_swings_without_the_player_being_asked(tmp_path: Path) -> None:
    """Allies act on their own profiles; nobody waits on a keypress for them."""
    library = escort_pack(tmp_path)
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    result = step(result.state, Choose(1), library)
    for _ in range(30):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "block")
        attackers = {
            e.payload()["attacker"] for e in result.events if e.kind == "combat.resolve"
        }
        if "brawl:escort" in attackers:
            return
    raise AssertionError("the escort never took a swing of its own")


def test_an_ally_follows_the_player(tmp_path: Path) -> None:
    library = escort_pack(tmp_path)
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    result.state.protagonist.location = "brawl:elsewhere"
    result = step(result.state, Choose(0), library)
    assert result.state.entities["brawl:escort"].location == "brawl:elsewhere"


def test_an_order_is_offered_only_when_it_would_mean_something(
    tmp_path: Path,
) -> None:
    """Nobody to direct, or one thing to direct them at, is a button."""
    alone = start(brawl_pack(tmp_path / "alone"))
    assert "focus" not in _offered(alone)

    library = escort_pack(tmp_path / "escorted")
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    result = step(result.state, Choose(1), library)
    assert "focus" in _offered(result)


def test_an_order_costs_the_exchange_it_is_given_in(tmp_path: Path) -> None:
    library = escort_pack(tmp_path)
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    result = step(result.state, Choose(1), library)
    before = result.state.protagonist.pools["hitpoints"]

    result = step(result.state, Respond("focus", 700), library)
    assert result.state.combat is not None
    assert result.state.combat.focus is not None
    assert result.state.protagonist.pools["hitpoints"] < before
    # Giving an order is not an answer to the move, so it lands square.
    assert resolved(result)["precision"] == 0.0


def test_repeating_an_order_moves_along_the_line(tmp_path: Path) -> None:
    library = escort_pack(tmp_path)
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    result = step(result.state, Choose(1), library)

    result = step(result.state, Respond("focus", 700), library)
    first = result.state.combat.focus  # type: ignore[union-attr]
    result = step(result.state, Respond("focus", 700), library)
    assert result.state.combat is not None
    assert result.state.combat.focus != first


# ── Fleeing a road ────────────────────────────────────────────────────────────


def test_running_mid_journey_costs_the_road_you_ran_back_down() -> None:
    """Running away is a decision with a story attached, so it costs position."""
    library = load_library(REPO_ROOT / "packs")
    result = begin(library, "peasants-quest", seed="runaway")
    result = step(result.state, Travel("hagans-castle"), library)
    result = step(result.state, _named(result, "Speak to the troll"), library)
    result = step(
        result.state, _named(result, "Refuse, and put a hand on your hook"), library
    )
    assert result.state.journey is not None
    before = result.state.journey.progress

    for _ in range(30):
        if result.state.combat is None:
            break
        result = step(result.state, Respond("flee", 700), library)

    ended = next(e for e in result.events if e.kind == "combat.end")
    if ended.payload()["outcome"] != "fled":
        pytest.skip("the troll caught them every time on this seed")
    assert result.state.journey is not None
    assert result.state.journey.progress < before
    assert result.state.journey.blocked_at is None


def test_an_ally_attached_until_something_leaves_when_it_happens(
    tmp_path: Path,
) -> None:
    """ "As far as the castle" has to be able to end at the castle."""
    library = brawl_pack(
        tmp_path,
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {"hitpoints": {"base": 40, "max": 40}},
                "combat": {"profile": "hero-style"},
            },
            {
                "id": "escort",
                "kind": "actor",
                "name": "Escort",
                "stats": {"hitpoints": {"base": 40, "max": 40}},
            },
        ],
        locations=[
            {
                "id": "yard",
                "name": "The Yard",
                "scenes": ["hire", "arrive"],
                "entities": ["escort"],
                "exits": [],
            }
        ],
        scenes=[
            {
                "id": "hire",
                "prompt": "Hire the escort",
                "effects": [
                    {
                        "attachAlly": {
                            "entity": "escort",
                            "until": {"flag": {"entity": "hero", "flag": "arrived"}},
                        }
                    }
                ],
            },
            {
                "id": "arrive",
                "prompt": "Arrive",
                "effects": [{"setFlag": {"entity": "hero", "flag": "arrived"}}],
            },
        ],
    )
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)
    assert result.state.entities["brawl:escort"].ally is True

    result = step(result.state, Choose(1), library)
    assert result.state.entities["brawl:escort"].ally is False


def responses_of(result: StepResult) -> dict[str, Any]:
    """The payload of a step's `combat.responses` event.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    dict
        The payload.
    """
    return next(e.payload() for e in result.events if e.kind == "combat.responses")


def test_an_unaffordable_answer_is_marked_before_and_explained_after(
    tmp_path: Path,
) -> None:
    """Out of stamina, the offer says so, and so does the verdict."""
    library = brawl_pack(tmp_path)
    result = start(library)
    offered = responses_of(result)
    block = next(o for o in offered["options"] if o["response"] == "block")
    assert offered["staminaMax"] == 30
    assert block["cost"] > 0 and block["affordable"] is True

    result.state.protagonist.pools["stamina"] = block["cost"] - 1
    result = answer(result.state, library, "block")
    payload = resolved(result)
    assert payload["staggered"] is True
    assert payload["needed"] == block["cost"]
    assert payload["read"] == "wrong"  # the right read, which did not count
    assert payload["precision"] == 0.0
    assert payload["result"] != "counter"


def test_a_staggered_answer_changes_nothing_but_the_words(tmp_path: Path) -> None:
    """Same read, same timing: only stamina decides, and only `staggered` shows it."""
    library = brawl_pack(tmp_path)
    fresh = answer(start(library).state, library, "block")
    assert resolved(fresh)["staggered"] is False

    started = start(library)
    started.state.protagonist.pools["stamina"] = 0.0
    tired = answer(started.state, library, "block")
    payload = resolved(tired)
    assert payload["staggered"] is True
    assert payload["needed"] == resolved(fresh)["needed"] > 0


def test_recover_and_the_offer_report_what_they_regain(tmp_path: Path) -> None:
    library = brawl_pack(tmp_path)
    offered = responses_of(start(library))
    recover = next(o for o in offered["options"] if o["response"] == "recover")
    assert recover["cost"] == 0.0
    assert recover["regain"] == pytest.approx(30 * combat.RECOVER_REGEN, abs=0.01)


# ── Attacks cost breath, and a winded attacker stops ─────────────────────────


def wheezy_pack(root: Path, *, stamina: float = 12, mode: str = "reflex") -> Library:
    """A brawl where the thug has little wind and two moves of different cost.

    Parameters
    ----------
    root : Path
        Where to write it.
    stamina : float
        The thug's effort pool, current and maximum.
    mode : str
        The game's default combat mode.

    Returns
    -------
    Library
        The loaded library. The thug plays `swing` (cost 5) then `jab`
        (cost 8), over and over.
    """
    library = brawl_pack(
        root,
        mode=mode,
        moves=[
            {"id": "guard", "kind": "defense", "type": "block", "cost": 4},
            {"id": "duck", "kind": "defense", "type": "dodge", "cost": 3},
            {
                "id": "swing",
                "type": "slash",
                "tell": "He swings.",
                "vagueTell": "He moves.",
                "windupMs": 1000,
                "counters": ["block"],
                "damage": {"min": 6, "max": 6},
                "cost": 5,
            },
            {
                "id": "jab",
                "type": "thrust",
                "tell": "He jabs.",
                "vagueTell": "He twitches.",
                "windupMs": 1000,
                "counters": ["dodge"],
                "damage": {"min": 4, "max": 4},
                "cost": 8,
            },
        ],
        combatProfiles=[
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "thug-style",
                "moves": ["guard", "swing", "jab"],
                "patterns": [{"sequence": ["swing", "jab"]}],
                "windedText": "He wheezes.",
                "tiredText": "He is flagging.",
            },
        ],
        entities=[
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 40, "max": 40},
                    "stamina": {"base": 30, "max": 30},
                    "strength": {"base": 50},
                    "speed": {"base": 50},
                },
                "combat": {"profile": "hero-style"},
                "equipment": {"mainHand": "club"},
            },
            {
                "id": "thug",
                "kind": "actor",
                "name": "Thug",
                "stats": {
                    "hitpoints": {"base": 60, "max": 60},
                    "stamina": {"base": stamina, "max": stamina},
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
        ],
    )
    return library


def fight_in(result: StepResult) -> Any:
    """The fight a step left running.

    Parameters
    ----------
    result : StepResult
        Any step in the fight.

    Returns
    -------
    CombatState
        The fight, asserted to exist.
    """
    assert result.state.combat is not None
    return result.state.combat


def thug_effort(result: StepResult) -> float:
    """What the thug has left to swing with.

    Parameters
    ----------
    result : StepResult
        Any step in the fight.

    Returns
    -------
    float
        Its stamina.
    """
    return float(result.state.entities["brawl:thug"].pools["stamina"])


def until_opening(library: Library) -> StepResult:
    """Fight, answering every windup correctly, until the thug is winded.

    Parameters
    ----------
    library : Library
        A `wheezy_pack`.

    Returns
    -------
    StepResult
        The step that offered the opening.
    """
    result = start(library)
    for _ in range(10):
        tell = fight_in(result).tell
        assert tell is not None
        if tell.opening:
            return result
        right = "block" if tell.move.endswith("swing") else "dodge"
        result = answer(result.state, library, right)
    raise AssertionError("the thug never ran out of breath")


def test_an_attack_costs_the_attacker_what_the_move_says(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path, stamina=30)
    result = start(library)
    # `swing` costs 5; the thug gets PASSIVE_REGEN of 30 back for acting.
    assert thug_effort(result) == pytest.approx(30 - 5 + 30 * combat.PASSIVE_REGEN)


def test_an_attacker_drains_gradually_rather_than_all_at_once(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path, stamina=30)
    result = start(library)
    first = thug_effort(result)
    result = answer(result.state, library, "block")
    assert thug_effort(result) < first < 30


def test_a_fighter_with_no_effort_pool_swings_for_free(tmp_path: Path) -> None:
    """Content that never gave an enemy stamina must not make it wheeze for ever."""
    library = wheezy_pack(tmp_path, stamina=0)
    result = start(library)
    for _ in range(4):
        tell = fight_in(result).tell
        assert tell is not None and not tell.opening
        result = answer(result.state, library, "block")


def test_a_winded_attacker_does_not_swing(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    assert "combat.resolve" not in kinds(opened) or all(
        e.payload()["move"] == "" or e.payload()["opening"] is False
        for e in opened.events
        if e.kind == "combat.resolve"
    )
    tell = next(e.payload() for e in opened.events if e.kind == "combat.tell")
    assert tell["opening"] is True
    assert tell["move"] == "" and tell["type"] == "" and tell["windowMs"] == 0
    # Its own words, not the engine's fallback.
    assert tell["text"] == "He wheezes."


def test_an_unauthored_winded_line_falls_back_to_a_plain_one(tmp_path: Path) -> None:
    library = brawl_pack(
        tmp_path,
        combatProfiles=[
            {"id": "hero-style", "moves": ["guard", "duck"]},
            {
                "id": "thug-style",
                "moves": ["guard", "swing"],
                "patterns": [{"sequence": ["swing"]}],
            },
        ],
    )
    # Drain the thug by hand, then let it draw a move it cannot pay for.
    result = start(library)
    state = result.state
    state.entities["brawl:thug"].pools["stamina"] = 0.0
    result = answer(state, library, "block")
    tell = next(e.payload() for e in result.events if e.kind == "combat.tell")
    assert tell["opening"] is True
    assert tell["text"] == "Thug stops to catch its breath."


def test_the_opening_offers_press_and_recover_with_no_clock(tmp_path: Path) -> None:
    opened = until_opening(wheezy_pack(tmp_path))
    offered = next(e.payload() for e in opened.events if e.kind == "combat.responses")
    assert offered["opening"] is True
    assert [o["response"] for o in offered["options"]] == ["press", "recover"]
    assert all(o["cost"] == 0 for o in offered["options"])
    assert offered["options"][1]["regain"] > 0
    assert all(o["affordable"] for o in offered["options"])


def test_an_opening_has_no_clock_in_any_mode(tmp_path: Path) -> None:
    for mode in ("reflex", "tactical"):
        opened = until_opening(wheezy_pack(tmp_path / mode, mode=mode))
        tell = fight_in(opened).tell
        assert tell is not None and tell.opening and tell.window_ms == 0


def test_pressing_the_attack_is_a_free_hit(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    hero = opened.state.protagonist.pools["hitpoints"]
    foe = opened.state.entities["brawl:thug"].pools["hitpoints"]
    taken = step(opened.state, Respond("press"), library)

    landed = resolved(taken)
    assert landed["opening"] is True
    assert landed["response"] == "press" and landed["result"] == "counter"
    assert landed["damageTaken"] == 0 and landed["damageDealt"] > 0
    assert taken.state.protagonist.pools["hitpoints"] == hero
    assert taken.state.entities["brawl:thug"].pools["hitpoints"] < foe


def test_pressing_the_attack_counts_as_a_read_for_the_streak(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    before = fight_in(opened).combatants[0]
    streak, momentum = before.streak, before.momentum
    taken = step(opened.state, Respond("press"), library)
    after = fight_in(taken).combatants[0]
    assert after.streak == streak + 1
    assert after.momentum == min(momentum + 1, len(resolution.MOMENTUM_LADDER) - 1)


def test_catching_your_breath_regains_stamina_and_takes_no_blow(
    tmp_path: Path,
) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    hero = opened.state.protagonist
    hero.pools["stamina"] = 5.0
    hp = hero.pools["hitpoints"]
    taken = step(opened.state, Respond("recover"), library)

    landed = resolved(taken)
    assert landed["opening"] is True and landed["result"] == "rest"
    assert landed["damageTaken"] == 0 and landed["damageDealt"] == 0
    assert taken.state.protagonist.pools["hitpoints"] == hp
    assert taken.state.protagonist.pools["stamina"] > 5.0 + 30 * combat.RECOVER_REGEN


def test_an_opening_refuses_every_other_answer(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    for wrong in ("block", "dodge", "flee"):
        refused = step(opened.state, Respond(wrong), library)
        assert [e.kind for e in refused.events] == ["engine.rule-failed"]
        assert "opening" in refused.events[0].payload()["message"]


def test_the_drawn_move_comes_next_once_the_attacker_has_rested(
    tmp_path: Path,
) -> None:
    """Patterns stay learnable: being winded must not eat a step of one."""
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)
    # The opening came where `jab` was due; once it has rested it is `jab`.
    assert not fight_in(opened).tell.move
    after = step(opened.state, Respond("recover"), library)
    tell = fight_in(after).tell
    assert tell is not None and not tell.opening
    assert tell.move == "brawl:jab"


def test_a_winded_attacker_stays_winded_until_it_can_pay(tmp_path: Path) -> None:
    """One breather is not always enough: it stops again if it must."""
    library = wheezy_pack(tmp_path, stamina=9)
    result = start(library)
    seen = []
    for _ in range(12):
        tell = fight_in(result).tell
        if tell is None:
            break
        seen.append(tell.opening)
        if tell.opening:
            result = step(result.state, Respond("recover"), library)
        else:
            right = "block" if tell.move.endswith("swing") else "dodge"
            result = answer(result.state, library, right)
    assert True in seen and False in seen


def test_a_winded_foe_says_so_once_per_winded_stretch_in_auto(
    tmp_path: Path,
) -> None:
    """Five beats of "legs trembling" in one fight read like a stuck record."""
    library = wheezy_pack(tmp_path, stamina=9, mode="auto")
    result = start(library)
    swung_since = True
    wheezes = 0
    for event in result.events:
        payload = event.payload()
        if event.kind == "narrate" and payload["text"] == "He wheezes.":
            assert swung_since, "said again with no swing between"
            swung_since = False
            wheezes += 1
        elif event.kind == "combat.tell" and not payload["opening"]:
            swung_since = True
    assert wheezes >= 1


def test_a_foe_that_stays_winded_is_not_told_twice_in_tactical(
    tmp_path: Path,
) -> None:
    library = wheezy_pack(tmp_path, stamina=9)
    result = start(library)
    said: list[tuple[bool, str]] = []
    for _ in range(14):
        tell = fight_in(result).tell if result.state.combat is not None else None
        if tell is None:
            break
        for event in result.events:
            if event.kind == "combat.tell":
                payload = event.payload()
                said.append((payload["opening"], payload["text"]))
        if tell.opening:
            result = step(result.state, Respond("recover"), library)
        else:
            right = "block" if tell.move.endswith("swing") else "dodge"
            result = answer(result.state, library, right)
    openings = [text for opening, text in said if opening]
    assert openings[0] == "He wheezes."
    # Back to back openings are one winded stretch; the opening's tell is a
    # prompt, so it keeps the authored line.
    run = []
    previous_was_opening = False
    for opening, text in said:
        if opening and previous_was_opening:
            run.append(text)
        previous_was_opening = opening
    assert run, "the thug should have needed two breathers in a row"
    assert set(run) == {"He wheezes."}


def test_a_second_winded_stretch_after_real_recovery_is_news_again(
    tmp_path: Path,
) -> None:
    library = wheezy_pack(tmp_path)
    opened = until_opening(library)

    def thug() -> Any:
        return next(c for c in fight_in(result).combatants if c.actor == "brawl:thug")

    result = opened
    assert thug().winded_said
    # It gets its wind back and swings again: the mark clears.
    result.state.entities["brawl:thug"].pools["stamina"] = 12.0
    result = step(result.state, Respond("recover"), library)
    assert not thug().winded_said
    # Winded again: said again.
    result.state.entities["brawl:thug"].pools["stamina"] = 0.0
    tell = fight_in(result).tell
    assert tell is not None and not tell.opening
    result = answer(
        result.state, library, "block" if tell.move.endswith("swing") else "dodge"
    )
    assert thug().winded_said


def test_auto_mode_plays_the_opening_for_the_player(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path, mode="auto")
    result = start(library)
    openings = [
        e.payload()
        for e in result.events
        if e.kind == "combat.resolve" and e.payload()["opening"]
    ]
    assert openings, "the thug should have run out of breath at some point"
    assert all(o["response"] in {"press", "recover"} for o in openings)
    assert any(o["response"] == "press" for o in openings)
    assert "combat.end" in kinds(result)


def test_tiredness_slows_the_windup_and_says_so(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path, stamina=14)
    result = start(library)
    first = next(e.payload() for e in result.events if e.kind == "combat.tell")
    offered = next(e.payload() for e in result.events if e.kind == "combat.responses")
    assert first["windowMs"] == 1000
    assert "flagging" not in first["text"]
    assert offered["foes"][0]["tired"] is False

    result = answer(result.state, library, "block")
    second = next(e.payload() for e in result.events if e.kind == "combat.tell")
    offered = next(e.payload() for e in result.events if e.kind == "combat.responses")
    assert not second["opening"]
    # A tired attacker is easier to read: 25% more time, and its own hint.
    assert second["windowMs"] == pytest.approx(1000 * combat.TIRED_WINDUP, rel=0.01)
    assert second["text"].endswith("He is flagging.")
    assert offered["foes"][0]["tired"] is True


def test_the_tired_hint_is_said_once_per_tired_stretch(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path, stamina=14)
    result = start(library)
    tells: list[dict[str, Any]] = []
    for _ in range(12):
        tells += [
            e.payload()
            for e in result.events
            if e.kind == "combat.tell" and not e.payload()["opening"]
        ]
        if result.state.combat is None:
            break
        pending = result.state.combat.tell
        reply = "recover" if pending is not None and pending.opening else "block"
        result = answer(result.state, library, reply)
    slow = round(1000 * combat.TIRED_WINDUP)
    tired = [abs(t["windowMs"] - slow) <= 20 for t in tells]
    hinted = [t["text"].endswith("He is flagging.") for t in tells]
    assert sum(tired) >= 2, "the thug should stay tired for several tells"
    for i, (is_tired, has_hint) in enumerate(zip(tired, hinted, strict=True)):
        # Said on the first tired tell of a stretch, and never again in it.
        assert has_hint == (is_tired and (i == 0 or not tired[i - 1]))


def test_the_view_marks_a_foe_that_cannot_afford_another_swing(
    tmp_path: Path,
) -> None:
    opened = until_opening(wheezy_pack(tmp_path))
    # `foes` describes who is still standing, however the beat came about.
    offered = next(e.payload() for e in opened.events if e.kind == "combat.responses")
    (foe,) = offered["foes"]
    assert foe["actor"] == "brawl:thug"
    assert 0.0 <= foe["stamina"] <= 1.0


def test_a_winded_fight_replays_identically(tmp_path: Path) -> None:
    library = wheezy_pack(tmp_path)

    def run() -> list[Any]:
        result = start(library)
        stream = list(result.records())
        for _ in range(30):
            tell = fight_in(result).tell if result.state.combat else None
            if tell is None:
                break
            if tell.opening:
                result = step(result.state, Respond("press"), library)
            else:
                result = answer(result.state, library, "block")
            stream.extend(result.records())
        return stream

    assert run() == run()


def starved_escort_fight(
    library: Library, starve: set[str], exchanges: int = 30
) -> list[Any]:
    """Fight alongside the escort, emptying some sides' wind before each beat.

    Parameters
    ----------
    library : Library
        `escort_pack`.
    starve : set of str
        Sides (`player` for the escort only, never the hero; `enemy`) whose
        stamina is set to zero before every answer.
    exchanges : int
        How many answers to give at most.

    Returns
    -------
    list of Event
        Everything the fight emitted.
    """
    result = begin(library, "brawl", seed="escort")
    result = step(result.state, Choose(0), library)  # hire
    result = step(result.state, Choose(1), library)  # fight
    events = list(result.events)
    for _ in range(exchanges):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        for one in fight.combatants:
            if one.actor != result.state.player and one.side in starve:
                result.state.entities[one.actor].pools["stamina"] = 0.0
        reply = "recover" if fight.tell.opening else "block"
        result = answer(result.state, library, reply)
        events += result.events
    return events


def test_a_winded_ally_is_narrated_and_offers_nothing(tmp_path: Path) -> None:
    events = starved_escort_fight(escort_pack(tmp_path), {"player"})
    first = next(
        i
        for i, e in enumerate(events)
        if e.kind == "narrate" and "Escort" in e.payload()["text"]
    )
    assert "breath" in events[first].payload()["text"]
    tells = [e.payload() for e in events[first:] if e.kind == "combat.tell"]
    # With no wind the escort never swings, and its pause is nobody's opening.
    assert tells, "the fight should have gone on after the escort stopped"
    assert all(t["attacker"] != "brawl:escort" for t in tells)
    assert all(not t["opening"] for t in tells)


def test_an_enemys_winded_beat_is_always_against_the_player(tmp_path: Path) -> None:
    """An enemy winded "while after an ally" cannot happen today.

    `_target` sends every enemy at the player while the player stands, so a
    winded enemy's pause is always the player's opening. This pins that: if
    targeting ever changes, the narrated-only branch in `_advance_meters`
    becomes reachable and needs its own test.
    """
    events = starved_escort_fight(escort_pack(tmp_path), {"enemy"})
    tells = [
        e.payload()
        for e in events
        if e.kind == "combat.tell" and e.payload()["attacker"].startswith("brawl:thug")
    ]
    openings = [t for t in tells if t["opening"]]
    assert openings, "a starved thug should have left the hero an opening"
    assert all(t["defender"] == "brawl:hero" for t in tells)


def test_a_beaten_player_comes_to_where_they_fell(tmp_path: Path) -> None:
    """Losing a fight never leaves the player standing nowhere.

    A beaten enemy leaves the board; the protagonist used to be swept off it
    too, so an `onLose` scene that heals rather than moves left the player
    with no location and no menu to offer.
    """
    library = brawl_pack(
        tmp_path,
        scenes=[
            {
                "id": "pick-a-fight",
                "prompt": "Start something",
                "effects": [
                    {"startCombat": {"against": "thug", "onLose": "you-came-to"}}
                ],
            },
            {
                "id": "you-came-to",
                "visible": False,
                "say": "You come to in the dirt.",
                "effects": [{"setStat": {"stat": "hitpoints", "value": 5}}],
            },
        ],
    )
    result = start(library)
    for _ in range(40):
        if result.state.combat is None:
            break
        result = answer(result.state, library, "dodge", share=0.1)
    assert "brawl:you-came-to" in result.state.played
    assert result.state.location == "brawl:yard"
    assert result.state.pending is not None and result.state.pending.options
