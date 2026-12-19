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
    """The test packs and the core library they stand on.

    Returns
    -------
    Library
        The loaded packs.
    """
    return load_library(
        REPO_ROOT / "packs" / "mace.core",
        HERE / "spear-test",
        HERE / "fire-test",
        HERE / "trying-test",
        HERE / "feedback-test",
        HERE / "choice-test",
        HERE / "shelter-test",
        HERE / "rest-test",
        HERE / "needs-test",
    )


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
    recording = json.loads((HERE / "discover-and-make-a-spear.json").read_text())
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
    # The stone is the part that is used, so it is listed first.
    assert made[0]["used"][0]["item"] == "spear-test:obsidian-blade"
    assert made[1]["used"][0]["item"] == "spear-test:obsidian-blade"
    assert made[2]["used"][0]["item"] == "spear-test:flint-shard"


def test_replaying_twice_gives_the_same_answer() -> None:
    recording = json.loads((HERE / "discover-and-make-a-spear.json").read_text())
    library = fixture_library()
    assert replay(library, recording) == replay(library, recording)


def test_the_fire_recording_lights_burns_down_rekindles_and_douses() -> None:
    recording = json.loads((HERE / "light-rekindle-and-douse.json").read_text())
    events: list[dict[str, Any]] = [
        event for step in recording["stream"] for event in step["events"]
    ]
    kinds = [event["kind"] for event in events]
    refusals = [e["reason"] for e in events if e["kind"] == "craft.refused"]
    # The fish with nothing to use on it: no verb to refuse, a nudge toward the fire.
    first = next(e for e in events if e["kind"] == "craft.failed")
    assert first["using"] == [] and first["warmth"] == {
        "kind": "closer",
        "part": "a fire",
    }
    assert len(refusals) == 1
    made = [e for e in events if e["kind"] == "craft.made"]
    assert [e["recipe"] for e in made] == [
        "fire-test:campfire",
        "fire-test:cook-fish",
        "fire-test:rekindle",
        "fire-test:campfire",
    ]
    assert made[2]["used"][1] == {"item": "fire-test:embers", "qty": 1}
    assert [e["becomes"] for e in events if e["kind"] == "entity.expired"] == [
        "fire-test:embers",
        "fire-test:embers",
    ]
    assert kinds.count("item.wornOut") == 1
    # Rain arrives at camp while the player is at the cove: the fire there is
    # doused, out of sight and so unnarrated, and the roofed one is not.
    doused = [
        e
        for e in events
        if e["kind"] == "entity.placed" and e["entity"] == "fire-test:doused-fire"
    ]
    assert [e["at"] for e in doused] == ["fire-test:camp"]
    assert not any("Rain hisses" in (e.get("text") or "") for e in events)
    assert [e["why"] for e in events if e["kind"] == "entity.removed"] == [
        "consumed",
        "replaced",
    ]
    assert refusals[-1] == "You can't make anything with the Doused Fire."


def stream_events(name: str) -> list[dict[str, Any]]:
    recording = json.loads((HERE / f"{name}.json").read_text())
    return [event for step in recording["stream"] for event in step["events"]]


def test_strict_think_only_ever_counts() -> None:
    thoughts = [
        e for e in stream_events("think-strict") if e["kind"] == "craft.thought"
    ]
    assert thoughts == [
        {"kind": "craft.thought", "count": 4},
        {"kind": "craft.thought", "count": 4},
        {"kind": "craft.thought", "count": 4},
        {"kind": "craft.thought", "count": 3},
    ]


def test_guided_think_names_a_part_then_hints_and_starts_again_after_a_make() -> None:
    thoughts = [
        e
        for e in stream_events("think-guided-and-open")
        if e["kind"] == "craft.thought"
    ]
    assert [(e["count"], e.get("part"), e.get("hintFrom")) for e in thoughts] == [
        (4, None, None),
        (4, "trying-test:stick", None),
        (4, "trying-test:stick", "recipe"),
        (4, "trying-test:stick", "recipe"),
        (3, None, None),
        (3, "trying-test:vine", None),
        (3, "trying-test:vine", "verb"),
        (3, "trying-test:vine", "verb"),
    ]
    events = stream_events("think-guided-and-open")
    learned = [e["recipe"] for e in events if e["kind"] == "recipe.learned"]
    assert learned == ["trying-test:crude-spear", "trying-test:roast-fish"]
    assert thoughts[2]["hint"] == "You could bind something with it."
    assert thoughts[6]["hint"] == "Bind them together"


