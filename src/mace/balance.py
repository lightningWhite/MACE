"""Measuring a fight: how often do players of different skill win it?

The question every author of an enemy asks and none can answer by reading
numbers: "is this fight fair?" The answer is a distribution over players, so
this plays the fight many times with simulated players who differ only in
what they know (`reads`: how often they pick the right counter) and what they
can do (`aims`: how tightly they hit the sweet spot) — the same four players
`docs/07-combat.md` measures its shipped enemies with.

This is a client of the engine, like `mace smoke`: it drives `begin` and `step`
with ordinary actions and holds no rules. The simulated player's dice are its
own seeded generator, never the engine's streams, so a measurement is
reproducible: same content, same arguments, same report. It prints nothing and
reads no clock; `mace balance` and, later, the studio render the `Report`.

The fight is built without the game's scenes. `_arena` returns a copy of the
library holding a throwaway location with one scene per fight, so the content
on disk is never touched.

Examples
--------
>>> report = measure(library, "my-game", [["my-game:troll"]], runs=40)  # doctest: +SKIP
>>> report.fights[0].skills["veteran"].win_rate  # doctest: +SKIP
0.72
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mace.content import Library
from mace.engine.actions import Choose, Respond
from mace.engine.combat.roster import fighter_for
from mace.engine.conditions import RuleError
from mace.engine.stats import pool_bounds
from mace.engine.step import begin, context_for, step
from mace.model.entity import Entity
from mace.model.location import Location
from mace.model.scene import Scene

__all__ = [
    "SKILLS",
    "FightResult",
    "PlayerOverrides",
    "Report",
    "SkillResult",
    "hostile_enemies",
    "measure",
]

#: The four simulated players: `(reads, aims)`. Matches docs/07-combat.md.
SKILLS: Mapping[str, tuple[float, float]] = {
    "novice": (0.30, 0.25),
    "learning": (0.60, 0.55),
    "veteran": (0.85, 0.80),
    "expert": (0.98, 0.95),
}

_ARENA = "zz-balance-arena"
_MAX_TELLS = 400


@dataclass(frozen=True, slots=True)
class PlayerOverrides:
    """Changes to the protagonist's sheet before the fight.

    Attributes
    ----------
    hitpoints, stamina, strength, speed : float or None
        Pool values to start with. None keeps the authored value.
        `hitpoints` and `stamina` mean the game's vital and effort pools.
        Raising either past the definition's maximum raises the
        ceiling too (as `raiseMax` does), or the engine would clamp it back.
    weapon : str or None
        An item to put in the main hand. Bare ids resolve in the game's pack.
    """

    hitpoints: float | None = None
    stamina: float | None = None
    strength: float | None = None
    speed: float | None = None
    weapon: str | None = None


@dataclass(frozen=True, slots=True)
class SkillResult:
    """How one skill level fared in one fight.

    Attributes
    ----------
    reads, aims : float
        The simulated player's skill.
    runs, wins : int
        Fights played and won.
    mean_exchanges : float
        Average exchanges per fight, won or not.
    mean_hp_left : float or None
        Average hitpoints at the end of the *won* fights; None if none won.
    """

    reads: float
    aims: float
    runs: int
    wins: int
    mean_exchanges: float
    mean_hp_left: float | None

    @property
    def win_rate(self) -> float:
        """Share of fights won, 0 to 1.

        Returns
        -------
        float
            Wins over runs.
        """
        return self.wins / self.runs if self.runs else 0.0


@dataclass(frozen=True, slots=True)
class FightResult:
    """One fight, measured at every skill level.

    Attributes
    ----------
    enemies : tuple of str
        Qualified ids fought together.
    skills : dict
        Skill name to its result, in `SKILLS` order.
    """

    enemies: tuple[str, ...]
    skills: Mapping[str, SkillResult]

    @property
    def label(self) -> str:
        """The enemies, comma-joined, for a table row.

        Returns
        -------
        str
            e.g. `my-game:wolf,my-game:wolf`.
        """
        return ",".join(self.enemies)


@dataclass(frozen=True, slots=True)
class Report:
    """A balance measurement.

    Attributes
    ----------
    pack : str
        The game measured.
    runs : int
        Simulated fights per skill level.
    player : dict
        The protagonist's starting vital pool, effort pool, strength and speed
        as measured, overrides applied.
    fights : tuple of FightResult
        One per requested fight.
    """

    pack: str
    runs: int
    player: Mapping[str, float]
    fights: tuple[FightResult, ...] = field(default_factory=tuple)

    def record(self) -> dict[str, Any]:
        """A JSON-ready projection.

        Returns
        -------
        dict
            The report as plain data.
        """
        return {
            "pack": self.pack,
            "runs": self.runs,
            "player": dict(self.player),
            "fights": [
                {
                    "enemies": list(fight.enemies),
                    "skills": {
                        name: {
                            "reads": s.reads,
                            "aims": s.aims,
                            "runs": s.runs,
                            "wins": s.wins,
                            "winRate": round(s.win_rate, 4),
                            "meanExchanges": round(s.mean_exchanges, 2),
                            "meanHpLeft": (
                                None
                                if s.mean_hp_left is None
                                else round(s.mean_hp_left, 1)
                            ),
                        }
                        for name, s in fight.skills.items()
                    },
                }
                for fight in self.fights
            ],
        }

    def format(self) -> str:
        """The report as a plain-text table.

        Returns
        -------
        str
            One row per fight; each skill shows win %, mean exchanges, and
            mean hitpoints left in a win.
        """
        head = ", ".join(f"{k} {v:g}" for k, v in self.player.items())
        lines = [
            f"{self.pack}: {self.runs} fights per skill level; player {head}",
            "cells: win% / mean exchanges / mean HP left when won",
            "",
        ]
        width = max([len(f.label) for f in self.fights] + [5])
        names = list(SKILLS)
        heads = [f"{n} {SKILLS[n][0]:.2f}/{SKILLS[n][1]:.2f}".ljust(22) for n in names]
        lines.append(f"{'enemy':<{width}}  " + "  ".join(heads))
        for fight in self.fights:
            cells = []
            for n in names:
                s = fight.skills[n]
                hp = "-" if s.mean_hp_left is None else f"{s.mean_hp_left:.0f}"
                cell = (
                    f"{round(100 * s.win_rate):3d}% / {s.mean_exchanges:4.1f} / {hp:>3}"
                )
                cells.append(cell.ljust(22))
            lines.append(f"{fight.label:<{width}}  " + "  ".join(cells))
        return "\n".join(lines)


def hostile_enemies(library: Library, pack_id: str) -> list[str]:
    """Every hostile actor a game defines that has a combat profile.

    Parameters
    ----------
    library : Library
        The loaded content.
    pack_id : str
        The game pack.

    Returns
    -------
    list of str
        Qualified entity ids, in definition order.
    """
    pack = library.pack(pack_id)
    return [
        f"{pack_id}:{local}"
        for local, entity in pack.entities.items()
        if entity.kind == "actor"
        and entity.disposition == "hostile"
        and entity.combat is not None
        and not entity.playable
    ]


def measure(
    library: Library,
    pack_id: str,
    enemies: Sequence[Sequence[str]] | None = None,
    player: PlayerOverrides | None = None,
    runs: int = 60,
) -> Report:
    """Simulate fights at four skill levels and report how they went.

    Parameters
    ----------
    library : Library
        The loaded content. Not modified.
    pack_id : str
        The game whose protagonist fights.
    enemies : sequence of sequence of str or None
        Each inner sequence is one fight (several ids is a group fight; repeat
        an id for several of it). Bare ids resolve in `pack_id`. None measures
        each of `hostile_enemies` alone.
    player : PlayerOverrides or None
        Changes to the protagonist's starting sheet.
    runs : int
        Fights per skill level per matchup.

    Returns
    -------
    Report
        The measurement. Deterministic for the same arguments.

    Raises
    ------
    ContentError
        If `pack_id` is not a playable game.
    ValueError
        If there is nothing to fight or `runs` is not positive.
    """
    if runs < 1:
        raise ValueError("`runs` must be at least 1")
    overrides = player or PlayerOverrides()

    def qualify(ident: str) -> str:
        return ident if ":" in ident else f"{pack_id}:{ident}"

    if enemies is None:
        fights = [[ident] for ident in hostile_enemies(library, pack_id)]
    else:
        fights = [[qualify(e) for e in group] for group in enemies]
    if not fights:
        raise ValueError(f"`{pack_id}` defines no hostile actor with a combat profile")
    for group in fights:
        for ident in group:
            if _actor_of(library, ident) is None:
                raise ValueError(f"`{ident}` is not an actor with a combat profile")
    weapon = qualify(overrides.weapon) if overrides.weapon else None
    arena = _arena(library, pack_id, fights)

    results = []
    sheet: dict[str, float] = {}
    for index, group in enumerate(fights):
        skills = {}
        for name, (reads, aims) in SKILLS.items():
            outcomes = []
            for k in range(runs):
                outcome, sheet = _fight(
                    arena, pack_id, index, f"{name}{k}", reads, aims, overrides, weapon
                )
                outcomes.append(outcome)
            wins = [o for o in outcomes if o[0] == "won"]
            skills[name] = SkillResult(
                reads=reads,
                aims=aims,
                runs=runs,
                wins=len(wins),
                mean_exchanges=sum(o[1] for o in outcomes) / runs,
                mean_hp_left=(sum(o[2] for o in wins) / len(wins) if wins else None),
            )
        results.append(FightResult(tuple(group), skills))
    return Report(pack_id, runs, sheet, tuple(results))


def _actor_of(library: Library, ident: str) -> Entity | None:
    """The fightable actor an id names, if it is one.

    Parameters
    ----------
    library : Library
        The loaded content.
    ident : str
        A qualified entity id.

    Returns
    -------
    Entity or None
        The definition, or None when it is missing or cannot fight.
    """
    pack_id, _, local = ident.partition(":")
    pack = library.by_id.get(pack_id)
    entity = pack.entities.get(local) if pack else None
    return entity if entity and entity.kind == "actor" and entity.combat else None


def _arena(library: Library, pack_id: str, fights: Sequence[Sequence[str]]) -> Library:
    """A copy of the library with a throwaway room that starts each fight.

    Parameters
    ----------
    library : Library
        The loaded content.
    pack_id : str
        The game pack the room is added to (in the copy only).
    fights : sequence of sequence of str
        The qualified enemies of each fight.

    Returns
    -------
    Library
        The copy.
    """
    scenes = {
        f"zz-balance-{i}": Scene.model_validate(
            {
                "id": f"zz-balance-{i}",
                "prompt": f"FIGHT {i}",
                "effects": [{"startCombat": {"against": list(g), "canFlee": False}}],
            }
        )
        for i, g in enumerate(fights)
    }
    location = Location.model_validate(
        {"id": _ARENA, "name": "Arena", "scenes": list(scenes)}
    )
    packs = []
    for pack in library.packs:
        if pack.id == pack_id:
            pack = dataclasses.replace(
                pack,
                locations={**pack.locations, _ARENA: location},
                scenes={**pack.scenes, **scenes},
            )
        packs.append(pack)
    return Library(tuple(packs))


def _answers(state: Any, library: Library) -> list[str]:
    """The defense types the player can answer with in the fight under way.

    Parameters
    ----------
    state : GameState
        A playthrough with a fight in progress.
    library : Library
        The loaded content.

    Returns
    -------
    list of str
        The player's answers, in a stable order; empty if there is no fight.
    """
    fight = state.combat
    if fight is None:
        return []
    context = context_for(library, state)
    for combatant in fight.combatants:
        if combatant.actor == state.player:
            return list(fighter_for(combatant, context, cache={}).responses)
    return []


def _fight(
    library: Library,
    pack_id: str,
    index: int,
    seed: str,
    reads: float,
    aims: float,
    overrides: PlayerOverrides,
    weapon: str | None,
) -> tuple[tuple[str, int, float], dict[str, float]]:
    """Play one simulated fight.

    Parameters
    ----------
    library : Library
        The library with the arena in it.
    pack_id : str
        The game.
    index : int
        Which arena scene to take.
    seed : str
        Seeds both the session and the simulated player.
    reads, aims : float
        The player's skill.
    overrides : PlayerOverrides
        Sheet changes.
    weapon : str or None
        Qualified weapon id.

    Returns
    -------
    tuple
        `(outcome, exchanges, hitpoints left)` and the starting sheet.
    """
    dice = random.Random(seed)  # noqa: S311 — a simulated player, never the engine
    result = begin(library, pack_id, seed=seed, start_at=f"{pack_id}:{_ARENA}")
    me = result.state.protagonist
    definition = context_for(library, result.state).definition(me)
    rules = library.pack(pack_id).game.rules  # type: ignore[union-attr]
    vital, effort = rules.vital_pool, rules.effort_pool
    for pool, value in (
        (vital, overrides.hitpoints),
        (effort, overrides.stamina),
        ("strength", overrides.strength),
        ("speed", overrides.speed),
    ):
        if value is None:
            continue
        _low, high = pool_bounds(definition, me, pool)
        if value > high:
            me.stat_caps[pool] = me.stat_caps.get(pool, 0.0) + (value - high)
        me.pools[pool] = value
    if weapon:
        me.inventory[weapon] = 1
        me.equipment["mainHand"] = weapon
    sheet = {
        k: float(me.pools[k])
        for k in (vital, effort, "strength", "speed")
        if k in me.pools
    }

    prompts = [o.prompt for o in result.state.pending.options]  # type: ignore[union-attr]
    result = step(result.state, Choose(prompts.index(f"FIGHT {index}")), library)
    exchanges = 0
    for _ in range(_MAX_TELLS):
        fight = result.state.combat
        if fight is None or fight.tell is None:
            break
        exchanges += 1
        if fight.tell.opening:
            result = step(result.state, Respond("press"), library)
            continue
        pack, local = fight.tell.move.split(":")
        counters = list(library.pack(pack).moves[local].counters)
        owned = _answers(result.state, library)
        if counters and dice.random() < reads:
            response = dice.choice(counters)
        else:
            # A guess among the answers this player actually has, so a game
            # whose answers are its own (a paddle's, a cockpit's) is measured
            # by its own wrong reads and not by a fantasy pack's.
            response = dice.choice(
                owned or ["block", "parry", "jump", "dodge", "strike"]
            )
        ideal = (3 * fight.tell.window_ms) // 4
        slop = int((1.0 - aims) * fight.tell.window_ms * 0.5)
        elapsed = max(0, ideal + (dice.randint(-slop, slop) if slop else 0))
        try:
            result = step(result.state, Respond(response, elapsed), library)
        except RuleError:  # a response this player cannot afford or lacks
            result = step(
                result.state,
                Respond(dice.choice(owned or ["block", "dodge", "strike"]), ideal),
                library,
            )
    ended = [e for e in result.events if e.kind == "combat.end"]
    outcome = str(ended[-1].payload()["outcome"]) if ended else "lost"
    left = float(result.state.protagonist.pools.get(vital, 0.0))
    return (outcome, exchanges, left), sheet
