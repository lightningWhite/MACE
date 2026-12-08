"""Flows for the collections that had none: goods, markets, calendars, events.

Kept apart from `flows` only because that module is already long. Nothing here
is different in kind — every flow is data, and everything an author writes is
reached through the same field types. Where a model field is shaped in a way a
form cannot address (a mapping, or a list inside a list) the field type does
the translation (`Repeat(key=...)`, `SeasonRows`), so the content models are
exactly what they were.
"""

from __future__ import annotations

from mace.wizard.fields import (
    Bool,
    ConditionBuilder,
    EffectBuilder,
    Fixed,
    Lines,
    MultiSelect,
    Number,
    Repeat,
    SeasonRows,
    Select,
    Text,
)
from mace.wizard.flow import Flow, Step
from mace.wizard.query import Distinct, Query

__all__ = ["EXTRA_FLOWS", "extends_step"]


def extends_step(collection: str, flow_id: str, noun: str) -> Step:
    """The "is it a version of something else" step collections share.

    Parameters
    ----------
    collection : str
        The collection, which is also what it may extend.
    flow_id : str
        The flow's id, for the step's own.
    noun : str
        What one is called.

    Returns
    -------
    Step
        The step.
    """
    return Step(
        id=f"{flow_id}.extends",
        title=f"Is it a version of another {noun}?",
        binds=f"{collection}[{{id}}].extends",
        field=Select(options=Query(collection), optional=True),
        help=(
            "Inherits everything from the one you pick; whatever you write "
            "here replaces it. A list is replaced whole, not added to."
        ),
        optional=True,
    )


def _opt(
    sid: str,
    title: str,
    binds: str,
    field: object,
    help_: str = "",
    visible_when: tuple[str, object] | None = None,
) -> Step:
    """An optional step, written compactly.

    Parameters
    ----------
    sid, title, binds : str
        The step's id, question and binding.
    field : Field
        What kind of answer.
    help_ : str
        The help line.
    visible_when : tuple or None
        A sibling step's id and the value it must hold.

    Returns
    -------
    Step
        The step.
    """
    return Step(
        id=sid,
        title=title,
        binds=binds,
        field=field,  # type: ignore[arg-type]
        help=help_,
        optional=True,
        visible_when=visible_when,
    )


# ── Goods and markets ───────────────────────────────────────────────────────

SIZES = Fixed.of("hamlet", "village", "town", "city")

GOOD = Flow(
    id="good",
    noun="good",
    title="Something that is bought and sold",
    collection="goods",
    identity=("good.item",),
    steps=(
        Step(
            id="good.item",
            title="Which item is it the market behaviour of?",
            binds="goods[{id}].item",
            field=Select(
                options=Query("entities", where={"kind": "item"}),
                allow_create="entities",
            ),
            help=(
                "A good is not a second kind of bread: its name, weight and "
                "price anchor all live on the item."
            ),
        ),
        _opt(
            "good.category",
            "What class of good is it?",
            "goods[{id}].category",
            Text(placeholder="food", optional=True),
            "`food`, `metal`, `luxury`. A shock or a merchant can name a whole class.",
        ),
        _opt(
            "good.elasticity",
            "How hard does demand fall as the price rises?",
            "goods[{id}].elasticity",
            Number(minimum=0.01, integer=False, optional=True),
            "Below 1 is a necessity: scarcity makes it dear. Above 1 is a "
            "luxury: scarcity makes it simply absent. Grain is 0.4.",
        ),
        _opt(
            "good.perishable.ticksToSpoil",
            "How long does a unit last, in ticks?",
            "goods[{id}].perishable.ticksToSpoil",
            Number(minimum=1, optional=True),
            "Blank keeps forever.",
        ),
        _opt(
            "good.producedBy",
            "Which kinds of market make it?",
            "goods[{id}].producedBy",
            MultiSelect(options=Distinct("markets", "tags"), free_text=True),
            "Market tags. A market tagged `farmland` grows every good that "
            "names `farmland` here.",
        ),
        _opt(
            "good.consumedBy",
            "Which kinds of market use it?",
            "goods[{id}].consumedBy",
            MultiSelect(options=Distinct("markets", "tags"), free_text=True),
        ),
        extends_step("goods", "good", "good"),
    ),
)


def _flow_rows(of: str, prefix: str) -> Repeat:
    """A market's `produces` or `consumes`: which good, how fast.

    Parameters
    ----------
    of : str
        What one row is called.
    prefix : str
        The binding leaf, `produces` or `consumes`.

    Returns
    -------
    Repeat
        The field.
    """
    return Repeat(
        of=of,
        steps=(
            Step(
                id=f"{prefix}.good",
                title="Which good?",
                binds=f"{prefix}.good",
                field=Select(options=Query("goods"), allow_create="goods"),
            ),
            Step(
                id=f"{prefix}.perTick",
                title="How many units a tick?",
                binds=f"{prefix}.perTick",
                field=Number(minimum=0.001, integer=False),
                help="Small numbers: 0.8 a tick is a few hundred over a season.",
            ),
        ),
    )


