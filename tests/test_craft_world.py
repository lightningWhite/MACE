"""Crafting in the world: fixtures as parts, placed fixtures, lifespans, tool
uses, the world-changing effects and conditions, and weather that douses fires.

docs/15-crafting.md § What gets made lives in the world, § Tools.
"""

from pathlib import Path
from typing import Any

import pytest

from craft_support import ITEMS, PACKS, VERBS, act, held, item, kinds, library, payload
from mace.content import validate_paths
from mace.engine import environment
from mace.engine.actions import Choose, Craft, Interact, Make, Wait
from mace.engine.conditions import all_hold
from mace.engine.state import GameState
from mace.engine.step import begin, context_for
from mace.model import Condition
from mace.session.view import view as project_view

FIXTURES: list[dict[str, Any]] = [
    {
        "id": "campfire",
        "kind": "fixture",
        "name": "Campfire",
        "tags": ["heat", "light"],
    },
    {"id": "embers", "kind": "fixture", "name": "Embers", "tags": ["embers"]},
    {"id": "anvil", "kind": "fixture", "name": "Anvil", "tags": ["anvil"]},
    {"id": "lean-to", "kind": "fixture", "name": "Lean-To", "tags": ["roof"]},
    {"id": "boulder", "kind": "fixture", "name": "Boulder"},
    {"id": "pond", "kind": "fixture", "name": "Pond", "tags": ["water"]},
]

RAIN = [
    {"id": "clear", "name": "clear"},
    {
        "id": "rain",
        "name": "rain",
        "intensityRange": {"min": 0.5, "max": 0.5},
        "tags": ["wet"],
    },
]

CLIMATE = {
    "regions": [{"id": "valley", "climate": "still"}],
    "climates": [
        {
            "id": "still",
            "seasons": [
                {"id": "spring", "weights": [{"condition": "clear", "weight": 1}]}
            ],
            "transitions": [{"source": "clear", "target": "clear", "weight": 1}],
        }
    ],
    "weatherConditions": RAIN,
}


SHOWERS = {
    **CLIMATE,
    "regions": [{"id": "valley", "climate": "showery"}],
    "climates": [
        {
            "id": "showery",
            "seasons": [
                {"id": "spring", "weights": [{"condition": "clear", "weight": 1}]}
            ],
            "transitions": [{"source": "clear", "target": "clear", "weight": 1}],
            "sequences": [
                {
                    "id": "showers",
                    "weight": 1.0,
                    "steps": [
                        {"condition": "clear", "ticks": 12},
                        {"condition": "rain", "ticks": 4},
                    ],
                }
            ],
        }
    ],
}
"""Rain over the valley from tick 13 to 17, and again from tick 30 to 34."""


def home(*entities: str, **fields: Any) -> dict[str, Any]:
    """The starting location, with some entities standing in it.

    Parameters
    ----------
    *entities : str
        Entity ids placed there.
    **fields : Any
        Other location fields.

    Returns
    -------
    dict
        A location.
    """
    return {
        "id": "home",
        "name": "Home",
        "region": "valley",
        "entities": list(entities),
        "exits": [{"to": "meadow"}],
        **fields,
    }


def world(
    root: Path,
    *,
    here: tuple[str, ...] = (),
    carrying: dict[str, int] | None = None,
    recipes: list[dict[str, Any]] | None = None,
    entities: list[dict[str, Any]] | None = None,
    verbs: list[dict[str, Any]] | None = None,
    sky: dict[str, Any] | None = None,
    **location: Any,
) -> tuple[Any, GameState]:
    """Open a small game with a Workbench and some fixtures.

    Parameters
    ----------
    root : Path
        Where to write it.
    here : tuple of str
        Fixtures standing at the start.
    carrying : dict or None
        What the hero starts with.
    recipes, entities, verbs : list or None
        Content added to (entities) or replacing (the others) the defaults.
    sky : dict or None
        The regions, climates and conditions to use instead of `CLIMATE`.
    **location
        Extra fields for the starting location.

    Returns
    -------
    tuple
        The library and the opening state.
    """
    lib = library(
        root,
        carrying=carrying,
        recipes=recipes or [],
        verbs=verbs,
        items=[*ITEMS, *FIXTURES, *(entities or [])],
        extra={
            **(sky or CLIMATE),
            "locations": [
                home(*here, **location),
                {"id": "meadow", "name": "Meadow"},
                {"id": "cove", "name": "Cove", "region": "valley"},
                {"id": "castle", "name": "Castle"},
            ],
        },
    )
    return lib, begin(lib, "tiny").state


def recipe(**fields: Any) -> dict[str, Any]:
    """A recipe, with something to put in the pack by default.

    Parameters
    ----------
    **fields : Any
        Fields to override.

    Returns
    -------
    dict
        A recipe.
    """
    return {
        "id": "thing",
        "name": "Thing",
        "verb": "lash",
        "inputs": [{"tag": "cordage"}],
        "output": [{"item": "frame"}],
        **fields,
    }


def instances(state: GameState, definition: str) -> list[str]:
    """The ids of the instances of a definition anywhere in the world."""
    return [
        key
        for key, entity in sorted(state.entities.items())
        if entity.definition == f"tiny:{definition}"
    ]


