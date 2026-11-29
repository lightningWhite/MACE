"""The gallery scripts treat an issue and a stranger's repository as hostile.

Every test here is an attack or a mistake: shell metacharacters in the form,
`..` paths, a branch name where a commit belongs, symlinks and hard links in
the tarball, oversized and non-content files, id collisions, and an artifact
that was tampered with between the two jobs.
"""

import importlib
import io
import json
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts" / "gallery"
PACKS = Path(__file__).resolve().parent.parent / "packs"
sys.path.insert(0, str(SCRIPTS))


# The scripts are plain files, not a package: they import each other by name,
# the way `python scripts/gallery/x.py` runs them. Loading them dynamically
# keeps the type checker out of that arrangement.
common = importlib.import_module("common")
comment = importlib.import_module("comment")
parser = importlib.import_module("parse_submission")
place_pack = importlib.import_module("place_pack")
vet_pack = importlib.import_module("vet_pack")
SubmissionError = common.SubmissionError

SHA = "a" * 40
AUTHOR = "someauthor"


def body(
    repo: str = f"{AUTHOR}/mace-games",
    path: str = "my-quest",
    commit: str = SHA,
    boxes: str = "- [x] licence\n- [X] mine",
    notes: str = "_No response_",
) -> str:
    return (
        f"### Game title\n\nMy Quest\n\n### Repository\n\n{repo}\n\n"
        f"### Folder in the repository\n\n{path}\n\n### Commit\n\n{commit}\n\n"
        f"### Licence and rights\n\n{boxes}\n\n### Content notes\n\n{notes}\n"
    )


# ── parsing ───────────────────────────────────────────────────────────────────


def test_a_good_form_parses() -> None:
    result = parser.parse(body(), AUTHOR)
    assert result["source"] == {
        "owner": AUTHOR,
        "repo": "mace-games",
        "path": "my-quest",
        "commit": SHA,
    }
    assert result["notes"] == ""


@pytest.mark.parametrize(
    "path",
    [
        "../etc",
        "a/../b",
        "/abs/path",
        "a\\b",
        "$(id)",
        "x; rm -rf /",
        "`id`",
        "a b",
        ".git/config",
        ".hidden",
        ".",
        "",
        "a/b/c/d/e/f/g",
        "x\nfoo",
        "x|y",
    ],
)
def test_bad_paths_are_refused(path: str) -> None:
    with pytest.raises(SubmissionError):
        parser.parse(body(path=path), AUTHOR)


@pytest.mark.parametrize(
    "commit",
    ["main", "v1.0", "HEAD", "abc1234", "a" * 39, "a" * 41, "g" * 40, f"{SHA};id"],
)
def test_only_a_full_sha_is_a_commit(commit: str) -> None:
    with pytest.raises(SubmissionError):
        parser.parse(body(commit=commit), AUTHOR)


@pytest.mark.parametrize(
    "repo",
    [
        f"{AUTHOR}/repo;id",
        f"{AUTHOR}/$(id)",
        f"{AUTHOR}/a/b",
        f"{AUTHOR}",
        f"{AUTHOR}/..",
        f"-bad/{AUTHOR}",
        f"{AUTHOR}/re po",
        "https://github.com/x/y",
    ],
)
def test_bad_repos_are_refused(repo: str) -> None:
    with pytest.raises(SubmissionError):
        parser.parse(body(repo=repo), AUTHOR)


def test_someone_elses_repo_is_refused() -> None:
    with pytest.raises(SubmissionError, match="owned by the person"):
        parser.parse(body(repo="victim/mace-games"), AUTHOR)


def test_owner_match_ignores_case() -> None:
    assert parser.parse(body(repo="SomeAuthor/mace-games"), AUTHOR)["ok"]


def test_a_weird_author_login_is_refused() -> None:
    with pytest.raises(SubmissionError):
        parser.parse(body(repo="x/y"), "x[bot]")


def test_both_boxes_must_be_ticked() -> None:
    with pytest.raises(SubmissionError, match="boxes"):
        parser.parse(body(boxes="- [x] licence\n- [ ] mine"), AUTHOR)