MARKET = Flow(
    id="market",
    noun="market",
    title="A settlement's shelves and prices",
    collection="markets",
    identity=("market.location",),
    steps=(
        Step(
            id="market.location",
            title="Where is it?",
            binds="markets[{id}].location",
            field=Select(options=Query("locations"), allow_create="locations"),
            help="The player has to be standing here to trade.",
        ),
        _opt(
            "market.name",
            "What is it called?",
            "markets[{id}].name",
            Text(placeholder="Haverford Market", optional=True),
            "Blank takes the place's name.",
        ),
        _opt(
            "market.size",
            "How big is the place?",
            "markets[{id}].size",
            Select(options=SIZES, optional=True),
            "Scales how deep its shelves are.",
        ),
        _opt(
            "market.wealth",
            "How much will it pay, from 0 to 1?",
            "markets[{id}].wealth",
            Number(minimum=0, maximum=1, integer=False, optional=True),
            "A city bids over the odds for what it wants; a hamlet cannot.",
        ),
        _opt(
            "market.tags",
            "How would you describe it to a good?",
            "markets[{id}].tags",
            MultiSelect(options=Distinct("markets", "tags"), free_text=True),
            "Labels a good's `producedBy` and `consumedBy` match against.",
        ),
        _opt(
            "market.produces",
            "What does it make?",
            "markets[{id}].produces",
            _flow_rows("product", "produces"),
            "Spelled out, this overrides whatever its tags imply.",
        ),
        _opt(
            "market.consumes",
            "What does it use?",
            "markets[{id}].consumes",
            _flow_rows("need", "consumes"),
        ),
        _opt(
            "market.trades",
            "What does it buy and sell without making or using?",
            "markets[{id}].trades",
            MultiSelect(options=Query("goods"), allow_create="goods"),
            "A middleman's stock in trade.",
        ),
        _opt(
            "market.stock",
            "How much of anything does it hold at the start?",
            "markets[{id}].stock",
            Repeat(
                of="shelf",
                key="good",
                steps=(
                    Step(
                        id="stock.good",
                        title="Which good?",
                        binds="stock.good",
                        field=Select(options=Query("goods")),
                    ),
                    Step(
                        id="stock.capacity",
                        title="The most it can hold?",
                        binds="stock.capacity",
                        field=Number(minimum=0.001, integer=False),
                    ),
                    Step(
                        id="stock.target",
                        title="What does it aim to have?",
                        binds="stock.target",
                        field=Number(minimum=0.001, integer=False, optional=True),
                        help="This sets the price. Blank is half of capacity.",
                        optional=True,
                    ),
                    Step(
                        id="stock.initial",
                        title="What does it start with?",
                        binds="stock.initial",
                        field=Number(minimum=0, integer=False, optional=True),
                        help=(
                            "Blank starts at the target, so the game opens at the "
                            "ordinary price."
                        ),
                        optional=True,
                    ),
                ),
            ),
            "Only needed to override the depth its size would give a good.",
        ),
        extends_step("markets", "market", "market"),
    ),
)


# ── Calendars ───────────────────────────────────────────────────────────────

