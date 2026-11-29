"""The authoring service: one HTTP surface over `mace.wizard.studio`.

The twin of `mace.api.app`, and it obeys the same rule. It renders screens the
studio projects and posts answers back through `Step.write`; it holds no
questions, no vocabulary, and no opinion about what a location is. A step type
is added in `mace.wizard`, not here.

**This one writes to the author's disk**, which the session service never
does, and that is the whole reason it is a separate router mounted only when
somebody asks for it. `mace author --web` and `mace dev` both bind it to
localhost; there is no authentication and no path in the API that names an
arbitrary file — a game is opened or created by id, resolved against a
`Desk`'s own configured directory, never by a client-supplied path. Serving
it to a network would be handing that network a filesystem, so do not.

One pack open at a time, the way `mace author` is one pack per terminal. That
is not a limitation being worked around: a project holds unsaved edits in
memory, and two of them open for editing at once would be two authors
quietly overwriting each other. `Desk` (`mace.wizard.studio`) is what makes
"one at a time" and "switchable" both true together — it refuses to switch
away from a pack with unsaved changes rather than losing them.

See docs/09-authoring-and-wizard.md § CLI and web parity.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException

from mace.api.sessions import Registry
from mace.wizard import routes as desk_routes
from mace.wizard.routes import (
    Answer,
    Built,
    Handover,
    Judgement,
    Listing,
    Made,
    NewGame,
    OpenGame,
    Pasted,
    Resolution,
    Road,
    RouteError,
    Sent,
    StoryEdit,
    StoryGuide,
    StoryPlan,
    StoryShape,
    StorySpark,
    Trial,
)
from mace.wizard.studio import Desk, Studio

__all__ = [
    "Answer",
    "Built",
    "Judgement",
    "Made",
    "NewGame",
    "OpenGame",
    "Pasted",
    "Resolution",
    "Road",
    "StoryEdit",
    "StoryGuide",
    "StoryPlan",
    "StoryShape",
    "StorySpark",
    "Trial",
    "author_routes",
]


def _answered(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Run a route function, turning its refusal into an HTTP one.

    Parameters
    ----------
    call : callable
        A `mace.wizard.routes` function with its arguments bound.

    Returns
    -------
    dict
        Whatever the route answered.

    Raises
    ------
    HTTPException
        With the status and detail the route refused with.
    """
    try:
        return call()
    except RouteError as error:
        raise HTTPException(status_code=error.status, detail=error.detail) from error


