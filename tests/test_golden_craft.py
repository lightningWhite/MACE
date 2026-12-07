"""Golden replay for crafting: a seed and an action log, and the events they make.

The same contract as `test_golden_replay`, for a recording whose pack lives
under `tests/` because it is a fixture, not a game: `tests/golden_craft/
spear-test` discovers a crude spear by trying things and then Makes it again.

    MACE_UPDATE_GOLDEN=1 pytest tests/test_golden_craft.py

If a change legitimately alters the recording, regenerate it and say so in the
commit message.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from mace.content import Library, load_library
from test_golden_replay import pack_versions, replay

REPO_ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent / "golden_craft"


def recordings() -> list[Path]:
    """Every crafting recording.

    Returns
    -------
    list of Path
        Sorted paths.
    """
    return sorted(HERE.glob("*.json"))


def fixture_library() -> Library:
    """The test pack and the core library it stands on.

    Returns
    -------
    Library
        The loaded packs.
    """
    return load_library(REPO_ROOT / "packs" / "mace.core", HERE / "spear-test")


@pytest.mark.parametrize("path", recordings(), ids=lambda p: p.stem)
def test_replay_matches_the_recording(path: Path) -> None:
    recording = json.loads(path.read_text())
    library = fixture_library()
    actual = replay(library, recording)
    versions = pack_versions(library.reachable(recording["pack"]))

    if os.environ.get("MACE_UPDATE_GOLDEN"):  # pragma: no cover — a tool, not a test
        recording["packs"] = versions
        recording["stream"] = actual
        path.write_text(json.dumps(recording, indent=2) + "\n")
        pytest.skip(f"regenerated {path.name}")

    assert versions == recording["packs"]
    assert actual == recording["stream"], (
        f"{path.name} replayed differently. If the change is intended, "
        "regenerate with MACE_UPDATE_GOLDEN=1 and say so in the commit message."
    )


def test_the_recording_discovers_a_recipe_and_then_makes_it() -> None:
    recording = json.loads(recordings()[0].read_text())
    events: list[dict[str, Any]] = [
        event for step in recording["stream"] for event in step["events"]
    ]
    made = [event for event in events if event["kind"] == "craft.made"]
    assert [one["firstTime"] for one in made] == [True, False, False]
    assert any(event["kind"] == "recipe.learned" for event in events)
    assert any(event["kind"] == "craft.failed" for event in events)
    assert any(event["kind"] == "craft.refused" for event in events)
    # Three flint shards and two obsidian blades: the first make remembers the
    # obsidian it was worked out with although there is more flint, and the
    # next one falls back to flint once the obsidian has run out.
    assert made[0]["used"][1]["item"] == "spear-test:obsidian-blade"
    assert made[1]["used"][1]["item"] == "spear-test:obsidian-blade"
    assert made[2]["used"][1]["item"] == "spear-test:flint-shard"


def test_replaying_twice_gives_the_same_answer() -> None:
    recording = json.loads(recordings()[0].read_text())
    library = fixture_library()
    assert replay(library, recording) == replay(library, recording)
