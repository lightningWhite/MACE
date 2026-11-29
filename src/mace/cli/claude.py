"""`mace claude`: give a projects folder the Claude Code kit.

See `mace.wizard.claude_kit` for what the kit is.
"""

from __future__ import annotations

import sys
from pathlib import Path

from mace.wizard.claude_kit import SKILL_PATH, write_kit

__all__ = ["install_kit"]


def install_kit(folder: Path) -> int:
    """Write the kit into a folder and say what happened.

    Parameters
    ----------
    folder : Path
        The folder that holds game projects.

    Returns
    -------
    int
        The process exit code: 1 if the folder does not exist.
    """
    if not folder.is_dir():
        print(f"error   {folder} is not a folder", file=sys.stderr)
        return 1
    result = write_kit(folder)
    print(f"skill   {folder / SKILL_PATH} ({result.skill})")
    if result.note == "written":
        print(f"note    {folder / 'CLAUDE.md'} (written)")
    else:
        print(
            f"note    {folder / 'CLAUDE.md'} already exists, left alone. To add "
            "to it: say this folder holds MACE game projects, to use the "
            "draft-mace-story skill, and never to touch .mace/reviewed/."
        )
    return 0
