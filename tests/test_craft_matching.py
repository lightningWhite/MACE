"""Trying things at the Workbench: what matches, what does not, and what it costs.

docs/15-crafting.md § Trying something, § Matching is exact, § Tools.
"""

from pathlib import Path

from craft_support import ITEMS, RECIPES, VERBS, act, held, kinds, opened, payload
from mace.engine.actions import Craft


def test_the_right_things_and_the_right_verb_make_something(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})

    result = act(state, lib, Craft(("branch", "flint", "vine"), "lash"))

    assert held(state) == {"spear": 1}
    made = payload(result, "craft.made")
    assert made["recipe"] == "tiny:spear"
    assert made["name"] == "Spear"
    assert made["firstTime"] is True
    assert made["made"] == [{"item": "tiny:spear", "qty": 1}]
    assert [row["item"] for row in made["used"]] == [
        "tiny:branch",
        "tiny:flint",
        "tiny:vine",
    ]
    assert payload(result, "recipe.learned") == {
        "recipe": "tiny:spear",
        "name": "Spear",
    }
    assert "tiny:spear" in state.known_recipes


def test_a_recipe_says_its_own_line_with_its_name_in_it(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(("branch", "flint", "vine"), "lash"))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["You lash it together. It is Spear."]


def test_the_default_line_is_you_make_the_name(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1}, crafting=True
    )
    result = act(state, lib, Craft(("moss", "twig", "striker"), "strike"))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["You make Fire."]


def test_order_of_selection_does_not_matter(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(("vine", "branch", "flint", "vine"), "lash"))
    assert "craft.made" in kinds(result)


def test_an_extra_thing_means_no_match_and_nothing_is_lost(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1, "rock": 1}
    )
    before = dict(state.protagonist.inventory)

    result = act(state, lib, Craft(("branch", "flint", "vine", "rock"), "lash"))

    assert "craft.made" not in kinds(result)
    assert payload(result, "craft.failed")["things"] == [
        "tiny:branch",
        "tiny:flint",
        "tiny:rock",
        "tiny:vine",
    ]
    assert payload(result, "craft.failed")["lost"] == []
    assert state.protagonist.inventory == before
    assert state.known_recipes == []


def test_a_missing_part_means_no_match(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(("branch", "flint"), "lash"))
    assert "craft.failed" in kinds(result)
    assert "craft.made" not in kinds(result)


def test_the_wrong_verb_means_no_match(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(("branch", "flint", "vine"), "strike"))
    assert "craft.failed" in kinds(result)
    assert held(state) == {"branch": 1, "flint": 1, "vine": 1}


def test_any_thing_with_the_tag_will_do(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "obsidian": 1, "vine": 1})
    result = act(state, lib, Craft(("branch", "obsidian", "vine"), "lash"))
    assert payload(result, "craft.made")["used"][1]["item"] == "tiny:obsidian"


def test_a_tool_is_selected_and_kept(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1})
    result = act(state, lib, Craft(("moss", "twig", "striker"), "strike"))
    assert held(state) == {"ember": 1, "striker": 1}
    assert payload(result, "craft.made")["used"] == [
        {"item": "tiny:moss", "qty": 1},
        {"item": "tiny:twig", "qty": 3},
    ]


def test_a_tool_left_out_is_no_match(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1})
    result = act(state, lib, Craft(("moss", "twig"), "strike"))
    assert "craft.failed" in kinds(result)
    assert held(state) == {"moss": 1, "twig": 3, "striker": 1}


def test_quantities_are_taken_from_what_is_carried(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 2, "twig": 7, "striker": 1})
    act(state, lib, Craft(("moss", "twig", "striker"), "strike"))
    assert held(state) == {"moss": 1, "twig": 4, "striker": 1, "ember": 1}


def test_too_few_is_a_refusal_the_engine_writes_itself(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 2, "striker": 1})
    before = dict(state.protagonist.inventory)

    result = act(state, lib, Craft(("moss", "twig", "striker"), "strike"))

    refused = payload(result, "craft.refused")
    assert refused["reason"] == "You'll need more Twig than that (3)."
    assert refused["verb"] == "tiny:strike"
    assert "craft.failed" not in kinds(result) and "craft.made" not in kinds(result)
    assert state.protagonist.inventory == before
    assert (state.tick, state.craft_minutes) == (0, 0)
    assert "world.time" not in kinds(result)
    assert state.known_recipes == []


