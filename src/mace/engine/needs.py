"""Hunger and thirst: needs that rise with the clock and fall by an act.

A castaway who needn't eat or drink isn't really a castaway. Each need is a
number from 0 to 100 on the protagonist (`EntityState.needs`), present only for
the needs a game lists in `rules.survival`. It rises with every tick of world
time, whatever the player is doing, so a long road costs what it is long. From
band 2 it applies the rule's `modify` list as modifiers; from band 3 it takes
a share of the vital pool each tick. Relief is the `adjustNeed` effect.

Nothing here is random, and nothing here reads anything but the content and the
state, so the same log gives the same hunger.

See docs/05-world-simulation.md § Hunger and thirst.
"""

from __future__ import annotations

from mace.engine.context import RuleContext
from mace.engine.events import Event, NeedChanged, StatChanged
from mace.engine.state import EntityState, Modifier
from mace.model.game import GameRules, NeedRule

__all__ = [
    "NEEDS",
    "adjust",
    "band_of",
    "effort_ceiling",
    "modifier_source",
    "rule_for",
    "starting",
    "tick",
]

#: The needs, in the order they are shown and applied.
NEEDS: tuple[str, ...] = ("hunger", "thirst")

#: The most a need can stand at.
FULL = 100.0


def rule_for(rules: GameRules, need: str) -> NeedRule:
    """The game's rule for one need.

    Parameters
    ----------
    rules : GameRules
        The game's rules.
    need : str
        `hunger` or `thirst`.

    Returns
    -------
    NeedRule
        The authored rule, or its defaults.
    """
    return rules.thirst if need == "thirst" else rules.hunger


def modifier_source(need: str) -> str:
    """The `source` a need's modifiers carry, so they can be dropped whole.

    Parameters
    ----------
    need : str
        `hunger` or `thirst`.

    Returns
    -------
    str
        `need:hunger`.
    """
    return f"need:{need}"


def band_of(rule: NeedRule, value: float) -> int:
    """Which band a need's value is in.

    Parameters
    ----------
    rule : NeedRule
        The need's rule, for its `bands`.
    value : float
        The need, 0 to 100.

    Returns
    -------
    int
        0 below `bands[0]`, then 1, 2 and 3 from each edge.
    """
    return sum(1 for edge in rule.bands if value >= edge)


def starting(rules: GameRules) -> dict[str, float]:
    """Where each need the game turns on stands when the game opens.

    Parameters
    ----------
    rules : GameRules
        The game's rules.

    Returns
    -------
    dict
        Need to its `start`, for each need in `survival`; empty for none.
    """
    return {
        need: min(FULL, rule_for(rules, need).start)
        for need in NEEDS
        if need in rules.survival
    }


def tick(context: RuleContext, events: list[Event], ticks: int) -> None:
    """Let the needs rise, rebuild their modifiers and take their toll.

    Called from `environment.apply` on every pass, with or without ticks, so a
    meal lifts the modifiers in the action that ate it.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    ticks : int
        How many ticks of world time have just gone by; may be zero.
    """
    player = context.state.protagonist
    clock = context.clock
    for need in NEEDS:
        if need not in player.needs:
            continue
        rule = rule_for(context.game.rules, need)
        before = player.needs[need]
        band_before = band_of(rule, before)
        if ticks:
            rise = rule.per_day * clock.minutes_per_tick / 1440 * ticks
            player.needs[need] = min(FULL, before + rise)
        band = band_of(rule, player.needs[need])
        _modifiers(player, need, rule, band)
        if band != band_before:
            events.append(NeedChanged(need=need, band=band, from_band=band_before))
        _cap_effort(context, events, rule, band)
        if ticks and band >= 3:
            _harm(context, events, need, rule, ticks)


def _modifiers(player: EntityState, need: str, rule: NeedRule, band: int) -> None:
    """Drop a need's modifiers and, from band 2, put them back.

    Parameters
    ----------
    player : EntityState
        The protagonist.
    need : str
        Which need.
    rule : NeedRule
        Its rule.
    band : int
        Where it stands.
    """
    source = modifier_source(need)
    player.modifiers = [one for one in player.modifiers if one.source != source]
    if band < 2:
        return
    for change in rule.modify:
        player.modifiers.append(
            Modifier(
                stat=change.stat,
                add=change.add or 0.0,
                mult=change.mult if change.mult is not None else 1.0,
                label=rule.say,
                source=source,
            )
        )


