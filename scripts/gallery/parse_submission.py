"""Parse a gallery submission out of an issue-form body, strictly.

The body is hostile text. It is read from the environment (never from a shell
line), split on the form's `### Heading` sections, and every field is checked
against a narrow pattern. The result is JSON on disk: either the validated
source, or one plain-words reason it was refused.

Run:  ISSUE_BODY=... ISSUE_AUTHOR=... python parse_submission.py OUT.json

Always exits 0 for a bad submission (the reason is in the file) so the
workflow can say so on the issue; non-zero only means the script itself broke.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from common import (
    REPO_RE,
    SHA_RE,
    Source,
    SubmissionError,
    check_owner,
    check_repo_path,
    clean,
)

MAX_BODY = 20_000

F_TITLE = "Game title"
F_REPO = "Repository"
F_PATH = "Folder in the repository"
F_COMMIT = "Commit"
F_RIGHTS = "Licence and rights"
F_NOTES = "Content notes"

HEADING = re.compile(r"^### (.+?)\s*$")
CHECKED = re.compile(r"^- \[[xX]\] ")
EMPTY_VALUES = ("_No response_",)


def sections(body: str) -> dict[str, str]:
    """Split an issue-form body into its `### Heading` sections.

    Parameters
    ----------
    body : str
        The issue body.

    Returns
    -------
    dict
        Heading to the text beneath it. A repeated heading is refused later,
        by keeping only the first.
    """
    found: dict[str, list[str]] = {}
    current: list[str] | None = None
    for line in body.replace("\r\n", "\n").split("\n"):
        match = HEADING.match(line)
        if match:
            name = match.group(1)
            if name in found:
                current = None  # a second copy of a heading is ignored
            else:
                current = found.setdefault(name, [])
            continue
        if current is not None:
            current.append(line)
    return {name: "\n".join(lines).strip() for name, lines in found.items()}


def single_line(parts: dict[str, str], name: str) -> str:
    """Take one required single-line field.

    Parameters
    ----------
    parts : dict
        The sections.
    name : str
        The field heading.

    Returns
    -------
    str
        The value, stripped.

    Raises
    ------
    SubmissionError
        If it is missing, empty, or spans several lines.
    """
    value = parts.get(name, "")
    if value in EMPTY_VALUES or not value:
        raise SubmissionError(f"The form field “{name}” is empty.")
    if "\n" in value or len(value) > 300:
        raise SubmissionError(f"The form field “{name}” should be a single line.")
    return value


def parse(body: str, author: str) -> dict[str, Any]:
    """Validate a submission.

    Parameters
    ----------
    body : str
        The issue body.
    author : str
        The login of whoever filed the issue.

    Returns
    -------
    dict
        `{"ok": True, "source": {...}, "title": ..., "notes": ...}`.

    Raises
    ------
    SubmissionError
        With a plain-words reason, if anything is wrong.
    """
    if len(body) > MAX_BODY:
        raise SubmissionError("The issue text is too long to be the form.")
    parts = sections(body)

    slug = single_line(parts, F_REPO)
    owner, slash, repo = slug.partition("/")
    if not slash or "/" in repo:
        raise SubmissionError("The repository must look like `owner/repo`.")
    check_owner(owner)
    if not REPO_RE.fullmatch(repo) or repo in (".", ".."):
        raise SubmissionError("The repository name is not a valid GitHub name.")

    path = check_repo_path(single_line(parts, F_PATH))

    commit = single_line(parts, F_COMMIT).lower()
    if not SHA_RE.fullmatch(commit):
        raise SubmissionError(
            "The commit must be the full 40-character commit hash, not a "
            "branch or tag name: the check has to be of exactly the version "
            "you mean to submit."
        )

    try:
        check_owner(author)
    except SubmissionError:
        raise SubmissionError("The issue was not filed by a regular user.") from None
    if owner.casefold() != author.casefold():
        raise SubmissionError(
            "Games can only be submitted from a repository owned by the person "
            "filing the issue. If this is an organisation's game, please ask a "
            "maintainer to look at it by hand."
        )

    rights = parts.get(F_RIGHTS, "")
    ticked = [line for line in rights.split("\n") if CHECKED.match(line)]
    if len(ticked) < 2:
        raise SubmissionError(
            "Both boxes (the licence and “I made this or have the right to "
            "share it”) need to be ticked."
        )

    title = clean(parts.get(F_TITLE, ""), 100).replace("\n", " ").strip()
    notes = parts.get(F_NOTES, "")
    if notes in EMPTY_VALUES:
        notes = ""
    source = Source(owner, repo, path, commit)
    return {
        "ok": True,
        "source": source.as_dict(),
        "title": title,
        "notes": clean(notes, 1500),
    }


def load_source(data: dict[str, Any]) -> Source:
    """Rebuild a `Source` from parsed JSON, re-validating every field.

    Parameters
    ----------
    data : dict
        A parse result (possibly read back from an untrusted artifact).

    Returns
    -------
    Source
        The source.

    Raises
    ------
    SubmissionError
        If any field fails its pattern.
    """
    try:
        raw = data["source"]
        owner, repo, path, commit = (
            raw[k] for k in ("owner", "repo", "path", "commit")
        )
    except (KeyError, TypeError):
        raise SubmissionError("The submission record is malformed.") from None
    if not all(isinstance(v, str) for v in (owner, repo, path, commit)):
        raise SubmissionError("The submission record is malformed.")
    check_owner(owner)
    if not REPO_RE.fullmatch(repo) or repo in (".", ".."):
        raise SubmissionError("The submission record is malformed.")
    if check_repo_path(path) != path or not SHA_RE.fullmatch(commit):
        raise SubmissionError("The submission record is malformed.")
    return Source(owner, repo, path, commit)


def main(argv: list[str]) -> int:
    """Read the issue from the environment and write the result.

    Parameters
    ----------
    argv : list of str
        Command-line arguments: the output path.

    Returns
    -------
    int
        0 unless the script itself failed.
    """
    if len(argv) != 2:
        print("usage: parse_submission.py OUT.json", file=sys.stderr)
        return 2
    body = os.environ.get("ISSUE_BODY", "")
    author = os.environ.get("ISSUE_AUTHOR", "")
    try:
        result = parse(body, author)
    except SubmissionError as error:
        result = {"ok": False, "error": str(error)}
    Path(argv[1]).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("submission ok" if result["ok"] else f"refused: {result['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
