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

import base64
import binascii
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError
from pydantic.alias_generators import to_camel

from mace.content import ContentError
from mace.session import Session
from mace.session import frame as frame_of
from mace.wizard import review as reviewing
from mace.wizard.brief import brief as make_brief
from mace.wizard.generators import FLAVOURS
from mace.wizard.guide import (
    SHAPES,
    GuideState,
    apply_shape,
    guide_start,
    guide_step,
    shape_outline,
    spark,
)
from mace.wizard.notes import PlaytestSetup
from mace.wizard.playtest import start_from
from mace.wizard.project import Reloaded
from mace.wizard.review_view import collision_view, review_screen
from mace.wizard.share import (
    backup_project,
    export_pack,
    import_pack,
    published_pack,
    read_manifest,
    restore_open_project,
    restore_project,
)
from mace.wizard.studio import Desk, Studio, Unknown, frame

__all__ = [
    "Answer",
    "Built",
    "Handover",
    "Judgement",
    "Made",
    "NewGame",
    "OpenGame",
    "Pasted",
    "Request",
    "Resolution",
    "Road",
    "RouteError",
    "Sent",
    "StoryEdit",
    "StoryGuide",
    "StoryPlan",
    "StoryShape",
    "StorySpark",
    "Trial",
    "dispatch",
]

#: What a playtest hands its session to, so it can be addressed by id. The
#: service passes its registry's `add`; a tab passes its runtime's `adopt`.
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
    id : str or None
        The id the author chose instead of the suggested one.
    context : str or None
        `collection/id` of the object the author was editing, so a scene made
        from a place or a person is named after it.
    """

    name: str
    section: str | None = None
    answers: dict[str, Any] = {}  # noqa: RUF012 — pydantic copies per instance
    id: str | None = None
    context: str | None = None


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
    beat : str or None
        A story beat to start at, with the beats before it already done.
    """

    seed: str = "mace"
    beat: str | None = None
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


class Handover(Request):
    """A zip somebody is handing the wizard: a shared pack or a backup.

    Attributes
    ----------
    data : str
        The zip's bytes, base64. A tab has no path to give.
    replace : bool
        Replace a project of the same id that is already here.
    keep_both : bool
        Unpack beside it under a free id instead. Wins over `replace`.
    """

    data: str
    replace: bool = False
    keep_both: bool = False


class Sent(Request):
    """Files arriving from somewhere else: a pull from GitHub.

    Attributes
    ----------
    files : list of dict
        `{"path": ..., "data": ...}`, the path relative to the project and the
        bytes as base64. Written over whatever is there.
    deleted : list of str
        Paths, relative to the project, to remove.
    pack : str or None
        The id of the project these belong to. None or the open project's id
        means the open one. Another id is for opening a project that is not
        here yet, and is refused if a project of that id already exists.
    """

    files: list[dict[str, str]] = []  # noqa: RUF012 — pydantic copies per instance
    deleted: list[str] = []  # noqa: RUF012 — pydantic copies per instance
    pack: str | None = None


class Listing(Request):
    """What a games repository already lists, for `POST /published`.

    Attributes
    ----------
    index : str or None
        The text of its `games.json`, or None if it has none yet.
    """

    index: str | None = None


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


class StoryEdit(Request):
    """One small change to the story.

    Attributes
    ----------
    op : str
        Which: see `mace.wizard.story.apply_edit`, plus `done`.
    fields : dict
        Its arguments, camelCase as the wire has them.
    """

    op: str
    fields: dict[str, Any] = {}  # noqa: RUF012 — pydantic copies per instance


class StoryPlan(Request):
    """One step of planning backwards.

    Attributes
    ----------
    plan : dict or None
        The state the last reply carried, or None to begin.
    answer : str
        What the author typed.
    beat : str or None
        When beginning, the beat to plan before; None for the goal.
    """

    plan: dict[str, Any] | None = None
    answer: str = ""
    beat: str | None = None


class StoryGuide(Request):
    """One step of the Creator's Guide.

    Attributes
    ----------
    state : dict or None
        The state the last reply carried, or None to begin.
    answer : str
        What the author typed.
    move : str
        `next`, `skip` or `back`; or `resume`, which answers nothing and
        gives back the question the state was waiting on.
    """

    state: dict[str, Any] | None = None
    answer: str = ""
    move: str = "next"


