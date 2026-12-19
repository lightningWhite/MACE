"""Running a fight: tells, answers, and the four ways an exchange can go.

The loop is the one in docs/07-combat.md, and it is small on purpose:

    tell → the player answers → resolve → tell

`begin` opens a fight and telegraphs the first move. `respond` takes one
answer, resolves the exchange it belongs to, and telegraphs the next — or ends
the fight. A fight in `auto` mode runs the whole thing inside `begin`, because
there is nobody to wait for.

Three modes, one loop. `reflex` and `tactical` differ only in whether the
response carries an elapsed time; `auto` differs only in who supplies the
response. Everything else — patterns, counters, stamina, momentum, feints,
familiarity — is shared, which is what makes tactical mode a real way to play
rather than a diminished one.

A fight happens inside a tick and never moves the world clock. That is what
keeps a forty-exchange fight from aging the world more than a twelve-exchange
one, and it is why nothing here calls into the world simulation.
"""

from __future__ import annotations

from dataclasses import dataclass

from mace.content import ContentError
from mace.content.ids import split
from mace.engine.combat import resolution
from mace.engine.combat.resolution import Outcome
from mace.engine.combat.roster import (
    EQUIP,
    FLEE,
    FOCUS,
    PRESS,
    RECOVER,
    UNARMED_RANGE,
    UNEQUIP,
    USE,
    Fighter,
    fighter_for,
)
from mace.engine.conditions import RuleError, all_hold
from mace.engine.context import RuleContext
from mace.engine.events import (
    CombatBegan,
    CombatEnded,
    CombatResolved,
    CombatRouted,
    CombatStateChanged,
    CombatTell,
    Event,
    Narrated,
    ResponseOffered,
    StatChanged,
)
from mace.engine.rng import RandomStream
from mace.engine.state import Combatant, CombatState, EntityState, PendingTell
from mace.engine.stats import pool_bounds, resolve_relative
from mace.model import CombatProfile, Entity, Move, Range
from mace.model.entity import Damage, RelativeStat

__all__ = ["OPENING_RESPONSES", "begin", "respond", "responses_for"]

#: What a winded enemy's opening offers, in presentation order.
OPENING_RESPONSES = (PRESS, RECOVER)

#: The combat states an effect can put on a combatant
#: (`mace.model.effects.CombatStateName`).
OBSCURED = "obscured"
WARDED = "warded"
HASTENED = "hastened"

#: The response recorded when the defender never answered at all — a failed
#: break for it. Distinct from `recover`, which is a *choice* to breathe and
#: is paid for by taking the hit; being caught mid-turn earns nothing back.
CAUGHT = "caught"

#: What one exchange gives back, as a share of the effort pool's ceiling.
#: Enough that a careful fighter can hold a rhythm; not enough to spam.
PASSIVE_REGEN = 0.05

#: What spending a whole exchange catching your breath gives back. The pacing
#: half of the skill: pressure, recover, pressure.
RECOVER_REGEN = 0.28

#: Below this share of its effort pool an attacker is *tired*: its windups
#: run `TIRED_WINDUP` longer and its profile's `tiredText`, if it has one,
#: rides along with the tell. Reads as "it is flagging", well before it is
#: winded and has to stop (docs/07-combat.md § Resources).
TIRED_BELOW = 0.4

#: How much longer a tired attacker's windup takes. Modest: a tired monster
#: is easier to read and to answer, not a different fight.
TIRED_WINDUP = 1.25

#: What trying to run costs, as a share of the effort pool.
FLEE_COST = 0.15

#: The floor and ceiling on a flee attempt, whatever the speeds involved.
FLEE_FLOOR = 0.05
FLEE_CEILING = 0.90

#: The base chance of getting away from an evenly matched pursuer.
FLEE_BASE = 0.35

#: How much familiarity with a profile widens its windows, at full knowledge.
FAMILIARITY_WINDOW = 0.20

#: Feet a neutral-speed fighter can close or open in one exchange. `moveBy`
#: is clamped to this, scaled by speed the same way the timing window is —
#: footwork spent alongside the answer, not a second, faster combat.
BASE_MOVE_STEP = 3.0

#: Share of the effort pool's ceiling a full `BASE_MOVE_STEP` of footwork
#: costs, whichever direction, charged to whoever moved. A defender's own
#: `moveBy` pays this prorated to how far it actually went — a one-foot
#: nudge barely registers. An attacker giving ground in `_close_in` pays the
#: flat cost outright, since that beat is always "as far as speed allows,"
#: and stands to catch its breath instead when it can't afford to — the
#: thing that stops a fast, sturdy kiter backpedaling forever for free
#: (docs/07-combat.md § Range).
MOVE_COST = 0.06

#: An engine-played attacker whose drawn move would land at less than this
#: share of full range effectiveness spends its beat on footwork toward the
#: move's sweet band instead of swinging for almost nothing. `_reachable`
#: alone only catches the impossible; this catches the pointless — a bite at
#: the far edge of its 2 ft band (ADR-0016, docs/07-combat.md § Range).
FOOTWORK_BELOW = 0.5

#: The chance an attack against an `obscured` combatant misses outright.
#: Rolled on its own stream, `combat.<id>.obscured`, so no other roll in the
#: fight shifts when a state is added (docs/07-combat.md § Combat states).
OBSCURED_MISS = 0.5

#: What a `warded` combatant's incoming damage is multiplied by.
WARDED_DAMAGE = 0.5

#: What a `hastened` combatant's reaction window, or action-meter rate, is
#: multiplied by — the same lever speed pulls, pulled harder.
HASTENED_SPEED = 1.5

#: The hardest a player may set the clock. A floor rather than an assertion:
#: a session setting that could be zero would divide the window away entirely,
#: and an unanswerable fight is a crash with better manners.
MIN_TIME_PRESSURE = 0.05

#: How much of the way to a legible tell full familiarity carries a vague one.
FAMILIARITY_CLARITY = 0.5

#: How far above/below NEUTRAL_STAT a stat has to sit before a qualitative
#: read says anything about it at all — an opponent within this band of
#: neutral is unremarkable, and unremarkable is worth saying nothing about.
READ_MARGIN = 15.0

#: How much less legible a tell is when there is no clock running. Tactical
#: mode gives up the execution half of skill, so it keeps the reading half
#: harder — otherwise it would be the easy mode rather than the other one.
TACTICAL_CLARITY = 0.75

#: A hard stop on a fight's length. Content that cannot hurt anybody produces
#: a draw rather than an endless loop — and a draw counts as getting away,
#: because nobody won and the world has to move on.
MAX_EXCHANGES = 400

#: A hard stop on consecutive turns that produce no tell for the player. Only
#: reachable when nobody in a fight has an attack at all.
MAX_TURNS = 200

#: What an opening is worth over an ordinary swing. A counter catches an
#: opponent mid-commitment with their weight in the wrong place, and this is
#: the number that makes a clean read *feel* like the reward it is: eight good
#: exchanges should finish a troll that twenty-five bad ones lose to.
OPENING_MULTIPLIER = 1.9

#: How fast an action meter fills, per point of speed. A speed-50 fighter is
#: ready every other beat; a speed-65 wolf is ready more often than that, and
#: three of them are three windows overlapping.
METER_SCALE = 50.0

#: How many beats to advance before giving up on anyone becoming ready.
MAX_BEATS = 1000

#: The speed a fighter is treated as having when content gave it none. Slow,
#: but not so slow that a missing stat hangs the fight.
MIN_SPEED = 5.0

#: What the auto defender's read is worth before speed is added, and how much
#: speed moves it. Auto mode is the retained dice-and-stats resolution, which
#: is exactly what makes it a useful baseline to balance the real one against.
AUTO_READ_BASE = 0.35
AUTO_READ_SPEED = 0.004
AUTO_PRECISION_BASE = 0.30
AUTO_PRECISION_SPEED = 0.007


@dataclass(slots=True)
class _Exchange:
    """One resolved exchange, before it is turned into events.

    Attributes
    ----------
    outcome : Outcome
        How it went.
    correct : bool
        Whether the read was right.
    precision : float
        How well the answer was timed, after skill eased it.
    taken : float
        Damage the defender took.
    dealt : float
        Damage the defender dealt back through an opening.
    spent : float
        Effort the defender spent answering.
    critical : bool
        Whether the opening was a critical one.
    move_by : float
        Feet the defender actually closed (positive) or opened (negative)
        while answering, after their speed clamped it.
    """

    outcome: Outcome
    correct: bool
    precision: float
    taken: float = 0.0
    dealt: float = 0.0
    spent: float = 0.0
    critical: bool = False
    move_by: float = 0.0


# ── Starting and ending ───────────────────────────────────────────────────────


