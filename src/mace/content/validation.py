"""Checking a loaded library, and saying what is wrong in an author's terms.

The loader answers "can this be built at all". This answers the harder and more
useful question: is it any good? A reference that points at nothing, a scene no
path reaches, a quest the game never starts — none of these stop a pack loading
and all of them ruin a playthrough.

Three severities, because they need three different reactions:

- **error** — the game is broken. CI fails.
- **warning** — almost certainly a mistake, but the game runs. A scene nothing
  reaches is content the author wrote and no player will ever see.
- **note** — worth a look. Often deliberate.

Every problem carries the pack, the file, the id, and the field, because
"something is wrong somewhere in your world" helps nobody.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from types import UnionType
from typing import Annotated, Any, Union, get_args, get_origin

from mace.content.errors import ContentError
from mace.content.ids import qualify
from mace.content.library import COLLECTION_MODELS, Library, LoadedPack
from mace.content.loader import load_best_effort
from mace.model import (
    Calendar,
    ClimateOverride,
    Condition,
    Entity,
    EnvResponse,
    Game,
    Location,
    Move,
    RecipePart,
    Scene,
)
from mace.model.base import (
    OPPONENT,
    RESERVED_ACTORS,
    RESERVED_RESPONSES,
    ContentModel,
    Reference,
)
from mace.model.calendar import STANDARD_YEAR
from mace.model.conditions import DayPartIs
from mace.model.effects import (
    AdjustNeed,
    AdvanceQuest,
    Effect,
    FireEvent,
    MoveActor,
    Place,
    RemoveEntity,
    ReplaceEntity,
    SetPressure,
)

__all__ = [
    "Problem",
    "Report",
    "Severity",
    "as_problem",
    "references",
    "validate_library",
    "validate_paths",
]


class Severity(Enum):
    """How much a problem matters."""

    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"


@dataclass(frozen=True, slots=True)
class Problem:
    """One thing wrong with a pack.

    Attributes
    ----------
    severity : Severity
        How much it matters.
    message : str
        What is wrong, phrased for the author.
    pack : str
        The pack it is in.
    path : Path or None
        The file, where one object is at fault.
    collection : str or None
        The collection the object belongs to.
    object_id : str or None
        The object's local id.
    field : str or None
        The field within the object.
    """

    severity: Severity
    message: str
    pack: str
    path: Path | None = None
    collection: str | None = None
    object_id: str | None = None
    field: str | None = None

    def __str__(self) -> str:
        """Render the problem as one line, location first.

        Returns
        -------
        str
            `severity  pack → collection/id.field: message`.
        """
        where = [self.pack]
        if self.collection and self.object_id:
            where.append(f"{self.collection}/{self.object_id}")
        elif self.collection:
            where.append(self.collection)
        location = " → ".join(where)
        if self.field:
            location = f"{location}.{self.field}"
        return f"{self.severity.value:<7} {location}: {self.message}"


@dataclass(frozen=True, slots=True)
class Report:
    """Everything found while validating.

    Attributes
    ----------
    problems : tuple of Problem
        Every problem, in the order found.
    """

    problems: tuple[Problem, ...] = ()

    @property
    def errors(self) -> tuple[Problem, ...]:
        """The problems that break the game.

        Returns
        -------
        tuple of Problem
            Problems at error severity.
        """
        return self._at(Severity.ERROR)

    @property
    def warnings(self) -> tuple[Problem, ...]:
        """The problems that are probably mistakes.

        Returns
        -------
        tuple of Problem
            Problems at warning severity.
        """
        return self._at(Severity.WARNING)

    @property
    def notes(self) -> tuple[Problem, ...]:
        """The observations worth a look.

        Returns
        -------
        tuple of Problem
            Problems at note severity.
        """
        return self._at(Severity.NOTE)

    @property
    def ok(self) -> bool:
        """Whether the content is usable.

        Returns
        -------
        bool
            True when nothing is at error severity.
        """
        return not self.errors

    def _at(self, severity: Severity) -> tuple[Problem, ...]:
        """Filter by severity.

        Parameters
        ----------
        severity : Severity
            The severity to keep.

        Returns
        -------
        tuple of Problem
            Matching problems.
        """
        return tuple(p for p in self.problems if p.severity is severity)

    def summary(self) -> str:
        """One line counting what was found.

        Returns
        -------
        str
            A human-readable tally.
        """
        if not self.problems:
            return "no problems found"
        parts = [
            f"{len(self.errors)} error{'s' if len(self.errors) != 1 else ''}",
            f"{len(self.warnings)} warning{'s' if len(self.warnings) != 1 else ''}",
            f"{len(self.notes)} note{'s' if len(self.notes) != 1 else ''}",
        ]
        return ", ".join(parts)

    def format(self, *, include: Severity | None = None) -> str:
        """Render the whole report.

        Parameters
        ----------
        include : Severity or None
            Show only this severity, or everything when None.

        Returns
        -------
        str
            One problem per line, then a summary.
        """
        shown = self.problems if include is None else self._at(include)
        lines = [str(problem) for problem in shown]
        lines.append(self.summary())
        return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class Found:
    """One reference found inside a definition.

    Attributes
    ----------
    field : str
        The dotted path to the field, in authoring names.
    reference : str
        What the author wrote.
    collection : str
        The collection it should resolve against.
    """

    field: str
    reference: str
    collection: str


def references(model: ContentModel, path: str = "") -> Iterator[Found]:
    """Find every reference inside a definition, however deeply nested.

    Reference fields say what they point at (`mace.model.base.Reference`), so
    this walks the annotations rather than keeping a second list of which field
    means what — the two could not then disagree.

    Parameters
    ----------
    model : ContentModel
        The definition to search.
    path : str
        The dotted path walked so far.

    Yields
    ------
    Found
        Each reference, with the field it came from.
    """
    for name, field in type(model).model_fields.items():
        value = getattr(model, name)
        here = f"{path}.{field.alias or name}" if path else (field.alias or name)
        marker = next((m for m in field.metadata if isinstance(m, Reference)), None)
        if marker is not None and isinstance(value, str):
            yield Found(here, value, marker.collection)
            continue
        yield from _walk(field.annotation, value, here)


def _walk(annotation: Any, value: Any, path: str) -> Iterator[Found]:
    """Walk one value alongside its annotation, yielding references.

    Parameters
    ----------
    annotation : object
        The declared type of the value.
    value : object
        The value itself.
    path : str
        The dotted path walked so far.

    Yields
    ------
    Found
        Each reference found.
    """
    if value is None:
        return

    if isinstance(value, ContentModel):
        # The declared type may be a base class — `Condition.payload` is one —
        # so trust the instance over the annotation.
        yield from references(value, path)
        return

    marker = _marker_of(annotation)
    if marker is not None and isinstance(value, str):
        yield Found(path, value, marker.collection)
        return

    # Unwrap in structure order: an annotation's own wrappers, then a union's
    # arms, and only then the shape of the value. Reading the value first would
    # take a union's arguments for a mapping's key and value types.
    if _is_annotated(annotation):
        yield from _walk(get_args(annotation)[0], value, path)
        return

    origin, args = get_origin(annotation), get_args(annotation)

    if origin in (Union, UnionType):
        for arm in args:
            yield from _walk(arm, value, path)
        return

    if isinstance(value, Mapping):
        key_type, value_type = (*args, Any, Any)[:2]
        for key, item in value.items():
            yield from _walk(key_type, key, f"{path}.{key}")
            yield from _walk(value_type, item, f"{path}.{key}")
        return

    if isinstance(value, Sequence) and not isinstance(value, str):
        item_type = args[0] if args else Any
        for index, item in enumerate(value):
            yield from _walk(item_type, item, f"{path}[{index}]")


def _is_annotated(annotation: Any) -> bool:
    """Whether an annotation is an `Annotated[...]`.

    Parameters
    ----------
    annotation : object
        The annotation to test.

    Returns
    -------
    bool
        True for `Annotated`.
    """
    return get_origin(annotation) is Annotated or hasattr(annotation, "__metadata__")


def _marker_of(annotation: Any) -> Reference | None:
    """Read the reference marker off an annotation, if it carries one.

    Parameters
    ----------
    annotation : object
        The annotation to inspect.

    Returns
    -------
    Reference or None
        The marker, or None.
    """
    metadata = getattr(annotation, "__metadata__", ())
    return next((m for m in metadata if isinstance(m, Reference)), None)


def validate_paths(*roots: Path) -> Report:
    """Load and validate everything under the given roots.

    The load is best-effort: an object that will not compile becomes an error
    in the report and the rest of the pack is checked anyway. Stopping at the
    first one meant a single misspelled field hid every other problem behind
    it, so a world got fixed one invisible error at a time — which is bad for
    an author and no better for CI.

    Parameters
    ----------
    *roots : Path
        Directories to search for packs.

    Returns
    -------
    Report
        Everything found, load failures first.
    """
    try:
        loaded = load_best_effort(*roots)
    except ContentError as error:
        # Discovery itself failed — a root that is not there. Nothing was
        # loaded, so there is nothing further to check.
        return Report((as_problem(error),))

    problems = [as_problem(error) for error in loaded.problems]
    problems.extend(validate_library(loaded.library).problems)
    return Report(tuple(problems))


def as_problem(error: ContentError) -> Problem:
    """Render a load failure as a report entry.

    Parameters
    ----------
    error : ContentError
        What would not build.

    Returns
    -------
    Problem
        The same thing, at error severity.
    """
    return Problem(
        severity=Severity.ERROR,
        message=error.message,
        pack=error.pack or "?",
        path=error.path,
        collection=error.collection,
        object_id=error.object_id,
    )


def validate_library(library: Library) -> Report:
    """Check every pack in a loaded library.

    Parameters
    ----------
    library : Library
        The loaded packs.

    Returns
    -------
    Report
        Everything found, worst first within each pack.
    """
    problems: list[Problem] = []
    for pack in library.packs:
        problems.extend(_check_references(library, pack))
        problems.extend(_check_reserved_names(pack))
        problems.extend(_check_game(library, pack))
        problems.extend(_check_backgrounds(library, pack))
        problems.extend(_check_calendar(library, pack))
        problems.extend(_check_event_references(library, pack))
        problems.extend(_check_reachable_scenes(library, pack))
        problems.extend(_check_combat(library, pack))
        problems.extend(_check_economy(library, pack))
        problems.extend(_check_recipes(library, pack))
        problems.extend(_check_trying(library, pack))
        problems.extend(_check_alike(library, pack))
        problems.extend(_check_protection(pack))
        problems.extend(_check_needs(library, pack))
        problems.extend(_check_world_effects(library, pack))
        problems.extend(_check_notes(library, pack))
        problems.extend(_check_dependencies(library, pack))
    return Report(tuple(problems))


def _check_recipes(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A recipe should ask only for things something in scope provides.

    A recipe naming an unknown verb or output item is an error, and the
    reference check already reports it. What this adds is the warning for a
    part nothing can fill: a tag no item in scope carries, or an item that is
    not a thing a player can hold. The recipe loads and the game runs, but the
    recipe can never be made.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One warning per part nothing in scope provides.
    """
    if not pack.recipes and not pack.craft_fallbacks:
        return
    # Fixtures count: a tag only a fixture carries is not a mistake.
    providers = [
        entity
        for scoped in library.reachable(pack.id).packs
        for entity in scoped.entities.values()
        if entity.kind in ("item", "fixture")
    ]
    tags = {tag for entity in providers for tag in entity.tags}

    def check_option(
        local_id: str, collection: str, field: str, tag: str | None, item: str | None
    ) -> Iterator[Problem]:
        if tag is not None and tag not in tags:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"asks for something tagged `{tag}`, and nothing in this "
                    "pack or its dependencies carries that tag, so this can "
                    "never be matched"
                ),
                pack=pack.id,
                collection=collection,
                object_id=local_id,
                field=field,
            )
        if item is None:
            return
        try:
            qualified = library.resolve(item, "entities", within=pack.id)
        except ContentError:
            return  # the reference check reports it
        owner, _, name = qualified.partition(":")
        found = library.pack(owner).entities[name]
        if found.kind not in ("item", "fixture"):
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"asks for `{item}`, which is a `{found.kind}` and not "
                    "something a player can hold, so this can never be matched"
                ),
                pack=pack.id,
                collection=collection,
                object_id=local_id,
                field=field,
            )

    for local_id, fallback in pack.craft_fallbacks.items():
        for where in ("using", "targets"):
            role = getattr(fallback, where)
            if role is None:
                continue
            match = role.if_all or role.if_any
            assert match is not None
            yield from check_option(
                local_id, "craftFallbacks", where, match.tag, match.item
            )
        for position, output in enumerate(fallback.output):
            if output.place is None:
                continue
            try:
                qualified = library.resolve(output.place, "entities", within=pack.id)
            except ContentError:
                continue
            owner, _, name = qualified.partition(":")
            found = library.pack(owner).entities[name]
            if found.kind != "fixture":
                yield Problem(
                    severity=Severity.ERROR,
                    message=(
                        f"places `{output.place}`, which is a `{found.kind}`; "
                        "only a fixture can be set down in the world"
                    ),
                    pack=pack.id,
                    collection="craftFallbacks",
                    object_id=local_id,
                    field=f"output[{position}]",
                )

    for local_id, recipe in pack.recipes.items():
        for where, parts in (("using", recipe.using), ("targets", recipe.targets)):
            for position, part in enumerate(parts):
                if part.any_of:
                    for at, option in enumerate(part.any_of):
                        yield from check_option(
                            local_id,
                            "recipes",
                            f"{where}[{position}].anyOf[{at}]",
                            option.tag,
                            option.item,
                        )
                else:
                    yield from check_option(
                        local_id,
                        "recipes",
                        f"{where}[{position}]",
                        part.tag,
                        part.item,
                    )
        for position, output in enumerate(recipe.output):
            if output.place is None:
                continue
            try:
                qualified = library.resolve(output.place, "entities", within=pack.id)
            except ContentError:
                continue  # the reference check reports it
            owner, _, name = qualified.partition(":")
            found = library.pack(owner).entities[name]
            if found.kind != "fixture":
                yield Problem(
                    severity=Severity.ERROR,
                    message=(
                        f"places `{output.place}`, which is a `{found.kind}`; "
                        "only a fixture can be set down in the world"
                    ),
                    pack=pack.id,
                    collection="recipes",
                    object_id=local_id,
                    field=f"output[{position}]",
                )