class StoryShape(Request):
    """Seed the story with a shape.

    Attributes
    ----------
    shape : str
        Which one, from `GET /story/shapes`.
    flavour : str or None
        The naming palette.
    seed : str or int
        The seed, so the same names can be got back.
    """

    shape: str
    flavour: str | None = None
    seed: str | int = "mace"


class StorySpark(Request):
    """Ask for a spark.

    Attributes
    ----------
    flavour : str or None
        Which list to draw from.
    seed : str or int
        Which line; the next seed is "another".
    """

    flavour: str | None = None
    seed: str | int = 0


class Judgement(Request):
    """Some pending changes, to be accepted or rejected.

    Attributes
    ----------
    refs : list of str
        `collection/id` of each. Anything not pending is ignored.
    note : str or None
        For a rejection: why, or what to do instead. It goes into the next
        brief for Claude.
    """

    refs: list[str]
    note: str | None = None


class Resolution(Request):
    """The answer to one collision: changed here and outside the wizard.

    Attributes
    ----------
    ref : str
        The object, `collection/id`.
    keep : str
        `mine` or `theirs`.
    """

    ref: str
    keep: str


class Pasted(Request):
    """Text pasted from somewhere else.

    Attributes
    ----------
    text : str
        A change bundle, as Claude wrote it.
    """

    text: str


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
    refreshed(desk, desk.studio)
    return desk.studio


def refreshed(desk: Desk, studio: Studio) -> None:
    """Take in whatever changed on disk since the pack was last read.

    The door every request goes through, so a file Claude Code wrote while the
    author was looking at something else is already in by the time the reply is
    made. A cheap check first; the reload itself only when something differs.
    What it found waits on the desk until a frame carries it to the client.

    Parameters
    ----------
    desk : Desk
        The desk, where the notice is left.
    studio : Studio
        The open pack.
    """
    if not studio.project.changed_on_disk():
        return
    found = studio.refresh()
    if found.files:
        held = desk.noticed.files if desk.noticed is not None else ()
        desk.noticed = Reloaded(
            tuple(sorted({*held, *found.files})), tuple(found.collisions)
        )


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
    studio = current(desk)
    made = frame(studio, screen)
    noticed, desk.noticed = desk.noticed, None
    collisions = studio.project.collisions
    if noticed is not None or collisions:
        made["desk"]["reloaded"] = {
            "files": [] if noticed is None else list(noticed.files),
            "collisions": [collision_view(one, studio) for one in collisions],
        }
    return made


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
        `games`, which one (if any) is open right now, and `examples`: the
        shipped games the author has no copy of yet (see `Desk.examples`).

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
    return {"games": listed, "open": opened, "examples": desk.examples()}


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


def copy_example(desk: Desk, body: OpenGame) -> dict[str, Any]:
    """Copy a shipped game into the author's games and open it.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : OpenGame
        Which one, by id, as `examples` lists it.

    Returns
    -------
    dict
        The frame, with the copy's task list.

    Raises
    ------
    RouteError
        400 if it cannot be copied — including unsaved edits in whatever was
        open before.
    """
    try:
        desk.copy_example(body.pack, discard=body.discard)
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


def chart(desk: Desk) -> dict[str, Any]:
    """What it takes to win, as nodes and edges.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The dependency chart: the build layer, from the goal back.
    """
    return current(desk).chart()


def story(desk: Desk) -> dict[str, Any]:
    """The Story screen: pitch, goal, beats, stubs, and what is unfinished.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The frame, with the story as its screen.
    """
    return screened(desk, current(desk).story())


def edit_story(desk: Desk, body: StoryEdit) -> dict[str, Any]:
    """Make one edit to the story, and answer with the story as it now is.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : StoryEdit
        The operation and its arguments.

    Returns
    -------
    dict
        The frame, with the story as its screen.

    Raises
    ------
    RouteError
        400 for an edit that makes no sense.
    """
    try:
        current(desk).edit_story(body.op, body.fields)
    except ValueError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, current(desk).story())


def plan_story(desk: Desk, body: StoryPlan) -> dict[str, Any]:
    """Take one step of planning backwards, saving what it adds.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : StoryPlan
        The state so far, and the answer.

    Returns
    -------
    dict
        The frame, with the story as its screen plus `plan` and `prompt`.

    Raises
    ------
    RouteError
        400 for a state that is not one the flow gave out.
    """
    try:
        step = current(desk).plan_story(body.plan, body.answer, body.beat)
    except ValueError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk, {**current(desk).story(), **step})