def scenes(*effect_lists: list[dict[str, Any]]) -> dict[str, Any]:
    """Scenes `s0`, `s1`, ... each running one list of effects.

    Parameters
    ----------
    *effect_lists : list of dict
        The effects of each scene.

    Returns
    -------
    dict
        The `scenes` collection, to pass as `extra`.
    """
    return {
        "scenes": [
            {"id": f"s{n}", "say": ["."], "effects": effects}
            for n, effects in enumerate(effect_lists)
        ]
    }


def with_scenes(
    root: Path, *effect_lists: list[dict[str, Any]], here: tuple[str, ...] = ()
) -> tuple[Any, GameState]:
    """Open a world with effect scenes `s0`, `s1`, ... in it."""
    lib = library(
        root,
        recipes=[],
        items=[*ITEMS, *FIXTURES],
        extra={
            **CLIMATE,
            "locations": [
                home(*here),
                {"id": "meadow", "name": "Meadow"},
                {"id": "cove", "name": "Cove", "region": "valley"},
                {"id": "castle", "name": "Castle"},
            ],
            **scenes(*effect_lists),
        },
    )
    return lib, begin(lib, "tiny").state


# ── Conditions ───────────────────────────────────────────────────────────────


def test_nearby_by_tag_sees_a_fixture_at_the_players_location(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("campfire",))
    context = context_for(lib, state)
    assert all_hold([Condition.model_validate({"nearby": {"tag": "heat"}})], context)
    assert not all_hold(
        [Condition.model_validate({"nearby": {"tag": "water"}})], context
    )


def test_nearby_by_entity_names_the_fixture(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("campfire",))
    context = context_for(lib, state)
    assert all_hold(
        [Condition.model_validate({"nearby": {"entity": "campfire"}})], context
    )
    assert not all_hold(
        [Condition.model_validate({"nearby": {"entity": "pond"}})], context
    )


def test_nearby_does_not_see_what_is_somewhere_else(tmp_path: Path) -> None:
    from mace.engine.craft import place

    lib, state = world(tmp_path)
    context = context_for(lib, state)
    place.place(context, "campfire", "tiny:castle")
    assert not all_hold(
        [Condition.model_validate({"nearby": {"tag": "heat"}})], context
    )


def test_nearby_and_holding_need_exactly_one_of_their_two_fields() -> None:
    bodies: list[dict[str, Any]] = [
        {"nearby": {}},
        {"nearby": {"tag": "a", "entity": "b"}},
    ]
    for body in bodies:
        with pytest.raises(Exception, match="exactly one of `tag` and `entity`"):
            Condition.model_validate(body)
    for body in ({"holding": {}}, {"holding": {"tag": "a", "item": "b"}}):
        with pytest.raises(Exception, match="exactly one of `tag` and `item`"):
            Condition.model_validate(body)


def test_holding_by_tag_counts_the_pack_and_the_body(tmp_path: Path) -> None:
    lib, state = world(tmp_path, carrying={"obsidian": 1})
    context = context_for(lib, state)
    sharp = Condition.model_validate({"holding": {"tag": "sharp-stone"}})
    blade = Condition.model_validate({"holding": {"tag": "blade"}})
    assert all_hold([sharp], context) and not all_hold([blade], context)

    from mace.engine.step import equip_item

    equip_item("tiny:obsidian", context, [])
    assert "tiny:obsidian" not in state.protagonist.inventory
    assert all_hold([sharp], context)


def test_holding_by_item_is_hasitem_without_a_quantity(tmp_path: Path) -> None:
    lib, state = world(tmp_path, carrying={"knife": 1})
    context = context_for(lib, state)
    assert all_hold([Condition.model_validate({"holding": {"item": "knife"}})], context)
    assert not all_hold(
        [Condition.model_validate({"holding": {"item": "rock"}})], context
    )


def test_the_default_heat_and_cut_verbs_ask_for_a_fire_and_an_edge() -> None:
    from mace.content import load_library
    from test_golden_craft import fixture_library

    core = load_library(PACKS / "mace.core").pack("mace.core")
    assert [c.tag for c in core.verbs["heat"].needs] == ["nearby"]
    assert [c.tag for c in core.verbs["cut"].needs] == ["holding"]

    lib = fixture_library()
    state = begin(lib, "fire-test").state
    benched = project_view(lib.reachable("fire-test"), state).workbench
    assert benched is not None
    heat = next(one for one in benched.verbs if one.verb == "mace.core:heat")
    assert not heat.enabled and heat.reason == "You'd need a fire to hold them over."
    cut = next(one for one in benched.verbs if one.verb == "mace.core:cut")
    assert not cut.enabled

    context = context_for(lib.reachable("fire-test"), state)
    from mace.engine.craft import place

    place.place(context, "campfire", None)
    again = project_view(lib.reachable("fire-test"), state).workbench
    assert again is not None
    assert next(one for one in again.verbs if one.verb == "mace.core:heat").enabled


# ── Effects ──────────────────────────────────────────────────────────────────


def test_place_sets_a_fixture_down_where_the_player_stands(tmp_path: Path) -> None:
    lib, state = with_scenes(tmp_path, [{"place": "campfire"}])
    act(state, lib, Interact("s0"))
    [fire] = instances(state, "campfire")
    assert state.entities[fire].location == "tiny:home"
    assert state.entities[fire].transient is False


def test_place_can_name_another_location(tmp_path: Path) -> None:
    lib, state = with_scenes(tmp_path, [{"place": {"entity": "pond", "at": "castle"}}])
    act(state, lib, Interact("s0"))
    [pond] = instances(state, "pond")
    assert state.entities[pond].location == "tiny:castle"