def test_a_repeated_heading_cannot_override_a_field() -> None:
    sneaky = body() + "\n### Commit\n\n" + "b" * 40 + "\n"
    assert parser.parse(sneaky, AUTHOR)["source"]["commit"] == SHA


def test_a_huge_body_is_refused() -> None:
    with pytest.raises(SubmissionError):
        parser.parse(body(notes="x" * 30_000), AUTHOR)


def test_notes_are_defanged() -> None:
    notes = parser.parse(body(notes="hi @everyone ```x``` <b>"), AUTHOR)["notes"]
    assert "@" not in notes and "`" not in notes and "<" not in notes


def test_main_writes_a_refusal_and_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ISSUE_BODY", body(commit="main"))
    monkeypatch.setenv("ISSUE_AUTHOR", AUTHOR)
    out = tmp_path / "s.json"
    assert parser.main(["x", str(out)]) == 0
    assert json.loads(out.read_text())["ok"] is False


def test_a_hostile_body_is_inert_text(tmp_path: Path) -> None:
    # The injection vector is a shell line; the script takes issue text only
    # from the environment, so shell syntax in it is just a refused string.
    marker = tmp_path / "pwned"
    hostile = body(path=f"$(touch {marker})")
    out = tmp_path / "out.json"
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "parse_submission.py"), str(out)],
        env={"ISSUE_BODY": hostile, "ISSUE_AUTHOR": AUTHOR, "PATH": "/usr/bin"},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    assert not marker.exists()
    assert json.loads(out.read_text())["ok"] is False


# ── tarballs ──────────────────────────────────────────────────────────────────


def make_tar(path: Path, entries: Sequence[tuple[str, str, object]]) -> Path:
    """Write a GitHub-style tarball: everything under `repo-<sha>/`.

    Entries are (name, kind, payload) with kind one of file, dir, sym, hard,
    fifo.
    """
    with tarfile.open(path, "w:gz") as tar:
        top = tarfile.TarInfo("repo-" + SHA)
        top.type = tarfile.DIRTYPE
        tar.addfile(top)
        for name, kind, payload in entries:
            info = tarfile.TarInfo(f"repo-{SHA}/{name}")
            if kind == "file":
                data = payload if isinstance(payload, bytes) else str(payload).encode()
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            elif kind == "dir":
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            elif kind == "sym":
                info.type = tarfile.SYMTYPE
                info.linkname = str(payload)
                tar.addfile(info)
            elif kind == "hard":
                info.type = tarfile.LNKTYPE
                info.linkname = str(payload)
                tar.addfile(info)
            elif kind == "fifo":
                info.type = tarfile.FIFOTYPE
                tar.addfile(info)
    return path


def extract(tmp_path: Path, entries: Sequence[tuple[str, str, object]]) -> Path:
    tar = make_tar(tmp_path / "r.tar.gz", entries)
    dest = tmp_path / "out"
    vet_pack.extract_pack(tar, "my-quest", dest)
    return dest


def test_a_plain_pack_extracts(tmp_path: Path) -> None:
    dest = extract(
        tmp_path,
        [
            ("my-quest/pack.yml", "file", "id: my-quest\n"),
            ("my-quest/world/a.yml", "file", "x: 1\n"),
            ("other-game/pack.yml", "file", "id: other\n"),
            ("other-game/evil", "sym", "/etc/passwd"),
        ],
    )
    assert sorted(p.name for p in dest.rglob("*") if p.is_file()) == [
        "a.yml",
        "pack.yml",
    ]


@pytest.mark.parametrize(
    "bad",
    [
        ("my-quest/link.yml", "sym", "/etc/passwd"),
        ("my-quest/link.yml", "sym", "pack.yml"),
        ("my-quest/link.yml", "hard", f"repo-{SHA}/my-quest/pack.yml"),
        ("my-quest/pipe.yml", "fifo", None),
        ("my-quest/run.sh", "file", "echo hi"),
        ("my-quest/evil.py", "file", "import os"),
        ("my-quest/image.png", "file", b"\x89PNG"),
        ("my-quest/.git/config", "file", "x"),
        ("my-quest/.hidden.yml", "file", "x"),
        ("my-quest/sub/pack.yml", "file", "id: nested\n"),
        ("my-quest/a b.yml", "file", "x"),
        ("my-quest/../x.yml", "file", "x"),
        ("my-quest/nul.yml", "file", b"a\x00b"),
        ("my-quest/big.yml", "file", b"a" * (common.MAX_FILE_BYTES + 1)),
    ],
)
def test_hostile_members_are_refused(
    tmp_path: Path, bad: tuple[str, str, object]
) -> None:
    with pytest.raises(SubmissionError):
        extract(tmp_path, [("my-quest/pack.yml", "file", "id: x\n"), bad])


