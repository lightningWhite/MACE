"""The authoring routes as plain functions over a `Desk`.

`mace.api.author` is the HTTP face of these and `mace.browser` will be the
other, the way `mace.session.frame` is shared by the play service and the tab.
Everything an authoring client can ask lives here once: one function per
route, taking a `Desk` and plain values, returning the JSON-safe dict the
route answers with. `dispatch` finds the function for a method and path, for a
caller with no web framework to do the finding.

Failures are `RouteError`, which carries the HTTP status and message the
service has always answered with. The service turns one into an
`HTTPException`; a worker turns one into a rejected promise. Neither has to
know which situations are a 404 and which a 400.

Imports are stdlib, pydantic and the rest of `mace.wizard` — nothing a browser
cannot satisfy (ADR-0005), so nothing here may import fastapi or starlette.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel

from mace.content import ContentError
from mace.session import Session
from mace.session import frame as frame_of
from mace.wizard.notes import PlaytestSetup
from mace.wizard.playtest import start_from
from mace.wizard.share import export_pack
from mace.wizard.studio import Desk, Studio, Unknown, frame

__all__ = [
    "Answer",
    "Built",
    "Made",
    "NewGame",
    "OpenGame",
    "Request",
    "Road",
    "RouteError",
    "Trial",
    "dispatch",
]

#: What a playtest hands its session to, so it can be addressed by id. The
#: service passes its registry's `add`; a tab has nowhere to put one yet.
Register = Callable[[Session], str]


class RouteError(Exception):
    """A route refused, with the status the HTTP service answers it with.

    Parameters
    ----------
    status : int
        The HTTP status code.
    detail : str
        What to tell the author.

    Attributes
    ----------
    status : int
        The HTTP status code.
    detail : str
        What to tell the author.
    """

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


class Request(BaseModel):
    """Base for request bodies: camelCase in, snake_case in Python."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class Answer(Request):
    """One question answered.

    The value is the authored one, not typed text — a browser has already
    turned a click into `fantasy.core:gold`, and a parser here would be a
    second, worse copy of the field types.

    Attributes
    ----------
    collection : str
        Which collection, or `game` for the manifest.
    step : str
        Which question.
    object : str or None
        Which object. Absent for the manifest.
    value : object
        The answer. None clears the field.
    """

    collection: str
    step: str
    object: str | None = None
    value: Any = None


class Made(Request):
    """A new object, asked for with as little as its name.

    Attributes
    ----------
    name : str
        What the author called it. The id is derived from it.
    section : str or None
        The section it is being made in, for the fields that section fixes.
    answers : dict
        Any other steps already answered, by step id.
    """

    name: str
    section: str | None = None
    answers: dict[str, Any] = {}  # noqa: RUF012 — pydantic copies per instance


class Road(Request):
    """A road to draw between two places.

    Attributes
    ----------
    origin, destination : str
        Local ids of the two places.
    ticks : int
        How long it takes in fair weather.
    name : str or None
        What to call it. None names it after where it goes.
    """

    origin: str
    destination: str
    ticks: int = 1
    name: str | None = None


class Trial(Request):
    """Where and how to open a playtest.

    Every field is a session-opening parameter, the way the seed is, so a
    playtest is an ordinary replayable session rather than a special mode.

    Attributes
    ----------
    seed : str
        Fixed by default, so a change in the pack is the only variable.
    start_location : str or None
        Where to begin, overriding the game's own start.
    start_tick : int or None
        When to begin.
    weather : str or None
        A condition to open in, whatever the climate would have rolled.
    items : dict
        Extra kit, by reference.
    background : str or None
        Which background to create the protagonist with.
    spend : dict
        Where the creation points went.
    combat_mode : str or None
        Which combat presentation to use.
    """

    seed: str = "mace"
    start_location: str | None = None
    start_tick: int | None = None
    weather: str | None = None
    items: dict[str, int] = {}  # noqa: RUF012 — pydantic copies per instance
    background: str | None = None
    spend: dict[str, int] = {}  # noqa: RUF012 — pydantic copies per instance
    combat_mode: str | None = None


class NewGame(Request):
    """A new game pack, asked for with as little as its title.

    Attributes
    ----------
    name : str
        Its title. The id and directory are derived from it.
    discard : bool
        Go ahead even though the pack open now has unsaved edits, and lose
        them.
    requires : dict
        Pack id to version range — which libraries it builds on.
    """

    name: str
    requires: dict[str, str] = {}  # noqa: RUF012 — pydantic copies per instance
    discard: bool = False


