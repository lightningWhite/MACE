"""`mace smoke`: a seeded random agent that plays a game looking for crashes."""

from pathlib import Path

import pytest

from conftest import game_pack
from mace.cli import main
from mace.cli.smoke import smoke, smoke_run
from mace.content import ContentError
from mace.session import Session

PACKS = Path(__file__).resolve().parent.parent / "packs"


def test_a_bundled_game_plays_clean() -> None:
    results, failures = smoke([PACKS], "peasants-quest", runs=2, max_steps=200)
    assert failures == []
    assert len(results) == 2
    assert all(run.steps > 0 for run in results)


def test_the_same_seed_plays_the_same_game() -> None:
    first = smoke_run([PACKS], "peasants-quest", seed="x", max_steps=120)
    second = smoke_run([PACKS], "peasants-quest", seed="x", max_steps=120)
    assert first == second


def test_a_crash_is_reported_not_raised(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    game_pack(tmp_path)

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(Session, "begin", boom)
    run = smoke_run([tmp_path], "tiny", seed="a")
    assert run.problem is not None and "kaboom" in run.problem


def test_an_unknown_pack_is_a_content_error(tmp_path: Path) -> None:
    game_pack(tmp_path)
    with pytest.raises(ContentError):
        smoke([tmp_path], "nope")


def test_cli_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    game_pack(tmp_path)
    assert main(["smoke", str(tmp_path), "--runs", "1", "--steps", "50"]) == 0
    assert "seed smoke-0" in capsys.readouterr().out
    assert main(["smoke", str(tmp_path), "--pack", "nope"]) == 1


def test_cli_all_plays_every_game(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game_pack(tmp_path / "one", pack_id="tiny-one")
    game_pack(tmp_path / "two", pack_id="tiny-two")
    assert main(["smoke", str(tmp_path), "--all", "--runs", "1", "--steps", "30"]) == 0
    out = capsys.readouterr().out
    assert "== tiny-one" in out and "== tiny-two" in out