def effort_ceiling(
    context: RuleContext, stat: str, high: float, player: EntityState | None = None
) -> float:
    """The most a gain may raise a stat to, with the needs' caps in force.

    Only the effort pool is ever capped. Used where a pool is raised (a rest's
    refill, `adjustStat`) so the gain stops at the ceiling instead of landing
    and being taken back as a second line; it never lowers anything, which is
    `_cap_effort`'s job.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    stat : str
        The stat being raised.
    high : float
        Its ordinary ceiling.
    player : EntityState or None
        Whose stat it is; only the protagonist is capped. None means the
        protagonist.

    Returns
    -------
    float
        `high`, or the lowest cap from any need in band 2 or worse.
    """
    state = context.state
    if stat != context.game.rules.effort_pool:
        return high
    if player is not None and player is not state.protagonist:
        return high
    ceiling = high
    for need in NEEDS:
        value = state.protagonist.needs.get(need)
        if value is None:
            continue
        rule = rule_for(context.game.rules, need)
        band = band_of(rule, value)
        if band >= 2:
            ceiling = min(ceiling, rule.effort_cap[band - 2] * high)
    return ceiling


def _cap_effort(
    context: RuleContext, events: list[Event], rule: NeedRule, band: int
) -> None:
    """Hold the effort pool down while a need is bad enough.

    Runs on every pass, so a meal that drops the band lifts the cap at once;
    the pool then refills only the usual ways.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    rule : NeedRule
        The need's rule.
    band : int
        Where it stands.
    """
    from mace.engine.stats import pool_bounds  # noqa: PLC0415

    if band < 2:
        return
    player = context.state.protagonist
    pool = context.game.rules.effort_pool
    before = player.pools.get(pool)
    if before is None:
        return
    _low, high = pool_bounds(context.definition(player), player, pool)
    after = min(before, rule.effort_cap[band - 2] * high)
    if after >= before:
        return
    player.pools[pool] = after
    events.append(
        StatChanged(
            actor=player.instance_id,
            stat=pool,
            delta=round(after - before, 3),
            value=round(after, 3),
            reason=rule.say,
        )
    )


def _harm(
    context: RuleContext,
    events: list[Event],
    need: str,
    rule: NeedRule,
    ticks: int,
) -> None:
    """Take a share of the vital pool's max for each tick spent in band 3.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    need : str
        Which need (for the log only).
    rule : NeedRule
        Its rule.
    ticks : int
        How many ticks to charge.
    """
    from mace.engine.stats import pool_bounds  # noqa: PLC0415

    if rule.harm <= 0:
        return
    player = context.state.protagonist
    pool = context.game.rules.vital_pool
    before = player.pools.get(pool)
    if before is None:
        return
    _low, high = pool_bounds(context.definition(player), player, pool)
    per_tick = rule.harm * high / context.clock.ticks_per_day
    line = rule.linger_below * high
    after = before
    for _ in range(ticks):
        if after <= line:
            after = max(0.0, after - per_tick * rule.linger)
        else:
            # A full-rate tick stops at the line; the rest of it is not applied
            # at full rate, so a large `harm` cannot skip the slow phase.
            after = max(line, after - per_tick)
    player.pools[pool] = after
    events.append(
        StatChanged(
            actor=player.instance_id,
            stat=pool,
            delta=round(after - before, 3),
            value=round(after, 3),
            reason=rule.say,
        )
    )


def adjust(
    context: RuleContext,
    events: list[Event],
    need: str,
    delta: float,
    reason: str | None = None,
) -> None:
    """Move a need by an amount, clamped, and report a change of band.

    Does nothing, and says nothing, for a need the game has not turned on.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    events : list of Event
        Accumulator.
    need : str
        `hunger` or `thirst`.
    delta : float
        Negative relieves, positive worsens.
    reason : str or None
        What did it.
    """
    player = context.state.protagonist
    if need not in player.needs:
        return
    rule = rule_for(context.game.rules, need)
    before = player.needs[need]
    player.needs[need] = min(FULL, max(0.0, before + delta))
    band_before = band_of(rule, before)
    band = band_of(rule, player.needs[need])
    if band != band_before:
        events.append(
            NeedChanged(need=need, band=band, from_band=band_before, reason=reason)
        )
