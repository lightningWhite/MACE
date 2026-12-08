"""Failure, hints and fallbacks: the answer order, near misses, verb fallbacks,
Think at every help level, and the recipe book that open help keeps.

docs/15-crafting.md § Trying something, § Near misses and waste, § Fallbacks,
§ How much the game helps.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from craft_support import ITEMS, VERBS, act, held, item, kinds, library, payload
from mace.content import ContentError, validate_paths
from mace.engine.actions import (
    ChangeCraftingHelp,
    Craft,
    Make,
    Think,
    Wait,
    decode,
)
from mace.engine.state import GameState
from mace.engine.step import begin
from mace.model import Fallback, Recipe, Verb
from mace.model.jsonschema import content_schema
from mace.session import Session, load, write
from mace.session.view import view as project_view
from test_craft_world import FIXTURES, home

HEAT = {"nearby": {"tag": "heat"}}
COLD = {"not": HEAT}


def knot(**overrides: Any) -> dict[str, Any]:
    """A recipe that needs something to bind with and something to bind."""
    return {
        "id": "knot",
        "name": "Knot",
        "verb": "lash",
        "inputs": [
            {"tag": "cordage", "label": "something to bind with"},
            {"tag": "tinder", "label": "dry tinder"},
        ],
        "output": [{"item": "frame"}],
        "minutes": 20,
        **overrides,
    }


def bench(
    root: Path,
    recipes: list[dict[str, Any]] | None = None,
    *,
    carrying: dict[str, int] | None = None,
    verbs: list[dict[str, Any]] | None = None,
    crafting: Any = True,
    fire: bool = False,
    items: list[dict[str, Any]] | None = None,
) -> tuple[Any, GameState]:
    """A small game with a Workbench, and a fire if asked.

    Parameters
    ----------
    root : Path
        Where to write it.
    recipes : list or None
        The recipes; just `knot` by default.
    carrying : dict or None
        What the hero starts with.
    verbs : list or None
        The verbs; the shared ones by default.
    crafting : object
        `game.rules.crafting`.
    fire : bool
        Whether a campfire stands at the start.
    items : list or None
        Extra definitions.

    Returns
    -------
    tuple
        The library and the opening state.
    """
    lib = library(
        root,
        carrying=carrying,
        crafting=crafting,
        recipes=[knot()] if recipes is None else recipes,
        verbs=verbs,
        items=[*ITEMS, *FIXTURES, *(items or [])],
        extra={
            "locations": [
                home(*(("campfire",) if fire else ())),
                {"id": "meadow", "name": "Meadow"},
                {"id": "castle", "name": "Castle"},
            ]
        },
    )
    return lib, begin(lib, "tiny").state


def says(result: Any) -> list[str]:
    """Everything narrated by a step."""
    return [
        str(e.payload().get("text") or "") for e in result.events if e.kind == "narrate"
    ]


def refusal(result: Any) -> str:
    """Why a step was refused."""
    return str(payload(result, "craft.refused")["reason"])


def spent(state: GameState) -> tuple[int, int]:
    """The clock: ticks, and the minutes waiting in the remainder."""
    return state.tick, state.craft_minutes


# ── The answer order ─────────────────────────────────────────────────────────


def test_a_verb_whose_needs_are_unmet_is_refused_for_free(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"flint": 1})
    result = act(state, lib, Craft(("flint",), "whittle"))
    assert refusal(result) == "You'd need a knife for that."
    assert spent(state) == (0, 0)
    assert state.tried == set()


def test_the_same_wrong_guess_is_never_charged_twice(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"rock": 2})
    first = act(state, lib, Craft(("rock",), "strike"))
    assert "craft.failed" in kinds(first)
    assert spent(state) == (0, 10)

    again = act(state, lib, Craft(("rock",), "strike"))
    assert refusal(again) == "You've tried that already."
    assert kinds(again).count("craft.failed") == 0
    assert spent(state) == (0, 10)
    assert held(state) == {"rock": 2}


def test_a_tried_guess_is_the_selection_and_the_verb(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"rock": 1, "flint": 1})
    act(state, lib, Craft(("rock", "flint"), "strike"))
    # The order it was picked in changes nothing; a different verb is a new guess.
    assert "craft.refused" in kinds(act(state, lib, Craft(("flint", "rock"), "strike")))
    assert "craft.failed" in kinds(act(state, lib, Craft(("rock", "flint"), "lash")))
    assert "craft.failed" in kinds(act(state, lib, Craft(("rock",), "strike")))
    assert len(state.tried) == 3


def test_a_recipe_that_matches_works(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"vine": 1, "moss": 1})
    result = act(state, lib, Craft(("vine", "moss"), "lash"))
    assert "craft.made" in kinds(result)
    assert held(state) == {"frame": 1}
    assert state.tried == set()


def test_nothing_matching_says_the_verbs_line_and_costs_its_minutes(
    tmp_path: Path,
) -> None:
    verbs = [{"id": "lash", "name": "Lash", "say": "It falls apart.", "minutes": 25}]
    lib, state = bench(tmp_path, carrying={"rock": 1}, verbs=verbs)
    result = act(state, lib, Craft(("rock",), "lash"))
    assert says(result) == ["It falls apart."]
    assert spent(state) == (0, 25)
    assert held(state) == {"rock": 1}
    assert state.tried == {((("tiny:rock",)), "tiny:lash")}


def test_the_too_few_refusal_costs_nothing_and_is_not_tried(tmp_path: Path) -> None:
    recipe = knot(inputs=[{"tag": "kindling", "qty": 3}, {"tag": "tinder"}])
    lib, state = bench(
        tmp_path, [recipe], carrying={"twig": 1, "moss": 1}, items=[item("x")]
    )
    result = act(state, lib, Craft(("twig", "moss"), "lash"))
    assert "more Twig" in refusal(result)
    assert spent(state) == (0, 0)
    assert state.tried == set()


# ── A recipe that matches, and the moment or the dice are against it ─────────


def cold_knot(**overrides: Any) -> dict[str, Any]:
    return knot(
        when=[HEAT],
        cannot="You need a fire to work by.",
        fails_when=None,
        **overrides,
    )


def with_failures(*failures: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    base = knot(when=[HEAT], **overrides)
    base["failsWhen"] = list(failures)
    return base


def test_the_wrong_moment_fails_with_the_authors_loss_and_line(tmp_path: Path) -> None:
    recipe = with_failures(
        {"when": [COLD], "lose": ["tinder"], "say": "The tinder goes limp."}
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 2})
    result = act(state, lib, Craft(("vine", "moss"), "lash"))
    assert says(result) == ["The tinder goes limp."]
    failed = payload(result, "craft.failed")
    assert failed["recipe"] == "tiny:knot"
    assert failed["lost"] == [{"item": "tiny:moss", "qty": 1}]
    assert held(state) == {"vine": 1, "moss": 1}
    # The verb's minutes, not the recipe's.
    assert spent(state) == (0, 10)
    assert state.known_recipes == []
    assert state.tried == set()
    assert state.stopped == {"tiny:knot"}


def test_a_failure_that_is_not_tried_may_work_when_the_moment_changes(
    tmp_path: Path,
) -> None:
    recipe = with_failures({"when": [COLD], "say": "No."})
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    assert "craft.failed" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))
    assert "craft.failed" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))
    lib, state = bench(
        tmp_path / "b", [recipe], carrying={"vine": 1, "moss": 1}, fire=True
    )
    assert "craft.made" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))


def test_the_first_failure_whose_when_holds_decides(tmp_path: Path) -> None:
    recipe = with_failures(
        {"when": [{"nearby": {"tag": "roof"}}], "say": "Not this one."},
        {"when": [COLD], "say": "This one."},
        {"when": [COLD], "say": "Not that one either."},
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    assert says(act(state, lib, Craft(("vine", "moss"), "lash"))) == ["This one."]


def test_a_failure_nobody_wrote_loses_nothing_and_says_the_verbs_line(
    tmp_path: Path,
) -> None:
    verbs = [{"id": "lash", "name": "Lash", "say": "It falls apart."}]
    lib, state = bench(
        tmp_path,
        [knot(when=[HEAT])],
        carrying={"vine": 1, "moss": 1},
        verbs=verbs,
    )
    result = act(state, lib, Craft(("vine", "moss"), "lash"))
    assert says(result) == ["It falls apart."]
    assert held(state) == {"vine": 1, "moss": 1}
    assert payload(result, "craft.failed")["lost"] == []


def test_losing_a_tag_part_loses_what_the_recipe_asks_as_far_as_held(
    tmp_path: Path,
) -> None:
    # A near miss ignores quantities, so it can name a part the player has
    # fewer of than the recipe asks.
    recipe = knot(
        inputs=[{"tag": "kindling", "qty": 3}, {"tag": "tinder"}],
        nearMisses=[near(missing=["tinder"], lose=["kindling"], say="It scatters.")],
    )
    lib, state = bench(tmp_path, [recipe], carrying={"branch": 2})
    result = act(state, lib, Craft(("branch",), "lash"))
    assert payload(result, "craft.failed")["lost"] == [
        {"item": "tiny:branch", "qty": 2}
    ]
    assert held(state) == {}
    lib, state = bench(tmp_path / "b", [recipe], carrying={"branch": 5})
    act(state, lib, Craft(("branch",), "lash"))
    assert held(state) == {"branch": 2}


def test_a_lost_tool_can_be_named_by_its_item(tmp_path: Path) -> None:
    recipe = with_failures(
        {"when": [COLD], "lose": ["striker"], "say": "The striker snaps."},
        tools=[{"item": "striker"}],
    )
    lib, state = bench(
        tmp_path, [recipe], carrying={"vine": 1, "moss": 1, "striker": 1}
    )
    act(state, lib, Craft(("vine", "moss", "striker"), "lash"))
    assert held(state) == {"vine": 1, "moss": 1}


def test_a_failure_applies_its_effects(tmp_path: Path) -> None:
    recipe = with_failures(
        {
            "when": [COLD],
            "say": "You burn your hand.",
            "effects": [
                {"adjustStat": {"actor": "player", "stat": "hitpoints", "delta": -3}}
            ],
        }
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    before = state.protagonist.pools["hitpoints"]
    act(state, lib, Craft(("vine", "moss"), "lash"))
    assert state.protagonist.pools["hitpoints"] == before - 3


# ── chance ───────────────────────────────────────────────────────────────────


def position(state: GameState) -> int:
    return state.rng.stream("craft").position


def test_a_recipe_without_chance_rolls_nothing(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, carrying={"vine": 2, "moss": 2, "rock": 1})
    act(state, lib, Craft(("vine", "moss"), "lash"))
    act(state, lib, Craft(("rock",), "lash"))
    assert position(state) == 0
    assert "craft" not in state.rng.names or position(state) == 0


def test_chance_is_rolled_on_the_craft_stream(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot(chance=0.5)], carrying={"vine": 4, "moss": 4})
    for tries in (1, 2, 3):
        act(state, lib, Craft(("vine", "moss"), "lash"))
        assert position(state) == tries


def test_chance_zero_and_one_are_certain(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot(chance=1.0)], carrying={"vine": 1, "moss": 1})
    assert "craft.made" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))
    lib, state = bench(
        tmp_path / "b", [knot(chance=0.0)], carrying={"vine": 1, "moss": 1}
    )
    assert "craft.failed" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))


def test_a_lost_roll_uses_the_failure_with_no_when(tmp_path: Path) -> None:
    recipe = knot(
        chance=0.0,
        failsWhen=[
            {"when": [COLD], "say": "Wrong moment."},
            {"lose": ["tinder"], "say": "It just won't take."},
        ],
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    result = act(state, lib, Craft(("vine", "moss"), "lash"))
    assert says(result) == ["It just won't take."]
    assert held(state) == {"vine": 1}
    # A bad roll is not the moment's fault, so the card has nothing to say.
    assert state.stopped == set()
    assert state.known_recipes == []
    assert state.tried == set()


def test_a_lost_roll_with_no_failure_written_says_the_verbs_line(
    tmp_path: Path,
) -> None:
    recipe = knot(chance=0.0, failsWhen=[{"when": [COLD], "say": "Not me."}])
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    result = act(state, lib, Craft(("vine", "moss"), "lash"))
    assert says(result) == ["Nothing comes of it."]
    assert held(state) == {"vine": 1, "moss": 1}


def test_a_roll_is_only_made_when_the_moment_is_right(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot(chance=0.5, when=[HEAT])], carrying={"vine": 1, "moss": 1}
    )
    act(state, lib, Craft(("vine", "moss"), "lash"))
    assert position(state) == 0


def outcomes(root: Path, seed: str, tries: int = 24) -> list[bool]:
    lib = library(
        root,
        carrying={"vine": tries, "moss": tries},
        recipes=[knot(chance=0.5)],
    )
    state = begin(lib, "tiny", seed).state
    made = []
    for _ in range(tries):
        result = act(state, lib, Craft(("vine", "moss"), "lash"))
        made.append("craft.made" in kinds(result))
    return made


def test_a_chance_replays_exactly_and_really_is_one(tmp_path: Path) -> None:
    one = outcomes(tmp_path / "a", "dice")
    assert one == outcomes(tmp_path / "b", "dice")
    assert True in one and False in one


# ── Near misses ──────────────────────────────────────────────────────────────


def near(**fields: Any) -> dict[str, Any]:
    return {"say": "A near miss.", **fields}


def test_a_near_miss_with_something_missing(tmp_path: Path) -> None:
    recipe = knot(
        nearMisses=[near(missing=["tinder"], say="It needs something finer.")]
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1})
    result = act(state, lib, Craft(("vine",), "lash"))
    assert says(result) == ["It needs something finer."]
    assert held(state) == {"vine": 1}
    assert spent(state) == (0, 10)
    assert len(state.tried) == 1
    assert state.known_recipes == []


def test_a_near_miss_loses_what_it_names_and_is_not_charged_twice(
    tmp_path: Path,
) -> None:
    recipe = knot(
        nearMisses=[near(missing=["tinder"], lose=["cordage"], say="The vine frays.")]
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 3})
    first = act(state, lib, Craft(("vine",), "lash"))
    assert payload(first, "craft.failed")["lost"] == [{"item": "tiny:vine", "qty": 1}]
    assert held(state) == {"vine": 2}
    again = act(state, lib, Craft(("vine",), "lash"))
    assert refusal(again) == "You've tried that already."
    assert held(state) == {"vine": 2}


def test_a_near_miss_with_an_extra_thing(tmp_path: Path) -> None:
    recipe = knot(
        nearMisses=[
            near(extra=[{"tag": "blade"}], lose=["tinder"], say="The knife shreds it.")
        ]
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1, "knife": 1})
    result = act(state, lib, Craft(("vine", "moss", "knife"), "lash"))
    assert says(result) == ["The knife shreds it."]
    assert held(state) == {"vine": 1, "knife": 1}


def test_an_extra_can_be_lost_too(tmp_path: Path) -> None:
    recipe = knot(nearMisses=[near(extra=[{"item": "knife"}], lose=["knife"])])
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1, "knife": 1})
    act(state, lib, Craft(("vine", "moss", "knife"), "lash"))
    assert held(state) == {"vine": 1, "moss": 1}


def test_a_near_miss_with_the_wrong_verb(tmp_path: Path) -> None:
    recipe = knot(nearMisses=[near(verb="strike", say="Fire is not what you want.")])
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    result = act(state, lib, Craft(("vine", "moss"), "strike"))
    assert says(result) == ["Fire is not what you want."]
    # The right parts with the right verb still make it.
    assert "craft.made" in kinds(act(state, lib, Craft(("vine", "moss"), "lash")))


def test_a_near_miss_is_matched_exactly(tmp_path: Path) -> None:
    recipe = knot(nearMisses=[near(missing=["tinder"])])
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1, "rock": 1})
    result = act(state, lib, Craft(("vine", "rock"), "lash"))
    assert says(result) == ["Nothing comes of it."]


def test_the_first_near_miss_written_wins(tmp_path: Path) -> None:
    recipe = knot(
        nearMisses=[
            near(missing=["tinder"], say="First."),
            near(missing=["tinder"], say="Second."),
        ]
    )
    other = knot(id="other", nearMisses=[near(missing=["tinder"], say="Other recipe.")])
    lib, state = bench(tmp_path, [recipe, other], carrying={"vine": 1})
    assert says(act(state, lib, Craft(("vine",), "lash"))) == ["First."]


def test_a_near_miss_only_answers_an_attempt_that_matches_no_recipe(
    tmp_path: Path,
) -> None:
    recipe = knot(nearMisses=[near(missing=["tinder"], say="Close.")])
    twin = knot(id="vine-only", inputs=[{"tag": "cordage"}], output=[{"item": "spear"}])
    lib, state = bench(tmp_path, [recipe, twin], carrying={"vine": 1})
    result = act(state, lib, Craft(("vine",), "lash"))
    assert "craft.made" in kinds(result)
    assert "Close." not in says(result)


def test_a_near_miss_by_item_name_matches_the_item_part(tmp_path: Path) -> None:
    recipe = knot(
        inputs=[{"item": "vine"}, {"tag": "tinder"}],
        nearMisses=[near(missing=["vine"], say="No vine.")],
    )
    lib, state = bench(tmp_path, [recipe], carrying={"moss": 1})
    assert says(act(state, lib, Craft(("moss",), "lash"))) == ["No vine."]


# ── Fallbacks ────────────────────────────────────────────────────────────────

MESS = item("mess", "junk", name="Charred Mess")


def verbs_with(*fallbacks: dict[str, Any], **fields: Any) -> list[dict[str, Any]]:
    return [
        {"id": "lash", "name": "Lash", **fields, "fallbacks": list(fallbacks)},
        *VERBS[1:],
    ]


def test_ifall_with_lose_all_uses_up_one_of_each_and_makes_the_output(
    tmp_path: Path,
) -> None:
    verbs = verbs_with(
        {
            "ifAll": {"tag": "tinder"},
            "output": [{"item": "mess"}],
            "lose": "all",
            "say": "It chars.",
        }
    )
    lib, state = bench(tmp_path, [], carrying={"moss": 3}, verbs=verbs, items=[MESS])
    result = act(state, lib, Craft(("moss",), "lash"))
    assert says(result) == ["It chars."]
    assert held(state) == {"moss": 2, "mess": 1}
    failed = payload(result, "craft.failed")
    assert failed["lost"] == [{"item": "tiny:moss", "qty": 1}]
    assert failed["made"] == [{"item": "tiny:mess", "qty": 1}]
    assert state.known_recipes == []
    assert len(state.tried) == 1
    assert "craft.refused" in kinds(act(state, lib, Craft(("moss",), "lash")))


def test_ifall_needs_every_selected_thing_to_fit(tmp_path: Path) -> None:
    verbs = verbs_with({"ifAll": {"tag": "tinder"}, "say": "Matched."})
    lib, state = bench(tmp_path, [], carrying={"moss": 1, "rock": 1}, verbs=verbs)
    assert says(act(state, lib, Craft(("moss", "rock"), "lash"))) == [
        "Nothing comes of it."
    ]
    assert says(act(state, lib, Craft(("moss",), "lash"))) == ["Matched."]


def test_ifany_needs_only_one_to_fit_and_lose_one_takes_the_one_that_did(
    tmp_path: Path,
) -> None:
    verbs = verbs_with(
        {"ifAny": {"tag": "sharp-stone"}, "lose": "one", "say": "A stone cracks."}
    )
    lib, state = bench(tmp_path, [], carrying={"rock": 1, "flint": 2}, verbs=verbs)
    result = act(state, lib, Craft(("rock", "flint"), "lash"))
    assert says(result) == ["A stone cracks."]
    assert held(state) == {"rock": 1, "flint": 1}


def test_lose_none_loses_nothing_and_say_defaults_to_the_verbs(tmp_path: Path) -> None:
    verbs = verbs_with({"ifAny": {"item": "flint"}}, say="It falls apart.")
    lib, state = bench(tmp_path, [], carrying={"flint": 1}, verbs=verbs)
    result = act(state, lib, Craft(("flint",), "lash"))
    assert says(result) == ["It falls apart."]
    assert held(state) == {"flint": 1}


def test_fallbacks_are_tried_in_order_and_after_near_misses(tmp_path: Path) -> None:
    verbs = verbs_with(
        {"ifAny": {"tag": "cordage"}, "say": "First."},
        {"ifAny": {"tag": "cordage"}, "say": "Second."},
    )
    recipe = knot(nearMisses=[near(missing=["tinder"], say="Near.")])
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 2, "rock": 1}, verbs=verbs)
    assert says(act(state, lib, Craft(("vine",), "lash"))) == ["Near."]
    assert says(act(state, lib, Craft(("vine", "rock"), "lash"))) == ["First."]


def test_a_fallback_never_uses_up_a_fixture_around(tmp_path: Path) -> None:
    verbs = [
        {
            "id": "lash",
            "name": "Lash",
            "fallbacks": [{"ifAny": {"tag": "heat"}, "lose": "all"}],
        },
        *VERBS[1:],
    ]
    recipe = knot(inputs=[{"tag": "heat"}, {"tag": "tinder"}])
    lib, state = bench(tmp_path, [recipe], carrying={"moss": 1}, verbs=verbs, fire=True)
    act(state, lib, Craft(("campfire",), "lash"))
    assert [e.definition for e in state.here()] == ["tiny:campfire"]


def test_a_fallback_can_place_a_fixture(tmp_path: Path) -> None:
    verbs = verbs_with(
        {"ifAny": {"tag": "tinder"}, "output": [{"place": "boulder"}], "lose": "one"}
    )
    lib, state = bench(tmp_path, [], carrying={"moss": 1}, verbs=verbs)
    result = act(state, lib, Craft(("moss",), "lash"))
    assert payload(result, "craft.failed")["made"] == [
        {"place": "tiny:boulder", "qty": 1}
    ]
    assert [e.definition for e in state.here()] == ["tiny:boulder"]


def test_a_fallback_applies_its_effects(tmp_path: Path) -> None:
    verbs = verbs_with(
        {
            "ifAny": {"tag": "tinder"},
            "effects": [
                {"adjustStat": {"actor": "player", "stat": "hitpoints", "delta": -2}}
            ],
        }
    )
    lib, state = bench(tmp_path, [], carrying={"moss": 1}, verbs=verbs)
    before = state.protagonist.pools["hitpoints"]
    act(state, lib, Craft(("moss",), "lash"))
    assert state.protagonist.pools["hitpoints"] == before - 2


# ── Make, and the card ───────────────────────────────────────────────────────


def card(state: GameState, lib: Any) -> dict[str, Any]:
    bench_ = project_view(lib, state).workbench
    assert bench_ is not None
    return next(c for c in bench_.record()["knowHow"] if c["recipe"] == "tiny:knot")


def test_make_on_a_known_recipe_whose_when_fails_takes_the_failure_path(
    tmp_path: Path,
) -> None:
    recipe = with_failures(
        {"when": [COLD], "lose": ["tinder"], "say": "Too cold."},
        known=True,
        cannot="Too cold to work.",
    )
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    # Not said until it has stopped the player once.
    before = card(state, lib)
    assert before["reason"] is None and before["ready"]

    result = act(state, lib, Make("knot"))
    assert says(result) == ["Too cold."]
    assert payload(result, "craft.failed")["recipe"] == "tiny:knot"
    assert held(state) == {"vine": 1}
    assert state.stopped == {"tiny:knot"}
    assert state.tried == set()


def test_the_card_says_why_once_stopped_and_stops_when_the_moment_comes(
    tmp_path: Path,
) -> None:
    recipe = with_failures(known=True, cannot="Too cold to work.")
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 2, "moss": 2})
    act(state, lib, Make("knot"))
    stopped = card(state, lib)
    assert stopped["reason"] == "Too cold to work."
    assert not stopped["ready"]


def test_a_card_with_no_cannot_says_a_plain_default(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [with_failures(known=True)], carrying={"vine": 2, "moss": 2}
    )
    act(state, lib, Make("knot"))
    assert card(state, lib)["reason"] == "This isn't the moment for it."


def test_the_card_stops_saying_why_once_the_moment_is_right(tmp_path: Path) -> None:
    recipe = with_failures(known=True, cannot="Too cold.")
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 2, "moss": 2})
    act(state, lib, Make("knot"))
    assert card(state, lib)["reason"] == "Too cold."
    from mace.engine.craft import place
    from mace.engine.step import context_for

    place.place(context_for(lib, state), "tiny:campfire", None)
    assert card(state, lib)["reason"] is None
    assert card(state, lib)["ready"]


def test_a_lost_roll_on_make_does_not_stop_the_card(tmp_path: Path) -> None:
    recipe = knot(known=True, chance=0.0, cannot="Never shown.")
    lib, state = bench(tmp_path, [recipe], carrying={"vine": 1, "moss": 1})
    act(state, lib, Make("knot"))
    assert card(state, lib)["reason"] is None


# ── Think ────────────────────────────────────────────────────────────────────


def hinted(**overrides: Any) -> list[dict[str, Any]]:
    return [
        knot(**overrides),
        knot(
            id="spear-lash",
            name="Spear",
            inputs=[{"tag": "straight-stick"}, {"tag": "sharp-stone"}],
            output=[{"item": "spear"}],
        ),
    ]


def thoughts(result: Any) -> dict[str, Any]:
    return payload(result, "craft.thought")


def test_strict_think_only_counts(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path,
        hinted(),
        carrying={"vine": 1, "moss": 1, "branch": 1, "flint": 1},
        crafting={"help": "strict"},
    )
    for _ in range(4):
        assert thoughts(act(state, lib, Think())) == {"count": 2}


def test_guided_think_counts_then_names_a_part_then_hints(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path,
        hinted(hint="You could bind something with it."),
        carrying={"vine": 1, "moss": 1, "branch": 1, "flint": 1},
        crafting={"help": "guided"},
    )
    assert thoughts(act(state, lib, Think())) == {"count": 2}
    second = thoughts(act(state, lib, Think()))
    assert second == {"count": 2, "part": "tiny:vine", "name": "Vine"}
    third = thoughts(act(state, lib, Think()))
    assert third["hint"] == "You could bind something with it."
    assert third["hintFrom"] == "recipe"
    assert third["part"] == "tiny:vine"
    # Thinking harder says no more.
    assert thoughts(act(state, lib, Think())) == third


def test_a_hint_defaults_to_the_verbs_prompt(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], carrying={"vine": 1, "moss": 1})
    for _ in range(2):
        act(state, lib, Think())
    third = thoughts(act(state, lib, Think()))
    assert (third["hint"], third["hintFrom"]) == ("Bind them together", "verb")


def test_open_think_is_the_same_as_guided(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path,
        [knot()],
        carrying={"vine": 1, "moss": 1},
        crafting={"help": "open"},
    )
    steps = [thoughts(act(state, lib, Think())) for _ in range(3)]
    assert "part" not in steps[0] and "part" in steps[1] and "hint" in steps[2]


def test_a_think_with_nothing_to_find_says_none_and_names_nothing(
    tmp_path: Path,
) -> None:
    lib, state = bench(tmp_path, [knot()], carrying={"rock": 1})
    for _ in range(3):
        assert thoughts(act(state, lib, Think())) == {"count": 0}


def test_the_steps_start_again_when_what_is_at_hand_changes(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], carrying={"vine": 1, "moss": 1})
    act(state, lib, Think())
    assert "part" in thoughts(act(state, lib, Think()))
    state.protagonist.inventory["tiny:rock"] = 1
    assert thoughts(act(state, lib, Think())) == {"count": 1}


def test_the_steps_start_again_when_the_player_makes_something(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, hinted(), carrying={"vine": 2, "moss": 2, "branch": 1, "flint": 1}
    )
    act(state, lib, Think())
    act(state, lib, Think())
    act(state, lib, Craft(("vine", "moss"), "lash"))
    assert thoughts(act(state, lib, Think())) == {"count": 1}


def test_a_fixture_around_changes_what_is_at_hand(tmp_path: Path) -> None:
    recipe = knot(inputs=[{"tag": "heat"}, {"tag": "tinder"}])
    lib, state = bench(tmp_path, [recipe], carrying={"moss": 1}, fire=True)
    assert thoughts(act(state, lib, Think()))["count"] == 1
    second = thoughts(act(state, lib, Think()))
    assert second["name"] in {"Campfire", "Moss"}


def test_the_count_ignores_what_is_known_secret_or_unusable(tmp_path: Path) -> None:
    recipes = [
        knot(id="a", known=True),
        knot(id="b", secret=True),
        knot(id="c", verb="whittle"),
        knot(id="d", when=[HEAT], chance=0.5),
    ]
    lib, state = bench(tmp_path, recipes, carrying={"vine": 1, "moss": 1})
    # `a` is known, `b` is secret, `d` counts although the weather forbids it,
    # and `c` counts: its verb is known, even though it needs a knife.
    assert thoughts(act(state, lib, Think()))["count"] == 2


def test_the_count_leaves_out_a_verb_nobody_has_taught(tmp_path: Path) -> None:
    verbs = [*VERBS, {"id": "smoke", "name": "Smoke", "known": False}]
    recipes = [knot(id="s", verb="smoke")]
    lib, state = bench(tmp_path, recipes, carrying={"vine": 1, "moss": 1}, verbs=verbs)
    assert thoughts(act(state, lib, Think()))["count"] == 0


def test_the_help_points_at_the_first_recipe_in_content_order(tmp_path: Path) -> None:
    recipes = [
        knot(id="first", inputs=[{"tag": "tinder"}, {"tag": "cordage"}]),
        knot(id="second", inputs=[{"tag": "cordage"}]),
    ]
    lib, state = bench(tmp_path, recipes, carrying={"vine": 1, "moss": 1})
    act(state, lib, Think())
    assert thoughts(act(state, lib, Think()))["part"] == "tiny:moss"


def test_think_costs_think_minutes_through_the_remainder(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1}, crafting={"thinkMinutes": 12}
    )
    act(state, lib, Think())
    assert spent(state) == (0, 12)
    act(state, lib, Think())
    act(state, lib, Think())
    assert spent(state) == (1, 6)


def test_think_can_be_free(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1}, crafting={"thinkMinutes": 0}
    )
    act(state, lib, Think())
    assert spent(state) == (0, 0)


def test_think_is_refused_when_crafting_is_off(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], crafting=None)
    result = act(state, lib, Think())
    assert "craft.refused" in kinds(result)
    assert "craft.thought" not in kinds(result)


def test_think_gives_away_nothing_it_was_not_asked_about(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], carrying={"vine": 1, "moss": 1})
    act(state, lib, Think())
    assert state.known_recipes == [] and state.tried == set()


# ── Help level, and open help's recipe book ──────────────────────────────────


def book(state: GameState, lib: Any) -> list[tuple[str, bool]]:
    bench_ = project_view(lib, state).workbench
    assert bench_ is not None
    return [(c["recipe"], c["made"]) for c in bench_.record()["knowHow"]]


def test_help_comes_from_the_game_until_the_player_changes_it(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], crafting={"help": "strict"})
    workbench = project_view(lib, state).workbench
    assert workbench is not None and workbench.help == "strict"

    result = act(state, lib, ChangeCraftingHelp("open"))
    assert payload(result, "settings.crafting-help-changed") == {"level": "open"}
    workbench = project_view(lib, state).workbench
    assert workbench is not None and workbench.help == "open"

    act(state, lib, ChangeCraftingHelp(None))
    workbench = project_view(lib, state).workbench
    assert workbench is not None and workbench.help == "strict"


def test_an_unknown_help_level_is_refused(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()])
    result = act(state, lib, ChangeCraftingHelp("lavish"))
    assert kinds(result) == ["engine.rule-failed"]
    assert (
        "not a crafting help level" in payload(result, "engine.rule-failed")["message"]
    )
    assert state.craft_help is None


def test_the_change_is_recorded_and_decodes(tmp_path: Path) -> None:
    action = ChangeCraftingHelp("open")
    assert action.record() == {"kind": "settings.crafting-help", "level": "open"}
    assert decode(action.record()) == action
    assert decode({"kind": "think"}) == Think()
    assert Think().record() == {"kind": "think"}


def test_the_players_choice_changes_what_think_says(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1, "moss": 1}, crafting={"help": "strict"}
    )
    act(state, lib, Think())
    assert "part" not in thoughts(act(state, lib, Think()))
    act(state, lib, ChangeCraftingHelp("guided"))
    assert "part" in thoughts(act(state, lib, Think()))


def test_open_help_lists_a_recipe_once_everything_for_it_was_held(
    tmp_path: Path,
) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1}, crafting={"help": "open"}
    )
    assert book(state, lib) == []
    state.protagonist.inventory["tiny:moss"] = 1
    act(state, lib, Wait(1))
    assert book(state, lib) == [("tiny:knot", False)]
    # Having held it is enough: it stays listed after the parts are gone.
    del state.protagonist.inventory["tiny:moss"]
    act(state, lib, Wait(1))
    assert book(state, lib) == [("tiny:knot", False)]


def test_guided_and_strict_help_never_list_an_unmade_recipe(tmp_path: Path) -> None:
    for level in ("guided", "strict"):
        lib, state = bench(
            tmp_path / level,
            [knot()],
            carrying={"vine": 1, "moss": 1},
            crafting={"help": level},
        )
        assert "tiny:knot" in state.glimpsed
        assert book(state, lib) == []


def test_switching_to_open_shows_what_was_held_before(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1, "moss": 1}, crafting={"help": "guided"}
    )
    act(state, lib, ChangeCraftingHelp("open"))
    assert book(state, lib) == [("tiny:knot", False)]


def test_a_secret_recipe_is_never_listed(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path,
        [knot(secret=True)],
        carrying={"vine": 1, "moss": 1},
        crafting={"help": "open"},
    )
    assert book(state, lib) == []


def test_make_works_from_an_unmade_card_and_that_is_how_it_is_learned(
    tmp_path: Path,
) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1, "moss": 1}, crafting={"help": "open"}
    )
    result = act(state, lib, Make("knot"))
    assert payload(result, "craft.made")["firstTime"] is True
    assert state.known_recipes == ["tiny:knot"]
    assert book(state, lib) == [("tiny:knot", True)]


def test_make_is_refused_for_an_unmade_recipe_unless_help_is_open(
    tmp_path: Path,
) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1, "moss": 1}, crafting={"help": "guided"}
    )
    assert refusal(act(state, lib, Make("knot"))) == "You don't know how to make that."


def test_an_unmade_card_on_a_verb_nobody_has_taught_is_not_shown(
    tmp_path: Path,
) -> None:
    verbs = [*VERBS, {"id": "smoke", "name": "Smoke", "known": False}]
    lib, state = bench(
        tmp_path,
        [knot(verb="smoke")],
        carrying={"vine": 1, "moss": 1},
        verbs=verbs,
        crafting={"help": "open"},
    )
    assert book(state, lib) == []


# ── Saves ────────────────────────────────────────────────────────────────────


def test_a_save_replays_tries_thoughts_and_the_help_level(tmp_path: Path) -> None:
    recipe = with_failures(
        {"when": [COLD], "lose": ["tinder"], "say": "Too cold."},
        nearMisses=[near(missing=["tinder"], say="Close.")],
    )
    lib = library(
        tmp_path / "pack",
        carrying={"vine": 3, "moss": 3, "rock": 1},
        recipes=[recipe],
        crafting={"help": "strict"},
    )
    session = Session.begin(lib, "tiny", seed="saved")
    for action in (
        Craft(("rock",), "strike"),
        Craft(("rock",), "strike"),
        Craft(("vine",), "lash"),
        Craft(("vine", "moss"), "lash"),
        Think(),
        ChangeCraftingHelp("open"),
        Think(),
        Think(),
    ):
        session.perform(action)
    saved = tmp_path / "save.json"
    write(session, saved)
    assert [one["kind"] for one in json.loads(saved.read_text())["actions"]][-4:] == [
        "think",
        "settings.crafting-help",
        "think",
        "think",
    ]

    again, drift = load(saved, lib)

    assert drift == []
    for name in (
        "tried",
        "stopped",
        "glimpsed",
        "craft_help",
        "think_step",
        "think_at",
    ):
        assert getattr(again.state, name) == getattr(session.state, name), name
    assert again.state.craft_minutes == session.state.craft_minutes
    assert again.state.tick == session.state.tick
    assert again.state.protagonist.inventory == session.state.protagonist.inventory
    assert again.state.craft_help == "open"


# ── The models, the schema and validation ────────────────────────────────────


def test_chance_must_be_between_zero_and_one() -> None:
    base = {
        "id": "a",
        "name": "A",
        "verb": "lash",
        "inputs": [{"tag": "x"}],
        "output": [{"item": "y"}],
    }
    Recipe.model_validate({**base, "chance": 0})
    Recipe.model_validate({**base, "chance": 1})
    for bad in (-0.1, 1.5):
        with pytest.raises(ValueError):
            Recipe.model_validate({**base, "chance": bad})
    validator = Draft202012Validator(content_schema())
    document = {"recipes": [{**base, "chance": 1.5}]}
    assert list(validator.iter_errors(document))
    assert not list(validator.iter_errors({"recipes": [{**base, "chance": 0.5}]}))


def test_a_fallback_has_exactly_one_of_ifall_and_ifany() -> None:
    Fallback.model_validate({"ifAll": {"tag": "food"}})
    Fallback.model_validate({"ifAny": {"item": "stone"}})
    with pytest.raises(ValueError, match="exactly one"):
        Fallback.model_validate({"ifAll": {"tag": "a"}, "ifAny": {"tag": "b"}})
    with pytest.raises(ValueError, match="exactly one"):
        Fallback.model_validate({"say": "Nothing to match."})
    with pytest.raises(ValueError, match="exactly one"):
        Verb.model_validate(
            {
                "id": "x",
                "name": "X",
                "fallbacks": [{"ifAll": {"tag": "a", "item": "b"}}],
            }
        )


def kit(
    root: Path,
    *,
    recipes: list[dict[str, Any]],
    verbs: list[dict[str, Any]] | None = None,
) -> Path:
    from conftest import write_pack

    write_pack(
        root,
        "kit",
        kind="library",
        files={
            "w.yml": {
                "entities": [
                    {
                        "id": "stick",
                        "kind": "item",
                        "name": "Stick",
                        "tags": ["straight-stick"],
                    },
                    {"id": "vine", "kind": "item", "name": "Vine", "tags": ["cordage"]},
                    {"id": "spear", "kind": "item", "name": "Spear"},
                    {"id": "fire", "kind": "fixture", "name": "Fire", "tags": ["heat"]},
                    {"id": "knife", "kind": "item", "name": "Knife", "tags": ["blade"]},
                ],
                "verbs": verbs or [{"id": "lash", "name": "Lash"}],
                "recipes": recipes,
            }
        },
    )
    return root / "kit"


def lash(**overrides: Any) -> dict[str, Any]:
    return {
        "id": "spear",
        "name": "Spear",
        "verb": "lash",
        "inputs": [{"tag": "straight-stick"}, {"item": "vine"}],
        "output": [{"item": "spear"}],
        **overrides,
    }


def problems(root: Path, recipe: dict[str, Any]) -> list[str]:
    report = validate_paths(kit(root, recipes=[recipe]))
    return [p.message for p in [*report.errors, *report.warnings]]


def test_a_clean_trying_recipe_validates(tmp_path: Path) -> None:
    recipe = lash(
        when=[{"nearby": {"tag": "heat"}}],
        chance=0.5,
        failsWhen=[
            {
                "when": [{"not": {"nearby": {"tag": "heat"}}}],
                "lose": ["vine"],
                "say": "x",
            },
            {"lose": ["straight-stick"], "say": "y"},
        ],
        nearMisses=[
            {"missing": ["vine"], "say": "a"},
            {
                "extra": [{"tag": "blade"}],
                "lose": ["blade", "straight-stick"],
                "say": "b",
            },
        ],
    )
    assert problems(tmp_path, recipe) == []


def test_a_near_miss_cannot_miss_something_the_recipe_does_not_use(
    tmp_path: Path,
) -> None:
    messages = problems(tmp_path, lash(nearMisses=[{"missing": ["flint"], "say": "x"}]))
    assert any("`missing` names `flint`" in m for m in messages)


def test_a_near_miss_cannot_lose_something_it_does_not_have(tmp_path: Path) -> None:
    messages = problems(
        tmp_path,
        lash(nearMisses=[{"missing": ["vine"], "lose": ["flint"], "say": "x"}]),
    )
    assert any("`lose` names `flint`" in m for m in messages)


def test_a_near_miss_cannot_lose_what_it_says_is_missing(tmp_path: Path) -> None:
    messages = problems(
        tmp_path, lash(nearMisses=[{"missing": ["vine"], "lose": ["vine"], "say": "x"}])
    )
    assert any("also lists as `missing`" in m for m in messages)


def test_a_failure_cannot_lose_something_the_recipe_does_not_use(
    tmp_path: Path,
) -> None:
    recipe = lash(chance=0.5, failsWhen=[{"lose": ["knife"], "say": "x"}])
    assert any("`lose` names `knife`" in m for m in problems(tmp_path, recipe))


def test_a_failure_that_can_never_apply_is_a_warning(tmp_path: Path) -> None:
    moment = lash(failsWhen=[{"when": [{"nearby": {"tag": "x"}}], "say": "x"}])
    assert any("never applies" in m for m in problems(tmp_path / "a", moment))
    luck = lash(failsWhen=[{"say": "x"}])
    assert any("never applies" in m for m in problems(tmp_path / "b", luck))


def test_loading_a_pack_with_a_bad_fallback_is_a_content_error(tmp_path: Path) -> None:
    verbs = [{"id": "lash", "name": "Lash", "fallbacks": [{"say": "x"}]}]
    with pytest.raises(ContentError):
        from mace.content import load_library

        load_library(kit(tmp_path, recipes=[lash()], verbs=verbs))


def test_the_schema_accepts_the_bare_name_shorthands() -> None:
    validator = Draft202012Validator(content_schema())
    recipe = {
        "id": "a",
        "name": "A",
        "verb": "lash",
        "inputs": [{"tag": "x"}],
        "output": [{"item": "y"}],
        "nearMisses": [{"extra": ["green-wood", {"item": "knife"}], "say": "s"}],
    }
    verb = {
        "id": "v",
        "name": "V",
        "fallbacks": [
            {"ifAll": "food", "output": ["mess", {"place": "p"}]},
            {"ifAny": {"item": "stone"}},
        ],
    }
    assert not list(validator.iter_errors({"recipes": [recipe], "verbs": [verb]}))
    assert list(
        validator.iter_errors(
            {"verbs": [{"id": "v", "name": "V", "fallbacks": [{"ifAll": 3}]}]}
        )
    )


# ── Fixtures in tries, and the odd corners ───────────────────────────────────


HEATED = knot(
    id="heated", inputs=[{"tag": "heat"}, {"tag": "tinder"}, {"tag": "cordage"}]
)


def test_a_failure_or_near_miss_can_lose_a_fixture_but_a_fallback_never_does(
    tmp_path: Path,
) -> None:
    heated = [{"tag": "heat"}, {"tag": "tinder"}]
    near_recipe = knot(
        inputs=heated, nearMisses=[near(missing=["tinder"], lose=["heat"])]
    )
    lib, state = bench(tmp_path / "a", [near_recipe], fire=True)
    act(state, lib, Craft(("campfire",), "lash"))
    assert state.here() == []

    fail_recipe = with_failures(
        {"when": [COLD], "lose": ["heat"], "say": "The fire dies."}, inputs=heated
    )
    # `when` needs heat, and the fire is the heat: take it away first.
    fail_recipe["when"] = [{"nearby": {"tag": "roof"}}]
    fail_recipe["failsWhen"][0]["when"] = [{"not": {"nearby": {"tag": "roof"}}}]
    lib, state = bench(tmp_path / "b", [fail_recipe], carrying={"moss": 1}, fire=True)
    act(state, lib, Craft(("campfire", "moss"), "lash"))
    assert state.here() == [] and held(state) == {"moss": 1}

    verbs = verbs_with({"ifAny": "heat", "lose": "all"})
    lib, state = bench(
        tmp_path / "c",
        [HEATED],
        carrying={"moss": 1},
        verbs=verbs,
        fire=True,
    )
    act(state, lib, Craft(("campfire", "moss"), "lash"))
    assert [e.definition for e in state.here()] == ["tiny:campfire"]
    assert held(state) == {}


def test_ifall_counts_a_selected_fixture_as_one_of_the_things(tmp_path: Path) -> None:
    verbs = verbs_with({"ifAll": "tinder", "say": "Matched."})
    lib, state = bench(tmp_path, [HEATED], carrying={"moss": 1}, verbs=verbs, fire=True)
    # The fire is selected too, and is not tinder, so not everything is.
    assert says(act(state, lib, Craft(("campfire", "moss"), "lash"))) == [
        "Nothing comes of it."
    ]
    assert says(act(state, lib, Craft(("moss",), "lash"))) == ["Matched."]


def test_a_tried_guess_can_include_a_fixture(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [HEATED], carrying={"moss": 1}, fire=True)
    act(state, lib, Craft(("campfire", "moss"), "lash"))
    assert state.tried == {(("tiny:campfire", "tiny:moss"), "tiny:lash")}
    assert refusal(act(state, lib, Craft(("moss", "campfire"), "lash"))) == (
        "You've tried that already."
    )


def test_make_from_an_unmade_card_whose_moment_is_wrong_stops_the_card(
    tmp_path: Path,
) -> None:
    recipe = knot(when=[HEAT], cannot="Too cold.")
    lib, state = bench(
        tmp_path, [recipe], carrying={"vine": 1, "moss": 1}, crafting={"help": "open"}
    )
    assert book(state, lib) == [("tiny:knot", False)]
    act(state, lib, Make("knot"))
    assert state.stopped == {"tiny:knot"}
    assert state.known_recipes == []
    assert card(state, lib)["reason"] == "Too cold."


def test_changing_the_help_level_carries_the_think_step_over(tmp_path: Path) -> None:
    lib, state = bench(
        tmp_path, [knot()], carrying={"vine": 1, "moss": 1}, crafting={"help": "strict"}
    )
    act(state, lib, Think())
    act(state, lib, ChangeCraftingHelp("guided"))
    # What is at hand has not changed, so this is the second think.
    assert "part" in thoughts(act(state, lib, Think()))


def test_think_refused_without_crafting_carries_no_verb(tmp_path: Path) -> None:
    lib, state = bench(tmp_path, [knot()], crafting=None)
    assert "verb" not in payload(act(state, lib, Think()), "craft.refused")


def test_a_near_miss_that_is_just_the_recipe_never_fires(tmp_path: Path) -> None:
    plain = lash(nearMisses=[{"say": "x"}])
    assert any("never fires" in m for m in problems(tmp_path / "a", plain))
    same_verb = lash(nearMisses=[{"verb": "lash", "say": "x"}])
    assert any("never fires" in m for m in problems(tmp_path / "b", same_verb))
