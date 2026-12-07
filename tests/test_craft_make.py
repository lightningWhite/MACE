"""Making what is already known: which parts Make uses, and what it remembers.

docs/15-crafting.md § Know-how, § Which parts Make uses.
"""

from pathlib import Path
from typing import Any

from craft_support import ITEMS, RECIPES, VERBS, act, held, kinds, opened, payload
from mace.engine.actions import Craft, Make, decode
from mace.engine.step import context_for, equip_item

KNOWN_SPEAR = [{**RECIPES[0], "known": True}, RECIPES[1]]


def used(result: Any) -> list[str]:
    """The local ids a `craft.made` event says were used up, in order."""
    return [row["item"].split(":")[1] for row in payload(result, "craft.made")["used"]]


def test_a_recipe_marked_known_is_known_from_the_start(tmp_path: Path) -> None:
    _lib, state = opened(tmp_path, recipes=KNOWN_SPEAR)
    assert state.known_recipes == ["tiny:spear"]


def test_make_gathers_the_parts_and_says_it_is_not_the_first_time(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=KNOWN_SPEAR
    )
    result = act(state, lib, Make("spear"))
    assert held(state) == {"spear": 1}
    assert payload(result, "craft.made")["firstTime"] is False
    assert "recipe.learned" not in kinds(result)


def test_make_takes_the_recipes_minutes_through_the_remainder(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=KNOWN_SPEAR
    )
    result = act(state, lib, Make("spear"))
    assert (state.tick, state.craft_minutes) == (1, 15)
    assert payload(result, "world.time")["minutes"] == 30


def test_make_on_something_unknown_is_refused(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Make("spear"))
    refused = payload(result, "craft.refused")
    assert refused["reason"] == "You don't know how to make that."
    assert refused["recipe"] == "tiny:spear"
    assert held(state) == {"branch": 1, "flint": 1, "vine": 1}
    assert (state.tick, state.craft_minutes) == (0, 0)


def test_make_names_what_is_missing(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"flint": 1}, recipes=KNOWN_SPEAR)
    result = act(state, lib, Make("spear"))
    assert payload(result, "craft.refused")["reason"] == (
        "You're missing: a straight stick, something to bind with."
    )
    assert held(state) == {"flint": 1}


def test_make_names_a_count_when_more_than_one_is_missing(tmp_path: Path) -> None:
    recipes = [{**RECIPES[1], "known": True}]
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 2, "striker": 1}, recipes=recipes
    )
    result = act(state, lib, Make("fire"))
    assert payload(result, "craft.refused")["reason"] == "You're missing: kindling ×3."


def test_make_does_not_ask_for_a_selection_of_its_own(tmp_path: Path) -> None:
    recipes = [{**RECIPES[1], "known": True}]
    lib, state = opened(
        tmp_path,
        carrying={"moss": 1, "twig": 3, "striker": 1, "rock": 4},
        recipes=recipes,
    )
    act(state, lib, Make("fire"))
    assert held(state) == {"rock": 4, "striker": 1, "ember": 1}


def test_make_prefers_what_the_player_has_the_most_of(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 3, "obsidian": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    result = act(state, lib, Make("spear"))
    assert used(result) == ["branch", "flint", "vine"]


def test_make_prefers_the_cheaper_when_the_counts_are_equal(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "obsidian": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    # flint is worth 5 and obsidian 1 in the test pack, so the cheap one goes.
    result = act(state, lib, Make("spear"))
    assert used(result) == ["branch", "obsidian", "vine"]


def test_make_takes_the_first_in_the_pack_when_all_else_is_equal(
    tmp_path: Path,
) -> None:
    items = [
        {**ITEMS[2], "item": {"baseValue": 2}},
        {**ITEMS[2], "id": "chert", "item": {"baseValue": 2}},
        *[one for one in ITEMS if one["id"] not in {"flint"}],
    ]
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "chert": 1, "vine": 1},
        items=items,
        recipes=KNOWN_SPEAR,
    )
    result = act(state, lib, Make("spear"))
    assert used(result) == ["branch", "chert", "vine"]