def test_a_placed_fixture_stays_when_the_player_leaves(tmp_path: Path) -> None:
    lib, state = with_scenes(tmp_path, [{"place": "campfire"}])
    act(state, lib, Interact("s0"))
    act(state, lib, Interact("s0"))
    assert instances(state, "campfire") == ["tiny:campfire", "tiny:campfire#2"]
    assert all(
        state.entities[key].location == "tiny:home"
        for key in instances(state, "campfire")
    )


def test_remove_entity_takes_the_one_here_first(tmp_path: Path) -> None:
    lib, state = with_scenes(
        tmp_path,
        [{"place": {"entity": "campfire", "at": "castle"}}, {"place": "campfire"}],
        [{"removeEntity": "campfire"}],
    )
    act(state, lib, Interact("s0"))
    [far, near] = instances(state, "campfire")
    assert state.entities[near].location == "tiny:home"

    act(state, lib, Interact("s1"))
    assert instances(state, "campfire") == [far]


def test_remove_entity_when_nothing_is_there_is_not_an_error(tmp_path: Path) -> None:
    lib, state = with_scenes(tmp_path, [{"removeEntity": "campfire"}])
    result = act(state, lib, Interact("s0"))
    assert "engine.rule-failed" not in kinds(result)


def test_replace_entity_swaps_in_place(tmp_path: Path) -> None:
    lib, state = with_scenes(
        tmp_path,
        [{"place": {"entity": "campfire", "at": "castle"}}],
        [{"replaceEntity": {"entity": "campfire", "with": "embers"}}],
    )
    act(state, lib, Interact("s0"))
    act(state, lib, Interact("s1"))
    assert instances(state, "campfire") == []
    [embers] = instances(state, "embers")
    assert state.entities[embers].location == "tiny:castle"


def test_leaving_the_entity_out_is_only_for_an_env_response(tmp_path: Path) -> None:
    lib, state = with_scenes(tmp_path, [{"removeEntity": {}}])
    result = act(state, lib, Interact("s0"))
    assert "engine.rule-failed" in kinds(result)


def test_learn_verb_unhides_a_verb(tmp_path: Path) -> None:
    verbs = [*VERBS, {"id": "forge", "name": "Forge", "known": False}]
    lib = library(
        tmp_path,
        carrying={"branch": 1},
        verbs=verbs,
        recipes=[],
        extra=scenes([{"learnVerb": "forge"}]),
    )
    state = begin(lib, "tiny").state
    assert state.known_verbs == []
    refused = act(state, lib, Craft(("branch",), "forge"))
    assert payload(refused, "craft.refused")["reason"].startswith("That is not")

    act(state, lib, Interact("s0"))
    assert state.known_verbs == ["tiny:forge"]
    # Quiet and idempotent, and a verb that started known is never listed.
    act(state, lib, Interact("s0"))
    assert state.known_verbs == ["tiny:forge"]
    tried = act(state, lib, Craft(("branch",), "forge"))
    assert "craft.failed" in kinds(tried)
    benched = project_view(lib, state).workbench
    assert benched is not None
    assert "tiny:forge" in [one.verb for one in benched.verbs]


# ── Fixtures as parts ────────────────────────────────────────────────────────


def smith() -> list[dict[str, Any]]:
    return [
        recipe(
            id="shaped",
            verb="strike",
            inputs=[{"tag": "cordage"}],
            tools=[{"tag": "anvil"}],
            output=[{"item": "frame"}],
        )
    ]


def test_a_fixture_here_is_listed_around_you(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("anvil", "boulder", "campfire"), recipes=smith())
    benched = project_view(lib, state).workbench
    assert benched is not None
    # Only the fixtures some recipe names, by id or by tag.
    assert [one.item for one in benched.around] == ["tiny:anvil"]
    assert benched.around[0].name == "Anvil"
    assert benched.record()["around"][0]["item"] == "tiny:anvil"


def test_a_fixture_somewhere_else_is_not_around(tmp_path: Path) -> None:
    lib, state = world(tmp_path, recipes=smith())
    context = context_for(lib, state)
    from mace.engine.craft import place

    place.place(context, "anvil", "tiny:castle")
    benched = project_view(lib, state).workbench
    assert benched is not None and benched.around == ()


def test_a_fixture_can_be_a_tool_and_is_not_used_up(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("anvil",), carrying={"vine": 1}, recipes=smith())
    result = act(state, lib, Craft(("vine", "anvil"), "strike"))
    assert payload(result, "craft.made")["used"] == [{"item": "tiny:vine", "qty": 1}]
    assert instances(state, "anvil") == ["tiny:anvil"]
    assert held(state) == {"frame": 1}


def test_without_the_fixture_the_tool_part_is_missing(tmp_path: Path) -> None:
    lib, state = world(tmp_path, carrying={"vine": 1}, recipes=smith())
    result = act(state, lib, Craft(("vine", "anvil"), "strike"))
    assert payload(result, "craft.refused")["reason"] == "There is no Anvil here."
    assert held(state) == {"vine": 1}


