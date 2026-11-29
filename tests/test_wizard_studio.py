"""The authoring session: the wizard's screens as data, for a form to draw.

Phase 4 made the *questions* data and left the screens around them inside a
terminal loop. These check the other half — that the task list, a section, one
object and one step come out as JSON a browser can render, and that a browser
rendering them is driving the same wizard the terminal drives rather than a
second one.

Two of them are load-bearing.

`test_a_picker_arrives_with_its_options_on_it` is the whole reason this module
exists: a browser cannot ask the catalog a question in the middle of a render,
so a `Select` has to reach it as a list. Without that a web form would go back
to typing references by hand, which is the exact hole `Query` was built to
close.

`test_an_answer_lands_in_the_authors_own_file` is the promise the project model
makes and a wire is the easiest place to break: an answer posted over HTTP has
to end up in the document the author wrote, comments and all, and not in a
detached copy of it.
"""

from pathlib import Path
from typing import Any

import pytest

from conftest import write_pack
from mace.content import ContentError
from mace.wizard.studio import Desk, Studio, Unknown, frame, vocabulary


def world(root: Path, **files: Any) -> Path:
    """A small game pack to open.

    Parameters
    ----------
    root : Path
        Where to write it.
    **files
        Filename stem to document.

    Returns
    -------
    Path
        The pack directory.
    """
    documents: dict[str, Any] = {
        "locations.yml": {
            "locations": [
                {
                    "id": "home",
                    "name": "Home",
                    # A comment on a key nobody is going to touch, so the
                    # round-trip promise has something to lose.
                    "description": "Six houses and a well.",
                    "exits": [{"to": "castle"}],
                },
                {"id": "castle", "name": "The Castle", "exits": [{"to": "home"}]},
            ]
        },
        "people.yml": {
            "entities": [
                {
                    "id": "hero",
                    "kind": "actor",
                    "name": "Hero",
                    "playable": True,
                    "stats": {
                        "hitpoints": {"base": 10, "max": 10},
                        "stamina": {"base": 10, "max": 10},
                    },
                },
                {"id": "gold", "kind": "item", "name": "Gold"},
            ]
        },
        "game.yml": {
            "game": {
                "name": "Tiny",
                "player": {"entity": "hero", "startLocation": "home"},
                "winConditions": [{"atLocation": {"location": "castle"}}],
            }
        },
    }
    documents.update({f"{name}.yml": body for name, body in files.items()})
    return write_pack(root, "tiny", kind="game", files=documents)


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    return Studio.open(world(tmp_path))


def step_of(screen: dict[str, Any], step_id: str) -> dict[str, Any]:
    """One step out of an object screen.

    Parameters
    ----------
    screen : dict
        The object screen.
    step_id : str
        Which step.

    Returns
    -------
    dict
        The step.
    """
    return next(one for one in screen["steps"] if one["id"] == step_id)


# ── The task list ─────────────────────────────────────────────────────────────


def test_the_desk_is_the_task_list_the_terminal_draws(studio: Studio) -> None:
    desk = studio.desk()
    assert desk["name"] == "Tiny"
    assert [task["section"] for task in desk["tasks"]][:2] == ["game", "world"]
    assert 0 <= desk["percent"] <= 100
    world_task = next(one for one in desk["tasks"] if one["section"] == "world")
    assert world_task["summary"].startswith("2 locations")


def test_every_reply_carries_the_desk(studio: Studio) -> None:
    """The header that counts problems has to move when an answer moves it."""
    sent = frame(studio, studio.section("world"))
    assert sent["pack"]["id"] == "tiny"
    assert sent["desk"]["name"] == "Tiny"
    assert sent["screen"]["section"] == "world"
    assert sent["dirty"] == []


def test_a_frame_says_which_files_are_unsaved(studio: Studio) -> None:
    studio.answer("locations", "location.name", "The Hearth", "home")
    assert frame(studio)["dirty"] == ["locations.yml"]
    studio.save()
    assert frame(studio)["dirty"] == []


# ── A section ─────────────────────────────────────────────────────────────────


def test_a_section_lists_what_it_holds_across_its_collections(studio: Studio) -> None:
    """A section is a grouping of work, not of collections."""
    screen = studio.section("world")
    assert {one["id"] for one in screen["objects"]} == {"home", "castle"}
    assert screen["creates"] == ["locations", "routes", "regions", "mapFeatures"]


def test_a_section_says_which_of_its_objects_are_unfinished(tmp_path: Path) -> None:
    root = world(tmp_path)
    open_studio = Studio.open(root)
    open_studio.create("locations", "Moor")
    screen = open_studio.section("world")
    moor = next(one for one in screen["objects"] if one["id"] == "moor")
    assert moor["unfinished"]


def test_the_game_section_is_a_manifest_rather_than_a_list(studio: Studio) -> None:
    assert studio.section("game")["manifest"] is True


def test_a_section_nobody_has_is_a_404(studio: Studio) -> None:
    with pytest.raises(Unknown, match="no section"):
        studio.section("dragons")


# ── One object ────────────────────────────────────────────────────────────────


def test_an_object_screen_is_the_flow_with_its_answers_in_it(studio: Studio) -> None:
    screen = studio.object("locations", "home")
    assert screen["label"] == "Home"
    name = step_of(screen, "location.name")
    assert name["value"] == "Home"
    assert name["answered"] is True
    assert name["described"] == "Home"


def test_the_game_manifest_is_an_object_with_no_id(studio: Studio) -> None:
    screen = studio.object("game")
    assert screen["id"] is None
    assert step_of(screen, "game.name")["value"] == "Tiny"


def test_an_object_that_is_not_there_is_a_404(studio: Studio) -> None:
    with pytest.raises(Unknown, match="no `nowhere`"):
        studio.object("locations", "nowhere")


def test_a_collection_with_no_flow_is_a_404(studio: Studio) -> None:
    with pytest.raises(Unknown, match="nothing authors"):
        studio.object("calendars", "standard-year")


def test_a_collection_binding_without_an_object_is_refused(studio: Studio) -> None:
    with pytest.raises(Unknown, match="which object"):
        studio.object("locations")


# ── Fields, and what a form needs to draw them ────────────────────────────────


def test_a_picker_arrives_with_its_options_on_it(studio: Studio) -> None:
    """A browser cannot ask the catalog a question mid-render."""
    entities = step_of(studio.object("locations", "home"), "location.entities")
    assert entities["field"]["kind"] == "multi-select"
    offered = {one["value"] for one in entities["field"]["options"]}
    assert {"hero", "gold"} <= offered
    assert entities["field"]["allowCreate"] == "entities"


