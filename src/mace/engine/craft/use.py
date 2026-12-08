"""Which things at the Workbench go with which, as opaque groups.

Under `guided` and `open` help the Workbench lights up what goes with what the
player has picked, so a pocketful of things is not a pocketful of equally
likely suspects. The grouping is decided here, from the content, and sent as
data. It is opaque by design: a thing carries the indices of the groups it
could be used in (`asUsing`) and worked on in (`asTarget`), and a front-end only
intersects them (`mace.session.highlight` is the reference). It never learns a
recipe's id or name. It does reveal which things the player holds share some
recipe, which is the whole point of the highlight and is why `strict` help
sends nothing (docs/15-crafting.md § Which things go together).

A group is a recipe that is not `secret`, known ones included, numbered by its
position among those in content order; then each craft fallback that makes
something, numbered on from there. A fallback that only says something is not a
group: it is a reaction to a mistake, not a thing to steer the player toward.

Nothing here changes the playthrough.
"""

from __future__ import annotations

from collections.abc import Sequence

from mace.engine.context import RuleContext
from mace.engine.craft.miss import fallback_matches
from mace.engine.craft.scope import (
    fallbacks_in_scope,
    parts_of,
    provides,
    recipes_in_scope,
)

__all__ = ["groups"]


def groups(
    context: RuleContext, kinds: Sequence[str]
) -> dict[str, tuple[tuple[int, ...], tuple[int, ...]]]:
    """The groups each thing could be used in, and worked on in, as opaque indices.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    kinds : sequence of str
        The qualified ids of the things to look at.

    Returns
    -------
    dict
        Each kind to `(as_using, as_target)`: the ascending indices of the groups
        in which it could fill a part used, and a part worked on. The indices
        are the same on every replay and say nothing about which recipe.
    """
    using: dict[str, list[int]] = {kind: [] for kind in kinds}
    targets: dict[str, list[int]] = {kind: [] for kind in kinds}
    at = 0
    for scoped in recipes_in_scope(context):
        if scoped.recipe.secret:
            continue
        parts = parts_of(context, scoped)
        for kind in kinds:
            for part in parts:
                if provides(context, part, kind):
                    found = using if part.role == "using" else targets
                    if not found[kind] or found[kind][-1] != at:
                        found[kind].append(at)
        at += 1
    for scoped_fallback in fallbacks_in_scope(context):
        if not scoped_fallback.fallback.output:
            continue
        for kind in kinds:
            if fallback_matches(context, scoped_fallback, "using", kind):
                using[kind].append(at)
            if fallback_matches(context, scoped_fallback, "target", kind):
                targets[kind].append(at)
        at += 1
    return {kind: (tuple(using[kind]), tuple(targets[kind])) for kind in kinds}
