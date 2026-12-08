"""The loaded result: packs in dependency order, and how to look things up.

A `Library` is what the content layer hands the engine. It is immutable, it
holds no session state, and it is the only thing that knows how a bare
reference in one pack finds its way to a definition in another.
"""

from __future__ import annotations

import weakref
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from mace.content.errors import ContentError
from mace.content.ids import qualify, split
from mace.model import (
    Background,
    Calendar,
    CelestialEvent,
    Climate,
    CombatProfile,
    CraftFallback,
    EncounterTable,
    Entity,
    Game,
    Good,
    Location,
    MapFeature,
    Market,
    Move,
    Pack,
    PressureEvent,
    Quest,
    Recipe,
    Region,
    Route,
    Scene,
    Terrain,
    Verb,
    WeatherCondition,
    WeatherFront,
)
from mace.model.base import ContentModel

__all__ = ["COLLECTION_MODELS", "SINGULAR", "LoadedPack", "Library"]

#: The collection each modelled content type lives in. The loader and the
#: resolver both key off this, so adding a content type is one entry here plus
#: a field on `LoadedPack`.
COLLECTION_MODELS: dict[str, type[ContentModel]] = {
    "backgrounds": Background,
    "calendars": Calendar,
    "celestialEvents": CelestialEvent,
    "climates": Climate,
    "combatProfiles": CombatProfile,
    "craftFallbacks": CraftFallback,
    "encounterTables": EncounterTable,
    "entities": Entity,
    "goods": Good,
    "locations": Location,
    "mapFeatures": MapFeature,
    "markets": Market,
    "moves": Move,
    "pressureEvents": PressureEvent,
    "regions": Region,
    "routes": Route,
    "terrains": Terrain,
    "weatherConditions": WeatherCondition,
    "weatherFronts": WeatherFront,
    "scenes": Scene,
    "quests": Quest,
    "recipes": Recipe,
    "verbs": Verb,
}


#: What one member of each collection is called, for error messages. English
#: plurals are not a rule you can apply, and `entitie` in an error message
#: undermines everything else the message is trying to do.
SINGULAR: dict[str, str] = {
    "backgrounds": "background",
    "calendars": "calendar",
    "celestialEvents": "celestial event",
    "climates": "climate",
    "combatProfiles": "combat profile",
    "craftFallbacks": "craft fallback",
    "encounterTables": "encounter table",
    "entities": "entity",
    "goods": "good",
    "locations": "location",
    "mapFeatures": "map feature",
    "markets": "market",
    "moves": "move",
    "pressureEvents": "pressure event",
    "regions": "region",
    "routes": "route",
    "terrains": "terrain",
    "weatherConditions": "weather condition",
    "weatherFronts": "weather front",
    "scenes": "scene",
    "quests": "quest",
    "recipes": "recipe",
    "verbs": "verb",
}


#: Collections whose Python field name differs from their content key, so
#: `weatherConditions:` in YAML stays camelCase and the attribute stays
#: snake_case like every other attribute in the codebase.
_FIELDS: dict[str, str] = {
    "celestialEvents": "celestial_events",
    "combatProfiles": "combat_profiles",
    "craftFallbacks": "craft_fallbacks",
    "encounterTables": "encounter_tables",
    "mapFeatures": "map_features",
    "pressureEvents": "pressure_events",
    "weatherConditions": "weather_conditions",
    "weatherFronts": "weather_fronts",
}