def test_the_pack_folder_itself_being_a_symlink_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SubmissionError):
        extract(tmp_path, [("my-quest", "sym", "../../elsewhere")])


def test_a_missing_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SubmissionError, match="nothing at that path"):
        extract(tmp_path, [("elsewhere/pack.yml", "file", "x")])


def test_case_collisions_are_refused(tmp_path: Path) -> None:
    with pytest.raises(SubmissionError, match="share a name"):
        extract(
            tmp_path,
            [("my-quest/A.yml", "file", "x"), ("my-quest/a.yml", "file", "y")],
        )


def test_too_many_files_are_refused(tmp_path: Path) -> None:
    entries = [(f"my-quest/f{n}.yml", "file", "x") for n in range(common.MAX_FILES + 1)]
    with pytest.raises(SubmissionError, match="more than"):
        extract(tmp_path, entries)


def test_a_total_size_over_the_cap_is_refused(tmp_path: Path) -> None:
    chunk = b"a" * (common.MAX_FILE_BYTES - 1)
    entries = [(f"my-quest/f{n}.yml", "file", chunk) for n in range(7)]
    with pytest.raises(SubmissionError, match="larger than"):
        extract(tmp_path, entries)


def test_an_archive_that_expands_too_far_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vet_pack, "MAX_SCANNED_BYTES", 10_000)
    with pytest.raises(SubmissionError, match="unreasonable"):
        extract(tmp_path, [("elsewhere/blob.bin", "file", b"0" * 200_000)])


def test_garbage_is_not_an_archive(tmp_path: Path) -> None:
    junk = tmp_path / "j.tar.gz"
    junk.write_bytes(b"not a tarball at all" * 50)
    with pytest.raises(SubmissionError):
        vet_pack.extract_pack(junk, "my-quest", tmp_path / "o")


# ── check_tree on disk ────────────────────────────────────────────────────────


def test_check_tree_refuses_symlinks_on_disk(tmp_path: Path) -> None:
    pack = tmp_path / "p"
    pack.mkdir()
    (pack / "pack.yml").write_text("id: x\n")
    (pack / "evil.yml").symlink_to("/etc/passwd")
    with pytest.raises(SubmissionError, match="symbolic"):
        common.check_tree(pack)


def test_check_tree_wants_a_manifest(tmp_path: Path) -> None:
    (tmp_path / "a.yml").write_text("x: 1\n")
    with pytest.raises(SubmissionError, match="pack.yml"):
        common.check_tree(tmp_path)


# ── the whole vet, with the real validator and smoke test ────────────────────


def pack_tar(tmp_path: Path, new_id: str = "my-quest") -> Path:
    """Tar the bundled game under a new id, as an author's repo would hold it."""
    source = PACKS / "games" / "peasants-quest"
    entries: list[tuple[str, str, object]] = []
    for item in sorted(source.rglob("*")):
        if item.is_file():
            text = item.read_text()
            if item.name == "pack.yml":
                text = text.replace("id: peasants-quest", f"id: {new_id}")
            entries.append((f"my-quest/{item.relative_to(source)}", "file", text))
    return make_tar(tmp_path / "game.tar.gz", entries)


SOURCE = common.Source(AUTHOR, "mace-games", "my-quest", SHA)


def test_a_sound_game_passes_everything(tmp_path: Path) -> None:
    out = tmp_path / "vet"
    result = vet_pack.vet(SOURCE, pack_tar(tmp_path), PACKS, out)
    assert result["ok"], result
    assert result["id"] == "my-quest"
    assert len(result["smoke"]) == 5


