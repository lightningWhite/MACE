"""The Claude Code kit: one source of text, written anywhere, never clobbering."""

from pathlib import Path

import pytest

from mace.cli import main
from mace.wizard.claude_kit import (
    PROJECT_NOTE,
    SKILL_PATH,
    SKILL_TEXT,
    kit_in_reach,
    write_kit,
)
from mace.wizard.project import Project
from mace.wizard.share import backup_project, export_pack
from test_wizard_share import names, project  # noqa: F401

REPO = Path(__file__).resolve().parent.parent


def test_the_repos_own_skill_is_the_packaged_text() -> None:
    assert (REPO / SKILL_PATH).read_text(encoding="utf-8") == SKILL_TEXT


def test_mace_claude_writes_and_is_idempotent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["claude", str(tmp_path)]) == 0
    assert (tmp_path / SKILL_PATH).read_text(encoding="utf-8") == SKILL_TEXT
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == PROJECT_NOTE
    assert ".mace/reviewed/" in PROJECT_NOTE

    capsys.readouterr()
    assert main(["claude", str(tmp_path)]) == 0
    assert "(unchanged)" in capsys.readouterr().out


def test_a_changed_skill_is_replaced_and_said_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_kit(tmp_path)
    (tmp_path / SKILL_PATH).write_text("stale", encoding="utf-8")
    assert write_kit(tmp_path).skill == "updated"
    assert (tmp_path / SKILL_PATH).read_text(encoding="utf-8") == SKILL_TEXT


def test_an_existing_claude_md_is_never_touched(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "CLAUDE.md").write_text("mine", encoding="utf-8")
    assert main(["claude", str(tmp_path)]) == 0
    assert (tmp_path / "CLAUDE.md").read_text(encoding="utf-8") == "mine"
    assert "left alone" in capsys.readouterr().out


def test_a_missing_folder_is_an_error(tmp_path: Path) -> None:
    assert main(["claude", str(tmp_path / "nope")]) == 1


def test_the_kit_is_found_from_a_folder_below_it(tmp_path: Path) -> None:
    below = tmp_path / "game"
    below.mkdir()
    assert not kit_in_reach(below)
    write_kit(tmp_path)
    assert kit_in_reach(below)


def test_share_leaves_the_kit_out_and_backup_keeps_it(
    project: Project,  # noqa: F811
) -> None:
    write_kit(project.root)
    (project.root / ".claude" / "extra.yml").write_text("a: 1\n", encoding="utf-8")

    shared = names(export_pack(project))
    assert not any(one.startswith(".claude") or one == "CLAUDE.md" for one in shared)

    backed = names(backup_project(project))
    assert SKILL_PATH.as_posix() in backed
    assert "CLAUDE.md" in backed
