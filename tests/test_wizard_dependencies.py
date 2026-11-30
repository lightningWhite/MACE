"""The requires/provides reading: keys, missing keys, deadlocks, dead ends.

The analysis is a reading, not a solver, so the tests that matter most are the
ones that say what it must *not* claim: a game that can be won never gets an
error, an alternative is a way through, and a condition it cannot see through
is said out loud instead of guessed at.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from conftest import game_pack
from mace.cli.main import main
from mace.content import Severity, load_library, validate_paths
from mace.model import Condition, Effect
from mace.model.conditions import CONDITION_PAYLOADS
from mace.model.effects import EFFECT_PAYLOADS
from mace.wizard.dependencies import (
    CONDITION_ROLES,
    EFFECT_ROLES,
    analyze,
    analyze_project,
    render_mermaid,
    render_text,
)
from mace.wizard.language import Names
from mace.wizard.project import Project
from test_wizard_language import CONDITIONS, EFFECTS

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKS = REPO_ROOT / "packs"

LOCKET = {"id": "locket", "kind": "item", "name": "Locket"}


def _with_hero(world: dict[str, Any]) -> dict[str, Any]:
    """Keep the default hero and gold when a test adds entities.

    Parameters
    ----------
    world : dict
        The collections a test wants.

    Returns
    -------
    dict
        The same, with the defaults' entities kept.
    """
    if "entities" not in world:
        return world
    hero = {
        "id": "hero",
        "kind": "actor",
        "name": "Hero",
        "playable": True,
        "stats": {
            "hitpoints": {"base": 20, "max": 20},
            "stamina": {"base": 10, "max": 10},
        },
        "inventory": [{"item": "gold", "qty": 5}],
    }
    gold = {"id": "gold", "kind": "item", "name": "Gold"}
    return {**world, "entities": [hero, gold, *world["entities"]]}


def read(tmp_path: Path, game: dict[str, Any] | None = None, **world: Any) -> Any:
    """Write a tiny game with the given content and read it.

    Parameters
    ----------
    tmp_path : Path
        Where to write it.
    game : dict or None
        Fields to merge into the game manifest.
    **world
        Collections to merge over the defaults.

    Returns
    -------
    Analysis
        The reading.
    """
    root = game_pack(tmp_path, game=game, world=_with_hero(world))
    library = load_library(root.parent)
    return analyze(library, library.pack("tiny"))


def messages(analysis: Any, kind: str) -> list[str]:
    """The messages of one kind of finding.

    Parameters
    ----------
    analysis : Analysis
        The reading.
    kind : str
        `missing-key`, `deadlock`, or `dead-end`.

    Returns
    -------
    list of str
        Their messages.
    """
    return [one.message for one in analysis.findings if one.kind == kind]


def gated_scene(when: Any) -> dict[str, Any]:
    """A scene at home that asks for something.

    Parameters
    ----------
    when : object
        The scene's `when`.

    Returns
    -------
    dict
        A world to pass to `read`.
    """
    return {
        "entities": [LOCKET],
        "scenes": [{"id": "ferry", "say": ["The ferry."], "when": when}],
        "locations": [
            {
                "id": "home",
                "name": "Home",
                "scenes": ["ferry"],
                "exits": [{"to": "castle", "route": "road"}],
            },
            {"id": "castle", "name": "The Castle"},
        ],
    }


ERRAND: dict[str, Any] = {
    "id": "errand",
    "name": "An Errand",
    "stages": [
        {
            "id": "go",
            "journal": "Go.",
            "complete": [{"atLocation": {"location": "castle"}}],
        }
    ],
}


# ── The guard: every tag is classified ────────────────────────────────────────


def test_every_condition_tag_is_classified() -> None:
    """A new condition tag has to say whether it is a key, or why it is not."""
    assert set(CONDITION_ROLES) == set(CONDITION_PAYLOADS), (
        "a condition tag was added or removed. Classify it in "
        "mace.wizard.dependencies.CONDITION_ROLES: is it a key, or not one?"
    )


def test_every_effect_tag_is_classified() -> None:
    assert set(EFFECT_ROLES) == set(EFFECT_PAYLOADS), (
        "an effect tag was added or removed. Classify it in "
        "mace.wizard.dependencies.EFFECT_ROLES: does it provide a key?"
    )


@pytest.fixture(scope="module")
def builder() -> Any:
    from mace.wizard.dependencies import _Builder

    library = load_library(PACKS).reachable("peasants-quest")
    pack = library.pack("peasants-quest")
    return _Builder(library, pack, Names(library, "peasants-quest"))


#: What a classified condition tag must turn into.
REQUIREMENT_FOR_ROLE = {
    "item": "key",
    "flag": "key",
    "place": "key",
    "stage": "key",
    "complete": "key",
    "scene": "key",
    "all": "all",
    "any": "any",
    "not": None,
    "opaque": "opaque",
    "world": "world",
    "none": None,
}


@pytest.mark.parametrize("tag", sorted(CONDITIONS))
def test_a_condition_tag_reads_the_way_it_is_classified(builder: Any, tag: str) -> None:
    role = CONDITION_ROLES[tag]
    req = builder.require([Condition.model_validate(CONDITIONS[tag])], "peasants-quest")
    expected = REQUIREMENT_FOR_ROLE[role]
    assert (req.op if req else None) == expected
    if expected == "key":
        assert req.key.kind == role


#: Which kinds of key an effect role is allowed to give.
KEYS_FOR_ROLE = {
    "item": {"item"},
    "flag": {"flag"},
    "place": {"place"},
    "quest": {"quest", "stage", "complete"},
    "scene": {"scene"},
    "none": set(),
}


@pytest.mark.parametrize("tag", sorted(EFFECTS))
def test_an_effect_tag_gives_only_what_it_is_classified_as_giving(
    builder: Any, tag: str
) -> None:
    given = builder.provide([Effect.model_validate(EFFECTS[tag])], "peasants-quest")
    assert {key.kind for key in given} <= KEYS_FOR_ROLE[EFFECT_ROLES[tag]]


@pytest.mark.parametrize(
    ("tag", "kinds"),
    [
        ("giveItem", {"item"}),
        ("setFlag", {"flag"}),
        ("move", {"place"}),
        ("openRoute", {"place"}),
        ("playScene", {"scene"}),
        ("advanceQuest", {"quest", "stage", "complete"}),
        ("takeItem", set()),
        ("say", set()),
    ],
)
def test_the_effects_that_give_keys_do(builder: Any, tag: str, kinds: set[str]) -> None:
    given = builder.provide([Effect.model_validate(EFFECTS[tag])], "peasants-quest")
    assert {key.kind for key in given} == kinds


def test_a_combat_continuation_scene_is_given(builder: Any) -> None:
    effect = Effect.model_validate(
        {"startCombat": {"against": ["gorm"], "onWin": "victory"}}
    )
    given = builder.provide([effect], "peasants-quest")
    assert [key.id for key in given] == ["scene:peasants-quest:victory"]


# ── Missing keys ──────────────────────────────────────────────────────────────


def test_a_key_something_gives_is_fine(tmp_path: Path) -> None:
    analysis = read(tmp_path, **gated_scene({"hasItem": {"item": "gold"}}))
    assert messages(analysis, "missing-key") == []


def test_a_key_nothing_gives_is_a_warning_in_plain_words(tmp_path: Path) -> None:
    analysis = read(tmp_path, **gated_scene({"hasItem": {"item": "locket"}}))
    [message] = messages(analysis, "missing-key")
    assert message == (
        "the scene `ferry` requires Locket; nothing in this game gives it"
    )
    [finding] = analysis.findings
    assert (finding.severity, finding.collection, finding.object_id) == (
        "warning",
        "scenes",
        "ferry",
    )


def test_a_flag_nothing_sets_is_missing(tmp_path: Path) -> None:
    analysis = read(
        tmp_path,
        **gated_scene({"flag": {"entity": "player", "flag": "paid"}}),
    )
    [message] = messages(analysis, "missing-key")
    assert "the `paid` flag; nothing in this game sets it" in message


def test_an_item_that_lies_in_a_place_is_given_there(tmp_path: Path) -> None:
    world = gated_scene({"hasItem": {"item": "locket"}})
    world["locations"][0]["entities"] = ["locket"]
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_an_item_somebody_carries_is_given(tmp_path: Path) -> None:
    world = gated_scene({"hasItem": {"item": "locket"}})
    world["entities"].append(
        {
            "id": "abbess",
            "kind": "actor",
            "name": "The Abbess",
            "inventory": [{"item": "locket"}],
        }
    )
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_a_scene_effect_can_give_the_key(tmp_path: Path) -> None:
    world = gated_scene({"hasItem": {"item": "locket"}})
    world["scenes"].append(
        {
            "id": "pray",
            "say": ["You pray."],
            "effects": [{"giveItem": {"item": "locket"}}],
        }
    )
    world["locations"][0]["onArrive"] = "pray"
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_any_is_a_way_through_when_one_alternative_exists(tmp_path: Path) -> None:
    world = gated_scene(
        {"any": [{"hasItem": {"item": "locket"}}, {"hasItem": {"item": "gold"}}]}
    )
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_any_is_a_problem_when_every_alternative_is(tmp_path: Path) -> None:
    world = gated_scene(
        {
            "any": [
                {"hasItem": {"item": "locket"}},
                {"flag": {"entity": "player", "flag": "paid"}},
            ]
        }
    )
    assert len(messages(read(tmp_path, **world), "missing-key")) == 2


def test_not_asks_for_nothing(tmp_path: Path) -> None:
    world = gated_scene({"not": {"hasItem": {"item": "locket"}}})
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_a_flag_that_must_be_false_asks_for_nothing(tmp_path: Path) -> None:
    world = gated_scene({"flag": {"entity": "player", "flag": "paid", "is": False}})
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_an_expression_is_said_out_loud_not_guessed(tmp_path: Path) -> None:
    waiting: dict[str, Any] = {
        **ERRAND,
        "stages": [{**ERRAND["stages"][0], "complete": [{"expr": "world.day > 3"}]}],
    }
    analysis = read(
        tmp_path,
        game={"quests": ["errand"], "winConditions": [{"questComplete": "errand"}]},
        quests=[waiting],
    )
    assert messages(analysis, "missing-key") == []
    said = render_text(analysis)
    assert "depends on `world.day > 3` is true" in said
    assert "depends on" in json.dumps(analysis.record())


def test_a_condition_the_goal_cannot_meet_is_reported_on_the_goal(
    tmp_path: Path,
) -> None:
    analysis = read(
        tmp_path,
        game={"winConditions": [{"hasItem": {"item": "locket"}}]},
        entities=[LOCKET],
    )
    [message] = messages(analysis, "missing-key")
    assert message.startswith("winning the game requires Locket")
    assert analysis.findings[0].collection == "game"


def test_a_goal_from_win_conditions_is_the_chart_root(tmp_path: Path) -> None:
    analysis = read(tmp_path)
    tree = analysis.tree()
    assert tree is not None and tree.kind == "goal"
    assert "being at The Castle" in render_text(analysis)


# ── Deadlocks ─────────────────────────────────────────────────────────────────


def chapel(*, second_way: bool = False) -> dict[str, Any]:
    """The locket is in a chapel that only opens for the locket.

    Parameters
    ----------
    second_way : bool
        Whether the chapel also has a door that needs nothing.

    Returns
    -------
    dict
        A world to pass to `read`.
    """
    exits = [
        {"to": "castle", "route": "road"},
        {"to": "chapel", "when": {"hasItem": {"item": "locket"}}},
    ]
    if second_way:
        exits.append({"to": "chapel"})
    return {
        "entities": [LOCKET],
        "locations": [
            {"id": "home", "name": "Home", "exits": exits},
            {"id": "castle", "name": "The Castle"},
            {"id": "chapel", "name": "The Chapel", "entities": ["locket"]},
        ],
    }


def test_a_locket_in_a_chapel_that_needs_the_locket_is_a_deadlock(
    tmp_path: Path,
) -> None:
    analysis = read(tmp_path, **chapel())
    [message] = messages(analysis, "deadlock")
    assert "Locket" in message and "The Chapel" in message
    [finding] = [one for one in analysis.findings if one.kind == "deadlock"]
    assert finding.severity == "error"


def test_the_deadlock_reaches_the_validator_as_an_error(tmp_path: Path) -> None:
    game_pack(tmp_path, world=_with_hero(chapel()))
    report = validate_paths(tmp_path / "tiny")
    assert not report.ok
    assert any("can never be had" in problem.message for problem in report.errors)


def test_a_second_way_in_means_no_deadlock(tmp_path: Path) -> None:
    analysis = read(tmp_path, **chapel(second_way=True))
    assert messages(analysis, "deadlock") == []


def test_a_key_given_by_something_else_breaks_the_deadlock(tmp_path: Path) -> None:
    world = chapel()
    world["scenes"] = [
        {
            "id": "gift",
            "say": ["A gift."],
            "effects": [{"giveItem": {"item": "locket"}}],
        }
    ]
    world["locations"][0]["onArrive"] = "gift"
    assert messages(read(tmp_path, **world), "deadlock") == []


def test_a_key_nobody_gives_is_missing_not_deadlocked(tmp_path: Path) -> None:
    analysis = read(tmp_path, **gated_scene({"hasItem": {"item": "locket"}}))
    assert messages(analysis, "deadlock") == []


def test_a_deadlock_on_the_way_to_the_goal_is_drawn(tmp_path: Path) -> None:
    analysis = read(
        tmp_path,
        game={"winConditions": [{"atLocation": {"location": "chapel"}}]},
        **chapel(),
    )
    assert analysis.deadlocked
    assert "DEADLOCK" in render_text(analysis)


# ── Dead ends ─────────────────────────────────────────────────────────────────


def setting_scene() -> dict[str, Any]:
    """A scene that sets a flag, at the start.

    Returns
    -------
    dict
        A world to pass to `read`.
    """
    return {
        "scenes": [
            {
                "id": "greet",
                "say": ["Hello."],
                "effects": [{"setFlag": {"entity": "player", "flag": "met-abbess"}}],
            }
        ],
        "locations": [
            {
                "id": "home",
                "name": "Home",
                "onArrive": "greet",
                "exits": [{"to": "castle", "route": "road"}],
            },
            {"id": "castle", "name": "The Castle"},
        ],
    }


def test_a_flag_nothing_checks_is_a_note(tmp_path: Path) -> None:
    analysis = read(tmp_path, **setting_scene())
    [message] = messages(analysis, "dead-end")
    assert "met-abbess" in message and "nothing checks it" in message
    assert analysis.findings[0].severity == "note"


def test_a_flag_that_is_checked_is_not_a_dead_end(tmp_path: Path) -> None:
    world = setting_scene()
    world["scenes"].append(
        {
            "id": "later",
            "say": ["Later."],
            "when": {"flag": {"entity": "player", "flag": "met-abbess"}},
        }
    )
    assert messages(read(tmp_path, **world), "dead-end") == []


def test_a_flag_checked_only_under_not_still_counts_as_checked(
    tmp_path: Path,
) -> None:
    world = setting_scene()
    world["scenes"].append(
        {
            "id": "later",
            "say": ["Later."],
            "when": {"not": {"flag": {"entity": "player", "flag": "met-abbess"}}},
        }
    )
    assert messages(read(tmp_path, **world), "dead-end") == []


def test_a_flag_an_expression_mentions_counts_as_checked(tmp_path: Path) -> None:
    world = setting_scene()
    world["scenes"].append(
        {
            "id": "later",
            "say": ["Later."],
            "when": {"expr": "'met-abbess' in player.flags"},
        }
    )
    assert messages(read(tmp_path, **world), "dead-end") == []


def test_an_item_nothing_asks_for_is_not_a_dead_end(tmp_path: Path) -> None:
    world = gated_scene({"hasItem": {"item": "gold"}})
    world["scenes"][0]["effects"] = [{"giveItem": {"item": "locket"}}]
    assert messages(read(tmp_path, **world), "dead-end") == []


# ── Quests ────────────────────────────────────────────────────────────────────


def test_a_quest_stage_is_a_key(tmp_path: Path) -> None:
    analysis = read(
        tmp_path,
        game={"quests": ["errand"], "winConditions": [{"questComplete": "errand"}]},
        quests=[ERRAND],
    )
    assert messages(analysis, "missing-key") == []
    assert "An Errand complete" in render_text(analysis)


def test_a_stage_that_does_not_exist_is_missing(tmp_path: Path) -> None:
    world = gated_scene({"questStage": {"quest": "errand", "stage": "nope"}})
    world["quests"] = [ERRAND]
    [message] = messages(read(tmp_path, **world), "missing-key")
    assert "An Errand at the `nope` stage" in message


# ── The shipped game, and the surfaces ────────────────────────────────────────


def test_peasants_quest_charts_cleanly() -> None:
    project = Project.open(PACKS / "games" / "peasants-quest", PACKS)
    analysis = analyze_project(project)
    assert not [one for one in analysis.findings if one.severity == "error"]
    text = render_text(analysis)
    assert text.startswith("GOAL  win the game")
    assert "The King's Summons complete" in text
    assert "MISSING" not in text
    assert validate_paths(PACKS).ok


def test_the_shipped_goal_can_be_reached_by_the_reading() -> None:
    """The reading is optimistic, so a game that is winnable must read as so."""
    library = load_library(PACKS)
    analysis = analyze(library, library.pack("peasants-quest"))
    goal = analysis.by_id["goal"]
    assert goal.needs is not None and goal.needs.met(analysis.achieved)


def test_the_record_is_json_safe_and_complete(tmp_path: Path) -> None:
    analysis = read(tmp_path, **chapel())
    record = json.loads(json.dumps(analysis.record()))
    assert record["pack"] == "tiny"
    assert record["tree"]["kind"] == "goal"
    assert {"id", "label", "kind", "status", "notes"} <= set(record["nodes"][0])
    assert all({"from", "to"} <= set(edge) for edge in record["edges"])
    assert record["problems"][0]["kind"] in {"deadlock", "missing-key", "dead-end"}


def test_a_library_pack_has_nothing_to_chart() -> None:
    library = load_library(PACKS)
    analysis = analyze(library, library.pack("fantasy.core"))
    assert analysis.goal is None and analysis.findings == ()
    assert "not a game" in render_text(analysis)


def test_the_shipped_packs_raise_no_dependency_errors() -> None:
    report = validate_paths(PACKS)
    assert not [p for p in report.problems if p.severity is Severity.ERROR]


def test_the_cli_prints_the_tree(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "story",
            "chart",
            str(PACKS / "games" / "peasants-quest"),
            "--packs",
            str(PACKS),
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("GOAL  win the game")
    assert "└─" in out


def test_the_cli_prints_mermaid(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "story",
            "chart",
            str(PACKS / "games" / "peasants-quest"),
            "--packs",
            str(PACKS),
            "--mermaid",
        ]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("flowchart LR")
    assert "-->" in out


def test_the_cli_says_so_when_a_pack_will_not_open(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["story", "chart", str(tmp_path / "nowhere")]) == 1
    assert "error" in capsys.readouterr().err


def test_mermaid_marks_missing_keys(tmp_path: Path) -> None:
    analysis = read(
        tmp_path,
        game={"winConditions": [{"hasItem": {"item": "locket"}}]},
        entities=[LOCKET],
    )
    source = render_mermaid(analysis)
    assert "classDef bad" in source and "Locket" in source


def test_a_bug_in_the_reading_is_a_note_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The problem list must survive the analysis falling over."""
    from mace.content.validation import validate_library
    from mace.wizard import dependencies

    def broken(*_: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(dependencies, "analyze", broken)
    report = validate_library(load_library(Path("packs")))
    notes = [p for p in report.problems if "dependency check" in p.message]
    assert notes and all(p.severity is Severity.NOTE for p in notes)


def test_a_menu_scene_hidden_until_a_key_nothing_gives_is_a_warning(
    tmp_path: Path,
) -> None:
    world = gated_scene(None)
    world["scenes"][0]["prompt"] = "Hail the ferry"
    world["scenes"][0]["visible"] = [{"hasItem": {"item": "locket"}}]
    [message] = messages(read(tmp_path, **world), "missing-key")
    assert "requires Locket; nothing in this game gives it" in message


def test_a_menu_scene_hidden_until_a_key_something_gives_is_fine(
    tmp_path: Path,
) -> None:
    world = gated_scene(None)
    world["scenes"][0]["prompt"] = "Hail the ferry"
    world["scenes"][0]["visible"] = [{"hasItem": {"item": "gold"}}]
    assert messages(read(tmp_path, **world), "missing-key") == []


def test_a_scene_played_condition_is_satisfied_by_reaching_the_scene(
    tmp_path: Path,
) -> None:
    world = gated_scene({"scenePlayed": "pray"})
    world["scenes"].append({"id": "pray", "say": ["You pray."]})
    world["locations"][0]["onArrive"] = "pray"
    assert messages(read(tmp_path, **world), "missing-key") == []