def test_make_never_uses_something_equipped_if_anything_else_will_do(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "obsidian": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    equip_item("tiny:obsidian", context_for(lib, state), [])
    result = act(state, lib, Make("spear"))
    # The obsidian is the cheaper of the two, and equal in number, so only
    # being worn keeps it out.
    assert used(result) == ["branch", "flint", "vine"]
    assert state.protagonist.equipment == {"mainHand": "tiny:obsidian"}


def test_make_uses_something_equipped_when_nothing_else_will_do(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "obsidian": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    equip_item("tiny:obsidian", context_for(lib, state), [])
    result = act(state, lib, Make("spear"))
    assert used(result) == ["branch", "obsidian", "vine"]
    assert state.protagonist.equipment == {}
    assert held(state) == {"spear": 1}


def test_the_players_pick_beats_the_rule(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 3, "obsidian": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    result = act(state, lib, Make("spear", using=((2, "tiny:obsidian"),)))
    assert used(result) == ["branch", "obsidian", "vine"]


def test_a_pick_that_will_not_do_is_refused(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "vine": 1, "rock": 1},
        recipes=KNOWN_SPEAR,
    )
    result = act(state, lib, Make("spear", using=((2, "rock"),)))
    assert payload(result, "craft.refused")["reason"] == (
        "Rock won't do for a sharp stone."
    )
    assert held(state) == {"branch": 1, "flint": 1, "vine": 1, "rock": 1}


def test_a_pick_for_a_part_that_is_not_there_is_a_rule_failure(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
    )
    result = act(state, lib, Make("spear", using=((9, "flint"),)))
    assert kinds(result)[0] == "engine.rule-failed"


def test_the_pick_is_remembered_until_it_runs_out(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 3, "flint": 5, "obsidian": 2, "vine": 3},
        recipes=KNOWN_SPEAR,
    )
    first = act(state, lib, Make("spear", using=((2, "tiny:obsidian"),)))
    assert used(first)[1] == "obsidian"
    assert state.make_with["tiny:spear"] == {2: "tiny:obsidian"}

    second = act(state, lib, Make("spear"))
    assert used(second)[1] == "obsidian"
    assert "obsidian" not in held(state)

    third = act(state, lib, Make("spear"))
    assert used(third)[1] == "flint"
    assert state.make_with["tiny:spear"] == {}


def test_the_first_choice_is_what_was_used_at_discovery(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 3, "flint": 5, "obsidian": 2, "vine": 3},
    )
    act(state, lib, Craft(("branch", "obsidian", "vine"), "lash"))
    assert state.make_with["tiny:spear"] == {
        1: "tiny:branch",
        2: "tiny:obsidian",
        3: "tiny:vine",
    }

    result = act(state, lib, Make("spear"))
    # Five flint to one obsidian, and still the obsidian goes: it is what the
    # player worked the recipe out with.
    assert used(result) == ["branch", "obsidian", "vine"]


def test_remaking_by_trying_again_does_not_change_the_remembered_choice(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 3, "flint": 5, "obsidian": 2, "vine": 3},
    )
    act(state, lib, Craft(("branch", "obsidian", "vine"), "lash"))
    act(state, lib, Craft(("branch", "flint", "vine"), "lash"))
    assert state.make_with["tiny:spear"][2] == "tiny:obsidian"


def test_a_remembered_choice_that_no_longer_fits_is_dropped_and_the_rest_kept(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 3, "flint": 2, "obsidian": 1, "vine": 3},
    )
    act(state, lib, Craft(("branch", "obsidian", "vine"), "lash"))
    act(state, lib, Make("spear"))
    assert state.make_with["tiny:spear"] == {1: "tiny:branch", 3: "tiny:vine"}


def test_part_choices_do_not_starve_a_later_part(tmp_path: Path) -> None:
    """One stick is tagged for both parts; the search has to give each a stick."""
    recipes = [
        {
            "id": "frame",
            "name": "Frame",
            "verb": "lash",
            "known": True,
            "inputs": [{"tag": "kindling"}, {"tag": "straight-stick"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1, "twig": 1}, recipes=recipes)
    result = act(state, lib, Make("frame"))
    # Twig is cheaper, so it takes the first part; the branch, which is the
    # only thing that can be a straight stick, is left for the second.
    assert used(result) == ["twig", "branch"]


def test_make_refuses_when_the_verb_needs_are_unmet(tmp_path: Path) -> None:
    recipes = [
        {
            "id": "point",
            "name": "Point",
            "verb": "whittle",
            "known": True,
            "inputs": [{"item": "branch"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1}, recipes=recipes)
    result = act(state, lib, Make("point"))
    assert payload(result, "craft.refused")["reason"] == "You'd need a knife for that."
    assert held(state) == {"branch": 1}


def test_make_and_craft_records_round_trip_through_decode() -> None:
    craft = Craft(("branch", "tiny:flint"), "lash")
    assert decode(craft.record()) == craft

    make = Make("spear", using=((2, "tiny:obsidian"), (3, "vine")))
    assert make.record() == {
        "kind": "make",
        "recipe": "spear",
        "using": {"2": "tiny:obsidian", "3": "vine"},
    }
    assert decode(make.record()) == make
    assert decode(Make("spear").record()) == Make("spear")


def test_craft_and_make_both_spend_the_carried_copy_before_the_worn_one(
    tmp_path: Path,
) -> None:
    """One rule for both actions: carried copies first, worn only if short."""
    for name, action in (
        ("craft", Craft(("branch", "obsidian", "vine"), "lash")),
        ("make", Make("spear")),
    ):
        lib, state = opened(
            tmp_path / name,
            carrying={"branch": 1, "obsidian": 2, "vine": 1},
            recipes=KNOWN_SPEAR,
        )
        equip_item("tiny:obsidian", context_for(lib, state), [])
        assert state.protagonist.inventory["tiny:obsidian"] == 1

        result = act(state, lib, action)

        assert used(result) == ["branch", "obsidian", "vine"]
        assert state.protagonist.equipment == {"mainHand": "tiny:obsidian"}
        assert "tiny:obsidian" not in state.protagonist.inventory


def test_make_refuses_a_recipe_whose_verb_is_not_for_crafting(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"branch": 1, "flint": 1, "vine": 1},
        recipes=KNOWN_SPEAR,
        verbs=[{"id": "lash", "name": "Lash", "for": "gather"}, VERBS[1]],
    )
    before = dict(state.protagonist.inventory)
    result = act(state, lib, Make("spear"))
    assert payload(result, "craft.refused")["recipe"] == "tiny:spear"
    assert state.protagonist.inventory == before
