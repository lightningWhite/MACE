"""Play First Night three ways over many seeds and tabulate how the night goes.

A tuning aid for the survival half of ``packs/games/first-night``: it checks
that a player who lights a fire and builds the lean-to comes through the night
comfortably, that one with a fire but no roof lives only if no squall hits, and
that one who does neither dies. Each seed is played three times:

- ``win``: gather, build the lean-to, light the fire under it, then wait the
  night out one tick at a time, rekindling the fire whenever it has sunk to
  embers.
- ``fire``: the same, with no lean-to, lighting the fire in the open.
- ``lazy``: as ``win``, but never rekindles: the fire is left to sink to embers.
- ``none``: gather nothing and make nothing; wait.
- ``sleeper``: as ``win``, but passes the time with *Rest until morning*, which
  wakes the player when the fire sinks to embers (or the cold bites); rekindles
  on waking and goes back to sleep.
- ``snoozer``: a fire and no roof, and never tends it: it just keeps going back
  to sleep, and is woken each time something turns against it (the fire going
  out, then the cold).

    python scripts/first_night_survival.py
    python scripts/first_night_survival.py --seeds 40 --verbose

Per seed and path it prints the outcome, the fewest hitpoints reached, the
worst exposure band (0 to 4, as the status line words it) and whether a squall
came through. Exit status is 0 when every goal above holds.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

from mace.content import load_library
from mace.content.library import Library
from mace.engine.actions import Craft, Use, Wait, decode
from mace.engine.events import Event
from mace.session import Session

PACK = "first-night"
Q = f"{PACK}:"
BAD_BAND = 3
REST = "Rest until morning"


@dataclass
class Night:
    """What happened to one player on one seed.

    Attributes
    ----------
    outcome : str
        ``won``, ``lost`` or ``playing`` (never finished).
    lowest : float
        The fewest hitpoints reached.
    band : int
        The worst exposure band seen after any action.
    squall : bool
        Whether a squall came through at any point.
    squall_at : int
        The tick it began at (0 if none).
    wakes : dict of str to int
        How many times a rest was cut short, by the engine's reason code.
    rests : int
        How many times the player lay down to rest until morning.
    bad_ticks : int
        Ticks spent at band 3 or worse.
    ended : int
        The tick the game ended at.
    notes : list of str
        Things the script could not do, for the curious.
    """

    outcome: str = "playing"
    lowest: float = 99.0
    band: int = 0
    squall: bool = False
    squall_at: int = 0
    wakes: dict[str, int] = field(default_factory=dict)
    rests: int = 0
    bad_ticks: int = 0
    ended: int = 0
    notes: list[str] = field(default_factory=list)


class Player:
    """A scripted player."""

    def __init__(self, library: Library, seed: str) -> None:
        self.session = Session.begin(library, PACK, seed=seed)
        self.night = Night()
        self.wet = False
        self._watch(list(self.session.events))

    def _watch(self, events: list[Event]) -> None:
        for event in events:
            record = event.record()
            if record.get("kind") == "rest.interrupted":
                why = str(record["reason"])
                self.night.wakes[why] = self.night.wakes.get(why, 0) + 1
            if record.get("kind") == "weather.changed":
                self.wet = "wet" in record.get("tags", ())
            if record.get("kind") == "weather.changed" and "squall" in str(
                record.get("condition")
            ):
                self.night.squall = True
                self.night.squall_at = self.night.squall_at or self.session.state.tick
        session = self.session
        hp = session.state.protagonist.pools["hitpoints"]
        self.night.lowest = min(self.night.lowest, hp)
        band = session.view().sheet.exposure_band or 0
        self.night.band = max(self.night.band, band)
        self.night.ended = session.state.tick
        self.night.outcome = session.state.outcome.value

    @property
    def playing(self) -> bool:
        return bool(self.session.playing)

    def choose(self, text: str) -> bool:
        """Pick the first offered option that contains `text`."""
        for index, prompt in enumerate(self.session.offered):
            if text in prompt:
                result = self.session.perform(
                    decode({"kind": "choose", "option": index})
                )
                self._watch(list(result.events))
                return True
        self.night.notes.append(f"no option {text!r}")
        return False

    def craft(self, using: list[str], targets: list[str]) -> bool:
        """Try something at the Workbench; True if something was made."""
        action = Craft(
            using=tuple(Q + one for one in using),
            targets=tuple(Q + one for one in targets),
        )
        result = self.session.perform(action)
        events = list(result.events)
        self._watch(events)
        made = any(e.record().get("kind") == "craft.made" for e in events)
        if not made:
            self.night.notes.append(f"craft {using}+{targets} made nothing")
        return made

    def here(self) -> set[str]:
        """The definitions standing at the player's place."""
        state = self.session.state
        return {
            e.definition.removeprefix(Q)
            for e in state.entities.values()
            if e.location == state.location
        }

    def wait(self) -> None:
        result = self.session.perform(Wait(1))
        events = list(result.events)
        self._watch(events)
        if (self.session.view().sheet.exposure_band or 0) >= BAD_BAND:
            self.night.bad_ticks += 1

    def gather(self, *, crabs: bool = False) -> None:
        """The whole round: driftwood, flint, grass, fronds, vines, back.

        Parameters
        ----------
        crabs : bool
            Also hunt crabs among the rocks at the tide pools.
        """
        self.choose("Pick through the driftwood")
        self.choose("tide pools")
        self.choose("Turn over the stones")
        if crabs:
            self.choose("Hunt among the rocks")
        self.choose("Scramble out to the point")
        self.choose("Pull up the dry grass")
        self.choose("Along the ridge to the palm grove")
        self.choose("Drag some fronds")
        self.choose("Pull down some of the vines")
        self.choose("Down to the beach")

    def light(self) -> None:
        """Strike, feed, build up."""
        self.craft(["pocketknife", "flint-nodule"], ["dry-grass"])
        self.craft(["dry-twig"], ["smouldering-tinder"])
        self.craft(["driftwood-limb"], ["small-flame"])

    def build_roof(self) -> None:
        self.craft(["vine"], ["driftwood-limb", "palm-frond"])

    def feast(self, *, until: int = 36) -> None:
        """Roast every crab over the fire, then eat them at nightfall.

        Parameters
        ----------
        until : int
            The tick to wait for before eating (dusk is 36), so the warmth
            lands on the night and not on the afternoon.
        """
        for _ in range(2):
            here = self.here()
            fire = "campfire" if "campfire" in here else "small-flame"
            self.craft(["crab"], [fire])
        while self.playing and self.session.state.tick < until:
            self.wait()
        for _ in range(2):
            if self.session.state.protagonist.inventory.get(f"{Q}roast-crab", 0) < 1:
                self.night.notes.append("no roast crab to eat")
                break
            self._watch(list(self.session.perform(Use(f"{Q}roast-crab")).events))

    def upkeep(self, *, rekindle: bool = True) -> None:
        """Keep the fire up: rekindle embers, or strike afresh once it is dry.

        Down to embers, the fire is rekindled with twigs. Drowned by rain, it is
        struck afresh once the rain has stopped. Neither is done in the rain,
        where it would be wasted.
        """
        here = self.here()
        burning = here & {"campfire", "small-flame", "embers", "smouldering-tinder"}
        if not rekindle:
            return
        if "embers" in here and (not self.wet or "lean-to" in here):
            self.craft(["dry-twig"], ["embers"])
        elif not burning and (not self.wet or "lean-to" in here):
            self.light()

    def tend(self, *, rekindle: bool = True) -> None:
        """Wait out the night a tick at a time, keeping the fire up."""
        while self.playing and self.session.state.tick < 200:
            self.upkeep(rekindle=rekindle)
            self.wait()

    def sleep(self, *, rekindle: bool = True) -> None:
        """Pass the night with Rest until morning, tending the fire on waking.

        Before dusk the option is not on the menu, so the day is waited out
        a tick at a time.

        Parameters
        ----------
        rekindle : bool
            Whether to rekindle the fire when woken by it going out.
        """
        while self.playing and self.session.state.tick < 200:
            self.upkeep(rekindle=rekindle)
            if REST in self.session.offered:
                self.night.rests += 1
                self.choose(REST)
                if (self.session.view().sheet.exposure_band or 0) >= BAD_BAND:
                    self.night.bad_ticks += 1
            else:
                self.wait()