CALENDAR = Flow(
    id="calendar",
    noun="calendar",
    title="How a world divides its time",
    collection="calendars",
    identity=("calendar.name",),
    steps=(
        Step(
            id="calendar.name",
            title="What is the calendar called?",
            binds="calendars[{id}].name",
            field=Text(placeholder="The Standard Year"),
        ),
        _opt(
            "calendar.ticksPerDay",
            "How many ticks in a day?",
            "calendars[{id}].ticksPerDay",
            Number(minimum=1, optional=True),
            "With 30 minutes a tick, 48 gives the twenty-four hours everyone expects.",
        ),
        Step(
            id="calendar.dayParts",
            title="What are the parts of the day?",
            binds="calendars[{id}].dayParts",
            field=Repeat(
                of="part of the day",
                steps=(
                    Step(
                        id="dayPart.id",
                        title="What is it called, in a word?",
                        binds="dayParts.id",
                        field=Text(placeholder="dusk"),
                        help="What conditions name: `dayPart: [dusk, night]`.",
                    ),
                    Step(
                        id="dayPart.name",
                        title="What does the player read?",
                        binds="dayParts.name",
                        field=Text(placeholder="dusk", optional=True),
                        optional=True,
                    ),
                    Step(
                        id="dayPart.startTick",
                        title="Which tick does it begin on?",
                        binds="dayParts.startTick",
                        field=Number(minimum=0),
                        help=(
                            "In the order the day runs. The last one wraps past "
                            "midnight."
                        ),
                    ),
                    Step(
                        id="dayPart.light",
                        title="How much light, from 0 to 1?",
                        binds="dayParts.light",
                        field=Number(
                            minimum=0, maximum=1, integer=False, optional=True
                        ),
                        optional=True,
                    ),
                ),
            ),
            help="Written in the order the day runs through them.",
        ),
        Step(
            id="calendar.seasons",
            title="What are the seasons?",
            binds="calendars[{id}].seasons",
            field=SeasonRows(
                of="season row",
                steps=(
                    Step(
                        id="season.id",
                        title="What is it called, in a word?",
                        binds="seasons.id",
                        field=Text(placeholder="autumn"),
                        help=(
                            "How a climate keys its weather. A season with two shifts "
                            "takes two rows with the same name."
                        ),
                    ),
                    Step(
                        id="season.name",
                        title="What does the player read?",
                        binds="seasons.name",
                        field=Text(placeholder="Autumn", optional=True),
                        optional=True,
                    ),
                    Step(
                        id="season.days",
                        title="How many days does it last?",
                        binds="seasons.days",
                        field=Number(minimum=1),
                    ),
                    Step(
                        id="season.dayPart",
                        title="Does it move a part of the day?",
                        binds="seasons.dayPart",
                        field=Text(placeholder="night", optional=True),
                        help="Which day part, by name — a long summer evening.",
                        optional=True,
                    ),
                    Step(
                        id="season.ticks",
                        title="By how many ticks?",
                        binds="seasons.ticks",
                        field=Number(integer=True, optional=True),
                        help="Negative is earlier, positive later.",
                        optional=True,
                    ),
                ),
            ),
            help="The seasons together are the year.",
        ),
        _opt(
            "calendar.dayNames",
            "What are the days of the week called?",
            "calendars[{id}].dayNames",
            MultiSelect(options=Fixed(()), free_text=True),
            "A repeating cycle, for the journal and status line.",
        ),
        _opt(
            "calendar.monthNames",
            "What are the months called?",
            "calendars[{id}].monthNames",
            MultiSelect(options=Fixed(()), free_text=True),
            "Naming only; nothing in the simulation reads them.",
        ),
        extends_step("calendars", "calendar", "calendar"),
    ),
)


# ── World events ────────────────────────────────────────────────────────────


def _while_steps(prefix: str, flow_id: str) -> tuple[Step, ...]:
    """How the world is different while an event runs.

    Parameters
    ----------
    prefix : str
        The collection and id binding, `celestialEvents[{id}]`.
    flow_id : str
        The flow's id.

    Returns
    -------
    tuple of Step
        The five standing changes an event can make.
    """
    return (
        _opt(
            f"{flow_id}.while.light",
            "Does it change how bright the sky is?",
            f"{prefix}.while.light",
            Number(minimum=0, maximum=1, integer=False, optional=True),
            "Overrides the light entirely, 0 to 1. Night at noon is 0.",
        ),
        _opt(
            f"{flow_id}.while.weatherTags",
            "What does it add to the weather?",
            f"{prefix}.while.weatherTags",
            MultiSelect(options=Distinct("weatherConditions", "tags"), free_text=True),
            "Tags that responses and encounter conditions will see.",
        ),
        _opt(
            f"{flow_id}.while.travelMultiplier",
            "How much does it slow the roads?",
            f"{prefix}.while.travelMultiplier",
            Number(minimum=0.01, integer=False, optional=True),
            "Multiplied into every road's own. 2 doubles every journey.",
        ),
        _opt(
            f"{flow_id}.while.blocksTravel",
            "Does it close the roads?",
            f"{prefix}.while.blocksTravel",
            Bool(optional=True),
        ),
        _opt(
            f"{flow_id}.while.encounters",
            "Is there a hazard table rolled on top?",
            f"{prefix}.while.encounters",
            Select(options=Query("encounterTables"), optional=True),
        ),
    )