def test_one_thing_may_fill_two_parts_if_there_is_enough_of_it(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "frame",
            "name": "Frame",
            "verb": "lash",
            "inputs": [{"tag": "straight-stick"}, {"tag": "kindling"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 2}, recipes=recipes)
    result = act(state, lib, Craft(("branch",), "lash"))
    assert payload(result, "craft.made")["used"] == [{"item": "tiny:branch", "qty": 2}]
    assert held(state) == {"frame": 1}


def test_one_thing_filling_two_parts_still_needs_enough_of_it(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "frame",
            "name": "Frame",
            "verb": "lash",
            "inputs": [{"tag": "straight-stick"}, {"tag": "kindling"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1}, recipes=recipes)
    result = act(state, lib, Craft(("branch",), "lash"))
    assert payload(result, "craft.refused")["reason"] == (
        "You'll need more Branch than that (2)."
    )


def test_the_search_finds_the_assignment_that_uses_everything_selected(
    tmp_path: Path,
) -> None:
    """Both parts could take the branch; only one way uses the twig too."""
    recipes = [
        {
            "id": "frame",
            "name": "Frame",
            "verb": "lash",
            "inputs": [{"tag": "kindling"}, {"tag": "straight-stick"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1, "twig": 1}, recipes=recipes)
    result = act(state, lib, Craft(("twig", "branch"), "lash"))
    assert [row["item"] for row in payload(result, "craft.made")["used"]] == [
        "tiny:twig",
        "tiny:branch",
    ]


def test_when_several_recipes_match_the_first_in_content_order_wins(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "second-best",
            "name": "Frame",
            "verb": "lash",
            "inputs": [{"tag": "cordage"}],
            "output": [{"item": "frame"}],
        },
        {
            "id": "better",
            "name": "Spear",
            "verb": "lash",
            "inputs": [{"item": "vine"}],
            "output": [{"item": "spear"}],
        },
    ]
    lib, state = opened(tmp_path, carrying={"vine": 1}, recipes=recipes)
    result = act(state, lib, Craft(("vine",), "lash"))
    assert payload(result, "craft.made")["recipe"] == "tiny:second-best"
    assert held(state) == {"frame": 1}


def test_a_later_recipe_matches_when_the_first_is_short(tmp_path: Path) -> None:
    recipes = [
        {
            "id": "needs-two",
            "name": "Two",
            "verb": "lash",
            "inputs": [{"tag": "cordage", "qty": 2}],
            "output": [{"item": "frame"}],
        },
        {
            "id": "needs-one",
            "name": "One",
            "verb": "lash",
            "inputs": [{"item": "vine"}],
            "output": [{"item": "spear"}],
        },
    ]
    lib, state = opened(tmp_path, carrying={"vine": 1}, recipes=recipes)
    result = act(state, lib, Craft(("vine",), "lash"))
    assert payload(result, "craft.made")["recipe"] == "tiny:needs-one"


def test_nothing_matching_says_the_verbs_line_and_costs_its_minutes(
    tmp_path: Path,
) -> None:
    verbs = [{**VERBS[0], "say": "It falls apart.", "minutes": 20}, *VERBS[1:]]
    lib, state = opened(tmp_path, carrying={"rock": 1}, verbs=verbs)
    result = act(state, lib, Craft(("rock",), "lash"))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["It falls apart."]
    assert state.craft_minutes == 20 and state.tick == 0


def test_a_verb_with_no_line_says_nothing_comes_of_it(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"rock": 1})
    result = act(state, lib, Craft(("rock",), "strike"))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["Nothing comes of it."]


def test_a_verb_whose_needs_fail_is_refused_with_its_reason(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1})
    result = act(state, lib, Craft(("branch",), "whittle"))
    assert payload(result, "craft.refused") == {
        "verb": "tiny:whittle",
        "reason": "You'd need a knife for that.",
    }
    assert (state.tick, state.craft_minutes) == (0, 0)
    assert "craft.failed" not in kinds(result)


def test_a_verb_whose_needs_hold_can_be_tried(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "knife": 1})
    result = act(state, lib, Craft(("branch",), "whittle"))
    assert "craft.refused" not in kinds(result)
    assert "craft.failed" in kinds(result)


def test_something_not_carried_is_refused(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1})
    result = act(state, lib, Craft(("branch", "vine"), "lash"))
    assert payload(result, "craft.refused")["reason"] == "You aren't carrying Vine."


def test_an_empty_selection_is_refused(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    result = act(state, lib, Craft((), "lash"))
    assert "craft.refused" in kinds(result)


def test_an_unknown_verb_is_a_rule_failure(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1})
    result = act(state, lib, Craft(("branch",), "juggle"))
    assert kinds(result)[0] == "engine.rule-failed"


def test_something_equipped_can_be_selected_as_a_tool(tmp_path: Path) -> None:
    from mace.engine.step import context_for, equip_item

    items = [
        *ITEMS,
        {
            "id": "worn-striker",
            "kind": "item",
            "name": "Worn Striker",
            "tags": ["striker"],
            "item": {"equipSlot": "mainHand"},
        },
    ]
    recipes = [
        {
            **RECIPES[1],
            "tools": [{"item": "worn-striker"}],
        }
    ]
    lib, state = opened(
        tmp_path,
        carrying={"moss": 1, "twig": 3, "worn-striker": 1},
        items=items,
        recipes=recipes,
    )
    equip_item("tiny:worn-striker", context_for(lib, state), [])
    assert "tiny:worn-striker" not in state.protagonist.inventory

    result = act(state, lib, Craft(("moss", "twig", "worn-striker"), "strike"))

    assert "craft.made" in kinds(result)
    assert state.protagonist.equipment == {"mainHand": "tiny:worn-striker"}


def test_a_consumed_tool_is_used_up(tmp_path: Path) -> None:
    recipes = [
        {**RECIPES[1], "tools": [{"item": "striker", "consumed": True}]},
    ]
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1}, recipes=recipes
    )
    act(state, lib, Craft(("moss", "twig", "striker"), "strike"))
    assert held(state) == {"ember": 1}


def test_an_input_marked_not_consumed_is_kept(tmp_path: Path) -> None:
    recipes = [
        {
            **RECIPES[0],
            "inputs": [
                {"tag": "straight-stick"},
                {"tag": "sharp-stone", "consumed": False},
                {"tag": "cordage"},
            ],
        }
    ]
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=recipes
    )
    act(state, lib, Craft(("branch", "flint", "vine"), "lash"))
    assert held(state) == {"flint": 1, "spear": 1}
