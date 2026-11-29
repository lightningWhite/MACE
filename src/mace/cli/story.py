"""`mace story`: reading a game's story as the content really has it.

Today that is one command, `mace story chart`, which prints what the dependency
reading found: the game's goal and, working backwards, everything it needs and
what gives it. The same graph the validator reads its problems from, so the
chart and `mace validate` cannot disagree.
"""

from __future__ import annotations

import sys
from pathlib import Path

from mace.content import ContentError
from mace.wizard.dependencies import analyze_project, render_mermaid, render_text
from mace.wizard.project import Project

__all__ = ["chart"]


def chart(root: Path, packs: Path, *, mermaid: bool = False) -> int:
    """Print a pack's dependency chart.

    Parameters
    ----------
    root : Path
        The pack directory.
    packs : Path
        Where the packs it builds on live.
    mermaid : bool
        Print Mermaid `flowchart LR` source instead of an indented tree.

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

    analysis = analyze_project(project)
    print(render_mermaid(analysis) if mermaid else render_text(analysis))
    if not mermaid and analysis.findings:
        print()
        for finding in analysis.findings:
            print(f"{finding.severity:<7} {finding.message}")
    return 0