def _names_part(
    library: Library, pack: str, parts: Sequence[RecipePart], name: str
) -> bool:
    """Whether a name written in a recipe refers to one of some parts.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : str
        The pack the recipe is written in.
    parts : sequence of RecipePart
        The parts, or a near miss's extras, it may name.
    name : str
        A `tag`, or an `item` reference.

    Returns
    -------
    bool
        True when it is the tag of one, or the item one names, or one of an
        `anyOf`'s.
    """
    for part in parts:
        for option in part.options():
            if option.tag is not None and option.tag == name:
                return True
            if option.item is None:
                continue
            try:
                if library.resolve(name, "entities", within=pack) == library.resolve(
                    option.item, "entities", within=pack
                ):
                    return True
            except ContentError:
                continue
    return False


def _overlap(library: Library, pack: str, one: RecipePart, other: RecipePart) -> bool:
    """Whether some one thing could fill both of two parts.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : str
        The pack the recipes are written in.
    one, other : RecipePart
        Two parts.

    Returns
    -------
    bool
        True when they share a tag or an item, or an item of the one carries
        the tag of the other.
    """

    def entity(reference: str) -> Any:
        try:
            qualified = library.resolve(reference, "entities", within=pack)
        except ContentError:
            return None
        owner, _, name = qualified.partition(":")
        return qualified, library.pack(owner).entities[name]

    for first in one.options():
        for second in other.options():
            if first.tag is not None and first.tag == second.tag:
                return True
            if first.item is not None and second.item is not None:
                a, b = entity(first.item), entity(second.item)
                if a is not None and b is not None and a[0] == b[0]:
                    return True
            for tagged, named in ((first, second), (second, first)):
                if tagged.tag is not None and named.item is not None:
                    found = entity(named.item)
                    if found is not None and tagged.tag in found[1].tags:
                        return True
    return False


