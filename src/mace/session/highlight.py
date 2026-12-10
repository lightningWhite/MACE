"""Which things on the Workbench light up, given what has been picked so far.

The engine sends every thing on the bench with `asUsing` and `asTarget`: opaque
group indices (`mace.engine.craft.use.groups`). What lights up is set
arithmetic on those, and it is the same in every front-end. This module is the
reference: the CLI uses it, the tests pin it, and the web client's TypeScript
mirrors it line for line (docs/15-crafting.md § Which things go together).

It decides nothing about recipes and names none. It reads only the records a
front-end already has, so it works on the wire's dictionaries.

Under `strict` help the engine sends neither list, every thing's groups are
empty, and nothing ever lights.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

__all__ = ["lit_for_targets", "lit_for_using", "only_targets_left"]

Thing = Mapping[str, Any]


def _groups(thing: Thing, key: str) -> frozenset[int]:
    """A thing's groups in one role.

    Parameters
    ----------
    thing : mapping
        A bench thing's record.
    key : str
        `asUsing` or `asTarget`.

    Returns
    -------
    frozenset of int
        The indices, empty when the record has none.
    """
    return frozenset(thing.get(key) or ())


def _common(
    things: Mapping[str, Thing], picked: Iterable[str], key: str
) -> frozenset[int] | None:
    """The groups every picked thing shares.

    Parameters
    ----------
    things : mapping
        Item id to record.
    picked : iterable of str
        The item ids picked.
    key : str
        `asUsing` or `asTarget`.

    Returns
    -------
    frozenset of int or None
        The intersection of their groups; None when nothing was picked, which
        stands for every group.
    """
    common: frozenset[int] | None = None
    for item in picked:
        held = _groups(things[item], key) if item in things else frozenset()
        common = held if common is None else common & held
    return common


def lit_for_using(
    bench: Sequence[Thing],
    using: Iterable[str],
    targets: Iterable[str] = (),
) -> set[str]:
    """What lights up while the player is choosing what to *use*.

    Nothing is lit until the first pick. Let S be what the things picked to use
    all share in `asUsing`, further narrowed by what the things already picked
    to work on all share in `asTarget` (each only when something is picked in
    that role). A thing that is not picked is lit when its `asUsing` or its
    `asTarget` shares a group with S. So picking the knife lights the flint
    (another thing to use in the same recipe) and the husk (what the knife
    would be used on); picking the husk first lights the knife and the flint.

    With nothing picked to work on this is the rule of the ordered steps (the
    CLI's), unchanged. The web picks in either order, hence `targets`.

    Parameters
    ----------
    bench : sequence of mapping
        Every bench thing's record: the pack, then the things around.
    using : iterable of str
        The item ids picked to use so far.
    targets : iterable of str, optional
        The item ids already picked to work on, when the front-end lets the
        player pick them first. Default none.

    Returns
    -------
    set of str
        The item ids to light.
    """
    picked = list(dict.fromkeys(using))
    worked = list(dict.fromkeys(targets))
    things = {one["item"]: one for one in bench}
    from_using = _common(things, picked, "asUsing")
    from_on = _common(things, worked, "asTarget")
    if from_using is None and from_on is None:
        return set()
    shared = from_using if from_on is None else from_on
    if from_using is not None and from_on is not None:
        shared = from_using & from_on
    assert shared is not None
    return {
        item
        for item, one in things.items()
        if item not in picked
        and item not in worked
        and (_groups(one, "asUsing") | _groups(one, "asTarget")) & shared
    }


def lit_for_targets(
    bench: Sequence[Thing], using: Iterable[str], targets: Iterable[str]
) -> set[str]:
    """What lights up while the player is choosing what to work *on*.

    A thing that is not picked as worked on is lit when its `asTarget` shares a
    group with what the things picked to use all share in `asUsing`, and with
    what the things already picked to work on all share in `asTarget`. A
    condition with nothing picked behind it is dropped, but with nothing picked
    in either role (the first step was skipped) nothing lights at all.

    Parameters
    ----------
    bench : sequence of mapping
        Every bench thing's record.
    using : iterable of str
        The item ids picked to use.
    targets : iterable of str
        The item ids picked to work on so far.

    Returns
    -------
    set of str
        The item ids to light.
    """
    used = list(dict.fromkeys(using))
    worked = list(dict.fromkeys(targets))
    things = {one["item"]: one for one in bench}
    from_using = _common(things, used, "asUsing")
    from_on = _common(things, worked, "asTarget")
    if from_using is None and from_on is None:
        return set()
    lit = set()
    for item, one in things.items():
        if item in worked:
            continue
        groups = _groups(one, "asTarget")
        if from_using is not None:
            groups &= from_using
        if from_on is not None:
            groups &= from_on
        if groups:
            lit.add(item)
    return lit


def only_targets_left(
    bench: Sequence[Thing], using: Iterable[str], targets: Iterable[str]
) -> bool:
    """Whether the only things left to pick are things to work on.

    True when something is picked to use, nothing is picked to work on, no
    thing outside the Use picks has an `asUsing` group in S (what the Use picks
    all share in `asUsing`), and at least one thing has an `asTarget` group in
    S. The front-end then switches to picking targets by itself.

    "Outside the Use picks" applies to the partner test only, as in the
    prototype's `tap()`: a Use pick cannot be its own partner. The target test
    looks at every thing on the bench, a Use pick included; a thing picked to
    use shares an `asTarget` group with S only if one recipe uses it two ways,
    and it then really can be worked on.

    Parameters
    ----------
    bench : sequence of mapping
        Every bench thing's record.
    using : iterable of str
        The item ids picked to use.
    targets : iterable of str
        The item ids picked to work on.

    Returns
    -------
    bool
        True when the front-end should move on to choosing what to work on;
        False otherwise, including with nothing picked.
    """
    used = list(dict.fromkeys(using))
    if not used or any(True for _ in targets):
        return False
    things = {one["item"]: one for one in bench}
    shared = _common(things, used, "asUsing")
    assert shared is not None
    if any(
        item not in used and _groups(one, "asUsing") & shared
        for item, one in things.items()
    ):
        return False
    return any(_groups(one, "asTarget") & shared for one in things.values())