def _writable_story(desk: Desk) -> Any:
    """The open project, when its story can be written to.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    Project
        The project.

    Raises
    ------
    RouteError
        400 when `story.yml` cannot be read, since nothing written would be kept.
    """
    project = current(desk).project
    if project.story_error:
        raise RouteError(
            400, f"story.yml cannot be read ({project.story_error}); fix the file first"
        )
    return project


def guide_story(desk: Desk, body: StoryGuide) -> dict[str, Any]:
    """Take one step of the Creator's Guide, saving what the answer writes.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : StoryGuide
        The state so far, the answer, and whether to move rather than answer.

    Returns
    -------
    dict
        The frame, with the story as its screen plus `guide` (the state to
        send back) and `prompt`.

    Raises
    ------
    RouteError
        400 for a state or move the guide did not give out.
    """
    project = _writable_story(desk)
    if body.move not in {"next", "skip", "back", "resume"}:
        raise RouteError(400, f"`{body.move}` is not a move of the guide")
    try:
        if body.state is None:
            state, prompt = guide_start(project.story)
        elif body.move == "resume":
            state, prompt = guide_start(project.story, GuideState.read(body.state))
        else:
            story, state, prompt = guide_step(
                project.story,
                GuideState.read(body.state),
                body.answer,
                move=body.move,  # type: ignore[arg-type]  # checked above
            )
            project.tell(story)
    except ValueError as error:
        raise RouteError(400, str(error)) from error
    return screened(
        desk,
        {**current(desk).story(), "guide": state.record(), "prompt": prompt.record()},
    )


def story_shapes(desk: Desk) -> dict[str, Any]:  # noqa: ARG001 — needs no pack
    """The story shapes on offer, as cards.

    Parameters
    ----------
    desk : Desk
        The desk (unused: shapes are the same for every pack).

    Returns
    -------
    dict
        `shapes`, each with `id`, `name`, `blurb`, `beats` and `stubs`, and
        `flavours`, the naming palettes.
    """
    return {
        "shapes": [shape_outline(one) for one in SHAPES],
        "flavours": [{"id": one.id, "label": one.label} for one in FLAVOURS],
    }


def apply_story_shape(desk: Desk, body: StoryShape) -> dict[str, Any]:
    """Seed the story with a shape, keeping what is there.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : StoryShape
        Which shape, and the palette and seed for its names.

    Returns
    -------
    dict
        The frame, with the story as its screen.

    Raises
    ------
    RouteError
        400 for a shape or flavour that does not exist.
    """
    project = _writable_story(desk)
    try:
        project.tell(apply_shape(project.story, body.shape, body.flavour, body.seed))
    except KeyError as error:
        raise RouteError(400, str(error.args[0])) from error
    return screened(desk, current(desk).story())


def story_spark(desk: Desk, body: StorySpark) -> dict[str, Any]:  # noqa: ARG001
    """One line to push against.

    Parameters
    ----------
    desk : Desk
        The desk (unused: a spark needs no pack).
    body : StorySpark
        The palette and the seed.

    Returns
    -------
    dict
        `spark`, `flavour`, and `seed` echoed so "another" is `seed + 1`.

    Raises
    ------
    RouteError
        400 for a flavour that does not exist.
    """
    try:
        line = spark(body.flavour, body.seed)
    except KeyError as error:
        raise RouteError(400, str(error.args[0])) from error
    return {"spark": line, "flavour": body.flavour, "seed": body.seed}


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
            collection,
            body.name,
            section=body.section,
            answers=body.answers,
            new_id=body.id,
            context=body.context,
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
        session = start_from(current(desk).project, setup, beat=body.beat)
    except (ContentError, ValueError) as error:
        raise RouteError(400, str(error)) from error
    # Remembered only once it has opened, so a setup that will not start is
    # not the one waiting in the form next time.
    current(desk).rehearse(setup)
    return frame_of(register(session), session)