def author_routes(studio: Studio | Desk, registry: Registry | None = None) -> APIRouter:
    """Build the authoring routes over an open pack, or a switchable desk.

    Every route is a one-line adapter over `mace.wizard.routes`; the bodies,
    and the statuses they refuse with, live there.

    Parameters
    ----------
    studio : Studio or Desk
        The pack being edited, held for the life of the process the way it
        always was — or a `Desk`, which can hold none yet and can switch
        which one it holds, for a process that lets an author pick.
    registry : Registry or None
        Where a playtest's session goes, so the game client can drive it
        through the ordinary `/api/sessions` routes. None leaves playtesting
        off, which is what a service with no session registry means.

    Returns
    -------
    APIRouter
        The routes, ready to include under `/api/author`.
    """
    held = studio if isinstance(studio, Desk) else Desk(studio)
    router = APIRouter(prefix="/api/author", tags=["authoring"])
    register = None if registry is None else registry.add

    @router.get("/games")
    def games() -> dict[str, Any]:
        """Every authorable game pack, and which one is open."""
        return _answered(lambda: desk_routes.games(held))

    @router.get("/libraries")
    def libraries() -> dict[str, Any]:
        """Every library pack a new game could depend on."""
        return _answered(lambda: desk_routes.libraries(held))

    @router.post("/games", status_code=201)
    def new_game(body: Annotated[NewGame, Body()]) -> dict[str, Any]:
        """Start a new game pack and open it."""
        return _answered(lambda: desk_routes.new_game(held, body))

    @router.post("/open")
    def open_game(body: Annotated[OpenGame, Body()]) -> dict[str, Any]:
        """Switch to an existing game pack."""
        return _answered(lambda: desk_routes.open_game(held, body))

    @router.get("")
    def desk() -> dict[str, Any]:
        """The task list, and nothing else."""
        return _answered(lambda: desk_routes.overview(held))

    @router.get("/vocabulary")
    def vocabulary() -> dict[str, Any]:
        """The condition and effect cascades, with this pack's options."""
        return _answered(lambda: desk_routes.vocabulary(held))

    @router.get("/map")
    def atlas() -> dict[str, Any]:
        """The world map as the author has drawn it so far."""
        return _answered(lambda: desk_routes.atlas(held))

    @router.get("/preview/{collection}/{object_id}")
    def preview(collection: str, object_id: str) -> dict[str, Any]:
        """One object as the engine will see it."""
        return _answered(lambda: desk_routes.preview(held, collection, object_id))

    @router.get("/graph")
    def graph() -> dict[str, Any]:
        """Every scene, what leads to it, and what it leads to."""
        return _answered(lambda: desk_routes.graph(held))

    @router.get("/chart")
    def chart() -> dict[str, Any]:
        """What it takes to win: the dependency chart."""
        return _answered(lambda: desk_routes.chart(held))

    @router.get("/story")
    def story() -> dict[str, Any]:
        """The Story screen: pitch, goal, beats and stubs."""
        return _answered(lambda: desk_routes.story(held))

    @router.post("/story")
    def edit_story(body: Annotated[StoryEdit, Body()]) -> dict[str, Any]:
        """Make one edit to the story."""
        return _answered(lambda: desk_routes.edit_story(held, body))

    @router.post("/story/plan")
    def plan_story(body: Annotated[StoryPlan, Body()]) -> dict[str, Any]:
        """Take one step of planning backwards."""
        return _answered(lambda: desk_routes.plan_story(held, body))

    @router.post("/story/guide")
    def guide_story(body: Annotated[StoryGuide, Body()]) -> dict[str, Any]:
        """Take one step of the Creator's Guide."""
        return _answered(lambda: desk_routes.guide_story(held, body))

    @router.get("/story/shapes")
    def story_shapes() -> dict[str, Any]:
        """The story shapes on offer."""
        return _answered(lambda: desk_routes.story_shapes(held))

    @router.post("/story/shape")
    def apply_story_shape(body: Annotated[StoryShape, Body()]) -> dict[str, Any]:
        """Seed the story with a shape."""
        return _answered(lambda: desk_routes.apply_story_shape(held, body))

    @router.post("/story/spark")
    def story_spark(body: Annotated[StorySpark, Body()]) -> dict[str, Any]:
        """One line to push against."""
        return _answered(lambda: desk_routes.story_spark(held, body))

    @router.post("/roads", status_code=201)
    def link(body: Annotated[Road, Body()]) -> dict[str, Any]:
        """Draw a road between two places, and the ways onto it."""
        return _answered(lambda: desk_routes.link(held, body))

    @router.delete("/roads/{route_id}")
    def unlink(route_id: str) -> dict[str, Any]:
        """Rub out a road, and the ways onto it."""
        return _answered(lambda: desk_routes.unlink(held, route_id))

    @router.get("/problems")
    def problems() -> dict[str, Any]:
        """Everything the validator found, worst first."""
        return _answered(lambda: desk_routes.problems(held))

    @router.get("/sections/{section_id}")
    def section(section_id: str) -> dict[str, Any]:
        """One section's contents."""
        return _answered(lambda: desk_routes.section(held, section_id))

    @router.get("/objects/{collection}")
    def manifest(collection: str) -> dict[str, Any]:
        """The game manifest, or any flow that authors one object."""
        return _answered(lambda: desk_routes.obj(held, collection))

    @router.get("/objects/{collection}/{object_id}")
    def one(collection: str, object_id: str) -> dict[str, Any]:
        """One object's steps, with everything a form needs to draw them."""
        return _answered(lambda: desk_routes.obj(held, collection, object_id))

    @router.post("/answers")
    def answer(body: Annotated[Answer, Body()]) -> dict[str, Any]:
        """Record one answer, and say where the pack stands afterwards."""
        return _answered(lambda: desk_routes.answer(held, body))

    @router.post("/objects/{collection}", status_code=201)
    def create(collection: str, body: Annotated[Made, Body()]) -> dict[str, Any]:
        """Make a new object and open it."""
        return _answered(lambda: desk_routes.create(held, collection, body))

    @router.delete("/objects/{collection}/{object_id}")
    def remove(collection: str, object_id: str) -> dict[str, Any]:
        """Remove an object."""
        return _answered(lambda: desk_routes.remove(held, collection, object_id))

    @router.post("/build")
    def build(body: Annotated[Built, Body()]) -> dict[str, Any]:
        """Turn a cascade's answers into an authored condition or effect."""
        return _answered(lambda: desk_routes.build(held, body))

    @router.get("/playtest")
    def rehearsal() -> dict[str, Any]:
        """The playtest setup, with its pickers already resolved."""
        return _answered(lambda: desk_routes.rehearsal(held))

    @router.post("/playtest", status_code=201)
    def playtest(body: Annotated[Trial, Body()]) -> dict[str, Any]:
        """Open a playthrough of the pack as it stands, unsaved and all."""
        return _answered(lambda: desk_routes.playtest(held, body, register))

    @router.post("/export")
    def export(
        into: Annotated[str | None, Body(embed=True)] = None,
        inline: Annotated[bool, Body(embed=True)] = False,
    ) -> dict[str, Any]:
        """Write the pack out as one file somebody else can open."""
        return _answered(lambda: desk_routes.export(held, into, inline))

    @router.post("/backup")
    def backup(
        into: Annotated[str | None, Body(embed=True)] = None,
        inline: Annotated[bool, Body(embed=True)] = False,
    ) -> dict[str, Any]:
        """Write the whole project out, `.mace/` included."""
        return _answered(lambda: desk_routes.backup(held, into, inline))

    @router.post("/import")
    def import_shared(body: Annotated[Handover, Body()]) -> dict[str, Any]:
        """Take somebody's shared pack in."""
        return _answered(lambda: desk_routes.import_shared(held, body))

    @router.post("/restore")
    def restore(body: Annotated[Handover, Body()]) -> dict[str, Any]:
        """Bring a project backup back."""
        return _answered(lambda: desk_routes.restore(held, body))

    @router.post("/save")
    def save() -> dict[str, Any]:
        """Write every changed file."""
        return _answered(lambda: desk_routes.save(held))

    @router.get("/review")
    def review() -> dict[str, Any]:
        """What changed since the author last looked, by beat."""
        return _answered(lambda: desk_routes.review_list(held))

    @router.post("/review/accept")
    def review_accept(body: Annotated[Judgement, Body()]) -> dict[str, Any]:
        """Accept some changes."""
        return _answered(lambda: desk_routes.review_accept(held, body))

    @router.post("/review/accept-all")
    def review_accept_all() -> dict[str, Any]:
        """Accept every change waiting."""
        return _answered(lambda: desk_routes.review_accept_all(held))

    @router.post("/review/reject")
    def review_reject(body: Annotated[Judgement, Body()]) -> dict[str, Any]:
        """Put the approved version back, with an optional note for Claude."""
        return _answered(lambda: desk_routes.review_reject(held, body))

    @router.post("/resolve")
    def resolve(body: Annotated[Resolution, Body()]) -> dict[str, Any]:
        """Keep mine or theirs for something changed in both places."""
        return _answered(lambda: desk_routes.resolve(held, body))

    @router.post("/import-changes")
    def import_changes(body: Annotated[Pasted, Body()]) -> dict[str, Any]:
        """Write a pasted bundle of changes into the pack, for review."""
        return _answered(lambda: desk_routes.import_changes(held, body))

    @router.get("/brief")
    def brief() -> dict[str, Any]:
        """The brief to paste into a chat with Claude."""
        return _answered(lambda: desk_routes.brief(held))

    @router.get("/files")
    def files() -> dict[str, Any]:
        """Every file of the open project, for a client to keep elsewhere."""
        return _answered(lambda: desk_routes.project_files(held))

    @router.get("/files/disk")
    def files_on_disk() -> dict[str, Any]:
        """Every file as it is on disk now, saving nothing first."""
        return _answered(lambda: desk_routes.project_files(held, save=False))

    @router.post("/files")
    def send_files(body: Annotated[Sent, Body()]) -> dict[str, Any]:
        """Write files that arrived from elsewhere into a project."""
        return _answered(lambda: desk_routes.write_files(held, body))

    @router.post("/published")
    def published(body: Annotated[Listing, Body()]) -> dict[str, Any]:
        """The game laid out for a public games repository."""
        return _answered(lambda: desk_routes.published_files(held, body))

    return router