CELESTIAL_EVENT = Flow(
    id="celestialEvent",
    noun="celestial event",
    title="An event the calendar decides",
    collection="celestialEvents",
    identity=("celestialEvent.name",),
    steps=(
        Step(
            id="celestialEvent.name",
            title="What is it called?",
            binds="celestialEvents[{id}].name",
            field=Text(placeholder="The Long Eclipse"),
        ),
        Step(
            id="celestialEvent.period.days",
            title="How many days between one and the next?",
            binds="celestialEvents[{id}].period.days",
            field=Number(minimum=1),
            help=(
                "Timing is a pure function of the calendar, so the player can learn "
                "it."
            ),
        ),
        _opt(
            "celestialEvent.phase.day",
            "On which day is the first one?",
            "celestialEvents[{id}].phase.day",
            Number(minimum=1, optional=True),
            "Counting from one.",
        ),
        _opt(
            "celestialEvent.durationTicks",
            "How long does it last, in ticks?",
            "celestialEvents[{id}].durationTicks",
            Number(minimum=1, optional=True),
        ),
        _opt(
            "celestialEvent.warnTicks",
            "How far ahead does the world start saying so?",
            "celestialEvents[{id}].warnTicks",
            Number(minimum=0, optional=True),
        ),
        _opt(
            "celestialEvent.global",
            "Can it be seen from anywhere?",
            "celestialEvents[{id}].global",
            Bool(optional=True),
        ),
        _opt(
            "celestialEvent.regions",
            "Where can it be seen, if not everywhere?",
            "celestialEvents[{id}].regions",
            MultiSelect(options=Query("regions"), allow_create="regions"),
        ),
        _opt(
            "celestialEvent.forecastable",
            "Can an almanac name the date?",
            "celestialEvents[{id}].forecastable",
            Bool(optional=True),
        ),
        _opt(
            "celestialEvent.warning",
            "What is said when the warning window opens?",
            "celestialEvents[{id}].warning",
            Lines(placeholder="The priests say the sun will fail in three days."),
        ),
        _opt(
            "celestialEvent.announce",
            "What is said when it begins?",
            "celestialEvents[{id}].announce",
            Lines(pausable=True, placeholder="The light goes out of the sky."),
        ),
        *_while_steps("celestialEvents[{id}]", "celestialEvent"),
        _opt(
            "celestialEvent.effects",
            "What changes when it begins?",
            "celestialEvents[{id}].effects",
            EffectBuilder(),
        ),
        _opt(
            "celestialEvent.aftermath",
            "What changes when it ends?",
            "celestialEvents[{id}].aftermath",
            EffectBuilder(),
        ),
        extends_step("celestialEvents", "celestialEvent", "event"),
    ),
)

SCOPES = Fixed.of(
    ("region", "region — a stretch of the map"),
    ("route", "route — one road"),
    ("location", "location — one place"),
)