def export(desk: Desk, into: str | None = None, inline: bool = False) -> dict[str, Any]:
    """Write the pack out as one file somebody else can open.

    Refused while the pack has errors. Saving is never blocked, but handing
    somebody a pack that will not load is the one place the wizard says no.

    Parameters
    ----------
    desk : Desk
        The desk.
    into : str or None
        Where to write it. None writes beside the pack.
    inline : bool
        Hand the zip back in the reply (`name`, `data` as base64) instead of
        leaving it on disk: what a tab needs, since it has no disk to point
        at. Nothing is written beside the pack then.

    Returns
    -------
    dict
        The path written and how big it is; with `inline`, the file's `name`
        and `data` instead of a path.

    Raises
    ------
    RouteError
        400 with the errors, when there are any.
    """
    project = current(desk).project
    try:
        if inline:
            return _carried(lambda where: export_pack(project, where))
        written = export_pack(project, None if into is None else Path(into))
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return {"path": str(written), "bytes": written.stat().st_size}


def backup(desk: Desk, into: str | None = None, inline: bool = False) -> dict[str, Any]:
    """Write the whole project out, `.mace/` included, for its author to keep.

    Never blocked by errors: a project that does not load yet is the one most
    in need of a copy.

    Parameters
    ----------
    desk : Desk
        The desk.
    into : str or None
        Where to write it. None writes beside the project.
    inline : bool
        As for `export`.

    Returns
    -------
    dict
        As for `export`.

    Raises
    ------
    RouteError
        400 if the project could not be saved or written first.
    """
    project = current(desk).project
    try:
        if inline:
            return _carried(lambda where: backup_project(project, where))
        written = backup_project(project, None if into is None else Path(into))
    except (ContentError, OSError) as error:
        raise RouteError(400, str(error)) from error
    return {"path": str(written), "bytes": written.stat().st_size}


def import_shared(desk: Desk, body: Handover) -> dict[str, Any]:
    """Take somebody's shared pack into the projects directory.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Handover
        The zip, and what to do if one of that id is already here.

    Returns
    -------
    dict
        `{"done": true, "id": ...}` once it is in, or `{"done": false,
        "conflict": id, "name": ...}` when it is not, because the id is taken
        and neither `replace` nor `keepBoth` said what to do. Nothing is
        written then.

    Raises
    ------
    RouteError
        400 if it is not a pack, is not a game, or tries to write outside the
        projects directory.
    """
    return _taken(desk, body, shared=True)


def restore(desk: Desk, body: Handover) -> dict[str, Any]:
    """Bring a project backup back, `.mace/` and all.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Handover
        The zip, and what to do if the project is already here.

    Returns
    -------
    dict
        As for `import_shared`.

    Raises
    ------
    RouteError
        400 if it is not a project backup, is too large, or tries to write
        outside the projects directory.
    """
    return _taken(desk, body, shared=False)


def _carried(write: Callable[[Path], Path]) -> dict[str, Any]:
    """Run a zip-writing call into a scratch directory and return its bytes.

    Parameters
    ----------
    write : callable
        Takes a directory, writes the archive there, returns its path.

    Returns
    -------
    dict
        `name`, `bytes` and `data` (base64).
    """
    with tempfile.TemporaryDirectory() as scratch:
        written = write(Path(scratch))
        raw = written.read_bytes()
        return {
            "name": written.name,
            "bytes": len(raw),
            "data": base64.b64encode(raw).decode("ascii"),
        }


