"""Playing a game fetched from somebody else's repo, the way the worker does.

The worker downloads a Share zip, writes it into the tab's filesystem and asks
`Runtime.add_remote` to take it in. Everything here is about that step: the
zip is untrusted community input, so what matters is what it refuses, and that
a refusal leaves the runtime exactly as it was.
"""

import zipfile
from io import BytesIO
from pathlib import Path

import pytest
import yaml

from conftest import game_pack, write_pack
from mace.browser import Runtime
from mace.cli.bundle import bundle
from mace.content import ContentError
from mace.wizard.project import Project
from mace.wizard.share import publish_to_directory

UP = "." * 2


def zipped(pack: Path, extra: dict[str, str] | None = None) -> bytes:
    """A pack directory as a Share zip, plus any extra entries.

    Parameters
    ----------
    pack : Path
        The pack directory.
    extra : dict or None
        Entry name to text, written as given.

    Returns
    -------
    bytes
        The zip.
    """
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for path in sorted(pack.rglob("*")):
            if path.is_file():
                archive.write(path, str(path.relative_to(pack)))
        for name, text in (extra or {}).items():
            archive.writestr(name, text)
    return out.getvalue()


@pytest.fixture
def runtime(tmp_path: Path) -> Runtime:
    """A runtime over a bundle of one library and one game, like the site's.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.

    Returns
    -------
    Runtime
        Ready to take a remote game in.
    """
    packs = tmp_path / "packs"
    write_pack(packs, "core")
    game_pack(packs)
    written, _ = bundle([packs], tmp_path / "bundle.zip")
    return Runtime.install(written.read_bytes(), into=tmp_path / "unpacked")


def fetched(tmp_path: Path, name: str = "mine") -> bytes:
    """A good remote game, zipped.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.
    name : str
        Its pack id.

    Returns
    -------
    bytes
        The zip.
    """
    return zipped(game_pack(tmp_path / f"theirs-{name}", pack_id=name))


def needing(tmp_path: Path, library: str) -> bytes:
    """A game that requires a library.

    Parameters
    ----------
    tmp_path : Path
        Pytest's temporary directory.
    library : str
        The pack id it requires.

    Returns
    -------
    bytes
        The zip.
    """
    pack = game_pack(tmp_path / "theirs-needy", pack_id="needy")
    manifest = yaml.safe_load((pack / "pack.yml").read_text())
    manifest["requires"] = [{"id": library, "version": "^0.1"}]
    (pack / "pack.yml").write_text(yaml.safe_dump(manifest))
    return zipped(pack)


def test_a_good_game_is_taken_in_and_can_be_played(
    runtime: Runtime, tmp_path: Path
) -> None:
    told = runtime.add_remote(fetched(tmp_path), tmp_path / "remote" / "o" / "r")
    assert told["id"] == "mine"
    assert {game["id"] for game in runtime.games()["games"]} == {"tiny", "mine"}
    assert runtime.open({"pack": "mine"})["view"]
    assert (tmp_path / "remote" / "o" / "r" / "pack.yml").is_file()


def test_the_request_the_worker_sends_does_the_same(
    runtime: Runtime, tmp_path: Path
) -> None:
    archive = tmp_path / "fetched.zip"
    archive.write_bytes(fetched(tmp_path))
    told = runtime.handle(
        {"type": "remote", "archive": str(archive), "into": str(tmp_path / "here")}
    )
    assert told["id"] == "mine"


def test_two_remote_games_can_be_open_in_one_tab(
    runtime: Runtime, tmp_path: Path
) -> None:
    runtime.add_remote(fetched(tmp_path, "one"), tmp_path / "a")
    runtime.add_remote(fetched(tmp_path, "two"), tmp_path / "b")
    ids = {game["id"] for game in runtime.games()["games"]}
    assert ids == {"tiny", "one", "two"}


