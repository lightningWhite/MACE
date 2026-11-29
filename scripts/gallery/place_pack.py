"""Copy a vetted pack into the community folder, re-checking everything.

Runs in the job that holds a write token, so it trusts nothing that crossed
the artifact boundary: it re-parses the issue itself, re-walks the pack with
`check_tree`, re-reads the id from `pack.yml`, and re-checks for id
collisions. It never imports or runs anything from the pack.

Run:  ISSUE_BODY=... ISSUE_AUTHOR=... python place_pack.py place --vet DIR
      python place_pack.py check-staged --id ID

`place` writes `packs/games/community/<id>/` and appends `id=`, `short=` and
`replaces=` to GITHUB_OUTPUT (every value pattern-checked). `check-staged`
fails if the git index touches anything outside that one folder.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from common import (
    COMMUNITY,
    PACK_ID_RE,
    SOURCE_FILE,
    Source,
    SubmissionError,
    check_collision,
    check_tree,
    read_manifest,
)
from parse_submission import load_source, parse


def place(
    vet: Path, packs: Path, body: str, author: str, dest_root: Path
) -> tuple[str, Source, bool]:
    """Place a vetted pack and return what was placed.

    Parameters
    ----------
    vet : Path
        The downloaded vetting artifact (holds `report.json` and `pack/`).
    packs : Path
        The repository's `packs/` folder.
    body : str
        The issue body, re-parsed here.
    author : str
        The issue author's login.
    dest_root : Path
        The community folder to place into (`packs/games/community`).

    Returns
    -------
    tuple of (str, Source, bool)
        The pack id, its source, and whether it replaced an earlier version.

    Raises
    ------
    SubmissionError
        If anything does not re-check.
    """
    try:
        report = json.loads((vet / "report.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise SubmissionError("The check's report is missing.") from None
    if not isinstance(report, dict) or report.get("ok") is not True:
        raise SubmissionError("The check did not pass.")

    source = load_source(parse(body, author))
    if report.get("source") != source.as_dict():
        raise SubmissionError("The issue changed after it was checked.")

    pack = vet / "pack"
    check_tree(pack)
    pack_id = read_manifest(pack)["id"]
    if not PACK_ID_RE.fullmatch(pack_id) or report.get("id") != pack_id:
        raise SubmissionError("The pack id does not match the check's report.")
    replaces = check_collision(pack_id, source, packs)

    dest = dest_root / pack_id
    if dest.resolve().parent != dest_root.resolve():
        raise SubmissionError("The destination is outside the community folder.")
    if replaces:
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for item in sorted(pack.rglob("*")):
        target = dest / item.relative_to(pack)
        if item.is_symlink():
            raise SubmissionError("The pack contains a symbolic link.")
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            shutil.copyfile(item, target)
    check_tree(dest)
    (dest / SOURCE_FILE).write_text(
        json.dumps(
            {
                "repo": source.slug,
                "path": source.path,
                "commit": source.commit,
                "submittedBy": source.owner,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return pack_id, source, replaces


def check_staged(pack_id: str) -> None:
    """Fail unless the git index only touches the one community folder.

    Parameters
    ----------
    pack_id : str
        The id that was placed.

    Raises
    ------
    SubmissionError
        If any staged path is elsewhere.
    """
    if not PACK_ID_RE.fullmatch(pack_id):
        raise SubmissionError("Bad pack id.")
    prefix = f"{COMMUNITY.as_posix()}/{pack_id}/"
    listing = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "-z"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    paths = [p for p in listing.split("\0") if p]
    if not paths:
        raise SubmissionError("Nothing was staged.")
    stray = [p for p in paths if not p.startswith(prefix)]
    if stray:
        raise SubmissionError("The change touches files outside the game's folder.")


def main(argv: list[str]) -> int:
    """Command-line entry.

    Parameters
    ----------
    argv : list of str
        Arguments.

    Returns
    -------
    int
        0 on success, 1 on a refusal (message on stderr).
    """
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    placer = commands.add_parser("place")
    placer.add_argument("--vet", type=Path, required=True)
    placer.add_argument("--packs", type=Path, default=Path("packs"))
    staged = commands.add_parser("check-staged")
    staged.add_argument("--id", required=True)
    options = parser.parse_args(argv[1:])
    try:
        if options.command == "check-staged":
            check_staged(options.id)
            return 0
        pack_id, source, replaces = place(
            options.vet,
            options.packs,
            os.environ.get("ISSUE_BODY", ""),
            os.environ.get("ISSUE_AUTHOR", ""),
            options.packs / "games" / "community",
        )
    except SubmissionError as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    flag = os.environ.get("GITHUB_OUTPUT")
    if flag:
        with open(flag, "a", encoding="utf-8") as handle:
            handle.write(f"id={pack_id}\n")
            handle.write(f"short={source.commit[:7]}\n")
            handle.write(f"replaces={'true' if replaces else 'false'}\n")
    print(f"placed {pack_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