def _taken(desk: Desk, body: Handover, *, shared: bool) -> dict[str, Any]:
    """Unpack an uploaded zip into the desk's games directory.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Handover
        The upload and the conflict rule.
    shared : bool
        True for a shared pack (`.mace/` is never kept from it), False for a
        project backup.

    Returns
    -------
    dict
        See `import_shared`.

    Raises
    ------
    RouteError
        See `restore`.
    """
    if desk.root is None:
        raise RouteError(404, "no games directory is configured")
    try:
        raw = base64.b64decode(body.data, validate=True)
    except (binascii.Error, ValueError) as error:
        raise RouteError(422, f"`data` is not base64: {error}") from error

    with tempfile.TemporaryDirectory() as scratch:
        archive = Path(scratch) / "upload.zip"
        archive.write_bytes(raw)
        try:
            manifest = read_manifest(archive)
            if manifest.kind != "game":
                raise ContentError(
                    f"`{manifest.id}` is a library, not a game: only games "
                    "can be opened here"
                )
            taken = (desk.root / manifest.id).exists()
            if taken and not (body.replace or body.keep_both):
                return {"done": False, "conflict": manifest.id, "name": manifest.name}
            open_here = (
                desk.studio is not None
                and desk.studio.project.manifest.id == manifest.id
                and desk.studio.project.root.resolve()
                == (desk.root / manifest.id).resolve()
            )
            if not shared and open_here and body.replace and not body.keep_both:
                assert desk.studio is not None
                # Through the same door as an edit from outside: an object the
                # author has unsaved edits to becomes a collision to ask about
                # rather than something silently thrown away.
                found = restore_open_project(desk.studio, archive)
                if found.files:
                    desk.noticed = found
                return {"done": True, "id": manifest.id}
            if shared:
                landed = _import_shared(desk.root, archive, body)
            else:
                landed = restore_project(
                    archive,
                    desk.root,
                    overwrite=body.replace,
                    keep_both=body.keep_both,
                )
        except (ContentError, OSError) as error:
            raise RouteError(400, str(error)) from error

    if (
        desk.studio is not None
        and desk.studio.project.root.resolve() == landed.resolve()
    ):
        # The open pack was just replaced under the studio: show what is on
        # disk now rather than leave a stale copy to be saved back over it.
        desk.open(landed.name, discard=True)
    return {"done": True, "id": landed.name}


def _import_shared(root: Path, archive: Path, body: Handover) -> Path:
    """Import a shared pack, with keep-both meaning a free id.

    Parameters
    ----------
    root : Path
        The games directory.
    archive : Path
        The zip.
    body : Handover
        The conflict rule.

    Returns
    -------
    Path
        The pack directory, with no `.mace/` in it.
    """
    if body.keep_both:
        # A shared pack and a backup have the same layout, so one unpacker
        # does both; `.mace/` is dropped below either way.
        landed = restore_project(archive, root, keep_both=True)
    else:
        landed = import_pack(archive, root, overwrite=body.replace)
    private = landed / ".mace"
    if private.exists():
        shutil.rmtree(private)
    return landed


#: What a project may carry in or out through `/files`. Generous for YAML and
#: small images, far below what a tab could not hold. The client batches under
#: these; the caps are here because the body is untrusted.
MAX_FILES = 2000
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 25 * 1024 * 1024
_PACK_ID = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def _inside(root: Path, relative: str) -> Path:
    """Resolve a path from the wire to somewhere inside a project.

    Parameters
    ----------
    root : Path
        The project directory.
    relative : str
        What the client sent.

    Returns
    -------
    Path
        Where it lands.

    Raises
    ------
    RouteError
        422 for an empty, absolute, backslashed or `..` path, or one that
        leaves the project once resolved.
    """
    parts = relative.split("/")
    if (
        not relative
        or "\\" in relative
        or "\0" in relative
        or relative.startswith("/")
        or re.match(r"^[A-Za-z]:", relative)
        or any(part in ("", ".", "..") for part in parts)
    ):
        raise RouteError(422, f"`{relative}` is not a path inside the project")
    where = (root / relative).resolve()
    if not where.is_relative_to(root.resolve()) or where == root.resolve():
        raise RouteError(422, f"`{relative}` is not a path inside the project")
    return where


def project_files(desk: Desk, *, save: bool = True) -> dict[str, Any]:
    """Every file of the open project, `.mace/` included, for a client to keep.

    Unsaved edits are written first, as a backup does, so what is handed out is
    what the author sees. This is the whole-project listing a commit to GitHub
    is made from; it carries the same files `backup` zips.

    Parameters
    ----------
    desk : Desk
        The desk.
    save : bool
        Write unsaved edits first. False lists what is on disk now and leaves
        them where they are, which is what a pull wants: edits not yet saved
        are protected by the studio's own keep-mine/keep-theirs questions, and
        saving them first would turn those into whole-file conflicts.

    Returns
    -------
    dict
        `id` and `files`, each `{"path", "data"}` with the bytes as base64.

    Raises
    ------
    RouteError
        409 as for `save`, and 400 if the project is over the size caps.
    """
    if save:
        _saved(desk)
    project = current(desk).project
    root = project.root.resolve()
    files: list[dict[str, str]] = []
    total = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        raw = path.read_bytes()
        total += len(raw)
        if (
            len(raw) > MAX_FILE_BYTES
            or total > MAX_TOTAL_BYTES
            or len(files) >= MAX_FILES
        ):
            raise RouteError(400, "this project is too large to keep on GitHub")
        files.append(
            {
                "path": path.relative_to(root).as_posix(),
                "data": base64.b64encode(raw).decode("ascii"),
            }
        )
    return {"id": project.manifest.id, "files": files}


