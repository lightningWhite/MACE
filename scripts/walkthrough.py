"""Play a game from a walkthrough file and report where it ends.

An authoring aid for long games: a walkthrough is one menu choice per line,
written as a case-insensitive piece of the option's text. It catches the
breakage a validator cannot — a choice that no longer appears, a quest that
does not hand on to the next, an ending that never comes.

    python scripts/walkthrough.py packs/games/the-lost-heir/.mace/walkthrough.txt \\
        --pack the-lost-heir --god

Lines:

- ``look at the arrow`` — choose the first available option containing it.
- ``?take a room`` — the same, but skip it if nothing matches.
- ``GOTO brackwater`` — walk the exits there, following the shortest path
  through the pack's own locations.
- ``WAIT 4`` — let four ticks pass.
- ``CRAFT knife flint ON tinder`` — try the things before ``ON`` on the things
  after it at the Workbench (ids, bare or qualified); either side may be empty.
- ``USE roast-crab`` — use something from the pack: eat it, read it, wear it.
  ``CRAFT`` and ``USE`` count only in capitals, so a menu line such as
  ``Use Healing Draught`` is still a menu choice.
- ``# ...`` — a comment.

``--show KIND`` (repeatable) prints events of that kind as well as the usual
few: ``--show need.changed --show stat.changed`` is how to watch hunger and
thirst move through a playthrough. Every event line ends ``[tick N]``: the
tick when that step finished, not the moment the event fired, so a long
``WAIT`` stamps all its events with its last tick.

Random encounters that interrupt a step get a cautious answer (back away,
look away, carry on) and the step is retried. Fights run in `auto` mode;
``--god`` keeps the player's hitpoints topped up so the walk tests the story,
not the dice — measure fights with ``mace balance`` instead.

Exit status is 0 when the game was won, 1 otherwise.
"""

from __future__ import annotations

import argparse
import sys
from collections import deque
from pathlib import Path
from typing import Any

from mace.content import load_library
from mace.engine.actions import Choose, Craft, Use, Wait
from mace.engine.state import Outcome
from mace.engine.stats import pool_bounds
from mace.model import Entity
from mace.session import Session

CAUTIOUS = ("look away", "back away", "stand your ground", "keep to the stones")
SHOWN = ("quest.updated", "game.over", "location.revealed", "combat.end")


