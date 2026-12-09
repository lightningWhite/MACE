"""The character screen, and the character's standing against the weather.

A playtester died of cold and could not tell why or what would have stopped it.
The sheet projection now says how exposed the player is, which hazards are
biting, which way it is going, and what keeps each one off. This file only
phrases it: names come from the data, the engine decides the exposure band, and
the one thing done to a number is turning a share into a percentage.

See docs/15-crafting.md § Decisions made building step 4d.
"""

from __future__ import annotations

from mace.session.view import Sheet

__all__ = [
    "BAND_WORDS",
    "STATUS_WORDS",
    "against_the_weather",
    "character_screen",
    "exposure_phrase",
]

#: What each exposure band is called, hazard-neutral. The engine decides the
#: band (`environment.exposure_band`); the web client has the same table.
BAND_WORDS = (
    "",
    "feeling it",
    "badly exposed",
    "being hurt by it",
    "in a bad way",
)

#: The short word for how the player stands (`exposureStatus`), for the status
#: line and to lead the character screen. `none` has no word.
STATUS_WORDS = {
    "sheltered": "sheltered",
    "recovering": "recovering",
    "exposed": "exposed",
    "hurting": "HURTING",
}

#: What the trend adds to the phrase. Steady says nothing.
_TREND = {"rising": ", and getting worse", "easing": ", and recovering"}


def exposure_phrase(sheet: Sheet) -> str:
    """Say how exposed the player is, and which way it is going.

    Parameters
    ----------
    sheet : Sheet
        The projection, with its exposure fields.

    Returns
    -------
    str
        For example `feeling it, and getting worse`, or at band 0
        `not feeling it yet, but it's getting worse` when it is rising.
    """
    band = sheet.exposure_band or 0
    trend = sheet.exposure_trend
    if band == 0:
        if trend == "rising":
            return "not feeling it yet, but it's getting worse"
        return "not feeling it"
    return BAND_WORDS[band] + _TREND.get(trend or "", "")


def _percent(share: float) -> str:
    """Format a share as a whole percentage.

    Parameters
    ----------
    share : float
        0 to 1.

    Returns
    -------
    str
        For example `80%`.
    """
    return f"{round(share * 100)}%"


def against_the_weather(sheet: Sheet) -> list[str]:
    """The "Against the weather" block of the character screen.

    Parameters
    ----------
    sheet : Sheet
        The projection. Its exposure fields are None or empty where the game
        has no exposure system.

    Returns
    -------
    list of str
        Lines to print, without trailing newlines; empty when there is nothing
        to say (no exposure system, or fine weather and no exposure).
    """
    if sheet.protection is None:
        return []
    standing = sheet.exposure_status not in (None, "none")
    if not (sheet.exposure_band or sheet.hazards or sheet.sheltered_by or standing):
        return []

    lines = ["  Against the weather"]
    word = STATUS_WORDS.get(sheet.exposure_status or "")
    if word is not None:
        lines.append(f"    Standing: {word}")
    head = f"    Exposure: {exposure_phrase(sheet)}"
    if sheet.hazards:
        clauses = [
            f"{one.say} {'bites ' if one.biting else ''}"
            f"(kept off {_percent(one.kept_off)})"
            for one in sheet.hazards
        ]
        head += " — " + ", ".join(clauses)
    lines.append(head)

    says = sheet.hazard_say or {}
    if sheet.sheltered_by:
        parts = []
        for one in sheet.sheltered_by:
            shares = ", ".join(
                f"{says.get(tag, tag)} {_percent(share)}"
                for tag, share in one.protects.items()
            )
            parts.append(f"{one.name} ({shares})")
        lines.append("    Keeping it off: " + " · ".join(parts))
    elif any(one.biting for one in sheet.hazards):
        lines.append("    Nothing here keeps it off.")
    return lines


def character_screen(sheet: Sheet) -> list[str]:
    """The whole character screen: pools, then the weather.

    Parameters
    ----------
    sheet : Sheet
        The projection.

    Returns
    -------
    list of str
        Lines to print, without trailing newlines.
    """
    lines = ["", f"  {sheet.name}"]
    for gauge in sheet.stats:
        if gauge.role == "ability":
            continue
        cap = "" if gauge.maximum is None else f"/{round(gauge.maximum)}"
        shown = max(1, round(gauge.value)) if gauge.value > 0 else 0
        lines.append(f"    {gauge.stat}: {shown}{cap}")
    lines.extend(against_the_weather(sheet) or ["  Nothing is weighing on you."])
    return lines