def test_a_picker_sees_a_thing_the_last_answer_created(tmp_path: Path) -> None:
    """A stale picker is what would make the forms a different tool."""
    open_studio = Studio.open(world(tmp_path))
    before = studio_options(open_studio)
    open_studio.create("locations", "Moor")
    assert "moor" not in before
    assert "moor" in studio_options(open_studio)


def studio_options(open_studio: Studio) -> set[str]:
    """Which places the game's start-location picker is offering.

    Parameters
    ----------
    open_studio : Studio
        The open pack.

    Returns
    -------
    set of str
        The offered values.
    """
    start = step_of(open_studio.object("game"), "game.player.startLocation")
    return {one["value"] for one in start["field"]["options"]}


def test_a_number_field_carries_its_bounds(studio: Studio) -> None:
    points = step_of(studio.object("game"), "game.player.creationPoints")
    assert points["field"]["kind"] == "number"
    assert points["field"]["integer"] is True
    assert points["field"]["minimum"] == 0


def test_a_repeat_carries_the_steps_that_build_one_entry(studio: Studio) -> None:
    exits = step_of(studio.object("locations", "home"), "location.exits")
    assert exits["field"]["kind"] == "repeat"
    assert exits["field"]["of"] == "exit"
    assert any(one["field"]["kind"] == "select" for one in exits["field"]["steps"])


def test_a_round_trip_value_comes_over_the_wire_as_plain_json(studio: Studio) -> None:
    """The author's own objects carry comments; those must not go on a wire."""
    import json

    screen = studio.object("locations", "home")
    json.dumps(screen)  # would raise on a ruamel node it could not encode
    description = step_of(screen, "location.description")
    assert description["value"] == "Six houses and a well."


# ── Answering ─────────────────────────────────────────────────────────────────


def test_an_answer_lands_in_the_authors_own_file(tmp_path: Path) -> None:
    """An answer posted over a wire has to reach the document, not a copy."""
    root = world(tmp_path)
    (root / "locations.yml").write_text(
        "# Places, and the roads between them.\n"
        "locations:\n"
        "  - id: home\n"
        "    name: Home        # where it starts\n"
        "    exits: [{to: castle}]\n"
        "  - id: castle\n"
        "    name: The Castle\n"
    )
    open_studio = Studio.open(root)
    open_studio.answer("locations", "location.name", "The Hearth", "home")
    open_studio.save()

    written = (root / "locations.yml").read_text()
    assert "# Places, and the roads between them." in written
    assert "# where it starts" in written
    assert "name: The Hearth" in written


def test_an_answer_comes_back_as_the_step_it_changed(studio: Studio) -> None:
    changed = studio.answer("locations", "location.safe", True, "home")
    assert changed["value"] is True
    assert changed["described"] == "yes"


def test_clearing_a_field_removes_it_rather_than_writing_a_null(
    studio: Studio,
) -> None:
    studio.answer("locations", "location.safe", True, "home")
    studio.answer("locations", "location.safe", None, "home")
    held = studio.project.get("locations", "home")
    assert held is not None and "safe" not in held


def test_answering_a_step_nobody_has_is_a_404(studio: Studio) -> None:
    with pytest.raises(Unknown, match="no step"):
        studio.answer("locations", "location.vibes", "eerie", "home")


def test_answering_an_object_nobody_has_is_a_content_error(studio: Studio) -> None:
    with pytest.raises(ContentError, match="no `nowhere`"):
        studio.answer("locations", "location.name", "X", "nowhere")


# ── Making and unmaking ───────────────────────────────────────────────────────


def test_creating_takes_only_what_the_object_needs_to_exist(studio: Studio) -> None:
    """Nothing blocks anything: an id and a name is a location."""
    made = studio.create("locations", "Moor")
    assert made == "moor"
    assert studio.object("locations", "moor")["label"] == "Moor"


def test_a_region_created_from_a_location_picker_can_be_opened_and_finished(
    studio: Studio,
) -> None:
    """`location.region`'s "+ create a new one" used to open onto nothing.

    A region made that way is a bare `{id, name}` until the flow existed to
    finish it — the same gap `allow_create="regions"` was silently promising
    to fill.
    """
    made = studio.create("regions", "Fenmoor")
    assert made == "fenmoor"

    screen = studio.object("regions", "fenmoor")
    assert screen["label"] == "Fenmoor"

    studio.answer("regions", "region.elevation", 120, "fenmoor")
    held = studio.project.get("regions", "fenmoor")
    assert held is not None and held["elevation"] == 120

    studio.answer("locations", "location.region", "fenmoor", "home")
    home = studio.project.get("locations", "home")
    assert home is not None and home["region"] == "fenmoor"


def test_creating_carries_any_other_answers_it_was_given(studio: Studio) -> None:
    studio.create(
        "locations",
        "Moor",
        answers={"location.description": ["Wet, and going on forever."]},
    )
    screen = studio.object("locations", "moor")
    assert step_of(screen, "location.description")["value"] == [
        "Wet, and going on forever."
    ]


def test_creating_without_a_name_says_so(studio: Studio) -> None:
    with pytest.raises(ContentError, match="needs a name"):
        studio.create("locations", "   ")


def test_creating_in_a_section_takes_the_fields_that_section_fixes(
    studio: Studio,
) -> None:
    """A thing made under Items is an item without anybody being asked."""
    studio.create("entities", "Lantern", section="items")
    held = studio.project.get("entities", "lantern")
    assert held is not None and held["kind"] == "item"


def test_a_new_character_arrives_with_its_starter_stats(studio: Studio) -> None:
    """`strength`/`speed` are read directly by combat — an author should see
    them from the first click, not discover them by never declaring them."""
    studio.create("entities", "Bandit", section="characters")
    held = studio.project.get("entities", "bandit")
    assert held is not None
    assert held["stats"] == {
        "hitpoints": {"base": 10, "max": 10},
        "stamina": {"base": 10, "max": 10},
        "strength": {"base": 50},
        "speed": {"base": 50},
    }