def _check_alike(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """Two recipes a player could not tell apart when asked which was meant.

    When one selection fits two recipes the engine asks the player, naming
    each by its verb. Two with the same verb (or both with none) read the same,
    so this warns, once per pair.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        A warning on the later recipe of each pair.
    """
    ids = list(pack.recipes)

    def verb(recipe_id: str) -> str | None:
        named = pack.recipes[recipe_id].verb
        if named is None:
            return None
        try:
            return library.resolve(named, "verbs", within=pack.id)
        except ContentError:
            return named

    def covers(one: Sequence[RecipePart], other: Sequence[RecipePart]) -> bool:
        return all(any(_overlap(library, pack.id, a, b) for b in other) for a in one)

    for later, second_id in enumerate(ids):
        for first_id in ids[:later]:
            first, second = pack.recipes[first_id], pack.recipes[second_id]
            if verb(first_id) != verb(second_id):
                continue
            if all(
                covers(a, b) and covers(b, a)
                for a, b in (
                    (first.using, second.using),
                    (first.targets, second.targets),
                )
            ):
                yield Problem(
                    severity=Severity.WARNING,
                    message=(
                        f"can be claimed by the same things as `{first_id}` "
                        "with the same verb (or none), so when the player is "
                        "asked which was meant they cannot tell these apart; "
                        "give them different verbs"
                    ),
                    pack=pack.id,
                    collection="recipes",
                    object_id=second_id,
                    field="verb",
                )


def _check_protection(pack: LoadedPack) -> Iterator[Problem]:
    """Protection should name hazards the game counts, and the game should have some.

    Only a game's own content is checked: a library's fixture may well protect
    from a hazard this game never lists, and that is the game's choice.

    Parameters
    ----------
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        A warning per protected tag that is not one of the game's hazards, and
        one for an exposure rule with no hazards at all.
    """
    game = pack.game
    if game is None:
        return
    hazards = game.rules.exposure.hazards
    if not hazards and "exposure" in game.rules.survival:
        yield Problem(
            severity=Severity.WARNING,
            message=(
                "`rules.exposure.hazards` is empty but `exposure` is a survival "
                "system, so nothing can ever cost the player exposure"
            ),
            pack=pack.id,
            field="rules.exposure.hazards",
        )

    def unknown(shares: Mapping[str, float]) -> list[str]:
        return sorted(tag for tag in shares if tag not in hazards)

    listed = ", ".join(f"`{tag}`" for tag in hazards) or "none"
    for entity_id, entity in pack.entities.items():
        worn = entity.item.worn if entity.item is not None else None
        for field, shares in (
            ("shelter", entity.shelter),
            ("item.worn.protects", worn.protects if worn is not None else {}),
        ):
            for tag in unknown(shares):
                yield Problem(
                    severity=Severity.WARNING,
                    message=(
                        f"protects against `{tag}`, which is not one of the "
                        f"game's exposure hazards ({listed})"
                    ),
                    pack=pack.id,
                    collection="entities",
                    object_id=entity_id,
                    field=field,
                )
    for location_id, location in pack.locations.items():
        for tag in unknown(location.shelter):
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"shelters from `{tag}`, which is not one of the game's "
                    f"exposure hazards ({listed})"
                ),
                pack=pack.id,
                collection="locations",
                object_id=location_id,
                field="shelter",
            )