def test_a_consumed_fixture_input_is_removed_from_the_location(
    tmp_path: Path,
) -> None:
    recipes = [
        recipe(
            id="stoke",
            verb="lash",
            inputs=[{"item": "embers"}, {"tag": "kindling"}],
            output=[{"place": "campfire"}],
        )
    ]
    lib, state = world(
        tmp_path, here=("embers",), carrying={"twig": 2}, recipes=recipes
    )
    result = act(state, lib, Craft(("embers", "twig"), "lash"))
    assert instances(state, "embers") == []
    [fire] = instances(state, "campfire")
    assert state.entities[fire].location == "tiny:home"
    assert payload(result, "craft.made")["made"] == [
        {"place": "tiny:campfire", "qty": 1}
    ]
    assert held(state) == {"twig": 1}


def test_a_known_recipe_makes_with_a_fixture_around(tmp_path: Path) -> None:
    recipes = [recipe(id="shaped", verb="strike", tools=[{"tag": "anvil"}], known=True)]
    lib, state = world(tmp_path, here=("anvil",), carrying={"vine": 1}, recipes=recipes)
    benched = project_view(lib, state).workbench
    assert benched is not None and benched.know_how[0].ready
    act(state, lib, Make("shaped"))
    assert held(state) == {"frame": 1}


def test_a_fixture_is_not_listed_as_ready_when_it_is_somewhere_else(
    tmp_path: Path,
) -> None:
    recipes = [recipe(id="shaped", verb="strike", tools=[{"tag": "anvil"}], known=True)]
    lib, state = world(tmp_path, carrying={"vine": 1}, recipes=recipes)
    benched = project_view(lib, state).workbench
    assert benched is not None
    card = benched.know_how[0]
    assert not card.ready and card.missing == ("anvil",)


def test_the_pack_is_used_before_a_fixture_and_a_fixture_before_the_body(
    tmp_path: Path,
) -> None:
    """Carried first, then around you, then worn: pack, then the surroundings."""
    pack_anvil = item("tinder-box", "anvil", value=1)
    worn_anvil = item("iron-ring", "anvil", value=1, slot="finger")
    recipes = [recipe(id="shaped", verb="strike", tools=[{"tag": "anvil"}], known=True)]
    lib, state = world(
        tmp_path,
        here=("anvil",),
        carrying={"vine": 1, "tinder_box": 1, "iron_ring": 1},
        recipes=recipes,
        entities=[pack_anvil, worn_anvil],
    )
    from mace.engine.step import equip_item

    equip_item("tiny:iron-ring", context_for(lib, state), [])

    def tool_card() -> Any:
        benched = project_view(lib, state).workbench
        assert benched is not None
        return benched.know_how[0].parts[1]

    tool = tool_card()
    assert tool.using == "tiny:tinder-box"
    assert [one["item"] for one in tool.alternatives] == [
        "tiny:anvil",
        "tiny:iron-ring",
    ]

    del state.protagonist.inventory["tiny:tinder-box"]
    assert tool_card().using == "tiny:anvil"
    place_fixture = state.entities.pop("tiny:anvil")
    assert place_fixture.definition == "tiny:anvil"
    assert tool_card().using == "tiny:iron-ring"


# ── Place outputs, and what they bring ───────────────────────────────────────


def test_a_placed_fixture_offers_its_scene_like_any_fixture(tmp_path: Path) -> None:
    fire = {
        "id": "hearth",
        "kind": "fixture",
        "name": "Hearth",
        "scenes": ["warm-up"],
    }
    recipes = [recipe(output=[{"place": "hearth"}])]
    lib = library(
        tmp_path,
        carrying={"vine": 1},
        recipes=recipes,
        items=[*ITEMS, fire],
        extra={
            "scenes": [{"id": "warm-up", "prompt": "Warm your hands", "say": ["Ah."]}]
        },
    )
    state = begin(lib, "tiny").state
    assert "Warm your hands" not in _menu(state)
    act(state, lib, Craft(("vine",), "lash"))
    assert "Warm your hands" in _menu(state)


def _menu(state: GameState) -> list[str]:
    assert state.pending is not None
    return [option.prompt for option in state.pending.options]


def test_an_output_is_an_item_or_a_place_never_both_nor_neither() -> None:
    from mace.model import Recipe

    base = {
        "id": "x",
        "name": "X",
        "verb": "lash",
        "inputs": [{"tag": "cordage"}],
    }
    for bad in ([{"item": "a", "place": "b"}], [{"qty": 2}]):
        with pytest.raises(Exception, match="exactly one of `item` and `place`"):
            Recipe.model_validate({**base, "output": bad})
    Recipe.model_validate({**base, "output": [{"place": "b"}]})


def test_a_place_output_must_name_a_fixture(tmp_path: Path) -> None:
    from craft_support import RECIPES  # noqa: F401
    from test_craft_rules import pack_with, spear

    report = validate_paths(pack_with(tmp_path, [spear(output=[{"place": "spear"}])]))
    assert any(
        "only a fixture can be set down" in problem.message for problem in report.errors
    )


# ── Lifespans ────────────────────────────────────────────────────────────────


def burning(**lifespan: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": "torch",
            "kind": "fixture",
            "name": "Torch",
            "lifespan": {"ticks": 3, **lifespan},
        },
        {"id": "stump", "kind": "fixture", "name": "Stump"},
    ]


def test_a_content_fixture_starts_counting_at_game_start(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("torch",), entities=burning())
    assert state.entities["tiny:torch"].lifespan == 3
    act(state, lib, Wait(1))
    assert state.entities["tiny:torch"].lifespan == 2