PRESSURE_EVENT = Flow(
    id="pressureEvent",
    noun="pressure event",
    title="An event that builds, and warns you",
    collection="pressureEvents",
    identity=("pressureEvent.name",),
    steps=(
        Step(
            id="pressureEvent.name",
            title="What is it called?",
            binds="pressureEvents[{id}].name",
            field=Text(placeholder="The Mountain Wakes"),
        ),
        _opt(
            "pressureEvent.scope",
            "What does it affect?",
            "pressureEvents[{id}].scope",
            Select(options=SCOPES, optional=True),
            "A hillside that comes down on one road is the same machinery "
            "as a volcano, scaled down.",
        ),
        _opt(
            "pressureEvent.regions",
            "Which regions?",
            "pressureEvents[{id}].regions",
            MultiSelect(options=Query("regions"), allow_create="regions"),
            "Used when it affects a region, which is the default.",
        ),
        _opt(
            "pressureEvent.route",
            "Which road?",
            "pressureEvents[{id}].route",
            Select(options=Query("routes"), optional=True),
            visible_when=("pressureEvent.scope", "route"),
        ),
        _opt(
            "pressureEvent.location",
            "Which place?",
            "pressureEvents[{id}].location",
            Select(options=Query("locations"), optional=True),
            visible_when=("pressureEvent.scope", "location"),
        ),
        _opt(
            "pressureEvent.epicenter",
            "Where does it visibly start?",
            "pressureEvents[{id}].epicenter",
            Select(options=Query("locations"), optional=True),
        ),
        _opt(
            "pressureEvent.pressure.start.min",
            "Lowest the hidden pressure can start?",
            "pressureEvents[{id}].pressure.start.min",
            Number(minimum=0, integer=False, optional=True),
            "Pressure is a hidden number that rises until it reaches the "
            "threshold. Some worlds begin closer to the edge than others.",
        ),
        _opt(
            "pressureEvent.pressure.start.max",
            "Highest it can start?",
            "pressureEvents[{id}].pressure.start.max",
            Number(minimum=0, integer=False, optional=True),
        ),
        _opt(
            "pressureEvent.pressure.ratePerTick",
            "How fast does it rise each tick?",
            "pressureEvents[{id}].pressure.ratePerTick",
            Number(minimum=0, integer=False, optional=True),
        ),
        _opt(
            "pressureEvent.pressure.variance",
            "How jittery is the rise, from 0 to 1?",
            "pressureEvents[{id}].pressure.variance",
            Number(minimum=0, maximum=1, integer=False, optional=True),
            "Without jitter an attentive player could count ticks and derive the date.",
        ),
        _opt(
            "pressureEvent.pressure.threshold",
            "What does it have to reach?",
            "pressureEvents[{id}].pressure.threshold",
            Number(minimum=0.001, integer=False, optional=True),
        ),
        _opt(
            "pressureEvent.pressure.modifiers",
            "What makes it build faster or slower?",
            "pressureEvents[{id}].pressure.modifiers",
            Repeat(
                of="modifier",
                steps=(
                    Step(
                        id="modifier.when",
                        title="When does it apply?",
                        binds="modifiers.when",
                        field=ConditionBuilder(),
                    ),
                    Step(
                        id="modifier.mult",
                        title="Multiply the rate by?",
                        binds="modifiers.mult",
                        field=Number(minimum=0.001, integer=False),
                        help="0.1 buys the valley years; 4 is a ritual gone wrong.",
                    ),
                ),
            ),
        ),
        _opt(
            "pressureEvent.omens",
            "What signs warn the player?",
            "pressureEvents[{id}].omens",
            Repeat(
                of="omen",
                steps=(
                    Step(
                        id="omen.text",
                        title="What does the player read?",
                        binds="omens.text",
                        field=Text(placeholder="The spring runs warm this morning."),
                        help="Ordinary narration, never a system message.",
                    ),
                    Step(
                        id="omen.atPressure",
                        title="At what share of the threshold, 0 to 1?",
                        binds="omens.atPressure",
                        field=Number(
                            minimum=0, maximum=1, integer=False, optional=True
                        ),
                        help="Omens show more often as the pressure climbs.",
                        optional=True,
                    ),
                    Step(
                        id="omen.weight",
                        title="How common among the ones that can show?",
                        binds="omens.weight",
                        field=Number(minimum=0.001, integer=False, optional=True),
                        optional=True,
                    ),
                    Step(
                        id="omen.once",
                        title="Only once a game?",
                        binds="omens.once",
                        field=Bool(optional=True),
                        optional=True,
                    ),
                    Step(
                        id="omen.id",
                        title="A short name, if something refers to it",
                        binds="omens.id",
                        field=Text(placeholder="warm-spring", optional=True),
                        optional=True,
                    ),
                    Step(
                        id="omen.regions",
                        title="Seen only in which regions?",
                        binds="omens.regions",
                        field=MultiSelect(options=Query("regions")),
                        help="Blank means the event's own regions.",
                        optional=True,
                    ),
                ),
            ),
        ),
        _opt(
            "pressureEvent.imminentAtPressure",
            "At what share does the last warning fire?",
            "pressureEvents[{id}].imminentAtPressure",
            Number(minimum=0, maximum=1, integer=False, optional=True),
            "Late: the tension lives in the gap between probably and certainly.",
        ),
        _opt(
            "pressureEvent.imminent.announce",
            "What is the unambiguous last warning?",
            "pressureEvents[{id}].imminent.announce",
            Lines(pausable=True, placeholder="The birds are gone from the valley."),
        ),
        _opt(
            "pressureEvent.imminent.effects",
            "What changes at the last warning?",
            "pressureEvents[{id}].imminent.effects",
            EffectBuilder(),
            "Routes close, people flee.",
        ),
        _opt(
            "pressureEvent.onset.announce",
            "What does the moment itself say?",
            "pressureEvents[{id}].onset.announce",
            Lines(pausable=True, placeholder="The mountain opens."),
        ),
        _opt(
            "pressureEvent.onset.effects",
            "What changes at the moment itself?",
            "pressureEvents[{id}].onset.effects",
            EffectBuilder(),
        ),
        _opt(
            "pressureEvent.activeTicks",
            "How long does the world stay disrupted, in ticks?",
            "pressureEvents[{id}].activeTicks",
            Number(minimum=0, optional=True),
        ),
        *_while_steps("pressureEvents[{id}]", "pressureEvent"),
        _opt(
            "pressureEvent.aftermath",
            "What does it leave behind, for good?",
            "pressureEvents[{id}].aftermath",
            EffectBuilder(),
            "If an event leaves nothing behind it was a cutscene, and "
            "should have been a scene.",
        ),
        _opt(
            "pressureEvent.earliestDay",
            "Earliest day it can happen?",
            "pressureEvents[{id}].earliestDay",
            Number(minimum=1, optional=True),
        ),
        _opt(
            "pressureEvent.latestDay",
            "Latest day it must have happened by?",
            "pressureEvents[{id}].latestDay",
            Number(minimum=1, optional=True),
        ),
        _opt(
            "pressureEvent.requires",
            "What must be true before it can start building?",
            "pressureEvents[{id}].requires",
            ConditionBuilder(),
            "Gate it on story state, so the payoff always lands.",
        ),
        _opt(
            "pressureEvent.maxPerGame",
            "How many times can it happen?",
            "pressureEvents[{id}].maxPerGame",
            Number(minimum=1, optional=True),
        ),
        extends_step("pressureEvents", "pressureEvent", "event"),
    ),
)