def test_fetching_the_same_game_again_replaces_it(
    runtime: Runtime, tmp_path: Path
) -> None:
    archive = fetched(tmp_path)
    runtime.add_remote(archive, tmp_path / "a")
    runtime.add_remote(archive, tmp_path / "a")
    assert [g["id"] for g in runtime.games()["games"]].count("mine") == 1


def test_a_game_that_needs_a_bundled_library_is_fine(
    runtime: Runtime, tmp_path: Path
) -> None:
    told = runtime.add_remote(needing(tmp_path, "core"), tmp_path / "a")
    assert told["id"] == "needy"


def test_a_missing_library_is_named(runtime: Runtime, tmp_path: Path) -> None:
    with pytest.raises(ContentError, match="library `elven.core`") as caught:
        runtime.add_remote(needing(tmp_path, "elven.core"), tmp_path / "a")
    assert "(it has: core)" in caught.value.message
    assert not (tmp_path / "a").exists()


def test_a_game_that_fails_validation_says_why_and_changes_nothing(
    runtime: Runtime, tmp_path: Path
) -> None:
    broken = game_pack(
        tmp_path / "theirs",
        pack_id="broken",
        game={"player": {"entity": "hero", "startLocation": "nowhere"}},
    )
    before = runtime.library
    with pytest.raises(ContentError, match="does not pass validation") as caught:
        runtime.add_remote(zipped(broken), tmp_path / "a")
    assert "nowhere" in caught.value.message
    assert runtime.library is before
    assert not (tmp_path / "a").exists()


def test_a_zip_that_escapes_is_refused(runtime: Runtime, tmp_path: Path) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="sneaky")
    evil = zipped(pack, {f"{UP}/escaped.txt": "gotcha"})
    with pytest.raises(ContentError, match="outside"):
        runtime.add_remote(evil, tmp_path / "deep" / "a")
    assert not (tmp_path / "deep" / "escaped.txt").exists()
    assert not (tmp_path / "escaped.txt").exists()


def test_an_absolute_entry_is_refused(runtime: Runtime, tmp_path: Path) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="sneaky")
    with pytest.raises(ContentError, match="absolute"):
        runtime.add_remote(zipped(pack, {"/etc/x": "no"}), tmp_path / "a")


def test_something_that_is_not_a_zip_is_refused(
    runtime: Runtime, tmp_path: Path
) -> None:
    with pytest.raises(ContentError, match="not a zip"):
        runtime.add_remote(b"<html>404: Not Found</html>", tmp_path / "a")


def test_a_zip_with_no_manifest_is_not_a_game(runtime: Runtime, tmp_path: Path) -> None:
    out = BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("readme.txt", "hello")
    with pytest.raises(ContentError, match="not a MACE game"):
        runtime.add_remote(out.getvalue(), tmp_path / "a")


def test_a_library_is_not_a_game(runtime: Runtime, tmp_path: Path) -> None:
    pack = write_pack(tmp_path / "theirs", "just-a-lib")
    with pytest.raises(ContentError, match="not a game"):
        runtime.add_remote(zipped(pack), tmp_path / "a")


def test_a_game_cannot_take_a_bundled_id(runtime: Runtime, tmp_path: Path) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="tiny")
    with pytest.raises(ContentError, match="already a game built into MACE"):
        runtime.add_remote(zipped(pack), tmp_path / "a")
    assert len(runtime.games()["games"]) == 1


