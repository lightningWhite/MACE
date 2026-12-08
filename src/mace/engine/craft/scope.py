"""What crafting can see: the recipes and fallbacks in scope, and what is held.

A game sees the recipes and craft fallbacks of its own pack and of everything
it requires, in dependency order and then in the order the files list them.
That is *content order*, and everything here that has to break a tie breaks it
by that order, so a replay picks the same recipe every time.

Nothing in here mutates the playthrough.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from mace.content.ids import qualify, split
from mace.engine.conditions import RuleError
from mace.engine.context import RuleContext
from mace.model import (
    CraftFallback,
    CraftingRules,
    Entity,
    Recipe,
    RecipePart,
    Verb,
)

__all__ = [
    "Holdings",
    "Option",
    "Part",
    "ScopedFallback",
    "Scoped",
    "definition_of",
    "fallbacks_in_scope",
    "find_recipe",
    "help_level",
    "holdings",
    "parts_in",
    "parts_of",
    "provides",
    "recipe_verb",
    "recipes_in_scope",
    "rules",
]


@dataclass(frozen=True, slots=True)
class Scoped:
    """A recipe, with where it lives.

    Attributes
    ----------
    id : str
        The qualified recipe id.
    pack : str
        The pack that defines it, which its bare references resolve against.
    recipe : Recipe
        The definition.
    """

    id: str
    pack: str
    recipe: Recipe


@dataclass(frozen=True, slots=True)
class ScopedFallback:
    """A craft fallback, with where it lives.

    Attributes
    ----------
    id : str
        The qualified fallback id.
    pack : str
        The pack that defines it, which its bare references resolve against.
    fallback : CraftFallback
        The definition.
    """

    id: str
    pack: str
    fallback: CraftFallback


@dataclass(frozen=True, slots=True)
class Option:
    """One thing that would fill a part, resolved against its own pack.

    Attributes
    ----------
    item : str or None
        The qualified item id.
    tag : str or None
        The tag. Exactly one of the two.
    """

    item: str | None
    tag: str | None


@dataclass(frozen=True, slots=True)
class Part:
    """One thing a recipe asks for, resolved against its own pack.

    Attributes
    ----------
    index : int
        Its position on the know-how card, counting from 1: what is used
        first, then what is worked on.
    role : {'using', 'target'}
        Which list it came from.
    options : tuple of Option
        What would fill it: one option, or the alternatives of an `anyOf`.
    qty : int
        How many.
    label : str
        How the card names it.
    consumed : bool
        Whether making the recipe uses it up.
    authored : bool
        Whether the author wrote the label (rather than it being worked out
        from the item or tag), so it is safe to say without naming an item.
    """

    index: int
    role: str
    options: tuple[Option, ...]
    qty: int
    label: str
    consumed: bool
    authored: bool = False

    @property
    def item(self) -> str | None:
        """The item a single-option part names.

        Returns
        -------
        str or None
            None for a tag part, and for alternatives.
        """
        return self.options[0].item if len(self.options) == 1 else None

    @property
    def tag(self) -> str | None:
        """The tag a single-option part names.

        Returns
        -------
        str or None
            None for an item part, and for alternatives.
        """
        return self.options[0].tag if len(self.options) == 1 else None

    @property
    def tool(self) -> bool:
        """Whether the part is a thing used rather than worked on.

        Returns
        -------
        bool
            True for the `using` role.
        """
        return self.role == "using"

    @property
    def called(self) -> str:
        """The part named for a message: its label, with its count over one.

        Returns
        -------
        str
            `kindling ×3`, or `a sharp stone`.
        """
        return self.label if self.qty == 1 else f"{self.label} ×{self.qty}"


@dataclass(frozen=True, slots=True)
class Holdings:
    """What the player has to work with.

    Equipped gear is not in the pack, but it is not out of reach either: it
    can be selected as a tool, and it is used for a part when nothing else
    fills it. Fixtures at the player's location are in reach too: a campfire to
    strike a spark into, a lean-to to lash vines onto.

    Attributes
    ----------
    carried : dict
        Qualified item id to how many are in the pack.
    worn : dict
        Qualified item id to how many are equipped.
    around : dict
        Qualified entity id to how many such fixtures are at the player's
        location. Only those some recipe could use.
    """

    carried: dict[str, int]
    worn: dict[str, int]
    around: dict[str, int] = field(default_factory=dict)

    def held(self, item: str) -> int:
        """How many of a thing the player can use: pack, body and surroundings.

        Parameters
        ----------
        item : str
            Qualified entity id.

        Returns
        -------
        int
            The count.
        """
        return (
            self.carried.get(item, 0)
            + self.worn.get(item, 0)
            + self.around.get(item, 0)
        )

    def kinds(self) -> list[str]:
        """Every kind of thing within reach, in id order.

        Returns
        -------
        list of str
            Qualified entity ids.
        """
        return sorted({*self.carried, *self.worn, *self.around})

    def pack_kinds(self) -> list[str]:
        """Every kind of thing in the pack or worn, in id order.

        Returns
        -------
        list of str
            Qualified item ids.
        """
        return sorted({*self.carried, *self.worn})

    def tier(self, item: str) -> int:
        """How readily a thing is used for a part nobody has chosen.

        Parameters
        ----------
        item : str
            Qualified entity id.

        Returns
        -------
        int
            0 for what is in the pack, 1 for a fixture around, 2 for what is
            only worn. Lower is used first.
        """
        if self.carried.get(item, 0) > 0:
            return 0
        if self.around.get(item, 0) > 0:
            return 1
        return 2


def rules(context: RuleContext) -> CraftingRules | None:
    """The game's crafting rules, or None when crafting is off.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    CraftingRules or None
        The rules in force.
    """
    return context.game.rules.crafting


def help_level(context: RuleContext) -> str:
    """How much the game helps this player right now.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    str
        `strict`, `guided` or `open`: the player's own choice if they made one,
        else the game's. `strict` when crafting is off.
    """
    chosen = context.state.craft_help
    if chosen is not None:
        return chosen
    found = rules(context)
    return "strict" if found is None else found.help


def recipes_in_scope(context: RuleContext) -> list[Scoped]:
    """Every recipe the game can see, in content order.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of Scoped
        Dependencies first, then the game's own pack; within a pack, in the
        order its files list them.
    """
    found: list[Scoped] = []
    for pack in context.library.reachable(context.state.pack).packs:
        for local_id, recipe in pack.recipes.items():
            found.append(Scoped(qualify(pack.id, local_id), pack.id, recipe))
    return found


def fallbacks_in_scope(context: RuleContext) -> list[ScopedFallback]:
    """Every craft fallback the game can see, in content order.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of ScopedFallback
        Dependencies first, then the game's own pack; within a pack, in the
        order its files list them.
    """
    return [
        ScopedFallback(qualify(pack.id, local_id), pack.id, fallback)
        for pack in context.library.reachable(context.state.pack).packs
        for local_id, fallback in pack.craft_fallbacks.items()
    ]


def recipe_verb(context: RuleContext, scoped: Scoped) -> tuple[str, Verb] | None:
    """The verb a recipe is named for, if it names one.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    tuple of (str, Verb) or None
        The qualified id and definition. None when the recipe has no verb, and
        also when it names nothing (validation reports that; a hint that
        tripped over it would hide the real message).
    """
    from mace.content import ContentError

    if scoped.recipe.verb is None:
        return None
    try:
        verb_id = context.library.resolve(
            scoped.recipe.verb, "verbs", within=scoped.pack
        )
    except ContentError:
        return None
    pack_id, local_id = split(verb_id)
    if pack_id is None:
        return None
    found = context.library.pack(pack_id).verbs.get(local_id)
    return None if found is None else (verb_id, found)


def find_recipe(context: RuleContext, reference: str) -> Scoped:
    """Look a recipe up by the reference a player or a front-end sent.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    reference : str
        Bare or qualified.

    Returns
    -------
    Scoped
        The recipe.

    Raises
    ------
    RuleError
        If it names nothing.
    """
    from mace.content import ContentError

    try:
        wanted = context.qualify(reference, "recipes")
    except ContentError as error:
        raise RuleError(error.message) from error
    for one in recipes_in_scope(context):
        if one.id == wanted:
            return one
    raise RuleError(f"`{reference}` is not a recipe in this game")


def definition_of(context: RuleContext, item: str) -> Entity:
    """The content definition of an item, by qualified id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    item : str
        Qualified item id.

    Returns
    -------
    Entity
        The definition.

    Raises
    ------
    RuleError
        If the content is no longer there.
    """
    pack_id, local_id = split(item)
    found = None
    if pack_id is not None:
        found = context.library.pack(pack_id).entities.get(local_id)
    if found is None:
        raise RuleError(f"`{item}` is not an item any more")
    return found


def holdings(context: RuleContext) -> Holdings:
    """What the protagonist is carrying, wearing and standing among.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Holdings
        Counts by qualified id.
    """
    player = context.state.protagonist
    worn: dict[str, int] = {}
    for _slot, item in sorted(player.equipment.items()):
        worn[item] = worn.get(item, 0) + 1
    return Holdings(
        carried={item: qty for item, qty in player.inventory.items() if qty > 0},
        worn=worn,
        around=_around(context),
    )


def _around(context: RuleContext) -> dict[str, int]:
    """The fixtures here that some recipe names, by id or by tag.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    dict
        Qualified fixture id to how many are at the player's location. Empty
        when crafting is off.
    """
    if rules(context) is None:
        return {}
    here: dict[str, int] = {}
    for entity in context.state.here():
        if context.definition(entity).kind == "fixture":
            here[entity.definition] = here.get(entity.definition, 0) + 1
    if not here:
        return {}
    wanted = [
        part
        for scoped in recipes_in_scope(context)
        for part in parts_of(context, scoped)
    ]
    return {
        kind: qty
        for kind, qty in here.items()
        if any(provides(context, part, kind) for part in wanted)
        or any(
            _fallback_names(context, kind, one) for one in fallbacks_in_scope(context)
        )
    }


def _fallback_names(context: RuleContext, kind: str, scoped: ScopedFallback) -> bool:
    """Whether a craft fallback asks about a kind of thing, in either role.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    kind : str
        Qualified entity id.
    scoped : ScopedFallback
        The fallback.

    Returns
    -------
    bool
        True when one of its role matches is this item or a tag it carries.
    """
    for role in (scoped.fallback.using, scoped.fallback.targets):
        if role is None:
            continue
        match = role.if_all or role.if_any
        assert match is not None
        if match.tag is not None:
            if match.tag in definition_of(context, kind).tags:
                return True
        elif match.item is not None:
            if (
                context.library.resolve(match.item, "entities", within=scoped.pack)
                == kind
            ):
                return True
    return False


def parts_of(context: RuleContext, scoped: Scoped) -> tuple[Part, ...]:
    """Resolve a recipe's `using` and `targets` into parts.

    References resolve against the recipe's own pack, not the game's: a
    library's recipe names the library's items bare.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    tuple of Part
        What is used in the order written, then what is worked on.
    """
    recipe = scoped.recipe
    rows = [(one, "using") for one in recipe.using] + [
        (one, "target") for one in recipe.targets
    ]
    return tuple(
        part_of(context, scoped.pack, row, role, index)
        for index, (row, role) in enumerate(rows, start=1)
    )


def parts_in(
    context: RuleContext,
    scoped: Scoped,
    rows: Sequence[RecipePart],
    role: str,
    start: int,
) -> list[Part]:
    """Resolve some loose rows of a recipe's pack into parts.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe whose pack the rows resolve in.
    rows : sequence of RecipePart
        The rows.
    role : str
        The role they are in.
    start : int
        The index of the first.

    Returns
    -------
    list of Part
        One per row.
    """
    return [
        part_of(context, scoped.pack, row, role, index)
        for index, row in enumerate(rows, start=start)
    ]


def part_of(
    context: RuleContext, pack: str, row: RecipePart, role: str, index: int
) -> Part:
    """Resolve one row into a part.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    pack : str
        The pack the row was written in.
    row : RecipePart
        What was written.
    role : str
        `using` or `target`.
    index : int
        Its position on the card.

    Returns
    -------
    Part
        The part. A part is used up by default when it is worked on, and kept
        when it is used.
    """
    library = context.library
    options = tuple(
        Option(
            (
                None
                if one.item is None
                else library.resolve(one.item, "entities", within=pack)
            ),
            one.tag,
        )
        for one in row.options()
    )
    if row.label is not None:
        label = row.label
    else:
        label = " or ".join(
            (
                definition_of(context, one.item).name
                if one.item is not None
                else str(one.tag).replace("-", " ")
            )
            for one in options
        )
    return Part(
        index=index,
        role=role,
        options=options,
        qty=row.qty,
        label=label,
        consumed=(role == "target") if row.consumed is None else row.consumed,
        authored=row.label is not None,
    )


def provides(context: RuleContext, part: Part, item: str) -> bool:
    """Whether an item can fill a part.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    part : Part
        The part.
    item : str
        Qualified item id.

    Returns
    -------
    bool
        True for the very item an option names, or for anything carrying the
        tag of an option.
    """
    for option in part.options:
        if option.item is not None:
            if item == option.item:
                return True
            continue
        try:
            if option.tag in definition_of(context, item).tags:
                return True
        except RuleError:
            continue
    return False