def test_the_starter_stats_use_this_games_own_pool_names(tmp_path: Path) -> None:
    """A sci-fi pack that renamed its vital pool shouldn't get `hitpoints`."""
    renamed = Studio.open(
        world(
            tmp_path,
            game={
                "game": {
                    "name": "Tiny",
                    "player": {"entity": "hero", "startLocation": "home"},
                    "winConditions": [{"atLocation": {"location": "castle"}}],
                    "rules": {"vitalPool": "hull-integrity", "effortPool": "charge"},
                }
            },
        )
    )
    renamed.create("entities", "Drone", section="characters")
    held = renamed.project.get("entities", "drone")
    assert held is not None
    assert held["stats"] == {
        "hull-integrity": {"base": 10, "max": 10},
        "charge": {"base": 10, "max": 10},
        "strength": {"base": 50},
        "speed": {"base": 50},
    }


def test_the_stats_field_marks_which_names_are_core(studio: Studio) -> None:
    studio.create("entities", "Bandit", section="characters")
    field = step_of(studio.object("entities", "bandit"), "entity.stats")["field"]
    assert set(field["core"]) == {
        "hitpoints",
        "stamina",
        "strength",
        "speed",
        "charisma",
    }


def test_the_stats_field_marks_the_games_own_pool_names_as_core(
    tmp_path: Path,
) -> None:
    renamed = Studio.open(
        world(
            tmp_path,
            game={
                "game": {
                    "name": "Tiny",
                    "player": {"entity": "hero", "startLocation": "home"},
                    "winConditions": [{"atLocation": {"location": "castle"}}],
                    "rules": {"vitalPool": "hull-integrity", "effortPool": "charge"},
                }
            },
        )
    )
    renamed.create("entities", "Drone", section="characters")
    field = step_of(renamed.object("entities", "drone"), "entity.stats")["field"]
    assert set(field["core"]) == {
        "hull-integrity",
        "charge",
        "strength",
        "speed",
        "charisma",
    }


def test_an_item_gets_no_starter_stats(studio: Studio) -> None:
    studio.create("entities", "Lantern", section="items")
    held = studio.project.get("entities", "lantern")
    assert held is not None
    assert "stats" not in held


def test_the_stats_field_offers_the_players_own_stat_names(studio: Studio) -> None:
    """The relative-value picker needs a name to offer, not just the two pools."""
    studio.create("entities", "Bandit", section="characters")
    field = step_of(studio.object("entities", "bandit"), "entity.stats")["field"]
    assert set(field["playerStats"]) == {"hitpoints", "stamina"}


def test_a_relative_valued_stat_round_trips_through_entries(studio: Studio) -> None:
    studio.create(
        "entities",
        "Troll",
        section="characters",
        answers={
            "entity.stats": {
                "hitpoints": {
                    "base": {"relativeToPlayer": {"stat": "hitpoints", "factor": 3}},
                    "max": 40,
                }
            }
        },
    )
    entries = step_of(studio.object("entities", "troll"), "entity.stats")["entries"]
    assert entries is not None
    entry = next(one for one in entries if one["stat"] == "hitpoints")
    assert entry["base"] is None
    assert entry["max"] == 40.0
    assert entry["relativeBase"] == {"stat": "hitpoints", "factor": 3}
    assert entry["relativeMax"] is None


def test_a_relative_valued_stat_describes_in_english(studio: Studio) -> None:
    studio.create(
        "entities",
        "Troll",
        section="characters",
        answers={
            "entity.stats": {
                "hitpoints": {
                    "base": {"relativeToPlayer": {"stat": "hitpoints", "factor": 3}},
                }
            }
        },
    )
    described = step_of(studio.object("entities", "troll"), "entity.stats")["described"]
    assert "3x player's hitpoints" in described


def test_a_relative_valued_stat_does_not_break_the_preview(studio: Studio) -> None:
    studio.create(
        "entities",
        "Troll",
        section="characters",
        answers={
            "entity.stats": {
                "hitpoints": {
                    "base": {"relativeToPlayer": {"stat": "hitpoints", "factor": 3}},
                    "max": 40,
                }
            }
        },
    )
    preview = studio.preview("entities", "troll")
    assert preview["built"] is True
    stat = next(one for one in preview["stats"] if one["stat"] == "hitpoints")
    assert stat["base"] == {"relativeToPlayer": {"stat": "hitpoints", "factor": 3.0}}
    assert stat["max"] == 40.0


def test_a_caller_supplied_stats_answer_is_not_overridden(studio: Studio) -> None:
    studio.create(
        "entities",
        "Ghost",
        section="characters",
        answers={"entity.stats": {"hitpoints": {"base": 1, "max": 1}}},
    )
    held = studio.project.get("entities", "ghost")
    assert held is not None
    assert held["stats"] == {"hitpoints": {"base": 1, "max": 1}}


def test_creating_something_that_is_already_there_is_refused(studio: Studio) -> None:
    with pytest.raises(ContentError, match="already there"):
        studio.create("locations", "Home")


def test_the_game_manifest_is_not_something_you_create(studio: Studio) -> None:
    with pytest.raises(Unknown, match="not something you create"):
        studio.create("game", "Whatever")


def test_deleting_removes_it_and_says_whether_there_was_one(studio: Studio) -> None:
    assert studio.delete("locations", "castle") is True
    assert studio.delete("locations", "castle") is False
    assert {one["id"] for one in studio.section("world")["objects"]} == {"home"}


def test_deleting_something_things_point_at_is_allowed_and_reported(
    studio: Studio,
) -> None:
    """A wizard that refused could not be used to restructure a world."""
    studio.delete("locations", "castle")
    assert any("castle" in one["message"] for one in studio.report())


# ── Moves and combat profiles ───────────────────────────────────────────────


def test_a_move_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create(
        "moves",
        "Overhead smash",
        section="moves",
        answers={
            "move.kind": "attack",
            "move.type": "overhead",
            "move.tell": ["The troll hauls the club up over its head."],
            "move.windupMs": 1400,
            "move.counters": ["dodge"],
            "move.damage.min": 9,
            "move.damage.max": 15,
            "move.damage.type": "bludgeon",
            "move.cost": 10,
        },
    )
    held = studio.project.get("moves", "overhead-smash")
    assert held is not None
    assert held == {
        "id": "overhead-smash",
        "name": "Overhead smash",
        "kind": "attack",
        "type": "overhead",
        "tell": ["The troll hauls the club up over its head."],
        "windupMs": 1400,
        "counters": ["dodge"],
        "damage": {"min": 9, "max": 15, "type": "bludgeon"},
        "cost": 10,
    }


