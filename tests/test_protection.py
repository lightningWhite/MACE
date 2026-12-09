"""Protection and the weighted exposure rule (docs/15 § Protection, ADR-0020).

Hazards are content, and what keeps them off is too: worn gear, fixtures that
stand where the player does, and the place itself. These tests pin the
arithmetic (shares combine to `1 − Π(1 − p)`, severity is `f(c)`), what each
source needs to count, and that the defaults are the rule exposure always had.
"""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import game_pack
from mace.content import load_library
from mace.content.library import Library
from mace.engine.actions import Wait
from mace.engine.environment import EXPOSURE_PER_TICK, SHELTER_RECOVERY
from mace.engine.events import StatChanged
from mace.engine.protection import (
    combine,
    hazards_present,
    protection,
    severity_factor,
)
from mace.engine.step import StepResult, begin, context_for, step
from mace.model.entity import Entity, WornEffects
from mace.model.game import ExposureRules, GameRules
from mace.model.location import Location

CONDITIONS: list[dict[str, Any]] = [
    {"id": "clear", "name": "clear"},
    {"id": "chill", "name": "chill", "tags": ["cold"]},
    {"id": "drizzle", "name": "drizzle", "tags": ["cold", "wet"]},
    {"id": "storm", "name": "storm", "tags": ["cold", "wet", "severe"]},
    {"id": "scorch", "name": "scorch", "tags": ["sun"]},
]


def pack(
    root: Path,
    *,
    condition: str = "chill",
    hazards: dict[str, Any] | None = None,
    indoors: bool = False,
    shelter: Any = None,
    here: list[str] | None = None,
    elsewhere: list[str] | None = None,
    equipment: dict[str, str] | None = None,
    carried: list[str] | None = None,
    endurance: int = 0,
    hitpoints: int = 40,
    survival: list[str] | None = None,
    celestial: list[dict[str, Any]] | None = None,
) -> Library:
    """A pack with one condition pinned over home, and gear to taste.

    Parameters
    ----------
    root : Path
        Where to write it.
    condition : str
        The condition pinned over home.
    hazards : dict or None
        `game.rules.exposure.hazards`; None leaves the defaults.
    indoors : bool
        Whether home is under a roof.
    shelter : object
        Home's own `shelter`.
    here : list of str or None
        Entities standing at home.
    elsewhere : list of str or None
        Entities standing at the castle instead.
    equipment : dict or None
        What the hero wears, slot to item.
    carried : list of str or None
        Items in the hero's pack, not worn.
    endurance : int
        The hero's endurance; 0 means nothing is held off.
    hitpoints : int
        The hero's hitpoints.
    survival : list of str or None
        `game.rules.survival`; None leaves the default.
    celestial : list or None
        World events (`celestialEvents`).

    Returns
    -------
    Library
        The loaded library.
    """
    rules: dict[str, Any] = {}
    if survival is not None:
        rules["survival"] = survival
    if hazards is not None:
        rules["exposure"] = {"hazards": hazards}
    game_pack(
        root,
        game={
            "world": {"startRegion": "valley", "startTick": 20},
            **({"rules": rules} if rules else {}),
        },
        world={
            "entities": [
                {
                    "id": "hero",
                    "kind": "actor",
                    "name": "Hero",
                    "playable": True,
                    "stats": {
                        "hitpoints": {"base": hitpoints, "max": 40},
                        "stamina": {"base": 10, "max": 20},
                        "endurance": {"base": endurance},
                    },
                    "inventory": [{"item": one} for one in carried or []],
                    "equipment": equipment or {},
                },
                {
                    "id": "hat",
                    "kind": "item",
                    "name": "Leaf Hat",
                    "item": {
                        "equipSlot": "head",
                        "worn": {"protects": {"cold": 0.6}},
                    },
                },
                {
                    "id": "shirt",
                    "kind": "item",
                    "name": "Shirt",
                    "item": {
                        "equipSlot": "body",
                        "worn": {"protects": {"cold": 0.5, "wet": 0.5}},
                    },
                },
                {
                    "id": "fire",
                    "kind": "fixture",
                    "name": "Campfire",
                    "shelter": {"cold": 0.8},
                },
                {
                    "id": "roof",
                    "kind": "fixture",
                    "name": "Lean-to",
                    "shelter": ["cold", "wet", "severe"],
                },
                {"id": "stone", "kind": "fixture", "name": "Stone"},
            ],
            "weatherConditions": CONDITIONS,
            "celestialEvents": celestial or [],
            "climates": [
                {
                    "id": "still",
                    "seasons": [
                        {
                            "id": "spring",
                            "weights": [{"condition": "clear", "weight": 1}],
                        }
                    ],
                    "transitions": [
                        {"source": "clear", "target": "clear", "weight": 1}
                    ],
                }
            ],
            "regions": [{"id": "valley", "climate": "still"}],
            "locations": [
                {
                    "id": "home",
                    "name": "Home",
                    "region": "valley",
                    "indoors": indoors,
                    **({"shelter": shelter} if shelter is not None else {}),
                    "climate": {"condition": condition},
                    "entities": here or [],
                    "exits": [{"to": "castle", "route": "road"}],
                },
                {
                    "id": "castle",
                    "name": "The Castle",
                    "region": "valley",
                    "entities": elsewhere or [],
                },
            ],
        },
    )
    return load_library(root)