def test_an_entity_without_a_lifespan_has_none(tmp_path: Path) -> None:
    _lib, state = world(tmp_path, here=("campfire",))
    assert state.entities["tiny:campfire"].lifespan is None


def test_a_lifespan_that_runs_out_removes_the_entity_and_says_so(
    tmp_path: Path,
) -> None:
    lib, state = world(tmp_path, here=("torch",), entities=burning())
    first = act(state, lib, Wait(2))
    assert "entity.expired" not in kinds(first)
    second = act(state, lib, Wait(1))
    assert payload(second, "entity.expired") == {
        "entity": "tiny:torch",
        "definition": "tiny:torch",
        "at": "tiny:home",
    }
    assert instances(state, "torch") == []


def test_becomes_replaces_it_with_a_fresh_lifespan(tmp_path: Path) -> None:
    entities = burning(becomes="spark")
    entities.append(
        {
            "id": "spark",
            "kind": "fixture",
            "name": "Spark",
            "lifespan": {"ticks": 2},
        }
    )
    lib, state = world(tmp_path, here=("torch",), entities=entities)
    result = act(state, lib, Wait(3))
    assert payload(result, "entity.expired")["becomes"] == "tiny:spark"
    [spark] = instances(state, "spark")
    assert state.entities[spark].location == "tiny:home"
    # Made on the last tick, so not counted down by it.
    assert state.entities[spark].lifespan == 2
    act(state, lib, Wait(2))
    assert instances(state, "spark") == []


def test_it_is_narrated_only_when_content_says_so_and_the_player_is_there(
    tmp_path: Path,
) -> None:
    quiet_lib, quiet = world(tmp_path / "quiet", here=("torch",), entities=burning())
    quiet_result = act(quiet, quiet_lib, Wait(3))
    assert not [e for e in quiet_result.events if e.kind == "narrate"]

    lib, state = world(
        tmp_path / "loud", here=("torch",), entities=burning(say="The torch gutters.")
    )
    result = act(state, lib, Wait(3))
    assert [e.payload()["text"] for e in result.events if e.kind == "narrate"] == [
        "The torch gutters."
    ]


def test_a_lifespan_counts_down_while_the_player_is_away(tmp_path: Path) -> None:
    lib, state = world(
        tmp_path, here=("torch",), entities=burning(say="The torch gutters.")
    )
    act(state, lib, Choose(0))
    result = act(state, lib, Wait(3))
    assert "entity.expired" in kinds(result)
    # Not there to see it, so nothing is said.
    assert not [e for e in result.events if e.kind == "narrate"]


def test_a_placed_fixture_gets_its_own_lifespan(tmp_path: Path) -> None:
    recipes = [recipe(output=[{"place": "torch"}])]
    lib, state = world(
        tmp_path, carrying={"vine": 2}, recipes=recipes, entities=burning()
    )
    act(state, lib, Wait(2))
    act(state, lib, Craft(("vine",), "lash"))
    [torch] = instances(state, "torch")
    # The tick that made it is not counted against it.
    assert state.entities[torch].lifespan == 3


# ── Tool uses ────────────────────────────────────────────────────────────────


def uses_world(tmp_path: Path, copies: int = 1) -> tuple[Any, GameState]:
    """A striker good for two makes, and a recipe that needs it as a tool."""
    striker = item("flint-striker", "spark-maker", value=3)
    striker["item"]["uses"] = 2
    recipes = [
        recipe(
            id="spark",
            verb="strike",
            inputs=[{"tag": "tinder"}],
            tools=[{"tag": "spark-maker"}],
            output=[{"item": "ember"}],
            known=True,
        )
    ]
    return world(
        tmp_path,
        carrying={"moss": 4, "flint_striker": copies},
        recipes=recipes,
        entities=[striker],
    )


def test_a_tool_spends_a_use_on_each_successful_make(tmp_path: Path) -> None:
    lib, state = uses_world(tmp_path)
    first = act(state, lib, Make("spark"))
    assert "item.wornOut" not in kinds(first)
    assert state.protagonist.uses_left == {"tiny:flint-striker": 1}
    assert held(state)["flint-striker"] == 1


def test_a_tool_breaks_when_its_uses_run_out(tmp_path: Path) -> None:
    lib, state = uses_world(tmp_path)
    act(state, lib, Make("spark"))
    last = act(state, lib, Make("spark"))
    assert payload(last, "item.wornOut") == {"item": "tiny:flint-striker"}
    assert "flint-striker" not in held(state)
    assert state.protagonist.uses_left == {}
    gone = act(state, lib, Make("spark"))
    assert payload(gone, "craft.refused")["reason"].startswith("You're missing")


def test_the_next_copy_starts_fresh(tmp_path: Path) -> None:
    lib, state = uses_world(tmp_path, copies=2)
    act(state, lib, Make("spark"))
    act(state, lib, Make("spark"))
    assert held(state)["flint-striker"] == 1
    assert state.protagonist.uses_left == {}
    act(state, lib, Make("spark"))
    assert state.protagonist.uses_left == {"tiny:flint-striker": 1}


def test_a_failed_attempt_spends_no_use(tmp_path: Path) -> None:
    lib, state = uses_world(tmp_path)
    act(state, lib, Craft(("moss", "flint-striker", "rock"), "strike"))
    assert state.protagonist.uses_left == {}


