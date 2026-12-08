"""Story rules: menu visibility, quest deadlines, waiting, names, openings.

Small games written inline, played through the same `begin`/`step` loop a
front-end uses.
"""

from pathlib import Path
from typing import Any

from conftest import game_pack
from mace.content import Library, load_library
from mace.engine.actions import Choose
from mace.engine.step import StepResult, begin, step


def story_pack(
    tmp_path: Path,
    scenes: list[dict[str, Any]],
    *,
    game: dict[str, Any] | None = None,
    **world: Any,
) -> Library:
    """A game whose home location offers the given scenes.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.
    scenes : list of dict
        The scenes; each is offered at home.
    game : dict or None
        Overrides for the game manifest.
    **world
        Overrides for the other content collections.

    Returns
    -------
    Library
        The loaded pack.
    """
    game_pack(
        tmp_path,
        game=game,
        world={
            "scenes": scenes,
            "locations": [
                {
                    "id": "home",
                    "name": "Home",
                    "scenes": [scene["id"] for scene in scenes if scene.get("prompt")],
                    "exits": [{"to": "castle", "route": "road"}],
                },
                {"id": "castle", "name": "The Castle"},
            ],
            **world,
        },
    )
    return load_library(tmp_path / "tiny")


def prompts(result: StepResult) -> list[str]:
    """The prompts currently on offer.

    Parameters
    ----------
    result : StepResult
        A step's result.

    Returns
    -------
    list of str
        Option prompts, in order.
    """
    assert result.state.pending is not None
    return [option.prompt for option in result.state.pending.options]


def pick(result: StepResult, prompt: str, library: Library) -> StepResult:
    """Choose an option by its prompt.

    Parameters
    ----------
    result : StepResult
        The result whose menu to choose from.
    prompt : str
        The option's prompt.
    library : Library
        The content.

    Returns
    -------
    StepResult
        What happened.
    """
    return step(result.state, Choose(prompts(result).index(prompt)), library)


def said(result: StepResult) -> list[str]:
    """Every line narrated by a step.

    Parameters
    ----------
    result : StepResult
        A step's result.

    Returns
    -------
    list of str
        The lines.
    """
    return [e.payload()["text"] for e in result.events if e.kind == "narrate"]


HEARD = {"flag": {"entity": "player", "flag": "heard"}}
HEAR = {"setFlag": {"entity": "player", "flag": "heard"}}


# ── Menu scenes that hide themselves ──────────────────────────────────────────


def test_a_scene_with_visible_conditions_appears_once_they_hold(
    tmp_path: Path,
) -> None:
    library = story_pack(
        tmp_path,
        [
            {"id": "hear", "prompt": "Listen", "effects": [HEAR]},
            {
                "id": "ask",
                "prompt": "Ask about the bell",
                "visible": [HEARD],
                "say": ["It rings by itself."],
            },
        ],
    )
    result = begin(library, "tiny")
    assert "Ask about the bell" not in prompts(result)
    result = pick(result, "Listen", library)
    assert "Ask about the bell" in prompts(result)


def test_a_failing_when_still_offers_the_scene_and_plays_its_else(
    tmp_path: Path,
) -> None:
    library = story_pack(
        tmp_path,
        [
            {
                "id": "gate",
                "prompt": "Knock",
                "when": [HEARD],
                "say": ["It opens."],
                "else": "shut",
            },
            {"id": "shut", "say": ["Nobody answers."]},
        ],
    )
    result = begin(library, "tiny")
    assert "Knock" in prompts(result)
    assert "Nobody answers." in said(pick(result, "Knock", library))


# ── Quest stage deadlines ─────────────────────────────────────────────────────

RUSH = {
    "id": "rush",
    "name": "Rush",
    "stages": [
        {
            "id": "first",
            "journal": "Hurry.",
            "complete": [{"flag": {"entity": "player", "flag": "done"}}],
            "deadlineTicks": 4,
        },
        {
            "id": "second",
            "journal": "Carry on.",
            "complete": [{"flag": {"entity": "player", "flag": "never"}}],
        },
    ],
    "onFail": [{"setFlag": {"entity": "player", "flag": "too-late"}}],
}