def after_one_tick(library: Library) -> StepResult:
    """Stand through one tick of the weather.

    Parameters
    ----------
    library : Library
        The loaded pack.

    Returns
    -------
    StepResult
        The step.
    """
    return step(begin(library, "tiny").state, Wait(1), library)


def gained(library: Library) -> float:
    """How much exposure one tick added, in units of a tick's full dose.

    Parameters
    ----------
    library : Library
        The loaded pack.

    Returns
    -------
    float
        The severity the rule applied (exposure over `EXPOSURE_PER_TICK`).
    """
    return after_one_tick(library).state.protagonist.exposure / EXPOSURE_PER_TICK


def changed(library: Library, count: float, start: float = 0.5) -> float:
    """How far one tick moved exposure, less what the rule says it should.

    Parameters
    ----------
    library : Library
        The loaded pack.
    count : float
        `c`, the summed `weight × (1 − protection)` the pack should present.
    start : float
        Exposure before the tick; away from 0 and 1 so neither clamp bites.

    Returns
    -------
    float
        Actual change minus `gain − SHELTER_RECOVERY × max(0, 1 − c)`; zero
        when the engine applies the rule.
    """
    state = begin(library, "tiny").state
    state.protagonist.exposure = start
    after = step(state, Wait(1), library).state.protagonist.exposure
    gain = EXPOSURE_PER_TICK * severity_factor(count)
    return (after - start) - (gain - SHELTER_RECOVERY * max(0.0, 1.0 - count))


# ── The arithmetic ───────────────────────────────────────────────────────────


def test_shares_combine_without_going_over_one() -> None:
    assert combine([0.6, 0.5]) == pytest.approx(0.8)
    assert combine([]) == 0.0
    assert combine([1.0, 0.5]) == 1.0
    assert combine([0.9, 0.9, 0.9]) < 1.0


def test_severity_is_continuous_and_matches_the_old_rule_for_whole_counts() -> None:
    assert severity_factor(0.0) == 0.0
    assert severity_factor(0.4) == 0.4
    assert severity_factor(1.0) == 1.0
    assert severity_factor(1.0001) == pytest.approx(1.0, abs=1e-3)
    for biting in (1, 2, 3):
        assert severity_factor(float(biting)) == 1.0 + 0.5 * (biting - 1)
    assert severity_factor(2.5) == 1.75


# ── Authoring shapes ─────────────────────────────────────────────────────────


def test_a_bare_list_means_one_for_each() -> None:
    worn = WornEffects.model_validate({"protects": ["sun", "windy"]})
    assert worn.protects == {"sun": 1.0, "windy": 1.0}
    fixture = Entity.model_validate(
        {"id": "x", "name": "X", "shelter": {"sun": 0.6, "windy": 0.5}}
    )
    assert fixture.shelter == {"sun": 0.6, "windy": 0.5}
    place = Location.model_validate({"id": "p", "name": "P", "shelter": ["sun"]})
    assert place.shelter == {"sun": 1.0}