def test_a_moves_damage_may_be_relative_to_the_player(studio: Studio) -> None:
    studio.create(
        "moves",
        "Overhead smash",
        section="moves",
        answers={
            "move.kind": "attack",
            "move.type": "overhead",
            "move.tell": ["..."],
            "move.damage.min": {
                "relativeToPlayer": {"stat": "hitpoints", "factor": 0.5}
            },
            "move.damage.max": {
                "relativeToPlayer": {"stat": "hitpoints", "factor": 0.5}
            },
        },
    )
    field = step_of(studio.object("moves", "overhead-smash"), "move.damage.min")
    assert field["described"] == "0.5x player's hitpoints"


def test_a_defenses_tell_step_is_hidden(studio: Studio) -> None:
    studio.create("moves", "Dodge", section="moves", answers={"move.kind": "defense"})
    tell = step_of(studio.object("moves", "dodge"), "move.tell")
    assert tell["visible"] is False


def test_an_attacks_tell_step_is_visible(studio: Studio) -> None:
    studio.create("moves", "Swing", section="moves", answers={"move.kind": "attack"})
    tell = step_of(studio.object("moves", "swing"), "move.tell")
    assert tell["visible"] is True


def test_a_combat_profile_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create("moves", "Dodge", section="moves", answers={"move.kind": "defense"})
    studio.create(
        "moves",
        "Overhead smash",
        section="moves",
        answers={"move.kind": "attack", "move.type": "overhead", "move.tell": ["..."]},
    )
    studio.create(
        "combatProfiles",
        "Bridge troll",
        section="combatProfiles",
        answers={
            "combatProfile.moves": ["dodge", "overhead-smash"],
            "combatProfile.aggression": 0.7,
            "combatProfile.fleeThreshold": 0.15,
        },
    )
    held = studio.project.get("combatProfiles", "bridge-troll")
    assert held is not None
    assert held["moves"] == ["dodge", "overhead-smash"]
    assert held["aggression"] == 0.7
    assert held["fleeThreshold"] == 0.15


def test_a_combat_profile_can_hold_patterns(studio: Studio) -> None:
    studio.create("moves", "Dodge", section="moves", answers={"move.kind": "defense"})
    studio.create(
        "combatProfiles",
        "Bridge troll",
        section="combatProfiles",
        answers={
            "combatProfile.moves": ["dodge"],
            "combatProfile.patterns": [{"sequence": ["dodge"], "weight": 50}],
        },
    )
    held = studio.project.get("combatProfiles", "bridge-troll")
    assert held is not None
    assert held["patterns"] == [{"sequence": ["dodge"], "weight": 50}]


def test_flow_registration_covers_moves_and_combat_profiles() -> None:
    from mace.wizard.flows import COMBAT_PROFILE, MOVE, flow_for

    assert flow_for("moves") is MOVE
    assert flow_for("combatProfiles") is COMBAT_PROFILE


# ── Weather & climate authoring ──────────────────────────────────────────────


def test_a_weather_condition_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create(
        "weatherConditions",
        "Drizzle",
        section="weather",
        answers={
            "weatherCondition.intensityMin": 0.1,
            "weatherCondition.intensityMax": 0.5,
            "weatherCondition.travelMultiplier": 1.1,
            "weatherCondition.tags": ["wet"],
            "weatherCondition.modify": [{"stat": "speed", "add": -2}],
        },
    )
    held = studio.project.get("weatherConditions", "drizzle")
    assert held is not None
    assert held["intensityRange"] == {"min": 0.1, "max": 0.5}
    assert held["tags"] == ["wet"]
    assert held["modify"] == [{"stat": "speed", "add": -2}]


def test_a_weather_front_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create("weatherConditions", "Rain", section="weather", answers={})
    studio.create(
        "weatherFronts",
        "A westerly",
        section="weather",
        answers={
            "weatherFront.hopsMin": 2,
            "weatherFront.hopsMax": 3,
            "weatherFront.biases": [{"condition": "rain", "weight": 3.0}],
        },
    )
    held = studio.project.get("weatherFronts", "a-westerly")
    assert held is not None
    assert held["hops"] == {"min": 2, "max": 3}
    assert held["biases"] == [{"condition": "rain", "weight": 3.0}]


def test_a_terrain_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create(
        "terrains",
        "Forest track",
        section="weather",
        answers={
            "terrain.travelMultiplier": 1.15,
            "terrain.inWeather": [{"tag": "wet", "multiplier": 1.5}],
        },
    )
    held = studio.project.get("terrains", "forest-track")
    assert held is not None
    assert held["inWeather"] == [{"tag": "wet", "multiplier": 1.5}]


def test_a_climate_can_be_authored_end_to_end(studio: Studio) -> None:
    studio.create("weatherConditions", "Clear", section="weather", answers={})
    studio.create(
        "climates",
        "Temperate",
        section="weather",
        answers={
            "climate.seasons": [{"id": "autumn", "temperature": {"min": 2}}],
            "climate.seasonWeights": [
                {"season": "autumn", "condition": "clear", "weight": 50}
            ],
            "climate.transitions": [
                {"source": "clear", "target": "clear", "weight": 90}
            ],
        },
    )
    held = studio.project.get("climates", "temperate")
    assert held is not None
    assert held["transitions"] == [{"source": "clear", "target": "clear", "weight": 90}]
    # The two flat, wizard-authored lists fold into `seasons` at load time —
    # see `Climate._fold_season_weights` — so what the project holds right
    # after saving is still the raw, unfolded shape.
    assert held["seasons"] == [{"id": "autumn", "temperature": {"min": 2}}]
    assert held["seasonWeights"] == [
        {"season": "autumn", "condition": "clear", "weight": 50}
    ]


def test_flow_registration_covers_weather_and_climate() -> None:
    from mace.wizard.flows import (
        CLIMATE,
        TERRAIN,
        WEATHER_CONDITION,
        WEATHER_FRONT,
        flow_for,
    )

    assert flow_for("weatherConditions") is WEATHER_CONDITION
    assert flow_for("weatherFronts") is WEATHER_FRONT
    assert flow_for("terrains") is TERRAIN
    assert flow_for("climates") is CLIMATE


# ── Item authoring on the entity flow ───────────────────────────────────────


def test_an_items_damage_steps_are_visible(studio: Studio) -> None:
    studio.create("entities", "Dagger", section="items")
    step = step_of(studio.object("entities", "dagger"), "entity.item.damage.min")
    assert step["visible"] is True


