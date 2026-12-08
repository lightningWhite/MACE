"""What crafting can see: the recipes and verbs in scope, and what is held.

A game sees the recipes and verbs of its own pack and of everything it
requires, in dependency order and then in the order the files list them. That
is *content order*, and everything here that has to break a tie breaks it by
that order, so a replay picks the same recipe every time.

Nothing in here mutates the playthrough.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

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
    "help_level",
    "holdings",
    "parts_of",
    "provides",
    "recipes_in_scope",
    "recipe_verb",
    "usable_verb",
    "resolve_verb",
    "rules",
    "shadowing",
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


def shadowing(context: RuleContext) -> Mapping[str, str]:
    """Which verbs are hidden behind a nearer one with the same local id.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    mapping
        Each hidden qualified verb id to the verb that hides it
        (`Library.verb_shadowing`).
    """
    return context.library.verb_shadowing(context.state.pack)


def resolve_verb(context: RuleContext, reference: str, within: str) -> str:
    """Resolve a verb reference, then to the verb that shadows it.

    The one way anything in crafting turns a verb written in content (a
    recipe's `verb`, a near miss's) into the verb that is meant.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    reference : str
        Bare or qualified.
    within : str
        The pack the reference was written in.

    Returns
    -------
    str
        The qualified id.
    """
    resolved = context.library.resolve(reference, "verbs", within=within)
    return shadowing(context).get(resolved, resolved)


def recipe_verb(context: RuleContext, scoped: Scoped) -> str:
    """The qualified verb a recipe is tried with, after shadowing.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    str
        The verb it resolves to, or the verb that shadows that one.
    """
    return resolve_verb(context, scoped.recipe.verb, scoped.pack)


def verbs_in_scope(context: RuleContext) -> list[tuple[str, Verb]]:
    """Every verb the game can see, in content order, nearest only.

    Parameters
    ----------
    context : RuleContext
        The playthrough.

    Returns
    -------
    list of tuple of (str, Verb)
        Qualified id and definition. A verb shadowed by a nearer one with the
        same local id (see `shadowing`) is not listed.
    """
    hidden = shadowing(context)
    found: list[tuple[str, Verb]] = []
    for pack in context.library.reachable(context.state.pack).packs:
        for local_id, verb in pack.verbs.items():
            verb_id = qualify(pack.id, local_id)
            if verb_id not in hidden:
                found.append((verb_id, verb))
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
    # Naming a shadowed verb means the verb that shadows it.
    wanted = shadowing(context).get(wanted, wanted)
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
    }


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


def usable(context: RuleContext, verb_id: str, verb: Verb) -> bool:
    """Whether the player can use a verb at the Workbench at all.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    verb_id : str
        Qualified verb id.
    verb : Verb
        Its definition.

    Returns
    -------
    bool
        False for a gathering-only verb, and for one with `known: false` that
        no `learnVerb` has unhidden.
    """
    if verb.for_ == "gather":
        return False
    return verb.known or verb_id in context.state.known_verbs


def usable_verb(context: RuleContext, scoped: Scoped) -> str | None:
    """The verb a recipe is tried with, if the player can use it at the Workbench.

    Parameters
    ----------
    context : RuleContext
        The playthrough.
    scoped : Scoped
        The recipe.

    Returns
    -------
    str or None
        The qualified verb id; None when the verb is gathering-only or not
        yet known, and also when it names nothing (validation reports that;
        a hint that tripped over it would hide the real message).
    """
    from mace.content import ContentError

    try:
        verb_id = recipe_verb(context, scoped)
        _, verb = find_verb(context, verb_id)
    except (ContentError, RuleError):
        return None
    return verb_id if usable(context, verb_id, verb) else None
