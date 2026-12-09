"""What keeps the weather off the player, and what the weather is doing to them.

Exposure used to count three hard-coded weather tags. It now counts the hazards
the game lists (`game.rules.exposure.hazards`), each weighed against whatever
protects the player from it: worn gear (`worn.protects`), fixtures standing
where the player is (`shelter`), and the place itself (`shelter`, or
`indoors: true` for full shelter from everything). A campfire keeping off the
cold is nothing special: it is a fixture whose `shelter` says `cold: 0.8`.

This module is the arithmetic and nothing else. It does not change state, print,
or read the clock, so it is cheap to test and a later step can show the player
"what protects you" from the same breakdown the rule uses.

See docs/15-crafting.md § Protection and ADR-0020.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from mace.content import ContentError
from mace.content.ids import split
from mace.engine.conditions import all_hold
from mace.engine.context import RuleContext
from mace.engine.world import Observation
from mace.model.entity import Entity

__all__ = [
    "Protected",
    "ProtectionSource",
    "HazardReading",
    "combine",
    "hazards_present",
    "protection",
    "severity_factor",
]

#: The order sources of the same hazard are combined in, so a float product is
#: the same on every run and every engine.
_KIND_ORDER = {"indoors": 0, "location": 1, "fixture": 2, "worn": 3}


@dataclass(frozen=True, slots=True)
class ProtectionSource:
    """One thing that is keeping some hazards off the player.

    Attributes
    ----------
    kind : {'worn', 'fixture', 'location', 'indoors'}
        What sort of thing it is.
    name : str
        What to call it: the item's, fixture's or place's name.
    id : str
        The item's qualified content id, the fixture's instance id, or the
        location's qualified id.
    shares : dict of str to float
        Hazard tag to the share it keeps off, 0 to 1. For `indoors` this is 1
        for every hazard the game lists.
    """

    kind: str
    name: str
    id: str
    shares: Mapping[str, float]


@dataclass(frozen=True, slots=True)
class Protected:
    """The player's protection right now.

    Attributes
    ----------
    shares : dict of str to float
        Combined share per hazard tag, `1 − Π(1 − p)` over the sources, never
        over 1. Tags nothing protects against are absent.
    sources : tuple of ProtectionSource
        Every contributing source, in the order they were combined.
    """

    shares: Mapping[str, float] = field(default_factory=dict)
    sources: tuple[ProtectionSource, ...] = ()

    def of(self, tag: str) -> float:
        """The combined share kept off for one hazard.

        Parameters
        ----------
        tag : str
            The hazard tag.

        Returns
        -------
        float
            0 to 1; 0 when nothing protects against it.
        """
        return self.shares.get(tag, 0.0)


@dataclass(frozen=True, slots=True)
class HazardReading:
    """One hazard that is present this tick.

    Attributes
    ----------
    tag : str
        The weather tag.
    say : str or None
        The hazard's authored reason, if any.
    weight : float
        How hard it bites compared with the others.
    protection : float
        The combined share kept off it, 0 to 1.
    contribution : float
        `weight × (1 − protection)`.
    """

    tag: str
    say: str | None
    weight: float
    protection: float
    contribution: float


def combine(shares: list[float]) -> float:
    """Combine protection shares so they never go over 1.

    Parameters
    ----------
    shares : list of float
        Each source's share, in the order to combine them.

    Returns
    -------
    float
        `1 − Π(1 − p)`.
    """
    left = 1.0
    for share in shares:
        left *= 1.0 - share
    return 1.0 - left


def severity_factor(count: float) -> float:
    """How much worse several hazards at once are than one.

    Parameters
    ----------
    count : float
        The sum of `weight × (1 − protection)` over the hazards present.

    Returns
    -------
    float
        `count` up to 1, then half a point per extra: `1 + 0.5 × (count − 1)`.
        Continuous at 1, and for whole counts of unprotected weight-1 hazards it
        is the rule exposure always had.
    """
    if count <= 1.0:
        return count
    return 1.0 + 0.5 * (count - 1.0)


def protection(context: RuleContext) -> Protected:
    """Work out what is keeping the weather off the player.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Protected
        The combined shares and the sources behind them.
    """
    state = context.state
    player = state.protagonist
    sources: list[ProtectionSource] = []

    place = context.here()
    if place is not None:
        if place.indoors:
            every = {tag: 1.0 for tag in context.game.rules.exposure.hazards}
            sources.append(
                ProtectionSource("indoors", place.name, state.location or "", every)
            )
        if place.shelter:
            sources.append(
                ProtectionSource(
                    "location",
                    place.name,
                    state.location or "",
                    dict(sorted(place.shelter.items())),
                )
            )

    for entity in state.here():
        definition = context.definition(entity)
        if definition.kind == "fixture" and definition.shelter:
            sources.append(
                ProtectionSource(
                    "fixture",
                    context.name_of(entity),
                    entity.instance_id,
                    dict(sorted(definition.shelter.items())),
                )
            )

    for _slot, item_id in sorted(player.equipment.items()):
        worn = _look_up(context, item_id)
        if worn is None or worn.item is None or worn.item.worn is None:
            continue
        if worn.item.worn.protects:
            sources.append(
                ProtectionSource(
                    "worn",
                    worn.name,
                    item_id,
                    dict(sorted(worn.item.worn.protects.items())),
                )
            )

    ordered = tuple(sorted(sources, key=lambda one: (_KIND_ORDER[one.kind], one.id)))
    tags = sorted({tag for one in ordered for tag in one.shares})
    shares = {
        tag: combine([one.shares[tag] for one in ordered if tag in one.shares])
        for tag in tags
    }
    return Protected(shares=shares, sources=ordered)


def hazards_present(
    context: RuleContext,
    observed: Observation,
    protected: Protected | None = None,
) -> list[HazardReading]:
    """List the hazards the weather is bringing right now.

    A hazard is present when its tag is among the observed tags (the weather's
    own plus any active world event's) and every one of its `when` conditions
    holds.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    observed : Observation
        The weather where the player is.
    protected : Protected or None
        The player's protection, if already worked out.

    Returns
    -------
    list of HazardReading
        In the order the game lists its hazards. Empty indoors, since a roof
        suppresses the observed tags.
    """
    tags = set(observed.tags)
    if not tags:
        return []
    if protected is None:
        protected = protection(context)
    found: list[HazardReading] = []
    for tag, hazard in context.game.rules.exposure.hazards.items():
        if tag not in tags or not all_hold(hazard.when, context):
            continue
        share = protected.of(tag)
        found.append(
            HazardReading(
                tag=tag,
                say=hazard.say,
                weight=hazard.weight,
                protection=share,
                contribution=hazard.weight * (1.0 - share),
            )
        )
    return found


def _look_up(context: RuleContext, qualified: str) -> Entity | None:
    """Find an entity definition by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The qualified id.

    Returns
    -------
    Entity or None
        The definition, or None when the content is no longer there.
    """
    pack_id, local_id = split(qualified)
    if pack_id is None:  # pragma: no cover — state ids are always qualified
        return None
    try:
        return context.library.pack(pack_id).entities.get(local_id)
    except ContentError:  # pragma: no cover — the pack was loaded to get here
        return None