def test_an_actors_item_steps_are_hidden(studio: Studio) -> None:
    studio.create("entities", "Bandit", section="characters")
    step = step_of(studio.object("entities", "bandit"), "entity.item.damage.min")
    assert step["visible"] is False


def test_an_item_can_be_given_weapon_damage(studio: Studio) -> None:
    studio.create(
        "entities",
        "Dagger",
        section="items",
        answers={
            "entity.item.equipSlot": "mainHand",
            "entity.item.damage.min": 2,
            "entity.item.damage.max": 5,
            "entity.item.damage.type": "pierce",
            "entity.item.baseValue": 12,
        },
    )
    held = studio.project.get("entities", "dagger")
    assert held is not None
    assert held["item"] == {
        "equipSlot": "mainHand",
        "damage": {"min": 2, "max": 5, "type": "pierce"},
        "baseValue": 12,
    }


def test_an_items_weapon_damage_may_be_relative_to_the_player(studio: Studio) -> None:
    studio.create(
        "entities",
        "Dagger",
        section="items",
        answers={
            "entity.item.damage.min": {
                "relativeToPlayer": {"stat": "hitpoints", "factor": 0.1}
            },
        },
    )
    held = studio.project.get("entities", "dagger")
    assert held is not None
    assert held["item"]["damage"]["min"] == {
        "relativeToPlayer": {"stat": "hitpoints", "factor": 0.1}
    }


# ── The problem list ──────────────────────────────────────────────────────────


def test_the_report_is_the_validator_worst_first(tmp_path: Path) -> None:
    root = world(tmp_path, broken={"locations": [{"id": "bad", "nonsense": True}]})
    problems = Studio.open(root).report()
    assert problems
    assert problems[0]["severity"] == "error"
    assert any(one["object"] == "bad" for one in problems)


def test_a_section_carries_only_its_own_problems(tmp_path: Path) -> None:
    root = world(tmp_path, broken={"locations": [{"id": "bad", "nonsense": True}]})
    screen = Studio.open(root).section("world")
    assert screen["problems"]
    assert all(one["collection"] != "entities" for one in screen["problems"])


def test_a_file_that_will_not_parse_is_reported_on_every_frame(
    tmp_path: Path,
) -> None:
    root = world(tmp_path)
    (root / "junk.yml").write_text("locations: [\n")
    assert frame(Studio.open(root))["unreadable"]


# ── The cascade ───────────────────────────────────────────────────────────────


def test_the_vocabulary_is_every_recipe_the_terminal_has(studio: Studio) -> None:
    from mace.wizard.builders import CONDITIONS, EFFECTS

    described = vocabulary()
    assert len(described["conditions"]) == len(CONDITIONS)
    assert len(described["effects"]) == len(EFFECTS)
    assert {one["group"] for one in described["conditions"]} >= {"The player"}


def test_a_cascade_ask_arrives_with_this_packs_options_on_it(studio: Studio) -> None:
    has_item = next(
        one for one in studio.vocabulary()["conditions"] if one["tag"] == "hasItem"
    )
    which = has_item["asks"][0]
    assert {option["value"] for option in which["field"]["options"]} == {"gold"}


def test_a_dependent_asks_options_carry_the_scope_to_narrow_by(
    tmp_path: Path,
) -> None:
    """The `stage` ask says it `dependsOn` `quest`, and each stage option's
    `scope` is the quest it belongs to — what a client needs to narrow the
    picker once an author has chosen a quest, without a second round trip."""

    def stage(id_: str) -> dict[str, Any]:
        return {"id": id_, "journal": "...", "complete": [{"chance": 1}]}

    studio = Studio.open(
        world(
            tmp_path,
            quests={
                "quests": [
                    {
                        "id": "the-summons",
                        "name": "The Summons",
                        "stages": [stage("set-out")],
                    },
                    {
                        "id": "the-heist",
                        "name": "The Heist",
                        "stages": [stage("case-the-vault")],
                    },
                ]
            },
        )
    )
    quest_stage = next(
        one for one in studio.vocabulary()["conditions"] if one["tag"] == "questStage"
    )
    quest_ask, stage_ask = quest_stage["asks"]

    assert quest_ask["dependsOn"] == ""
    assert stage_ask["dependsOn"] == "quest"
    assert {
        (option["value"], option["scope"]) for option in stage_ask["field"]["options"]
    } == {("set-out", "the-summons"), ("case-the-vault", "the-heist")}


def test_building_a_condition_returns_content_and_english(studio: Studio) -> None:
    built = studio.build("conditions", "hasItem", {"item": "gold", "qty": 10})
    assert built["authored"] == {"hasItem": {"item": "gold", "qty": 10}}
    assert built["said"] == "the player is carrying at least 10 Gold"


def test_building_drops_the_defaults_the_cascade_filled_in(studio: Studio) -> None:
    """The file gets the smallest content that means what the author said."""
    built = studio.build("conditions", "hasItem", {"item": "gold"})
    assert "actor" not in built["authored"]["hasItem"]


def test_building_an_effect_works_the_same_way(studio: Studio) -> None:
    built = studio.build("effects", "giveItem", {"item": "gold", "qty": 4})
    assert built["authored"] == {"giveItem": {"item": "gold", "qty": 4}}
    assert "Gold" in built["said"]


def test_building_something_nothing_makes_is_a_404(studio: Studio) -> None:
    with pytest.raises(Unknown, match="nothing builds"):
        studio.build("conditions", "vibeCheck", {})


def test_building_nonsense_is_refused_by_the_model(studio: Studio) -> None:
    with pytest.raises(ValueError, match="qty"):
        studio.build("conditions", "hasItem", {"item": "gold", "qty": 0})


def test_saying_a_condition_that_will_not_build_does_not_go_blank(
    studio: Studio,
) -> None:
    """Content in a project is allowed to be wrong for a while."""
    said = studio.say("conditions", [{"hasItem": {"qty": "several"}}])
    assert "wrong" in said


# ── Saving ────────────────────────────────────────────────────────────────────


def test_saving_writes_only_what_changed(tmp_path: Path) -> None:
    root = world(tmp_path)
    open_studio = Studio.open(root)
    assert open_studio.save() == []

    open_studio.answer("locations", "location.name", "The Hearth", "home")
    assert open_studio.save() == ["locations.yml"]


# ── The map ───────────────────────────────────────────────────────────────────


