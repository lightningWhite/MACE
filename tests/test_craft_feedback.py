"""Feedback from the first playtest: lifespans in minutes, warmer and colder
answers, junk and goes-with on the bench, Think that aims, and death at the bench.

docs/15-crafting.md § What the first playtest taught, ADR-0021.
"""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import game_pack
from craft_support import ITEMS, PACKS, VERBS, act, held, library, payload
from mace.content import Library, load_library
from mace.engine import craft
from mace.engine.actions import Craft, Make, Think, Wait
from mace.engine.craft import aim
from mace.engine.state import GameState, Outcome, QuestStatus
from mace.engine.step import begin, context_for
from mace.model import Lifespan
from mace.session.view import view as project_view

HERE = Path(__file__).resolve().parent / "golden_craft" / "feedback-test"
P = "feedback-test:"


def fresh() -> tuple[Library, GameState]:
    lib = load_library(PACKS / "mace.core", HERE)
    return lib, begin(lib, "feedback-test", "feedback").state


def failed(
    lib: Library,
    state: GameState,
    *,
    using: tuple[str, ...] = (),
    targets: tuple[str, ...] = (),
) -> dict[str, Any]:
    result = act(
        state,
        lib,
        Craft(
            using=tuple(P + one for one in using),
            targets=tuple(P + one for one in targets),
        ),
    )
    return payload(result, "craft.failed")


def bench(lib: Library, state: GameState) -> dict[str, Any]:
    found = project_view(lib, state).workbench
    assert found is not None
    return found.record()


# ── Lifespans in minutes ─────────────────────────────────────────────────────


def test_a_lifespan_is_ticks_or_minutes_not_both_and_not_neither() -> None:
    assert Lifespan.model_validate({"minutes": 90}).minutes == 90
    assert Lifespan.model_validate({"ticks": 3}).ticks == 3
    with pytest.raises(ValidationError):
        Lifespan.model_validate({})
    with pytest.raises(ValidationError):
        Lifespan.model_validate({"ticks": 3, "minutes": 90})


def standing(state: GameState, definition: str) -> list[str]:
    return [
        one.instance_id
        for one in state.entities.values()
        if one.definition == P + definition
    ]


def test_a_minute_lifespan_starts_after_the_action_that_made_it() -> None:
    lib, state = fresh()
    act(state, lib, Craft(using=(P + "flint",), targets=(P + "dry-grass",)))
    (glow,) = standing(state, "smouldering-tinder")
    now = state.tick * 30 + state.craft_minutes
    # The ten minutes of making it did not count against its twenty-five.
    assert state.entities[glow].expires_at == now + 25


def test_ten_minutes_with_no_tick_age_a_minute_lifespan() -> None:
    lib, state = fresh()
    act(state, lib, Craft(using=(P + "flint",), targets=(P + "dry-grass",)))
    ticks = state.tick
    # Two wrong guesses of ten minutes each: twenty, not yet twenty-five.
    act(state, lib, Craft(targets=(P + "shell",)))
    act(state, lib, Craft(targets=(P + "twig",)))
    assert standing(state, "smouldering-tinder")
    result = act(state, lib, Craft(targets=(P + "shell", P + "twig")))
    # Thirty by now. No whole tick went past in the last two attempts at
    # least, and the glow is out all the same.
    assert not standing(state, "smouldering-tinder")
    assert standing(state, "ash")
    kinds = [event.kind for event in result.events]
    assert "entity.expired" in kinds
    assert state.tick - ticks <= 1
    said = [e.payload().get("text") for e in result.events if e.kind == "narrate"]
    assert "The glow in the tinder dims, and goes out." in said