def test_shares_are_between_zero_and_one() -> None:
    with pytest.raises(ValidationError):
        WornEffects.model_validate({"protects": {"sun": 1.5}})
    with pytest.raises(ValidationError):
        WornEffects.model_validate({"protects": {"sun": -0.1}})


def test_shelter_belongs_to_fixtures() -> None:
    with pytest.raises(ValidationError, match="fixture"):
        Entity.model_validate(
            {"id": "x", "kind": "actor", "name": "X", "shelter": {"cold": 0.5}}
        )


def test_hazards_default_and_are_replaced_when_written() -> None:
    assert list(GameRules().exposure.hazards) == ["cold", "wet", "severe"]
    assert all(
        h.weight == 1.0 and h.say is None for h in GameRules().exposure.hazards.values()
    )
    rules = ExposureRules.model_validate({"hazards": {"sun": {"say": "the sun"}}})
    assert list(rules.hazards) == ["sun"]
    with pytest.raises(ValidationError):
        ExposureRules.model_validate({"hazards": {"sun": {"weight": 0}}})


# ── What counts as protection ────────────────────────────────────────────────


def test_a_place_can_shelter_in_part(tmp_path: Path) -> None:
    library = pack(tmp_path, shelter={"cold": 0.5})
    assert changed(library, 0.5) == pytest.approx(0.0)


def test_indoors_is_full_shelter_from_everything(tmp_path: Path) -> None:
    library = pack(tmp_path, condition="storm", indoors=True)
    state = begin(library, "tiny").state
    context = context_for(library, state)
    found = protection(context)
    assert found.shares == {"cold": 1.0, "wet": 1.0, "severe": 1.0}
    assert [one.kind for one in found.sources] == ["indoors"]
    assert gained(library) == 0.0


def test_worn_gear_protects_only_while_equipped(tmp_path: Path) -> None:
    worn = pack(tmp_path / "worn", equipment={"head": "hat"})
    packed = pack(tmp_path / "packed", carried=["hat"])
    bare = pack(tmp_path / "bare")
    assert changed(worn, 0.4) == pytest.approx(0.0)
    assert gained(packed) == pytest.approx(1.0)
    assert gained(bare) == pytest.approx(1.0)


def test_a_fixture_shelters_only_where_the_player_stands(tmp_path: Path) -> None:
    near = pack(tmp_path / "near", here=["fire"])
    far = pack(tmp_path / "far", elsewhere=["fire"])
    assert changed(near, 0.2) == pytest.approx(0.0)
    assert gained(far) == pytest.approx(1.0)


def test_a_fixture_without_shelter_does_nothing(tmp_path: Path) -> None:
    assert gained(pack(tmp_path, here=["stone"])) == pytest.approx(1.0)


def test_sources_combine_and_are_listed_with_their_shares(tmp_path: Path) -> None:
    library = pack(
        tmp_path,
        here=["fire"],
        equipment={"head": "hat", "body": "shirt"},
        shelter={"cold": 0.1},
    )
    state = begin(library, "tiny").state
    found = protection(context_for(library, state))
    assert [(one.kind, one.name) for one in found.sources] == [
        ("location", "Home"),
        ("fixture", "Campfire"),
        ("worn", "Leaf Hat"),
        ("worn", "Shirt"),
    ]
    assert found.sources[2].id == "tiny:hat"
    assert found.sources[1].shares == {"cold": 0.8}
    expected = 1.0 - (0.9 * 0.2 * 0.4 * 0.5)
    assert found.of("cold") == pytest.approx(expected)
    assert found.of("wet") == pytest.approx(0.5)
    assert found.of("sun") == 0.0