def test_the_atlas_is_the_shape_of_the_pack(studio: Studio) -> None:
    """Not the player's atlas: no fog, no weather, no opinion about anywhere."""
    drawn = studio.atlas()
    assert {one["id"] for one in drawn["places"]} == {"home", "castle"}
    exits = {one["id"]: one["exits"] for one in drawn["places"]}
    assert exits == {"home": ["castle"], "castle": ["home"]}


def test_a_place_nobody_has_positioned_says_so(studio: Studio) -> None:
    """The client laying it out is not the same as the author having chosen."""
    place = next(one for one in studio.atlas()["places"] if one["id"] == "home")
    assert place["x"] is None and place["y"] is None

    studio.answer("locations", "location.mapPosition", {"x": 3, "y": 4}, "home")
    place = next(one for one in studio.atlas()["places"] if one["id"] == "home")
    assert (place["x"], place["y"]) == (3.0, 4.0)


def test_submap_of_is_drawn_on_the_atlas(studio: Studio) -> None:
    """A hub's interior places carry the hub's id, the same shape `region` is."""
    studio.create("locations", "Dungeon")
    place = next(one for one in studio.atlas()["places"] if one["id"] == "dungeon")
    assert place["submapOf"] is None

    studio.answer("locations", "location.submapOf", "castle", "dungeon")
    place = next(one for one in studio.atlas()["places"] if one["id"] == "dungeon")
    assert place["submapOf"] == "castle"


WEND = [{"x": 0, "y": 0}, {"x": 40, "y": 10}, {"x": 80, "y": 5}]


def test_a_map_feature_is_drawn_with_the_map_editors_one_call(
    studio: Studio,
) -> None:
    """Name, kind and points go in at birth; `shape` is resolved for the client."""
    made = studio.create(
        "mapFeatures",
        "The Wend",
        answers={"mapFeature.kind": "river", "mapFeature.points": WEND},
    )
    assert made == "the-wend"
    (drawn,) = studio.atlas()["features"]
    assert drawn == {
        "id": "the-wend",
        "name": "The Wend",
        "kind": "river",
        "shape": "line",
        "points": [{"x": 0.0, "y": 0.0}, {"x": 40.0, "y": 10.0}, {"x": 80.0, "y": 5.0}],
    }


def test_an_area_kind_resolves_to_an_area_and_shape_overrides(
    studio: Studio,
) -> None:
    studio.create("mapFeatures", "Wood", answers={"mapFeature.kind": "forest"})
    studio.create(
        "mapFeatures", "Wall", answers={"mapFeature.kind": "forest"}
    )
    studio.answer("mapFeatures", "mapFeature.shape", "line", "wall")
    shapes = {one["id"]: one["shape"] for one in studio.atlas()["features"]}
    assert shapes == {"wood": "area", "wall": "line"}


def test_renaming_and_rubbing_out_a_feature(studio: Studio) -> None:
    studio.create("mapFeatures", "The Wend", answers={"mapFeature.kind": "river"})
    studio.answer("mapFeatures", "mapFeature.name", "The Wendle", "the-wend")
    assert studio.atlas()["features"][0]["name"] == "The Wendle"
    assert studio.delete("mapFeatures", "the-wend") is True
    assert studio.atlas()["features"] == []


def test_a_feature_is_written_beside_the_authors_comments(tmp_path: Path) -> None:
    """The ruamel round trip: drawing a river must not cost a comment."""
    root = world(tmp_path)
    (root / "mapFeatures.yml").write_text(
        "# What the map shows besides places.\n"
        "mapFeatures:\n"
        "  - id: wood\n"
        "    kind: forest   # the big one\n"
        "    points: [{x: 0, y: 0}, {x: 9, y: 0}, {x: 9, y: 9}]\n"
    )
    open_studio = Studio.open(root)
    open_studio.create(
        "mapFeatures",
        "The Wend",
        answers={"mapFeature.kind": "river", "mapFeature.points": WEND},
    )
    open_studio.save()

    written = (root / "mapFeatures.yml").read_text()
    assert "# What the map shows besides places." in written
    assert "# the big one" in written
    assert "id: the-wend" in written
    assert not open_studio.report()
    assert {one["id"] for one in open_studio.atlas()["features"]} == {
        "wood",
        "the-wend",
    }


def test_a_feature_with_too_few_points_is_a_problem_not_a_crash(
    studio: Studio,
) -> None:
    studio.create(
        "mapFeatures",
        "Stub",
        answers={"mapFeature.kind": "river", "mapFeature.points": WEND[:1]},
    )
    assert any("at least 2" in one["message"] for one in studio.report())


def test_drawing_a_road_writes_the_ways_onto_it_too(studio: Studio) -> None:
    """A route is a road; an exit is the option to walk down it."""
    studio.create("locations", "Moor")
    made = studio.link("home", "moor", 5)

    assert made == "home-to-moor"
    road = next(one for one in studio.atlas()["roads"] if one["id"] == made)
    assert (road["from"], road["to"], road["ticks"]) == ("home", "moor", 5)

    both = {one["id"]: one["exits"] for one in studio.atlas()["places"]}
    assert "moor" in both["home"]
    assert "home" in both["moor"]


def test_a_road_can_be_named(studio: Studio) -> None:
    studio.create("locations", "Moor")
    assert studio.link("home", "moor", 5, name="The Long Way") == "the-long-way"


def test_a_road_to_nowhere_is_refused(studio: Studio) -> None:
    with pytest.raises(ContentError, match="no `nowhere`"):
        studio.link("home", "nowhere", 4)


def test_a_road_from_a_place_to_itself_is_refused(studio: Studio) -> None:
    with pytest.raises(ContentError, match="somewhere else"):
        studio.link("home", "home", 4)


def test_a_road_that_is_already_there_is_refused(studio: Studio) -> None:
    studio.create("locations", "Moor")
    studio.link("home", "moor", 5)
    with pytest.raises(ContentError, match="already there"):
        studio.link("home", "moor", 5)


def test_rubbing_a_road_out_takes_the_ways_onto_it_with_it(studio: Studio) -> None:
    """An exit naming a route that is gone is a dangling reference."""
    studio.create("locations", "Moor")
    made = studio.link("home", "moor", 5)

    assert studio.unlink(made) is True
    assert studio.unlink(made) is False
    assert studio.atlas()["roads"] == []
    both = {one["id"]: one["exits"] for one in studio.atlas()["places"]}
    assert "moor" not in both["home"]
    # The exit the author wrote by hand is untouched: it names no route.
    assert both["home"] == ["castle"]


# ── The scene graph ───────────────────────────────────────────────────────────


