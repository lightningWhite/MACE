"""Write the words the bot posts: issue comments and the PR description.

Everything that came from the submitter (validator output quotes their ids and
names) is sanitised and fenced: no `@` mention passes through, no backtick can
close the fence, and length is capped. The text around it is ours.

Run:  python comment.py failure --report R.json --out F.md
      python comment.py success --report R.json --pr URL --out F.md
      python comment.py pr-body --report R.json --issue N --out F.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from common import SHA_RE, clean, fenced
from parse_submission import parse

RUN_URL = re.compile(
    r"^https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/actions/runs/\d+$"
)
PR_URL = re.compile(r"^https://github\.com/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+/pull/\d+$")


def load(path: Path) -> dict[str, Any]:
    """Read a report, tolerating a missing or broken one.

    Parameters
    ----------
    path : Path
        The report file.

    Returns
    -------
    dict
        The report, or an empty one.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def failure(report: dict[str, Any], run_url: str) -> str:
    """The comment for a submission that did not pass.

    Parameters
    ----------
    report : dict
        The (untrusted) report; may be empty.
    run_url : str
        Link to the workflow run, for the maintainer.

    Returns
    -------
    str
        Markdown.
    """
    reason = clean(str(report.get("error", "")), 400)
    if not reason:
        reason = "The check could not finish. A maintainer will take a look."
    lines = [
        "Thanks for submitting your game. The automatic check found a "
        "problem, so nothing has been added to the gallery yet.",
        "",
        f"**What went wrong:** {reason}",
    ]
    for key, heading in (
        ("validator", "What the validator said"),
        ("smoke_failures", "What happened in the test playthroughs"),
    ):
        value = report.get(key)
        if isinstance(value, list):
            value = "\n".join(str(v) for v in value[:20])
        if value:
            lines += ["", f"{heading}:", "", fenced(str(value))]
    lines += [
        "",
        "Fix it in your repository, push, then submit again with the new "
        "commit (use *Submit to the gallery* once more, or edit this issue's "
        "commit field and ask a maintainer to re-run the check).",
    ]
    if RUN_URL.fullmatch(run_url):
        lines += ["", f"Maintainers: [the run]({run_url})."]
    return "\n".join(lines) + "\n"


def pr_body(report: dict[str, Any], issue: int, notes: str) -> str:
    """The PR description.

    Parameters
    ----------
    report : dict
        A passing report.
    issue : int
        The submission issue number.
    notes : str
        The author's content notes (untrusted).

    Returns
    -------
    str
        Markdown that closes the issue on merge.
    """
    source = report["source"]
    slug = f"{source['owner']}/{source['repo']}"
    commit = source["commit"]
    if not SHA_RE.fullmatch(commit):
        raise ValueError("bad commit")
    link = f"https://github.com/{slug}/tree/{commit}/{source['path']}"
    verb = "Updates" if report.get("replaces") else "Adds"
    lines = [
        f"{verb} **{clean(str(report.get('name', '')), 100)}** "
        f"(`{report['id']}`, version {clean(str(report.get('version', '')), 30)}, "
        f"licence {clean(str(report.get('license', '')), 40)}).",
        "",
        f"Closes #{int(issue)}.",
        "",
        f"- Source: {link}",
        f"- Files: {int(report.get('files', 0))}, "
        f"{int(report.get('bytes', 0)) // 1024} KB",
        "- `mace validate`: passed",
        "- Smoke test (five seeded random playthroughs, auto combat):",
        "",
        "```text",
        *[clean(str(line), 120) for line in report.get("smoke", [])[:10]],
        "```",
    ]
    if notes:
        lines += ["", "Content notes from the author:", "", fenced(notes, 1500)]
    lines += [
        "",
        "Opened by the gallery bot. Review for tone, licensing and the "
        "content policy (docs/11-library-and-community.md) before merging; "
        "see docs/gallery-setup.md.",
    ]
    return "\n".join(lines) + "\n"


def success(report: dict[str, Any], pr_url: str) -> str:
    """The comment for a submission that passed.

    Parameters
    ----------
    report : dict
        A passing report.
    pr_url : str
        The pull request's URL.

    Returns
    -------
    str
        Markdown.
    """
    link = (
        f"[the pull request]({pr_url})"
        if PR_URL.fullmatch(pr_url)
        else "a pull request"
    )
    return (
        "Your game passed the automatic checks. I have opened "
        f"{link} for a maintainer to look over. Once it is merged your game "
        "will be in the gallery. You don't need to do anything else.\n"
    )


def main(argv: list[str]) -> int:
    """Command-line entry.

    Parameters
    ----------
    argv : list of str
        Arguments.

    Returns
    -------
    int
        0.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["failure", "success", "pr-body"])
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--pr", default="")
    parser.add_argument("--issue", type=int, default=0)
    options = parser.parse_args(argv[1:])
    report = load(options.report)
    if options.kind == "failure":
        text = failure(report, os.environ.get("RUN_URL", ""))
    elif options.kind == "success":
        text = success(report, options.pr)
    else:
        # Notes come from the issue again, not from the artifact.
        parsed = parse(
            os.environ.get("ISSUE_BODY", ""), os.environ.get("ISSUE_AUTHOR", "")
        )
        text = pr_body(report, options.issue, str(parsed.get("notes", "")))
    options.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
