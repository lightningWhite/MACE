"""Trying things at the Workbench: what matches, what does not, and what it costs.

docs/15-crafting.md § Trying something, § Matching is exact, § Tools.
"""

from pathlib import Path

from craft_support import ITEMS, RECIPES, act, held, kinds, opened, payload
from mace.engine.actions import Craft


def test_the_right_things_and_the_right_verb_make_something(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})

    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))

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
    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["You lash it together. It is Spear."]


def test_the_default_line_is_you_make_the_name(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1}, crafting=True
    )
    result = act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["You make Fire."]


def test_order_of_selection_does_not_matter(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(targets=("vine", "branch", "flint", "vine")))
    assert "craft.made" in kinds(result)


def test_an_extra_thing_means_no_match_and_nothing_is_lost(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1, "rock": 1}
    )
    before = dict(state.protagonist.inventory)

    result = act(state, lib, Craft(targets=("branch", "flint", "vine", "rock")))

    assert "craft.made" not in kinds(result)
    failed = payload(result, "craft.failed")
    assert failed["using"] == []
    assert failed["targets"] == ["tiny:branch", "tiny:flint", "tiny:rock", "tiny:vine"]
    assert failed["lost"] == []
    assert state.protagonist.inventory == before
    assert state.known_recipes == []


def test_a_missing_part_means_no_match(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(targets=("branch", "flint")))
    assert "craft.failed" in kinds(result)
    assert "craft.made" not in kinds(result)


def test_the_wrong_role_means_no_match(tmp_path: Path) -> None:
    """Fire is the striker used on the tinder and kindling, not the other way."""
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1})
    result = act(state, lib, Craft(using=("moss", "twig"), targets=("striker",)))
    assert "craft.failed" in kinds(result)
    assert "craft.made" not in kinds(result)
    assert payload(result, "craft.failed")["warmth"] == {"kind": "swapped"}
    assert held(state) == {"moss": 1, "twig": 3, "striker": 1}


def test_a_stray_thing_means_no_match_even_in_the_right_roles(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1, "rock": 1}
    )
    result = act(
        state, lib, Craft(using=("striker",), targets=("moss", "twig", "rock"))
    )
    assert "craft.made" not in kinds(result)
    assert payload(result, "craft.failed")["warmth"] == {"kind": "extra"}


def test_alternatives_for_one_part_may_all_be_selected(tmp_path: Path) -> None:
    """Both stones are valid for "a sharp stone": the better-ranked one is used."""
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "obsidian": 1, "vine": 1}
    )
    result = act(state, lib, Craft(targets=("branch", "flint", "obsidian", "vine")))
    made = payload(result, "craft.made")
    # Most held ties, so the lower baseValue goes: obsidian (1) before flint (5),
    # and the one not used stays in the pack.
    assert made["used"][1]["item"] == "tiny:obsidian"
    assert held(state) == {"flint": 1, "spear": 1}


def test_any_thing_with_the_tag_will_do(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "obsidian": 1, "vine": 1})
    result = act(state, lib, Craft(targets=("branch", "obsidian", "vine")))
    assert payload(result, "craft.made")["used"][1]["item"] == "tiny:obsidian"


def test_a_tool_is_selected_and_kept(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1})
    result = act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))
    assert held(state) == {"ember": 1, "striker": 1}
    assert payload(result, "craft.made")["used"] == [
        {"item": "tiny:moss", "qty": 1},
        {"item": "tiny:twig", "qty": 3},
    ]


def test_a_tool_left_out_is_no_match(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1})
    result = act(state, lib, Craft(targets=("moss", "twig")))
    assert "craft.failed" in kinds(result)
    assert held(state) == {"moss": 1, "twig": 3, "striker": 1}


def test_quantities_are_taken_from_what_is_carried(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 2, "twig": 7, "striker": 1})
    act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))
    assert held(state) == {"moss": 1, "twig": 4, "striker": 1, "ember": 1}


def test_too_few_is_a_refusal_the_engine_writes_itself(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 2, "striker": 1})
    before = dict(state.protagonist.inventory)

    result = act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))

    refused = payload(result, "craft.refused")
    assert refused["reason"] == "You'll need more Twig than that (3)."
    assert "verb" not in refused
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
            "targets": [{"tag": "straight-stick"}, {"tag": "kindling"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 2}, recipes=recipes)
    result = act(state, lib, Craft(targets=("branch",)))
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
            "targets": [{"tag": "straight-stick"}, {"tag": "kindling"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1}, recipes=recipes)
    result = act(state, lib, Craft(targets=("branch",)))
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
            "targets": [{"tag": "kindling"}, {"tag": "straight-stick"}],
            "output": [{"item": "frame"}],
        }
    ]
    lib, state = opened(tmp_path, carrying={"branch": 1, "twig": 1}, recipes=recipes)
    result = act(state, lib, Craft(targets=("twig", "branch")))
    assert [row["item"] for row in payload(result, "craft.made")["used"]] == [
        "tiny:twig",
        "tiny:branch",
    ]