def test_a_tick_ages_a_minute_lifespan_by_the_ticks_length_once() -> None:
    lib, state = fresh()
    act(state, lib, Craft(using=(P + "flint",), targets=(P + "dry-grass",)))
    (glow,) = standing(state, "smouldering-tinder")
    before = state.entities[glow].expires_at
    # Twenty-five minutes of life: one thirty-minute tick ends it, and a
    # craft's remainder is not added on top of the tick it shares.
    act(state, lib, Wait(1))
    assert before is not None
    assert not standing(state, "smouldering-tinder")
    assert state.tick * 30 + state.craft_minutes >= before


def test_a_minute_lifespan_becomes_something_that_starts_its_own_clock() -> None:
    lib, state = fresh()
    act(state, lib, Craft(using=(P + "flint",), targets=(P + "dry-grass",)))
    act(
        state,
        lib,
        Craft(using=(P + "twig",), targets=(P + "smouldering-tinder",)),
    )
    (flame,) = standing(state, "small-flame")
    assert state.entities[flame].expires_at is not None
    act(state, lib, Wait(2))
    assert standing(state, "embers")
    assert not standing(state, "small-flame")


# ── Warmer and colder ────────────────────────────────────────────────────────


def test_a_part_of_a_recipe_is_closer_and_names_what_is_missing_by_its_label() -> None:
    lib, state = fresh()
    found = failed(lib, state, using=("twig",))
    assert found["warmth"] == {"kind": "closer", "part": "the glowing tinder"}


def test_the_right_things_in_the_wrong_roles_belong_together_the_other_way_round() -> (
    None
):
    lib, state = fresh()
    found = failed(lib, state, using=("dry-grass",), targets=("flint",))
    assert found["warmth"] == {"kind": "swapped"}


def test_everything_the_recipe_wants_and_more_is_extra() -> None:
    lib, state = fresh()
    found = failed(lib, state, using=("flint",), targets=("dry-grass", "twig"))
    assert found["warmth"] == {"kind": "extra"}


def test_nothing_near_gets_no_warmth() -> None:
    lib, state = fresh()
    assert "warmth" not in failed(lib, state, targets=("shell",))


def test_a_near_miss_and_a_fallback_still_win_over_warmth() -> None:
    lib, state = fresh()
    near = act(
        state, lib, Craft(using=(P + "knife",), targets=(P + "wet-tinder", P + "twig"))
    )
    assert "warmth" not in payload(near, "craft.failed")
    said = [e.payload().get("text") for e in near.events if e.kind == "narrate"]
    assert said == ["The damp stuff only smokes and sulks."]
    fell = failed(lib, state, using=("cobble",), targets=("cobble",))
    assert "warmth" not in fell


def test_strict_help_gets_none_of_it() -> None:
    lib, state = fresh()
    state.craft_help = "strict"
    assert "warmth" not in failed(lib, state, using=("twig",))
    assert "warmth" not in failed(lib, state, using=("dry-grass",), targets=("flint",))


def test_warmth_costs_the_try_minutes_loses_nothing_and_is_tried() -> None:
    lib, state = fresh()
    before = dict(state.protagonist.inventory)
    minutes = state.tick * 30 + state.craft_minutes
    result = act(state, lib, Craft(using=(P + "twig",)))
    assert payload(result, "craft.failed")["lost"] == []
    assert state.protagonist.inventory == before
    assert state.tick * 30 + state.craft_minutes == minutes + 10
    again = act(state, lib, Craft(using=(P + "twig",)))
    assert payload(again, "craft.refused")["reason"] == "You've tried that already."


def test_a_recipe_already_known_is_not_warm() -> None:
    lib, state = fresh()
    act(state, lib, Craft(using=(P + "flint",), targets=(P + "dry-grass",)))
    state.known_recipes.extend([P + "small-flame", P + "campfire"])
    assert "warmth" not in failed(lib, state, using=("twig",))


