"""`mace brief`: the document that tells Claude how to draft for a pack.

See `mace.wizard.brief` for what is in it and why, and
docs/decisions/0012-claude-as-collaborator.md for the decision.
"""

from __future__ import annotations

import sys
from pathlib import Path

from mace.content import ContentError
from mace.wizard.brief import brief as make_brief
from mace.wizard.project import Project

__all__ = ["write_brief"]


def write_brief(root: Path, packs: Path, *, output: Path | None = None) -> int:
    """Print or save a pack's brief.

    Parameters
    ----------
    root : Path
        The pack directory.
    packs : Path
        Where the packs it builds on live.
    output : Path or None
        Write here instead of standard output.

    Returns
    -------
    int
        The process exit code: 1 if the pack cannot be opened.
    """
    try:
        project = Project.open(root, packs)
    except ContentError as error:
        print(f"error   {error}", file=sys.stderr)
        return 1

    text = make_brief(project)
    if output is None:
        sys.stdout.write(text)
    else:
        output.write_text(text, encoding="utf-8")
        print(f"wrote   {output} ({len(text):,} characters)", file=sys.stderr)
    return 0