def begin(
    context: RuleContext,
    against: list[str],
    events: list[Event],
    *,
    spawned: set[str] | None = None,
    can_flee: bool = True,
    surprise: bool = False,
    after: dict[str, str] | None = None,
    flee_to: str | None = None,
    mode: str | None = None,
) -> None:
    """Open a fight against some entity instances.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    against : list of str
        Instance ids of the opponents, already in the session.
    events : list of Event
        Accumulator.
    spawned : set of str or None
        Which of them this fight put there, so it can tidy them away again.
    can_flee : bool
        Whether running is allowed.
    surprise : bool
        Whether the fight opens at melee distance regardless of what the
        player has armed — an ambush doesn't wait for a bow to come up.
    after : dict or None
        Outcome name to the qualified scene played once the fight ends.
    flee_to : str or None
        Qualified location id to put them down at.
    mode : str or None
        Override both the game's default and the player's session setting.
    """
    state = context.state
    state.combats_begun += 1
    fight = CombatState(
        id=f"combat#{state.combats_begun}",
        mode=mode or state.combat_mode or context.game.rules.combat_mode,
        can_flee=can_flee,
        after=dict(after or {}),
        flee_to=flee_to,
    )

    player_combatant = Combatant(
        actor=state.player,
        side="player",
        profile=_profile_of(state.protagonist, context),
    )
    fight.combatants.append(player_combatant)
    for ally in _allies(context):
        fight.combatants.append(
            Combatant(
                actor=ally.instance_id,
                side="player",
                profile=_profile_of(ally, context),
            )
        )

    # Whatever the player has armed sets how the fight opens: a bow starts
    # this at the far edge of where it's still fully effective, a dagger
    # starts it close. Read before `state.combat` exists — `fighter_for`
    # only needs the entity and its gear, not a fight already in progress.
    # An ambush skips this entirely: there was no time to bring a bow up,
    # so it opens at the melee default whatever is actually in hand.
    engagement = (
        UNARMED_RANGE.sweet_max
        if surprise
        else fighter_for(player_combatant, context, cache={}).weapon_range.sweet_max
    )
    for actor in against:
        opponent = state.entities.get(actor)
        if opponent is None:
            raise RuleError(f"`{actor}` is not in this session, so it cannot fight")
        fight.combatants.append(
            Combatant(
                actor=actor,
                side="enemy",
                profile=_profile_of(opponent, context),
                position=engagement,
                spawned=actor in (spawned or ()),
            )
        )

    state.combat = fight
    roster = _roster(fight, context)
    vital = context.game.rules.vital_pool
    reader = roster.get(state.player)
    events.append(
        CombatBegan(
            combat=fight.id,
            mode=fight.mode,
            combatants=tuple(
                (
                    fighter.actor,
                    fighter.name,
                    fighter.combatant.side,
                    fighter.combatant.profile or "",
                    fighter.pool(vital),
                    fighter.pool_max(vital),
                    _reads(fighter, reader),
                    _introduction(fighter, context),
                    _wielding(fighter, context),
                )
                for fighter in roster.values()
            ),
            can_flee=fight.can_flee,
            matrix=_matrix(roster),
            vital_pool=vital,
        )
    )
    for fighter in roster.values():
        for name in sorted(fighter.worn_states):
            events.append(
                CombatStateChanged(
                    combat=fight.id, actor=fighter.actor, state=name, phase="begin"
                )
            )

    if fight.mode == "auto":
        _run_auto(context, events)
        return
    _next_tell(context, events)


def _introduction(fighter: Fighter, context: RuleContext) -> str:
    """What a front-end tells the player about a foe as the fight opens.

    Read from the entity's content each time, never copied into state.

    Parameters
    ----------
    fighter : Fighter
        The combatant.
    context : RuleContext
        The playthrough.

    Returns
    -------
    str
        The first description line whose conditions hold, or empty.
    """
    for line in fighter.definition.description or ():
        if all_hold(line.when, context):
            return line.text
    return ""


def _wielding(fighter: Fighter, context: RuleContext) -> str:
    """The name of the weapon a combatant fights with, if it holds one.

    Parameters
    ----------
    fighter : Fighter
        The combatant.
    context : RuleContext
        The playthrough.

    Returns
    -------
    str
        The weapon item's display name, or empty when bare-handed.
    """
    if fighter.weapon is None:
        return ""
    pack_id, local_id = split(fighter.weapon)
    if pack_id is None:  # pragma: no cover — state ids are always qualified
        return ""
    try:
        item = context.library.pack(pack_id).entities.get(local_id)
    except ContentError:  # pragma: no cover
        return ""
    return item.name if item is not None else ""


