"""Map features: the river and the forest the prose already talks about.

They are presentational, so what is tested is the shape (validation, schema),
that the loader carries them, and that the player's atlas shows the ones near
somewhere they know and no others.
"""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import game_pack
from mace.cli.map import draw
from mace.content import load_library
from mace.model import MapFeature
from mace.session import Session
from test_session_view import WORLD

BROOK = {
    "id": "brook",
    "name": "The Brook",
    "kind": "stream",
    "points": [{"x": -30, "y": 100}, {"x": -10, "y": 104}],
}
MOAT = {
    "id": "moat",
    "kind": "lake",
    "points": [{"x": 10, "y": -20}, {"x": 60, "y": -20}, {"x": 60, "y": 20}],
}
FAR_SEA = {
    "id": "far-sea",
    "name": "The Far Sea",
    "kind": "sea",
    "points": [{"x": 900, "y": 900}, {"x": 990, "y": 900}, {"x": 990, "y": 990}],
}


def feature(**fields: Any) -> MapFeature:
    """Build one, with sensible defaults a test then overrides."""
    base: dict[str, Any] = {
        "id": "wend",
        "kind": "river",
        "points": [{"x": 0, "y": 0}, {"x": 5, "y": 5}],
    }
    return MapFeature.model_validate({**base, **fields})


# ── The shape ─────────────────────────────────────────────────────────────────


def test_a_river_is_a_line_and_a_forest_is_an_area() -> None:
    assert feature().drawn_as == "line"
    wood = feature(
        kind="forest", points=[{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}]
    )
    assert wood.drawn_as == "area"


def test_an_unknown_kind_is_fine_and_an_area_unless_told_otherwise() -> None:
    three = [{"x": 0, "y": 0}, {"x": 1, "y": 0}, {"x": 1, "y": 1}]
    assert feature(kind="asteroid-field", points=three).drawn_as == "area"
    assert feature(kind="asteroid-field", shape="line").drawn_as == "line"


def test_a_line_needs_two_points_and_an_area_three() -> None:
    with pytest.raises(ValidationError, match="at least 2"):
        feature(points=[{"x": 0, "y": 0}])
    with pytest.raises(ValidationError, match="at least 3"):
        feature(kind="forest", points=[{"x": 0, "y": 0}, {"x": 1, "y": 1}])


def test_an_explicit_shape_overrides_the_kind() -> None:
    with pytest.raises(ValidationError, match="at least 3"):
        feature(shape="area")


def test_a_point_off_the_map_is_a_typo_not_a_place() -> None:
    with pytest.raises(ValidationError, match="from the origin"):
        feature(points=[{"x": 0, "y": 0}, {"x": 1e6, "y": 0}])


def test_a_kind_is_a_kebab_case_word() -> None:
    with pytest.raises(ValidationError):
        feature(kind="Big River")


def test_unknown_fields_are_errors() -> None:
    with pytest.raises(ValidationError):
        feature(width=3)


def test_the_label_falls_back_to_the_kind() -> None:
    assert feature().label == "river"
    assert feature(name="The Wend").label == "The Wend"


def test_two_features_with_one_id_are_a_load_error(tmp_path: Path) -> None:
    from mace.content import ContentError

    game_pack(
        tmp_path / "packs",
        world={**WORLD, "mapFeatures": [BROOK, {**BROOK, "name": "Again"}]},
    )
    with pytest.raises(ContentError, match="brook"):
        load_library(tmp_path / "packs")


# ── The atlas ─────────────────────────────────────────────────────────────────


def opened(root: Path, features: list[dict[str, Any]]) -> Session:
    """A session on the tiny world with some features drawn on it."""
    game_pack(
        root,
        game={"quests": ["the-summons"]},
        world={**WORLD, "mapFeatures": features},
    )
    return Session.begin(load_library(root), "tiny")


def test_the_atlas_shows_a_feature_beside_a_place_the_player_knows(
    tmp_path: Path,
) -> None:
    atlas = opened(tmp_path / "packs", [BROOK, FAR_SEA]).view().atlas
    assert [one.feature for one in atlas.features] == ["tiny:brook"]
    (brook,) = atlas.features
    assert (brook.name, brook.kind, brook.shape) == ("The Brook", "stream", "line")
    assert brook.points == ((-30.0, 100.0), (-10.0, 104.0))


def test_a_feature_is_withheld_until_somewhere_near_it_is_known(
    tmp_path: Path,
) -> None:
    session = opened(tmp_path / "packs", [MOAT])
    known = {place.location for place in session.view().atlas.places}
    shown = [one.feature for one in session.view().atlas.features]
    assert ("tiny:castle" in known) == (shown == ["tiny:moat"])


def test_a_player_inside_an_area_sees_it_even_far_from_its_edge(
    tmp_path: Path,
) -> None:
    wide = {
        "id": "plain",
        "kind": "field",
        "points": [
            {"x": -500, "y": -500},
            {"x": 500, "y": -500},
            {"x": 500, "y": 500},
            {"x": -500, "y": 500},
        ],
    }
    atlas = opened(tmp_path / "packs", [wide]).view().atlas
    assert [one.feature for one in atlas.features] == ["tiny:plain"]


def test_the_record_is_json_ready(tmp_path: Path) -> None:
    record = opened(tmp_path / "packs", [BROOK]).view().atlas.record()
    assert record["features"] == [
        {
            "feature": "tiny:brook",
            "name": "The Brook",
            "kind": "stream",
            "shape": "line",
            "points": [[-30.0, 100.0], [-10.0, 104.0]],
        }
    ]


def test_a_hubs_small_map_carries_no_features(tmp_path: Path) -> None:
    session = opened(tmp_path / "packs", [BROOK])
    view = session.view()
    assert view.submap is None or view.submap.features == ()


def test_the_terminal_map_names_the_named_ones(tmp_path: Path) -> None:
    session = opened(tmp_path / "packs", [BROOK, MOAT])
    text = "\n".join(draw(session.view().atlas))
    assert "The Brook (stream)" in text
    assert "moat" not in text


def test_the_shipped_game_draws_a_river_and_a_wood() -> None:
    library = load_library(Path(__file__).resolve().parents[1] / "packs")
    found = {
        (pack.id, one.kind)
        for pack in library.packs
        for one in pack.map_features.values()
    }
    assert ("peasants-quest", "river") in found
    assert ("peasants-quest", "forest") in found