def waiting_pack(tmp_path: Path, **game: Any) -> Library:
    """A game with a quest on a four-tick stage and scenes to dawdle or finish.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.
    **game
        Overrides for the game manifest.

    Returns
    -------
    Library
        The loaded pack.
    """
    return story_pack(
        tmp_path,
        [
            {
                "id": "dawdle",
                "prompt": "Dawdle",
                "effects": [{"advanceTime": {"ticks": 3}}],
            },
            {
                "id": "finish",
                "prompt": "Finish",
                "effects": [{"setFlag": {"entity": "player", "flag": "done"}}],
            },
        ],
        game={"quests": ["rush"], **game},
        quests=[RUSH],
    )


def quest_status(result: StepResult) -> str:
    """The status of the `rush` quest.

    Parameters
    ----------
    result : StepResult
        A step's result.

    Returns
    -------
    str
        `active`, `complete`, or `failed`.
    """
    return result.state.quests["tiny:rush"].status.value


def test_a_stage_deadline_fails_the_quest_once_the_stage_has_run_out(
    tmp_path: Path,
) -> None:
    library = waiting_pack(tmp_path)
    result = begin(library, "tiny")
    result = pick(result, "Dawdle", library)
    assert quest_status(result) == "active"  # three of four ticks
    result = pick(result, "Dawdle", library)
    assert quest_status(result) == "failed"
    assert "too-late" in result.state.protagonist.flags


def test_a_stage_finished_in_time_does_not_fail(tmp_path: Path) -> None:
    library = waiting_pack(tmp_path)
    result = begin(library, "tiny")
    result = pick(result, "Dawdle", library)
    result = pick(result, "Finish", library)
    assert quest_status(result) == "active"
    assert result.state.quests["tiny:rush"].stage == "second"
    result = pick(result, "Dawdle", library)
    result = pick(result, "Dawdle", library)
    assert quest_status(result) == "active"  # `second` has no deadline


def test_the_deadline_counts_from_when_the_stage_became_current(
    tmp_path: Path,
) -> None:
    library = waiting_pack(tmp_path)
    result = begin(library, "tiny")
    result = pick(result, "Dawdle", library)
    result = pick(result, "Finish", library)
    entered = result.state.quests["tiny:rush"].stage_entered_tick
    assert entered == result.state.tick


# ── Wait until ────────────────────────────────────────────────────────────────


def clock_after(tmp_path: Path, until: Any, start_tick: int) -> int:
    """The tick the clock reads after a scene waits `until`.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.
    until : object
        The `until` body.
    start_tick : int
        Where the game opens.

    Returns
    -------
    int
        The tick afterward.
    """
    library = story_pack(
        tmp_path,
        [
            {
                "id": "wait",
                "prompt": "Wait",
                "effects": [{"advanceTime": {"until": until}}],
            }
        ],
        game={"world": {"startTick": start_tick}},
    )
    result = begin(library, "tiny")
    return pick(result, "Wait", library).state.tick


def test_waiting_until_night_stops_at_the_start_of_night(tmp_path: Path) -> None:
    # Standard year: night begins on tick 40 of 48 (in spring).
    assert clock_after(tmp_path, {"dayPart": ["night"]}, 14) == 40


def test_a_single_day_part_may_be_written_bare(tmp_path: Path) -> None:
    assert clock_after(tmp_path, {"dayPart": "night"}, 14) == 40


def test_waiting_from_inside_the_part_waits_for_its_next_start(
    tmp_path: Path,
) -> None:
    # Tick 42 is night already; the next night begins a day after tick 40.
    assert clock_after(tmp_path, {"dayPart": ["night"]}, 42) == 88


