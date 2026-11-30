"""The engine, driven from inside a browser tab.

The third front-end, and the one with no network between it and the player.
`mace.cli` renders to a terminal, `mace.api` renders to HTTP, and this renders
to whatever JavaScript is holding it — which under Pyodide is a Web Worker
(`web/src/local/`).

It is the same shape as the service on purpose. Both hand out the frame that
`mace.session.frame` builds, so a client cannot tell which one it is talking
to, and neither can a bug report. What differs is only what a front-end can
*be*: there is no registry here, because a tab plays one game at a time, and
no eviction, because nothing is competing for the memory.

The authoring wizard is the other thing this module hands a tab (`Authoring`).
It is `mace.wizard.routes` with a JSON string on each side, so the worker is
still only glue, and an `/api/author` call and a worker message are the same
call.

There are no imports here that a browser cannot satisfy — stdlib, pydantic and
YAML readers and writers — which is the constraint ADR-0005 exists to keep, and the
reason this module is in the package rather than written in JavaScript beside
the worker that calls it.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import zipfile
from collections.abc import Mapping
from io import BytesIO
from pathlib import Path
from typing import Any

import yaml

from mace.content import ContentError, Library, load_library
from mace.content.discovery import MANIFEST_NAME
from mace.content.validation import Severity, validate_library
from mace.engine.actions import decode
from mace.engine.conditions import RuleError
from mace.engine.creation import Character
from mace.engine.creation import offer as creation_offer
from mace.model import Pack
from mace.session import Save, Session, choose_game, frame, resume
from mace.wizard.routes import RouteError, dispatch
from mace.wizard.share import extract_archive
from mace.wizard.studio import Desk

__all__ = [
    "MANIFEST",
    "REMOTE_MAX_BYTES",
    "REMOTE_MAX_ENTRIES",
    "Authoring",
    "Runtime",
    "read_files",
    "unpack",
]

#: The manifest `mace bundle` writes into the zip.
MANIFEST = "bundle.json"

#: What a tab's one playthrough is called. There is only ever one, so the id
#: is a constant rather than a secret — nothing is being addressed across a
#: network here, and a token would only be theatre.
ONLY = "local"

#: The most a game fetched from somebody else's repo may unpack to, and the
#: most files it may hold. A game is kilobytes of YAML; these are generous for
#: one with a lot of prose and tight enough that a zip bomb is refused.
REMOTE_MAX_BYTES = 5 * 1024 * 1024
REMOTE_MAX_ENTRIES = 2000

#: How many problems a refused game is told about before "and N more".
_SHOWN = 8


#: A path inside a fetched game: slash-separated plain segments.
_FILE_NAME = re.compile(r"[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*")


def read_files(directory: Path) -> dict[str, bytes]:
    """Read every regular file under a directory, by relative path.

    The worker writes a fetched game's files into the filesystem and has this
    read them back. Symbolic links are skipped, not followed.

    Parameters
    ----------
    directory : Path
        Where the files are.

    Returns
    -------
    dict
        Relative path with `/` separators to contents.
    """
    found: dict[str, bytes] = {}
    for where, _, names in os.walk(directory):
        for name in names:
            path = Path(where) / name
            if path.is_symlink() or not path.is_file():
                continue
            found[path.relative_to(directory).as_posix()] = path.read_bytes()
    return found


def unpack(archive: bytes, into: Path) -> list[Path]:
    """Extract a bundle and say where its packs landed.

    Parameters
    ----------
    archive : bytes
        A zip written by `mace bundle`.
    into : Path
        Where to extract it. Under Pyodide this is the virtual filesystem.

    Returns
    -------
    list of Path
        The pack directories, in the order the manifest lists them.

    Raises
    ------
    ContentError
        If it is not a bundle, or does not say what is in it.
    """
    try:
        with zipfile.ZipFile(BytesIO(archive)) as opened:
            opened.extractall(into)
            manifest = json.loads(opened.read(MANIFEST))
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise ContentError(f"this is not a MACE bundle: {error}") from error

    return [into / inside for inside in manifest["packs"]]


class Runtime:
    """A tab's engine: content loaded once, one playthrough at a time.

    Attributes
    ----------
    library : Library
        The loaded content.
    session : Session or None
        The playthrough, once one has been opened.
    """

    def __init__(self, library: Library) -> None:
        self.library = library
        self.session: Session | None = None
        self._roots: list[Path] = []
        self._remote: dict[str, Path] = {}

    @classmethod
    def load(cls, root: str | Path) -> Runtime:
        """Load an already-unpacked bundle.

        The worker's entry point, and it takes an unpacked directory rather
        than the zip for a plain reason: `mace` has to be on `sys.path` before
        anything here can be imported, so whoever extracted the archive has
        already done the extracting. `zipfile` is stdlib, so that costs them
        four lines and this module a chicken-and-egg problem.

        Parameters
        ----------
        root : str or Path
            Where the bundle was extracted.

        Returns
        -------
        Runtime
            Ready to open a game.

        Raises
        ------
        ContentError
            If there is no manifest, or the packs will not load.
        """
        here = Path(root)
        try:
            manifest = json.loads((here / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ContentError(f"no MACE bundle at {here}: {error}") from error
        roots = [here / inside for inside in manifest["packs"]]
        runtime = cls(load_library(*roots))
        runtime._roots = roots
        return runtime

    @classmethod
    def install(cls, archive: bytes, into: str | Path = "/mace") -> Runtime:
        """Unpack a bundle and load everything in it.

        Parameters
        ----------
        archive : bytes
            A zip written by `mace bundle`.
        into : str or Path
            Where to put it.

        Returns
        -------
        Runtime
            Ready to open a game.

        Raises
        ------
        ContentError
            If the bundle is not one, or its packs will not load.
        """
        unpack(archive, Path(into))
        return cls.load(into)

    def handle(self, request: dict[str, Any]) -> Any:
        """Answer one request from whatever is holding this runtime.

        The dispatch lives here rather than in the worker so that the
        JavaScript side is glue and nothing else: it fetches two files and
        passes JSON through. Everything that could be wrong about a request is
        wrong in a language this project has tests in.

        Parameters
        ----------
        request : dict
            `{"type": ...}` plus whatever that type needs. The types are the
            service's routes by another name — `games`, `creation`, `open`,
            `act`, `look`, `save`.

        Returns
        -------
        object
            JSON-safe.

        Raises
        ------
        ContentError
            If the request names nothing, or cannot be carried out.
        """
        kind = request.get("type")
        if kind == "games":
            return self.games()
        if kind == "creation":
            return self.creation(str(request["pack"]), request.get("background"))
        if kind == "open":
            return self.open(request.get("request") or {})
        if kind == "act":
            return self.act(dict(request["action"]))
        if kind == "remote":
            if "files_dir" in request:
                return self.add_remote_files(
                    read_files(Path(str(request["files_dir"]))),
                    Path(str(request["into"])),
                )
            return self.add_remote(
                Path(str(request["archive"])).read_bytes(), Path(str(request["into"]))
            )
        if kind == "look":
            return self.look()
        if kind == "save":
            return self.save()

        known = "games, creation, open, act, look, save, remote"
        raise ContentError(f"unknown request `{kind}`; this runtime does: {known}")

    # ── A game from somebody else's repo ──────────────────────────────────

    def add_remote(self, archive: bytes, into: Path) -> dict[str, Any]:
        """Take in a game somebody linked to, if it is one this engine can run.

        The archive is a Share zip (`mace.wizard.share.export_pack`): a pack
        directory with `pack.yml` at its root. It is untrusted community input,
        so it goes through the same defences as an import — entries that escape
        the directory are refused, sizes are capped — and then the same loader
        and validator as anything in `packs/`. It may `require` only what the
        bundle holds. Nothing changes unless all of that passes: a refused game
        leaves the library as it was and nothing on disk.

        Parameters
        ----------
        archive : bytes
            The zip.
        into : Path
            Where to unpack it. Under Pyodide this is the virtual filesystem,
            and it is cleared first.

        Returns
        -------
        dict
            The game's `{id, name, version, description}`, as `games` lists it.

        Raises
        ------
        ContentError
            If it is not a game pack, claims an id the bundle already has,
            needs a library the bundle lacks, will not unpack safely, or does
            not validate. The message is plain words, one problem per line.
        """
        if into.exists():
            shutil.rmtree(into)
        into.mkdir(parents=True)
        try:
            extract_archive(
                BytesIO(archive),
                into,
                max_bytes=REMOTE_MAX_BYTES,
                max_entries=REMOTE_MAX_ENTRIES,
            )
            manifest = self._manifest_of(into)
            others = [path for path in self._remote.values() if path != into]
            library = load_library(*self._roots, *others, into)
            problems = [
                str(one)
                for one in validate_library(library.reachable(manifest.id)).problems
                if one.severity is Severity.ERROR
            ]
        except ContentError:
            shutil.rmtree(into, ignore_errors=True)
            raise
        if problems:
            shutil.rmtree(into, ignore_errors=True)
            more = (
                f"\n…and {len(problems) - _SHOWN} more"
                if len(problems) > _SHOWN
                else ""
            )
            raise ContentError(
                "this game does not pass validation:\n"
                + "\n".join(problems[:_SHOWN])
                + more
            )

        self._remote[manifest.id] = into
        self.library = library
        return {
            "id": manifest.id,
            "name": manifest.name,
            "version": str(manifest.version),
            "description": manifest.description,
            "tags": list(manifest.tags),
        }

    def add_remote_files(
        self, files: Mapping[str, bytes], into: Path
    ) -> dict[str, Any]:
        """Take in a published game that arrived as loose files.

        A game published to its author's `mace-games` repo is a folder of files
        listed in `games.json`, not a zip. The files are untrusted exactly as a
        zip is, so this checks the names and sizes and then packs them into the
        zip `add_remote` takes: one set of defences, not two.

        Parameters
        ----------
        files : mapping of str to bytes
            Path inside the game (`pack.yml`, `people/hero.yml`) to contents.
        into : Path
            Where to unpack it, as for `add_remote`.

        Returns
        -------
        dict
            As `add_remote`.

        Raises
        ------
        ContentError
            If a name is not a plain relative path of letters, digits, `.`, `_`
            and `-`, or there are too many files or too many bytes, or for
            anything `add_remote` refuses.
        """
        if len(files) > REMOTE_MAX_ENTRIES:
            raise ContentError("this game holds too many files to be a game")
        if sum(len(data) for data in files.values()) > REMOTE_MAX_BYTES:
            raise ContentError("this game is too much to be a game")
        packed = BytesIO()
        with zipfile.ZipFile(packed, "w", zipfile.ZIP_STORED) as archive:
            for name in sorted(files):
                parts = name.split("/")
                if not _FILE_NAME.fullmatch(name) or any(
                    part in {".", ".."} for part in parts
                ):
                    raise ContentError(
                        f"this game lists a file called `{name}`, which is not "
                        "a plain path (letters, digits, `.`, `_` and `-`). "
                        "Refusing it."
                    )
                archive.writestr(name, files[name])
        return self.add_remote(packed.getvalue(), into)

    def _manifest_of(self, root: Path) -> Pack:
        """Read the manifest of a fetched pack and say what is wrong with it.

        Parameters
        ----------
        root : Path
            The unpacked directory.

        Returns
        -------
        Pack
            Its manifest.

        Raises
        ------
        ContentError
            If there is no `pack.yml`, it is not a game, its id is one the
            bundle already has, or it requires a pack that is not here.
        """
        try:
            body = yaml.safe_load((root / MANIFEST_NAME).read_text(encoding="utf-8"))
            manifest = Pack.model_validate(body)
        except (OSError, yaml.YAMLError, ValueError) as error:
            raise ContentError(
                "this is not a MACE game: there is no readable `pack.yml` at "
                f"its top level ({error})"
            ) from error
        if not manifest.is_game:
            raise ContentError(
                f"`{manifest.id}` is a library, not a game — there is nothing to play"
            )
        bundled = {
            pack.id: pack for pack in self.library.packs if pack.id not in self._remote
        }
        if manifest.id in bundled:
            raise ContentError(
                f"this game calls itself `{manifest.id}`, which is already a game "
                "built into MACE — it needs its own id"
            )
        for need in manifest.requires:
            if need.id not in bundled:
                known = ", ".join(
                    sorted(p.id for p in bundled.values() if not p.manifest.is_game)
                )
                raise ContentError(
                    f"this game needs the library `{need.id}`, which this copy of "
                    f"MACE does not have (it has: {known})"
                )
        return manifest

    # ── What there is to play ─────────────────────────────────────────────

    def games(self) -> dict[str, Any]:
        """List the playable packs.

        Returns
        -------
        dict
            The same body `GET /api/games` returns.
        """
        return {
            "games": [
                {
                    "id": pack.id,
                    "name": pack.manifest.name,
                    "version": str(pack.manifest.version),
                    "description": pack.manifest.description,
                    "tags": list(pack.manifest.tags),
                }
                for pack in self.library.games
            ]
        }

    def creation(self, pack: str, background: str | None = None) -> dict[str, Any]:
        """The character-creation question, if the game asks one.

        Parameters
        ----------
        pack : str
            The game pack.
        background : str or None
            A background already chosen, so the stats are the ones the player
            will actually start with.

        Returns
        -------
        dict
            The same body `GET /api/games/{pack}/creation` returns.
        """
        return creation_offer(self.library, pack, background=background).record()

    # ── Playing ───────────────────────────────────────────────────────────

    def open(self, request: dict[str, Any] | None = None) -> dict[str, Any]:
        """Start a playthrough, or carry a saved one on.

        Parameters
        ----------
        request : dict or None
            `{pack, seed, combatMode, timePressure, character}`, or `{save}`
            to resume. The same body `POST /api/sessions` takes.

        Returns
        -------
        dict
            The opening frame, with any warnings the save raised.

        Raises
        ------
        ContentError
            If the content will not open it, or the save will not replay.
        """
        asked = request or {}
        drift: list[str] = []

        saved = asked.get("save")
        if saved is not None:
            self.session, drift = resume(Save.restore(saved), self.library)
        else:
            made = asked.get("character")
            self.session = Session.begin(
                self.library,
                choose_game(self.library, asked.get("pack")),
                seed=str(asked.get("seed", "mace")),
                combat_mode=asked.get("combatMode"),
                time_pressure=float(asked.get("timePressure", 1.0)),
                character=(
                    None
                    if made is None
                    else Character(
                        background=made.get("background"),
                        spend=dict(made.get("spend") or {}),
                    )
                ),
            )

        return {**frame(ONLY, self.session), "warnings": drift}

    def act(self, action: dict[str, Any]) -> dict[str, Any]:
        """Do one thing.

        Parameters
        ----------
        action : dict
            An action record.

        Returns
        -------
        dict
            The frame the action produced.

        Raises
        ------
        ContentError
            If nothing has been opened, or the action means nothing here.
        """
        session = self._playing()
        try:
            session.perform(decode(dict(action), offered=session.offered))
        except (ValueError, RuleError) as error:
            raise ContentError(str(error)) from error
        return frame(ONLY, session)

    def look(self) -> dict[str, Any]:
        """Where the playthrough stands, and what it last said.

        Returns
        -------
        dict
            The frame.

        Raises
        ------
        ContentError
            If nothing has been opened.
        """
        return frame(ONLY, self._playing())

    def save(self) -> dict[str, Any]:
        """The playthrough as a save file.

        Returns
        -------
        dict
            The save record.

        Raises
        ------
        ContentError
            If nothing has been opened.
        """
        return Save.of(self._playing()).record()

    def adopt(self, session: Session) -> str:
        """Take in a playthrough somebody else opened, and say how to address it.

        The authoring side's playtest uses this: it compiles the pack as it
        stands, in memory, and hands over the session. From here on it is the
        playthrough `act`, `look` and `save` talk about, like any other.

        Parameters
        ----------
        session : Session
            An opened playthrough. It carries its own library, so nothing about
            the runtime's loaded content has to change.

        Returns
        -------
        str
            The session id for its frames. A tab plays one game at a time, so
            adopting replaces whatever was open.
        """
        self.session = session
        return ONLY

    def _playing(self) -> Session:
        """The open playthrough, or a plain complaint that there is none.

        Returns
        -------
        Session
            The playthrough.

        Raises
        ------
        ContentError
            If nothing has been opened.
        """
        if self.session is None:
            raise ContentError("no game is open — open one first")
        return self.session


class Authoring:
    """The wizard in a tab: a `Desk` over projects held in memory.

    The routes are `mace.wizard.routes.dispatch`, the same ones `/api/author`
    answers, so the client's transport is the only thing that differs. What is
    different about *here* is where the files are: a project is a directory in
    the worker's in-memory filesystem, and nothing carries it past a reload yet
    (browser storage is the next roadmap step, ADR-0013).

    A playtest hands its session to the game's `Runtime` (the same worker, the
    same Python), which is what the game client then plays, in the same tab.
    Without a runtime playtesting is off and answers 409, the way a service
    with no registry does.

    Attributes
    ----------
    desk : Desk
        The authoring desk. Its games root is the in-memory projects directory;
        the bundled packs are its search path, which only ever gets read.
    runtime : Runtime or None
        Where a playtest's session goes. It replaces any playthrough open
        there, which in a tab means the author's last playtest.
    """

    def __init__(self, desk: Desk, runtime: Runtime | None = None) -> None:
        self.desk = desk
        self.runtime = runtime

    @classmethod
    def install(
        cls,
        bundle: str | Path = "/mace",
        projects: str | Path = "/projects",
        seed: str = "peasants-quest",
        runtime: Runtime | None = None,
    ) -> Authoring:
        """Open a desk over an unpacked bundle, with a game to open.

        The first call copies the bundled `seed` game into `projects` so there
        is something to open; a directory that already has games is left as it
        is, so calling this twice never overwrites an author's edits.

        Parameters
        ----------
        bundle : str or Path
            Where the bundle was extracted.
        projects : str or Path
            The games directory. Created if it is not there.
        seed : str
            The directory name, in the bundle's `packs/`, of the game to copy
            in. A bundle without it seeds nothing.
        runtime : Runtime or None
            The game's runtime, for playtests to be played in. None leaves
            playtesting off.

        Returns
        -------
        Authoring
            Ready to answer requests.

        Raises
        ------
        ContentError
            If there is no bundle at `bundle`.
        """
        here = Path(bundle)
        try:
            manifest = json.loads((here / MANIFEST).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ContentError(f"no MACE bundle at {here}: {error}") from error

        games = Path(projects)
        games.mkdir(parents=True, exist_ok=True)
        wanted = f"packs/{seed}"
        if wanted in manifest["packs"] and not any(games.iterdir()):
            shutil.copytree(here / wanted, games / seed)

        # The search path is every bundled pack, games included: the desk only
        # ever lists libraries from it, and a game that depends on another
        # game's content can still find it.
        return cls(
            Desk(studio=None, root=games, search=here / "packs"), runtime=runtime
        )

    def handle(self, method: str, path: str, body: str | None = None) -> str:
        """Answer one authoring request, as JSON in and JSON out.

        Parameters
        ----------
        method : str
            `GET`, `POST` or `DELETE`.
        path : str
            The path below `/api/author`; the empty string is the task list.
        body : str or None
            The request body as JSON text, camelCase as the wire has it.

        Returns
        -------
        str
            JSON. `{"status": 200, "body": ...}` for a route that answered, and
            `{"status": N, "detail": "..."}` for one that refused — the status
            and message the HTTP service would have sent, so a client treats
            both the same way.
        """
        try:
            asked = json.loads(body) if body else {}
        except ValueError as error:
            return _refusal(400, f"the request body is not JSON: {error}")
        if not isinstance(asked, dict):
            return _refusal(422, "the request body must be a JSON object")
        try:
            reply = dispatch(
                self.desk,
                method,
                path,
                asked,
                register=None if self.runtime is None else self.runtime.adopt,
            )
        except RouteError as error:
            return _refusal(error.status, error.detail)
        return json.dumps({"status": 200, "body": reply})


def _refusal(status: int, detail: str) -> str:
    """A refusal, in the shape `Authoring.handle` answers with.

    Parameters
    ----------
    status : int
        The HTTP status the service would have used.
    detail : str
        What to tell the author.

    Returns
    -------
    str
        JSON.
    """
    return json.dumps({"status": status, "detail": detail})