# ── Crafting ────────────────────────────────────────────────────────────────


def _parts(flow_id: str, field_name: str, title: str, help_: str) -> Step:
    """The rows of parts a recipe uses, or works on.

    Parameters
    ----------
    flow_id : str
        The flow's id, for the row steps' ids.
    field_name : str
        `using` or `targets`.
    title : str
        The question.
    help_ : str
        The help line.

    Returns
    -------
    Step
        One step holding a row per part.
    """
    row = f"{flow_id}.{field_name}"
    return Step(
        id=row,
        title=title,
        binds=f"recipes[{{id}}].{field_name}",
        field=Repeat(
            of="part",
            steps=(
                _opt(
                    f"{row}.tag",
                    "Anything carrying which tag?",
                    f"{field_name}.tag",
                    Text(placeholder="sharp-stone", optional=True),
                    "One tag, as an item carries it. Prefer a tag: "
                    "`sharp-stone` lets a flint shard and an obsidian flake "
                    "both serve. Leave blank to name one item, or a list of "
                    "alternatives.",
                ),
                _opt(
                    f"{row}.item",
                    "Or which one particular item?",
                    f"{field_name}.item",
                    Select(options=Query("entities"), optional=True),
                    "For the one-of-a-kind part: the ship's compass, the idol.",
                ),
                _opt(
                    f"{row}.anyOf",
                    "Or any one of several tags?",
                    f"{field_name}.anyOf",
                    MultiSelect(options=Distinct("entities", "tags"), free_text=True),
                    "Tinder, or dry grass: either will do for this part. To "
                    "list a particular item among them, write `{item: id}` "
                    "in the file.",
                ),
                _opt(
                    f"{row}.qty",
                    "How many?",
                    f"{field_name}.qty",
                    Number(minimum=1, optional=True),
                    "The player selects kinds; the recipe takes this many.",
                ),
                _opt(
                    f"{row}.label",
                    "What does the know-how card call it?",
                    f"{field_name}.label",
                    Text(placeholder="a sharp stone", optional=True),
                ),
                _opt(
                    f"{row}.consumed",
                    "Is it used up?",
                    f"{field_name}.consumed",
                    Bool(optional=True),
                    "What is worked on is by default; what is used is not. "
                    "Twigs used on a fire are.",
                ),
            ),
        ),
        help=help_,
        optional=True,
    )


VERB = Flow(
    id="verb",
    noun="verb",
    title="An action, in a word",
    collection="verbs",
    identity=("verb.name",),
    steps=(
        Step(
            id="verb.name",
            title="What is the word?",
            binds="verbs[{id}].name",
            field=Text(placeholder="Lash"),
            help="What a choice between two recipes with the same parts is "
            "labelled with.",
        ),
        _opt(
            "verb.prompt",
            "How does it read as a longer phrase?",
            "verbs[{id}].prompt",
            Text(placeholder="Bind them together", optional=True),
            "Also what Think hints when a recipe has no hint of its own.",
        ),
        _opt(
            "verb.needs",
            "When can it be tried at all?",
            "verbs[{id}].needs",
            ConditionBuilder(),
            "For a way of gathering. A recipe's own `when` gates a recipe.",
        ),
        _opt(
            "verb.cannot",
            "Why can it not be tried, when it cannot?",
            "verbs[{id}].cannot",
            Text(placeholder="You would need a knife for that.", optional=True),
        ),
        _opt(
            "verb.minutes",
            "How long does an attempt take, in minutes?",
            "verbs[{id}].minutes",
            Number(minimum=0, optional=True),
            "Ten if you leave it blank. For a way of gathering.",
        ),
        _opt(
            "verb.known",
            "Does the player start knowing it?",
            "verbs[{id}].known",
            Bool(optional=True),
        ),
        _opt(
            "verb.for",
            "Where does it show?",
            "verbs[{id}].for",
            Select(options=Fixed.of("craft", "gather", "both"), optional=True),
            "Gathering arrives in a later phase; crafting no longer reads this.",
        ),
    ),
)

