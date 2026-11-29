"""Shared checks for the gallery scripts.

Everything a submitter controls is hostile: the issue text, the repository
named in it, every byte of the pack. These helpers are the one place the
rules are written down, so the vetting job (read-only) and the publishing job
(write token) apply the same ones.

Standard library plus PyYAML only. Nothing here executes anything it reads.
"""

from __future__ import annotations

import json
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

#: GitHub user and organisation names.
OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
#: GitHub repository names.
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
#: One path segment, in the author's repo or in the pack. No leading dot, so
#: neither `.git` nor `..` nor any hidden file can pass.
SEGMENT_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9._-]{0,99}$")
#: An exact commit. A branch or tag name is refused: it can move.
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
#: Pack ids, as the rest of MACE spells them.
PACK_ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

MAX_PATH_SEGMENTS = 6
MAX_PACK_ID = 40
MAX_FILES = 400
MAX_FILE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 3 * 1024 * 1024
MAX_DEPTH = 5
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024
MAX_SCANNED_BYTES = 600 * 1024 * 1024
MAX_TAR_MEMBERS = 200_000

#: What a pack folder may contain. Content is YAML; the rest is for humans.
ALLOWED_SUFFIXES = (".yml", ".yaml", ".md", ".txt")
ALLOWED_NAMES = ("LICENSE", "NOTICE")

#: Where accepted games go, relative to the repo root.
COMMUNITY = Path("packs") / "games" / "community"
SOURCE_FILE = "SOURCE.json"


class SubmissionError(Exception):
    """A submission that cannot be accepted, in words an author can act on."""


@dataclass(frozen=True)
class Source:
    """Where a submitted game lives.

    Attributes
    ----------
    owner : str
        GitHub user or organisation.
    repo : str
        Repository name.
    path : str
        Folder inside the repo holding `pack.yml`, `/`-separated.
    commit : str
        Full 40-character commit SHA.
    """

    owner: str
    repo: str
    path: str
    commit: str

    def as_dict(self) -> dict[str, str]:
        return {
            "owner": self.owner,
            "repo": self.repo,
            "path": self.path,
            "commit": self.commit,
        }

    @property
    def slug(self) -> str:
        return f"{self.owner}/{self.repo}"


def check_owner(value: str) -> str:
    """Validate a GitHub owner name.

    Parameters
    ----------
    value : str
        Candidate owner.

    Returns
    -------
    str
        The same value.

    Raises
    ------
    SubmissionError
        If it is not a plain GitHub name.
    """
    if not OWNER_RE.fullmatch(value):
        raise SubmissionError("The repository owner is not a valid GitHub name.")
    return value


def check_repo_path(value: str) -> str:
    """Validate the folder path inside the author's repository.

    Parameters
    ----------
    value : str
        Candidate path, `/`-separated, naming a folder (not the repo root).

    Returns
    -------
    str
        The path without a trailing slash.

    Raises
    ------
    SubmissionError
        If it is absolute, has `..`, hidden or odd segments, or is too deep.
    """
    text = value.strip()
    if text.endswith("/"):
        text = text[:-1]
    if not text or text.startswith("/") or "\\" in text:
        raise SubmissionError(
            "The path must be a folder inside the repository, like `my-game`."
        )
    parts = text.split("/")
    if len(parts) > MAX_PATH_SEGMENTS:
        raise SubmissionError("The path is nested too deeply.")
    for part in parts:
        if not SEGMENT_RE.fullmatch(part) or part in (".", ".."):
            raise SubmissionError(
                "The path may only use letters, digits, `.`, `_` and `-`, "
                "with no `..` and no segment starting with a dot."
            )
    return "/".join(parts)


def check_name(name: str) -> None:
    """Validate one file or folder name inside a pack.

    Parameters
    ----------
    name : str
        A single path segment.

    Raises
    ------
    SubmissionError
        If it is odd or hidden.
    """
    if not SEGMENT_RE.fullmatch(name):
        raise SubmissionError(
            "A file or folder name in the pack uses characters that are not "
            "allowed (letters, digits, `.`, `_`, `-`; nothing hidden)."
        )


def check_file_kind(name: str) -> None:
    """Refuse files that are not on the allow-list.

    Parameters
    ----------
    name : str
        A file name.

    Raises
    ------
    SubmissionError
        If it is not YAML, Markdown, plain text, or LICENSE/NOTICE.
    """
    if name in ALLOWED_NAMES or name.lower().endswith(ALLOWED_SUFFIXES):
        return
    raise SubmissionError(
        "The pack contains a file that is not YAML, Markdown or text: "
        f"{clean(name, 60)!r}. Games are content only."
    )