def _matrix(roster: dict[str, Fighter]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """What beats what, among the moves this fight can actually produce.

    Parameters
    ----------
    roster : dict
        Instance id to fighter.

    Returns
    -------
    tuple of tuple
        Move type and the defense types that beat it, in a stable order.
    """
    beaten: dict[str, list[str]] = {}
    for fighter in roster.values():
        if fighter.combatant.side != "enemy":
            continue
        for _qualified, move in fighter.attacks:
            answers = beaten.setdefault(move.type, [])
            answers.extend(name for name in move.counters if name not in answers)
    return tuple((move, tuple(answers)) for move, answers in sorted(beaten.items()))


def _reads(fighter: Fighter, reader: Fighter | None) -> tuple[str, ...]:
    """What the player's own familiarity has earned them about one opponent.

    Nothing for a stranger — the same as combat shows today. A fuzzy read
    once the reader's fighter has faced this profile before, using only
    `strength`/`speed` since those are the only two names with universal
    meaning. The real numbers once the profile is fully known — the same
    threshold `FAMILIARITY_CLARITY` already treats as "knows it." Computed
    once, at the fight's start: this is what the player already knows
    walking in, not something that should shift mid-fight.

    Parameters
    ----------
    fighter : Fighter
        The opponent being read.
    reader : Fighter or None
        The player's own fighter, whose familiarity this is. None for the
        player's own entry, and for a fight with no player in it.

    Returns
    -------
    tuple of str
        Lines to show under the opponent's name. Empty for a stranger, an
        ally, or the player's own entry.
    """
    if reader is None or fighter is reader or fighter.combatant.side != "enemy":
        return ()
    familiarity = reader.familiarity_with(fighter.combatant.profile)
    if familiarity <= 0.0:
        return ()

    strength = fighter.stat("strength")
    speed = fighter.stat("speed")
    if familiarity >= 1.0:
        return (f"Strength {round(strength)}.", f"Speed {round(speed)}.")

    lines: list[str] = []
    if strength >= resolution.NEUTRAL_STAT + READ_MARGIN:
        lines.append("Hits hard.")
    elif strength <= resolution.NEUTRAL_STAT - READ_MARGIN:
        lines.append("Hits soft.")
    if speed >= resolution.NEUTRAL_STAT + READ_MARGIN:
        lines.append("Quick.")
    elif speed <= resolution.NEUTRAL_STAT - READ_MARGIN:
        lines.append("Slow.")
    return tuple(lines)


def _end(context: RuleContext, outcome: str, events: list[Event]) -> None:
    """Finish a fight and hand the spoils over.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    outcome : str
        `won`, `lost`, or `fled`.
    events : list of Event
        Accumulator.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    fight.outcome = outcome
    fight.tell = None
    _clear_fight_scoped(context, fight, events)
    cache: dict[str, Entity] = {}

    if outcome == "won":
        _take_spoils(context, fight)

    fates = tuple(
        (
            c.actor,
            fighter_for(c, context, cache=cache).name,
            "fell" if c.defeated else "fled" if c.routed else "standing",
        )
        for c in fight.combatants
        if c.side == "enemy"
    )
    events.append(
        CombatEnded(
            combat=fight.id,
            outcome=outcome,
            exchanges=fight.exchange,
            fates=fates,
            spoils=tuple(sorted(fight.spoils.items())),
        )
    )
    # The fight stays on the state until the step runner has read its outcome
    # and decided what happens next — a flee scene, a lost game, a road to
    # carry on down. `mace.engine.step` clears it.


def _soften(
    context: RuleContext,
    fight: CombatState,
    target: Fighter,
    amount: float,
    events: list[Event],
) -> float:
    """What a blow is worth once the target's combat states have had a say.

    `obscured` turns a blow aside outright half the time (`OBSCURED_MISS`, on
    its own seeded stream, drawn only when there is a blow to turn aside);
    `warded` halves what gets through. Applies to every blow in the fight,
    whoever is swinging — the player's counter against an obscured enemy
    misses the same way an enemy's swing at an obscured player does.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    target : Fighter
        Who the blow is landing on.
    amount : float
        Damage before states.
    events : list of Event
        Accumulator, for the `trigger` report when a blow is turned aside.

    Returns
    -------
    float
        Damage after states, rounded to a tenth.
    """
    if amount <= 0.0 or not (target.combatant.states or target.worn_states):
        return amount
    if target.has_state(OBSCURED):
        stream = context.state.rng.stream(f"combat.{fight.id}.obscured")
        if stream.chance(OBSCURED_MISS):
            events.append(
                CombatStateChanged(
                    combat=fight.id,
                    actor=target.actor,
                    state=OBSCURED,
                    phase="trigger",
                )
            )
            return 0.0
    if target.has_state(WARDED):
        amount = round(amount * WARDED_DAMAGE, 1)
    return amount


def _age_fight_scoped(
    context: RuleContext, fight: CombatState, events: list[Event]
) -> None:
    """Let fight-scoped states and modifiers lapse, once per exchange.

    Called right after the exchange counter moves. Both kinds record the
    exchange count at which they lapse, so "counts down once per exchange" is
    a comparison rather than a mutation, and a state applied mid-exchange
    counts the exchange it was applied in.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    events : list of Event
        Accumulator.
    """
    for combatant in fight.combatants:
        for name in sorted(combatant.states):
            if combatant.states[name] <= fight.exchange:
                del combatant.states[name]
                events.append(
                    CombatStateChanged(
                        combat=fight.id,
                        actor=combatant.actor,
                        state=name,
                        phase="end",
                    )
                )
    for entity in context.state.entities.values():
        if any(m.expires_at_exchange is not None for m in entity.modifiers):
            entity.modifiers = [
                m
                for m in entity.modifiers
                if m.expires_at_exchange is None
                or m.expires_at_exchange > fight.exchange
            ]


def _clear_fight_scoped(
    context: RuleContext, fight: CombatState, events: list[Event]
) -> None:
    """End every state and modifier that only lives as long as the fight.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight that just ended.
    events : list of Event
        Accumulator.
    """
    for combatant in fight.combatants:
        for name in sorted(combatant.states):
            events.append(
                CombatStateChanged(
                    combat=fight.id,
                    actor=combatant.actor,
                    state=name,
                    phase="end",
                )
            )
        combatant.states.clear()
    for entity in context.state.entities.values():
        if any(m.expires_at_exchange is not None for m in entity.modifiers):
            entity.modifiers = [
                m for m in entity.modifiers if m.expires_at_exchange is None
            ]


def _take_spoils(context: RuleContext, fight: CombatState) -> None:
    """Move what the defeated were carrying onto the player.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The finished fight.
    """
    player = context.state.protagonist
    for combatant in fight.combatants:
        if combatant.side != "enemy" or not combatant.defeated:
            continue
        loser = context.state.entities.get(combatant.actor)
        if loser is None:  # pragma: no cover — combatants are session entities
            continue
        for item, quantity in sorted(loser.inventory.items()):
            fight.spoils[item] = fight.spoils.get(item, 0) + quantity
            player.inventory[item] = player.inventory.get(item, 0) + quantity
        loser.inventory.clear()


# ── The exchange ──────────────────────────────────────────────────────────────


def respond(
    context: RuleContext,
    response: str,
    events: list[Event],
    *,
    elapsed_ms: int | None = None,
    move_by: float | None = None,
) -> None:
    """Answer the move currently telegraphed, and resolve the exchange.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    response : str
        A defense type, `recover`, or `flee`.
    events : list of Event
        Accumulator.
    elapsed_ms : int or None
        When the answer was committed, in milliseconds from the tell. None in
        tactical mode, where no clock is running.
    move_by : float or None
        Feet to close (positive) or open (negative) against the attacker,
        alongside whatever `response` was chosen. Clamped by the defender's
        own speed; None is the same as zero.

    Raises
    ------
    RuleError
        If there is no fight, nothing is telegraphed, or the response is not
        one this fighter has.
    """
    state = context.state
    fight = state.combat
    if fight is None or fight.outcome is not None:
        raise RuleError("there is no fight to answer")
    tell = fight.tell
    if tell is None:  # pragma: no cover — a live fight always has a tell
        raise RuleError("nothing is coming at you right now")

    roster = _roster(fight, context)
    defender = roster[tell.defender]
    if tell.opening:
        # The beat a winded enemy gives: two answers, no clock, no footwork.
        if response not in OPENING_RESPONSES:
            raise RuleError(
                f"`{response}` is not an answer to an opening; you have "
                f"{', '.join(OPENING_RESPONSES)}"
            )
        _take_opening(context, roster, tell, response, events)
        if _settled(context, events):
            return
        _next_tell(context, events)
        return
    allowed = responses_for(defender, fight, context)
    if response not in allowed:
        raise RuleError(
            f"`{response}` is not one of your answers; you have "
            f"{', '.join(allowed)}"
        )

    applied = 0.0
    if move_by:
        applied = _close_distance(defender, roster[tell.attacker], move_by)

    if response == FLEE:
        _attempt_flight(context, roster, events, move_by=applied)
        return

    if response == FOCUS:
        _give_an_order(context, fight, roster, events, move_by=applied)
        return

    if response.startswith(f"{USE}:"):
        _reach_for_it(context, fight, roster, response, events, move_by=applied)
        return

    if response.startswith((f"{EQUIP}:", f"{UNEQUIP}:")):
        _change_gear(context, fight, roster, response, events, move_by=applied)
        return

    _resolve(context, roster, tell, response, elapsed_ms, events, move_by=applied)
    if _settled(context, events):
        return
    _next_tell(context, events)


def _resolve(
    context: RuleContext,
    roster: dict[str, Fighter],
    tell: PendingTell,
    response: str,
    elapsed_ms: int | None,
    events: list[Event],
    *,
    move_by: float = 0.0,
) -> None:
    """Work out what one answer did, and apply it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    roster : dict
        Instance id to fighter.
    tell : PendingTell
        The move being answered.
    response : str
        The answer.
    elapsed_ms : int or None
        When it was committed.
    events : list of Event
        Accumulator.
    move_by : float
        Feet the defender already closed or opened this exchange, clamped —
        for the event only; the movement itself already happened.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    attacker = roster[tell.attacker]
    defender = roster[tell.defender]
    move = _move(context, tell.move)
    stream = state.rng.stream(f"combat.{fight.id}")

    effort = context.game.rules.effort_pool
    chosen = defender.defense(response)
    staggered = chosen is not None and defender.pool(effort) < chosen[1].cost

    correct = chosen is not None and not staggered and response in move.counters
    precision = _precision(defender, response, elapsed_ms, tell, staggered)
    outcome = resolution.outcome_of(correct=correct, precision=precision)

    incoming = _incoming(context, attacker, defender, move, stream)
    mitigation = chosen[1].mitigation if chosen is not None and not staggered else 0.0
    exchange = _Exchange(
        outcome=outcome,
        correct=correct,
        precision=precision,
        taken=round(
            resolution.damage_taken(
                incoming, outcome, precision=precision, mitigation=mitigation
            ),
            1,
        ),
        move_by=move_by,
    )
    exchange.taken = _soften(context, fight, defender, exchange.taken, events)

    if response == RECOVER:
        exchange.spent = -_share(defender, effort, RECOVER_REGEN)
    elif chosen is not None:
        exchange.spent = resolution.stamina_cost(chosen[1].cost, correct=correct)
    if response != CAUGHT:
        exchange.spent -= _share(defender, effort, PASSIVE_REGEN)
    if move_by:
        step = resolution.move_step(BASE_MOVE_STEP, defender.stat("speed"))
        if step > 0:
            exchange.spent += _share(defender, effort, MOVE_COST) * (
                abs(move_by) / step
            )

    if outcome is Outcome.COUNTER:
        exchange.dealt, exchange.critical = _opening(
            context, defender, attacker, chosen, stream
        )
        exchange.dealt = _soften(context, fight, attacker, exchange.dealt, events)
        _consume_ammo(defender)

    _apply(context, attacker, defender, exchange, move, events)
    _remember(defender, attacker, exchange)

    fight.exchange += 1
    _age_fight_scoped(context, fight, events)
    defender.combatant.momentum = resolution.momentum_after(
        defender.combatant.momentum, outcome
    )
    defender.combatant.streak = defender.combatant.streak + 1 if exchange.correct else 0

    events.append(
        CombatResolved(
            combat=fight.id,
            exchange=fight.exchange,
            attacker=attacker.actor,
            defender=defender.actor,
            move=tell.move,
            response=response,
            read="correct" if exchange.correct else "wrong",
            staggered=staggered,
            needed=chosen[1].cost if chosen is not None else 0.0,
            result=outcome.value,
            precision=precision,
            damage_taken=exchange.taken,
            damage_dealt=exchange.dealt,
            critical=exchange.critical,
            momentum=resolution.multiplier(defender.combatant.momentum),
            stamina=round(defender.pool(effort), 2),
            feint=tell.feint,
            distance=_distance(attacker, defender),
            move_by=exchange.move_by,
        )
    )
    fight.tell = None


def _precision(
    defender: Fighter,
    response: str,
    elapsed_ms: int | None,
    tell: PendingTell,
    staggered: bool,
) -> float:
    """How well an answer was timed, after skill and staggering.

    Parameters
    ----------
    defender : Fighter
        Who answered.
    response : str
        What they answered with.
    elapsed_ms : int or None
        When, or None in tactical mode.
    tell : PendingTell
        The move being answered, for its window.
    staggered : bool
        Whether they had no effort left to spend, in which case the answer
        fails whatever the timing was.

    Returns
    -------
    float
        0 to 1.
    """
    if staggered or response in {RECOVER, CAUGHT}:
        # Neither is an answer to the move. `recover` is a deliberate choice to
        # be hit; `caught` is having spent the exchange on something else — an
        # order, a potion, a break for it that failed. Both take it square.
        return 0.0
    if elapsed_ms is None:
        raw = resolution.tactical_precision()
    else:
        quantized = resolution.quantize(elapsed_ms)
        # Past the window the answer was never made: too late is too late, and
        # a response that lands after the blow is not a slow response.
        raw = (
            0.0
            if quantized > tell.window_ms
            else resolution.precision_of(quantized, tell.window_ms)
        )
    return resolution.eased(raw, defender.skill_with(defender.weapon))


def _damage_bounds(damage: Damage, context: RuleContext) -> tuple[float, float]:
    """A damage band's bounds, as absolute numbers.

    Either bound may be authored relative to the player's own stat — resolved
    fresh here, every roll, against the player's *current* state.

    Parameters
    ----------
    damage : Damage
        The authored band.
    context : RuleContext
        The playthrough, for resolving a relative bound.

    Returns
    -------
    tuple of (float, float)
        The min and max, both absolute.
    """
    player = context.state.entities.get(context.state.player)
    return (
        resolve_relative(damage.min, context.library, player),
        resolve_relative(damage.max, context.library, player),
    )


def _distance(attacker: Fighter, defender: Fighter) -> float:
    """Feet between two combatants, right now.

    Parameters
    ----------
    attacker, defender : Fighter
        Either order — distance is symmetric.

    Returns
    -------
    float
        Never negative.
    """
    return abs(attacker.combatant.position - defender.combatant.position)


def _close_distance(mover: Fighter, anchor: Fighter, move_by: float) -> float:
    """Adjust the distance between two combatants, in place.

    Positive `move_by` closes the gap, negative opens it — always relative to
    `anchor`, so the mover never has to think about which side of the line
    they are on. Closing is floored at zero: footwork cannot walk a mover
    through the thing it is trying to reach. Used both ways: a defender
    answering a tell moves relative to their attacker, and an attacker who
    can't yet reach its target moves relative to it instead of telegraphing.

    Parameters
    ----------
    mover : Fighter
        Whose position moves. Mutated in place, on its `Combatant`.
    anchor : Fighter
        Who it is moving relative to.
    move_by : float
        Feet requested, before the mover's own speed clamps it. `float("inf")`
        (or `-inf`) asks for as much as speed allows, in that direction.

    Returns
    -------
    float
        Feet actually closed (positive) or opened (negative), after both the
        speed clamp and the zero floor — what a front-end should report, not
        what was asked for.
    """
    step = resolution.move_step(BASE_MOVE_STEP, mover.stat("speed"))
    requested = max(-step, min(step, move_by))
    current = _distance(anchor, mover)
    new_distance = max(0.0, current - requested)
    towards = 1.0 if anchor.combatant.position >= mover.combatant.position else -1.0
    mover.combatant.position = anchor.combatant.position - towards * new_distance
    return current - new_distance


def _range_factor(span: Range | None, distance: float) -> float:
    """How well a move's reach matches the distance it's used at.

    `None` and `UNARMED_RANGE` both mean "melee, nothing said otherwise" —
    the same fallback an unauthored attack move and an unarmed defender both
    resolve to, so a fight where nobody has touched `range` at all behaves
    exactly as it did before this existed (docs/07-combat.md § Range).

    Parameters
    ----------
    span : Range or None
        The move's or weapon's own reach.
    distance : float
        Feet between attacker and defender.

    Returns
    -------
    float
        0 to 1.
    """
    band = span or UNARMED_RANGE
    return resolution.range_factor(
        distance, band.min, band.max, band.sweet_min, band.sweet_max
    )


def _reachable(span: Range | None, distance: float) -> bool:
    """Whether a move can be attempted at all from here.

    Distinct from `_range_factor`, which can legitimately be zero right at
    `min` or `max` and still mean "attemptable, just weak" — this is only
    false strictly outside the band, which is the question an attacker
    deciding whether to telegraph at all actually needs answered.

    Parameters
    ----------
    span : Range or None
        The move's own reach.
    distance : float
        Feet between attacker and defender.

    Returns
    -------
    bool
        Whether `distance` sits inside `[min, max]`.
    """
    band = span or UNARMED_RANGE
    return band.min <= distance <= band.max


def _incoming(
    context: RuleContext,
    attacker: Fighter,
    defender: Fighter,
    move: Move,
    stream: RandomStream,
) -> float:
    """What a move is worth before the read is taken into account.

    Randomness is confined to the roll inside the move's own damage band. That
    band *is* the variance, which is why nothing else here rolls.

    Parameters
    ----------
    context : RuleContext
        The playthrough, for resolving a relative damage bound.
    attacker : Fighter
        Who is swinging.
    defender : Fighter
        Who is wearing the armor.
    move : Move
        The move.
    stream : RandomStream
        This fight's stream.

    Returns
    -------
    float
        Damage before the outcome scales it, never negative.
    """
    if move.damage is None:
        return 0.0
    low, high = _damage_bounds(move.damage, context)
    rolled = low + stream.fraction() * (high - low)
    strength = resolution.power(attacker.stat("strength"))
    reach = _range_factor(move.range, _distance(attacker, defender))
    return max(0.0, rolled * strength * reach - defender.armor)


def _opening(
    context: RuleContext,
    defender: Fighter,
    attacker: Fighter,
    chosen: tuple[str, Move] | None,
    stream: RandomStream,
) -> tuple[float, bool]:
    """What a clean counter gets back, and whether it was a critical one.

    Parameters
    ----------
    context : RuleContext
        The playthrough, for resolving a relative damage bound.
    defender : Fighter
        Who read it right, and now has an opening.
    attacker : Fighter
        Who is about to be hit.
    chosen : tuple or None
        The defense used, whose own damage counts too — that is what makes
        `strike` worth the effort it costs.
    stream : RandomStream
        This fight's stream.

    Returns
    -------
    tuple
        The damage dealt and whether it was critical.
    """
    low, high = _damage_bounds(defender.weapon_damage, context)
    rolled = low + stream.fraction() * (high - low)
    if chosen is not None and chosen[1].damage is not None:
        extra_low, extra_high = _damage_bounds(chosen[1].damage, context)
        rolled += extra_low + stream.fraction() * (extra_high - extra_low)

    reach = _range_factor(defender.weapon_range, _distance(attacker, defender))
    dealt = (
        rolled
        * reach
        * OPENING_MULTIPLIER
        * resolution.power(defender.stat("strength"))
        * resolution.skill_damage(defender.skill_with(defender.weapon))
        * resolution.multiplier(defender.combatant.momentum)
    )
    critical = stream.chance(
        resolution.CRITICAL_CHANCE * resolution.multiplier(defender.combatant.momentum)
    )
    if critical:
        dealt *= resolution.CRITICAL_MULTIPLIER
    return round(max(0.0, dealt - attacker.armor), 1), critical


def _consume_ammo(defender: Fighter) -> None:
    """Spend one charge of whatever weapon just delivered an opening.

    Only a weapon with a finite `ammo` has anything to spend — a sword or
    bare hands are untouched. `state.ammo` holds only the used-down
    remainder (docs/07-combat.md § Range), so a weapon fired for the first
    time falls back to its own authored ceiling before this counts down.

    Parameters
    ----------
    defender : Fighter
        Who just landed an opening with whatever they are holding.
    """
    if defender.weapon is None or defender.weapon_ammo is None:
        return
    remaining = defender.state.ammo.get(defender.weapon, defender.weapon_ammo)
    defender.state.ammo[defender.weapon] = max(0, remaining - 1)


def _apply(
    context: RuleContext,
    attacker: Fighter,
    defender: Fighter,
    exchange: _Exchange,
    move: Move,
    events: list[Event],
) -> None:
    """Write an exchange's damage and effort into the world.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    attacker, defender : Fighter
        The two sides of it.
    exchange : _Exchange
        What happened.
    move : Move
        The move, for the effects it carries.
    events : list of Event
        Accumulator.
    """
    vital = context.game.rules.vital_pool
    effort = context.game.rules.effort_pool

    if exchange.taken:
        _move_pool(defender, vital, -exchange.taken, move.label, events)
    if exchange.dealt:
        _move_pool(attacker, vital, -exchange.dealt, "your opening", events)
    if exchange.spent:
        _move_pool(defender, effort, -exchange.spent, None, events)

    if exchange.taken and move.effects:
        from mace.engine.effects import apply_all  # noqa: PLC0415

        applied = apply_all(move.effects, context, source=move.id)
        events.extend(applied.events)

    if exchange.outcome is Outcome.CLEAN:
        # Stats with `growth` improve from use, and taking a blow properly is
        # how endurance is used. Slow enough that it is a reward rather than a
        # strategy.
        _grow(defender, "endurance")

    for fighter in (attacker, defender):
        if fighter.pool(vital) <= 0.0:
            fighter.combatant.defeated = True


def _move_pool(
    fighter: Fighter,
    pool: str,
    delta: float,
    reason: str | None,
    events: list[Event],
) -> None:
    """Move one pool and report what actually landed.

    A heal that overflows the cap reports the healing that landed, not the
    healing that was asked for — the same rule the effect layer follows, for
    the same reason.

    Parameters
    ----------
    fighter : Fighter
        Whose pool.
    pool : str
        Which pool.
    delta : float
        How much to move it by.
    reason : str or None
        What did it.
    events : list of Event
        Accumulator.
    """
    low, high = pool_bounds(fighter.definition, fighter.state, pool)
    current = fighter.pool(pool)
    landed = round(min(max(current + delta, low), high), 3)
    if landed == current:
        return
    fighter.state.pools[pool] = landed
    events.append(
        StatChanged(
            actor=fighter.actor,
            stat=pool,
            delta=round(landed - current, 3),
            value=landed,
            reason=reason,
        )
    )


def _remember(defender: Fighter, attacker: Fighter, exchange: _Exchange) -> None:
    """Let a correct read teach the defender something durable.

    Two kinds of learning, both capped low. A weapon gets easier to time with
    and hits harder; an opponent's *profile* gets easier to read, which is the
    character learning trolls while the player learns them too.

    Parameters
    ----------
    defender : Fighter
        Who read it.
    attacker : Fighter
        Who they read, for whose profile to credit.
    exchange : _Exchange
        What happened.
    """
    if not exchange.correct:
        return
    if defender.weapon is not None:
        held = defender.state.skills.get(defender.weapon, 0.0)
        defender.state.skills[defender.weapon] = round(
            min(resolution.SKILL_CAP, held + resolution.skill_gain(held)), 3
        )
    profile = attacker.combatant.profile
    if profile is not None:
        seen = defender.state.familiarity.get(profile, 0)
        defender.state.familiarity[profile] = seen + 1


def _grow(fighter: Fighter, stat: str) -> None:
    """Train a stat a little, if its author said it grows.

    Parameters
    ----------
    fighter : Fighter
        Whose stat.
    stat : str
        Which one. Taking hits trains endurance; running trains speed.
    """
    declared = (fighter.definition.stats or {}).get(stat)
    if declared is None:
        return
    step = resolution.growth_step(declared.growth)
    if not step:
        return
    _low, ceiling = pool_bounds(fighter.definition, fighter.state, stat)
    fallback = 0.0 if isinstance(declared.base, RelativeStat) else float(declared.base)
    stored = fighter.state.pools.get(stat, fallback)
    fighter.state.pools[stat] = round(min(ceiling, stored + step), 3)


def _reach_for_it(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    response: str,
    events: list[Event],
    *,
    move_by: float = 0.0,
) -> None:
    """Spend the exchange using something out of your pack.

    Priced the same way an order is: the move that was coming lands with
    nobody answering it. That is what makes the healing draught a decision
    about *when* rather than a button — you are buying the hitpoints with a
    hit, and taking one at the wrong moment is how a fight is lost.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    response : str
        The response, `use:` and a qualified item id.
    events : list of Event
        Accumulator.
    move_by : float
        Feet already closed or opened this exchange, for the event.
    """
    from mace.engine.step import spend_item  # noqa: PLC0415

    spend_item(response.split(":", 1)[1], context, events)

    # Whatever the item did to the vital pools — a fire-bolt at `opponent` —
    # goes down the same defeat path a landed blow does.
    vital = context.game.rules.vital_pool
    for fighter in _roster(fight, context).values():
        if fighter.pool(vital) <= 0.0:
            fighter.combatant.defeated = True

    tell = fight.tell
    assert tell is not None
    attacker = fight.find(tell.attacker)
    if attacker is not None and attacker.defeated:
        # The thing that was swinging is down: nothing lands. The exchange was
        # still spent on the item, so it still counts.
        fight.exchange += 1
        _age_fight_scoped(context, fight, events)
        fight.tell = None
    else:
        _resolve(context, roster, tell, CAUGHT, None, events, move_by=move_by)
    if _settled(context, events):
        return
    _next_tell(context, events)


def _change_gear(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    response: str,
    events: list[Event],
    *,
    move_by: float = 0.0,
) -> None:
    """Spend the exchange putting something on, wielding it, or taking it off.

    The actual fix for a ranged loadout caught at melee range — `strike`
    reads its range from whatever's equipped, so a bow-wielder grappled at
    2 ft draws the dagger rather than trusting a fallback that doesn't exist
    (docs/07-combat.md § Range) — and how a ring of shadows goes on with a
    troll winding up. Priced the same as `use:` and an order: the move that
    was coming lands unanswered, *but* against the gear as it now is, so a
    ring put on this exchange already turns that blow (docs/07-combat.md
    § Worn gear).

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter, from before the change.
    response : str
        The response, `equip:` or `unequip:` and a qualified item id.
    events : list of Event
        Accumulator.
    move_by : float
        Feet already closed or opened this exchange, for the event.
    """
    from mace.engine.step import equip_item, is_weapon, unequip_worn  # noqa: PLC0415

    verb, item_id = response.split(":", 1)
    before = roster[context.state.player].worn_states
    if verb == EQUIP:
        item = equip_item(item_id, context, events)
        text = "draw" if is_weapon(item) else "put on"
    else:
        item = unequip_worn(item_id, context, events)
        text = "take off"
    events.append(Narrated(f"You {text} the {item.name}.", pause=False))

    # The blow that was coming meets the player as they now are.
    roster = _roster(fight, context)
    after = roster[context.state.player].worn_states
    for name in sorted(after - before):
        events.append(
            CombatStateChanged(
                combat=fight.id,
                actor=context.state.player,
                state=name,
                phase="begin",
            )
        )
    for name in sorted(before - after):
        events.append(
            CombatStateChanged(
                combat=fight.id,
                actor=context.state.player,
                state=name,
                phase="end",
            )
        )

    tell = fight.tell
    assert tell is not None
    _resolve(context, roster, tell, CAUGHT, None, events, move_by=move_by)
    if _settled(context, events):
        return
    _next_tell(context, events)


def _give_an_order(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    events: list[Event],
    *,
    move_by: float = 0.0,
) -> None:
    """Spend the exchange telling your allies who to concentrate on.

    A real cost and a real tactical choice: the move that was coming still
    lands, unanswered, and what you buy is your escort turning on the wounded
    wolf rather than the nearest one. The order cycles through the standing
    enemies rather than naming one, so the protocol stays a flat response and
    a front-end needs no target picker — pressing it again moves along.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    events : list of Event
        Accumulator.
    move_by : float
        Feet already closed or opened this exchange, for the event.
    """
    standing = [c.actor for c in fight.standing("enemy")]
    if fight.focus in standing:
        fight.focus = standing[(standing.index(fight.focus) + 1) % len(standing)]
    else:
        fight.focus = standing[0]

    named = roster[fight.focus].name
    events.append(Narrated(f'"{named}!" you call. "That one!"', pause=False))

    tell = fight.tell
    assert tell is not None
    _resolve(context, roster, tell, CAUGHT, None, events, move_by=move_by)
    if _settled(context, events):
        return
    _next_tell(context, events)


# ── Fleeing ───────────────────────────────────────────────────────────────────


def _attempt_flight(
    context: RuleContext,
    roster: dict[str, Fighter],
    events: list[Event],
    *,
    move_by: float = 0.0,
) -> None:
    """Try to get away, and pay for it if it fails.

    Always available, never free. It rolls against the fastest thing still
    chasing, costs effort whether or not it works, and a failed attempt gives
    the enemy the exchange for nothing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    roster : dict
        Instance id to fighter.
    events : list of Event
        Accumulator.
    move_by : float
        Feet already closed or opened this exchange, for the event — only
        reaches it on a failed break, since a successful one ends the fight.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    tell = fight.tell
    assert tell is not None

    runner = roster[tell.defender]
    effort = context.game.rules.effort_pool
    pursuers = [roster[c.actor].stat("speed") for c in fight.standing("enemy")]
    fastest = max(pursuers, default=0.0)
    chance = min(
        FLEE_CEILING,
        max(FLEE_FLOOR, FLEE_BASE + (runner.stat("speed") - fastest) / 100.0),
    )

    _move_pool(runner, effort, -_share(runner, effort, FLEE_COST), "running", events)
    _grow(runner, "speed")

    stream = state.rng.stream(f"combat.{fight.id}")
    if stream.chance(chance):
        events.append(Narrated("You break off and run.", pause=False))
        _end(context, "fled", events)
        return

    events.append(Narrated("You turn to run, and it is on you before you can.", False))
    # A failed break gives the enemy the exchange for nothing: the move that
    # was already coming lands with nobody answering it.
    _resolve(context, roster, tell, CAUGHT, None, events, move_by=move_by)
    if _settled(context, events):
        return
    _next_tell(context, events)


# ── Whose turn, and what they do ──────────────────────────────────────────────


def _next_tell(context: RuleContext, events: list[Event]) -> None:
    """Telegraph moves until one is aimed at the player, or the fight ends.

    Who acts is decided by action meters filling in proportion to speed, so
    facing three wolves means three windows arriving faster than one wolf's
    would. The pressure comes from parallelism rather than from bigger numbers.

    **The player is not in the meter race.** Their side of a fight is answering:
    a clean read is what buys them the opening they hit back through, and
    `strike` is a defense that answers by hurting. Their speed is spent
    widening the window rather than filling a bar, which is what keeps a fight
    a conversation about the enemy's habits rather than two bars racing. Allies
    *are* in the race — they act on their own profiles, and whatever they swing
    at answers on `auto` without the player being asked about it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    """
    state = context.state
    fight = state.combat
    assert fight is not None

    for _turn in range(MAX_TURNS):
        if fight.outcome is not None:
            return
        roster = _roster(fight, context)
        ready = _advance_meters(fight, roster, skip=state.player)
        if ready is None:
            _end(context, "won" if not fight.standing("enemy") else "lost", events)
            return

        attacker = roster[ready.actor]
        target = _target(fight, roster, ready, state.player)
        if target is None:  # pragma: no cover — `_settled` catches an empty side
            _end(context, "lost" if ready.side == "enemy" else "won", events)
            return

        before_pattern = attacker.combatant.pattern
        before_step = attacker.combatant.pattern_step
        chosen = _choose_move(context, fight, attacker)
        if chosen is None:
            # Nothing to swing with. Rather than stall the fight, the fighter
            # catches its breath and the meters fill again.
            _catch_breath(context, attacker, events)
            continue

        gap = _distance(attacker, target)
        if (
            not _reachable(chosen[1].range, gap)
            or _range_factor(chosen[1].range, gap) < FOOTWORK_BELOW
        ):
            # Whatever it just drew can't reach from here at all. Put the
            # pattern back exactly where it was — the same move is what's
            # waiting once distance closes — and spend this meter turn
            # moving instead of telegraphing something that could never
            # land. The same beat is spent when the move is reachable but
            # would land for under `FOOTWORK_BELOW` of full effect
            # (ADR-0016): walk to the sweet band, not swing for nothing.
            attacker.combatant.pattern = before_pattern
            attacker.combatant.pattern_step = before_step
            _close_in(context, attacker, target, chosen[1], events)
            continue

        if not _can_afford(context, attacker, chosen[1]):
            # Winded: it cannot pay for what it drew, so it does not swing.
            # The drawn move goes back where it came from, so it is what comes
            # next once it has rested (patterns stay learnable), and the beat
            # is spent breathing. If it was after the player, that is the
            # player's opening.
            _put_back(attacker, before_pattern, before_step)
            _catch_breath(context, attacker, events)
            line = _news_of_wind(attacker)
            if attacker.combatant.side == "enemy" and target.actor == state.player:
                if fight.mode != "auto":
                    _offer_opening(
                        context,
                        fight,
                        attacker,
                        target,
                        line or _winded_line(attacker),
                        events,
                    )
                    return
                if line is not None:
                    events.append(Narrated(line, pause=False))
                _auto_opening(context, fight, roster, attacker, target, events)
                if _settled(context, events):
                    return
                continue
            if line is not None:
                events.append(Narrated(line, pause=False))
            continue

        _pay_for_attack(context, attacker, chosen[1], events)
        _telegraph(context, fight, attacker, target, chosen, events)
        if target.actor == state.player and fight.mode != "auto":
            _offer_responses(context, fight, roster, target, events)
            return

        # Nobody is waiting on a keypress for this one: whatever an ally swung
        # at, or whatever swung at an ally, answers from its own stats.
        tell = fight.tell
        assert tell is not None
        defender = roster[tell.defender]
        response, elapsed, move_by = _auto_answer(
            context, fight, attacker, defender, tell
        )
        applied = _close_distance(defender, attacker, move_by) if move_by else 0.0
        _resolve(context, roster, tell, response, elapsed, events, move_by=applied)
        if _settled(context, events):
            return
    _end(context, "fled", events)  # pragma: no cover — needs MAX_TURNS of nothing


def _telegraph(
    context: RuleContext,
    fight: CombatState,
    attacker: Fighter,
    target: Fighter,
    chosen: tuple[str, Move],
    events: list[Event],
) -> None:
    """Wind a move up, and say so.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    attacker : Fighter
        Who is winding up.
    target : Fighter
        Who has to answer.
    chosen : tuple
        The qualified id and definition of the move.
    events : list of Event
        Accumulator.
    """
    qualified, move = chosen
    ease = 1.0 + FAMILIARITY_WINDOW * target.familiarity_with(
        attacker.combatant.profile
    )
    # The player's own time-pressure setting divides into the same ease that
    # familiarity multiplies, so "I want more time" and "I have fought trolls
    # before" widen the same door rather than two.
    ease /= max(context.state.time_pressure, MIN_TIME_PRESSURE)
    tired = _is_tired(context, attacker)
    windup = round(move.windup_ms * TIRED_WINDUP) if tired else move.windup_ms
    if target.has_state(HASTENED):
        ease *= HASTENED_SPEED
    window = resolution.window_ms(windup, target.stat("speed"), ease)
    clear = _is_clear(context, fight, attacker, target)
    fight.tell = PendingTell(
        attacker=attacker.actor,
        defender=target.actor,
        move=qualified,
        feint=move.feint,
        clear=clear,
        window_ms=window,
    )
    events.append(
        CombatTell(
            combat=fight.id,
            attacker=attacker.actor,
            defender=target.actor,
            move=qualified,
            type=move.type if clear else "",
            text=_with_tiredness(_tell_text(move, clear, context), attacker, tired),
            window_ms=window,
            clear=clear,
            distance=_distance(attacker, target),
        )
    )


def _advance_meters(
    fight: CombatState, roster: dict[str, Fighter], *, skip: str
) -> Combatant | None:
    """Fill every meter until one is ready, and return whoever is readiest.

    Parameters
    ----------
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    skip : str
        An instance id to leave out of the race — the player, who answers
        rather than acts.

    Returns
    -------
    Combatant or None
        The combatant who acts, or None when nobody is left to.
    """
    standing = [
        c
        for c in fight.combatants
        if not c.defeated and not c.routed and c.actor != skip
    ]
    if not standing:
        return None
    # A fighter with no speed still gets a turn, eventually. Otherwise content
    # that forgot to give a wolf a `speed` stat would hang the fight.
    rates = {
        c.actor: max(roster[c.actor].stat("speed"), MIN_SPEED)
        / METER_SCALE
        * (HASTENED_SPEED if roster[c.actor].has_state(HASTENED) else 1.0)
        for c in standing
    }
    for _beat in range(MAX_BEATS):
        ready = [c for c in standing if c.meter >= 1.0]
        if ready:
            # Readiest first; ties break by roster order, which is stable and
            # therefore replayable.
            acting = max(ready, key=lambda c: (c.meter, -standing.index(c)))
            acting.meter -= 1.0
            return acting
        for combatant in standing:
            combatant.meter += rates[combatant.actor]
    return None  # pragma: no cover — unreachable while MIN_SPEED is positive


def _target(
    fight: CombatState, roster: dict[str, Fighter], acting: Combatant, player: str
) -> Fighter | None:
    """Who an acting combatant swings at.

    An enemy goes for the player while the player is standing. A fight where
    the wolves prefer your escort is a fight the player watches rather than
    fights, and watching is not what any of this is for.

    Parameters
    ----------
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    acting : Combatant
        Whoever is acting.
    player : str
        The protagonist's instance id.

    Returns
    -------
    Fighter or None
        The target, or None when the other side is empty.
    """
    other = "enemy" if acting.side == "player" else "player"
    candidates = fight.standing(other)
    if not candidates:
        return None
    if other == "player":
        chosen = next((c for c in candidates if c.actor == player), candidates[0])
    else:
        # An order the player paid an exchange for is what allies act on.
        chosen = next((c for c in candidates if c.actor == fight.focus), candidates[0])
    return roster[chosen.actor]


def _choose_move(
    context: RuleContext, fight: CombatState, attacker: Fighter
) -> tuple[str, Move] | None:
    """Pick the next move out of the attacker's patterns, or feint instead.

    Patterns are played to the end before another is drawn, which is the whole
    of what makes an enemy learnable: it really does like to swing twice high
    and then go low.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight, for its random stream.
    attacker : Fighter
        Who is acting.

    Returns
    -------
    tuple or None
        The qualified id and the move, or None when it has no attack.
    """
    if not attacker.attacks:
        return None
    stream = context.state.rng.stream(f"combat.{fight.id}")
    profile = attacker.profile

    if profile is not None and stream.chance(profile.feint_chance):
        feints = [pair for pair in attacker.attacks if pair[1].feint]
        if feints:
            return stream.choice(feints)

    combatant = attacker.combatant
    if combatant.pattern_step >= len(combatant.pattern):
        combatant.pattern = _draw_pattern(context, profile, attacker, stream)
        combatant.pattern_step = 0
    if not combatant.pattern:
        return stream.choice(attacker.attacks)

    reference = combatant.pattern[combatant.pattern_step]
    combatant.pattern_step += 1
    for qualified, move in attacker.attacks:
        if qualified == reference:
            return qualified, move
    return stream.choice(attacker.attacks)  # pragma: no cover — validation forbids it


def _draw_pattern(
    context: RuleContext,
    profile: CombatProfile | None,
    attacker: Fighter,
    stream: RandomStream,
) -> tuple[str, ...]:
    """Draw the next sequence a fighter will play.

    Parameters
    ----------
    context : RuleContext
        The playthrough, for the patterns' own conditions.
    profile : CombatProfile or None
        The profile whose patterns to draw from.
    attacker : Fighter
        Who is fighting, for resolving the pattern's references.
    stream : RandomStream
        This fight's stream.

    Returns
    -------
    tuple of str
        Qualified move ids, or empty when the profile has no eligible pattern
        and moves should be drawn at random instead.
    """
    if profile is None:
        return ()
    eligible = [
        pattern
        for pattern in profile.patterns
        if pattern.weight > 0 and all_hold(pattern.when, context)
    ]
    if not eligible:
        return ()
    chosen = stream.weighted([(pattern, pattern.weight) for pattern in eligible])
    known = {move.id: qualified for qualified, move in attacker.attacks}
    resolved: list[str] = []
    for reference in chosen.sequence:
        local = reference.split(":")[-1]
        if local in known:
            resolved.append(known[local])
    return tuple(resolved)


def _is_clear(
    context: RuleContext, fight: CombatState, attacker: Fighter, defender: Fighter
) -> bool:
    """Whether a telegraph was legible enough to name what is coming.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight, for its stream and its mode.
    attacker : Fighter
        Who is winding up.
    defender : Fighter
        Who is reading it.

    Returns
    -------
    bool
        Whether the move's type is shown.
    """
    profile = attacker.profile
    clarity = 1.0 if profile is None else profile.tell_clarity
    if fight.mode == "tactical":
        # No clock is running, so the reading has to carry more of the weight.
        clarity *= TACTICAL_CLARITY
    known = defender.familiarity_with(attacker.combatant.profile)
    clarity += (1.0 - clarity) * known * FAMILIARITY_CLARITY
    return context.state.rng.stream(f"combat.{fight.id}").chance(clarity)


def _tell_text(move: Move, clear: bool, context: RuleContext) -> str:
    """The prose a telegraph is shown as.

    Parameters
    ----------
    move : Move
        The move being played.
    clear : bool
        Whether it was read legibly.
    context : RuleContext
        The playthrough, for conditional tells.

    Returns
    -------
    str
        What the player reads.
    """
    lines = move.tell if clear else (move.vague_tell or move.tell)
    for line in lines or ():
        if all_hold(line.when, context):
            return line.text
    return ""


def _catch_breath(context: RuleContext, fighter: Fighter, events: list[Event]) -> None:
    """Spend a beat recovering rather than swinging.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fighter : Fighter
        Who is recovering.
    events : list of Event
        Accumulator.
    """
    effort = context.game.rules.effort_pool
    _move_pool(fighter, effort, _share(fighter, effort, RECOVER_REGEN), None, events)


def _stop_for_breath(
    context: RuleContext, fighter: Fighter, events: list[Event]
) -> None:
    """Catch its breath, out loud: the beat a winded fighter spends.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fighter : Fighter
        Who is recovering.
    events : list of Event
        Accumulator.
    """
    _catch_breath(context, fighter, events)
    line = _news_of_wind(fighter)
    if line is not None:
        events.append(Narrated(line, pause=False))


def _news_of_wind(fighter: Fighter) -> str | None:
    """What to say about a fighter that has run out of wind, once a stretch.

    Running out of wind is news the first beat it happens and noise on every
    beat the fighter then spends recovering, so the line is told once.
    The mark is cleared in `_pay_for_attack`, when the fighter swings while
    back above `TIRED_BELOW`; the next winded stretch says it again. A foe
    that scrapes together a swing while still tired and is winded again has
    not recovered, so it is not news a second time, and one that never
    climbs back above the line says it once per fight.

    Parameters
    ----------
    fighter : Fighter
        Who has run out of wind. Its combatant's `winded_said` is updated.

    Returns
    -------
    str or None
        `_winded_line`, or None when it has already been told this stretch.
    """
    combatant = fighter.combatant
    if combatant.winded_said:
        return None
    combatant.winded_said = True
    return _winded_line(fighter)


def _winded_line(fighter: Fighter) -> str:
    """What is said when a fighter stops to catch its breath.

    Parameters
    ----------
    fighter : Fighter
        Who has run out of wind.

    Returns
    -------
    str
        The profile's `windedText`, or a plain fallback.
    """
    authored = None if fighter.profile is None else fighter.profile.winded_text
    return authored or f"{fighter.name} stops to catch its breath."


def _needed(context: RuleContext, attacker: Fighter, move: Move) -> float:
    """What an attacker must have in hand to throw a move.

    Capped at its pool's ceiling, so a move dearer than a fighter could ever
    hold is a move it can throw at full strength rather than one it can never
    throw at all.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    attacker : Fighter
        Who is throwing it.
    move : Move
        The move.

    Returns
    -------
    float
        The cost, 0 for a fighter that has no effort pool to spend.
    """
    ceiling = attacker.pool_max(context.game.rules.effort_pool)
    return min(move.cost, ceiling) if ceiling > 0 else 0.0


def _can_afford(context: RuleContext, attacker: Fighter, move: Move) -> bool:
    """Whether an attacker has the wind for a move.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    attacker : Fighter
        Who is throwing it.
    move : Move
        The move.

    Returns
    -------
    bool
        Whether its effort covers the cost.
    """
    effort = context.game.rules.effort_pool
    return attacker.pool(effort) >= _needed(context, attacker, move)


def _pay_for_attack(
    context: RuleContext, attacker: Fighter, move: Move, events: list[Event]
) -> None:
    """Charge an attacker for the move it is throwing, and let it breathe.

    The same two halves a defender's exchange has: the move's `cost` out, and
    `PASSIVE_REGEN` back in, so an attacker drains gradually rather than
    falling off a cliff. A fighter with no effort pool pays and regains
    nothing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    attacker : Fighter
        Who is throwing it.
    move : Move
        The move.
    events : list of Event
        Accumulator.
    """
    if not _is_tired(context, attacker):
        # It has got its wind back, not merely scraped together one swing.
        attacker.combatant.winded_said = False
    effort = context.game.rules.effort_pool
    if attacker.pool_max(effort) <= 0:
        return
    delta = _share(attacker, effort, PASSIVE_REGEN) - _needed(context, attacker, move)
    _move_pool(attacker, effort, delta, None, events)


def _put_back(
    attacker: Fighter, before_pattern: tuple[str, ...], before_step: int
) -> None:
    """Hand a drawn move back, so it is the one that comes next.

    A move from a pattern advanced `pattern_step`, or, when the pattern had
    run out, replaced the pattern and advanced the new one. Either way
    stepping back one is what makes the same move the next one drawn, without
    drawing a fresh pattern (and a fresh random number) in its place. A move
    that never touched the pattern, a feint or a random draw, has nothing to
    give back.

    Parameters
    ----------
    attacker : Fighter
        Who drew it. Mutated in place, on its `Combatant`.
    before_pattern : tuple of str
        The pattern before the draw.
    before_step : int
        The step before the draw.
    """
    combatant = attacker.combatant
    if combatant.pattern != before_pattern or combatant.pattern_step != before_step:
        combatant.pattern_step = max(0, combatant.pattern_step - 1)


def _is_tired(context: RuleContext, fighter: Fighter) -> bool:
    """Whether a fighter is flagging: below `TIRED_BELOW` of its effort pool.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fighter : Fighter
        Who to look at.

    Returns
    -------
    bool
        False for a fighter with no effort pool.
    """
    effort = context.game.rules.effort_pool
    ceiling = fighter.pool_max(effort)
    return ceiling > 0 and fighter.pool(effort) / ceiling < TIRED_BELOW


def _is_winded(context: RuleContext, fighter: Fighter) -> bool:
    """Whether a fighter cannot afford even its cheapest attack.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fighter : Fighter
        Who to look at.

    Returns
    -------
    bool
        False for a fighter with no attacks or no effort pool.
    """
    if not fighter.attacks:
        return False
    effort = context.game.rules.effort_pool
    cheapest = min(_needed(context, fighter, move) for _q, move in fighter.attacks)
    return fighter.pool(effort) < cheapest


def _with_tiredness(text: str, attacker: Fighter, tired: bool) -> str:
    """Add a tired fighter's own hint to the end of its tell, once.

    The hint is told on the first tell of each tired stretch only: the
    slower windup carries on for the whole stretch, but the line saying so
    would just repeat. Getting its breath back clears the mark.

    Parameters
    ----------
    text : str
        The tell as authored.
    attacker : Fighter
        Who is winding up. Its combatant's `tired_said` is updated.
    tired : bool
        Whether it is flagging.

    Returns
    -------
    str
        The tell, with the profile's `tiredText` after it when there is one
        and it has not been said this stretch.
    """
    combatant = attacker.combatant
    if not tired:
        combatant.tired_said = False
        return text
    hint = None if attacker.profile is None else attacker.profile.tired_text
    if not hint or combatant.tired_said:
        return text
    combatant.tired_said = True
    return f"{text} {hint}" if text else hint


def _offer_responses(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    target: Fighter,
    events: list[Event],
) -> None:
    """Ask the player to answer the move that was just telegraphed.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    target : Fighter
        The player's fighter.
    events : list of Event
        Accumulator.
    """
    offered = labelled(target, fight, context)
    costs = _costs(target, offered, context)
    events.append(_offer(context, fight, roster, target, offered, costs))


def _offer(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    target: Fighter,
    options: tuple[tuple[str, str], ...],
    costs: tuple[tuple[float, float], ...],
    *,
    opening: bool = False,
) -> ResponseOffered:
    """The `combat.responses` event for the player's current options.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    target : Fighter
        The player's fighter.
    options : tuple of tuple
        Response and label.
    costs : tuple of tuple
        `(cost, regain)` per option.
    opening : bool
        Whether this is a winded enemy's opening rather than an answer.

    Returns
    -------
    ResponseOffered
        The event.
    """
    effort = context.game.rules.effort_pool
    span = target.weapon_range
    foes = []
    for combatant in fight.standing("enemy"):
        foe = roster[combatant.actor]
        ceiling = foe.pool_max(effort)
        share = round(foe.pool(effort) / ceiling, 2) if ceiling > 0 else 1.0
        foes.append(
            (foe.actor, share, _is_tired(context, foe), _is_winded(context, foe))
        )
    return ResponseOffered(
        combat=fight.id,
        options=options,
        stamina=round(target.pool(effort), 2),
        stamina_max=round(target.pool_max(effort), 2),
        costs=costs,
        momentum=resolution.multiplier(target.combatant.momentum),
        streak=target.combatant.streak,
        weapon_range=(span.min, span.max, span.sweet_min, span.sweet_max),
        foes=tuple(foes),
        opening=opening,
    )


def _offer_opening(
    context: RuleContext,
    fight: CombatState,
    attacker: Fighter,
    target: Fighter,
    line: str,
    events: list[Event],
) -> None:
    """Give the player the beat a winded enemy has left open.

    No clock, in any mode: it is a decision, not a reflex. The line saying so
    rides on the tell, where a front-end already shows prose.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    attacker : Fighter
        The winded enemy.
    target : Fighter
        The player's fighter.
    line : str
        What to say about it.
    events : list of Event
        Accumulator.
    """
    fight.tell = PendingTell(
        attacker=attacker.actor, defender=target.actor, move="", opening=True
    )
    events.append(
        CombatTell(
            combat=fight.id,
            attacker=attacker.actor,
            defender=target.actor,
            move="",
            text=line,
            window_ms=0,
            clear=True,
            distance=_distance(attacker, target),
            opening=True,
        )
    )
    effort = context.game.rules.effort_pool
    regain = round(_share(target, effort, RECOVER_REGEN), 2)
    roster = _roster(fight, context)
    events.append(
        _offer(
            context,
            fight,
            roster,
            roster[target.actor],
            ((PRESS, "Press the attack"), (RECOVER, "Catch your breath")),
            ((0.0, 0.0), (0.0, regain)),
            opening=True,
        )
    )


def _auto_opening(
    context: RuleContext,
    fight: CombatState,
    roster: dict[str, Fighter],
    attacker: Fighter,
    target: Fighter,
    events: list[Event],
) -> None:
    """Play the player's side of an opening, in `auto` mode.

    It presses unless it is itself winded (below its cheapest defense), in
    which case it takes the breather.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    roster : dict
        Instance id to fighter.
    attacker : Fighter
        The winded enemy.
    target : Fighter
        The player's fighter.
    events : list of Event
        Accumulator.
    """
    effort = context.game.rules.effort_pool
    cheapest = min((move.cost for _q, move in target.defenses), default=0.0)
    response = PRESS if target.pool(effort) >= cheapest else RECOVER
    tell = PendingTell(
        attacker=attacker.actor, defender=target.actor, move="", opening=True
    )
    _take_opening(context, roster, tell, response, events)


def _take_opening(
    context: RuleContext,
    roster: dict[str, Fighter],
    tell: PendingTell,
    response: str,
    events: list[Event],
) -> None:
    """Resolve the player's answer to a winded enemy's opening.

    `press` is a free hit, dealt like a counter's opening (same damage,
    momentum multiplier, criticals and ammunition) except that no read was
    needed and nothing was taken. It counts as a correct read for the streak
    and the momentum ladder, because noticing the troll is out of breath is
    reading it; it teaches no weapon skill or familiarity, which are earned
    by answering an actual move. `recover` regains `RECOVER_REGEN` of the
    pool and takes no blow; the streak and momentum are left where they were.
    Either way the player also takes the ordinary `PASSIVE_REGEN`.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    roster : dict
        Instance id to fighter.
    tell : PendingTell
        The opening being answered.
    response : str
        `press` or `recover`.
    events : list of Event
        Accumulator.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    attacker = roster[tell.attacker]
    player = roster[tell.defender]
    stream = state.rng.stream(f"combat.{fight.id}")
    vital = context.game.rules.vital_pool
    effort = context.game.rules.effort_pool

    dealt, critical = 0.0, False
    if response == PRESS:
        # A bow is no use at two feet: step into the weapon's reach first, as
        # far as speed allows, the same footwork `auto` does when stuck.
        _close_distance(player, attacker, _auto_move(player, attacker))
        dealt, critical = _opening(context, player, attacker, None, stream)
        dealt = _soften(context, fight, attacker, dealt, events)
        _consume_ammo(player)
        gain = _share(player, effort, PASSIVE_REGEN)
        player.combatant.momentum = resolution.momentum_after(
            player.combatant.momentum, Outcome.COUNTER
        )
        player.combatant.streak += 1
    else:
        gain = _share(player, effort, RECOVER_REGEN) + _share(
            player, effort, PASSIVE_REGEN
        )

    if dealt:
        _move_pool(attacker, vital, -dealt, "your opening", events)
    _move_pool(player, effort, gain, None, events)
    if attacker.pool(vital) <= 0.0:
        attacker.combatant.defeated = True

    fight.exchange += 1
    _age_fight_scoped(context, fight, events)
    events.append(
        CombatResolved(
            combat=fight.id,
            exchange=fight.exchange,
            attacker=attacker.actor,
            defender=player.actor,
            move="",
            response=response,
            read="correct" if response == PRESS else "wrong",
            result="counter" if response == PRESS else "rest",
            precision=1.0 if response == PRESS else 0.0,
            damage_dealt=dealt,
            critical=critical,
            momentum=resolution.multiplier(player.combatant.momentum),
            stamina=round(player.pool(effort), 2),
            distance=_distance(attacker, player),
            opening=True,
        )
    )
    fight.tell = None