def test_a_wait_is_capped_at_one_day(tmp_path: Path) -> None:
    every = ["dawn", "day", "dusk", "night"]
    assert clock_after(tmp_path, {"dayPart": every}, 14) == 14 + 48
    assert clock_after(tmp_path / "x", {"dayPart": ["no-such-part"]}, 14) == 14 + 48


def test_waiting_until_a_season_stops_at_its_first_tick(tmp_path: Path) -> None:
    assert clock_after(tmp_path, {"season": ["summer"]}, 0) == 30 * 48


def test_advance_time_needs_exactly_one_of_ticks_and_until() -> None:
    import pytest

    from mace.model import Effect

    with pytest.raises(ValueError, match="exactly one"):
        Effect.model_validate({"advanceTime": {}})
    with pytest.raises(ValueError, match="exactly one"):
        Effect.model_validate(
            {"advanceTime": {"ticks": 2, "until": {"dayPart": "night"}}}
        )
    with pytest.raises(ValueError, match="exactly one"):
        Effect.model_validate(
            {"advanceTime": {"until": {"dayPart": "night", "season": "winter"}}}
        )


# ── Renaming ──────────────────────────────────────────────────────────────────


def test_set_name_changes_what_the_player_is_called(tmp_path: Path) -> None:
    from mace.session.view import view

    library = story_pack(
        tmp_path,
        [
            {
                "id": "reveal",
                "prompt": "Remember",
                "effects": [{"setName": {"name": "Edran"}}],
            }
        ],
    )
    result = begin(library, "tiny")
    assert view(library, result.state).sheet.name == "Hero"
    result = pick(result, "Remember", library)
    assert view(library, result.state).sheet.name == "Edran"
    assert result.state.protagonist.display_name == "Edran"
    # Content is untouched: a second playthrough still meets the Hero.
    again = begin(library, "tiny")
    assert view(library, again.state).sheet.name == "Hero"


def test_a_rename_survives_save_and_resume(tmp_path: Path) -> None:
    from mace.session import Session
    from mace.session.saves import Save, resume

    library = story_pack(
        tmp_path,
        [
            {
                "id": "reveal",
                "prompt": "Remember",
                "effects": [{"setName": {"name": "Edran"}}],
            }
        ],
    )
    session = Session.begin(library, "tiny")
    session.perform(Choose(0))
    resumed, _ = resume(Save.of(session), library)
    assert resumed.state.protagonist.display_name == "Edran"
    assert resumed.view().sheet.name == "Edran"


def test_a_renamed_fighter_is_called_by_the_new_name_in_combat(
    tmp_path: Path,
) -> None:
    from mace.engine.combat.roster import Fighter
    from mace.engine.step import context_for

    library = story_pack(
        tmp_path,
        [{"id": "x", "prompt": "X", "effects": [{"setName": {"name": "Edran"}}]}],
    )
    state = begin(library, "tiny").state
    player = state.protagonist
    context = context_for(library, state)
    fighter = Fighter(
        combatant=None,  # type: ignore[arg-type]
        state=player,
        definition=context.definition(player),
        profile=None,
    )
    assert fighter.name == "Hero"
    player.display_name = "Edran"
    assert fighter.name == "Edran"


# ── Opening scene ─────────────────────────────────────────────────────────────

OPENING_SCENES = [
    {"id": "awake", "say": ["You wake."]},
    {"id": "soldier-wakes", "say": ["You wake, soldier."]},
    {"id": "look", "prompt": "Look about", "say": ["Hm."]},
]


def test_the_opening_scene_plays_after_the_introduction_before_the_menu(
    tmp_path: Path,
) -> None:
    library = story_pack(
        tmp_path,
        OPENING_SCENES,
        game={"introduction": ["Long ago."], "openingScene": "awake"},
    )
    result = begin(library, "tiny")
    lines = said(result)
    assert lines.index("Long ago.") < lines.index("You wake.")
    assert "tiny:awake" in result.state.played
    assert "Look about" in prompts(result)
    # Once: going on and coming back does not replay it.
    assert "You wake." not in said(pick(result, "Look about", library))