def test_too_many_files_is_refused(
    runtime: Runtime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mace.browser.REMOTE_MAX_ENTRIES", 2)
    with pytest.raises(ContentError, match="too many files"):
        runtime.add_remote(fetched(tmp_path), tmp_path / "a")


def test_too_much_is_refused(
    runtime: Runtime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("mace.browser.REMOTE_MAX_BYTES", 10)
    with pytest.raises(ContentError, match="too much"):
        runtime.add_remote(fetched(tmp_path), tmp_path / "a")


# ── A published game: loose files listed by games.json, not a zip ──────────


def loose(pack: Path) -> dict[str, bytes]:
    """A pack directory as the files a client fetched, by relative path."""
    return {
        path.relative_to(pack).as_posix(): path.read_bytes()
        for path in sorted(pack.rglob("*"))
        if path.is_file()
    }


def test_loose_files_are_taken_in_like_a_zip(runtime: Runtime, tmp_path: Path) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="mine")
    told = runtime.add_remote_files(loose(pack), tmp_path / "remote" / "o" / "r")
    assert told["id"] == "mine"
    assert runtime.open({"pack": "mine"})["view"]
    assert (tmp_path / "remote" / "o" / "r" / "pack.yml").is_file()


def test_the_worker_hands_loose_files_over_as_a_directory(
    runtime: Runtime, tmp_path: Path
) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="mine")
    told = runtime.handle(
        {"type": "remote", "files_dir": str(pack), "into": str(tmp_path / "here")}
    )
    assert told["id"] == "mine"


@pytest.mark.parametrize(
    "name",
    [
        f"{UP}/escaped.yml",
        f"a/{UP}/b.yml",
        "/etc/x",
        "a//b.yml",
        "a\\b.yml",
        "has space.yml",
        "./x.yml",
        "",
    ],
)
def test_loose_files_with_hostile_names_are_refused(
    runtime: Runtime, tmp_path: Path, name: str
) -> None:
    pack = game_pack(tmp_path / "theirs", pack_id="sneaky")
    files = {**loose(pack), name: b"x"}
    with pytest.raises(ContentError, match="not a plain path"):
        runtime.add_remote_files(files, tmp_path / "deep" / "a")
    assert not (tmp_path / "deep").exists()
    assert not (tmp_path / "escaped.yml").exists()


def test_loose_files_obey_the_same_caps(
    runtime: Runtime, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    files = loose(game_pack(tmp_path / "theirs", pack_id="mine"))
    monkeypatch.setattr("mace.browser.REMOTE_MAX_ENTRIES", 2)
    with pytest.raises(ContentError, match="too many files"):
        runtime.add_remote_files(files, tmp_path / "a")
    monkeypatch.setattr("mace.browser.REMOTE_MAX_ENTRIES", 2000)
    monkeypatch.setattr("mace.browser.REMOTE_MAX_BYTES", 10)
    with pytest.raises(ContentError, match="too much"):
        runtime.add_remote_files(files, tmp_path / "a")
    assert not (tmp_path / "a").exists()


def test_loose_files_are_validated_and_must_hold_a_manifest(
    runtime: Runtime, tmp_path: Path
) -> None:
    with pytest.raises(ContentError, match="not a MACE game"):
        runtime.add_remote_files({"readme.txt": b"hello"}, tmp_path / "a")
    broken = game_pack(
        tmp_path / "theirs",
        pack_id="broken",
        game={"player": {"entity": "hero", "startLocation": "nowhere"}},
    )
    with pytest.raises(ContentError, match="does not pass validation"):
        runtime.add_remote_files(loose(broken), tmp_path / "b")
    with pytest.raises(ContentError, match="already a game built into MACE"):
        runtime.add_remote_files(
            loose(game_pack(tmp_path / "again", pack_id="tiny")), tmp_path / "c"
        )


def test_a_published_layout_round_trips_into_a_playable_game(
    runtime: Runtime, tmp_path: Path
) -> None:
    """What `mace publish` writes is what the client fetches and loads."""
    pack = game_pack(tmp_path / "authored", pack_id="mine")
    repo = tmp_path / "mace-games"
    repo.mkdir()
    made = publish_to_directory(Project.open(pack, tmp_path), repo)
    fetched_files = {
        path: (repo / "mine" / path).read_bytes() for path in made.entry["files"]
    }
    told = runtime.add_remote_files(fetched_files, tmp_path / "remote" / "x")
    assert told["id"] == "mine"
