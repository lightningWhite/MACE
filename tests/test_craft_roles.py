"""Use these on those: roles, alternatives, and what lights up on the bench.

docs/15-crafting.md § Recipes, § Matching, § Which things go together;
ADR-0022.
"""

from pathlib import Path
from typing import Any

from craft_support import ITEMS, act, held, item, kinds, library, payload
from mace.engine.actions import Craft
from mace.engine.state import GameState
from mace.engine.step import begin
from mace.session.highlight import lit_for_targets, lit_for_using
from mace.session.view import view as project_view
from test_craft_world import FIXTURES, home

HUSK = item("husk", "husk", value=0)
SHAVINGS = item("shavings", "tinder", value=0)
DRY_FIBRE = item("dry-fibre", "dry-fibre", value=0)
AXE = item("axe", "chopper", value=4)

#: The knife and the flint work the husk; the axe works the branch. A branch
#: is not worth lighting up when the knife is picked.
RECIPES: list[dict[str, Any]] = [
    {
        "id": "shave",
        "name": "Shavings",
        "using": [{"item": "knife"}, {"item": "flint"}],
        "targets": [{"item": "husk"}],
        "output": [{"item": "shavings"}],
    },
    {
        "id": "chop",
        "name": "Chop",
        "using": [{"item": "axe"}],
        "targets": [{"item": "branch"}],
        "output": [{"item": "frame"}],
    },
    {
        "id": "kindle",
        "name": "Kindle",
        "using": [{"tag": "striker"}],
        "targets": [
            {"anyOf": [{"tag": "tinder"}, {"tag": "dry-fibre"}], "label": "tinder"}
        ],
        "output": [{"item": "ember"}],
    },
]


def bench(
    root: Path,
    recipes: list[dict[str, Any]] | None = None,
    *,
    carrying: dict[str, int],
    crafting: Any = True,
) -> tuple[Any, GameState]:
    lib = library(
        root,
        carrying=carrying,
        crafting=crafting,
        recipes=RECIPES if recipes is None else recipes,
        items=[*ITEMS, *FIXTURES, HUSK, SHAVINGS, DRY_FIBRE, AXE],
        extra={
            "locations": [
                home(),
                {"id": "meadow", "name": "Meadow"},
                {"id": "castle", "name": "Castle"},
            ]
        },
    )
    return lib, begin(lib, "tiny").state


def things(lib: Any, state: GameState) -> list[dict[str, Any]]:
    found = project_view(lib, state).workbench
    assert found is not None
    record = found.record()
    return [*record["pack"], *record["around"]]


def names(lit: set[str]) -> set[str]:
    return {one.split(":")[-1] for one in lit}


CARRYING = {"knife": 1, "flint": 1, "husk": 1, "axe": 1, "branch": 2, "striker": 1}


# ── Roles ────────────────────────────────────────────────────────────────────


def test_swapping_the_roles_is_a_different_guess_with_its_own_answer(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying={"axe": 1, "branch": 2})
    wrong = act(state, lib, Craft(using=("branch",), targets=("axe",)))
    assert "craft.made" not in kinds(wrong)
    assert payload(wrong, "craft.failed")["warmth"] == {"kind": "swapped"}
    # Not charged twice, and the right way round is a new guess.
    again = act(state, lib, Craft(using=("branch",), targets=("axe",)))
    assert "craft.refused" in kinds(again)
    right = act(state, lib, Craft(using=("axe",), targets=("branch",)))
    assert payload(right, "craft.made")["recipe"] == "tiny:chop"
    assert held(state) == {"axe": 1, "branch": 1, "frame": 1}