def test_an_input_is_used_up_whole_not_worn(tmp_path: Path) -> None:
    striker = item("flint-striker", "spark-maker", value=3)
    striker["item"]["uses"] = 5
    recipes = [
        recipe(
            id="spark",
            verb="strike",
            inputs=[{"tag": "spark-maker"}],
            output=[{"item": "ember"}],
        )
    ]
    lib, state = world(
        tmp_path, carrying={"flint_striker": 1}, recipes=recipes, entities=[striker]
    )
    act(state, lib, Craft(("flint-striker",), "strike"))
    assert "flint-striker" not in held(state)
    assert state.protagonist.uses_left == {}


def test_a_worn_tool_breaks_off_the_body(tmp_path: Path) -> None:
    striker = item("flint-striker", "spark-maker", value=3, slot="mainHand")
    striker["item"]["uses"] = 1
    recipes = [
        recipe(
            id="spark",
            verb="strike",
            inputs=[{"tag": "tinder"}],
            tools=[{"tag": "spark-maker"}],
            output=[{"item": "ember"}],
            known=True,
        )
    ]
    lib, state = world(
        tmp_path,
        carrying={"moss": 1, "flint_striker": 1},
        recipes=recipes,
        entities=[striker],
    )
    from mace.engine.step import equip_item

    equip_item("tiny:flint-striker", context_for(lib, state), [])
    result = act(state, lib, Make("spark"))
    assert "item.wornOut" in kinds(result)
    assert state.protagonist.equipment == {}


# ── Weather that douses ──────────────────────────────────────────────────────


def kindle(lib: Any, state: GameState, *fixtures: str) -> None:
    """Set fixtures down after the game has begun, so the first tick is theirs."""
    from mace.engine.craft import place

    context = context_for(lib, state)
    for fixture in fixtures:
        place.place(context, fixture, None)


def dousing(**fields: Any) -> list[dict[str, Any]]:
    return [
        {
            "id": "blaze",
            "kind": "fixture",
            "name": "Blaze",
            "tags": ["heat"],
            "env": [
                {
                    "when": [
                        {"weatherTag": ["wet"]},
                        {"not": {"nearby": {"tag": "roof"}}},
                    ],
                    "effects": [{"replaceEntity": {"with": "embers"}}],
                    **fields,
                }
            ],
        }
    ]


def test_rain_douses_an_unsheltered_fire(tmp_path: Path) -> None:
    lib, state = world(tmp_path, entities=dousing(), climate={"condition": "rain"})
    kindle(lib, state, "blaze")
    assert instances(state, "blaze") == ["tiny:blaze"]
    act(state, lib, Wait(1))
    assert instances(state, "blaze") == []
    [embers] = instances(state, "embers")
    assert state.entities[embers].location == "tiny:home"


def test_a_roof_keeps_the_fire_alight(tmp_path: Path) -> None:
    lib, state = world(
        tmp_path,
        here=("lean-to",),
        entities=dousing(),
        climate={"condition": "rain"},
    )
    kindle(lib, state, "blaze")
    act(state, lib, Wait(2))
    assert instances(state, "blaze") == ["tiny:blaze"]


def test_dry_weather_leaves_the_fire_alone(tmp_path: Path) -> None:
    lib, state = world(tmp_path, entities=dousing(), climate={"condition": "clear"})
    kindle(lib, state, "blaze")
    act(state, lib, Wait(3))
    assert instances(state, "blaze") == ["tiny:blaze"]


def test_a_fire_lit_in_the_rain_is_doused_by_the_same_tick(tmp_path: Path) -> None:
    recipes = [recipe(output=[{"place": "blaze"}])]
    lib, state = world(
        tmp_path,
        carrying={"vine": 1},
        recipes=recipes,
        entities=dousing(),
        climate={"condition": "rain"},
    )
    result = act(state, lib, Craft(("vine",), "lash"))
    assert "craft.made" in kinds(result)
    # 30 minutes is a tick; the clock moved, and the rain came with it.
    assert instances(state, "blaze") == []
    assert instances(state, "embers") != []


def test_env_effects_fire_once_on_entering_not_every_tick(tmp_path: Path) -> None:
    sayer = [
        {
            "id": "spring",
            "kind": "fixture",
            "name": "Spring",
            "env": [
                {
                    "when": [{"weatherTag": ["wet"]}],
                    "effects": [{"say": "It drips."}],
                }
            ],
        }
    ]
    lib, state = world(tmp_path, entities=sayer, climate={"condition": "rain"})
    kindle(lib, state, "spring")
    said = [
        [e for e in act(state, lib, Wait(1)).events if e.kind == "narrate"]
        for _ in range(3)
    ]
    assert [len(one) for one in said] == [1, 0, 0]


def test_a_replaced_entity_is_not_visited_by_the_tick_that_made_it(
    tmp_path: Path,
) -> None:
    """Embers that would be doused themselves are left for the next tick."""
    swap = dousing()
    swap.append(
        {
            "id": "wet-embers",
            "kind": "fixture",
            "name": "Wet Embers",
            "env": [
                {
                    "when": [{"weatherTag": ["wet"]}],
                    "effects": [{"removeEntity": {}}],
                }
            ],
        }
    )
    swap[0]["env"][0]["effects"] = [{"replaceEntity": {"with": "wet-embers"}}]
    lib, state = world(tmp_path, entities=swap, climate={"condition": "rain"})
    kindle(lib, state, "blaze")
    context = context_for(lib, state)
    events: list[Any] = []
    environment.apply(context, events)
    assert instances(state, "blaze") == [] and instances(state, "wet-embers") != []
    environment.apply(context, events)
    assert instances(state, "wet-embers") == []