# ── The weighted rule ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("condition", "biting"), [("chill", 1), ("drizzle", 2), ("storm", 3)]
)
def test_the_defaults_reproduce_the_old_rule(
    tmp_path: Path, condition: str, biting: int
) -> None:
    library = pack(tmp_path, condition=condition)
    exposure = after_one_tick(library).state.protagonist.exposure
    assert exposure == min(1.0, EXPOSURE_PER_TICK * (1.0 * (1 + 0.5 * (biting - 1))))


def test_weight_scales_how_hard_a_hazard_bites(tmp_path: Path) -> None:
    library = pack(tmp_path, hazards={"cold": {"weight": 0.5}})
    assert changed(library, 0.5) == pytest.approx(0.0)


def test_when_gates_a_hazard(tmp_path: Path) -> None:
    hazards = {"cold": {"when": [{"weatherTag": ["wet"]}]}}
    dry = pack(tmp_path / "dry", condition="chill", hazards=hazards)
    wet = pack(tmp_path / "wet", condition="drizzle", hazards={**hazards, "wet": {}})
    assert gained(dry) == 0.0
    assert gained(wet) == pytest.approx(2.0 - 0.5)


def test_only_listed_hazards_count(tmp_path: Path) -> None:
    library = pack(tmp_path, condition="scorch")
    assert gained(library) == 0.0
    library = pack(tmp_path / "sun", condition="scorch", hazards={"sun": {}})
    assert gained(library) == pytest.approx(1.0)


def test_partial_protection_slows_it_and_full_protection_recovers(
    tmp_path: Path,
) -> None:
    bare = gained(pack(tmp_path / "a"))
    assert bare == pytest.approx(1.0)
    # A fire keeps off 0.8 of the cold: from nothing you stay at nothing, and
    # from a chill you warm up.
    roofed = pack(tmp_path / "b", here=["fire"])
    assert gained(roofed) == 0.0
    assert changed(roofed, 0.2) == pytest.approx(0.0)
    state = begin(roofed, "tiny").state
    state.protagonist.exposure = 0.5
    after = step(state, Wait(1), roofed).state.protagonist.exposure
    assert after == pytest.approx(
        0.5 + 0.2 * EXPOSURE_PER_TICK - 0.8 * SHELTER_RECOVERY
    )

    library = pack(tmp_path / "c", here=["roof"], condition="storm")
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.5
    after = step(state, Wait(2), library).state.protagonist.exposure
    assert after == pytest.approx(0.5 - SHELTER_RECOVERY * 2)


def test_recovery_fades_to_nothing_as_the_bite_reaches_a_whole_hazard(
    tmp_path: Path,
) -> None:
    """c = 0: plain recovery; 0 < c < 1: both; c at 1 and above: plain gain."""
    for share, count in [(1.0, 0.0), (0.75, 0.25), (0.5, 0.5), (0.0, 1.0)]:
        library = pack(tmp_path / f"s{share}", shelter={"cold": share})
        assert changed(library, count) == pytest.approx(0.0)
    library = pack(tmp_path / "two", condition="drizzle")
    assert changed(library, 2.0) == pytest.approx(0.0)
    library = pack(tmp_path / "w", hazards={"cold": {"weight": 3}})
    assert changed(library, 3.0) == pytest.approx(0.0)


def test_partial_protection_never_leaves_zero_or_one(tmp_path: Path) -> None:
    library = pack(tmp_path / "a", here=["fire"])
    for start, ticks, low, high in [(0.0, 5, 0.0, 0.0), (0.05, 4, 0.0, 0.05)]:
        state = begin(library, "tiny").state
        state.protagonist.exposure = start
        after = step(state, Wait(ticks), library).state.protagonist.exposure
        assert low <= after <= high
    bare = pack(tmp_path / "b", condition="storm")
    state = begin(bare, "tiny").state
    state.protagonist.exposure = 0.99
    assert step(state, Wait(3), bare).state.protagonist.exposure == 1.0