def published_files(desk: Desk, body: Listing) -> dict[str, Any]:
    """The game laid out for a public games repository, ready to commit.

    The one place that layout is made (`mace.wizard.share.published_pack`);
    `mace publish` calls the same function, so the browser and the terminal
    write the same files. Follows Share's rules: errors block it and `.mace/`
    never goes.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Listing
        The `games.json` already in the games repository, if any.

    Returns
    -------
    dict
        `id`; `manifest`, the fields a gallery index lists; `files` as for
        `project_files`; `entry`, this game's `games.json` entry; and `index`,
        the whole new `games.json` text.

    Raises
    ------
    RouteError
        400 with the errors, when the pack has any; 422 when the `games.json`
        given is not one MACE wrote.
    """
    project = current(desk).project
    try:
        made = published_pack(project, body.index)
    except ContentError as error:
        status = 422 if "games.json" in str(error) else 400
        raise RouteError(status, str(error)) from error
    except OSError as error:
        raise RouteError(400, str(error)) from error
    manifest = project.manifest
    return {
        "id": made.id,
        "manifest": {
            "name": manifest.name,
            "version": str(manifest.version),
            "description": manifest.description,
            "license": manifest.license,
            "requires": made.entry["requires"],
        },
        "files": [
            {"path": path, "data": base64.b64encode(data).decode("ascii")}
            for path, data in made.files
        ],
        "entry": made.entry,
        "index": made.index,
    }