def _close_in(
    context: RuleContext,
    attacker: Fighter,
    target: Fighter,
    move: Move,
    events: list[Event],
) -> None:
    """Spend a meter turn moving instead of telegraphing something out of reach.

    Also the beat for a move that can reach but would land for less than
    `FOOTWORK_BELOW` of full effect — then it walks only as far as the sweet
    band's midpoint.

    Closes at full speed when too far to ever land, gives ground at full
    speed when already too close — a spear-wielder backing off a grappler is
    the same beat as a troll closing in, just the other sign.

    The footwork costs `MOVE_COST` outright, and an attacker that can't
    afford it doesn't move at all — it stops to catch its breath instead,
    the same beat (and the same line) as a fighter too winded to swing. A
    kiting archer eventually runs dry and has to stand, which is what bounds
    it rather than backpedaling for the length of the fight
    (docs/07-combat.md § Range).

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    attacker : Fighter
        Who is moving. Mutated in place, via `_close_distance`.
    target : Fighter
        Who it is moving relative to.
    move : Move
        What it was trying to use, for the band it's moving toward.
    events : list of Event
        Accumulator.
    """
    span = move.range or UNARMED_RANGE
    midpoint = (span.sweet_min + span.sweet_max) / 2.0
    gap = _distance(target, attacker)
    closing = gap > midpoint
    # Reachable-but-weak footwork stops at the midpoint rather than at full
    # speed, so a short step cannot overshoot into the weak band on the far
    # side and oscillate.
    ask = abs(gap - midpoint) if _reachable(span, gap) else float("inf")

    effort = context.game.rules.effort_pool
    cost = _share(attacker, effort, MOVE_COST)
    if attacker.pool(effort) < cost:
        _stop_for_breath(context, attacker, events)
        return

    _close_distance(attacker, target, ask if closing else -ask)
    _move_pool(attacker, effort, -cost, None, events)
    verb = "closes the distance" if closing else "gives ground"
    events.append(Narrated(f"{attacker.name} {verb}.", pause=False))


