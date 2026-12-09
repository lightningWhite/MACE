"""The exposure line on the character sheet (docs/15 step 4d, "exposure line").

The sheet says how exposed the player is, which hazards bite, which way it is
going and what keeps each off. These tests pin the fields, that they come from
the engine's own functions, and that reading them changes nothing.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from mace.cli.character import against_the_weather, character_screen
from mace.content.library import Library
from mace.engine.actions import Wait
from mace.engine.environment import (
    EXPOSURE_THRESHOLD,
    exposure_band,
    exposure_status,
    exposure_trend,
)
from mace.engine.protection import HazardReading
from mace.engine.state import GameState, Outcome
from mace.engine.step import begin, step
from mace.session import Session, Sheet
from mace.session.view import view
from test_protection import pack


def sheet_of(library: Library, state: GameState) -> Sheet:
    """Project the sheet of a state.

    Parameters
    ----------
    library : Library
        The loaded pack.
    state : GameState
        The playthrough.

    Returns
    -------
    Sheet
        The projection.
    """
    return view(library, state).sheet


def test_a_fire_shows_as_protection_and_as_a_source(tmp_path: Path) -> None:
    library = pack(tmp_path, here=["fire"])
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert sheet.protection == {"cold": 0.8, "wet": 0.0, "severe": 0.0}
    assert list(sheet.protection) == ["cold", "wet", "severe"]
    assert [(h.tag, h.biting) for h in sheet.hazards] == [("cold", True)]
    assert sheet.hazards[0].kept_off == pytest.approx(0.8)
    record = sheet.record()
    assert record["shelteredBy"] == [
        {"kind": "fixture", "name": "Campfire", "protects": {"cold": 0.8}}
    ]
    assert record["hazards"] == [
        {"tag": "cold", "say": "cold", "keptOff": 0.8, "biting": True}
    ]


def test_without_a_fire_nothing_keeps_it_off(tmp_path: Path) -> None:
    library = pack(tmp_path)
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert sheet.protection == {"cold": 0.0, "wet": 0.0, "severe": 0.0}
    assert sheet.sheltered_by == ()
    assert against_the_weather(sheet)[-1] == "    Nothing here keeps it off."


def test_worn_gear_is_a_source(tmp_path: Path) -> None:
    library = pack(tmp_path, condition="drizzle", equipment={"body": "shirt"})
    record = sheet_of(library, begin(library, "tiny").state).record()
    assert record["shelteredBy"] == [
        {"kind": "worn", "name": "Shirt", "protects": {"cold": 0.5, "wet": 0.5}}
    ]
    assert record["protection"]["wet"] == 0.5
    assert [h["tag"] for h in record["hazards"]] == ["cold", "wet"]


def test_a_hazard_wholly_kept_off_is_present_but_not_biting(tmp_path: Path) -> None:
    library = pack(tmp_path, shelter=["cold"])
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert [(h.tag, h.biting) for h in sheet.hazards] == [("cold", False)]
    assert sheet.exposure_trend == "steady"


def test_indoors_there_are_no_hazards_and_everything_is_kept_off(
    tmp_path: Path,
) -> None:
    library = pack(tmp_path, condition="storm", indoors=True)
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert sheet.hazards == ()
    assert sheet.protection == {"cold": 1.0, "wet": 1.0, "severe": 1.0}
    assert [one.kind for one in sheet.sheltered_by] == ["indoors"]


def test_say_is_the_hazards_own_words_else_its_tag(tmp_path: Path) -> None:
    library = pack(
        tmp_path,
        hazards={"cold": {"say": "the cold"}, "wet": {}},
        condition="drizzle",
    )
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert [h.say for h in sheet.hazards] == ["the cold", "wet"]


def test_the_trend_words_are_the_rules(tmp_path: Path) -> None:
    rising = pack(tmp_path / "a")
    assert sheet_of(rising, begin(rising, "tiny").state).exposure_trend == "rising"
    calm = pack(tmp_path / "b", condition="clear")
    state = begin(calm, "tiny").state
    assert sheet_of(calm, state).exposure_trend == "steady"
    state.protagonist.exposure = 0.3
    assert sheet_of(calm, state).exposure_trend == "easing"


def test_a_finished_game_is_steady(tmp_path: Path) -> None:
    library = pack(tmp_path)
    state = begin(library, "tiny").state
    state.outcome = Outcome.LOST
    assert sheet_of(library, state).exposure_trend == "steady"


def test_bands_start_where_the_damage_starts() -> None:
    assert [exposure_band(x) for x in (0, 0.149, 0.15, 0.349, 0.35)] == [0, 0, 1, 1, 2]
    assert exposure_band(EXPOSURE_THRESHOLD) == 2
    assert exposure_band(EXPOSURE_THRESHOLD + 0.001) == 3
    assert [exposure_band(x) for x in (0.85, 0.851, 1.0)] == [3, 4, 4]


def test_no_intensity_means_a_biting_hazard_adds_nothing() -> None:
    biting = [HazardReading("cold", None, 1.0, 0.0, 1.0)]
    assert exposure_trend(0.4, biting, 0.0) == "steady"
    assert exposure_trend(0.4, biting, 0.5) == "rising"
    assert exposure_trend(1.0, biting, 0.5) == "rising"
    assert exposure_trend(0.4, [], 0.0) == "easing"
    # Partial protection: the gain is weighed against the recovery.
    mostly = [HazardReading("cold", None, 1.0, 0.85, 0.15)]
    assert exposure_trend(0.4, mostly, 0.5) == "easing"
    assert exposure_trend(0.0, mostly, 0.5) == "steady"
    assert exposure_trend(0.4, mostly, 1.0, relief=1.0) == "easing"
    half = [HazardReading("cold", None, 1.0, 0.5, 0.5)]
    assert exposure_trend(0.4, half, 1.0) == "easing"
    # At whole weight the recovery is gone, and the gain always wins.
    whole = [HazardReading("cold", None, 1.0, 0.0, 1.0)]
    assert exposure_trend(0.4, whole, 0.01) == "rising"


def test_the_band_and_words_are_on_the_wire(tmp_path: Path) -> None:
    library = pack(tmp_path, here=["fire"], hazards={"cold": {"say": "the cold"}})
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.7
    record = sheet_of(library, state).record()
    assert record["exposureBand"] == 3
    assert record["hazardSay"] == {"cold": "the cold"}


def test_shares_are_rounded_on_the_wire(tmp_path: Path) -> None:
    library = pack(
        tmp_path, here=["fire"], equipment={"head": "hat"}, shelter={"cold": 0.1}
    )
    record = sheet_of(library, begin(library, "tiny").state).record()
    assert record["protection"]["cold"] == round(record["protection"]["cold"], 4)
    assert record["hazards"][0]["keptOff"] == round(record["hazards"][0]["keptOff"], 4)


EVENT_WET = {
    "id": "squall",
    "name": "Squall",
    "period": 100,
    "phase": 1,
    "durationTicks": 90,
    "global": True,
    "while": {"weatherTags": ["wet"]},
}

CASES: dict[str, dict[str, Any]] = {
    "none": {},
    "fire": {"here": ["fire"]},
    "shirt": {"equipment": {"body": "shirt"}},
    "indoors": {"condition": "storm", "indoors": True},
    "fully-kept-off": {"shelter": ["cold"]},
    "half-kept-off": {"shelter": {"cold": 0.5}},
    "mostly-open-soft": {"shelter": {"cold": 0.4}},
    "mostly-open-hardy": {"shelter": {"cold": 0.4}, "endurance": 100},
    "fire-and-shirt": {"here": ["fire"], "equipment": {"body": "shirt"}},
    "fire-in-a-storm": {"here": ["fire"], "condition": "storm"},
    "clear": {"condition": "clear"},
    "when-fails": {
        "hazards": {"cold": {"when": [{"flag": {"entity": "hero", "flag": "never"}}]}}
    },
    "world-event": {"condition": "clear", "celestial": [EVENT_WET]},
}


@pytest.mark.parametrize("start", [0.0, 0.3, 0.85, 0.9, 1.0])
@pytest.mark.parametrize("name", list(CASES))
def test_the_trend_predicts_the_next_tick(
    tmp_path: Path, name: str, start: float
) -> None:
    library = pack(tmp_path, **CASES[name])
    state = begin(library, "tiny").state
    state.protagonist.exposure = start
    trend = sheet_of(library, state).exposure_trend
    after = step(state, Wait(1), library).state.protagonist.exposure
    if trend == "rising":
        assert after > start or after == 1.0
    elif trend == "easing":
        assert after < start
    else:
        assert after == start


def test_a_fire_at_the_top_of_the_scale_eases_exposure(tmp_path: Path) -> None:
    library = pack(tmp_path, here=["fire"])
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.85
    assert sheet_of(library, state).exposure_trend == "easing"
    state.protagonist.exposure = 0.0
    assert sheet_of(library, state).exposure_trend == "steady"


def test_a_world_event_hazard_is_present(tmp_path: Path) -> None:
    library = pack(tmp_path, condition="clear", celestial=[EVENT_WET])
    state = begin(library, "tiny").state
    assert [h.tag for h in sheet_of(library, state).hazards] == ["wet"]


def test_with_exposure_off_the_fields_are_absent(tmp_path: Path) -> None:
    library = pack(tmp_path, survival=["rest"], here=["fire"])
    sheet = sheet_of(library, begin(library, "tiny").state)
    assert sheet.protection is None
    record = sheet.record()
    for key in (
        "protection",
        "hazards",
        "shelteredBy",
        "exposureTrend",
        "exposureBand",
        "exposureStatus",
    ):
        assert key not in record
    assert against_the_weather(sheet) == []


def test_reading_the_sheet_changes_nothing_and_is_deterministic(
    tmp_path: Path,
) -> None:
    library = pack(tmp_path, here=["fire"], equipment={"head": "hat"})
    state = begin(library, "tiny").state
    before = repr(state)
    first = json.dumps(sheet_of(library, state).record())
    second = json.dumps(sheet_of(library, state).record())
    assert first == second
    assert repr(state) == before


def test_the_cli_block_reads_in_words(tmp_path: Path) -> None:
    library = pack(
        tmp_path,
        hazards={"cold": {"say": "the cold"}, "wet": {"say": "the wet"}},
        condition="chill",
        here=["fire"],
        equipment={"body": "shirt"},
    )
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.5
    lines = against_the_weather(sheet_of(library, state))
    assert lines == [
        "  Against the weather",
        "    Standing: sheltered",
        "    Exposure: badly exposed, and recovering — the cold bites "
        "(kept off 90%)",
        "    Keeping it off: Campfire (the cold 80%) · "
        "Shirt (the cold 50%, the wet 50%)",
    ]


def test_nothing_yet_but_rising_is_said_so(tmp_path: Path) -> None:
    library = pack(tmp_path)
    lines = character_screen(sheet_of(library, begin(library, "tiny").state))
    assert (
        "    Exposure: not feeling it yet, but it's getting worse — "
        "cold bites (kept off 0%)"
    ) in lines
    assert lines[0] == ""
    assert "    hitpoints: 40/40" in lines


def test_the_cli_character_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mace.cli.play import Renderer, choose

    library = pack(tmp_path)
    session = Session.begin(library, "tiny")
    answers = iter(["c", "q"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    choose(Renderer(sys.stdout), session)
    out = capsys.readouterr().out
    assert "Against the weather" in out
    assert "Nothing here keeps it off." in out
    assert "hitpoints: 40/40" in out


def test_session_frames_carry_the_fields(tmp_path: Path) -> None:
    library = pack(tmp_path, here=["fire"])
    session = Session.begin(library, "tiny")
    record = session.view().sheet.record()
    assert record["exposureTrend"] == "steady"
    assert record["exposureStatus"] == "sheltered"
    json.dumps(record)


def test_the_status_is_decided_beside_the_band(tmp_path: Path) -> None:
    bare = [HazardReading("cold", None, 1.0, 0.0, 1.0)]
    held = [HazardReading("cold", None, 1.0, 1.0, 0.0)]
    fire = [HazardReading("cold", None, 1.0, 0.85, 0.15)]
    assert exposure_status(0.0, [], "steady") == "none"
    assert exposure_status(0.0, held, "steady") == "sheltered"
    assert exposure_status(0.0, fire, "steady") == "sheltered"
    assert exposure_status(0.2, fire, "easing") == "sheltered"
    # The weather cleared: nothing shelters you, and you are recovering.
    assert exposure_status(0.2, [], "easing") == "recovering"
    assert exposure_status(0.2, bare, "steady") == "recovering"
    assert exposure_status(0.2, bare, "rising") == "exposed"
    assert exposure_status(0.6, bare, "steady") == "recovering"
    assert exposure_status(0.0, bare, "steady") == "none"
    # Hurting is exactly when damage is dealt: band 3 and something bites.
    assert exposure_status(0.61, held, "easing") == "sheltered"
    assert exposure_status(0.61, fire, "easing") == "hurting"
    assert exposure_status(0.61, bare, "rising") == "hurting"
    assert exposure_status(1.0, bare, "rising") == "hurting"
    # Under a roof nothing is present and nothing bites, however high it was.
    assert exposure_status(0.9, [], "easing", indoors=True) == "sheltered"
    assert exposure_status(0.0, [], "steady", indoors=True) == "none"
    # A finished game has nothing to say.
    assert exposure_status(0.9, bare, "rising", game_over=True) == "none"
    assert exposure_status(0.2, fire, "easing", game_over=True) == "none"


def test_the_sheet_says_how_you_stand(tmp_path: Path) -> None:
    def status(library: Library, start: float) -> str | None:
        state = begin(library, "tiny").state
        state.protagonist.exposure = start
        return sheet_of(library, state).record()["exposureStatus"]  # type: ignore[no-any-return]

    bare = pack(tmp_path / "a")
    fire = pack(tmp_path / "b", here=["fire"])
    clear = pack(tmp_path / "c", condition="clear")
    indoors = pack(tmp_path / "d", condition="storm", indoors=True)
    assert status(clear, 0.0) == "none"
    assert status(clear, 0.3) == "recovering"
    assert status(indoors, 0.0) == "none"
    assert status(indoors, 0.9) == "sheltered"
    assert status(bare, 0.0) == "exposed"
    assert status(bare, 0.5) == "exposed"
    assert status(bare, 0.7) == "hurting"
    # A fire at 0.85 kept off: present, and you are warming up.
    assert status(fire, 0.0) == "sheltered"
    assert status(fire, 0.5) == "sheltered"
    assert status(fire, 0.7) == "hurting"


def test_a_finished_game_has_no_status(tmp_path: Path) -> None:
    library = pack(tmp_path)
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.9
    state.outcome = Outcome.LOST
    assert sheet_of(library, state).exposure_status == "none"


def test_endurance_can_flip_the_trend(tmp_path: Path) -> None:
    # c = 0.85: gain 0.09 x 0.85 x relief against recovery 0.12 x 0.15. At full
    # relief it rises; at the floor of 0.15 it eases.
    mostly = [HazardReading("cold", None, 1.0, 0.15, 0.85)]
    assert exposure_trend(0.4, mostly, 1.0, relief=1.0) == "rising"
    assert exposure_trend(0.4, mostly, 1.0, relief=0.15) == "easing"
    # In a pack, c = 0.6: gain 0.054 x relief against recovery 0.048. A soft
    # hero (relief 1) chills; a hardy one (endurance 100, relief 0.4) warms up.
    soft = pack(tmp_path / "soft", shelter={"cold": 0.4}, endurance=0)
    hardy = pack(tmp_path / "hardy", shelter={"cold": 0.4}, endurance=100)
    for library, trend in [(soft, "rising"), (hardy, "easing")]:
        state = begin(library, "tiny").state
        state.protagonist.exposure = 0.4
        assert sheet_of(library, state).exposure_trend == trend
        after = step(state, Wait(1), library).state.protagonist.exposure
        assert (after > 0.4) == (trend == "rising")


def test_the_sheet_passes_the_players_relief_through(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib

    view_module = importlib.import_module("mace.session.view")

    seen: list[float] = []
    real = view_module.exposure_trend

    def spy(
        exposure: float,
        present: list[HazardReading],
        intensity: float,
        relief: float = 1.0,
    ) -> str:
        seen.append(relief)
        return str(real(exposure, present, intensity, relief))

    monkeypatch.setattr(view_module, "exposure_trend", spy)
    hardy = pack(tmp_path, shelter={"cold": 0.1}, endurance=100)
    sheet_of(hardy, begin(hardy, "tiny").state)
    assert seen == [pytest.approx(0.4)]


def test_the_cli_status_line_and_screen_lead_with_the_status(tmp_path: Path) -> None:
    bare = pack(tmp_path / "a")
    sheet = sheet_of(bare, begin(bare, "tiny").state)
    lines = character_screen(sheet)
    assert lines[lines.index("  Against the weather") + 1] == "    Standing: exposed"
    state = begin(bare, "tiny").state
    state.protagonist.exposure = 0.7
    lines = character_screen(sheet_of(bare, state))
    assert lines[lines.index("  Against the weather") + 1] == "    Standing: HURTING"
    clear = pack(tmp_path / "c", condition="clear")
    state = begin(clear, "tiny").state
    state.protagonist.exposure = 0.3
    assert "    Standing: recovering" in character_screen(sheet_of(clear, state))


def test_the_cli_status_line_has_the_short_word(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mace.cli.play import Renderer

    payload = {
        "day": 1,
        "dayPart": "night",
        "place": "Home",
        "sky": "chill",
        "indoors": False,
    }
    cases = [
        (pack(tmp_path / "a"), "exposed"),
        (pack(tmp_path / "b", here=["fire"]), "sheltered"),
        (pack(tmp_path / "c", condition="clear"), ""),
    ]
    for library, word in cases:
        session = Session.begin(library, "tiny")
        renderer = Renderer(sys.stdout)
        renderer.exposure_status = lambda s=session: s.view().sheet.exposure_status
        renderer.status(payload)
        tail = capsys.readouterr().out.strip().split(" · ")[4:]
        assert tail == ([word] if word else [])
    hurt = Session.begin(pack(tmp_path / "d"), "tiny")
    hurt.state.protagonist.exposure = 0.7
    renderer = Renderer(sys.stdout)
    renderer.exposure_status = lambda: hurt.view().sheet.exposure_status
    renderer.status(payload)
    assert capsys.readouterr().out.strip().endswith("· HURTING")