def scenes(root: Path, *written: Any) -> Studio:
    """A pack whose scenes are whatever a test needs them to be.

    Parameters
    ----------
    root : Path
        Where to write it.
    *written
        Scene mappings.

    Returns
    -------
    Studio
        The open pack.
    """
    return Studio.open(world(root, plot={"scenes": list(written)}))


def test_the_graph_says_what_leads_where(tmp_path: Path) -> None:
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."], "goto": "onward"},
        {"id": "onward", "say": ["And then."]},
    )
    open_studio.answer("locations", "location.onArrive", "start", "home")

    graph = open_studio.graph()
    by_id = {one["id"]: one for one in graph["scenes"]}
    assert by_id["start"]["leadsTo"] == ["onward"]
    assert by_id["start"]["entrance"] is True
    assert by_id["onward"]["entrance"] is False


def test_the_graph_finds_a_scene_with_no_way_in(tmp_path: Path) -> None:
    """The one question worth asking of a pack past about a dozen scenes."""
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."]},
        {"id": "orphan", "say": ["Nobody comes here."]},
    )
    open_studio.answer("locations", "location.onArrive", "start", "home")

    by_id = {one["id"]: one for one in open_studio.graph()["scenes"]}
    assert by_id["start"]["reachable"] is True
    assert by_id["orphan"]["reachable"] is False


def test_a_scene_that_only_reaches_itself_is_still_an_orphan(
    tmp_path: Path,
) -> None:
    """A `goto` loop is an island, not a healthy corner of the map."""
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."]},
        {"id": "loop", "say": ["Again."], "goto": "loop"},
    )
    open_studio.answer("locations", "location.onArrive", "start", "home")

    by_id = {one["id"]: one for one in open_studio.graph()["scenes"]}
    assert by_id["loop"]["reachable"] is False


def test_the_graph_agrees_with_the_validator(tmp_path: Path) -> None:
    """Two answers to "can a player get here" is one too many."""
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."]},
        {"id": "orphan", "say": ["Nobody comes here."]},
    )
    open_studio.answer("locations", "location.onArrive", "start", "home")

    orphaned = {
        one["id"] for one in open_studio.graph()["scenes"] if not one["reachable"]
    }
    reported = {
        one["object"]
        for one in open_studio.report()
        if one["collection"] == "scenes" and "not reached" in one["message"]
    }
    assert orphaned == reported == {"orphan"}


def test_the_graph_says_which_scenes_will_not_build(tmp_path: Path) -> None:
    """A scene that is not on the graph is not a scene somebody deleted."""
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."]},
        {"id": "broken", "nonsense": True},
    )
    assert open_studio.graph()["dropped"] == ["broken"]


def test_a_scene_that_hands_control_back_is_marked_as_one(tmp_path: Path) -> None:
    open_studio = scenes(
        tmp_path,
        {"id": "start", "say": ["Well then."]},
        {
            "id": "onward",
            "say": ["Pick."],
            "choices": [{"prompt": "Go", "goto": "start"}],
        },
    )
    by_id = {one["id"]: one for one in open_studio.graph()["scenes"]}
    assert by_id["start"]["ends"] is True
    assert by_id["onward"]["ends"] is False


# ── The live preview ──────────────────────────────────────────────────────────


def inheriting(root: Path) -> Studio:
    """A pack with a parent and a child, which is what a preview is for.

    Parameters
    ----------
    root : Path
        Where to write it.

    Returns
    -------
    Studio
        The open pack.
    """
    return Studio.open(
        world(
            root,
            beasts={
                "entities": [
                    {
                        "id": "troll",
                        "kind": "actor",
                        "name": "Troll",
                        "description": [
                            {"text": "Moss in its hair.", "when": {"dayPart": ["day"]}},
                            {"text": "Something large, breathing."},
                        ],
                        "tags": ["monster"],
                        "disposition": "neutral",
                        "stats": {
                            "hitpoints": {"base": 80, "max": 80},
                            "strength": {"base": 70},
                        },
                        "inventory": [{"item": "gold", "qty": 12}],
                    },
                    {"id": "gorm", "extends": "troll", "name": "Gorm"},
                ]
            },
        )
    )


def test_a_preview_is_the_object_rather_than_the_file(tmp_path: Path) -> None:
    """`extends` means the file is not the object, and a form cannot say so."""
    seen = inheriting(tmp_path).preview("entities", "gorm")

    assert seen["built"] is True
    assert seen["inherits"] == "troll"
    assert {one["stat"] for one in seen["stats"]} == {"hitpoints", "strength"}
    assert [one["qty"] for one in seen["carries"]] == [12]


def test_a_preview_says_which_of_it_the_author_actually_wrote(
    tmp_path: Path,
) -> None:
    """An author who cannot tell will retype it."""
    seen = inheriting(tmp_path).preview("entities", "gorm")
    facts = {one["label"]: one["own"] for one in seen["facts"]}
    assert facts["tags"] is False
    assert facts["disposition"] is False


def test_a_preview_puts_a_conditional_description_in_english(
    tmp_path: Path,
) -> None:
    """Three lines in a file, one line in play."""
    seen = inheriting(tmp_path).preview("entities", "gorm")
    assert [one["when"] for one in seen["lines"]] == ["it is day", "always"]


def test_a_backgrounds_description_is_a_plain_pitch_not_a_conditional_line(
    tmp_path: Path,
) -> None:
    """A background's `description` is a bare string, unlike an entity's.

    `_lines` used to assume every collection's description was the usual
    tuple of conditional lines and iterated the string character by
    character, which crashed the preview of any background at all.
    """
    open_studio = Studio.open(
        world(
            tmp_path,
            folk={
                "backgrounds": [
                    {
                        "id": "memory-wiped",
                        "name": "Memory-Wiped",
                        "description": "You remember nothing before the ditch.",
                    }
                ]
            },
        )
    )
    seen = open_studio.preview("backgrounds", "memory-wiped")
    assert seen["built"] is True
    assert seen["lines"] == [
        {"text": "You remember nothing before the ditch.", "when": "always"}
    ]


def test_a_preview_of_something_that_will_not_build_says_why(
    tmp_path: Path,
) -> None:
    """A preview that went blank when an author broke something is untrusted."""
    open_studio = Studio.open(
        world(tmp_path, broken={"locations": [{"id": "bad", "nonsense": True}]})
    )
    seen = open_studio.preview("locations", "bad")
    assert seen["built"] is False
    assert seen["why"]
    assert seen["name"] == "bad"


