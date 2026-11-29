"""Fetch a submitted game at an exact commit and decide whether it is sound.

Runs in the read-only job. The author's repository is DATA here: it comes
down as a tarball (no checkout, so no hooks, no submodules, no LFS, no
attributes), and only regular files under the named folder are ever written,
into a directory of ours, under names we chose to accept. Nothing from it is
installed, imported or executed. The only thing that reads it as anything but
bytes is MACE's own loader, which treats packs as untrusted by design.

Run:  python vet_pack.py --submission S.json --packs packs --out OUT

Writes OUT/report.json and, when the pack is sound, OUT/pack/. With
GITHUB_OUTPUT set it appends `ok=true|false`. Exits 0 whenever it produced a
report, including a refusal; non-zero means the script itself broke.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import IO, Any

from common import (
    MAX_DOWNLOAD_BYTES,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_SCANNED_BYTES,
    MAX_TAR_MEMBERS,
    MAX_TOTAL_BYTES,
    Source,
    SubmissionError,
    check_collision,
    check_file_kind,
    check_name,
    check_tree,
    clean,
    read_manifest,
)
from parse_submission import load_source

TRUSTED_HOSTS = ("github.com", "githubusercontent.com")


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follow redirects only to https on GitHub's own hosts."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        parts = urllib.parse.urlsplit(newurl)
        host = parts.hostname or ""
        if parts.scheme != "https" or not host.endswith(TRUSTED_HOSTS):
            raise SubmissionError("GitHub redirected somewhere unexpected.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Capped:
    """A read-only stream that refuses to yield more than a fixed size."""

    def __init__(self, inner: IO[bytes], limit: int, message: str) -> None:
        self.inner = inner
        self.left = limit
        self.message = message

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0 or size > 1 << 20:
            size = 1 << 20
        data = self.inner.read(size)
        self.left -= len(data)
        if self.left < 0:
            raise SubmissionError(self.message)
        return data


def download(source: Source, dest: Path) -> None:
    """Download the repository tarball at an exact commit.

    Parameters
    ----------
    source : Source
        What to fetch. Every field has already matched a strict pattern.
    dest : Path
        Where to write the `.tar.gz`.

    Raises
    ------
    SubmissionError
        If it cannot be fetched, or is bigger than the cap.
    """
    url = f"https://codeload.github.com/{source.owner}/{source.repo}/tar.gz/{source.commit}"
    opener = urllib.request.build_opener(_Redirects)
    request = urllib.request.Request(url, headers={"User-Agent": "mace-gallery-check"})
    try:
        with opener.open(request, timeout=60) as response, dest.open("wb") as out:
            capped = _Capped(
                response,
                MAX_DOWNLOAD_BYTES,
                "The repository is too large to check "
                f"(over {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB). "
                "Put the game in a small repository of its own.",
            )
            while chunk := capped.read(1 << 20):
                out.write(chunk)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise SubmissionError(
                "That commit could not be found. Check the repository is "
                "public and the commit hash is right."
            ) from None
        raise SubmissionError(
            f"GitHub answered with an error ({error.code})."
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise SubmissionError("The repository could not be reached.") from None


def extract_pack(tarball: Path, folder: str, dest: Path) -> None:
    """Copy one folder out of a repository tarball, safely.

    Parameters
    ----------
    tarball : Path
        A gzip tar as GitHub serves them: everything under one top directory.
    folder : str
        The `/`-separated folder to extract; already pattern-checked.
    dest : Path
        An empty directory to write into.

    Raises
    ------
    SubmissionError
        If the folder is missing, holds a link or special file, a bad name,
        a disallowed file kind, or exceeds a cap.
    """
    wanted = tuple(folder.split("/"))
    count = 0
    total = 0
    members = 0
    names: set[str] = set()
    with tarball.open("rb") as raw:
        stream = _Capped(
            gzip.GzipFile(fileobj=raw),  # type: ignore[arg-type]
            MAX_SCANNED_BYTES,
            "The repository expands to an unreasonable size.",
        )
        try:
            archive = tarfile.open(fileobj=stream, mode="r|")  # type: ignore[call-overload]
        except (tarfile.TarError, OSError, EOFError):
            raise SubmissionError("The download was not a readable archive.") from None
        with archive:
            try:
                for member in archive:
                    members += 1
                    if members > MAX_TAR_MEMBERS:
                        raise SubmissionError("The repository has too many files.")
                    parts = tuple(p for p in member.name.split("/") if p)
                    inside = parts[1:]  # drop the `repo-<sha>/` top directory
                    if inside[: len(wanted)] != wanted:
                        continue
                    rest = inside[len(wanted) :]
                    if member.issym() or member.islnk():
                        raise SubmissionError("The pack contains a symbolic link.")
                    if not rest:
                        if not member.isdir():
                            raise SubmissionError(
                                "The path is not a folder in the repository."
                            )
                        continue
                    for part in rest:
                        check_name(part)
                    if member.isdir():
                        continue
                    if not member.isreg():
                        raise SubmissionError("The pack contains a special file.")
                    if len(rest) - 1 > 5:
                        raise SubmissionError(
                            "The pack's folders are nested too deeply."
                        )
                    check_file_kind(rest[-1])
                    if rest[-1] == "pack.yml" and len(rest) > 1:
                        raise SubmissionError(
                            "`pack.yml` may only be at the top of the pack."
                        )
                    key = "/".join(rest).casefold()
                    if key in names:
                        raise SubmissionError("Two files in the pack share a name.")
                    names.add(key)
                    count += 1
                    if count > MAX_FILES:
                        raise SubmissionError(
                            f"The pack has more than {MAX_FILES} files."
                        )
                    if member.size > MAX_FILE_BYTES:
                        raise SubmissionError(
                            f"A file is larger than {MAX_FILE_BYTES // 1024} KB."
                        )
                    total += member.size
                    if total > MAX_TOTAL_BYTES:
                        raise SubmissionError(
                            "The pack is larger than "
                            f"{MAX_TOTAL_BYTES // (1024 * 1024)} MB."
                        )
                    source = archive.extractfile(member)
                    if source is None:
                        raise SubmissionError("The pack contains a special file.")
                    data = source.read(MAX_FILE_BYTES + 1)
                    if len(data) > MAX_FILE_BYTES or b"\x00" in data:
                        raise SubmissionError("A file is too large or is not text.")
                    target = dest.joinpath(*rest)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as handle:
                        handle.write(data)
            except (tarfile.TarError, OSError, EOFError, zlib.error):
                raise SubmissionError(
                    "The download was not a readable archive."
                ) from None
    if count == 0:
        raise SubmissionError("There is nothing at that path in the repository.")


def library_roots(packs: Path) -> list[Path]:
    """Find the bundled libraries a community game may depend on.

    Parameters
    ----------
    packs : Path
        The repository's `packs/` folder.

    Returns
    -------
    list of Path
        Each direct child that is itself a pack.
    """
    return sorted(p for p in packs.iterdir() if (p / "pack.yml").is_file())


def vet(source: Source, tarball: Path, packs: Path, out: Path) -> dict[str, Any]:
    """Run every check and write the vetted pack.

    Parameters
    ----------
    source : Source
        What is being submitted.
    tarball : Path
        The downloaded repository archive.
    packs : Path
        The trusted checkout's `packs/` folder.
    out : Path
        Output directory; `pack/` is written beneath it on success.

    Returns
    -------
    dict
        The report. `ok` says whether the pack may go forward.

    Raises
    ------
    SubmissionError
        For any refusal that is not a validator finding.
    """
    pack_dir = out / "pack"
    extract_pack(tarball, source.path, pack_dir)
    files, size = check_tree(pack_dir)
    manifest = read_manifest(pack_dir)
    pack_id = manifest["id"]
    replaces = check_collision(pack_id, source, packs)

    # Imported here so the parse/extract half of this file needs nothing of
    # MACE, and the heavy half runs only on a pack that has passed the cheap
    # checks above. This is MACE's own trusted code reading the pack as data.
    from mace.cli.smoke import smoke
    from mace.content import Severity, validate_paths

    roots = [*library_roots(packs), pack_dir]
    report = validate_paths(*roots)
    problems = report.format(include=Severity.ERROR) if not report.ok else ""
    result: dict[str, Any] = {
        "ok": False,
        "source": source.as_dict(),
        "id": pack_id,
        "name": clean(str(manifest.get("name", pack_id)), 100),
        "version": clean(str(manifest.get("version", "")), 30),
        "license": clean(str(manifest.get("license", "")), 40),
        "files": files,
        "bytes": size,
        "replaces": replaces,
        "validator": "" if report.ok else problems,
        "smoke": [],
        "smoke_failures": [],
    }
    if not report.ok:
        result["error"] = "The pack does not pass `mace validate`."
        return result

    runs, failures = smoke(roots, pack_id, runs=5, max_steps=400)
    result["smoke"] = [
        f"seed {r.seed}: {r.outcome} after {r.steps} actions" for r in runs
    ]
    result["smoke_failures"] = failures
    if failures:
        result["error"] = "A seeded random playthrough crashed or got stuck."
        return result
    result["ok"] = True
    return result


def write_report(out: Path, result: dict[str, Any]) -> None:
    """Write the report, and drop the vetted pack if it was not accepted.

    Parameters
    ----------
    out : Path
        Output directory.
    result : dict
        The report.
    """
    if not result["ok"]:
        shutil.rmtree(out / "pack", ignore_errors=True)
    (out / "report.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    flag = os.environ.get("GITHUB_OUTPUT")
    if flag:
        with open(flag, "a", encoding="utf-8") as handle:
            handle.write(f"ok={'true' if result['ok'] else 'false'}\n")


def main(argv: list[str]) -> int:
    """Command-line entry.

    Parameters
    ----------
    argv : list of str
        Arguments.

    Returns
    -------
    int
        0 whenever a report was written.
    """
    parser = argparse.ArgumentParser()
    parser.add_argument("--submission", type=Path, required=True)
    parser.add_argument("--packs", type=Path, default=Path("packs"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--tarball", type=Path, help="use this archive instead of downloading (tests)"
    )
    options = parser.parse_args(argv[1:])
    options.out.mkdir(parents=True, exist_ok=True)
    submission = json.loads(options.submission.read_text(encoding="utf-8"))
    if not submission.get("ok"):
        write_report(options.out, {"ok": False, "error": submission.get("error", "")})
        return 0
    try:
        source = load_source(submission)
        with tempfile.TemporaryDirectory() as scratch:
            tarball = options.tarball
            if tarball is None:
                tarball = Path(scratch) / "repo.tar.gz"
                download(source, tarball)
            result = vet(source, tarball, options.packs, options.out)
    except SubmissionError as error:
        result = {"ok": False, "error": str(error)}
    write_report(options.out, result)
    print("vetted ok" if result["ok"] else f"refused: {result.get('error')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
