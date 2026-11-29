"""Starting from a game MACE ships: `Desk.examples` and `POST /examples`."""

from pathlib import Path

import pytest

from mace.content import ContentError
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.studio import Desk

PACKS = Path(__file__).resolve().parent.parent / "packs"


def browser_desk(tmp_path: Path) -> Desk:
    """A desk laid out the way the tab lays it out: own projects, bundled packs."""
    return Desk(studio=None, root=tmp_path / "projects", search=PACKS)


def test_every_shipped_game_is_on_offer_to_a_new_author(tmp_path: Path) -> None:
    offered = {one["id"] for one in browser_desk(tmp_path).examples()}
    assert {"peasants-quest", "dead-air"} <= offered


def test_copying_one_opens_it_and_takes_it_off_the_list(tmp_path: Path) -> None:
    desk = browser_desk(tmp_path)
    studio = desk.copy_example("dead-air")
    assert studio.project.manifest.id == "dead-air"
    assert (tmp_path / "projects" / "dead-air" / "pack.yml").is_file()
    assert "dead-air" in {one["id"] for one in desk.games()}
    assert "dead-air" not in {one["id"] for one in desk.examples()}


def test_a_game_the_author_already_has_is_not_offered(tmp_path: Path) -> None:
    desk = browser_desk(tmp_path)
    desk.copy_example("peasants-quest")
    with pytest.raises(ContentError):
        desk.copy_example("peasants-quest")


def test_under_mace_dev_the_shipped_games_are_already_the_authors(
    tmp_path: Path,
) -> None:
    desk = Desk(studio=None, root=PACKS / "games", search=PACKS)
    assert desk.examples() == []


def test_the_routes_list_and_copy_them(tmp_path: Path) -> None:
    desk = browser_desk(tmp_path)
    listed = dispatch(desk, "GET", "/games")
    assert "dead-air" in {one["id"] for one in listed["examples"]}

    dispatch(desk, "POST", "/examples", {"pack": "dead-air"})
    assert desk.studio is not None
    assert desk.studio.project.manifest.id == "dead-air"

    with pytest.raises(RouteError) as refused:
        dispatch(desk, "POST", "/examples", {"pack": "no-such-game"})
    assert refused.value.status == 400