def _check_needs(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A need the game turns on should have something that relieves it.

    Hunger and thirst only rise; without an `adjustNeed` with a negative delta
    somewhere in the game or what it depends on (an item's `use`, a scene), the
    player's only way out is the game ending.

    Parameters
    ----------
    library : Library
        The loaded packs, for the game's dependencies.
    pack : LoadedPack
        The pack to check. A library has no `game.yml` and is skipped.

    Yields
    ------
    Problem
        A warning per need that is on and relieved by nothing.
    """
    game = pack.game
    if game is None:
        return
    wanted = [need for need in ("hunger", "thirst") if need in game.rules.survival]
    if not wanted:
        return
    relieved: set[str] = set()
    for one in library.reachable(pack.id).packs:
        for _collection, _local_id, definition in _each_definition(one):
            for effect, _path, _env in _effects_in(definition, ""):
                body = effect.payload
                if not isinstance(body, AdjustNeed):
                    continue
                delta = body.delta
                if isinstance(delta, int | float) and delta < 0:
                    relieved.add(body.need)
                elif not isinstance(delta, int | float):
                    relieved.add(body.need)  # an expression: assume it can
    for need in wanted:
        if need not in relieved:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"`{need}` is a survival system, but nothing in this game or "
                    f"what it depends on relieves it (an `adjustNeed: {{need: "
                    f"{need}, delta: -N}}` in an item's `use` or a scene), so the "
                    "player can only get worse"
                ),
                pack=pack.id,
                field="rules.survival",
            )


def _check_trying(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """The reactions to a wrong attempt must be about the recipe they belong to.

    A near miss or a failure that names something the recipe does not use
    could never lose it. A `failsWhen` that can never apply is a warning.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        An error for a name that is not a part of the recipe, a warning for a
        failure that can never apply.
    """

    def problem(severity: Severity, message: str, local_id: str, field: str) -> Problem:
        return Problem(
            severity=severity,
            message=message,
            pack=pack.id,
            collection="recipes",
            object_id=local_id,
            field=field,
        )

    for local_id, recipe in pack.recipes.items():
        whole = (*recipe.using, *recipe.targets)
        for place, miss in enumerate(recipe.near_misses):
            where = f"nearMisses[{place}]"
            for position, name in enumerate(miss.missing):
                if not _names_part(library, pack.id, whole, name):
                    yield problem(
                        Severity.ERROR,
                        f"`missing` names `{name}`, which is not a part of "
                        "this recipe",
                        local_id,
                        f"{where}.missing[{position}]",
                    )
            for position, name in enumerate(miss.lose):
                if not _names_part(
                    library,
                    pack.id,
                    (*whole, *miss.extra_using, *miss.extra_targets),
                    name,
                ):
                    yield problem(
                        Severity.ERROR,
                        f"`lose` names `{name}`, which is not a part of this "
                        "recipe, or one of its extras",
                        local_id,
                        f"{where}.lose[{position}]",
                    )
                elif any(
                    _same_part(library, pack.id, whole, gone, name)
                    for gone in miss.missing
                ):
                    yield problem(
                        Severity.ERROR,
                        f"`lose` names `{name}`, which this near miss also "
                        "lists as `missing`, so it is never there to lose",
                        local_id,
                        f"{where}.lose[{position}]",
                    )
            if (
                not miss.missing
                and not miss.extra_using
                and not miss.extra_targets
                and not miss.swapped
            ):
                yield problem(
                    Severity.WARNING,
                    "lists no `missing`, no extras and is not `swapped`, so it "
                    "is the recipe itself and never fires",
                    local_id,
                    where,
                )
        for place, failure in enumerate(recipe.fails_when):
            where = f"failsWhen[{place}]"
            for position, name in enumerate(failure.lose):
                if not _names_part(library, pack.id, whole, name):
                    yield problem(
                        Severity.ERROR,
                        f"`lose` names `{name}`, which is not a part of this recipe",
                        local_id,
                        f"{where}.lose[{position}]",
                    )
            if failure.when and not recipe.when:
                yield problem(
                    Severity.WARNING,
                    "has a `when`, but the recipe has none that can stop it, so "
                    "this failure never applies",
                    local_id,
                    where,
                )
            if not failure.when and recipe.chance is None:
                yield problem(
                    Severity.WARNING,
                    "has no `when`, so it answers a lost `chance` roll, and "
                    "the recipe has no `chance`: it never applies",
                    local_id,
                    where,
                )


def _same_part(
    library: Library, pack: str, parts: Sequence[RecipePart], one: str, other: str
) -> bool:
    """Whether two names refer to the same part of a recipe.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : str
        The pack the recipe is written in.
    parts : sequence of RecipePart
        The recipe's parts.
    one, other : str
        Two names.

    Returns
    -------
    bool
        True when some part is named by both.
    """
    return any(
        _names_part(library, pack, (part,), one)
        and _names_part(library, pack, (part,), other)
        for part in parts
    )


#: Effects that ask the runner for something. An entity's `env` response has no
#: runner to ask, so these are dropped there.
_RUNNER_REQUESTS = frozenset(
    {
        "advanceTime",
        "endGame",
        "fireEvent",
        "playScene",
        "rest",
        "restart",
        "setPressure",
        "startCombat",
    }
)


def _effects_in(
    value: Any, path: str, in_env: bool = False
) -> Iterator[tuple[Effect, str, bool]]:
    """Every effect inside a definition, with where it is and whether it is
    in an entity's own `env` response.

    Parameters
    ----------
    value : object
        A model, or something inside one.
    path : str
        The dotted path walked so far.
    in_env : bool
        Whether the walk is inside an `EnvResponse`.

    Yields
    ------
    tuple of (Effect, str, bool)
        The effect, its path, and whether it is in an `env` response.
    """
    if isinstance(value, Effect):
        yield value, path, in_env
    elif isinstance(value, ContentModel):
        for name, field in type(value).model_fields.items():
            yield from _effects_in(
                getattr(value, name),
                f"{path}.{field.alias or name}" if path else (field.alias or name),
                in_env or isinstance(value, EnvResponse),
            )
    elif isinstance(value, Mapping):
        for key, one in value.items():
            yield from _effects_in(one, f"{path}.{key}", in_env)
    elif isinstance(value, tuple | list):
        for position, one in enumerate(value):
            yield from _effects_in(one, f"{path}[{position}]", in_env)


def _check_world_effects(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """The effects that change what exists must be able to do what they say.

    `removeEntity` and `replaceEntity` can leave `entity` out only in an
    entity's own `env` response, where it means that entity, and can never
    take the player. `place` can only set down a fixture. And an `env` response
    cannot ask the runner for a scene, time or a fight, so those are dropped.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Errors for effects that cannot work, warnings for those dropped.
    """

    def at(
        collection: str, local_id: str, field: str, severity: Severity, why: str
    ) -> Problem:
        return Problem(
            severity=severity,
            message=why,
            pack=pack.id,
            collection=collection,
            object_id=local_id,
            field=field,
        )

    def entity_of(reference: str) -> Entity | None:
        try:
            qualified = library.resolve(reference, "entities", within=pack.id)
        except ContentError:
            return None  # the reference check reports it
        owner, _, name = qualified.partition(":")
        return library.pack(owner).entities.get(name)

    for collection, local_id, definition in _each_definition(pack):
        playable = isinstance(definition, Entity) and definition.playable
        for effect, path, in_env in _effects_in(definition, ""):
            payload = effect.payload
            if isinstance(payload, RemoveEntity | ReplaceEntity):
                if payload.entity is None and not in_env:
                    yield at(
                        collection,
                        local_id,
                        path,
                        Severity.ERROR,
                        f"`{effect.tag}` leaves out `entity`, which only means "
                        "something in an entity's own `env` response",
                    )
                    continue
                if payload.entity is None and playable:
                    yield at(
                        collection,
                        local_id,
                        path,
                        Severity.ERROR,
                        f"`{effect.tag}` in the player's own `env` response "
                        "would take the player out of the world",
                    )
                    continue
                target = None if payload.entity is None else entity_of(payload.entity)
                if payload.entity == "player" or (
                    target is not None and target.playable
                ):
                    yield at(
                        collection,
                        local_id,
                        path,
                        Severity.ERROR,
                        f"`{effect.tag}` names the player, who cannot be taken "
                        "out of the world",
                    )
            elif isinstance(payload, Place):
                found = entity_of(payload.entity)
                if found is not None and found.kind != "fixture":
                    yield at(
                        collection,
                        local_id,
                        path,
                        Severity.ERROR,
                        f"`place` names `{payload.entity}`, which is a "
                        f"`{found.kind}`; only a fixture can be set down",
                    )
            if in_env and isinstance(payload, MoveActor) and payload.actor == "player":
                yield at(
                    collection,
                    local_id,
                    path,
                    Severity.WARNING,
                    "`move` of the player in an `env` response only "
                    "works while the player is there: off-screen, the move "
                    "is undone when the response has run",
                )
            if in_env and effect.tag in _RUNNER_REQUESTS:
                yield at(
                    collection,
                    local_id,
                    path,
                    Severity.WARNING,
                    f"`{effect.tag}` in an `env` response is dropped: it asks "
                    "the runner for a scene, time or a fight, and an `env` "
                    "response has only events to give back",
                )


def _check_dependencies(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """What the game needs against what gives it: keys, deadlocks, dead ends.

    The reading itself lives in `mace.wizard.dependencies`, which the
    dependency chart draws from, so the two cannot disagree. It is imported
    here rather than at the top because the wizard package imports this module.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack : LoadedPack
        The pack to check. A library pack has no start and no goal, so it is
        skipped for the same reason `_check_reachable_scenes` skips it.

    Yields
    ------
    Problem
        A warning per missing key, an error per certain deadlock, a note per
        flag nothing checks.
    """
    from mace.wizard.dependencies import analyze  # noqa: PLC0415

    try:
        findings = analyze(library, pack).findings
    except Exception as error:  # noqa: BLE001 — a reading, never a gate
        # The analysis is advice over content that already compiled. A bug in
        # it must not take the whole problem list down with it — an author
        # mid-sentence would lose every other message too.
        yield Problem(
            severity=Severity.NOTE,
            message=f"the dependency check could not read this game ({error})",
            pack=pack.id,
        )
        return
    for finding in findings:
        yield Problem(
            severity=Severity(finding.severity),
            message=finding.message,
            pack=finding.pack,
            collection=finding.collection,
            object_id=finding.object_id,
            field=finding.field,
        )


def _each_definition(
    pack: LoadedPack,
) -> Iterator[tuple[str, str, ContentModel]]:
    """Every modelled definition in a pack.

    Parameters
    ----------
    pack : LoadedPack
        The pack to walk.

    Yields
    ------
    tuple of (str, str, ContentModel)
        Collection, local id, and definition.
    """
    for collection in COLLECTION_MODELS:
        for local_id, definition in pack.collection(collection).items():
            yield collection, local_id, definition


def _check_references(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """Every reference in a pack must name something that exists.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One error per reference that resolves to nothing.
    """
    sources: list[tuple[str | None, str | None, ContentModel]] = [
        (collection, local_id, definition)
        for collection, local_id, definition in _each_definition(pack)
    ]
    if pack.game is not None:
        sources.append(("game", None, pack.game))

    for collection, local_id, definition in sources:
        for found in references(definition):
            if found.collection not in COLLECTION_MODELS:
                continue
            if found.collection == "entities" and (
                found.reference in RESERVED_ACTORS or found.reference == OPPONENT
            ):
                continue
            try:
                library.resolve(found.reference, found.collection, within=pack.id)
            except ContentError as error:
                yield Problem(
                    severity=Severity.ERROR,
                    message=error.message,
                    pack=pack.id,
                    collection=collection,
                    object_id=local_id,
                    field=found.field,
                )


def _check_reserved_names(pack: LoadedPack) -> Iterator[Problem]:
    """An entity may not take a name the engine reserves.

    Parameters
    ----------
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One error per collision.
    """
    for reserved in sorted(RESERVED_ACTORS & set(pack.entities)):
        yield Problem(
            severity=Severity.ERROR,
            message=(
                f"`{reserved}` is reserved — content uses it to mean whichever "
                "entity `game.player.entity` names. Give this one another id."
            ),
            pack=pack.id,
            collection="entities",
            object_id=reserved,
        )
    if OPPONENT in pack.entities:
        yield Problem(
            severity=Severity.ERROR,
            message=(
                f"`{OPPONENT}` is reserved — an effect run during a fight uses "
                "it to mean the enemy it is aimed at. Give this one another id."
            ),
            pack=pack.id,
            collection="entities",
            object_id=OPPONENT,
        )


def _check_game(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """The game manifest must describe a game that can start.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Errors for a protagonist who cannot act, warnings for loose ends.
    """
    game = pack.game
    if game is None:
        return

    protagonist: Entity | None = None
    try:
        found = library.find(game.player.entity, "entities", within=pack.id)
        protagonist = found if isinstance(found, Entity) else None
    except ContentError:
        return  # Already reported by the reference check.

    if protagonist is None:
        return

    if not protagonist.playable:
        yield Problem(
            severity=Severity.ERROR,
            message=(
                f"`{game.player.entity}` is the protagonist but is not marked "
                "`playable: true`"
            ),
            pack=pack.id,
            collection="game",
            field="player.entity",
        )

    stats = protagonist.stats or {}
    for role, stat in (
        ("vitalPool", game.rules.vital_pool),
        ("effortPool", game.rules.effort_pool),
    ):
        if stat not in stats:
            yield Problem(
                severity=Severity.ERROR,
                message=(
                    f"`{stat}` is the {role} but `{protagonist.id}` has no such "
                    f"stat; it has {', '.join(sorted(stats)) or 'none'}"
                ),
                pack=pack.id,
                collection="game",
                field=f"rules.{role}",
            )
        elif stats[stat].max is None:
            yield Problem(
                severity=Severity.NOTE,
                message=(
                    f"`{stat}` is a pool with no `max`, so it has nothing to "
                    "refill to"
                ),
                pack=pack.id,
                collection="entities",
                object_id=protagonist.id,
                field=f"stats.{stat}",
            )

    if game.rules.on_defeat is not None:
        yield from _check_on_defeat(library, pack, game)

    if not game.win_conditions and not game.quests:
        yield Problem(
            severity=Severity.WARNING,
            message="has no win conditions and no quests, so it cannot be won",
            pack=pack.id,
            collection="game",
        )

    started = set(game.quests) | _quests_started(pack)
    for local_id in sorted(pack.quests):
        if local_id not in started:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "is never started — add it to `game.quests`, or start it "
                    "from a scene"
                ),
                pack=pack.id,
                collection="quests",
                object_id=local_id,
            )


def _check_on_defeat(
    library: Library, pack: LoadedPack, game: Game
) -> Iterator[Problem]:
    """`rules.onDefeat` should put the vital pool back.

    A lost fight leaves the player at zero of the vital pool, and most games
    lose on exactly that. A defeat scene that never restores it is a game over
    wearing a story.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolving the scene.
    pack : LoadedPack
        The game pack.
    game : Game
        Its manifest.

    Yields
    ------
    Problem
        A warning when the scene cannot be shown to restore the pool.
    """
    assert game.rules.on_defeat is not None
    try:
        found = library.find(game.rules.on_defeat, "scenes", within=pack.id)
    except ContentError:
        return  # Already reported by the reference check.
    if not isinstance(found, Scene):
        return
    vital = game.rules.vital_pool
    effects = list(found.effects)
    for choice in found.choices:
        effects.extend(choice.effects)
    for effect in effects:
        body = effect.payload
        if effect.tag == "rest":
            return
        if effect.tag in {"setStat", "adjustStat"} and (
            getattr(body, "stat", None) == vital
            and getattr(body, "actor", "player") in RESERVED_ACTORS
        ):
            return
    yield Problem(
        severity=Severity.WARNING,
        message=(
            f"`rules.onDefeat` is `{game.rules.on_defeat}`, which never restores "
            f"`{vital}`; a player beaten to zero will still lose the game unless "
            "that scene `setStat`s or `adjustStat`s it (or `rest`s)"
        ),
        pack=pack.id,
        collection="game",
        field="rules.onDefeat",
    )


def _check_economy(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A market economy has to have something to pay with, and shelves to buy.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        An error for a market economy with no currency, and notes for the
        two ways a market can be written and never reached.
    """
    game = pack.game
    if game is not None and game.rules.economy == "market":
        if game.rules.currency is None:
            yield Problem(
                severity=Severity.ERROR,
                message=(
                    "runs a market economy but names no `rules.currency`, so "
                    "a price the engine works out cannot be paid"
                ),
                pack=pack.id,
                collection="game",
                field="rules.currency",
            )
        if not any(one.markets for one in library.packs):
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "runs a market economy but nothing defines a market, so "
                    "there is nowhere to trade"
                ),
                pack=pack.id,
                collection="game",
                field="rules.economy",
            )

    simple = game is not None and game.rules.economy != "market"
    for local_id in sorted(pack.entities):
        merchant = pack.entities[local_id].merchant
        if merchant is None:
            continue
        if simple:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "keeps a market stall, but this game runs `economy: "
                    "simple` — the stall will never be offered"
                ),
                pack=pack.id,
                collection="entities",
                object_id=local_id,
                field="merchant",
            )
        if merchant.capital is not None and merchant.restock_ticks is None:
            yield Problem(
                severity=Severity.NOTE,
                message=(
                    "has a purse that never refills, so once a player has "
                    "sold them out they stop buying for the rest of the game"
                ),
                pack=pack.id,
                collection="entities",
                object_id=local_id,
                field="merchant.restockTicks",
            )


