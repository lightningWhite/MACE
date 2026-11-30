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