# ── Auto mode ─────────────────────────────────────────────────────────────────


def _run_auto(context: RuleContext, events: list[Event]) -> None:
    """Play the player's side too, until the fight ends.

    This is the retained dice-and-stats resolution from ADR-0006, and it earns
    its place twice: it is the stats-only baseline the real system is balanced
    against, and it is what lets a golden replay test cover a whole fight
    without a hundred recorded keystrokes.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    while fight.outcome is None:
        _next_tell(context, events)
        if fight.outcome is not None:
            return
        tell = fight.tell
        if tell is None:  # pragma: no cover — `_next_tell` always leaves one
            break
        roster = _roster(fight, context)
        attacker = roster[tell.attacker]
        defender = roster[tell.defender]
        response, elapsed, move_by = _auto_answer(
            context, fight, attacker, defender, tell
        )
        applied = _close_distance(defender, attacker, move_by) if move_by else 0.0
        _resolve(context, roster, tell, response, elapsed, events, move_by=applied)
        if _settled(context, events):
            return


def _auto_answer(
    context: RuleContext,
    fight: CombatState,
    attacker: Fighter,
    defender: Fighter,
    tell: PendingTell,
) -> tuple[str, int | None, float]:
    """Decide what an engine-played fighter does about a telegraphed move.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight, for its stream.
    attacker : Fighter
        Who is throwing the move, for the defender's own movement policy.
    defender : Fighter
        Who is answering.
    tell : PendingTell
        The move.

    Returns
    -------
    tuple
        The response, an elapsed time in milliseconds, and a `moveBy`
        request — 0.0 when the defender's own weapon already reaches.
    """
    stream = context.state.rng.stream(f"combat.{fight.id}")
    move = _move(context, tell.move)
    available = responses_for(defender, fight)
    answers = [name for name in available if name in move.counters]
    others = [name for name in available if name not in move.counters and name != FLEE]

    speed = defender.stat("speed")
    facing = fight.find(tell.attacker)
    known = defender.familiarity_with(facing.profile if facing else None)
    reads = min(0.95, max(0.05, AUTO_READ_BASE + speed * AUTO_READ_SPEED + known * 0.1))
    if answers and stream.chance(reads):
        response = answers[0]
    elif others:
        response = stream.choice(others)
    elif answers:
        response = answers[0]
    else:
        response = RECOVER

    aim = min(
        1.0, max(0.0, AUTO_PRECISION_BASE + (speed - 50.0) * AUTO_PRECISION_SPEED)
    )
    ideal = (3 * tell.window_ms) // 4
    drift = int(round((1.0 - aim) * tell.window_ms * 0.5 * (stream.fraction() * 2 - 1)))

    move_by = _auto_move(defender, attacker)
    return response, max(0, resolution.quantize(ideal + drift)), move_by


def _auto_move(mover: Fighter, anchor: Fighter) -> float:
    """How an engine-played fighter adjusts distance for its own weapon.

    Only acts when `mover`'s own `weapon_range` can't reach `anchor` at all
    — `auto` is a stats-only baseline, not an optimizer chasing the sweet
    spot every exchange, so it corrects a genuinely stuck position and
    nothing subtler (docs/07-combat.md § Range).

    Parameters
    ----------
    mover : Fighter
        Who might move — typically the defender, correcting for `strike`.
    anchor : Fighter
        Who it's positioned relative to.

    Returns
    -------
    float
        A `moveBy` request, `float("inf")`/`-inf` when it needs to act, or
        `0.0` when already reachable.
    """
    span = mover.weapon_range
    distance = _distance(anchor, mover)
    if _reachable(span, distance):
        return 0.0
    midpoint = (span.sweet_min + span.sweet_max) / 2.0
    return float("inf") if distance > midpoint else float("-inf")


# ── Bookkeeping ───────────────────────────────────────────────────────────────


def responses_for(
    fighter: Fighter, fight: CombatState, context: RuleContext | None = None
) -> tuple[str, ...]:
    """Everything a fighter may answer with right now.

    Parameters
    ----------
    fighter : Fighter
        Who is answering.
    fight : CombatState
        The fight, for whether fleeing is allowed.
    context : RuleContext or None
        The playthrough. Needed only to offer what the player is carrying;
        without it the pack is left out, which is what every caller that only
        wants to check a defense wants.

    Returns
    -------
    tuple of str
        Defense types, then `recover`, then `flee`, `focus` and any usable
        item, where each would mean something. The order is presentation
        order, and it is the engine's rather than a front-end's so that a
        terminal and a browser bind the same keys to the same things.
    """
    options = [*fighter.responses, RECOVER]
    if fighter.combatant.side != "player":
        return tuple(options)

    if fight.can_flee:
        options.append(FLEE)
    allies = [c for c in fight.standing("player") if c.actor != fighter.actor]
    if allies and len(fight.standing("enemy")) > 1:
        options.append(FOCUS)
    if context is not None:
        from mace.engine.step import equippable, usable, worn  # noqa: PLC0415

        options.extend(f"{USE}:{item_id}" for item_id, _found in usable(context))
        options.extend(f"{EQUIP}:{item_id}" for item_id, _found in equippable(context))
        options.extend(f"{UNEQUIP}:{item_id}" for item_id, _found in worn(context))
    return tuple(options)


def labelled(
    fighter: Fighter, fight: CombatState, context: RuleContext
) -> tuple[tuple[str, str], ...]:
    """The offered responses, each with what to call it.

    Parameters
    ----------
    fighter : Fighter
        Who is answering.
    fight : CombatState
        The fight.
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of tuple
        Response and label, in presentation order.
    """
    from mace.engine.step import (  # noqa: PLC0415
        equippable,
        is_weapon,
        usable,
        worn,
    )

    names = {f"{USE}:{item_id}": found.name for item_id, found in usable(context)}
    names.update(
        {
            f"{EQUIP}:{item_id}": (
                f"Wield {found.name}" if is_weapon(found) else f"Put on {found.name}"
            )
            for item_id, found in equippable(context)
        }
    )
    names.update(
        {
            f"{UNEQUIP}:{item_id}": f"Take off {found.name}"
            for item_id, found in worn(context)
        }
    )
    return tuple(
        (response, names.get(response, response))
        for response in responses_for(fighter, fight, context)
    )


def _costs(
    fighter: Fighter,
    offered: tuple[tuple[str, str], ...],
    context: RuleContext,
) -> tuple[tuple[float, float], ...]:
    """What each offered response spends and gives back, for the event.

    Parameters
    ----------
    fighter : Fighter
        Who is answering.
    offered : tuple of tuple
        Response and label, as `labelled` returned them.
    context : RuleContext
        The playthrough.

    Returns
    -------
    tuple of tuple
        `(cost, regain)` per response, in the same order. Display only: the
        resolution reads the defense itself.
    """
    effort = context.game.rules.effort_pool
    found: list[tuple[float, float]] = []
    for response, _label in offered:
        chosen = fighter.defense(response)
        cost = chosen[1].cost if chosen is not None else 0.0
        regain = _share(fighter, effort, RECOVER_REGEN) if response == RECOVER else 0.0
        found.append((cost, round(regain, 2)))
    return tuple(found)


def _settled(context: RuleContext, events: list[Event]) -> bool:
    """End the fight if one side has stopped standing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.

    Returns
    -------
    bool
        Whether the fight is over.
    """
    state = context.state
    fight = state.combat
    assert fight is not None
    _rout(context, fight, events)

    if fight.exchange >= MAX_EXCHANGES:
        # Content that cannot hurt anybody would otherwise go round for ever.
        # A draw counts as getting away: nobody won, and the world moves on.
        _end(context, "fled", events)
        return True
    if not fight.standing("player"):
        _end(context, "lost", events)
        return True
    if not fight.standing("enemy"):
        _end(context, "won", events)
        return True
    return False


def _rout(context: RuleContext, fight: CombatState, events: list[Event]) -> None:
    """Let an enemy that has had enough leave, and say so.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    fight : CombatState
        The fight.
    events : list of Event
        Accumulator. One `combat.routed` per foe that breaks, in combatant
        order; a routed foe is skipped on every later pass, so it is said
        exactly once.
    """
    vital = context.game.rules.vital_pool
    cache: dict[str, Entity] = {}
    for combatant in fight.combatants:
        if combatant.side != "enemy" or combatant.defeated or combatant.routed:
            continue
        fighter = fighter_for(combatant, context, cache=cache)
        threshold = 0.0 if fighter.profile is None else fighter.profile.flee_threshold
        ceiling = fighter.pool_max(vital)
        if threshold > 0 and ceiling > 0 and fighter.pool(vital) / ceiling < threshold:
            combatant.routed = True
            events.append(
                CombatRouted(
                    combat=fight.id,
                    actor=combatant.actor,
                    name=fighter.name,
                    text=(
                        (fighter.profile.rout_text or None) if fighter.profile else None
                    ),
                )
            )


def _roster(fight: CombatState, context: RuleContext) -> dict[str, Fighter]:
    """Resolve every combatant against content, for one exchange.

    Rebuilt rather than cached: a fighter who drops a sword has different
    answers on the next exchange, and a cached roster would be lying.

    Parameters
    ----------
    fight : CombatState
        The fight.
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Instance id to fighter.
    """
    cache: dict[str, Entity] = {}
    return {
        combatant.actor: fighter_for(combatant, context, cache=cache)
        for combatant in fight.combatants
    }


def _share(fighter: Fighter, pool: str, fraction: float) -> float:
    """A fraction of a pool's ceiling, so costs scale with the fighter.

    Parameters
    ----------
    fighter : Fighter
        Whose pool.
    pool : str
        Which pool.
    fraction : float
        The share.

    Returns
    -------
    float
        The amount.
    """
    return round(fighter.pool_max(pool) * fraction, 3)


def _allies(context: RuleContext) -> list[EntityState]:
    """The entities travelling with the player, in a stable order.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of EntityState
        Allies, by instance id.
    """
    return [
        entity for _key, entity in sorted(context.state.entities.items()) if entity.ally
    ]


def _profile_of(entity: EntityState, context: RuleContext) -> str | None:
    """The qualified combat profile an entity fights on.

    Parameters
    ----------
    entity : EntityState
        The instance.
    context : RuleContext
        The playthrough.

    Returns
    -------
    str or None
        The qualified profile id, or None when it has none.
    """
    definition = context.definition(entity)
    if definition.combat is None:
        return None
    home = split(entity.definition)[0] or context.state.pack
    try:
        return context.library.resolve(
            definition.combat.profile, "combatProfiles", within=home
        )
    except ContentError:
        # Validation catches a dangling profile before play, so reaching one
        # here means content moved under a save. The fighter simply has no
        # profile, which is a worse fight rather than a broken one.
        return None


def _move(context: RuleContext, qualified: str) -> Move:
    """Look a move up by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    qualified : str
        The qualified id.

    Returns
    -------
    Move
        The move.
    """
    pack_id, local_id = split(qualified)
    assert pack_id is not None
    return context.library.pack(pack_id).moves[local_id]