@dataclass(frozen=True, slots=True)
class LoadedPack:
    """One pack, loaded and validated.

    Attributes
    ----------
    manifest : Pack
        The pack's `pack.yml`.
    root : Path
        The directory it was read from.
    backgrounds, calendars, celestialEvents, climates, combatProfiles,
    craftFallbacks,
    encounterTables,
    entities, goods, locations, mapFeatures, markets, moves, pressureEvents, regions,
    routes, scenes, quests, recipes, terrains, verbs, weatherConditions,
    weatherFronts : mapping
        Local id to definition, for each modelled collection.
    game : Game or None
        The game manifest, for `kind: game` packs.
    unmodelled : mapping
        Collections the docs describe but no model covers yet, kept as raw data
        so a later phase can model them without the loader changing.
    """

    manifest: Pack
    root: Path
    backgrounds: Mapping[str, Background]
    calendars: Mapping[str, Calendar]
    celestial_events: Mapping[str, CelestialEvent]
    climates: Mapping[str, Climate]
    combat_profiles: Mapping[str, CombatProfile]
    craft_fallbacks: Mapping[str, CraftFallback]
    encounter_tables: Mapping[str, EncounterTable]
    entities: Mapping[str, Entity]
    goods: Mapping[str, Good]
    locations: Mapping[str, Location]
    map_features: Mapping[str, MapFeature]
    markets: Mapping[str, Market]
    moves: Mapping[str, Move]
    pressure_events: Mapping[str, PressureEvent]
    regions: Mapping[str, Region]
    routes: Mapping[str, Route]
    scenes: Mapping[str, Scene]
    terrains: Mapping[str, Terrain]
    quests: Mapping[str, Quest]
    recipes: Mapping[str, Recipe]
    verbs: Mapping[str, Verb]
    weather_conditions: Mapping[str, WeatherCondition]
    weather_fronts: Mapping[str, WeatherFront]
    game: Game | None
    unmodelled: Mapping[str, tuple[Any, ...]]

    @property
    def id(self) -> str:
        """The pack's id.

        Returns
        -------
        str
            The manifest id.
        """
        return self.manifest.id

    def collection(self, name: str) -> Mapping[str, ContentModel]:
        """Look up one collection by name.

        Parameters
        ----------
        name : str
            A key of `COLLECTION_MODELS`.

        Returns
        -------
        mapping
            Local id to definition.

        Raises
        ------
        KeyError
            If the name is not a modelled collection.
        """
        if name not in COLLECTION_MODELS:
            raise KeyError(f"no such collection: {name}")
        collected: Mapping[str, ContentModel] = getattr(self, _FIELDS.get(name, name))
        return collected


#: Per library (by identity, dropped when the library is), the shadowing of
#: each game in it. A cache of something static, never of state.
_SHADOWING: dict[int, dict[str, Mapping[str, str]]] = {}


