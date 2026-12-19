"""Words for what the engine sends as codes and counts, shared by the terminal."""

from __future__ import annotations

from collections.abc import Sequence

from mace.session.view import Underway

__all__ = ["STAND_WORDS", "counted", "listed", "on_the_road"]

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


def on_the_road(journey: Underway) -> str:
    """Say where a player is who has been stopped out on the open road.

    Parameters
    ----------
    journey : Underway
        `view.atlas.journey`, with `on_road` true.

    Returns
    -------
    str
        "On the Long Sand, a little way out of Haverford", "..., halfway to
        Qal-Serith" or "..., nearly at Qal-Serith".
    """
    name = journey.name
    if name is None:
        road = "the road"
    elif name.lower().startswith("the "):
        road = f"the {name[4:]}"
    else:
        road = name
    if journey.stage == "nearly":
        how = f"nearly at {journey.destination_name}"
    elif journey.stage == "midway":
        how = f"halfway to {journey.destination_name}"
    else:
        how = f"a little way out of {journey.origin_name}"
    return f"On {road}, {how}"