CRAFT_FALLBACK = Flow(
    id="craftFallbacks",
    noun="craft fallback",
    title="What a wrong guess still turns into",
    collection="craftFallbacks",
    identity=("fallback.name",),
    steps=(
        Step(
            id="fallback.name",
            title="What do you call it?",
            binds="craftFallbacks[{id}].name",
            field=Text(placeholder="Charred mess"),
            help="Only for you: the player never sees it.",
        ),
        _opt(
            "fallback.usingAll",
            "Everything used carries which tag?",
            "craftFallbacks[{id}].using.ifAll",
            Text(placeholder="heat", optional=True),
            "One tag. Leave the using side blank to not ask about it. "
            "To match one particular item, write `{item: id}` in the file.",
        ),
        _opt(
            "fallback.usingAny",
            "Or any one thing used carries which tag?",
            "craftFallbacks[{id}].using.ifAny",
            Text(placeholder="stone", optional=True),
        ),
        _opt(
            "fallback.targetsAll",
            "Everything worked on carries which tag?",
            "craftFallbacks[{id}].targets.ifAll",
            Text(placeholder="food", optional=True),
            "Roles matter: a fire used on a fish is not a fish used in a fire.",
        ),
        _opt(
            "fallback.targetsAny",
            "Or any one thing worked on carries which tag?",
            "craftFallbacks[{id}].targets.ifAny",
            Text(placeholder="food", optional=True),
        ),
        _opt(
            "fallback.output",
            "What does it make?",
            "craftFallbacks[{id}].output",
            MultiSelect(
                options=Query("entities", where={"kind": "item"}),
                allow_create="entities",
            ),
            "Often nothing, sometimes junk: a charred mess.",
        ),
        _opt(
            "fallback.lose",
            "What does it use up?",
            "craftFallbacks[{id}].lose",
            Select(options=Fixed.of("none", "one", "all"), optional=True),
            "`one` is the first thing that matched; `all` is one of each "
            "thing selected. Nothing by default. To say it role by role, "
            "write `{using: none, targets: all}` in the file.",
        ),
        _opt(
            "fallback.say",
            "What is said?",
            "craftFallbacks[{id}].say",
            Text(placeholder="It smokes and blackens.", optional=True),
            "The game's `nothing` line if you leave it blank.",
        ),
        _opt(
            "fallback.effects",
            "Does anything else happen?",
            "craftFallbacks[{id}].effects",
            EffectBuilder(),
            "A burned hand.",
        ),
    ),
)

