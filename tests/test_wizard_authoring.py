"""What a person without an AI can author: narration variants, row-shaped
mappings, the new flows, and naming in a big pack.
"""

from pathlib import Path
from typing import Any

import pytest

from mace.content import ContentError
from mace.wizard.fields import EnvRows, Lines, Repeat, SeasonRows
from mace.wizard.flows import FLOWS
from mace.wizard.studio import Studio
from test_wizard_studio import step_of, world


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    return Studio.open(world(tmp_path))


# ── Narration ────────────────────────────────────────────────────────────────


def test_a_scene_says_it_is_lines_with_conditions_and_pauses(studio: Studio) -> None:
    studio.create("scenes", "Toll")
    screen = studio.object("scenes", "toll")
    say = step_of(screen, "scene.say")
    assert say["field"]["kind"] == "lines"
    assert say["field"]["pausable"] is True
    assert [one["id"] for one in say["field"]["steps"]] == [
        "line.text",
        "line.when",
        "line.pause",
    ]


def test_a_description_has_no_pause(studio: Studio) -> None:
    screen = studio.object("locations", "home")
    field = step_of(screen, "location.description")["field"]
    assert [one["id"] for one in field["steps"]] == ["line.text", "line.when"]


def test_plain_lines_are_sent_as_rows_and_saved_plain(studio: Studio) -> None:
    studio.answer("locations", "location.description", ["Plain."], "home")
    rows = step_of(studio.object("locations", "home"), "location.description")
    assert rows["entries"][0]["values"] == {"text": "Plain."}

    studio.answer(
        "locations",
        "location.description",
        [
            {"text": "Plain."},
            {"text": "At night.", "when": [{"dayPart": ["night"]}]},
        ],
        "home",
    )
    assert studio.project.get("locations", "home")["description"] == [  # type: ignore[index]
        "Plain.",
        {"text": "At night.", "when": [{"dayPart": ["night"]}]},
    ]


def test_a_condition_on_a_line_survives_being_read_back(studio: Studio) -> None:
    line = {"text": "In rain.", "when": [{"weatherTag": "wet"}], "pause": True}
    studio.create("scenes", "Rain")
    studio.answer("scenes", "scene.say", [line], "rain")
    entry = step_of(studio.object("scenes", "rain"), "scene.say")["entries"][0]
    assert entry["values"] == line
    assert entry["pieces"]["when"][0]["said"]


def test_scene_when_says_it_does_not_hide_the_scene(studio: Studio) -> None:
    studio.create("scenes", "Toll")
    screen = studio.object("scenes", "toll")
    when = step_of(screen, "scene.when")
    assert "does not hide" in when["help"]
    assert "else" in when["help"]
    visible = step_of(screen, "scene.visible")
    assert "menu" in visible["title"].lower()


def test_a_choice_may_have_effects_and_a_goto(studio: Studio) -> None:
    studio.create("scenes", "Toll")
    help_ = next(
        one["help"]
        for one in step_of(studio.object("scenes", "toll"), "scene.choices")["field"][
            "steps"
        ]
        if one["id"] == "choice.effects"
    )
    assert "both" in help_ or "also" in help_
    studio.answer(
        "scenes",
        "scene.choices",
        [
            {
                "prompt": "Pay",
                "effects": [{"giveItem": {"item": "gold"}}],
                "goto": "toll",
            }
        ],
        "toll",
    )
    saved = studio.project.get("scenes", "toll")["choices"][0]  # type: ignore[index]
    assert saved["goto"] == "toll" and saved["effects"]


# ── Mappings authored as rows ────────────────────────────────────────────────


def test_a_mapping_is_edited_as_rows_and_saved_as_a_mapping(studio: Studio) -> None:
    studio.answer(
        "entities",
        "entity.skills",
        [{"skill": "gold", "level": 15}],
        "hero",
    )
    assert dict(studio.project.get("entities", "hero")["skills"]) == {"gold": 15}  # type: ignore[index]
    step = step_of(studio.object("entities", "hero"), "entity.skills")
    assert step["entries"][0]["values"] == {"skill": "gold", "level": 15}