class OpenGame(Request):
    """Which existing game pack to switch to.

    Attributes
    ----------
    pack : str
        Its id, as `GET /api/author/games` lists it.
    discard : bool
        Switch even though the pack open now has unsaved edits, and lose
        them.
    """

    pack: str
    discard: bool = False


class Built(Request):
    """A cascade's answers, to be turned into content.

    Attributes
    ----------
    kind : str
        `conditions` or `effects`.
    tag : str
        Which one to build.
    answers : dict
        Ask key to the author's answer.
    """

    kind: str
    tag: str
    answers: dict[str, Any] = {}  # noqa: RUF012 — pydantic copies per instance


# ── Helpers ───────────────────────────────────────────────────────────────


def current(desk: Desk) -> Studio:
    """The open pack, or a clear refusal when there is none.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    Studio
        The open pack.

    Raises
    ------
    RouteError
        409, when nothing is open yet.
    """
    if desk.studio is None:
        raise RouteError(409, "no pack open — pick one first")
    return desk.studio


def screened(desk: Desk, screen: dict[str, Any] | None = None) -> dict[str, Any]:
    """Wrap a screen in the frame every reply carries.

    Parameters
    ----------
    desk : Desk
        The desk.
    screen : dict or None
        Whatever was asked for.

    Returns
    -------
    dict
        The frame.
    """
    return frame(current(desk), screen)


