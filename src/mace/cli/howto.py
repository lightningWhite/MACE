"""How to fight, in words, for the terminal.

Presentation, not rules: a player-facing summary of ``docs/07-combat.md``. The
web client keeps its own copy of the same text in ``web/src/howToPlay.ts``.
The counter matrix is a pack's content, so nothing here names a move type as
though it were universal.
"""

from __future__ import annotations

import textwrap

__all__ = ["HOW_TO_PLAY", "how_to_play"]

HOW_TO_PLAY: list[tuple[str, str]] = [
    (
        "Read the tell",
        "Every foe shows its move before it lands. Read it, then pick the "
        "answer that beats it. Foes have habits. Notice them.",
    ),
    (
        "Mind the clock",
        "In a timed fight you answer with one key against a deadline. Too "
        "early is hesitant, too late is no answer at all, and the sweet spot "
        "sits late, so hold your nerve. Any other key spends the window. "
        "Tactical mode has no clock.",
    ),
    (
        "Stamina and wind",
        "Every answer costs stamina. Run low and answers marked too tired "
        "will fail. Recover catches your breath, but you take the blow.",
    ),
    (
        "When the enemy tires",
        "Foes spend stamina too. Tiring means it is flagging; winded means it "
        "stops to breathe instead of swinging. That is your opening: press "
        "the attack for a free hit, or catch your breath. No clock runs on it.",
    ),
    (
        "Range",
        "Your weapon only reaches so far. Press - to close the distance and "
        "+ to open it while you answer (untimed: `d -2`).",
    ),
    (
        "Fleeing",
        "Running is never free: it costs stamina, the fastest foe gets a "
        "chance to stop you, and a failed break hands it a free blow.",
    ),
]


def how_to_play(width: int = 76) -> list[str]:
    """Lay the how-to-play text out for a terminal.

    Parameters
    ----------
    width : int
        Columns to wrap to.

    Returns
    -------
    list of str
        Lines, headings and paragraphs, ready to print.
    """
    lines = [
        "",
        "  How to play",
        "",
        "  (`c` shows your character, and what the weather is doing to it.)",
        "",
    ]
    for heading, text in HOW_TO_PLAY:
        lines.append(f"  {heading.upper()}")
        lines.extend(
            textwrap.wrap(
                text, width=width, initial_indent="    ", subsequent_indent="    "
            )
        )
        lines.append("")
    return lines