def test_keyed_rows_with_a_whole_entry_as_the_value() -> None:
    field = Repeat(key="good", steps=())
    stored = {"grain": {"capacity": 40, "target": 20}}
    rows = field.expand(stored)
    assert rows == [{"good": "grain", "capacity": 40, "target": 20}]
    assert field.collapse(rows) == stored
    assert field.collapse(stored) == stored  # idempotent


def test_env_rows_fold_modifiers_back_into_responses() -> None:
    field = EnvRows()
    stored = [
        {
            "when": [{"weatherTag": "cold"}],
            "modify": [
                {"stat": "speed", "mult": 0.5},
                {"stat": "strength", "add": -2},
            ],
            "effects": [{"say": "Brr."}],
        }
    ]
    rows = field.expand(stored)
    assert len(rows) == 2
    assert field.collapse(rows) == stored


def test_season_rows_fold_shifts_back_into_seasons() -> None:
    field = SeasonRows()
    stored = [
        {"id": "summer", "days": 30, "dayPartShift": {"dawn": -3, "night": 3}},
        {"id": "winter", "days": 30},
    ]
    rows = field.expand(stored)
    assert [one.get("dayPart") for one in rows] == ["dawn", "night", None]
    assert field.collapse(rows) == stored


# ── The flows that had none ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    "collection",
    ["goods", "markets", "calendars", "pressureEvents", "celestialEvents"],
)
def test_every_new_flow_creates_and_opens(studio: Studio, collection: str) -> None:
    assert collection in FLOWS
    made = studio.create(collection, "Something")
    screen = studio.object(collection, made)
    assert screen["steps"]


def test_a_market_stock_authors_as_rows(studio: Studio) -> None:
    studio.create("markets", "Haverford")
    studio.answer(
        "markets",
        "market.stock",
        [{"good": "grain", "capacity": 40, "target": 20}],
        "haverford",
    )
    saved = studio.project.get("markets", "haverford")["stock"]  # type: ignore[index]
    assert dict(saved["grain"]) == {"capacity": 40, "target": 20}


def test_a_celestial_period_written_short_reads_back(studio: Studio) -> None:
    studio.create("celestialEvents", "Eclipse")
    studio.project.put("celestialEvents", {"id": "eclipse", "period": 30})
    step = step_of(
        studio.object("celestialEvents", "eclipse"), "celestialEvent.period.days"
    )
    assert step["value"] == 30


def test_a_merchant_block_is_authorable_on_an_actor(studio: Studio) -> None:
    screen = studio.object("entities", "hero")
    ids = {one["id"] for one in screen["steps"]}
    assert {"entity.merchant.market", "entity.merchant.remarks", "entity.env"} <= ids


# ── Naming in a big pack ─────────────────────────────────────────────────────


def test_a_scene_made_from_a_place_is_named_after_it(studio: Studio) -> None:
    made = studio.create("scenes", "Arrival", context="locations/home")
    assert made == "home-arrival"


def test_a_scene_not_made_from_anywhere_is_named_plainly(studio: Studio) -> None:
    assert studio.create("scenes", "Arrival") == "arrival"


def test_a_prefix_is_not_stacked(studio: Studio) -> None:
    made = studio.create("scenes", "Home arrival", context="locations/home")
    assert made == "home-arrival"


def test_an_id_already_in_the_pack_is_refused_clearly(studio: Studio) -> None:
    studio.create("scenes", "Arrival", context="locations/home")
    with pytest.raises(
        ContentError, match="already a scene with the id `home-arrival`"
    ):
        studio.create("scenes", "Arrival", context="locations/home")
    with pytest.raises(ContentError, match="home-arrival-2"):
        studio.create("scenes", "Home arrival")


def test_a_chosen_id_must_be_kebab_case(studio: Studio) -> None:
    with pytest.raises(ContentError, match="not a usable id"):
        studio.create("scenes", "Arrival", new_id="Hall Arrival")
    assert studio.create("scenes", "Arrival", new_id="hall-arrival") == "hall-arrival"


def test_a_section_says_which_file_each_object_is_in(studio: Studio) -> None:
    listed = studio.section("world")["objects"]
    assert {one["file"] for one in listed if one["collection"] == "locations"} == {
        "locations.yml"
    }
    assert all("beat" in one for one in listed)


# ── The builders ─────────────────────────────────────────────────────────────