def test_an_unlabelled_item_part_is_not_named_by_its_item(tmp_path: Path) -> None:
    recipes = [
        {
            "id": "spear",
            "name": "Spear",
            "verb": "lash",
            "targets": [{"item": "branch"}, {"item": "vine"}],
            "output": [{"item": "spear"}],
        }
    ]
    lib = library(
        tmp_path,
        carrying={"branch": 1, "vine": 1},
        crafting={"help": "guided"},
        recipes=recipes,
    )
    state = begin(lib, "tiny").state
    found = act(state, lib, Craft(targets=("branch",)))
    assert payload(found, "craft.failed")["warmth"] == {"kind": "closer"}


# ── What goes with what ─────────────────────────────────────────────────────


def test_guided_sends_the_groups_each_thing_could_be_used_and_worked_on_in() -> None:
    lib, state = fresh()
    things = {one["item"]: one for one in bench(lib, state)["pack"]}
    assert (
        things[P + "shell"]["asUsing"] == [] and things[P + "shell"]["asTarget"] == []
    )
    # The flint is only ever used (the glow), the grass only worked on.
    assert things[P + "flint"]["asUsing"] and not things[P + "flint"]["asTarget"]
    assert (
        things[P + "dry-grass"]["asTarget"] and not things[P + "dry-grass"]["asUsing"]
    )
    # The cobble is a group of its own through the fallback that makes chips.
    assert things[P + "cobble"]["asUsing"] and things[P + "cobble"]["asTarget"]
    assert all(isinstance(group, int) for group in things[P + "flint"]["asUsing"])
    # Opaque: nothing in the projection names a recipe by its id.
    assert "glow" not in str(things)


def test_strict_sends_no_groups_at_all() -> None:
    lib, state = fresh()
    state.craft_help = "strict"
    for thing in bench(lib, state)["pack"]:
        assert "asUsing" not in thing and "asTarget" not in thing


def test_open_sends_the_same_groups_as_guided() -> None:
    lib, state = fresh()
    guided = bench(lib, state)["pack"]
    state.craft_help = "open"
    assert bench(lib, state)["pack"] == guided


# ── Think that aims ──────────────────────────────────────────────────────────


def think(lib: Library, state: GameState, times: int) -> dict[str, Any]:
    result = None
    for _ in range(times):
        result = act(state, lib, Think())
    assert result is not None
    return payload(result, "craft.thought")


def test_the_aim_closure_is_ordered_by_distance_to_an_aim() -> None:
    lib, state = fresh()
    closure = aim.closure(context_for(lib, state))
    assert closure == {
        P + "campfire": (0, P + "campfire"),
        P + "small-flame": (1, P + "campfire"),
        P + "glow": (2, P + "campfire"),
    }


def test_think_leans_toward_the_aimed_recipe_over_content_order() -> None:
    lib, state = fresh()
    thought = think(lib, state, 2)
    # The shirt's rag is first in content order; the story wants the fire.
    assert thought["part"] == P + "flint" and thought["role"] == "using"
    assert thought["toward"] == "Campfire"


def test_think_without_aims_is_as_it_was() -> None:
    lib, state = fresh()
    for progress in state.quests.values():
        progress.status = QuestStatus.FAILED
    thought = think(lib, state, 2)
    assert thought["part"] == P + "knife"
    assert "toward" not in thought


def test_strict_think_still_only_counts() -> None:
    lib, state = fresh()
    state.craft_help = "strict"
    thought = think(lib, state, 3)
    assert thought == {"count": 3}


# ── Death at the bench ───────────────────────────────────────────────────────