def test_the_same_actions_give_the_same_world(tmp_path: Path) -> None:
    runs = []
    for run in ("a", "b"):
        lib, state = world(
            tmp_path / run,
            here=("torch",),
            entities=[*dousing(), *burning(becomes="embers")],
            climate={"condition": "rain"},
        )
        kindle(lib, state, "blaze")
        events = [act(state, lib, Wait(1)).records() for _ in range(4)]
        runs.append((events, sorted(state.entities)))
    assert runs[0] == runs[1]


def test_nothing_changes_for_a_game_without_crafting(tmp_path: Path) -> None:
    lib, state = world(tmp_path, here=("campfire", "anvil"))
    assert project_view(lib, state).workbench is not None
    off = library(tmp_path / "off", crafting=None, recipes=[])
    begun = begin(off, "tiny").state
    assert project_view(off, begun).workbench is None


# ── What review found ────────────────────────────────────────────────────────


def named(state: GameState, kind: str, events: Any) -> list[dict[str, Any]]:
    return [e.payload() for e in events if e.kind == kind]


def test_a_qualified_definition_means_the_one_here_not_the_first_anywhere(
    tmp_path: Path,
) -> None:
    lib, state = with_scenes(
        tmp_path,
        [{"place": {"entity": "campfire", "at": "meadow"}}, {"place": "campfire"}],
        [{"removeEntity": "tiny:campfire"}],
    )
    act(state, lib, Interact("s0"))
    [far, near] = instances(state, "campfire")
    assert state.entities[far].location == "tiny:meadow"
    act(state, lib, Interact("s1"))
    assert instances(state, "campfire") == [far]


def test_an_instance_id_with_a_hash_names_that_instance(tmp_path: Path) -> None:
    from mace.engine.craft import place

    lib, state = with_scenes(tmp_path, [{"place": "campfire"}, {"place": "campfire"}])
    act(state, lib, Interact("s0"))
    context = context_for(lib, state)
    found = place.find(context, "tiny:campfire#2")
    assert found is not None and found.instance_id == "tiny:campfire#2"
    assert place.find(context, "tiny:hero") is None


def test_the_player_cannot_be_removed_even_by_their_own_env(tmp_path: Path) -> None:
    from mace.engine.conditions import RuleError
    from mace.engine.effects import apply_all
    from mace.model import Effect

    lib, state = with_scenes(tmp_path)
    context = context_for(lib, state)
    with pytest.raises(RuleError, match="cannot take the player"):
        apply_all(
            [Effect.model_validate({"removeEntity": {}})],
            context,
            source="env:tiny:hero",
        )
    assert "tiny:hero" in state.entities


def test_validation_refuses_effects_that_take_the_player(tmp_path: Path) -> None:
    from conftest import write_pack
    from craft_support import hero

    player = {
        **hero(),
        "env": [{"when": [{"weatherTag": ["wet"]}], "effects": [{"removeEntity": {}}]}],
    }
    write_pack(
        tmp_path / "p",
        "kit",
        kind="library",
        files={"w.yml": {"entities": [player]}},
    )
    report = validate_paths(tmp_path / "p" / "kit")
    assert any("player's own `env`" in problem.message for problem in report.errors)

    write_pack(
        tmp_path / "q",
        "kit",
        kind="library",
        files={
            "w.yml": {
                "scenes": [
                    {"id": "s", "say": ["."], "effects": [{"removeEntity": "player"}]}
                ]
            }
        },
    )
    again = validate_paths(tmp_path / "q" / "kit")
    assert any("names the player" in problem.message for problem in again.errors)


def test_validation_refuses_an_omitted_entity_outside_env(tmp_path: Path) -> None:
    from conftest import write_pack

    write_pack(
        tmp_path,
        "kit",
        kind="library",
        files={
            "w.yml": {
                "scenes": [
                    {
                        "id": "s",
                        "say": ["."],
                        "effects": [{"replaceEntity": {"with": "campfire"}}],
                    }
                ],
                "entities": FIXTURES,
            }
        },
    )
    report = validate_paths(tmp_path / "kit")
    assert any("leaves out `entity`" in problem.message for problem in report.errors)


def test_validation_refuses_placing_a_non_fixture_and_warns_of_dropped_env_effects(
    tmp_path: Path,
) -> None:
    from conftest import write_pack

    chatty = {
        "id": "chatty",
        "kind": "fixture",
        "name": "Chatty",
        "env": [
            {
                "when": [{"weatherTag": ["wet"]}],
                "effects": [
                    {"say": "Drip."},
                    {"advanceTime": {"ticks": 2}},
                    {"move": {"to": "camp"}},
                ],
            }
        ],
    }
    write_pack(
        tmp_path,
        "kit",
        kind="library",
        files={
            "w.yml": {
                "entities": [*FIXTURES, item("knife", "blade"), chatty],
                "scenes": [{"id": "s", "say": ["."], "effects": [{"place": "knife"}]}],
            }
        },
    )
    report = validate_paths(tmp_path / "kit")
    assert any("only a fixture can be set down" in p.message for p in report.errors)
    [dropped] = [p for p in report.warnings if "is dropped" in p.message]
    assert "advanceTime" in dropped.message
    assert any("`move` of the player" in p.message for p in report.warnings)