@dataclass(frozen=True, slots=True, weakref_slot=True)
class Library:
    """Every loaded pack, in dependency order.

    A pack always appears after everything it requires, so anything resolving a
    reference forward through this list is looking at definitions that already
    exist.

    Attributes
    ----------
    packs : tuple of LoadedPack
        The loaded packs, dependencies first.
    """

    packs: tuple[LoadedPack, ...]

    @property
    def by_id(self) -> Mapping[str, LoadedPack]:
        """The packs, keyed by id.

        Returns
        -------
        mapping
            Pack id to loaded pack.
        """
        return {pack.id: pack for pack in self.packs}

    @property
    def games(self) -> tuple[LoadedPack, ...]:
        """The playable packs.

        Returns
        -------
        tuple of LoadedPack
            Packs with `kind: game`, in dependency order.
        """
        return tuple(pack for pack in self.packs if pack.manifest.is_game)

    def verb_shadowing(self, pack_id: str) -> Mapping[str, str]:
        """Which verbs a game sees are hidden behind a nearer one.

        A verb in a pack shadows a verb with the same local id in anything
        that pack requires, transitively: a game's own `strike` stands in for
        `mace.core:strike`, as a bare `strike` already resolves to it. Where
        two unrelated packs (a diamond) both shadow the same verb, the one
        later in dependency order wins; where they merely both define the same
        id, neither shadows the other and both are listed. Content is static,
        so the answer is worked out once per library and game.

        Parameters
        ----------
        pack_id : str
            The game being played.

        Returns
        -------
        mapping
            Each hidden qualified verb id to the verb that hides it, the
            nearest when there is a chain.
        """
        key = id(self)
        if key not in _SHADOWING:
            _SHADOWING[key] = {}
            weakref.finalize(self, _SHADOWING.pop, key, None)
        found = _SHADOWING[key]
        if pack_id not in found:
            found[pack_id] = MappingProxyType(self._shadowing(pack_id))
        return found[pack_id]

    def _shadowing(self, pack_id: str) -> dict[str, str]:
        """Work out `verb_shadowing` for one game.

        Parameters
        ----------
        pack_id : str
            The game being played.

        Returns
        -------
        dict
            Hidden verb id to the verb that hides it.
        """
        packs = self.reachable(pack_id).packs
        by_id = {pack.id: pack for pack in packs}

        def requires(start: str) -> set[str]:
            found: set[str] = set()
            pending = [one.id for one in by_id[start].manifest.requires]
            while pending:
                current = pending.pop()
                if current in by_id and current not in found:
                    found.add(current)
                    pending.extend(one.id for one in by_id[current].manifest.requires)
            return found

        hidden: dict[str, str] = {}
        for pack in packs:
            below = requires(pack.id)
            for local_id in pack.verbs:
                for other in sorted(below):
                    if local_id in by_id[other].verbs:
                        hidden[f"{other}:{local_id}"] = f"{pack.id}:{local_id}"
        for old, new in list(hidden.items()):
            while new in hidden:
                new = hidden[new]
            hidden[old] = new
        return hidden

    def reachable(self, pack_id: str) -> Library:
        """Narrow this library to one game and what it depends on.

        A process may hold every pack under `packs/` at once — the dev server
        does, so an author can switch games without a restart — but a
        playthrough must never see past its own dependency graph. Anything
        that walks `library.packs` to build a session's starting state (which
        locations start revealed, which entities populate them, which
        climates the world simulates) would otherwise pull in a sibling
        game's content too, however unrelated, just because it happened to be
        loaded into the same process.

        Parameters
        ----------
        pack_id : str
            The game pack a session is about to play.

        Returns
        -------
        Library
            `pack_id` and everything it requires, transitively, in the same
            dependency order this library already holds them in.

        Raises
        ------
        ContentError
            If no such pack is loaded.
        """
        self.pack(pack_id)
        by_id = self.by_id
        needed: set[str] = set()
        frontier = [pack_id]
        while frontier:
            current = frontier.pop()
            if current in needed:
                continue
            needed.add(current)
            frontier.extend(
                requirement.id for requirement in by_id[current].manifest.requires
            )
        return Library(tuple(pack for pack in self.packs if pack.id in needed))

    def pack(self, pack_id: str) -> LoadedPack:
        """Look up one pack.

        Parameters
        ----------
        pack_id : str
            The pack's id.

        Returns
        -------
        LoadedPack
            The loaded pack.

        Raises
        ------
        ContentError
            If no such pack is loaded.
        """
        try:
            return self.by_id[pack_id]
        except KeyError:
            known = ", ".join(sorted(self.by_id)) or "none"
            raise ContentError(
                f"no pack `{pack_id}` is loaded; loaded packs: {known}"
            ) from None

    def resolve(self, reference: str, collection: str, *, within: str) -> str:
        """Turn a reference written inside a pack into a fully qualified id.

        A qualified reference is checked and returned. A bare one is looked for
        in the referring pack, then in each of its direct dependencies in the
        order `requires` lists them — and if more than one dependency offers it,
        that is an error rather than a silent choice.

        Parameters
        ----------
        reference : str
            The reference as the author wrote it.
        collection : str
            Which collection to look in — `entities`, `scenes`, and so on.
        within : str
            The id of the pack the reference was written in.

        Returns
        -------
        str
            The fully qualified id.

        Raises
        ------
        ContentError
            If the reference names nothing, or names more than one thing.
        """
        home = self.pack(within)
        pack_id, local_id = split(reference)

        if pack_id is not None:
            if local_id in self.pack(pack_id).collection(collection):
                return reference
            raise ContentError(
                f"`{reference}` is not a {SINGULAR[collection]} in pack `{pack_id}`",
                pack=within,
                collection=collection,
            )

        if local_id in home.collection(collection):
            return qualify(within, local_id)

        matches = [
            requirement.id
            for requirement in home.manifest.requires
            if local_id in self.pack(requirement.id).collection(collection)
        ]
        if len(matches) == 1:
            return qualify(matches[0], local_id)
        if not matches:
            raise ContentError(
                f"nothing named `{local_id}` in {collection}, here or in "
                f"{self._dependency_summary(home)}",
                pack=within,
                collection=collection,
            )
        offered = ", ".join(f"`{qualify(match, local_id)}`" for match in matches)
        raise ContentError(
            f"`{local_id}` is ambiguous — {offered} both match. Write the "
            "qualified id.",
            pack=within,
            collection=collection,
        )

    def find(self, reference: str, collection: str, *, within: str) -> ContentModel:
        """Resolve a reference and return what it names.

        Parameters
        ----------
        reference : str
            The reference as the author wrote it.
        collection : str
            Which collection to look in.
        within : str
            The id of the pack the reference was written in.

        Returns
        -------
        ContentModel
            The definition referred to.

        Raises
        ------
        ContentError
            If the reference cannot be resolved.
        """
        qualified = self.resolve(reference, collection, within=within)
        pack_id, local_id = split(qualified)
        assert pack_id is not None
        return self.pack(pack_id).collection(collection)[local_id]

    @staticmethod
    def _dependency_summary(pack: LoadedPack) -> str:
        """Name a pack's dependencies for an error message.

        Parameters
        ----------
        pack : LoadedPack
            The pack whose dependencies to name.

        Returns
        -------
        str
            A readable list, or a note that it has none.
        """
        names = [requirement.id for requirement in pack.manifest.requires]
        if not names:
            return "no dependencies (this pack `requires` nothing)"
        return ", ".join(f"`{name}`" for name in names)
