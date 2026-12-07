"""What crafting can see: the recipes and verbs in scope, and what is held.

A game sees the recipes and verbs of its own pack and of everything it
requires, in dependency order and then in the order the files list them. That
is *content order*, and everything here that has to break a tie breaks it by
that order, so a replay picks the same recipe every time.

Nothing in here mutates the playthrough.
"""

from __future__ import annotations

from dataclasses import dataclass

from mace.content.ids import qualify, split
from mace.engine.conditions import RuleError
from mace.engine.context import RuleContext
from mace.model import CraftingRules, Entity, Recipe, Verb

__all__ = [
    "Holdings",
    "Part",
    "Scoped",
    "definition_of",
    "find_recipe",
    "find_verb",
    "holdings",
    "parts_of",
    "provides",
    "recipes_in_scope",
    "rules",
    "verbs_in_scope",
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
class Part:
    """One thing a recipe asks for, resolved against its own pack.

    Attributes
    ----------
    index : int
        Its position on the know-how card, counting from 1: inputs first,
        then tools.
    item : str or None
        The qualified item id, for a part that names one item.
    tag : str or None
        The tag, for a part that accepts anything carrying it.
    qty : int
        How many.
    label : str
        How the card names it.
    consumed : bool
        Whether making the recipe uses it up.
    tool : bool
        Whether it came from the recipe's `tools`.
    """

    index: int
    item: str | None
    tag: str | None
    qty: int
    label: str
    consumed: bool
    tool: bool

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
    fills it.

    Attributes
    ----------
    carried : dict
        Qualified item id to how many are in the pack.
    worn : dict
        Qualified item id to how many are equipped.
    """

    carried: dict[str, int]
    worn: dict[str, int]

    def held(self, item: str) -> int:
        """How many of an item the player has, pack and body together.

        Parameters
        ----------
        item : str
            Qualified item id.

        Returns
        -------
        int
            The count.
        """
        return self.carried.get(item, 0) + self.worn.get(item, 0)

    def kinds(self) -> list[str]:
        """Every kind of thing held, in id order.

        Returns
        -------
        list of str
            Qualified item ids.
        """
        return sorted({*self.carried, *self.worn})

    def equipped_only(self, item: str) -> bool:
        """Whether every copy of an item is one the player is wearing.

        Parameters
        ----------
        item : str
            Qualified item id.

        Returns
        -------
        bool
            True when none is in the pack.
        """
        return self.carried.get(item, 0) == 0 and self.worn.get(item, 0) > 0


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


def verbs_in_scope(context: RuleContext) -> list[tuple[str, Verb]]:
    """Every verb the game can see, in content order.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of tuple of (str, Verb)
        Qualified id and definition.
    """
    found: list[tuple[str, Verb]] = []
    for pack in context.library.reachable(context.state.pack).packs:
        for local_id, verb in pack.verbs.items():
            found.append((qualify(pack.id, local_id), verb))
    return found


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


def find_verb(context: RuleContext, reference: str) -> tuple[str, Verb]:
    """Look a verb up by the reference a player or a front-end sent.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    reference : str
        Bare or qualified.

    Returns
    -------
    tuple of (str, Verb)
        Qualified id and definition.

    Raises
    ------
    RuleError
        If it names nothing.
    """
    from mace.content import ContentError

    try:
        wanted = context.qualify(reference, "verbs")
    except ContentError as error:
        raise RuleError(error.message) from error
    for verb_id, verb in verbs_in_scope(context):
        if verb_id == wanted:
            return verb_id, verb
    raise RuleError(f"`{reference}` is not a verb in this game")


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
    """What the protagonist is carrying and wearing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    Holdings
        Counts by qualified item id.
    """
    player = context.state.protagonist
    worn: dict[str, int] = {}
    for _slot, item in sorted(player.equipment.items()):
        worn[item] = worn.get(item, 0) + 1
    return Holdings(
        carried={item: qty for item, qty in player.inventory.items() if qty > 0},
        worn=worn,
    )


def parts_of(context: RuleContext, scoped: Scoped) -> tuple[Part, ...]:
    """Resolve a recipe's inputs and tools into parts.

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
        Inputs in the order written, then tools.
    """
    recipe = scoped.recipe
    library = context.library
    parts: list[Part] = []
    rows = [(one, False) for one in recipe.inputs] + [
        (one, True) for one in recipe.tools
    ]
    for index, (row, tool) in enumerate(rows, start=1):
        item = (
            None
            if row.item is None
            else library.resolve(row.item, "entities", within=scoped.pack)
        )
        if row.label is not None:
            label = row.label
        elif item is not None:
            label = definition_of(context, item).name
        else:
            assert row.tag is not None
            label = row.tag.replace("-", " ")
        parts.append(
            Part(
                index=index,
                item=item,
                tag=row.tag,
                qty=row.qty,
                label=label,
                consumed=(not tool) if row.consumed is None else row.consumed,
                tool=tool,
            )
        )
    return tuple(parts)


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
        True for the very item a part names, or for anything carrying its tag.
    """
    if part.item is not None:
        return item == part.item
    try:
        return part.tag in definition_of(context, item).tags
    except RuleError:
        return False