def test_a_bundled_id_is_a_collision(tmp_path: Path) -> None:
    tar = pack_tar(tmp_path, "peasants-quest")
    with pytest.raises(SubmissionError, match="bundled"):
        vet_pack.vet(SOURCE, tar, PACKS, tmp_path / "v")


def test_a_broken_game_fails_validation_in_plain_words(tmp_path: Path) -> None:
    manifest = (
        "id: my-quest\nname: X\nversion: 0.1.0\nkind: game\nlicense: MIT\n"
        'maceVersion: "^0.1"\n'
    )
    tar = make_tar(tmp_path / "g.tar.gz", [("my-quest/pack.yml", "file", manifest)])
    result = vet_pack.vet(SOURCE, tar, PACKS, tmp_path / "v")
    assert result["ok"] is False
    assert result["validator"]


def test_a_library_is_not_a_game(tmp_path: Path) -> None:
    tar = make_tar(
        tmp_path / "g.tar.gz",
        [("my-quest/pack.yml", "file", "id: my-lib\nkind: library\n")],
    )
    with pytest.raises(SubmissionError, match="kind: game"):
        vet_pack.vet(SOURCE, tar, PACKS, tmp_path / "v")


def test_main_with_a_local_tarball_writes_a_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sub = tmp_path / "s.json"
    sub.write_text(json.dumps({"ok": True, "source": SOURCE.as_dict()}))
    out = tmp_path / "out"
    flag = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(flag))
    code = vet_pack.main(
        [
            "x",
            "--submission",
            str(sub),
            "--packs",
            str(PACKS),
            "--out",
            str(out),
            "--tarball",
            str(pack_tar(tmp_path)),
        ]
    )
    assert code == 0
    assert json.loads((out / "report.json").read_text())["ok"] is True
    assert flag.read_text() == "ok=true\n"
    assert (out / "pack" / "pack.yml").is_file()


def test_a_refused_submission_still_produces_a_report(tmp_path: Path) -> None:
    sub = tmp_path / "s.json"
    sub.write_text(json.dumps({"ok": False, "error": "nope"}))
    out = tmp_path / "o"
    assert vet_pack.main(["x", "--submission", str(sub), "--out", str(out)]) == 0
    assert json.loads((out / "report.json").read_text())["ok"] is False


def test_redirects_off_github_are_refused() -> None:
    handler = vet_pack._Redirects()
    for url in ("https://evil.example/x", "http://codeload.github.com/x"):
        with pytest.raises(SubmissionError):
            handler.redirect_request(None, None, 302, "x", {}, url)


# ── placing ───────────────────────────────────────────────────────────────────


def vetted(tmp_path: Path, **over: object) -> Path:
    """A downloaded artifact for SOURCE, as job 1 would have left it."""
    vet = tmp_path / "artifact"
    (vet / "pack").mkdir(parents=True, exist_ok=True)
    (vet / "pack" / "pack.yml").write_text(
        "id: my-quest\nkind: game\nname: X\nversion: 0.1.0\nlicense: MIT\n"
    )
    report = {"ok": True, "source": SOURCE.as_dict(), "id": "my-quest", **over}
    (vet / "report.json").write_text(json.dumps(report))
    return vet


def fake_packs(tmp_path: Path) -> Path:
    packs = tmp_path / "packs"
    (packs / "mace.core").mkdir(parents=True)
    (packs / "mace.core" / "pack.yml").write_text("id: mace.core\nkind: library\n")
    return packs


def do_place(packs: Path, vet: Path, text: str | None = None):  # type: ignore[no-untyped-def]
    return place_pack.place(
        vet, packs, text or body(), AUTHOR, packs / "games" / "community"
    )