def test_damage_past_the_threshold_comes_from_the_resulting_exposure(
    tmp_path: Path,
) -> None:
    library = pack(tmp_path, here=["fire"])
    state = begin(library, "tiny").state
    state.protagonist.exposure = 0.9
    before = state.protagonist.pools["hitpoints"]
    after = step(state, Wait(1), library).state
    exposure = after.protagonist.exposure
    assert exposure < 0.9
    # Scaled by what still bites (c = 0.2 by this fire), so it stings less.
    assert after.protagonist.pools["hitpoints"] == pytest.approx(
        before - 12.0 * (exposure - 0.6) * 0.2
    )


def test_damage_scales_with_what_bites_and_is_whole_from_one(tmp_path: Path) -> None:
    def lost(library: Library) -> float:
        state = begin(library, "tiny").state
        state.protagonist.exposure = 0.8
        # Heavily endured so the exposure itself barely moves between cases.
        before = state.protagonist.pools["hitpoints"]
        after = step(state, Wait(1), library).state
        return before - after.protagonist.pools["hitpoints"]

    whole = pack(tmp_path / "w")  # c = 1: today's rule, 12 x over x 1.0
    exposure = 0.8 + EXPOSURE_PER_TICK
    assert lost(whole) == pytest.approx(12.0 * (exposure - 0.6))
    half = pack(tmp_path / "h", shelter={"cold": 0.5})  # c = 0.5
    after = 0.8 + EXPOSURE_PER_TICK * 0.5 - SHELTER_RECOVERY * 0.5
    assert lost(half) == pytest.approx(12.0 * (after - 0.6) * 0.5)
    # No jump as c -> 0: a nearly whole shelter stings almost nothing.
    nearly = pack(tmp_path / "n", shelter={"cold": 0.99})
    assert lost(nearly) < 0.1
    over = pack(tmp_path / "o", condition="storm")  # c = 3: factor stays 1.0
    state = begin(over, "tiny").state
    state.protagonist.exposure = 0.8
    hp = state.protagonist.pools["hitpoints"]
    after_state = step(state, Wait(1), over).state
    assert hp - after_state.protagonist.pools["hitpoints"] == pytest.approx(
        12.0 * (after_state.protagonist.exposure - 0.6)
    )


def test_hazards_present_reports_each_contribution(tmp_path: Path) -> None:
    library = pack(
        tmp_path,
        condition="drizzle",
        here=["fire"],
        hazards={"wet": {"weight": 2}, "cold": {"say": "the cold snap"}},
    )
    state = begin(library, "tiny").state
    context = context_for(library, state)
    readings = hazards_present(context, context.weather())
    assert [r.tag for r in readings] == ["wet", "cold"]
    assert [r.say for r in readings] == [None, "the cold snap"]
    assert readings[0].contribution == 2.0
    assert readings[1].protection == pytest.approx(0.8)
    assert readings[1].contribution == pytest.approx(0.2)


# ── The reason ───────────────────────────────────────────────────────────────


def damage_reasons(library: Library) -> list[str]:
    """Stand in it until it bites, and collect what it named.

    Parameters
    ----------
    library : Library
        The loaded pack.

    Returns
    -------
    list of str
        The reason on each hitpoint loss.
    """
    result = begin(library, "tiny")
    reasons: list[str] = []
    for _turn in range(14):
        result = step(result.state, Wait(2), library)
        reasons.extend(
            e.reason or ""
            for e in result.events
            if isinstance(e, StatChanged) and e.stat == "hitpoints"
        )
    return reasons


def test_the_biggest_contributor_names_the_damage(tmp_path: Path) -> None:
    library = pack(
        tmp_path,
        condition="drizzle",
        hazards={
            "cold": {"say": "the frost"},
            "wet": {"say": "the soaking", "weight": 2},
        },
    )
    reasons = damage_reasons(library)
    assert reasons and set(reasons) == {"the soaking"}


def test_protection_can_change_who_is_to_blame(tmp_path: Path) -> None:
    hazards = {"cold": {"say": "the frost"}, "wet": {"say": "the soaking"}}
    # Equal weights: the first listed wins the tie.
    tie = pack(tmp_path / "tie", condition="drizzle", hazards=hazards)
    assert set(damage_reasons(tie)) == {"the frost"}
    # A hat keeps 0.6 of the cold off and none of the wet, so with the same
    # order and weights the wet is now the bigger share.
    flipped = pack(
        tmp_path / "flip",
        condition="drizzle",
        hazards=hazards,
        equipment={"head": "hat"},
    )
    assert set(damage_reasons(flipped)) == {"the soaking"}


