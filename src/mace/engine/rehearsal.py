"""The setup a rehearsal opens with: a few state changes made before turn one.

A playtest started "at the third beat" begins as an ordinary session and then
has the beats before it *already done* — a flag raised, a quest moved on, a key
in the pocket. Those changes are ordinary content effects, drawn from a short
allowlist, applied to the opening state and **recorded with the session**, so a
save of a rehearsal replays to the same place (see `mace.session.saves`).

The allowlist is the point. A setup may set world state; it may not narrate,
fight, move the clock, or end the game, so applying one is quiet and total and
cannot change which random numbers the first turn draws from.

See docs/09-authoring-and-wizard.md § Playtest from a beat.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from mace.content import ContentError
from mace.model import Effect

__all__ = ["SETUP_TAGS", "parse"]

#: The effects a setup may contain: state is set, nothing happens. `setStat`
#: and `raiseMax` let a playtest from chapter nine start at chapter-nine
#: strength; `setVar` and `setName` carry the story's variables and the
#: reveal. None of them narrates, draws a random number, or moves the clock.
SETUP_TAGS = frozenset(
    {
        "setFlag",
        "giveItem",
        "equip",
        "unequip",
        "advanceQuest",
        "reveal",
        "setStat",
        "raiseMax",
        "setVar",
        "setName",
    }
)


def parse(records: Sequence[Mapping[str, Any]]) -> tuple[Effect, ...]:
    """Read recorded setup steps back into effects.

    Parameters
    ----------
    records : sequence of mapping
        Authored-form effects, `{tag: body}`, as `Effect.authored()` writes.

    Returns
    -------
    tuple of Effect
        The effects, in order.

    Raises
    ------
    ContentError
        If a step is not a valid effect, or is not one a setup may contain.
    """
    effects: list[Effect] = []
    for record in records:
        try:
            effect = Effect.model_validate(dict(record))
        except ValueError as error:
            raise ContentError(f"a setup step is not an effect: {error}") from error
        if effect.tag not in SETUP_TAGS:
            allowed = ", ".join(sorted(SETUP_TAGS))
            raise ContentError(
                f"a setup may only use {allowed}; `{effect.tag}` is not one of them"
            )
        effects.append(effect)
    return tuple(effects)
