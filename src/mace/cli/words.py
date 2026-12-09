"""Words for what the engine sends as codes and counts, shared by the terminal."""

from __future__ import annotations

from collections.abc import Sequence

__all__ = ["STAND_WORDS", "counted", "listed"]

#: What a fixture's `stand` code says, for the player standing to it.
STAND_WORDS = {"under": "you're under it", "beside": "you're beside it"}


def listed(names: Sequence[str]) -> str:
    """Join names the way a sentence does: "A, B and C".

    Parameters
    ----------
    names : sequence of str
        What to join.

    Returns
    -------
    str
        The joined text.
    """
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def counted(name: str, count: int) -> str:
    """A name with how many of it there are, when there are several.

    Parameters
    ----------
    name : str
        What to call it.
    count : int
        How many.

    Returns
    -------
    str
        `Campfire`, or `Campfire ×2`.
    """
    return name if count < 2 else f"{name} ×{count}"