def deadly(root: Path, minutes: int) -> tuple[Library, GameState]:
    world: dict[str, Any] = {
        "entities": [
            {
                "id": "hero",
                "kind": "actor",
                "name": "Hero",
                "playable": True,
                "stats": {
                    "hitpoints": {"base": 20, "max": 20},
                    "stamina": {"base": 10, "max": 10},
                },
                "inventory": [{"item": "branch", "qty": 1}],
            },
            *ITEMS,
        ],
        "verbs": VERBS,
        "recipes": [
            {
                "id": "gash",
                "name": "Gash",
                "verb": "lash",
                "targets": [{"item": "branch"}],
                "output": [{"item": "spear"}],
                "minutes": minutes,
                "effects": [
                    {
                        "adjustStat": {
                            "actor": "player",
                            "stat": "hitpoints",
                            "delta": -99,
                        }
                    }
                ],
            }
        ],
    }
    game_pack(
        root,
        game={
            "rules": {"vitalPool": "hitpoints", "crafting": True},
            "loseConditions": [{"expr": "player.pools.hitpoints.current <= 0"}],
        },
        world=world,
    )
    lib = load_library(root / "tiny")
    return lib, begin(lib, "tiny").state


@pytest.mark.parametrize("minutes", [10, 45])
def test_dying_at_the_bench_ends_the_game_whether_or_not_a_tick_passed(
    tmp_path: Path, minutes: int
) -> None:
    lib, state = deadly(tmp_path, minutes)
    result = act(state, lib, Craft(targets=("branch",)))
    assert state.protagonist.pools["hitpoints"] <= 0
    assert state.outcome is Outcome.LOST
    assert "game.over" in [event.kind for event in result.events]
    # And the game stays over: nothing more happens at the bench.
    after = act(state, lib, Think())
    assert after.events == ()


def test_a_little_hitpoints_is_not_death() -> None:
    lib, state = fresh()
    assert held(state)["twig"] == 8  # the helper sees the pack
    state.protagonist.pools["hitpoints"] = 0.4
    act(state, lib, Think())
    assert state.outcome is Outcome.PLAYING


def test_make_is_exported_with_the_bench_verbs() -> None:
    # Guards the package surface the new modules were added to.
    assert callable(craft.warmth) and callable(craft.groups)
    assert Make("glow").recipe == "glow"


# ── Review fixes ─────────────────────────────────────────────────────────────


def spans(root: Path, minutes: int) -> tuple[Library, GameState]:
    """A game whose one recipe places lifespan fixtures, taking `minutes`."""
    fixtures: list[dict[str, Any]] = [
        {
            "id": "glow",
            "kind": "fixture",
            "name": "Glow",
            "lifespan": {"minutes": 25, "becomes": "flare"},
        },
        {
            "id": "flare",
            "kind": "fixture",
            "name": "Flare",
            "lifespan": {"minutes": 30, "becomes": "cinder"},
        },
        {"id": "cinder", "kind": "fixture", "name": "Cinder"},
        {"id": "torch", "kind": "fixture", "name": "Torch", "lifespan": {"ticks": 3}},
    ]
    recipes = [
        {
            "id": "make-glow",
            "name": "Glow",
            "verb": "lash",
            "targets": [{"item": "branch"}],
            "output": [{"place": "glow"}],
            "minutes": minutes,
        },
        {
            "id": "make-torch",
            "name": "Torch",
            "verb": "strike",
            "targets": [{"item": "twig"}],
            "output": [{"place": "torch"}],
            "minutes": minutes,
        },
    ]
    lib = library(
        root,
        carrying={"branch": 1, "twig": 1},
        crafting=True,
        recipes=recipes,
        items=[*ITEMS, *fixtures],
    )
    return lib, begin(lib, "tiny").state


def of(state: GameState, definition: str) -> list[Any]:
    return [e for e in state.entities.values() if e.definition == "tiny:" + definition]


def test_a_craft_of_several_ticks_does_not_age_what_it_made(tmp_path: Path) -> None:
    lib, state = spans(tmp_path, 70)
    act(state, lib, Craft(targets=("branch",)))
    (glow,) = of(state, "glow")
    assert state.tick >= 2
    assert glow.expires_at == state.tick * 30 + state.craft_minutes + 25
    act(state, lib, Craft(targets=("twig",)))
    (torch,) = of(state, "torch")
    assert torch.lifespan == 3


