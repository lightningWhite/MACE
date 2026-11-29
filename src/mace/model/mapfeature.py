"""Map features — the river, the coast and the forest the prose talks about.

Content has places, routes and regions, and none of them can say "there is a
river here". A map feature is a line or an area drawn on the same coordinate
plane as `mapPosition`, so a map can show what the descriptions already
mention.

**Purely presentational.** A feature changes no rule: travel times, weather,
encounters and fog of war are all unaffected by what is drawn. A river does not
make a crossing slower; a route's `ticks` and `terrain` still do that. Keeping
it that way is what lets an author draw freely without a map editor becoming a
second place rules hide.

See docs/decisions/0015-map-features.md.
"""

from __future__ import annotations

from typing import Literal

from pydantic import model_validator

from mace.model.base import ContentModel, Id
from mace.model.location import MapPosition

__all__ = [
    "AREA_KINDS",
    "COORDINATE_LIMIT",
    "LINE_KINDS",
    "MapFeature",
]

#: Kinds that are drawn as a line unless the author says otherwise. Free
#: strings beyond these are fine — a sci-fi pack's `asteroid-field` is as
#: legitimate as `forest` — and are drawn as areas with a neutral style.
LINE_KINDS: frozenset[str] = frozenset(
    {"river", "stream", "coast", "wall", "cliff", "ridge", "border"}
)

#: Kinds the renderers know how to tint. Informational: anything not here and
#: not in `LINE_KINDS` is still valid and gets the generic area style.
AREA_KINDS: frozenset[str] = frozenset(
    {"forest", "lake", "sea", "marsh", "hills", "mountains", "desert", "field"}
)

#: How far from the origin a point may sit. Generous against the few hundred
#: units a map normally spans, tight enough to catch a typo of an extra zero.
COORDINATE_LIMIT = 10000.0


class MapFeature(ContentModel):
    """A line or an area on the world map.

    Attributes
    ----------
    id : str
        Identity.
    name : str or None
        What the map labels it, `The Wend`. Optional: an unnamed forest is
        shaded and left unlabelled.
    kind : str
        What it is, as a kebab-case word. `river`, `coast`, `forest`, `lake`
        and the others in `LINE_KINDS` and `AREA_KINDS` are drawn with their
        own style; any other kind is drawn plainly.
    shape : {'line', 'area'} or None
        How the points are joined. Left out, the kind decides: the kinds in
        `LINE_KINDS` are lines and everything else is an area.
    points : tuple of MapPosition
        The outline, in the same coordinates as a location's `mapPosition`.
        An area is closed back to its first point for you.
    """

    id: Id
    name: str | None = None
    kind: Id
    shape: Literal["line", "area"] | None = None
    points: tuple[MapPosition, ...]

    @property
    def drawn_as(self) -> Literal["line", "area"]:
        """How this feature is drawn once the kind has had its say.

        Returns
        -------
        {'line', 'area'}
            The author's `shape`, or the kind's default.
        """
        if self.shape is not None:
            return self.shape
        return "line" if self.kind in LINE_KINDS else "area"

    @property
    def label(self) -> str:
        """What to call this feature in prose.

        Returns
        -------
        str
            The author's `name`, or the kind when they gave none.
        """
        return self.name or self.kind

    @model_validator(mode="after")
    def _enough_points(self) -> MapFeature:
        """Check there is something to draw, and that it is on the map."""
        needed = 2 if self.drawn_as == "line" else 3
        if len(self.points) < needed:
            raise ValueError(
                f"a {self.drawn_as} needs at least {needed} points, "
                f"got {len(self.points)}"
            )
        for point in self.points:
            if abs(point.x) > COORDINATE_LIMIT or abs(point.y) > COORDINATE_LIMIT:
                raise ValueError(
                    f"a point at ({point.x:g}, {point.y:g}) is more than "
                    f"{COORDINATE_LIMIT:g} from the origin"
                )
        return self