def write_files(desk: Desk, body: Sent) -> dict[str, Any]:
    """Write files that arrived from outside into a project, and take them in.

    The pull half of saving to GitHub. Files are written to disk and the
    studio's own reload then reads them, so they arrive exactly as an edit
    from Claude Code does: as changes to review, with a question for any
    object the author had unsaved edits to (ADR-0012, ADR-0013). Nothing here
    decides what is newer; the client sends what it wants written.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Sent
        The files, the paths to delete, and optionally a project that is not
        open yet.

    Returns
    -------
    dict
        The frame, with `written` and `deleted` as its screen.

    Raises
    ------
    RouteError
        422 for a path outside the project, bad base64 or a malformed id; 413
        over the size caps; 409 if `pack` names a project that exists but is
        not the open one (open it first); 400 if a new project does not open.
    """
    if len(body.files) + len(body.deleted) > MAX_FILES:
        raise RouteError(413, "too many files")
    decoded: list[tuple[str, bytes]] = []
    total = 0
    for one in body.files:
        if set(one) != {"path", "data"}:
            raise RouteError(422, "each file needs a `path` and `data`")
        try:
            raw = base64.b64decode(one["data"], validate=True)
        except (binascii.Error, ValueError) as error:
            raise RouteError(422, f"`{one['path']}` is not base64") from error
        total += len(raw)
        if len(raw) > MAX_FILE_BYTES or total > MAX_TOTAL_BYTES:
            raise RouteError(413, "those files are too large")
        decoded.append((one["path"], raw))

    opening: str | None = None
    open_id = desk.studio.project.manifest.id if desk.studio is not None else None
    if body.pack is not None and body.pack != open_id:
        if not _PACK_ID.match(body.pack):
            raise RouteError(422, f"`{body.pack}` is not a project id")
        if desk.root is None:
            raise RouteError(404, "no games directory is configured")
        if (desk.root / body.pack).exists():
            raise RouteError(
                409,
                f"`{body.pack}` is already here: open it first, then bring in changes",
            )
        root = desk.root / body.pack
        opening = body.pack
    elif desk.studio is None:
        raise RouteError(409, "no pack open — pick one first")
    else:
        root = desk.studio.project.root

    # Every path is checked before anything is written.
    targets = [(_inside(root, path), raw) for path, raw in decoded]
    removals = [_inside(root, path) for path in body.deleted]
    try:
        for where, raw in targets:
            where.parent.mkdir(parents=True, exist_ok=True)
            where.write_bytes(raw)
        for where in removals:
            if where.is_file():
                where.unlink()
    except OSError as error:
        if opening is not None:
            shutil.rmtree(root, ignore_errors=True)
        raise RouteError(400, str(error)) from error

    if opening is not None:
        try:
            desk.open(opening)
        except ContentError as error:
            shutil.rmtree(root, ignore_errors=True)
            raise RouteError(400, str(error)) from error
    else:
        assert desk.studio is not None
        refreshed(desk, desk.studio)
    return screened(
        desk,
        {"written": [path for path, _ in decoded], "deleted": list(body.deleted)},
    )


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
        409 while something was changed both here and outside the wizard and
        has not been settled, or when a file changed on disk under the save;
        400 if a file could not be written.
    """
    written = _saved(desk)
    return screened(desk, {"saved": written})


def _saved(desk: Desk) -> list[str]:
    """Save the open pack, saying plainly why when it will not.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    list of str
        The files written.

    Raises
    ------
    RouteError
        See `save`.
    """
    studio = current(desk)
    if studio.project.collisions:
        names = ", ".join(one.ref for one in studio.project.collisions)
        raise RouteError(
            409,
            "Some things were changed both here and outside the wizard, so "
            "nothing was saved. Choose which version to keep first (keep "
            f"mine or keep theirs): {names}.",
        )
    try:
        return studio.save()
    except (ContentError, OSError) as error:
        if studio.project.changed_on_disk():
            raise RouteError(
                409,
                "A file changed outside the wizard while you were editing, so "
                "nothing was saved. Look at what changed, then save again.",
            ) from error
        raise RouteError(400, str(error)) from error


# ── Review, import, and the brief (ADR-0012) ──────────────────────────────


def review_list(desk: Desk, extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """What is waiting for review, grouped by the beat it serves.

    Parameters
    ----------
    desk : Desk
        The desk.
    extra : dict or None
        Added to the screen, for a reply that says what it just did.

    Returns
    -------
    dict
        The frame, with `count`, `changed` and `groups` as its screen. See
        `mace.wizard.review_view.review_screen`.
    """
    studio = current(desk)
    return screened(desk, {**review_screen(studio), **(extra or {})})


def review_accept(desk: Desk, body: Judgement) -> dict[str, Any]:
    """Accept some changes: they become what the author last approved.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Judgement
        Which changes.

    Returns
    -------
    dict
        The review screen as it now stands, plus `accepted`.
    """
    done = reviewing.accept(current(desk).project, body.refs)
    return review_list(desk, {"accepted": done})


def review_accept_all(desk: Desk) -> dict[str, Any]:
    """Accept everything waiting.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        The review screen as it now stands, plus `accepted`.
    """
    return review_list(desk, {"accepted": reviewing.accept_all(current(desk).project)})


def review_reject(desk: Desk, body: Judgement) -> dict[str, Any]:
    """Put the approved version of some objects back, and save.

    Saves like the terminal does, so what the screen shows is what is on disk.
    A note, when given, goes into the next brief for Claude.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Judgement
        Which changes, and why.

    Returns
    -------
    dict
        The review screen as it now stands, plus `rejected`.

    Raises
    ------
    RouteError
        409 or 400 if the project cannot be saved afterwards; see `save`.
    """
    done = reviewing.reject(current(desk).project, body.refs, body.note)
    _saved(desk)
    return review_list(desk, {"rejected": done})


def resolve(desk: Desk, body: Resolution) -> dict[str, Any]:
    """Settle one thing that was changed both here and outside the wizard.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Resolution
        Which object, and whose version to keep.

    Returns
    -------
    dict
        The frame; its `reloaded` lists what is still waiting.

    Raises
    ------
    RouteError
        400 if there is nothing to settle for that object.
    """
    try:
        current(desk).resolve(body.ref, body.keep)
    except ContentError as error:
        raise RouteError(400, str(error)) from error
    return screened(desk)


def import_changes(desk: Desk, body: Pasted) -> dict[str, Any]:
    """Write a bundle of changes from a chat into the pack, for review.

    Parameters
    ----------
    desk : Desk
        The desk.
    body : Pasted
        The bundle's text.

    Returns
    -------
    dict
        The frame, with `imported` (title, summary, added, replaced, story,
        problems) as its screen.

    Raises
    ------
    RouteError
        400 with what is wrong when it is not a bundle; nothing is written.
    """
    try:
        done = reviewing.import_bundle(current(desk).project, body.text)
    except ContentError as error:
        # Pydantic ends every complaint with a link to its own docs, which
        # means nothing to somebody pasting a chat's answer.
        said = "\n".join(
            line
            for line in str(error).splitlines()
            if not line.lstrip().startswith("For further information")
        )
        raise RouteError(400, said) from error
    return screened(desk, {"imported": done.record()})


def brief(desk: Desk) -> dict[str, Any]:
    """The brief to paste into a chat with Claude.

    Parameters
    ----------
    desk : Desk
        The desk.

    Returns
    -------
    dict
        `text`, one Markdown document.
    """
    return {"text": make_brief(current(desk).project)}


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


def _inline(body: Mapping[str, Any]) -> bool:
    """Read the export body's `inline` flag.

    Parameters
    ----------
    body : mapping
        The decoded JSON body.

    Returns
    -------
    bool
        Whether to hand the zip back in the reply.

    Raises
    ------
    RouteError
        422, if it is not a boolean.
    """
    inline = body.get("inline", False)
    if not isinstance(inline, bool):
        raise RouteError(422, "`inline` must be true or false")
    return inline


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
    ("POST", "/examples", lambda d, a, b, r: copy_example(d, _parsed(OpenGame, b))),
    ("GET", "", lambda d, a, b, r: overview(d)),
    ("GET", "/vocabulary", lambda d, a, b, r: vocabulary(d)),
    ("GET", "/map", lambda d, a, b, r: atlas(d)),
    (
        "GET",
        "/preview/(?P<collection>[^/]+)/(?P<object_id>[^/]+)",
        lambda d, a, b, r: preview(d, a["collection"], a["object_id"]),
    ),
    ("GET", "/graph", lambda d, a, b, r: graph(d)),
    ("GET", "/chart", lambda d, a, b, r: chart(d)),
    ("GET", "/story", lambda d, a, b, r: story(d)),
    ("POST", "/story", lambda d, a, b, r: edit_story(d, _parsed(StoryEdit, b))),
    ("POST", "/story/plan", lambda d, a, b, r: plan_story(d, _parsed(StoryPlan, b))),
    ("POST", "/story/guide", lambda d, a, b, r: guide_story(d, _parsed(StoryGuide, b))),
    ("GET", "/story/shapes", lambda d, a, b, r: story_shapes(d)),
    (
        "POST",
        "/story/shape",
        lambda d, a, b, r: apply_story_shape(d, _parsed(StoryShape, b)),
    ),
    ("POST", "/story/spark", lambda d, a, b, r: story_spark(d, _parsed(StorySpark, b))),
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
    ("POST", "/export", lambda d, a, b, r: export(d, _into(b), _inline(b))),
    ("POST", "/backup", lambda d, a, b, r: backup(d, _into(b), _inline(b))),
    ("POST", "/import", lambda d, a, b, r: import_shared(d, _parsed(Handover, b))),
    ("POST", "/restore", lambda d, a, b, r: restore(d, _parsed(Handover, b))),
    ("POST", "/save", lambda d, a, b, r: save(d)),
    ("GET", "/review", lambda d, a, b, r: review_list(d)),
    (
        "POST",
        "/review/accept",
        lambda d, a, b, r: review_accept(d, _parsed(Judgement, b)),
    ),
    ("POST", "/review/accept-all", lambda d, a, b, r: review_accept_all(d)),
    (
        "POST",
        "/review/reject",
        lambda d, a, b, r: review_reject(d, _parsed(Judgement, b)),
    ),
    ("POST", "/resolve", lambda d, a, b, r: resolve(d, _parsed(Resolution, b))),
    (
        "POST",
        "/import-changes",
        lambda d, a, b, r: import_changes(d, _parsed(Pasted, b)),
    ),
    ("GET", "/brief", lambda d, a, b, r: brief(d)),
    ("GET", "/files", lambda d, a, b, r: project_files(d)),
    ("GET", "/files/disk", lambda d, a, b, r: project_files(d, save=False)),
    ("POST", "/files", lambda d, a, b, r: write_files(d, _parsed(Sent, b))),
    ("POST", "/published", lambda d, a, b, r: published_files(d, _parsed(Listing, b))),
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