def test_the_trying_recording_walks_the_answer_order() -> None:
    events = stream_events("wrong-guesses-near-misses-and-fallbacks")
    refusals = [e["reason"] for e in events if e["kind"] == "craft.refused"]
    assert refusals == [
        "You've tried that already.",
        "You've tried that already.",
        "You've tried that already.",
        "You'll need more Reeds than that (2).",
    ]
    failed = [e for e in events if e["kind"] == "craft.failed"]
    # Nothing matched, two near misses, two fallbacks, a lost roll, a wrong moment.
    assert [e.get("recipe") for e in failed] == [
        None,
        None,
        None,
        None,
        None,
        "trying-test:snare",
        "trying-test:thatch",
    ]
    assert [e["made"][0]["item"] for e in failed if "made" in e] == [
        "trying-test:stone-chips",
        "trying-test:charred-mess",
    ]
    made = [e["recipe"] for e in events if e["kind"] == "craft.made"]
    assert made == [
        "trying-test:roast-fish",
        "trying-test:snare",
        "trying-test:snare",
        "trying-test:snare",
        "trying-test:crude-spear",
    ]
    assert sum(1 for e in events if e["kind"] == "recipe.learned") == 3


def test_the_choice_recording_asks_refuses_a_short_one_and_reads_anyof() -> None:
    recording = json.loads((HERE / "choose-any-of-and-swapped.json").read_text())
    events: list[dict[str, Any]] = [
        event for step in recording["stream"] for event in step["events"]
    ]
    chooses = [e for e in events if e["kind"] == "craft.choose"]
    # Both ways are offered each time, whether the player can afford them or not.
    assert len(chooses) == 2
    assert [o["index"] for o in chooses[1]["options"]] == [0, 1]
    refused = [e["reason"] for e in events if e["kind"] == "craft.refused"]
    assert refused == ["You'll need more Pebble than that (2)."]
    # The near miss for the wrong way round answers in its own words.
    assert any("rub the flint with the grass" in (e.get("text") or "") for e in events)
    # Both kinds of tinder were picked for one part: neither is a stray thing,
    # and only the one that was needed is used up.
    made = [e for e in events if e["kind"] == "craft.made"][-1]
    assert made["recipe"] == "choice-test:smoulder"
    assert len(made["used"]) == 1


def test_the_shelter_recording_recovers_under_cover_and_hurts_under_partial_cover() -> (
    None
):
    recording = json.loads((HERE / "fire-and-lean-to-slow-the-cold.json").read_text())
    levels: list[float] = [0.0]
    damage: list[tuple[int, str]] = []
    for number, step in enumerate(recording["stream"][1:], start=1):
        for event in step["events"]:
            if event["kind"] == "stat.changed":
                damage.append((number, event["reason"]))
            if event["kind"] == "world.status":
                levels.append(event["exposure"])
    gains = [round(b - a, 4) for a, b in zip(levels, levels[1:], strict=False)]
    # Waits: 2 ticks ending at dusk (the wet hazard is gated to night, so only
    # the cold counts), 4 ending at night (both count, so more per tick), 2 by
    # the fire, 2 by the fire in the cloak, 2 under the lean-to in the cloak.
    # Actions: wait, wait, travel, wait, wear, wait, travel, wait, travel,
    # wait, take off the cloak, travel to the ashes, wait.
    dusk, night, fire, cloak, lean_to = (
        gains[i] / n for i, n in [(0, 2), (1, 4), (3, 2), (5, 2), (7, 2)]
    )
    assert dusk == pytest.approx(0.09)
    assert night == pytest.approx(0.09 * 1.125)
    # A fire keeps off 0.8 of the cold and the rest of the cold bites less
    # than the body recovers: by the fire you warm up (docs/15, "the exposure
    # rule, generalised"). The cloak on top warms you faster, and the lean-to
    # beats the open night.
    assert fire < 0
    assert cloak < fire
    assert lean_to < night
    # The cave keeps off everything present: exposure recovers, twice over.
    assert gains[8] < 0 and gains[9] < 0 and levels[10] == 0.0
    # Nothing bit until the last stretch: no hitpoints were lost earlier.
    assert max(levels[:11]) < 0.6
    # Then the cloak is off and only embers (cold 0.1) keep anything off, so
    # 0.9 of the cold still bites: exposure climbs past the threshold, and the
    # damage is named by the hazard that contributes most, in its own words.
    assert levels[-1] > 0.6
    assert damage and {number for number, _ in damage} == {len(recording["stream"]) - 1}
    assert {reason for _, reason in damage} == {"the frost"}