def main(argv: list[str] | None = None) -> int:
    """Play the walkthrough.

    Parameters
    ----------
    argv : list of str or None
        Command-line arguments; `sys.argv` when None.

    Returns
    -------
    int
        0 if the game ended won.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("steps", type=Path, help="the walkthrough file")
    parser.add_argument("--pack", required=True, help="the game's pack id")
    parser.add_argument(
        "--packs",
        type=Path,
        action="append",
        help="a directory of packs; repeat for more (default: packs/)",
    )
    parser.add_argument("--seed", default="walk")
    parser.add_argument("--god", action="store_true", help="keep hitpoints full")
    parser.add_argument("--quiet", action="store_true", help="hide narration")
    parser.add_argument(
        "--show",
        action="append",
        default=[],
        metavar="KIND",
        help="also print events of this kind, e.g. need.changed (repeatable)",
    )
    options = parser.parse_args(argv)

    library = load_library(*(options.packs or [Path("packs")]))
    session = Session.begin(
        library, options.pack, seed=options.seed, combat_mode="auto"
    )
    graph = _exits(library, options.pack)

    def show(events: object) -> None:
        for event in events:  # type: ignore[attr-defined]
            record = event.record()
            kind = record.get("kind")
            if kind == "narrate" and not options.quiet:
                print("   ", record.get("text"))
            elif kind in SHOWN or kind in options.show:
                body = {k: v for k, v in record.items() if k != "kind"}
                print("  *", kind, body, f"[tick {session.state.tick}]")

    def topped_up() -> None:
        player = session.state.protagonist
        if options.god and player is not None:
            game = session.library.pack(options.pack).game
            assert game is not None
            vital = game.rules.vital_pool
            player.stat_caps[vital] = max(player.stat_caps.get(vital, 0.0), 500.0)
            definition = session.library.find(
                player.definition, "entities", within=options.pack
            )
            assert isinstance(definition, Entity)
            _low, high = pool_bounds(definition, player, vital)
            player.pools[vital] = high

    def offered() -> list[Any]:
        pending = session.state.pending
        return [] if pending is None else list(pending.options)

    def pick(index: int) -> None:
        print(f"> {offered()[index].prompt}")
        topped_up()
        show(session.perform(Choose(index)).events)

    def find(text: str) -> int | None:
        return next(
            (
                i
                for i, option in enumerate(offered())
                if option.available and text in option.prompt.lower()
            ),
            None,
        )

    def walk_to(target: str) -> bool:
        target = target if ":" in target else f"{options.pack}:{target}"
        for _ in range(80):
            if not session.playing:
                return False
            if session.state.location == target and session.state.journey is None:
                return True
            here = session.state.location
            path = _path(graph, here, target) if here else None
            hop = path[0] if path else None
            options_now = offered()
            index = next(
                (
                    i
                    for i, o in enumerate(options_now)
                    if o.available and hop and o.travel == hop
                ),
                None,
            )
            if index is None:
                index = next(
                    (
                        i
                        for i, o in enumerate(options_now)
                        if o.available and (o.journey or _cautious(o.prompt))
                    ),
                    None,
                )
            if index is None:
                print(f"!! cannot walk to {target} from {here}")
                return False
            pick(index)
        return False

    show(session.events)
    for raw in options.steps.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not session.playing:
            break
        topped_up()
        if line.upper().startswith("GOTO "):
            if not walk_to(line.split()[1]):
                break
            continue
        if line.upper().startswith("WAIT "):
            show(session.perform(Wait(int(line.split()[1]))).events)
            continue
        if line.startswith("CRAFT "):
            words = line.split()[1:]
            split = next(
                (i for i, word in enumerate(words) if word.upper() == "ON"),
                len(words),
            )
            using, targets = tuple(words[:split]), tuple(words[split + 1 :])
            print(f"> craft {' '.join(using)} on {' '.join(targets)}")
            show(session.perform(Craft(using=using, targets=targets)).events)
            continue
        if line.startswith("USE "):
            item = line.split()[1]
            print(f"> use {item}")
            show(session.perform(Use(item)).events)
            continue
        optional = line.startswith("?")
        text = line.lstrip("?").lower()
        index = find(text)
        for _ in range(5):
            if index is not None:
                break
            cautious = next(
                (
                    i
                    for i, o in enumerate(offered())
                    if o.available and (_cautious(o.prompt) or o.journey == "onward")
                ),
                None,
            )
            if cautious is None:
                break
            pick(cautious)
            index = find(text)
        if index is None:
            if optional:
                continue
            print(f"!! nothing offered matches {line!r}; offered:")
            for option in offered():
                print("    -", option.prompt)
            break
        pick(index)

    state = session.state
    print(f"\nended at {state.location}, tick {state.tick}: {state.outcome.value}")
    return 0 if state.outcome is Outcome.WON else 1


def _cautious(prompt: str) -> bool:
    """Whether an option is a safe answer to a random encounter.

    Parameters
    ----------
    prompt : str
        The option's text.

    Returns
    -------
    bool
        True for backing away, looking away, and the like.
    """
    lowered = prompt.lower()
    return any(word in lowered for word in CAUTIOUS)


def _exits(library: object, pack_id: str) -> dict[str, set[str]]:
    """The game's locations as a graph of exits, ignoring their conditions.

    Parameters
    ----------
    library : Library
        The loaded packs.
    pack_id : str
        The game.

    Returns
    -------
    dict
        Qualified location id to the qualified ids its exits lead to.
    """
    pack = library.pack(pack_id)  # type: ignore[attr-defined]
    graph: dict[str, set[str]] = {}
    for local_id, location in pack.locations.items():
        for way in location.exits:
            destination = way.to if ":" in way.to else f"{pack_id}:{way.to}"
            graph.setdefault(f"{pack_id}:{local_id}", set()).add(destination)
    return graph


def _path(graph: dict[str, set[str]], start: str, goal: str) -> list[str] | None:
    """The shortest run of hops from one location to another.

    Parameters
    ----------
    graph : dict
        From `_exits`.
    start, goal : str
        Qualified location ids.

    Returns
    -------
    list of str or None
        The hops after `start`, ending with `goal`; None if unreachable.
    """
    previous: dict[str, str | None] = {start: None}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        if here == goal:
            break
        for there in sorted(graph.get(here, ())):
            if there not in previous:
                previous[there] = here
                queue.append(there)
    if goal not in previous:
        return None
    hops = []
    node = goal
    while node != start:
        hops.append(node)
        node = previous[node]  # type: ignore[assignment]
    return hops[::-1]


if __name__ == "__main__":
    sys.exit(main())