def test_a_backgrounds_opening_scene_wins_over_the_games(tmp_path: Path) -> None:
    from mace.engine.creation import Character

    library = story_pack(
        tmp_path,
        OPENING_SCENES,
        game={
            "openingScene": "awake",
            "player": {
                "entity": "hero",
                "startLocation": "home",
                "backgrounds": ["soldier"],
            },
        },
        backgrounds=[
            {"id": "soldier", "name": "Soldier", "openingScene": "soldier-wakes"}
        ],
    )
    plain = said(begin(library, "tiny"))
    assert "You wake." in plain
    chosen = said(begin(library, "tiny", character=Character("soldier")))
    assert "You wake, soldier." in chosen
    assert "You wake." not in chosen


# ── scenePlayed ───────────────────────────────────────────────────────────────


def test_scene_played_is_true_once_the_scene_has_played(tmp_path: Path) -> None:
    library = story_pack(
        tmp_path,
        [
            {"id": "hear", "prompt": "Listen", "say": ["A bell."]},
            {
                "id": "ask",
                "prompt": "Ask about the bell",
                "visible": [{"scenePlayed": "hear"}],
                "say": ["It rings by itself."],
            },
        ],
    )
    result = begin(library, "tiny")
    assert "Ask about the bell" not in prompts(result)
    result = pick(result, "Listen", library)
    assert "Ask about the bell" in prompts(result)


def test_a_scene_that_fell_through_to_its_else_has_not_played(
    tmp_path: Path,
) -> None:
    library = story_pack(
        tmp_path,
        [
            {
                "id": "gate",
                "prompt": "Knock",
                "when": [HEARD],
                "say": ["It opens."],
                "else": "shut",
            },
            {"id": "shut", "say": ["Nobody answers."]},
            {
                "id": "after",
                "prompt": "Mention the knock",
                "visible": [{"scenePlayed": "gate"}],
            },
        ],
    )
    result = pick(begin(library, "tiny"), "Knock", library)
    assert "Mention the knock" not in prompts(result)


# ── Rehearsal setup ───────────────────────────────────────────────────────────

CHAPTER_NINE: list[dict[str, Any]] = [
    {"raiseMax": {"stat": "hitpoints", "amount": 30}},
    {"setStat": {"stat": "hitpoints", "value": 45}},
    {"setVar": {"name": "chapter", "value": 9}},
    {"setName": {"name": "Edran"}},
]


def test_a_setup_may_start_the_hero_at_late_game_strength(tmp_path: Path) -> None:
    from mace.session import Session

    library = story_pack(tmp_path, [])
    session = Session.begin(library, "tiny", setup=CHAPTER_NINE)
    hero = session.state.protagonist
    assert hero.pools["hitpoints"] == 45
    assert hero.stat_caps["hitpoints"] == 30
    assert session.state.variables["chapter"] == 9
    assert hero.display_name == "Edran"


def test_the_widened_setup_is_still_quiet_and_does_not_disturb_the_dice(
    tmp_path: Path,
) -> None:
    from mace.session import Session

    library = story_pack(tmp_path, [])
    plain = Session.begin(library, "tiny", seed="s")
    rehearsed = Session.begin(library, "tiny", seed="s", setup=CHAPTER_NINE)
    assert [e.record() for e in rehearsed.events] == [e.record() for e in plain.events]
    assert rehearsed.state.tick == plain.state.tick
    assert rehearsed.state.rng.snapshot() == plain.state.rng.snapshot()


def test_a_setup_still_refuses_what_is_not_state() -> None:
    import pytest

    from mace.content import ContentError
    from mace.engine.rehearsal import SETUP_TAGS, parse

    assert {"setStat", "raiseMax", "setVar", "setName"} <= SETUP_TAGS
    with pytest.raises(ContentError, match="may only use"):
        parse([{"advanceTime": {"ticks": 3}}])
    with pytest.raises(ContentError, match="may only use"):
        parse([{"say": "Hello."}])
