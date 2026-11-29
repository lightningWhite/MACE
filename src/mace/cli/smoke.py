"""`mace smoke`: play a game with a seeded random agent and see if it breaks.

The cheapest check that a stranger's game works. A maintainer should not
have to play a four-hour game to know it does not crash or trap the player
on turn three. The agent is deliberately dumb: it picks one of the options
on offer, using its own seeded generator, in `auto` combat mode.

This lives beside the front-ends rather than in `mace.engine`, because it is
a client of the engine like any other: it takes the engine's state, holds no
rules, and the engine never sees its generator.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path

from mace.content import load_library
from mace.engine.actions import Choose, Wait
from mace.engine.state import Outcome
from mace.session import Session

__all__ = ["SmokeRun", "smoke", "smoke_run"]


@dataclass(frozen=True, slots=True)
class SmokeRun:
    """What one seeded playthrough came to.

    Attributes
    ----------
    seed : str
        The session seed it was played with.
    steps : int
        How many actions the agent took.
    outcome : str
        `won`, `lost`, or `playing` if the step budget ran out first.
    problem : str or None
        What went wrong, or None. A crash, or a menu with nothing on it that
        can be taken (a softlock).
    """

    seed: str
    steps: int
    outcome: str
    problem: str | None = None


def smoke_run(
    paths: list[Path], pack_id: str, *, seed: str, max_steps: int = 400
) -> SmokeRun:
    """Play one game with a random agent and report how it went.

    Parameters
    ----------
    paths : list of Path
        Directories to load packs from.
    pack_id : str
        The game to play.
    seed : str
        Seeds both the session and the agent.
    max_steps : int
        Actions to take before giving up on the game ending.

    Returns
    -------
    SmokeRun
        The result. Never raises for a game that misbehaves; that is the
        `problem`.
    """
    steps = 0
    try:
        library = load_library(*paths)
        session = Session.begin(library, pack_id, seed=seed, combat_mode="auto")
        agent = random.Random(f"smoke:{seed}")
        while session.playing and steps < max_steps:
            pending = session.state.pending
            if pending is None:
                session.perform(Wait(1))
            else:
                open_options = [
                    index
                    for index, option in enumerate(pending.options)
                    if option.available
                ]
                if not open_options:
                    return SmokeRun(
                        seed,
                        steps,
                        "playing",
                        "a menu with nothing the player can pick "
                        f"(scene {pending.scene})",
                    )
                session.perform(Choose(agent.choice(open_options)))
            steps += 1
    except Exception as error:  # a crash is the finding, not an accident
        return SmokeRun(
            seed, steps, "playing", f"{type(error).__name__}: {error}"[:300]
        )
    outcome = (
        "playing"
        if session.state.outcome is Outcome.PLAYING
        else session.state.outcome.value
    )
    return SmokeRun(seed, steps, outcome)


def smoke(
    paths: list[Path], pack_id: str, *, runs: int = 5, max_steps: int = 400
) -> tuple[list[SmokeRun], list[str]]:
    """Play several seeded playthroughs.

    Parameters
    ----------
    paths : list of Path
        Directories to load packs from.
    pack_id : str
        The game to play.
    runs : int
        How many playthroughs, seeds `smoke-0`, `smoke-1`, ...
    max_steps : int
        Actions per playthrough.

    Returns
    -------
    tuple of (list of SmokeRun, list of str)
        Every run, and a plain-words line for each that had a problem.

    Raises
    ------
    ContentError
        If the pack cannot be loaded at all.
    """
    load_library(*paths).pack(pack_id)  # fail early and plainly
    results = [
        smoke_run(paths, pack_id, seed=f"smoke-{n}", max_steps=max_steps)
        for n in range(runs)
    ]
    failures = [
        f"seed {r.seed}, after {r.steps} actions: {r.problem}"
        for r in results
        if r.problem
    ]
    return results, failures