def found(read: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Run a studio lookup, turning a missing screen into a 404.

    Parameters
    ----------
    read : callable
        The lookup.

    Returns
    -------
    dict
        The screen.

    Raises
    ------
    RouteError
        404, with what the studio said about it.
    """
    try:
        return read()
    except Unknown as error:
        raise RouteError(404, str(error)) from error


# ── Which pack ────────────────────────────────────────────────────────────


def games(desk: Desk) -> dict[str, Any]:
    """Every authorable game pack, for a picker to offer.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        `games`, and which one (if any) is open right now.

    Raises
    ------
    RouteError
        404 if this process has no games directory configured.
    """
    try:
        listed = desk.games()
    except ContentError as error:
        raise RouteError(404, str(error)) from error
    opened = None if desk.studio is None else desk.studio.project.manifest.id
    return {"games": listed, "open": opened}


def libraries(desk: Desk) -> dict[str, Any]:
    """Every library pack a new game could depend on.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        `libraries`.

    Raises
    ------
    RouteError
        404 if this process has no dependency directory configured.
    """
    try:
        listed = desk.libraries()
    except ContentError as error:
        raise RouteError(404, str(error)) from error
    return {"libraries": listed}


def new_game(desk: Desk, body: NewGame) -> dict[str, Any]:
    """Start a new game pack and open it.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : NewGame
        Its title, and what it depends on.

    Returns
    -------
    dict
        The frame, with the newly opened pack's task list.

    Raises
    ------
    RouteError
        400 if it cannot be made — including unsaved edits in whatever was
        open before.
    """
    try:
        desk.create(body.name, body.requires, discard=body.discard)
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk)


def open_game(desk: Desk, body: OpenGame) -> dict[str, Any]:
    """Switch to an existing game pack.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : OpenGame
        Which one.

    Returns
    -------
    dict
        The frame, with the newly opened pack's task list.

    Raises
    ------
    RouteError
        400 if it cannot be opened — including unsaved edits in whatever was
        open before, or no such game.
    """
    try:
        desk.open(body.pack, discard=body.discard)
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk)


# ── Reading ───────────────────────────────────────────────────────────────


def overview(desk: Desk) -> dict[str, Any]:
    """The task list, and nothing else.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        `{"open": False}` when nothing is open yet — the client's cue to offer
        the games list instead — or the frame, with no screen.
    """
    if desk.studio is None:
        return {"open": False}
    return screened(desk)


def vocabulary(desk: Desk) -> dict[str, Any]:
    """The condition and effect cascades, with this pack's options on them.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        `conditions` and `effects`.
    """
    return current(desk).vocabulary()


def atlas(desk: Desk) -> dict[str, Any]:
    """The world map as the author has drawn it so far.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        Places and roads.
    """
    return current(desk).atlas()


def preview(desk: Desk, collection: str, object_id: str) -> dict[str, Any]:
    """One object as the engine will see it, not as the file writes it.

    Parameters
    ----------
    desk : Desk
        The desk.
    collection : str
        Which collection.
    object_id : str
        The object's local id.

    Returns
    -------
    dict
        The preview.

    Raises
    ------
    RouteError
        404 if it is not there.
    """
    return found(lambda: current(desk).preview(collection, object_id))


def graph(desk: Desk) -> dict[str, Any]:
    """Every scene, what leads to it, and what it leads to.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The graph, with reachability already worked out.
    """
    return current(desk).graph()


def link(desk: Desk, body: Road) -> dict[str, Any]:
    """Draw a road between two places, and the ways onto it.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Road
        Where it goes and how long it takes.

    Returns
    -------
    dict
        The frame, with the map as it now stands.

    Raises
    ------
    RouteError
        400 if it cannot be drawn.
    """
    try:
        current(desk).link(body.origin, body.destination, body.ticks, name=body.name)
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, current(desk).atlas())


def unlink(desk: Desk, route_id: str) -> dict[str, Any]:
    """Rub out a road, and the ways onto it.

    Parameters
    ----------
    desk : Desk
        The desk.
    route_id : str
        The road's local id.

    Returns
    -------
    dict
        The frame, with the map as it now stands.

    Raises
    ------
    RouteError
        404 if there was nothing to rub out.
    """
    if not current(desk).unlink(route_id):
        raise RouteError(404, f"there is no `{route_id}` to rub out")
    return screened(desk, current(desk).atlas())


def problems(desk: Desk) -> dict[str, Any]:
    """Everything the validator found, worst first.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The problem list.
    """
    return {"problems": current(desk).report()}


def section(desk: Desk, section_id: str) -> dict[str, Any]:
    """One section's contents.

    Parameters
    ----------
    desk : Desk
        The desk.
    section_id : str
        The section.

    Returns
    -------
    dict
        The frame, with the section screen.

    Raises
    ------
    RouteError
        404 if there is no such section.
    """
    return screened(desk, found(lambda: current(desk).section(section_id)))


def obj(desk: Desk, collection: str, object_id: str | None = None) -> dict[str, Any]:
    """One object's steps, or the game manifest, with everything a form needs.

    Parameters
    ----------
    desk : Desk
        The desk.
    collection : str
        Which collection — `game` for the manifest.
    object_id : str or None
        The object's local id. Absent for the manifest.

    Returns
    -------
    dict
        The frame, with the object screen.

    Raises
    ------
    RouteError
        404 if it is not there, or nothing authors it.
    """
    if object_id is None:
        return screened(desk, found(lambda: current(desk).object(collection)))
    return screened(desk, found(lambda: current(desk).object(collection, object_id)))


# ── Changing things ───────────────────────────────────────────────────────


def answer(desk: Desk, body: Answer) -> dict[str, Any]:
    """Record one answer, and say where the pack stands afterwards.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Answer
        What was answered.

    Returns
    -------
    dict
        The frame, with the step as it now stands.

    Raises
    ------
    RouteError
        404 for a step nobody has, 400 for an answer that will not land.
    """
    try:
        changed = current(desk).answer(
            body.collection, body.step, body.value, body.object
        )
    except Unknown as error:
        raise RouteError(404, str(error)) from error
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, changed)


def create(desk: Desk, collection: str, body: Made) -> dict[str, Any]:
    """Make a new object and open it.

    Parameters
    ----------
    desk : Desk
        The desk.
    collection : str
        Which collection.
    body : Made
        The name, and anything else already answered.

    Returns
    -------
    dict
        The frame, with the new object's screen.

    Raises
    ------
    RouteError
        404 if nothing authors that collection, 400 if it cannot be made.
    """
    try:
        made = current(desk).create(
            collection, body.name, section=body.section, answers=body.answers
        )
    except Unknown as error:
        raise RouteError(404, str(error)) from error
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, current(desk).object(collection, made))


def remove(desk: Desk, collection: str, object_id: str) -> dict[str, Any]:
    """Remove an object.

    Nothing is checked first, deliberately: a wizard that refused to delete
    something other things point at could not be used to restructure a world.
    What breaks shows up in the problem list.

    Parameters
    ----------
    desk : Desk
        The desk.
    collection : str
        Which collection.
    object_id : str
        The object's local id.

    Returns
    -------
    dict
        The frame.

    Raises
    ------
    RouteError
        404 if there was nothing to remove.
    """
    if not current(desk).delete(collection, object_id):
        raise RouteError(404, f"there is no `{object_id}` to delete")
    return screened(desk)


def build(desk: Desk, body: Built) -> dict[str, Any]:
    """Turn a cascade's answers into an authored condition or effect.

    The round-trip through the model happens here, which is what stops a
    browser writing content the loader would reject.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Built
        Which one, and the answers.

    Returns
    -------
    dict
        The authored mapping, and its English rendering.

    Raises
    ------
    RouteError
        404 if nothing builds that tag, 400 if the answers are not enough.
    """
    try:
        return current(desk).build(body.kind, body.tag, body.answers)
    except Unknown as error:
        raise RouteError(404, str(error)) from error
    except ValueError as error:
        raise RouteError(400, str(error)) from error


def rehearsal(desk: Desk) -> dict[str, Any]:
    """The playtest setup, with its pickers already resolved.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The remembered setup, and the options for each of its pickers.
    """
    return current(desk).rehearsal()


def playtest(desk: Desk, body: Trial, register: Register | None) -> dict[str, Any]:
    """Open a playthrough of the pack **as it stands**, unsaved and all.

    The session goes wherever `register` puts it, so the answer is a session
    id and the *game* client plays it: a playtest is a playthrough, not a
    special mode.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Trial
        Where and how to begin.
    register : callable or None
        Holds the session and returns its address. None leaves playtesting
        off.

    Returns
    -------
    dict
        The opening frame, with the session id to address it by.

    Raises
    ------
    RouteError
        409 if nothing holds sessions, 400 if the project will not open as a
        game.
    """
    if register is None:
        raise RouteError(
            409, "this service holds no playthroughs, so it cannot play one"
        )
    try:
        setup = PlaytestSetup.model_validate(
            {
                "seed": body.seed,
                "startLocation": body.start_location,
                "startTick": body.start_tick,
                "weather": body.weather,
                "items": body.items,
                "background": body.background,
                "spend": body.spend,
                "combatMode": body.combat_mode,
            }
        )
        session = start_from(current(desk).project, setup)
    except (ContentError, ValueError) as error:
        raise RouteError(400, str(error)) from error
    # Remembered only once it has opened, so a setup that will not start is
    # not the one waiting in the form next time.
    current(desk).rehearse(setup)
    return frame_of(register(session), session)


def export(desk: Desk, into: str | None = None) -> dict[str, Any]:
    """Write the pack out as one file somebody else can open.

    Refused while the pack has errors. Saving is never blocked, but handing
    somebody a pack that will not load is the one place the wizard says no.

    Parameters
    ----------
    desk : Desk
        The desk.
    into : str or None
        Where to write it. None writes beside the pack.

    Returns
    -------
    dict
        The path written, and how big it is.

    Raises
    ------
    RouteError
        400 with the errors, when there are any.
    """
    try:
        written = export_pack(
            current(desk).project, None if into is None else Path(into)
        )
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return {"path": str(written), "bytes": written.stat().st_size}


def save(desk: Desk) -> dict[str, Any]:
    """Write every changed file.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The frame, with the files written.

    Raises
    ------
    RouteError
        400 if a file could not be written.
    """
    try:
        written = current(desk).save()
    except (ContentError, OSError) as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, {"saved": written})


# ── Dispatch ──────────────────────────────────────────────────────────────

_Handler = Callable[[Desk, dict[str, str], dict[str, Any], Register | None], Any]


def _parsed(model: type[Request], body: Mapping[str, Any]) -> Any:
    """Check a body against its model the way the HTTP layer would.

    Parameters
    ----------
    model : type
        The request model.
    body : mapping
        The decoded JSON body.

    Returns
    -------
    Request
        The validated body.

    Raises
    ------
    RouteError
        422, with what was wrong.
    """
    try:
        return model.model_validate(body)
    except ValidationError as error:
        raise RouteError(422, str(error)) from error


def _into(body: Mapping[str, Any]) -> str | None:
    """Read the one loose field of the export body.

    Parameters
    ----------
    body : mapping
        The decoded JSON body.

    Returns
    -------
    str or None
        Where to write, if said.

    Raises
    ------
    RouteError
        422, if it is not a string.
    """
    into = body.get("into")
    if into is not None and not isinstance(into, str):
        raise RouteError(422, "`into` must be a string")
    return into


#: Every route: method, path pattern, handler. No two patterns can both match
#: one path, so order does not matter.
_TABLE: list[tuple[str, str, _Handler]] = [
    ("GET", "/games", lambda d, a, b, r: games(d)),
    ("GET", "/libraries", lambda d, a, b, r: libraries(d)),
    ("POST", "/games", lambda d, a, b, r: new_game(d, _parsed(NewGame, b))),
    ("POST", "/open", lambda d, a, b, r: open_game(d, _parsed(OpenGame, b))),
    ("GET", "", lambda d, a, b, r: overview(d)),
    ("GET", "/vocabulary", lambda d, a, b, r: vocabulary(d)),
    ("GET", "/map", lambda d, a, b, r: atlas(d)),
    (
        "GET",
        "/preview/(?P<collection>[^/]+)/(?P<object_id>[^/]+)",
        lambda d, a, b, r: preview(d, a["collection"], a["object_id"]),
    ),
    ("GET", "/graph", lambda d, a, b, r: graph(d)),
    ("POST", "/roads", lambda d, a, b, r: link(d, _parsed(Road, b))),
    (
        "DELETE",
        "/roads/(?P<route_id>[^/]+)",
        lambda d, a, b, r: unlink(d, a["route_id"]),
    ),
    ("GET", "/problems", lambda d, a, b, r: problems(d)),
    (
        "GET",
        "/sections/(?P<section_id>[^/]+)",
        lambda d, a, b, r: section(d, a["section_id"]),
    ),
    (
        "GET",
        "/objects/(?P<collection>[^/]+)",
        lambda d, a, b, r: obj(d, a["collection"]),
    ),
    (
        "GET",
        "/objects/(?P<collection>[^/]+)/(?P<object_id>[^/]+)",
        lambda d, a, b, r: obj(d, a["collection"], a["object_id"]),
    ),
    ("POST", "/answers", lambda d, a, b, r: answer(d, _parsed(Answer, b))),
    (
        "POST",
        "/objects/(?P<collection>[^/]+)",
        lambda d, a, b, r: create(d, a["collection"], _parsed(Made, b)),
    ),
    (
        "DELETE",
        "/objects/(?P<collection>[^/]+)/(?P<object_id>[^/]+)",
        lambda d, a, b, r: remove(d, a["collection"], a["object_id"]),
    ),
    ("POST", "/build", lambda d, a, b, r: build(d, _parsed(Built, b))),
    ("GET", "/playtest", lambda d, a, b, r: rehearsal(d)),
    ("POST", "/playtest", lambda d, a, b, r: playtest(d, _parsed(Trial, b), r)),
    ("POST", "/export", lambda d, a, b, r: export(d, _into(b))),
    ("POST", "/save", lambda d, a, b, r: save(d)),
]

_ROUTES: list[tuple[str, re.Pattern[str], _Handler]] = [
    (verb, re.compile(f"^{pattern}$"), handler) for verb, pattern, handler in _TABLE
]


def dispatch(
    desk: Desk,
    method: str,
    path: str,
    body: Mapping[str, Any] | None = None,
    *,
    register: Register | None = None,
) -> dict[str, Any]:
    """Answer one authoring request, whoever carried it here.

    Parameters
    ----------
    desk : Desk
        The desk the request is about.
    method : str
        `GET`, `POST` or `DELETE`.
    path : str
        The path below `/api/author` — `/answers`, `/objects/place/inn`. The
        empty string is the task list.
    body : mapping or None
        The decoded JSON body, camelCase as the wire has it.
    register : callable or None
        Where a playtest's session goes. None leaves playtesting off.

    Returns
    -------
    dict
        The JSON-safe reply.

    Raises
    ------
    RouteError
        404 for a route nobody has, 405 for a method it does not take, 422 for
        a body that does not fit, and whatever the route itself refuses with.
    """
    path = path.rstrip("/")
    wrong_method = False
    for verb, pattern, handler in _ROUTES:
        matched = pattern.match(path)
        if matched is None:
            continue
        if verb != method.upper():
            wrong_method = True
            continue
        reply: dict[str, Any] = handler(
            desk, matched.groupdict(), dict(body or {}), register
        )
        return reply
    if wrong_method:
        raise RouteError(405, f"`{method}` is not allowed on `{path}`")
    raise RouteError(404, f"there is no route `{path}`")