def test_place_copies_into_the_community_folder(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    pack_id, _, replaces = do_place(packs, vetted(tmp_path))
    assert (pack_id, replaces) == ("my-quest", False)
    dest = packs / "games" / "community" / "my-quest"
    assert (dest / "pack.yml").is_file()
    recorded = json.loads((dest / "SOURCE.json").read_text())
    assert recorded["repo"] == f"{AUTHOR}/mace-games"


def test_a_resubmission_from_the_same_source_replaces(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    do_place(packs, vetted(tmp_path))
    stale = packs / "games" / "community" / "my-quest" / "stale.yml"
    stale.write_text("x: 1\n")
    _, _, replaces = do_place(packs, vetted(tmp_path))
    assert replaces is True
    assert not stale.exists()


def test_the_same_id_from_another_repo_is_refused(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    do_place(packs, vetted(tmp_path))
    other = common.Source(AUTHOR, "different-repo", "my-quest", SHA)
    vet = vetted(tmp_path, source=other.as_dict())
    with pytest.raises(SubmissionError, match="different game"):
        do_place(packs, vet, body(repo=f"{AUTHOR}/different-repo"))


def test_a_bundled_id_cannot_be_placed(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    vet = vetted(tmp_path, id="mace.core")
    (vet / "pack" / "pack.yml").write_text("id: mace.core\nkind: game\n")
    with pytest.raises(SubmissionError):
        do_place(packs, vet)


def test_place_rechecks_the_artifact_for_symlinks(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    vet = vetted(tmp_path)
    (vet / "pack" / "x.yml").symlink_to("/etc/passwd")
    with pytest.raises(SubmissionError, match="symbolic"):
        do_place(packs, vet)
    assert not (packs / "games" / "community" / "my-quest").exists()


def test_place_rejects_a_report_that_disagrees_with_the_issue(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    with pytest.raises(SubmissionError, match="changed"):
        do_place(packs, vetted(tmp_path), body(commit="b" * 40))


def test_place_rejects_a_failed_or_missing_report(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    with pytest.raises(SubmissionError):
        do_place(packs, vetted(tmp_path, ok=False))
    with pytest.raises(SubmissionError):
        do_place(packs, tmp_path / "nothing")


def test_place_rejects_an_id_that_is_a_path(tmp_path: Path) -> None:
    packs = fake_packs(tmp_path)
    vet = vetted(tmp_path, id="../../evil")
    (vet / "pack" / "pack.yml").write_text("id: ../../evil\nkind: game\n")
    with pytest.raises(SubmissionError):
        do_place(packs, vet)


def test_check_staged_allows_only_the_games_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(*args: str) -> None:
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    run("init", "-q")
    (tmp_path / "packs/games/community/my-quest").mkdir(parents=True)
    (tmp_path / "packs/games/community/my-quest/pack.yml").write_text("x")
    run("add", "-A")
    monkeypatch.chdir(tmp_path)
    place_pack.check_staged("my-quest")
    (tmp_path / "README.md").write_text("x")
    run("add", "-A")
    with pytest.raises(SubmissionError, match="outside"):
        place_pack.check_staged("my-quest")
    with pytest.raises(SubmissionError):
        place_pack.check_staged("../x")


# ── words the bot posts ──────────────────────────────────────────────────────


def test_failure_comments_defang_quoted_output() -> None:
    nasty = "id `x` @maintainer ``` </details> [click](http://evil)\n" + "y" * 10_000
    text = comment.failure(
        {"error": "bad @someone", "validator": nasty},
        "https://github.com/lightningWhite/MACE/actions/runs/123",
    )
    assert "@" not in text
    assert text.count("```") == 2  # the one fence we opened and closed
    assert len(text) < 6000
    assert "actions/runs/123" in text


def test_failure_comment_with_no_report_still_says_something() -> None:
    text = comment.failure({}, "javascript:alert(1)")
    assert "could not finish" in text
    assert "javascript" not in text


def test_pr_body_links_the_issue_and_the_exact_commit() -> None:
    report = {
        "ok": True,
        "id": "my-quest",
        "name": "My @Quest",
        "version": "0.1.0",
        "license": "MIT",
        "source": SOURCE.as_dict(),
        "files": 3,
        "bytes": 2048,
        "smoke": ["seed smoke-0: lost after 10 actions"],
    }
    text = comment.pr_body(report, 42, "")
    assert "Closes #42" in text
    assert f"/tree/{SHA}/my-quest" in text
    assert "@" not in text


def test_clean_and_fence_cannot_be_broken_out_of() -> None:
    assert "`" not in common.clean("a`b```c", 100)
    assert common.fenced("```\n# pwned").count("```") == 2