def test_start_combat_can_say_all_three_outcomes_ambush_and_numbers(
    studio: Studio,
) -> None:
    vocabulary: Any = studio.vocabulary()
    recipe = next(one for one in vocabulary["effects"] if one["tag"] == "startCombat")
    keys = {one["key"]: one for one in recipe["asks"]}
    for outcome in ("onWin", "onLose", "onFlee"):
        assert keys[outcome]["field"]["kind"] == "select"
    assert keys["against"]["field"]["kind"] == "multi-select"
    assert "surprise" in keys

    built = studio.build(
        "effects",
        "startCombat",
        {"against": ["hero"], "copies": 3, "surprise": True, "onWin": "x"},
    )
    assert built["authored"]["startCombat"]["against"] == ["hero", "hero", "hero"]
    assert built["authored"]["startCombat"]["surprise"] is True


def test_conditions_nest_through_not_any_and_all(studio: Studio) -> None:
    flag = {"flag": {"entity": "hero", "flag": "a"}}
    other = {"flag": {"entity": "hero", "flag": "b"}}
    inner = studio.build("conditions", "not", {"": flag})["authored"]
    assert inner == {"not": flag}
    anyone = studio.build("conditions", "any", {"": [inner, other]})["authored"]
    assert anyone == {"any": [{"not": flag}, other]}
    everyone = studio.build("conditions", "all", {"": [anyone, flag]})["authored"]
    assert list(everyone) == ["all"]


# ── The terminal ─────────────────────────────────────────────────────────────


def _typed(monkeypatch: pytest.MonkeyPatch, *lines: str) -> None:
    answers = iter(lines)
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))


def test_the_terminal_edits_lines_with_slash_commands(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    from mace.cli.author import Wizard

    wizard = Wizard(studio.project, io.StringIO(), interactive=False)
    _typed(
        monkeypatch,
        "Plain.",
        "At night.",
        "/pause 2",
        "/edit 1",
        "Plainer.",
        "/remove 1",
        "",
    )
    got = wizard._narration(Lines(pausable=True), None)
    assert got == [{"text": "At night.", "pause": True}]


def test_the_terminal_can_narrow_a_long_list(studio: Studio) -> None:
    from test_cli_author import drive

    shown = drive(studio.project, "2", "/castle", "b", "q", "n")
    assert "showing 1 of" in shown


def test_the_terminal_keeps_a_condition_it_was_not_asked_about(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    import io

    from mace.cli.author import Wizard

    wizard = Wizard(studio.project, io.StringIO(), interactive=False)
    _typed(monkeypatch, "One more.", "")
    held = [{"text": "At night.", "when": [{"dayPart": ["night"]}]}]
    got = wizard._narration(Lines(), held)
    assert got == [held[0], "One more."]


def test_a_recipe_with_a_tag_input_authors_and_validates(studio: Studio) -> None:
    studio.create("verbs", "Lash")
    studio.create("recipes", "Crude Spear")
    studio.answer("recipes", "recipe.verb", "lash", "crude-spear")
    studio.answer(
        "recipes",
        "recipe.using",
        [{"tag": "sharp-stone", "qty": 1}],
        "crude-spear",
    )
    studio.answer("recipes", "recipe.targets", [{"item": "hero"}], "crude-spear")
    studio.answer("recipes", "recipe.output", [{"item": "hero"}], "crude-spear")
    saved = studio.project.get("recipes", "crude-spear")["using"]  # type: ignore[index]
    assert saved[0]["tag"] == "sharp-stone"
    studio.project.compile()  # a list in a `tag` would fail validation here


@pytest.mark.parametrize("parts", ["recipe.using", "recipe.targets"])
def test_a_typed_recipe_tag_is_one_tag_not_a_list(studio: Studio, parts: str) -> None:
    """An author typing a tag gets the single string `RecipePart.tag` takes."""
    from mace.wizard.query import Catalog

    step = next(s for s in FLOWS["recipes"].steps if s.id == parts)
    assert isinstance(step.field, Repeat)
    tag = next(s for s in step.field.steps if s.id == f"{parts}.tag")
    assert tag.field.parse("sharp-stone", Catalog(studio.project)) == "sharp-stone"