def play(library: Library, seed: str, path: str) -> Night:
    """Play one seed one way.

    Parameters
    ----------
    library : Library
        The loaded packs.
    seed : str
        The session seed.
    path : str
        ``win``, ``lazy``, ``fire``, ``none``, ``sleeper`` or ``snoozer``.

    Returns
    -------
    Night
        How it went.
    """
    player = Player(library, seed)
    if path in ("win", "lazy"):
        player.gather()
        player.build_roof()
        player.light()
        player.tend(rekindle=path == "win")
    elif path == "sleeper":
        player.gather()
        player.build_roof()
        player.light()
        player.sleep()
    elif path == "snoozer":
        player.gather()
        player.light()
        player.sleep(rekindle=False)
    elif path == "feast":
        player.gather(crabs=True)
        player.build_roof()
        player.light()
        player.feast()
        player.tend()
    elif path == "fire":
        player.gather()
        player.light()
        player.tend()
    else:
        while player.playing and player.session.state.tick < 200:
            player.wait()
    return player.night


def main(argv: list[str] | None = None) -> int:
    """Run the table.

    Parameters
    ----------
    argv : list of str or None
        Command-line arguments; `sys.argv` when None.

    Returns
    -------
    int
        0 when the three goals hold.
    """
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--seeds", type=int, default=24)
    parser.add_argument("--packs", type=Path, default=Path("packs"))
    parser.add_argument("--verbose", action="store_true", help="show script notes")
    options = parser.parse_args(argv)
    library = load_library(options.packs)

    rows: dict[str, list[Night]] = {
        "win": [],
        "feast": [],
        "lazy": [],
        "fire": [],
        "none": [],
        "sleeper": [],
        "snoozer": [],
    }
    print(
        f"{'seed':>5} {'path':<5} {'outcome':<8} {'min hp':>6} {'band':>4} "
        f"{'squall':>6} {'end':>4}"
    )
    for number in range(options.seeds):
        for path in rows:
            night = play(library, f"night-{number}", path)
            rows[path].append(night)
            print(
                f"{number:>5} {path:<5} {night.outcome:<8} {night.lowest:>6.1f} "
                f"{night.band:>4} {night.squall_at or '-':>6} "
                f"{night.ended:>4}"
            )
            if options.verbose:
                for note in night.notes:
                    print("        ", note)

    won = rows["win"]
    fire = rows["fire"]
    none = rows["none"]
    lazy = rows["lazy"]
    # A squall counts as having hit when its five ticks overlapped the night the
    # fire is meant to carry the player through, and not the last tick or two.
    hit = [n for n in fire if n.squall and 34 <= n.squall_at <= 54]
    checks = {
        "fire+roof always wins": all(n.outcome == "won" for n in won),
        "fire+roof ends comfortable (min hp >= 18, never band 4)": all(
            n.lowest >= 18 and n.band < 4 for n in won
        ),
        "fire only wins when dry": all(
            n.outcome == "won" for n in fire if not n.squall
        ),
        # "Every squall seed" is too strict a reading: a squall at dawn's edge
        # (it ends as the light comes) or one that blows through before the chill
        # starts barely touches anyone, fire or no fire. (Over 48 seeds, every squall
        # that begins between ticks 40 and 52 hurts; those at 34 and 54 mostly don't.)
        "fire only is hurt by a squall on most seeds, and sometimes dies of it": (
            2 * sum(n.lowest < 22 for n in hit) > len(hit)
            and any(n.outcome == "lost" for n in hit)
        ),
        "cook and eat (fire+roof, two crabs at dusk) wins comfortably": all(
            n.outcome == "won" and n.lowest >= 18 and n.band < 4 for n in rows["feast"]
        ),
        "fire+roof left to burn down still wins": all(
            n.outcome == "won" and n.lowest >= 18 for n in lazy
        ),
        "neither dies": all(n.outcome == "lost" for n in none),
        "sleeper (fire+roof, rests, rekindles on waking) wins comfortably": all(
            n.outcome == "won" and n.lowest >= 18 and n.band < 4
            for n in rows["sleeper"]
        ),
        "sleeper is woken by the fire going out, and never by the cold": all(
            n.wakes.get("protection", 0) >= 1
            and not n.wakes.get("hurt", 0)
            and not n.wakes.get("exposure", 0)
            for n in rows["sleeper"]
        ),
        "snoozer (fire, no roof, never tends) is woken by the fire, then the cold": (
            any(n.wakes.get("protection", 0) >= 1 for n in rows["snoozer"])
            and any(n.wakes.get("hurt", 0) >= 1 for n in rows["snoozer"])
        ),
    }
    print()
    for label, held in checks.items():
        print(f"{'ok  ' if held else 'FAIL'} {label}")
    print(f"squall hit {len(hit)} of {len(fire)} seeds")
    for label in ("sleeper", "snoozer"):
        woken: dict[str, int] = {}
        for night in rows[label]:
            for why, count in night.wakes.items():
                woken[why] = woken.get(why, 0) + count
        lost = sum(n.outcome != "won" for n in rows[label])
        lows = [n.lowest for n in rows[label]]
        print(
            f"{label:<7} mean min hp {sum(lows) / len(lows):.1f}, lost {lost}, "
            f"rests {sum(n.rests for n in rows[label])}, woken by {woken}"
        )
    for label in ("win", "feast"):
        lows = [n.lowest for n in rows[label]]
        bands = [n.band for n in rows[label]]
        lost = sum(n.outcome != "won" for n in rows[label])
        print(
            f"{label:<5} mean min hp {sum(lows) / len(lows):.1f}, "
            f"worst band {max(bands)}, lost {lost}"
        )
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