def test_when_several_recipes_match_the_player_is_asked_which(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "second-best",
            "name": "Frame",
            "verb": "lash",
            "targets": [{"tag": "cordage"}],
            "output": [{"item": "frame"}],
        },
        {
            "id": "better",
            "name": "Spear",
            "verb": "lash",
            "targets": [{"item": "vine"}],
            "output": [{"item": "spear"}],
        },
    ]
    lib, state = opened(tmp_path, carrying={"vine": 1}, recipes=recipes)
    result = act(state, lib, Craft(targets=("vine",)))
    # Nothing happens yet: the engine asks which was meant, in content order,
    # and names no recipe.
    assert kinds(result)[0] == "craft.choose"
    assert payload(result, "craft.choose") == {
        "options": [
            {"index": 0, "verb": "Lash", "prompt": "Bind them together", "n": 1},
            {"index": 1, "verb": "Lash", "prompt": "Bind them together", "n": 2},
        ]
    }
    assert "craft.made" not in kinds(result)
    assert (state.tick, state.craft_minutes) == (0, 0)
    assert state.tried == set()
    assert held(state) == {"vine": 1}

    chosen = act(state, lib, Craft(targets=("vine",), choice=1))
    assert payload(chosen, "craft.made")["recipe"] == "tiny:better"
    assert held(state) == {"spear": 1}

    # An answer to a question that was not asked.
    lib, state = opened(tmp_path / "again", carrying={"vine": 1}, recipes=recipes)
    refused = act(state, lib, Craft(targets=("vine",), choice=5))
    assert (
        payload(refused, "craft.refused")["reason"] == "That isn't one of the choices."
    )


def test_a_short_recipe_is_still_offered_and_choosing_it_says_what_is_short(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "needs-two",
            "name": "Two",
            "verb": "lash",
            "targets": [{"tag": "cordage", "qty": 2}],
            "output": [{"item": "frame"}],
        },
        {
            "id": "needs-one",
            "name": "One",
            "verb": "combine",
            "targets": [{"item": "vine"}],
            "output": [{"item": "spear"}],
        },
    ]
    verbs = [
        {"id": "lash", "name": "Lash"},
        {"id": "combine", "name": "Combine"},
    ]
    lib, state = opened(tmp_path, carrying={"vine": 1}, recipes=recipes, verbs=verbs)
    asked = act(state, lib, Craft(targets=("vine",)))
    # Both are offered whatever is carried, so the question never silently
    # picks for a player who meant the other.
    assert [o["verb"] for o in payload(asked, "craft.choose")["options"]] == [
        "Lash",
        "Combine",
    ]
    short = act(state, lib, Craft(targets=("vine",), choice=0))
    assert payload(short, "craft.refused")["reason"] == (
        "You'll need more Vine than that (2)."
    )
    assert state.tried == set() and held(state) == {"vine": 1}
    made = act(state, lib, Craft(targets=("vine",), choice=1))
    assert payload(made, "craft.made")["recipe"] == "tiny:needs-one"


def test_alike_options_get_an_ordinal_and_unlike_ones_do_not(tmp_path: Path) -> None:
    recipes = [
        {
            "id": "a",
            "name": "A",
            "targets": [{"item": "vine"}],
            "output": [{"item": "frame"}],
        },
        {
            "id": "b",
            "name": "B",
            "targets": [{"item": "vine"}],
            "output": [{"item": "spear"}],
        },
        {
            "id": "c",
            "name": "C",
            "verb": "lash",
            "targets": [{"item": "vine"}],
            "output": [{"item": "rock"}],
        },
    ]
    lib, state = opened(tmp_path, carrying={"vine": 1}, recipes=recipes)
    options = payload(act(state, lib, Craft(targets=("vine",))), "craft.choose")[
        "options"
    ]
    assert [(o["index"], o.get("n")) for o in options] == [(0, 1), (1, 2), (2, None)]
    bad = act(state, lib, Craft(targets=("vine",), choice=1))
    assert "craft.made" in kinds(bad)


def test_a_choice_that_is_not_a_whole_number_is_an_error(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"vine": 1})
    result = act(state, lib, Craft(targets=("vine",), choice="1"))  # type: ignore[arg-type]
    assert "engine.rule-failed" in kinds(result)
    assert held(state) == {"vine": 1}


def test_nothing_matching_says_the_games_line_and_costs_its_minutes(
    tmp_path: Path,
) -> None:
    lib, state = opened(
        tmp_path,
        carrying={"rock": 1},
        crafting={"nothing": "It falls apart.", "tryMinutes": 20},
    )
    result = act(state, lib, Craft(targets=("rock",)))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["It falls apart."]
    assert state.craft_minutes == 20 and state.tick == 0


def test_a_game_with_no_line_says_nothing_comes_of_it(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"rock": 1})
    result = act(state, lib, Craft(targets=("rock",)))
    said = [e.payload()["text"] for e in result.events if e.kind == "narrate"]
    assert said == ["Nothing comes of it."]


def test_something_not_carried_is_refused(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1})
    result = act(state, lib, Craft(targets=("branch", "vine")))
    assert payload(result, "craft.refused")["reason"] == "You aren't carrying Vine."


def test_an_empty_selection_is_refused(tmp_path: Path) -> None:
    lib, state = opened(tmp_path)
    result = act(state, lib, Craft())
    assert "craft.refused" in kinds(result)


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
            "using": [{"item": "worn-striker"}],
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

    result = act(state, lib, Craft(using=("worn-striker",), targets=("moss", "twig")))

    assert "craft.made" in kinds(result)
    assert state.protagonist.equipment == {"mainHand": "tiny:worn-striker"}


def test_a_consumed_tool_is_used_up(tmp_path: Path) -> None:
    recipes = [
        {**RECIPES[1], "using": [{"item": "striker", "consumed": True}]},
    ]
    lib, state = opened(
        tmp_path, carrying={"moss": 1, "twig": 3, "striker": 1}, recipes=recipes
    )
    act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))
    assert held(state) == {"ember": 1}


def test_an_input_marked_not_consumed_is_kept(tmp_path: Path) -> None:
    recipes = [
        {
            **RECIPES[0],
            "targets": [
                {"tag": "straight-stick"},
                {"tag": "sharp-stone", "consumed": False},
                {"tag": "cordage"},
            ],
        }
    ]
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=recipes
    )
    act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert held(state) == {"flint": 1, "spear": 1}
