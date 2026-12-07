"""Time in minutes.

Crafting is written in minutes because a wrong guess should cost a little
time, not half an hour, and a tick is thirty minutes by default. The clock
still only moves in whole ticks, so the world is unchanged: what does not fill
a tick waits in a running remainder, which is session state and so replays
exactly. Only crafting touches it.
"""

from __future__ import annotations

from mace.engine.context import RuleContext

__all__ = ["ticks_for"]


def ticks_for(context: RuleContext, minutes: int) -> int:
    """Turn minutes of work into whole ticks, keeping the leftover.

    Parameters
    ----------
    context : RuleContext
        The playthrough; its clock says how long a tick is.
    minutes : int
        How long the work took.

    Returns
    -------
    int
        The ticks to pass now. The remainder, always less than one tick, is
        kept for the next attempt.
    """
    state = context.state
    ticks, state.craft_minutes = divmod(
        state.craft_minutes + max(minutes, 0), context.clock.minutes_per_tick
    )
    return ticks
