"""The rest of step 1: minutes, know-how, the switch, saves, the view and validation."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

from conftest import write_pack
from craft_support import RECIPES, act, held, kinds, library, opened, payload
from mace.content import load_library, validate_paths
from mace.engine.actions import Craft, Interact, Make, Wait
from mace.engine.conditions import all_hold
from mace.engine.step import context_for
from mace.model import Condition, CraftingRules, Game
from mace.model.jsonschema import content_schema
from mace.session import Session, load, write

REPO_ROOT = Path(__file__).resolve().parent.parent
SPEAR = {"branch": 9, "flint": 9, "vine": 9}


# ── Minutes ───────────────────────────────────────────────────────────────────


def test_short_attempts_add_up_to_a_tick(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"rock": 1, **{k: 1 for k in SPEAR}})
    seen = []
    # Four different guesses: the same one twice is refused for free.
    for thing in ("rock", "branch", "flint", "vine"):
        result = act(state, lib, Craft(targets=(thing,)))
        seen.append((state.tick, state.craft_minutes, "world.time" in kinds(result)))
    # Ten minutes a try, thirty a tick: the third spends one, the fourth none.
    assert seen == [(0, 10, False), (0, 20, False), (1, 0, True), (1, 10, False)]


def test_a_long_job_spends_whole_ticks_and_keeps_the_rest(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert (state.tick, state.craft_minutes) == (1, 15)
    assert payload(result, "world.time")["elapsed"] == 1


def test_the_remainder_is_left_alone_by_everything_else(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"rock": 1})
    act(state, lib, Craft(targets=("rock",)))
    act(state, lib, Wait(3))
    assert (state.tick, state.craft_minutes) == (3, 10)


def test_minutes_follow_the_games_tick_length(tmp_path: Path) -> None:
    from conftest import game_pack
    from craft_support import ITEMS, VERBS, hero
    from mace.engine.step import begin

    game_pack(
        tmp_path,
        game={"rules": {"crafting": True}, "world": {"minutesPerTick": 10}},
        world={
            "entities": [hero(rock=1, branch=1, vine=1), *ITEMS],
            "verbs": VERBS,
            "recipes": [],
        },
    )
    lib = load_library(tmp_path / "tiny")
    state = begin(lib, "tiny").state
    for thing in ("rock", "branch", "vine"):
        act(state, lib, Craft(targets=(thing,)))
    assert (state.tick, state.craft_minutes) == (3, 0)


def test_the_world_moves_with_the_clock(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1})
    act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert state.world_tick == state.tick == 1


def test_a_refusal_costs_no_time(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, carrying={"moss": 1, "twig": 1, "striker": 1})
    act(state, lib, Craft(using=("striker",), targets=("moss", "twig")))
    assert (state.tick, state.craft_minutes) == (0, 0)


# ── Know-how ──────────────────────────────────────────────────────────────────

TEACHER = [
    {
        "id": "taught",
        "say": ["A stranger shows you how."],
        "effects": [{"learnRecipe": "spear"}],
    },
    {
        "id": "gated",
        "say": ["You know it."],
        "when": [{"knowsRecipe": "spear"}],
    },
]


def test_a_learn_recipe_effect_teaches_a_recipe(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, extra={"scenes": TEACHER})
    assert state.known_recipes == []

    result = act(state, lib, Interact("taught"))

    assert state.known_recipes == ["tiny:spear"]
    assert payload(result, "recipe.learned") == {
        "recipe": "tiny:spear",
        "name": "Spear",
    }


def test_learning_something_twice_says_nothing_the_second_time(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, extra={"scenes": TEACHER})
    act(state, lib, Interact("taught"))
    again = act(state, lib, Interact("taught"))
    assert "recipe.learned" not in kinds(again)
    assert state.known_recipes == ["tiny:spear"]


def test_knows_recipe_asks_whether_the_player_knows_it(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, extra={"scenes": TEACHER})
    asked = Condition.model_validate({"knowsRecipe": "spear"})
    context = context_for(lib, state)

    assert all_hold([asked], context) is False
    act(state, lib, Interact("taught"))
    assert all_hold([asked], context) is True


def test_knows_recipe_gates_a_scene(tmp_path: Path) -> None:
    lib, state = opened(tmp_path, extra={"scenes": TEACHER})
    before = act(state, lib, Interact("gated"))
    assert not [e for e in before.events if e.kind == "narrate"]

    act(state, lib, Interact("taught"))
    after = act(state, lib, Interact("gated"))
    assert [e.payload()["text"] for e in after.events if e.kind == "narrate"] == [
        "You know it."
    ]


def test_a_recipe_can_apply_effects_when_it_works(tmp_path: Path) -> None:
    recipes = [
        {
            **RECIPES[0],
            "effects": [
                {"adjustStat": {"stat": "stamina", "delta": -4, "reason": "the work"}}
            ],
        }
    ]
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=recipes
    )
    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert payload(result, "stat.changed")["delta"] == -4


def test_a_recipes_effects_can_ask_the_runner_for_time(tmp_path: Path) -> None:
    recipes = [{**RECIPES[0], "effects": [{"advanceTime": {"ticks": 2}}]}]
    lib, state = opened(
        tmp_path, carrying={"branch": 1, "flint": 1, "vine": 1}, recipes=recipes
    )
    act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert state.tick == 3  # a tick for the recipe's 45 minutes, two for the effect


# ── The switch ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("crafting", [None, False])
def test_crafting_off_refuses_a_try(tmp_path: Path, crafting: Any) -> None:
    lib, state = opened(tmp_path, carrying=SPEAR, crafting=crafting)
    before = dict(state.protagonist.inventory)

    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))

    refused = payload(result, "craft.refused")
    assert refused["reason"] == "There's nothing to make things with here."
    assert state.protagonist.inventory == before
    assert (state.tick, state.craft_minutes) == (0, 0)


@pytest.mark.parametrize("crafting", [None, False])
def test_crafting_off_refuses_make_even_for_a_known_recipe(
    tmp_path: Path, crafting: Any
) -> None:
    recipes = [{**RECIPES[0], "known": True}]
    lib, state = opened(tmp_path, carrying=SPEAR, crafting=crafting, recipes=recipes)
    result = act(state, lib, Make("spear"))
    assert "craft.refused" in kinds(result)
    assert held(state) == {"branch": 9, "flint": 9, "vine": 9}


def test_crafting_true_is_on_with_the_defaults(tmp_path: Path) -> None:
    lib, _state = opened(tmp_path)
    game = lib.pack("tiny").game
    assert game is not None
    assert game.rules.crafting == CraftingRules()
    assert (game.rules.crafting.help, game.rules.crafting.think_minutes) == (
        "guided",
        10,
    )


def test_crafting_can_carry_its_settings(tmp_path: Path) -> None:
    lib, state = opened(
        tmp_path,
        carrying=SPEAR,
        crafting={"help": "strict", "thinkMinutes": 0},
    )
    game = lib.pack("tiny").game
    assert game is not None
    assert game.rules.crafting == CraftingRules(help="strict", think_minutes=0)
    result = act(state, lib, Craft(targets=("branch", "flint", "vine")))
    assert "craft.made" in kinds(result)


def test_crafting_is_off_by_default_and_false_is_off() -> None:
    assert Game.model_validate(_game()).rules.crafting is None
    assert Game.model_validate(_game(crafting=False)).rules.crafting is None


def test_an_unknown_help_level_is_an_error() -> None:
    with pytest.raises(ValueError, match="help"):
        Game.model_validate(_game(crafting={"help": "lavish"}))


def test_crafting_round_trips_through_its_authored_form() -> None:
    for written in (True, {"help": "open"}, {"thinkMinutes": 0}, False):
        game = Game.model_validate(_game(crafting=written))
        again = Game.model_validate(game.authored())
        assert again.rules.crafting == game.rules.crafting


def _game(**rules: Any) -> dict[str, Any]:
    return {
        "name": "G",
        "player": {"entity": "hero", "startLocation": "home"},
        "rules": rules,
    }


def test_the_schema_accepts_every_way_of_turning_crafting_on() -> None:
    validator = Draft202012Validator(content_schema())
    for written in (True, False, {}, {"help": "open", "thinkMinutes": 5}):
        document = {"game": _game(crafting=written)}
        assert not list(validator.iter_errors(document)), written
    assert list(validator.iter_errors({"game": _game(crafting={"help": "lavish"})}))
    assert list(validator.iter_errors({"game": _game(crafting="yes")}))


# ── Saves ─────────────────────────────────────────────────────────────────────


def test_a_save_replays_discovery_and_the_remembered_choice(tmp_path: Path) -> None:
    lib = library(tmp_path / "pack", carrying=SPEAR | {"obsidian": 2})
    session = Session.begin(lib, "tiny")
    session.perform(Craft(targets=("branch", "obsidian", "vine")))
    session.perform(Craft(targets=("branch",)))
    session.perform(Make("spear", using=((2, "tiny:flint"),)))
    saved = tmp_path / "save.json"
    write(session, saved)

    record = json.loads(saved.read_text())
    assert [one["kind"] for one in record["actions"]] == ["craft", "craft", "make"]

    again, drift = load(saved, lib)

    assert drift == []
    assert again.state.known_recipes == session.state.known_recipes == ["tiny:spear"]
    assert again.state.make_with == session.state.make_with
    assert again.state.craft_minutes == session.state.craft_minutes
    assert again.state.tick == session.state.tick
    assert again.state.protagonist.inventory == session.state.protagonist.inventory


def test_a_save_without_any_crafting_still_loads(tmp_path: Path) -> None:
    lib = library(tmp_path / "pack", carrying=SPEAR)
    session = Session.begin(lib, "tiny")
    session.perform(Wait(2))
    saved = tmp_path / "old.json"
    write(session, saved)

    again, _ = load(saved, lib)

    assert again.state.known_recipes == []
    assert again.state.make_with == {}
    assert again.state.craft_minutes == 0


# ── The view-model ────────────────────────────────────────────────────────────


def test_the_workbench_is_only_in_the_view_when_crafting_is_on(
    tmp_path: Path,
) -> None:
    targets = Session.begin(library(tmp_path / "targets", carrying=SPEAR), "tiny")
    off = Session.begin(library(tmp_path / "off", crafting=None), "tiny")

    assert targets.view().workbench is not None
    assert "workbench" in targets.view().record()
    assert off.view().workbench is None
    assert "workbench" not in off.view().record()


def test_the_workbench_lists_the_pack_and_no_verbs(tmp_path: Path) -> None:
    session = Session.begin(
        library(tmp_path, carrying={"branch": 2, "rock": 1}), "tiny"
    )
    bench = session.view().record()["workbench"]

    assert [(t["item"], t["qty"]) for t in bench["pack"]] == [
        ("tiny:branch", 2),
        ("tiny:rock", 1),
    ]
    assert bench["around"] == []
    # Nobody picks a verb any more: use these on those (ADR-0022).
    assert "verbs" not in bench


def test_know_how_cards_say_what_make_will_use_and_what_is_missing(
    tmp_path: Path,
) -> None:
    recipes = [{**RECIPES[0], "known": True}]
    lib = library(
        tmp_path, carrying={"branch": 1, "flint": 2, "obsidian": 1}, recipes=recipes
    )
    session = Session.begin(lib, "tiny")
    card = session.view().record()["workbench"]["knowHow"][0]

    assert card["recipe"] == "tiny:spear"
    assert card["ready"] is False
    assert card["missing"] == ["something to bind with"]
    assert card["minutes"] == 45
    stone = card["parts"][1]
    assert stone["using"] == "tiny:flint"
    assert stone["usingName"] == "Flint"
    assert [one["item"] for one in stone["alternatives"]] == ["tiny:obsidian"]
    assert card["parts"][2]["using"] is None

    session.perform(Make("spear"))  # refused; nothing changes
    assert session.view().record()["workbench"]["knowHow"][0]["ready"] is False


def test_a_ready_card_follows_a_swap(tmp_path: Path) -> None:
    recipes = [{**RECIPES[0], "known": True}]
    lib = library(
        tmp_path,
        carrying={"branch": 2, "flint": 2, "obsidian": 2, "vine": 2},
        recipes=recipes,
    )
    session = Session.begin(lib, "tiny")
    card = session.view().record()["workbench"]["knowHow"][0]
    assert card["ready"] is True
    assert card["parts"][1]["using"] == "tiny:obsidian"  # equal in number, cheaper

    session.perform(Make("spear", using=((2, "tiny:flint"),)))
    card = session.view().record()["workbench"]["knowHow"][0]
    assert card["parts"][1]["using"] == "tiny:flint"


def test_only_known_recipes_appear(tmp_path: Path) -> None:
    session = Session.begin(library(tmp_path, carrying=SPEAR), "tiny")
    assert session.view().record()["workbench"]["knowHow"] == []


def test_a_card_says_why_only_once_the_moment_has_stopped_the_player(
    tmp_path: Path,
) -> None:
    recipes = [
        {
            "id": "point",
            "name": "Point",
            "known": True,
            "targets": [{"item": "branch"}],
            "when": [{"hasItem": {"item": "knife"}}],
            "cannot": "You'd need a knife for that.",
            "output": [{"item": "frame"}],
        }
    ]
    session = Session.begin(
        library(tmp_path, carrying={"branch": 1}, recipes=recipes), "tiny"
    )
    card = session.view().record()["workbench"]["knowHow"][0]
    assert card["ready"] is True and card["reason"] is None

    session.perform(Make("point"))
    card = session.view().record()["workbench"]["knowHow"][0]
    assert card["ready"] is False
    assert card["reason"] == "You'd need a knife for that."
    assert [part["role"] for part in card["parts"]] == ["target"]


# ── Validation ────────────────────────────────────────────────────────────────


def pack_with(root: Path, recipes: list[dict[str, Any]]) -> Path:
    write_pack(
        root,
        "kit",
        kind="library",
        files={
            "items.yml": {
                "entities": [
                    {
                        "id": "stick",
                        "kind": "item",
                        "name": "Stick",
                        "tags": ["straight-stick"],
                    },
                    {"id": "spear", "kind": "item", "name": "Spear"},
                    {"id": "troll", "kind": "actor", "name": "Troll"},
                ],
                "verbs": [
                    {"id": "lash", "name": "Lash"},
                    {"id": "dig", "name": "Dig", "for": "gather"},
                ],
                "recipes": recipes,
            }
        },
    )
    return root / "kit"


def spear(**overrides: Any) -> dict[str, Any]:
    return {
        "id": "spear",
        "name": "Spear",
        "verb": "lash",
        "targets": [{"tag": "straight-stick"}],
        "output": [{"item": "spear"}],
        **overrides,
    }


def test_a_clean_recipe_pack_validates(tmp_path: Path) -> None:
    report = validate_paths(pack_with(tmp_path, [spear()]))
    assert not report.errors and not report.warnings


def test_a_tag_nothing_provides_is_a_warning_not_an_error(tmp_path: Path) -> None:
    pack = pack_with(
        tmp_path, [spear(targets=[{"tag": "straight-stick"}, {"tag": "cordage"}])]
    )
    report = validate_paths(pack)
    assert not report.errors
    [problem] = report.warnings
    assert "cordage" in problem.message
    assert (problem.collection, problem.object_id) == ("recipes", "spear")
    assert problem.field == "targets[1]"


def test_a_tool_tag_nothing_provides_is_a_warning(tmp_path: Path) -> None:
    pack = pack_with(tmp_path, [spear(using=[{"tag": "anvil"}])])
    [problem] = validate_paths(pack).warnings
    assert problem.field == "using[0]"


def test_a_part_that_cannot_be_held_is_a_warning(tmp_path: Path) -> None:
    pack = pack_with(tmp_path, [spear(targets=[{"item": "troll"}])])
    report = validate_paths(pack)
    assert not report.errors
    assert "troll" in report.warnings[0].message


def test_two_recipes_a_player_could_not_tell_apart_are_a_warning(
    tmp_path: Path,
) -> None:
    other = spear(id="other", name="Other", output=[{"item": "spear"}])
    [problem] = validate_paths(pack_with(tmp_path / "a", [spear(), other])).warnings
    assert "different verbs" in problem.message
    assert (problem.collection, problem.object_id) == ("recipes", "other")
    # A different verb tells them apart; so does a part that only one asks for.
    clear = spear(id="other", name="Other", verb="combine")
    assert not validate_paths(pack_with(tmp_path / "b", [spear(), clear])).warnings
    wider = spear(
        id="other", name="Other", targets=[{"tag": "straight-stick"}, {"tag": "cord"}]
    )
    assert not any(
        "different verbs" in w.message
        for w in validate_paths(pack_with(tmp_path / "c", [spear(), wider])).warnings
    )


def test_an_unknown_verb_is_an_error(tmp_path: Path) -> None:
    report = validate_paths(pack_with(tmp_path, [spear(verb="juggle")]))
    assert any("juggle" in problem.message for problem in report.errors)


def test_an_unknown_output_item_is_an_error(tmp_path: Path) -> None:
    report = validate_paths(pack_with(tmp_path, [spear(output=[{"item": "halberd"}])]))
    assert any("halberd" in problem.message for problem in report.errors)


def test_an_unknown_input_item_is_an_error(tmp_path: Path) -> None:
    report = validate_paths(pack_with(tmp_path, [spear(targets=[{"item": "rope"}])]))
    assert any("rope" in problem.message for problem in report.errors)


def test_learning_an_unknown_recipe_is_an_error(tmp_path: Path) -> None:
    pack = pack_with(tmp_path, [spear(effects=[{"learnRecipe": "hexing"}])])
    report = validate_paths(pack)
    assert any("hexing" in problem.message for problem in report.errors)


def test_a_part_needs_exactly_one_of_item_and_tag(tmp_path: Path) -> None:
    for part in ({"qty": 2}, {"item": "stick", "tag": "straight-stick"}):
        with pytest.raises(Exception, match="exactly one of `item`, `tag` and `anyOf`"):
            load_library(pack_with(tmp_path / str(len(part)), [spear(targets=[part])]))


def test_a_recipe_needs_a_part_and_an_output(tmp_path: Path) -> None:
    bads: list[dict[str, Any]] = [{"targets": []}, {"output": []}]
    for bad in bads:
        with pytest.raises(Exception, match="at least (1|one)"):
            load_library(pack_with(tmp_path / next(iter(bad)), [spear(**bad)]))


def test_the_shipped_example_pack_content_validates_against_the_schema() -> None:
    validator = Draft202012Validator(content_schema())
    path = REPO_ROOT / "tests" / "golden_craft" / "spear-test" / "crafting.yml"
    document = yaml.safe_load(path.read_text())
    assert not list(validator.iter_errors(document))
    core = yaml.safe_load((REPO_ROOT / "packs" / "mace.core" / "verbs.yml").read_text())
    assert not list(validator.iter_errors(core))
    assert [verb["id"] for verb in core["verbs"]] == [
        "combine",
        "strike",
        "heat",
        "cut",
    ]