def test_a_fixture_here_that_no_recipe_can_use_is_refused_kindly(
    tmp_path: Path,
) -> None:
    lib, state = world(
        tmp_path, here=("boulder",), carrying={"vine": 1}, recipes=smith()
    )
    result = act(state, lib, Craft(("vine", "boulder"), "strike"))
    assert (
        payload(result, "craft.refused")["reason"]
        == "You can't make anything with the Boulder."
    )


def test_rain_that_falls_where_a_fire_burns_douses_it_out_of_sight(
    tmp_path: Path,
) -> None:
    lib, state = world(tmp_path, entities=dousing(), sky=SHOWERS)
    kindle(lib, state, "blaze")
    act(state, lib, Choose(0))  # to the meadow, which has no sky of its own
    assert state.location == "tiny:meadow"
    result = act(state, lib, Wait(14))
    assert instances(state, "blaze") == []
    assert [state.entities[key].location for key in instances(state, "embers")] == [
        "tiny:home"
    ]
    assert not [e for e in result.events if e.kind == "narrate"]
    assert {"entity.removed", "entity.placed"} <= set(kinds(result))


def test_a_second_separate_rain_fires_again(tmp_path: Path) -> None:
    from mace.engine.craft import place

    lib, state = world(tmp_path, entities=dousing(), sky=SHOWERS)
    kindle(lib, state, "blaze")
    act(state, lib, Choose(0))
    act(state, lib, Wait(16))
    assert instances(state, "blaze") == []
    place.place(context_for(lib, state), "blaze", "tiny:home")
    assert instances(state, "blaze") == ["tiny:blaze"]
    act(state, lib, Wait(10))  # still dry: ticks 17 to 27
    assert instances(state, "blaze") == ["tiny:blaze"]
    act(state, lib, Wait(6))  # the second rain begins at tick 30
    assert instances(state, "blaze") == []


def test_a_roof_where_the_fire_burns_keeps_it_alight_in_the_same_rain(
    tmp_path: Path,
) -> None:
    from mace.engine.craft import place

    lib, state = world(tmp_path, entities=dousing(), sky=SHOWERS, here=("lean-to",))
    kindle(lib, state, "blaze")  # under the lean-to, at home
    place.place(context_for(lib, state), "blaze", "tiny:cove")  # in the open
    act(state, lib, Wait(14))
    [roofed] = instances(state, "blaze")
    assert state.entities[roofed].location == "tiny:home"
    assert [state.entities[key].location for key in instances(state, "embers")] == [
        "tiny:cove"
    ]


def test_placing_removing_and_consuming_say_so(tmp_path: Path) -> None:
    lib, state = with_scenes(
        tmp_path,
        [{"place": "campfire"}],
        [{"replaceEntity": {"entity": "campfire", "with": "embers"}}],
        [{"removeEntity": "embers"}],
    )
    placed = act(state, lib, Interact("s0"))
    assert payload(placed, "entity.placed") == {
        "entity": "tiny:campfire",
        "instance": "tiny:campfire",
        "at": "tiny:home",
    }
    swapped = act(state, lib, Interact("s1"))
    assert named(state, "entity.removed", swapped.events) == [
        {
            "entity": "tiny:campfire",
            "instance": "tiny:campfire",
            "at": "tiny:home",
            "why": "replaced",
        }
    ]
    assert [p["entity"] for p in named(state, "entity.placed", swapped.events)] == [
        "tiny:embers"
    ]
    gone = act(state, lib, Interact("s2"))
    assert payload(gone, "entity.removed")["why"] == "removed"


def test_a_consumed_fixture_part_says_it_was_consumed(tmp_path: Path) -> None:
    recipes = [
        recipe(
            id="stoke",
            verb="lash",
            inputs=[{"item": "embers"}, {"tag": "kindling"}],
            output=[{"place": "campfire"}],
        )
    ]
    lib, state = world(
        tmp_path, here=("embers",), carrying={"twig": 2}, recipes=recipes
    )
    result = act(state, lib, Craft(("embers", "twig"), "lash"))
    assert payload(result, "entity.removed")["why"] == "consumed"
    assert kinds(result).index("entity.removed") < kinds(result).index("entity.placed")


def test_a_tools_uses_are_forgotten_once_none_is_left(tmp_path: Path) -> None:
    striker = item("flint-striker", "spark-maker", value=3)
    striker["item"]["uses"] = 2
    recipes = [
        recipe(
            id="spark",
            verb="strike",
            inputs=[{"tag": "tinder"}],
            tools=[{"tag": "spark-maker"}],
            output=[{"item": "ember"}],
            known=True,
        )
    ]
    lib = library(
        tmp_path,
        carrying={"moss": 3, "flint_striker": 1},
        recipes=recipes,
        items=[*ITEMS, striker],
        extra=scenes(
            [{"takeItem": {"item": "flint-striker"}}],
            [{"giveItem": {"item": "flint-striker"}}],
        ),
    )
    state = begin(lib, "tiny").state
    act(state, lib, Make("spark"))
    assert state.protagonist.uses_left == {"tiny:flint-striker": 1}
    act(state, lib, Interact("s0"))
    assert state.protagonist.uses_left == {}
    act(state, lib, Interact("s1"))
    act(state, lib, Make("spark"))
    assert state.protagonist.uses_left == {"tiny:flint-striker": 1}