def test_what_is_used_is_kept_and_what_is_worked_on_is_used_up(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    act(state, lib, Craft(using=("knife", "flint"), targets=("husk",)))
    expected = {k: v for k, v in CARRYING.items() if k != "husk"}
    assert held(state) == {**expected, "shavings": 1}


def test_a_tried_guess_keeps_the_roles_apart(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    act(state, lib, Craft(using=("knife",), targets=("husk",)))
    act(state, lib, Craft(using=("husk",), targets=("knife",)))
    act(state, lib, Craft(using=("husk", "knife")))
    act(state, lib, Craft(targets=("knife", "husk")))
    assert state.tried == {
        (("tiny:knife",), ("tiny:husk",)),
        (("tiny:husk",), ("tiny:knife",)),
        (("tiny:husk", "tiny:knife"), ()),
        ((), ("tiny:husk", "tiny:knife")),
    }
    # The order within a role changes nothing.
    assert "craft.refused" in kinds(act(state, lib, Craft(using=("knife", "husk"))))


# ── Alternatives ─────────────────────────────────────────────────────────────


def test_any_of_takes_either_kind_and_both_selected_is_still_a_match(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying={"striker": 1, "moss": 1, "dry_fibre": 1})
    one = act(state, lib, Craft(using=("striker",), targets=("moss",)))
    assert payload(one, "craft.made")["recipe"] == "tiny:kindle"
    assert held(state) == {"striker": 1, "dry-fibre": 1, "ember": 1}

    lib, state = bench(tmp_path / "b", carrying={"striker": 1, "dry_fibre": 1})
    assert "craft.made" in kinds(
        act(state, lib, Craft(using=("striker",), targets=("dry-fibre",)))
    )

    # Tinder and dry fibre are two valid answers for one part: selecting both
    # is not a stray thing, and only one is used.
    lib, state = bench(
        tmp_path / "c", carrying={"striker": 1, "moss": 1, "dry_fibre": 1}
    )
    both = act(state, lib, Craft(using=("striker",), targets=("moss", "dry-fibre")))
    assert "craft.made" in kinds(both)
    assert sum(held(state).get(k, 0) for k in ("moss", "dry-fibre")) == 1


def test_a_stray_thing_beside_the_alternatives_is_no_match(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"striker": 1, "moss": 1, "rock": 1})
    result = act(state, lib, Craft(using=("striker",), targets=("moss", "rock")))
    assert "craft.made" not in kinds(result)
    assert payload(result, "craft.failed")["warmth"] == {"kind": "extra"}
    assert held(state) == {"striker": 1, "moss": 1, "rock": 1}


# ── What lights up ───────────────────────────────────────────────────────────


def test_every_thing_carries_opaque_groups_for_each_role(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    by_item = {one["item"].split(":")[-1]: one for one in things(lib, state)}
    # The knife is only used, the husk only worked on; the groups are numbers.
    assert by_item["knife"]["asUsing"] and not by_item["knife"]["asTarget"]
    assert by_item["husk"]["asTarget"] and not by_item["husk"]["asUsing"]
    assert all(isinstance(n, int) for one in by_item.values() for n in one["asUsing"])
    # Nothing names a recipe.
    assert "shave" not in str(by_item) and "Shavings" not in str(by_item)


def test_the_owners_scenario_knife_lights_the_flint_and_the_husk(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    bench_things = things(lib, state)
    lit = names(lit_for_using(bench_things, ["tiny:knife"]))
    # The flint is used with the knife; the husk is what they are used on.
    assert lit == {"flint", "husk"}

    # Then both are picked to use: what is left to work on is the husk alone,
    # not the branches the axe is for.
    on_step = names(lit_for_targets(bench_things, ["tiny:knife", "tiny:flint"], []))
    assert on_step == {"husk"}
    # Picking the husk lights nothing more to work on: it is the only part.
    assert (
        names(
            lit_for_targets(bench_things, ["tiny:knife", "tiny:flint"], ["tiny:husk"])
        )
        == set()
    )


def test_nothing_picked_lights_nothing_in_either_role(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    bench_things = things(lib, state)
    assert lit_for_using(bench_things, []) == set()
    assert lit_for_targets(bench_things, [], []) == set()


def test_the_web_clients_shared_scenario_is_what_this_engine_and_rule_say(
    tmp_path: Path,
) -> None:
    """`web/src/test/highlight.json` is read by `crafting.test.ts` too."""
    import json

    from mace.session.highlight import (
        lit_for_targets,
        lit_for_using,
        only_targets_left,
    )

    path = Path(__file__).resolve().parent.parent / "web/src/test/highlight.json"
    shared = json.loads(path.read_text())
    lib, state = bench(tmp_path, carrying=CARRYING)
    # The bench the web test draws is the bench the engine really projects.
    assert shared["bench"] == things(lib, state)
    for case in shared["cases"]:
        if case["step"] == "using":
            lit = lit_for_using(shared["bench"], case["using"], case.get("targets", []))
        else:
            lit = lit_for_targets(shared["bench"], case["using"], case["targets"])
        assert sorted(lit) == case["lit"], case
    for case in shared["onlyTargetsLeft"]:
        assert (
            only_targets_left(shared["bench"], case["using"], case["targets"])
            is case["expect"]
        ), case


def test_a_thing_picked_to_use_is_never_lit_and_roles_are_not_mixed_up(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    bench_things = things(lib, state)
    lit = names(lit_for_using(bench_things, ["tiny:axe"]))
    assert lit == {"branch"}
    assert "axe" not in names(lit_for_using(bench_things, ["tiny:axe", "tiny:flint"]))
    # Picking things from different recipes shares no group: nothing lights.
    assert lit_for_using(bench_things, ["tiny:axe", "tiny:knife"]) == set()


def test_strict_help_sends_no_groups_so_nothing_ever_lights(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING, crafting={"help": "strict"})
    bench_things = things(lib, state)
    assert all("asUsing" not in one and "asTarget" not in one for one in bench_things)
    assert lit_for_using(bench_things, ["tiny:knife"]) == set()
    assert lit_for_targets(bench_things, ["tiny:knife"], []) == set()


def test_the_helper_works_on_plain_records() -> None:
    bench_things: list[dict[str, Any]] = [
        {"item": "a", "asUsing": [0], "asTarget": []},
        {"item": "b", "asUsing": [0], "asTarget": []},
        {"item": "c", "asUsing": [], "asTarget": [0, 1]},
        {"item": "d", "asUsing": [], "asTarget": [1]},
        {"item": "e"},
    ]
    assert lit_for_using(bench_things, ["a"]) == {"b", "c"}
    assert lit_for_targets(bench_things, ["a", "b"], []) == {"c"}
    assert lit_for_targets(bench_things, [], ["c"]) == {"d"}


# ── The models ───────────────────────────────────────────────────────────────


def test_a_part_is_exactly_one_of_item_tag_and_any_of() -> None:
    import pytest

    from mace.model import RecipePart

    assert RecipePart.model_validate({"anyOf": ["tinder", "dry-fibre"]}).any_of[
        1
    ].tag == ("dry-fibre")
    assert RecipePart.model_validate({"anyOf": [{"item": "moss"}, "tinder"]})
    bads: list[dict[str, Any]] = [
        {},
        {"tag": "a", "item": "b"},
        {"tag": "a", "anyOf": ["b"]},
        {"anyOf": []},
        {"anyOf": [{"tag": "a", "item": "b"}]},
    ]
    for bad in bads:
        with pytest.raises(ValueError):
            RecipePart.model_validate(bad)


def test_a_recipe_needs_a_part() -> None:
    import pytest

    from mace.model import Recipe

    with pytest.raises(ValueError):
        Recipe.model_validate({"id": "a", "name": "A", "output": [{"item": "y"}]})


def test_writing_on_for_the_role_says_to_write_targets(tmp_path: Path) -> None:
    """YAML reads `on:` as true; the error must say what to write instead."""
    import pytest

    from conftest import write_pack
    from mace.content import ContentError, load_library

    entities = [{"id": "stick", "kind": "item", "name": "Stick", "tags": ["wood"]}]
    # Real YAML text, so `on:` goes through the parser as authors write it.
    recipe = (
        "recipes:\n  - id: a\n    name: A\n    using:\n      - {tag: wood}\n"
        "    on:\n      - {tag: wood}\n    output: [{item: stick}]\n"
    )
    fallback = (
        "craftFallbacks:\n  - id: f\n    using: {ifAny: wood}\n"
        "    on: {ifAny: wood}\n"
    )
    lost = (
        "craftFallbacks:\n  - id: f\n    using: {ifAny: wood}\n" "    lose: {on: all}\n"
    )
    for number, text in enumerate((recipe, fallback, lost)):
        root = tmp_path / str(number)
        write_pack(root, "p", kind="library", files={"w.yml": {"entities": entities}})
        (root / "p" / "x.yml").write_text(text)
        with pytest.raises(ContentError, match="write `targets:`, not `on:`"):
            load_library(root / "p")


def test_the_schema_knows_any_of_and_the_roles() -> None:
    from jsonschema import Draft202012Validator

    from mace.model.jsonschema import content_schema

    validator = Draft202012Validator(content_schema())
    recipe = {
        "id": "a",
        "name": "A",
        "using": [{"tag": "striker"}],
        "targets": [
            {"anyOf": ["tinder", {"item": "moss"}], "qty": 2, "label": "tinder"}
        ],
        "output": [{"item": "ember"}],
    }
    assert not list(validator.iter_errors({"recipes": [recipe]}))
    old = {k: v for k, v in recipe.items() if k not in ("using", "targets")}
    assert list(validator.iter_errors({"recipes": [{**old, "inputs": [{"tag": "x"}]}]}))


def test_a_target_picked_first_lights_its_tools_in_the_use_role(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, carrying=CARRYING)
    bench_things = things(lib, state)
    # The husk is worked on with the knife or the flint.
    assert names(lit_for_using(bench_things, [], ["tiny:husk"])) == {"flint", "knife"}
    # Both roles picked: what goes with both, and neither pick itself.
    assert names(lit_for_using(bench_things, ["tiny:knife"], ["tiny:husk"])) == {
        "flint"
    }
    # Nothing in either role lights nothing.
    assert lit_for_using(bench_things, [], []) == set()


def test_only_targets_left_on_plain_records() -> None:
    from mace.session.highlight import only_targets_left

    bench_things: list[dict[str, Any]] = [
        {"item": "a", "asUsing": [0], "asTarget": []},
        {"item": "b", "asUsing": [0], "asTarget": []},
        {"item": "c", "asUsing": [], "asTarget": [0]},
        {"item": "e"},
    ]
    # b is still a partner for a; with both picked only c is left.
    assert only_targets_left(bench_things, ["a"], []) is False
    assert only_targets_left(bench_things, ["a", "b"], []) is True
    # Duplicates in `using` change nothing.
    assert only_targets_left(bench_things, ["a", "b", "a"], []) is True
    # Unknown ids share nothing, so there is nothing to switch to.
    assert only_targets_left(bench_things, ["nope"], []) is False
    assert only_targets_left(bench_things, ["a", "nope"], []) is False
    # A target already picked, or nothing picked at all.
    assert only_targets_left(bench_things, ["a", "b"], ["c"]) is False
    assert only_targets_left(bench_things, [], []) is False
    assert only_targets_left(bench_things, ["e"], []) is False