def test_a_preview_of_nothing_is_a_404(tmp_path: Path) -> None:
    with pytest.raises(Unknown, match="no `nowhere`"):
        Studio.open(world(tmp_path)).preview("locations", "nowhere")


def test_a_preview_is_of_unsaved_work(tmp_path: Path) -> None:
    """Compiling never touches the disk, so a live preview is actually live."""
    open_studio = inheriting(tmp_path)
    open_studio.answer("entities", "entity.name", "Gorm the Patient", "gorm")
    assert open_studio.preview("entities", "gorm")["name"] == "Gorm the Patient"
    assert open_studio.project.dirty


# ── Desk: a pack open for authoring, or none yet ───────────────────────────


def two_games(tmp_path: Path) -> Path:
    """A directory holding two authorable game packs and one library.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.

    Returns
    -------
    Path
        The directory holding them.
    """
    root = tmp_path / "games"
    write_pack(root, "castle-quest", kind="game")
    write_pack(root, "moor-quest", kind="game")
    write_pack(root, "shared", kind="library")
    return root


def test_a_desk_lists_only_the_games(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root)
    assert [one["id"] for one in held.games()] == ["castle-quest", "moor-quest"]


def test_a_desk_lists_the_libraries_a_new_game_could_depend_on(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root, search=root)
    assert [one["id"] for one in held.libraries()] == ["shared"]


def test_a_desk_with_no_search_cannot_list_libraries(tmp_path: Path) -> None:
    held = Desk(studio=None, root=two_games(tmp_path))
    with pytest.raises(ContentError, match="no dependency directory"):
        held.libraries()


def test_a_desk_with_no_root_cannot_list_or_create(tmp_path: Path) -> None:
    held = Desk(studio=Studio.open(two_games(tmp_path) / "castle-quest"))
    with pytest.raises(ContentError, match="no games directory"):
        held.games()
    with pytest.raises(ContentError, match="no games directory"):
        held.create("Another One")


def test_opening_a_game_switches_the_desk(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root)
    held.open("castle-quest")
    assert held.studio is not None
    assert held.studio.project.manifest.id == "castle-quest"

    held.open("moor-quest")
    assert held.studio.project.manifest.id == "moor-quest"


def test_opening_something_that_is_not_a_game_here_fails(tmp_path: Path) -> None:
    held = Desk(studio=None, root=two_games(tmp_path))
    with pytest.raises(ContentError, match="no game `shared`"):
        held.open("shared")


def test_a_desk_refuses_to_switch_away_from_unsaved_work(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    open_studio = Studio.open(root / "castle-quest")
    held = Desk(studio=open_studio, root=root)
    open_studio.create("locations", "Somewhere")

    with pytest.raises(ContentError, match="unsaved"):
        held.open("moor-quest")
    with pytest.raises(ContentError, match="unsaved"):
        held.create("A Third Game")
    assert held.studio is open_studio


def test_a_desk_can_discard_unsaved_work_and_switch_anyway(tmp_path: Path) -> None:
    """The edits were never written, so discarding them is just not refusing."""
    root = two_games(tmp_path)
    open_studio = Studio.open(root / "castle-quest")
    held = Desk(studio=open_studio, root=root)
    open_studio.create("locations", "Somewhere")

    switched = held.open("moor-quest", discard=True)
    assert switched.project.manifest.id == "moor-quest"
    # The abandoned edit never reached disk, so the game it was made in opens
    # clean the next time somebody switches to it.
    assert not Studio.open(root / "castle-quest").project.dirty


def test_a_desk_can_discard_unsaved_work_and_create_a_new_game(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    open_studio = Studio.open(root / "castle-quest")
    held = Desk(studio=open_studio, root=root)
    open_studio.create("locations", "Somewhere")

    made = held.create("A Third Game", discard=True)
    assert made.project.manifest.id == "a-third-game"


def test_creating_a_game_derives_its_id_from_the_name(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root)
    held.create("A Brand New Quest", requires={"shared": "^0.1"})

    assert held.studio is not None
    assert held.studio.project.manifest.id == "a-brand-new-quest"
    assert (root / "a-brand-new-quest" / "pack.yml").is_file()
    assert any(one["id"] == "a-brand-new-quest" for one in held.games())


def test_creating_a_game_that_already_exists_fails(tmp_path: Path) -> None:
    held = Desk(studio=None, root=two_games(tmp_path))
    with pytest.raises(ContentError, match="already a pack"):
        held.create("Castle Quest")


# ── Staging: new games go to wip/, not straight into the checked-in set ──────


def test_a_new_game_is_written_to_staging_rather_than_root(tmp_path: Path) -> None:
    """wip/README.md's own rule: a game joins `packs/games/` once it's done."""
    root = two_games(tmp_path)
    staging = tmp_path / "wip"
    held = Desk(studio=None, root=root, staging=staging, search=root)
    held.create("A Brand New Quest")

    assert (staging / "a-brand-new-quest" / "pack.yml").is_file()
    assert not (root / "a-brand-new-quest").exists()


def test_games_lists_both_root_and_staging_together(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    staging = tmp_path / "wip"
    write_pack(staging, "half-built", kind="game")
    held = Desk(studio=None, root=root, staging=staging)

    assert [one["id"] for one in held.games()] == [
        "castle-quest",
        "half-built",
        "moor-quest",
    ]


def test_a_staged_game_can_be_opened_by_id(tmp_path: Path) -> None:
    root = two_games(tmp_path)
    staging = tmp_path / "wip"
    write_pack(staging, "half-built", kind="game")
    held = Desk(studio=None, root=root, staging=staging)

    held.open("half-built")
    assert held.studio is not None
    assert held.studio.project.manifest.id == "half-built"


def test_a_staging_directory_that_does_not_exist_yet_lists_as_empty(
    tmp_path: Path,
) -> None:
    """`create()` makes the directory on first use — until then, no crash."""
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root, staging=tmp_path / "wip")
    assert [one["id"] for one in held.games()] == ["castle-quest", "moor-quest"]


def test_with_no_staging_configured_a_new_game_falls_back_to_root(
    tmp_path: Path,
) -> None:
    """A `Desk` built before `staging` existed keeps working exactly as it did."""
    root = two_games(tmp_path)
    held = Desk(studio=None, root=root)
    held.create("A Brand New Quest")
    assert (root / "a-brand-new-quest" / "pack.yml").is_file()
