"""Actions: the only things a player can do to the world.

An action log plus a seed plus the pack list is a whole save file, so every
action has to render to a plain record and read back from one. Anything a
front-end can do must be expressible here; anything not expressible here is
something a front-end is doing on its own, which is a bug.

`Choose` addresses an option by **index**, and that stays the protocol: it is
what a `choices` event's ordering means, and it needs no text matching in the
engine. But an index is a terrible thing to *write down*. A recorded log of
`choose 3` silently means something different the moment an author inserts an
option above it — the log still replays, down a different road, and nothing
says so. So `decode` also accepts a recorded choice written as the option's
prompt, resolves it against what was actually offered, and fails loudly with
the menu in the message when it is not there. Records are for people; the
protocol is for machines.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

__all__ = [
    "Action",
    "ChangeCombatMode",
    "ChangeCraftingHelp",
    "ChangeSpeed",
    "Choose",
    "Craft",
    "Equip",
    "Haggle",
    "Interact",
    "Look",
    "Make",
    "Respond",
    "Trade",
    "Travel",
    "Unequip",
    "Use",
    "Wait",
    "decode",
]


@dataclass(frozen=True, slots=True)
class BaseAction:
    """Base class for everything a player can do."""

    kind: ClassVar[str] = "action"

    def payload(self) -> dict[str, Any]:
        """The action's fields, without its kind.

        Returns
        -------
        dict
            JSON-safe values.
        """
        return {}

    def record(self) -> dict[str, Any]:
        """The action as it appears in an action log.

        Returns
        -------
        dict
            The kind, then the payload.
        """
        return {"kind": self.kind, **self.payload()}


@dataclass(frozen=True, slots=True)
class Look(BaseAction):
    """Take in the surroundings. Costs no time."""

    kind: ClassVar[str] = "look"


@dataclass(frozen=True, slots=True)
class Choose(BaseAction):
    """Pick one of the options the engine last offered.

    Attributes
    ----------
    option : int
        Index into the options of the last `choices` event.
    """

    kind: ClassVar[str] = "choose"
    option: int

    def payload(self) -> dict[str, Any]:
        return {"option": self.option}


@dataclass(frozen=True, slots=True)
class Interact(BaseAction):
    """Play a scene directly, by id.

    Front-ends normally use `Choose`; this is what a test, a debug console, or
    a wizard playtest uses to jump straight at a scene.

    Attributes
    ----------
    scene : str
        The scene reference, bare or qualified.
    """

    kind: ClassVar[str] = "interact"
    scene: str

    def payload(self) -> dict[str, Any]:
        return {"scene": self.scene}


@dataclass(frozen=True, slots=True)
class Travel(BaseAction):
    """Go somewhere, by whatever route connects here to there.

    Attributes
    ----------
    to : str
        The destination location reference.
    """

    kind: ClassVar[str] = "travel"
    to: str

    def payload(self) -> dict[str, Any]:
        return {"to": self.to}


@dataclass(frozen=True, slots=True)
class Wait(BaseAction):
    """Let time pass.

    Attributes
    ----------
    ticks : int
        How many ticks to wait. Ignored when `until` is set.
    until : str or None
        A day part to rest until (`"dawn"`, say; any part of the game's
        calendar). The wait then runs tick by tick to the next time that part
        begins, at most a day, and stops early if something turns against the
        player (`rest.interrupted`). None is the plain wait: exactly `ticks`,
        no questions asked.
    """

    kind: ClassVar[str] = "wait"
    ticks: int = 1
    until: str | None = None

    def payload(self) -> dict[str, Any]:
        if self.until is not None:
            return {"until": self.until}
        return {"ticks": self.ticks}


@dataclass(frozen=True, slots=True)
class Use(BaseAction):
    """Use something you are carrying.

    Attributes
    ----------
    item : str
        The item reference, bare or qualified.
    """

    kind: ClassVar[str] = "use"
    item: str

    def payload(self) -> dict[str, Any]:
        return {"item": self.item}


@dataclass(frozen=True, slots=True)
class Equip(BaseAction):
    """Put on or wield something you are carrying.

    The same thing the menu's "Wear" and "Wield" options do, without needing
    the menu: a front-end with a pack panel offers it from there.

    Attributes
    ----------
    item : str
        The item reference, bare or qualified.
    """

    kind: ClassVar[str] = "equip"
    item: str

    def payload(self) -> dict[str, Any]:
        return {"item": self.item}


@dataclass(frozen=True, slots=True)
class Unequip(BaseAction):
    """Take off or put away something you are wearing or wielding.

    Attributes
    ----------
    item : str
        The item reference, bare or qualified.
    """

    kind: ClassVar[str] = "unequip"
    item: str

    def payload(self) -> dict[str, Any]:
        return {"item": self.item}


@dataclass(frozen=True, slots=True)
class Haggle(BaseAction):
    """Press the merchant you are dealing with on their price.

    Takes nothing: what a push is worth is decided by who the player is, how
    many times they have already pushed, and what they know about prices
    elsewhere — none of which a front-end should be choosing.
    """

    kind: ClassVar[str] = "haggle"


@dataclass(frozen=True, slots=True)
class Trade(BaseAction):
    """Buy from the merchant you are dealing with, or sell to them.

    A quantity, not a single unit, because the whole of trading is carrying
    twenty sacks somewhere they are worth more. The engine also offers one-
    and ten-unit trades as ordinary menu options, so a terminal can do this
    without a quantity control; both go through the same arithmetic.

    Attributes
    ----------
    good : str
        The good reference, bare or qualified.
    qty : int
        How many units. Always positive; `sell` says which way they go.
    sell : bool
        Whether the player is the one handing the goods over.
    """

    kind: ClassVar[str] = "trade"
    good: str
    qty: int = 1
    sell: bool = False

    def payload(self) -> dict[str, Any]:
        return {"good": self.good, "qty": self.qty, "sell": self.sell}


@dataclass(frozen=True, slots=True)
class Respond(BaseAction):
    """Answer the move a fight has just telegraphed.

    `elapsed_ms` is the one place a wall clock reaches the engine, and it does
    so as a *recorded number* rather than as a measurement. The front-end
    measures against a monotonic deadline and puts the result in the action
    log; a replay resolves against that recorded value instead of measuring
    again, and the engine quantizes it so two machines that read 812 ms and
    814 ms resolve the same exchange (ADR-0004).

    `move_by` is the same idea applied to footwork: signed feet, positive to
    close the distance and negative to open it, resolved in the same
    exchange as `response` rather than costing one of its own
    (docs/07-combat.md § Range). It is recorded and clamped the same way
    `elapsed_ms` is — by how far the defender's speed lets them move — so a
    replay moves exactly as far as the live session did.

    Attributes
    ----------
    response : str
        A defense type from the last `combat.responses` event — or `recover`
        or `flee`, or `press` on a winded enemy's opening.
    elapsed_ms : int or None
        Milliseconds from the tell to the keypress. None in tactical mode,
        where no clock is running and precision is fixed.
    move_by : float or None
        Feet to close (positive) or open (negative) this exchange. None is
        the same as zero — standing your ground is not a separate response.
    """

    kind: ClassVar[str] = "combat.input"
    response: str
    elapsed_ms: int | None = None
    move_by: float | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "response": self.response,
            "elapsedMs": self.elapsed_ms,
            "moveBy": self.move_by,
        }


@dataclass(frozen=True, slots=True)
class ChangeSpeed(BaseAction):
    """Change the reflex clock's speed, from this point in the log on.

    A playback-speed dial, like a video player's, not a duration: 1.0 is the
    fight as written, 2.0 plays it twice as fast (half the window), 0.5
    plays it at half speed (twice the window). A **session** setting, the
    same as opening one with a chosen speed, except recorded mid-log instead
    of at the top of it — an exchange already resolved keeps the window it
    was actually answered inside, because only what comes after this action
    in the replay runs at the new speed (docs/10-clients-and-interface.md §
    Accessibility). Refused mid-fight, the same as every action but `look`.

    Attributes
    ----------
    time_pressure : float
        The new multiplier.
    """

    kind: ClassVar[str] = "settings.speed"
    time_pressure: float

    def payload(self) -> dict[str, Any]:
        return {"timePressure": self.time_pressure}


@dataclass(frozen=True, slots=True)
class ChangeCombatMode(BaseAction):
    """Change how combat is played, from the next fight on.

    Never touches a fight already under way: nothing about a mode already in
    progress — its tell, its response menu, its window shape — is defined
    for a switch partway through, so this is refused mid-fight like every
    action but `look`.

    Attributes
    ----------
    combat_mode : str or None
        `reflex`, `tactical`, or `auto`. `None` hands the choice back to the
        game's own `game.rules.combatMode` default.
    """

    kind: ClassVar[str] = "settings.combat-mode"
    combat_mode: str | None

    def payload(self) -> dict[str, Any]:
        return {"combatMode": self.combat_mode}


@dataclass(frozen=True, slots=True)
class ChangeCraftingHelp(BaseAction):
    """Change how much the game helps a player who is stuck at the Workbench.

    Recorded like any other action, so a replay knows what help the player had
    when they thought.

    Attributes
    ----------
    level : str or None
        `strict`, `guided`, or `open`. `None` hands the choice back to the
        game's own `game.rules.crafting.help`.
    """

    kind: ClassVar[str] = "settings.crafting-help"
    level: str | None

    def payload(self) -> dict[str, Any]:
        return {"level": self.level}


@dataclass(frozen=True, slots=True)
class Think(BaseAction):
    """Sit and think about what could be made with what is at hand.

    Each think costs a little time, and what it says depends on how many
    times the player has thought since something changed and on the help
    level (docs/15-crafting.md § Think, step by step).
    """

    kind: ClassVar[str] = "think"

    def payload(self) -> dict[str, Any]:
        return {}


@dataclass(frozen=True, slots=True)
class Craft(BaseAction):
    """Try something at the Workbench: use these things on those.

    The things are kinds, not stacks: naming `kindling` once means "the
    kindling", and the recipe takes what it needs from what is carried.
    Order does not matter and repeats are ignored. Either list may be empty
    but not both. When more than one recipe fits, the engine answers with a
    `craft.choose` event and nothing else happens; the same action sent again
    with a `choice` is the player's answer.

    Attributes
    ----------
    using : tuple of str
        The references of what the player works with, bare or qualified: the
        knife, the flint.
    targets : tuple of str
        The references of what they work on: the husk, the fire.
    choice : int or None
        Which of the recipes a `craft.choose` offered, by its `index`.
    """

    kind: ClassVar[str] = "craft"
    using: tuple[str, ...] = ()
    targets: tuple[str, ...] = ()
    choice: int | None = None

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "using": list(self.using),
            "targets": list(self.targets),
        }
        if self.choice is not None:
            found["choice"] = self.choice
        return found


@dataclass(frozen=True, slots=True)
class Make(BaseAction):
    """Make something the player already knows how to make.

    The engine gathers the parts, exactly as if they had been selected on the
    Workbench (docs/15-crafting.md § Which parts Make uses).

    Attributes
    ----------
    recipe : str
        The recipe reference, bare or qualified.
    using : tuple of (int, str)
        The player's picks: a part's position on the know-how card (what is
        used first, then what is worked on, counting from 1) and the item to
        use for it. Parts
        not named are chosen by the engine. Recorded as a mapping of position
        to item.
    """

    kind: ClassVar[str] = "make"
    recipe: str
    using: tuple[tuple[int, str], ...] = ()

    def payload(self) -> dict[str, Any]:
        found: dict[str, Any] = {"recipe": self.recipe}
        if self.using:
            found["using"] = {str(part): item for part, item in self.using}
        return found


Action = (
    ChangeCombatMode
    | ChangeCraftingHelp
    | ChangeSpeed
    | Choose
    | Craft
    | Equip
    | Haggle
    | Interact
    | Look
    | Make
    | Respond
    | Think
    | Trade
    | Travel
    | Unequip
    | Use
    | Wait
)

#: Every action kind, for decoding a saved log.
ACTIONS: dict[str, type[BaseAction]] = {
    action.kind: action
    for action in (
        ChangeCombatMode,
        ChangeCraftingHelp,
        ChangeSpeed,
        Choose,
        Craft,
        Equip,
        Haggle,
        Interact,
        Look,
        Make,
        Respond,
        Think,
        Trade,
        Travel,
        Unequip,
        Use,
        Wait,
    )
}

#: Fields whose recorded name differs from the constructor's, so an action log
#: stays camelCase like everything else an author or a tool reads.
RECORD_FIELDS: dict[str, str] = {
    "elapsedMs": "elapsed_ms",
    "moveBy": "move_by",
    "timePressure": "time_pressure",
    "combatMode": "combat_mode",
}


def decode(record: dict[str, Any], *, offered: Sequence[str] | None = None) -> Action:
    """Rebuild an action from its record.

    A `choose` record may name its option either way. `{"option": 2}` is the
    protocol form and needs nothing else. `{"prompt": "Speak to the troll"}` is
    the readable form, and is resolved against `offered` — which is what makes
    a recorded playthrough survive an author inserting a menu entry above the
    one it meant.

    Parameters
    ----------
    record : dict
        A record from `Action.record`.
    offered : sequence of str or None
        The prompts last offered, in order. Required to decode a choice
        written as a prompt; ignored otherwise.

    Returns
    -------
    Action
        The action.

    Raises
    ------
    ValueError
        If the record names no known action, or names an option that was not
        offered.
    """
    fields = dict(record)
    kind = fields.pop("kind", None)
    if kind not in ACTIONS:
        known = ", ".join(sorted(ACTIONS))
        raise ValueError(f"unknown action `{kind}`; known actions: {known}")

    if kind == "choose" and "prompt" in fields:
        fields = {"option": _index_of(str(fields.pop("prompt")), offered, fields)}

    if kind == "craft":
        for role in ("using", "targets"):
            if isinstance(fields.get(role), list | tuple):
                fields[role] = tuple(str(one) for one in fields[role])
    if kind == "make" and isinstance(fields.get("using"), dict):
        fields["using"] = tuple(
            (int(part), str(item)) for part, item in fields["using"].items()
        )

    fields = {RECORD_FIELDS.get(name, name): value for name, value in fields.items()}
    built = ACTIONS[kind](**fields)
    assert isinstance(
        built,
        ChangeCombatMode
        | ChangeCraftingHelp
        | ChangeSpeed
        | Choose
        | Craft
        | Equip
        | Haggle
        | Interact
        | Look
        | Make
        | Respond
        | Think
        | Trade
        | Travel
        | Unequip
        | Use
        | Wait,
    )
    return built


def _index_of(prompt: str, offered: Sequence[str] | None, rest: dict[str, Any]) -> int:
    """Find which option a recorded prompt meant.

    Parameters
    ----------
    prompt : str
        The option as it was written down.
    offered : sequence of str or None
        What was actually offered, in order.
    rest : dict
        Whatever else the record carried, so an unusable extra field is
        reported rather than silently dropped.

    Returns
    -------
    int
        The index to choose.

    Raises
    ------
    ValueError
        If nothing was offered, nothing matches, or two things do.
    """
    if rest:
        extra = ", ".join(sorted(rest))
        raise ValueError(f"a choice named by `prompt` takes nothing else; got {extra}")
    if offered is None:
        raise ValueError(
            f"cannot resolve the choice `{prompt}`: nothing was on offer. A "
            "choice recorded by prompt needs the options it is chosen from."
        )

    matches = [index for index, text in enumerate(offered) if text == prompt]
    if len(matches) == 1:
        return matches[0]

    menu = "\n  ".join(f"{index}. {text}" for index, text in enumerate(offered))
    if not matches:
        raise ValueError(
            f"no option `{prompt}` was offered. These were:\n  {menu or '(none)'}"
        )
    raise ValueError(
        f"`{prompt}` was offered {len(matches)} times, so naming it is "
        f"ambiguous. The options were:\n  {menu}"
    )