def test_a_hazard_with_no_say_keeps_the_weathers_name(tmp_path: Path) -> None:
    library = pack(tmp_path, condition="drizzle")
    reasons = damage_reasons(library)
    assert reasons and set(reasons) == {"drizzle"}


# ── Strictness ───────────────────────────────────────────────────────────────


def test_a_hazard_weight_is_a_finite_number_up_to_ten() -> None:
    from mace.model.game import Hazard  # noqa: PLC0415

    assert Hazard.model_validate({"weight": 10}).weight == 10
    for bad in (0, 10.5, float("inf"), float("nan"), -1):
        with pytest.raises(ValidationError):
            Hazard.model_validate({"weight": bad})


def test_protection_values_are_numbers_and_lists_have_no_repeats() -> None:
    assert WornEffects.model_validate({"protects": {"sun": 1}}).protects == {"sun": 1}
    with pytest.raises(ValidationError):
        WornEffects.model_validate({"protects": {"sun": True}})
    with pytest.raises(ValidationError):
        WornEffects.model_validate({"protects": ["sun", "sun"]})
    from mace.model.jsonschema import content_schema  # noqa: PLC0415

    text = str(content_schema())
    assert "'uniqueItems': True" in text


# ── Validation warnings ──────────────────────────────────────────────────────


def warnings_for(
    root: Path, *, hazards: Any, survival: list[str] | None = None
) -> list[str]:
    """Validate a pack with protection that names `sun`.

    Parameters
    ----------
    root : Path
        Where to write it.
    hazards : object
        `rules.exposure.hazards`.
    survival : list or None
        `rules.survival`, when not the default.

    Returns
    -------
    list of str
        Every warning, as one line each.
    """
    from mace.content import validate_library  # noqa: PLC0415

    rules: dict[str, Any] = {"exposure": {"hazards": hazards}}
    if survival is not None:
        rules["survival"] = survival
    game_pack(
        root,
        game={"rules": rules},
        world={
            "entities": [
                {
                    "id": "hero",
                    "kind": "actor",
                    "name": "Hero",
                    "playable": True,
                    "stats": {"hitpoints": {"base": 20, "max": 20}},
                },
                {
                    "id": "hat",
                    "kind": "item",
                    "name": "Hat",
                    "item": {"equipSlot": "head", "worn": {"protects": ["sun"]}},
                },
                {
                    "id": "shade",
                    "kind": "fixture",
                    "name": "Shade",
                    "shelter": ["sun", "cold"],
                },
            ],
            "locations": [
                {
                    "id": "home",
                    "name": "Home",
                    "shelter": {"sun": 0.5},
                    "exits": [{"to": "castle", "route": "road"}],
                },
                {"id": "castle", "name": "The Castle"},
            ],
        },
    )
    report = validate_library(load_library(root))
    return [str(one) for one in report.warnings]


def test_protection_against_a_tag_the_game_does_not_count_warns(tmp_path: Path) -> None:
    found = warnings_for(tmp_path, hazards={"cold": {}})
    assert (
        sum("`sun`" in line and "not one of the game's" in line for line in found) == 3
    )
    assert not any("against `cold`" in line or "from `cold`" in line for line in found)


def test_protection_against_a_listed_hazard_is_quiet(tmp_path: Path) -> None:
    found = warnings_for(tmp_path, hazards={"sun": {}, "cold": {}})
    assert not any("exposure hazards" in line for line in found)


def test_an_empty_hazard_list_with_exposure_on_warns(tmp_path: Path) -> None:
    on = warnings_for(tmp_path / "on", hazards={})
    assert any("`rules.exposure.hazards` is empty" in line for line in on)
    off = warnings_for(tmp_path / "off", hazards={}, survival=["rest"])
    assert not any("`rules.exposure.hazards` is empty" in line for line in off)