def _check_backgrounds(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """Backgrounds must grant things the protagonist can actually hold.

    A background is a variation on one particular person, so a grant naming a
    stat that person does not have is dead content: the engine skips it and
    the player never finds out why the poacher is not sneakier. The same goes
    for a background nothing offers — it is written, it validates, and it is
    unreachable, which is exactly the class of mistake the wizard exists to
    stop happening silently.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Warnings for grants and backgrounds that go nowhere.
    """
    game = pack.game
    protagonist: Entity | None = None
    if game is not None:
        try:
            found = library.find(game.player.entity, "entities", within=pack.id)
            protagonist = found if isinstance(found, Entity) else None
        except ContentError:
            protagonist = None

    offered = set()
    if game is not None:
        for reference in game.player.backgrounds:
            try:
                offered.add(library.resolve(reference, "backgrounds", within=pack.id))
            except ContentError:
                continue

    if game is not None and game.player.creation_points and protagonist is not None:
        if not any(stat.customizable for stat in (protagonist.stats or {}).values()):
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"offers {game.player.creation_points} creation points and "
                    f"`{protagonist.id}` has no `customizable: true` stat to "
                    "spend them on"
                ),
                pack=pack.id,
                collection="game",
                field="player.creationPoints",
            )

    for local_id, background in sorted(pack.backgrounds.items()):
        if game is not None and qualify(pack.id, local_id) not in offered:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "is never offered — add it to `game.player.backgrounds`, "
                    "or nobody can ever play it"
                ),
                pack=pack.id,
                collection="backgrounds",
                object_id=local_id,
            )
        if protagonist is None:
            continue
        stats = protagonist.stats or {}
        for name in background.stats:
            if name not in stats:
                yield Problem(
                    severity=Severity.WARNING,
                    message=(
                        f"grants `{name}`, which `{protagonist.id}` does not "
                        f"have; they have {', '.join(sorted(stats)) or 'none'}"
                    ),
                    pack=pack.id,
                    collection="backgrounds",
                    object_id=local_id,
                    field=f"stats.{name}",
                )