def test_a_replacement_continues_from_the_exact_minute_the_old_one_ended(
    tmp_path: Path,
) -> None:
    lib, state = spans(tmp_path, 10)
    act(state, lib, Craft(targets=("branch",)))
    (glow,) = of(state, "glow")
    ends = glow.expires_at
    assert ends is not None
    act(state, lib, Wait(1))  # thirty minutes: past twenty-five
    (flare,) = of(state, "flare")
    assert flare.expires_at == ends + 30


def test_a_guess_made_under_strict_stays_tried_when_help_is_raised() -> None:
    from mace.engine.actions import ChangeCraftingHelp

    lib, state = fresh()
    state.craft_help = "strict"
    assert "warmth" not in failed(lib, state, using=("twig",))
    act(state, lib, ChangeCraftingHelp("guided"))
    again = act(state, lib, Craft(using=(P + "twig",)))
    assert payload(again, "craft.refused")["reason"] == "You've tried that already."


def test_think_does_not_say_toward_for_the_aimed_recipe_itself() -> None:
    from mace.engine.craft.place import place

    lib, state = fresh()
    # A small flame stands here, so the campfire (the aim) is makeable, and
    # the nearer stages are known so they are not what Think picks.
    place(context_for(lib, state), P + "small-flame", None, made=False)
    state.known_recipes.extend([P + "glow", P + "small-flame"])
    thought = think(lib, state, 2)
    assert thought["part"] == P + "twig"
    assert "toward" not in thought


def test_think_names_what_is_lacking_rather_than_pointing_at_the_unrelated() -> None:
    lib, state = fresh()
    state.protagonist.inventory.pop(P + "dry-grass")  # no tinder: glow not makeable
    thought = think(lib, state, 2)
    # The count is as ever; the shirt is not pointed at. From the campfire:
    # it lacks the small flame (made by a recipe), which lacks the glowing
    # tinder (made by a recipe), which lacks dry tinder, nothing makes it.
    assert thought["count"] == 2
    assert "part" not in thought
    assert thought["lacking"] == "dry tinder"
    assert thought["toward"] == "Campfire"
    again = think(lib, state, 1)
    assert "hint" not in again and again["lacking"] == "dry tinder"
    # With no kindling either, the campfire lacks kindling (found) and the
    # small flame (made): the made part is followed first, back to the tinder.
    state.protagonist.inventory.pop(P + "twig")
    far = think(lib, state, 2)
    assert far["lacking"] == "dry tinder" and far["toward"] == "Campfire"


def test_lacking_is_not_sent_at_strict_or_without_aims() -> None:
    lib, state = fresh()
    state.protagonist.inventory.pop(P + "dry-grass")
    state.craft_help = "strict"
    assert think(lib, state, 3) == {"count": 2}
    lib, state = fresh()
    state.protagonist.inventory.pop(P + "dry-grass")
    for progress in state.quests.values():
        progress.status = QuestStatus.FAILED
    thought = think(lib, state, 2)
    assert thought["part"] == P + "knife" and "lacking" not in thought


def test_lacking_follows_what_must_be_made_before_what_must_be_found() -> None:
    """With nothing toward a fire, Think points at the start of the chain.

    The campfire's own missing parts are the small flame (made) and the fuel
    (found). Following the made part first leads back to the tinder, so the
    player hears what to go and find first, not what the last step burns.
    """
    from mace.content import load_library
    from mace.engine.actions import Think
    from mace.session import Session

    shipped = load_library(Path(__file__).parent.parent / "packs")
    session = Session.begin(shipped, "first-night", seed="lacking")
    thoughts = []
    for _ in range(2):
        session.perform(Think())
        thoughts += [e.payload() for e in session.events if e.kind == "craft.thought"]
    assert thoughts[-1]["toward"] == "Campfire"
    assert thoughts[-1]["lacking"] == "something dry and fibrous"