def check_tree(root: Path) -> tuple[int, int]:
    """Check an already-written pack folder, never following a link.

    Parameters
    ----------
    root : Path
        The folder holding `pack.yml`.

    Returns
    -------
    tuple of (int, int)
        File count and total bytes.

    Raises
    ------
    SubmissionError
        On a symlink or special file, bad name, disallowed kind, a nested
        `pack.yml`, too many or too large files, or a missing `pack.yml`.
    """
    if root.is_symlink() or not root.is_dir():
        raise SubmissionError("The pack folder is missing.")
    files = 0
    total = 0
    stack = [(root, 0)]
    while stack:
        folder, depth = stack.pop()
        if depth > MAX_DEPTH:
            raise SubmissionError("The pack's folders are nested too deeply.")
        for entry in sorted(folder.iterdir()):
            check_name(entry.name)
            info = entry.lstat()
            mode = info.st_mode
            if stat.S_ISLNK(mode):
                raise SubmissionError("The pack contains a symbolic link.")
            if stat.S_ISDIR(mode):
                stack.append((entry, depth + 1))
                continue
            if not stat.S_ISREG(mode):
                raise SubmissionError("The pack contains a special file.")
            check_file_kind(entry.name)
            if entry.name == "pack.yml" and folder != root:
                raise SubmissionError("`pack.yml` may only be at the top of the pack.")
            if info.st_size > MAX_FILE_BYTES:
                raise SubmissionError(
                    f"A file is larger than {MAX_FILE_BYTES // 1024} KB."
                )
            files += 1
            total += info.st_size
            if files > MAX_FILES:
                raise SubmissionError(f"The pack has more than {MAX_FILES} files.")
            if total > MAX_TOTAL_BYTES:
                raise SubmissionError(
                    f"The pack is larger than {MAX_TOTAL_BYTES // (1024 * 1024)} MB."
                )
    if not (root / "pack.yml").is_file():
        raise SubmissionError("There is no `pack.yml` at the top of the folder.")
    return files, total


def read_manifest(root: Path) -> dict[str, Any]:
    """Read a pack's `pack.yml` safely and check its id and kind.

    Parameters
    ----------
    root : Path
        The folder holding `pack.yml`.

    Returns
    -------
    dict
        The manifest.

    Raises
    ------
    SubmissionError
        If it is not YAML, not a mapping, has a bad id, or is not a game.
    """
    try:
        data = yaml.safe_load((root / "pack.yml").read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError, OSError):
        raise SubmissionError("`pack.yml` could not be read as YAML.") from None
    if not isinstance(data, dict):
        raise SubmissionError("`pack.yml` is not a set of fields.")
    pack_id = data.get("id")
    if (
        not isinstance(pack_id, str)
        or len(pack_id) > MAX_PACK_ID
        or not PACK_ID_RE.fullmatch(pack_id)
    ):
        raise SubmissionError(
            "The pack's `id` must be lowercase words joined by hyphens, "
            f"at most {MAX_PACK_ID} characters."
        )
    if data.get("kind") != "game":
        raise SubmissionError("Only packs with `kind: game` go in the gallery.")
    return data


def existing_ids(packs: Path) -> dict[str, Path]:
    """Map every pack id already in the tree to its folder.

    Parameters
    ----------
    packs : Path
        The repository's `packs/` folder.

    Returns
    -------
    dict
        Pack id to the folder holding its `pack.yml`.
    """
    found: dict[str, Path] = {}
    for manifest in sorted(packs.rglob("pack.yml")):
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError, OSError):
            continue
        if isinstance(data, dict) and isinstance(data.get("id"), str):
            found[data["id"]] = manifest.parent
    return found


def check_collision(pack_id: str, source: Source, packs: Path) -> bool:
    """Decide whether an id may be (re)placed in the community folder.

    Parameters
    ----------
    pack_id : str
        The submitted pack's id.
    source : Source
        Where the submission comes from.
    packs : Path
        The repository's `packs/` folder.

    Returns
    -------
    bool
        True if this replaces an earlier submission from the same repository
        and path, False if the id is new.

    Raises
    ------
    SubmissionError
        If the id belongs to a bundled pack or another author's game.
    """
    taken = existing_ids(packs).get(pack_id)
    if taken is None:
        return False
    community = (packs / "games" / "community" / pack_id).resolve()
    if taken.resolve() != community:
        raise SubmissionError(
            f"The id `{pack_id}` is already used by a bundled pack. "
            "Choose another `id` in `pack.yml`."
        )
    try:
        recorded = json.loads((taken / SOURCE_FILE).read_text(encoding="utf-8"))
        same = (
            str(recorded["repo"]).casefold() == source.slug.casefold()
            and recorded["path"] == source.path
        )
    except (OSError, ValueError, KeyError, TypeError):
        same = False
    if not same:
        raise SubmissionError(
            f"The id `{pack_id}` is already used by a different game in the "
            "gallery. Choose another `id` in `pack.yml`."
        )
    return True


def clean(text: str, limit: int) -> str:
    """Make untrusted text safe to quote in an issue or PR.

    Strips control characters and markup that could break out of a code
    block or ping people, and caps the length.

    Parameters
    ----------
    text : str
        Anything.
    limit : int
        Maximum characters kept.

    Returns
    -------
    str
        Text with no backticks, no `@`, no angle brackets, and no control
        characters other than newline.
    """
    kept = "".join(ch for ch in text if ch == "\n" or ch.isprintable())
    for bad, good in (("`", "'"), ("@", "(at)"), ("<", "("), (">", ")")):
        kept = kept.replace(bad, good)
    if len(kept) > limit:
        kept = kept[: limit - 1] + "…"
    return kept


def fenced(text: str, limit: int = 3000) -> str:
    """Wrap untrusted text in a code fence it cannot close.

    Parameters
    ----------
    text : str
        Anything.
    limit : int
        Maximum characters kept.

    Returns
    -------
    str
        A fenced block.
    """
    return "```text\n" + clean(text, limit).rstrip() + "\n```"