RECIPE = Flow(
    id="recipe",
    noun="recipe",
    title="A way of making something",
    collection="recipes",
    identity=("recipe.name",),
    steps=(
        Step(
            id="recipe.name",
            title="What is it called?",
            binds="recipes[{id}].name",
            field=Text(placeholder="Crude Spear"),
            help="What the player sees once they know how to make it.",
        ),
        _opt(
            "recipe.verb",
            "Is there a word for it?",
            "recipes[{id}].verb",
            Select(options=Query("verbs"), allow_create="verbs", optional=True),
            "Optional. It names the action when two recipes want the same "
            "parts, and in a hint. It gates nothing.",
        ),
        _parts(
            "recipe",
            "using",
            "What does the player work with?",
            "The knife, the flint. Not used up unless you say so.",
        ),
        _parts(
            "recipe",
            "targets",
            "What do they work on?",
            "The husk, the tinder. Used up unless you say so. At least one "
            "part in this and the last question together.",
        ),
        Step(
            id="recipe.output",
            title="What comes out?",
            binds="recipes[{id}].output",
            field=Repeat(
                of="made",
                steps=(
                    _opt(
                        "made.item",
                        "Which item goes in the pack?",
                        "output.item",
                        Select(
                            options=Query("entities", where={"kind": "item"}),
                            allow_create="entities",
                            optional=True,
                        ),
                        "Exactly one of this and the next question.",
                    ),
                    _opt(
                        "made.place",
                        "Or which fixture is set down where you stand?",
                        "output.place",
                        Select(
                            options=Query("entities", where={"kind": "fixture"}),
                            allow_create="entities",
                            optional=True,
                        ),
                        "A fire, a shelter, a snare.",
                    ),
                    _opt(
                        "made.qty",
                        "How many?",
                        "output.qty",
                        Number(minimum=1, optional=True),
                    ),
                ),
            ),
        ),
        _opt(
            "recipe.minutes",
            "How long does it take, in minutes?",
            "recipes[{id}].minutes",
            Number(minimum=0, optional=True),
            "Thirty if you leave it blank.",
        ),
        _opt(
            "recipe.when",
            "What must be true of the moment?",
            "recipes[{id}].when",
            ConditionBuilder(),
            "Weather, place, time of day. Not something the player selects.",
        ),
        _opt(
            "recipe.cannot",
            "Why does the know-how card say it cannot be done, when it cannot?",
            "recipes[{id}].cannot",
            Text(placeholder="Too wet to light out here.", optional=True),
            "Shown only once the moment has stopped the player.",
        ),
        _opt(
            "recipe.chance",
            "How likely is it to work, 0 to 1?",
            "recipes[{id}].chance",
            Number(minimum=0, maximum=1, integer=False, optional=True),
            "Blank means it always works when everything else is right.",
        ),
        _opt(
            "recipe.hint",
            "What should help say to do with a part?",
            "recipes[{id}].hint",
            Text(placeholder="You could bind something with it.", optional=True),
            "Defaults to the verb's prompt, if the recipe has a verb.",
        ),
        _opt(
            "recipe.effects",
            "Does anything else happen when it works?",
            "recipes[{id}].effects",
            EffectBuilder(),
        ),
        _opt(
            "recipe.say",
            "What is said when it works?",
            "recipes[{id}].say",
            Text(placeholder="You make {name}.", optional=True),
            "`{name}` stands for the recipe's name.",
        ),
        Step(
            id="recipe.failsWhen",
            title="When does the right attempt still fail?",
            binds="recipes[{id}].failsWhen",
            field=Repeat(
                of="failure",
                steps=(
                    _opt(
                        "failure.when",
                        "What spoils the moment?",
                        "failsWhen.when",
                        ConditionBuilder(),
                        "Leave blank for the answer to a lost `chance` roll.",
                    ),
                    _opt(
                        "failure.lose",
                        "What is used up?",
                        "failsWhen.lose",
                        MultiSelect(
                            options=Distinct("entities", "tags"), free_text=True
                        ),
                        "Parts of the recipe, by tag or item as it names them.",
                    ),
                    Step(
                        id="failure.say",
                        title="What is said?",
                        binds="failsWhen.say",
                        field=Text(placeholder="Every spark drowns."),
                    ),
                    _opt(
                        "failure.effects",
                        "Does anything else happen?",
                        "failsWhen.effects",
                        EffectBuilder(),
                    ),
                ),
            ),
            help="The first that applies decides. Nothing is lost unless you say so.",
            optional=True,
        ),
        Step(
            id="recipe.nearMisses",
            title="What happens when someone gets close?",
            binds="recipes[{id}].nearMisses",
            field=Repeat(
                of="near miss",
                steps=(
                    _opt(
                        "near.missing",
                        "What is left out?",
                        "nearMisses.missing",
                        MultiSelect(
                            options=Distinct("entities", "tags"), free_text=True
                        ),
                        "Parts of this recipe, by tag or item.",
                    ),
                    _opt(
                        "near.extraUsing",
                        "What extra thing is used?",
                        "nearMisses.extraUsing",
                        MultiSelect(
                            options=Distinct("entities", "tags"), free_text=True
                        ),
                        "Tags of things the recipe does not use.",
                    ),
                    _opt(
                        "near.extraTargets",
                        "What extra thing is worked on?",
                        "nearMisses.extraTargets",
                        MultiSelect(
                            options=Distinct("entities", "tags"), free_text=True
                        ),
                        "Tags of things the recipe does not work on.",
                    ),
                    _opt(
                        "near.swapped",
                        "Are the right things in the wrong roles?",
                        "nearMisses.swapped",
                        Bool(optional=True),
                        "A fish used on the fire, when the recipe uses the "
                        "fire on the fish.",
                    ),
                    Step(
                        id="near.say",
                        title="What does the player see?",
                        binds="nearMisses.say",
                        field=Text(placeholder="Sparks skitter and die."),
                        help="This is the hint: write it so the player learns "
                        "something.",
                    ),
                    _opt(
                        "near.lose",
                        "What is used up?",
                        "nearMisses.lose",
                        MultiSelect(
                            options=Distinct("entities", "tags"), free_text=True
                        ),
                    ),
                    _opt(
                        "near.effects",
                        "Does anything else happen?",
                        "nearMisses.effects",
                        EffectBuilder(),
                    ),
                ),
            ),
            help="Matched exactly, and only when no recipe matches. "
            "The first written wins.",
            optional=True,
        ),
        _opt(
            "recipe.known",
            "Does the player start knowing it?",
            "recipes[{id}].known",
            Bool(optional=True),
            "For what a castaway would already know: tearing a shirt into bandages.",
        ),
        _opt(
            "recipe.secret",
            "Is it a secret?",
            "recipes[{id}].secret",
            Bool(optional=True),
            "Never counted by help. For easter eggs.",
        ),
        _opt(
            "recipe.tags",
            "Which group is it in?",
            "recipes[{id}].tags",
            MultiSelect(options=Distinct("recipes", "tags"), free_text=True),
            "`fire`, `shelter`, `weapons`: for grouping the know-how list.",
        ),
    ),
)

#: The flows this module adds, by the collection each authors.
EXTRA_FLOWS: dict[str, Flow] = {
    "calendars": CALENDAR,
    "celestialEvents": CELESTIAL_EVENT,
    "craftFallbacks": CRAFT_FALLBACK,
    "goods": GOOD,
    "markets": MARKET,
    "pressureEvents": PRESSURE_EVENT,
    "recipes": RECIPE,
    "verbs": VERB,
}