def _check_event_references(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """`fireEvent` and `setPressure` must name an event of one kind or the other.

    The generic reference check works off a field's `Reference` marker, which
    names exactly one collection. These two fields name either, so they are
    checked here rather than being left as a runtime surprise.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One error per reference that names nothing.
    """
    for collection, local_id, definition in _each_definition(pack):
        for path, reference in _events_named(definition):
            if any(
                _resolves(library, pack, reference, target)
                for target in ("celestialEvents", "pressureEvents")
            ):
                continue
            yield Problem(
                severity=Severity.ERROR,
                message=(
                    f"`{reference}` is not a celestial or pressure event, "
                    "here or in this pack's dependencies"
                ),
                pack=pack.id,
                collection=collection,
                object_id=local_id,
                field=path,
            )


def _resolves(
    library: Library, pack: LoadedPack, reference: str, collection: str
) -> bool:
    """Whether a reference names something in one collection.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack : LoadedPack
        The pack the reference was written in.
    reference : str
        As the author wrote it.
    collection : str
        Where to look.

    Returns
    -------
    bool
        Whether it resolves.
    """
    try:
        library.resolve(reference, collection, within=pack.id)
    except ContentError:
        return False
    return True


def _quests_started(pack: LoadedPack) -> set[str]:
    """Every quest something in a pack starts with an `advanceQuest` effect.

    A quest chained from another's `onComplete`, or begun by a scene, is as
    started as one listed in `game.quests`; only a quest nothing starts at all
    is a loose end.

    Parameters
    ----------
    pack : LoadedPack
        The pack to search.

    Returns
    -------
    set of str
        The quests named, as written (bare local ids, or `pack:id`).
    """
    started: set[str] = set()
    for _collection, _local_id, definition in _each_definition(pack):
        started.update(_advanced_in(definition))
    if pack.game is not None:
        started.update(_advanced_in(pack.game))
    return {
        reference.split(":", 1)[1] if reference.startswith(f"{pack.id}:") else reference
        for reference in started
    }


def _advanced_in(value: Any) -> Iterator[str]:
    """Find the quests `advanceQuest` effects name inside a validated value.

    Parameters
    ----------
    value : object
        A model, collection, or scalar.

    Yields
    ------
    str
        Each quest named.
    """
    if isinstance(value, AdvanceQuest):
        yield value.quest
        return
    if isinstance(value, ContentModel):
        for name in type(value).model_fields:
            yield from _advanced_in(getattr(value, name))
        return
    if isinstance(value, Mapping):
        for item in value.values():
            yield from _advanced_in(item)
        return
    if isinstance(value, tuple | list):
        for item in value:
            yield from _advanced_in(item)


def _events_named(
    definition: ContentModel, path: str = ""
) -> Iterator[tuple[str, str]]:
    """Every world event a definition names, and where it named it.

    Parameters
    ----------
    definition : ContentModel
        The definition to walk.
    path : str
        The field path reached so far.

    Yields
    ------
    tuple of (str, str)
        The field path, and the event named there.
    """
    for name, field in type(definition).model_fields.items():
        yield from _events_in(
            getattr(definition, name), f"{path}.{field.alias or name}".lstrip(".")
        )


def _events_in(value: Any, path: str) -> Iterator[tuple[str, str]]:
    """Find world-event references in a validated value.

    Parameters
    ----------
    value : object
        A model, collection, or scalar.
    path : str
        The field path it was reached by.

    Yields
    ------
    tuple of (str, str)
        The field path, and the event named there.
    """
    if isinstance(value, FireEvent | SetPressure):
        yield f"{path}.event", value.event
        return
    if isinstance(value, ContentModel):
        yield from _events_named(value, path)
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield from _events_in(item, f"{path}.{key}")
        return
    if isinstance(value, tuple | list):
        for index, item in enumerate(value):
            yield from _events_in(item, f"{path}[{index}]")


def _check_calendar(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """The day parts and seasons content names must exist in the calendar.

    A `{dayPart: [evening]}` condition on a calendar that has no `evening` is
    a condition that can never hold — silently, forever. It is the kind of
    mistake that only shows up as "that description never appears", so it is
    worth an error at load time rather than a shrug at runtime.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolving the game's calendar.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Errors for names the calendar does not declare.
    """
    game = pack.game
    if game is None:
        return

    calendar = STANDARD_YEAR
    if game.world.calendar is not None:
        try:
            found = library.find(game.world.calendar, "calendars", within=pack.id)
        except ContentError:
            return  # Already reported by the reference check.
        assert isinstance(found, Calendar)
        calendar = found

    parts = {part.id for part in calendar.day_parts}
    seasons = {season.id for season in calendar.seasons}

    if game.world.start_season is not None and game.world.start_season not in seasons:
        yield Problem(
            severity=Severity.ERROR,
            message=(
                f"starts in season `{game.world.start_season}`, which "
                f"`{calendar.id}` does not have; it has "
                f"{', '.join(sorted(seasons))}"
            ),
            pack=pack.id,
            collection="game",
            field="world.startSeason",
        )

    for collection, local_id, definition in _each_definition(pack):
        for path, named in _day_parts_named(definition):
            if named in parts:
                continue
            yield Problem(
                severity=Severity.ERROR,
                message=(
                    f"names day part `{named}`, which `{calendar.id}` does not "
                    f"have; it has {', '.join(sorted(parts))}"
                ),
                pack=pack.id,
                collection=collection,
                object_id=local_id,
                field=path,
            )


def _day_parts_named(
    definition: ContentModel, path: str = ""
) -> Iterator[tuple[str, str]]:
    """Every day part a definition names, and where it named it.

    Parameters
    ----------
    definition : ContentModel
        The definition to walk.
    path : str
        The field path reached so far.

    Yields
    ------
    tuple of (str, str)
        The field path, and the day part named there.
    """
    for name, field in type(definition).model_fields.items():
        value = getattr(definition, name)
        here = f"{path}.{field.alias or name}".lstrip(".")
        yield from _day_parts_in(value, here)


def _day_parts_in(value: Any, path: str) -> Iterator[tuple[str, str]]:
    """Find day-part names in a validated value.

    Parameters
    ----------
    value : object
        A model, collection, or scalar.
    path : str
        The field path it was reached by.

    Yields
    ------
    tuple of (str, str)
        The field path, and the day part named there.
    """
    if isinstance(value, Condition):
        if isinstance(value.payload, DayPartIs):
            for named in value.payload.parts:
                yield path, named
        yield from _day_parts_named(value.payload, path)
        return
    if isinstance(value, ClimateOverride):
        if value.day_part is not None:
            yield f"{path}.dayPart", value.day_part
        return
    if isinstance(value, ContentModel):
        yield from _day_parts_named(value, path)
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield from _day_parts_in(item, f"{path}.{key}")
        return
    if isinstance(value, tuple | list):
        for index, item in enumerate(value):
            yield from _day_parts_in(item, f"{path}[{index}]")


def _check_reachable_scenes(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A scene nothing points at is content no player will ever see.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolving references into this pack.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One warning per unreachable scene.
    """
    if not pack.manifest.is_game:
        # A library pack's scenes are meant to be reached from packs that
        # depend on it, which this pack cannot see. Warning about them would
        # make every library noisy and teach people to ignore the warning.
        return

    reached: set[str] = set()
    for _collection, _local_id, definition in _each_definition(pack):
        reached.update(_scene_targets(library, pack, definition))
    if pack.game is not None:
        reached.update(_scene_targets(library, pack, pack.game))

    for local_id in sorted(pack.scenes):
        if qualify(pack.id, local_id) not in reached:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "is not reached from anywhere — no entity, location, "
                    "scene, or effect leads to it"
                ),
                pack=pack.id,
                collection="scenes",
                object_id=local_id,
            )


def _scene_targets(
    library: Library, pack: LoadedPack, definition: ContentModel
) -> set[str]:
    """Qualified ids of every scene a definition can lead to.

    A scene does not count as reaching itself, so a scene whose only inbound
    reference is its own `goto` is still reported as unreachable.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack the definition belongs to.
    definition : ContentModel
        The definition to search.

    Returns
    -------
    set of str
        Qualified scene ids.
    """
    targets: set[str] = set()
    for found in references(definition):
        if found.collection != "scenes":
            continue
        try:
            qualified = library.resolve(found.reference, "scenes", within=pack.id)
        except ContentError:
            continue
        if isinstance(definition, Scene) and qualified == qualify(
            pack.id, definition.id
        ):
            continue
        targets.add(qualified)
    return targets


def _check_dead_ends(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A place with no way out is a place a playthrough can end in by accident.

    "No exits" on its own is not the problem, and saying it was produced a
    permanent false positive on every route waypoint in the repo — the middle
    of a bridge is not a place with roads leading off it, and the journey menu
    is how you leave. A note nobody can act on teaches people to ignore notes.

    So the question asked here is the useful one: **can the player get out?**
    Three answers count — an exit, being a waypoint on some route, or a scene
    reachable from here that moves them, restarts, or ends the game.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        One note per place with no way out of it.
    """
    if not pack.manifest.is_game:
        # A library's locations are meant to be built on, and the pack that
        # builds on them is the one that adds the exits and lays the roads —
        # which this pack cannot see. The same reason `_check_reachable_scenes`
        # skips libraries.
        return

    waypoints = {
        _resolve(library, pack, stop.location, "locations")
        for route in pack.routes.values()
        for stop in route.waypoints
    }
    for local_id, location in pack.locations.items():
        if location.exits or qualify(pack.id, local_id) in waypoints:
            continue
        if _leads_away(library, pack, location):
            continue
        yield Problem(
            severity=Severity.NOTE,
            message=(
                "has no exits, is on no route, and nothing here moves the "
                "player on — a playthrough that arrives cannot leave"
            ),
            pack=pack.id,
            collection="locations",
            object_id=local_id,
        )


def _leads_away(library: Library, pack: LoadedPack, location: Location) -> bool:
    """Whether any scene reachable from a location gets the player out of it.

    Deliberately generous: it follows every scene reference out of every scene
    it reaches, which over-approximates reachability. Over-approximating means
    fewer false notes, and a false note is the thing this check exists to stop
    producing.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack the location belongs to.
    location : Location
        The place in question.

    Returns
    -------
    bool
        Whether a `move`, `restart`, or `endGame` is reachable from here.
    """
    seeds = [*location.scenes]
    if location.on_arrive is not None:
        seeds.append(location.on_arrive)
    for reference in location.entities:
        qualified = _resolve(library, pack, reference, "entities")
        if qualified is None:
            continue
        found = library.find(qualified, "entities", within=pack.id)
        if isinstance(found, Entity):
            seeds.extend(found.scenes)

    seen: set[str] = set()
    frontier = [
        resolved
        for reference in seeds
        if (resolved := _resolve(library, pack, reference, "scenes")) is not None
    ]
    while frontier:
        scene_id = frontier.pop()
        if scene_id in seen:
            continue
        seen.add(scene_id)
        pack_id, local_id = scene_id.split(":", 1)
        scene = library.pack(pack_id).scenes.get(local_id)
        if scene is None:  # pragma: no cover — the reference resolved
            continue
        if _gets_out(scene):
            return True
        frontier.extend(
            resolved
            for found in references(scene)
            if found.collection == "scenes"
            and (resolved := _resolve(library, pack, found.reference, "scenes"))
            is not None
        )
    return False


#: Effect tags that take the player out of wherever they are standing.
WAYS_OUT = frozenset({"move", "restart", "endGame"})


def _gets_out(scene: Scene) -> bool:
    """Whether a scene contains an effect that leaves the location.

    Parameters
    ----------
    scene : Scene
        The scene to search.

    Returns
    -------
    bool
        Whether anything in it moves the player, restarts, or ends the game.
    """
    effects = [*scene.effects]
    for choice in scene.choices:
        effects.extend(choice.effects)
    return any(effect.tag in WAYS_OUT for effect in effects)


def _check_combat(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """A fighter must be able to fight, and a pattern must be playable.

    Three mistakes are worth catching before a fight starts rather than in the
    middle of one: a pattern naming a move its profile does not know, an attack
    no defense in the pack can beat, and a fighter with nothing to answer with.
    All three produce a fight rather than a crash, which is exactly why they
    would otherwise go unnoticed until a playtester lost one.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Errors for unplayable patterns, warnings for unanswerable attacks.
    """
    for local_id, profile in pack.combat_profiles.items():
        known = {
            resolved
            for reference in profile.moves
            if (resolved := _resolve(library, pack, reference, "moves")) is not None
        }
        for index, pattern in enumerate(profile.patterns):
            for step, reference in enumerate(pattern.sequence):
                resolved = _resolve(library, pack, reference, "moves")
                if resolved is None or resolved in known:
                    continue
                yield Problem(
                    severity=Severity.ERROR,
                    message=(
                        f"plays `{reference}`, which is not in this profile's "
                        "`moves`, so the fighter does not know it"
                    ),
                    pack=pack.id,
                    collection="combatProfiles",
                    object_id=local_id,
                    field=f"patterns[{index}].sequence[{step}]",
                )

        if known and not any(
            _move(library, resolved).kind == "defense" for resolved in sorted(known)
        ):
            yield Problem(
                severity=Severity.NOTE,
                message=(
                    "knows no defense moves, so a fighter using it can only "
                    "take the hit. Deliberate for a thing that never blocks."
                ),
                pack=pack.id,
                collection="combatProfiles",
                object_id=local_id,
                field="moves",
            )

    answers = _defense_types(library, pack)
    for local_id, move in pack.moves.items():
        if move.kind == "defense" and move.type in RESERVED_RESPONSES:
            yield Problem(
                severity=Severity.ERROR,
                message=(
                    f"`type: {move.type}` is a response the engine already "
                    "supplies — `combat.respond` dispatches on it before a "
                    "fighter's own moves are ever consulted, so this defense "
                    "could never be reached"
                ),
                pack=pack.id,
                collection="moves",
                object_id=local_id,
                field="type",
            )
        if move.kind != "attack":
            continue
        if not move.counters:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    "has no `counters`, so no read is ever the right one and "
                    "the move is pure damage"
                ),
                pack=pack.id,
                collection="moves",
                object_id=local_id,
                field="counters",
            )
            continue
        unanswered = [name for name in move.counters if name not in answers]
        if unanswered:
            yield Problem(
                severity=Severity.WARNING,
                message=(
                    f"is beaten by {', '.join(f'`{name}`' for name in unanswered)}, "
                    "which no defense move here or in this pack's dependencies "
                    "has as its `type`"
                ),
                pack=pack.id,
                collection="moves",
                object_id=local_id,
                field="counters",
            )


def _defense_types(library: Library, pack: LoadedPack) -> set[str]:
    """Every defense type a pack can see, its dependencies included.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack : LoadedPack
        The pack whose view to take.

    Returns
    -------
    set of str
        The `type` of every defense move in scope.
    """
    visible = [pack, *(library.pack(r.id) for r in pack.manifest.requires)]
    return {
        move.type
        for source in visible
        for move in source.moves.values()
        if move.kind == "defense"
    }


def _resolve(
    library: Library, pack: LoadedPack, reference: str, collection: str
) -> str | None:
    """Qualify a reference, or None when it names nothing.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack : LoadedPack
        The pack the reference was written in.
    reference : str
        As the author wrote it.
    collection : str
        Where to look.

    Returns
    -------
    str or None
        The qualified id, or None. A dangling reference is already reported by
        the reference check, so it is skipped rather than reported twice.
    """
    try:
        return library.resolve(reference, collection, within=pack.id)
    except ContentError:
        return None


def _move(library: Library, qualified: str) -> Move:
    """Look up a move by qualified id.

    Parameters
    ----------
    library : Library
        The loaded packs.
    qualified : str
        The qualified id.

    Returns
    -------
    Move
        The move.
    """
    pack_id, local_id = qualified.split(":", 1)
    found = library.pack(pack_id).moves[local_id]
    return found


#: Where a fight typically opens: the unarmed `sweetMax` in
#: `mace.engine.combat.roster.UNARMED_RANGE` (content may not import the engine).
_OPENING_DISTANCE = 3.0


def _check_notes(library: Library, pack: LoadedPack) -> Iterator[Problem]:
    """Observations that are usually worth a look and sometimes deliberate.

    Parameters
    ----------
    library : Library
        The loaded packs, for resolution.
    pack : LoadedPack
        The pack to check.

    Yields
    ------
    Problem
        Notes and low-severity warnings.
    """
    for local_id, route in pack.routes.items():
        if route.danger_level and route.encounters is None:
            yield Problem(
                severity=Severity.NOTE,
                message=(
                    f"has `dangerLevel: {route.danger_level}` but no encounter "
                    "table, so nothing will ever happen on it"
                ),
                pack=pack.id,
                collection="routes",
                object_id=local_id,
                field="encounters",
            )

    for local_id, scene in pack.scenes.items():
        if not (scene.say or scene.effects or scene.choices or scene.goto):
            yield Problem(
                severity=Severity.WARNING,
                message="says nothing, changes nothing, and leads nowhere",
                pack=pack.id,
                collection="scenes",
                object_id=local_id,
            )

    for local_id, move in pack.moves.items():
        if (
            move.kind == "attack"
            and move.range is not None
            and move.range.sweet_max < _OPENING_DISTANCE
        ):
            yield Problem(
                severity=Severity.NOTE,
                message=(
                    f"is best at {move.range.sweet_min:g}-{move.range.sweet_max:g} ft, "
                    f"but fights usually open about {_OPENING_DISTANCE:g} ft apart "
                    "(unarmed reach), so it will rarely land at full strength "
                    "until someone closes in; `mace balance` shows how it plays"
                ),
                pack=pack.id,
                collection="moves",
                object_id=local_id,
                field="range",
            )

    yield from _check_dead_ends(library, pack)
