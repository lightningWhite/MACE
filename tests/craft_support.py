"""Small packs for the crafting tests, built on disk like every other test pack."""

from pathlib import Path
from typing import Any

from conftest import game_pack
from mace.content import Library, load_library
from mace.engine.actions import Action
from mace.engine.state import GameState
from mace.engine.step import StepResult, begin, step

PACKS = Path(__file__).resolve().parent.parent / "packs"


def item(
    item_id: str,
    *tags: str,
    value: float | None = None,
    slot: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """An item definition.

    Parameters
    ----------
    item_id : str
        Its id.
    *tags : str
        Its tags.
    value : float or None
        Its `baseValue`.
    slot : str or None
        An `equipSlot`, to make it wearable.
    name : str or None
        Its name; the id with spaces by default.

    Returns
    -------
    dict
        An entity definition.
    """
    props: dict[str, Any] = {}
    if value is not None:
        props["baseValue"] = value
    if slot is not None:
        props["equipSlot"] = slot
    return {
        "id": item_id,
        "kind": "item",
        "name": name or item_id.replace("-", " ").title(),
        "tags": list(tags),
        "item": props,
    }


def hero(**carrying: int) -> dict[str, Any]:
    """The protagonist, carrying some things.

    Parameters
    ----------
    **carrying : int
        Item id (underscores for hyphens) to how many.

    Returns
    -------
    dict
        An entity definition.
    """
    return {
        "id": "hero",
        "kind": "actor",
        "name": "Hero",
        "playable": True,
        "stats": {
            "hitpoints": {"base": 20, "max": 20},
            "stamina": {"base": 10, "max": 10},
        },
        "inventory": [
            {"item": name.replace("_", "-"), "qty": qty}
            for name, qty in carrying.items()
        ],
    }


#: The things most tests are made of.
ITEMS: list[dict[str, Any]] = [
    item("branch", "straight-stick", "kindling", value=1),
    item("twig", "kindling", value=0),
    item("flint", "sharp-stone", value=5),
    item("obsidian", "sharp-stone", value=1, slot="mainHand"),
    item("vine", "cordage", value=1),
    item("moss", "tinder", value=0),
    item("striker", "striker", value=3),
    item("rock", value=0),
    item("spear", "weapon", value=4),
    item("frame", value=1),
    item("ember", value=0),
    item("knife", "blade", value=3),
]

VERBS: list[dict[str, Any]] = [
    {"id": "lash", "name": "Lash", "prompt": "Bind them together"},
    {"id": "strike", "name": "Strike", "minutes": 10},
    {
        "id": "whittle",
        "name": "Whittle",
        "needs": [{"hasItem": {"item": "knife"}}],
        "cannot": "You'd need a knife for that.",
    },
]

RECIPES: list[dict[str, Any]] = [
    {
        "id": "spear",
        "name": "Spear",
        "verb": "lash",
        "inputs": [
            {"tag": "straight-stick", "label": "a straight stick"},
            {"tag": "sharp-stone", "label": "a sharp stone"},
            {"tag": "cordage", "label": "something to bind with"},
        ],
        "output": [{"item": "spear"}],
        "minutes": 45,
        "say": "You lash it together. It is {name}.",
    },
    {
        "id": "fire",
        "name": "Fire",
        "verb": "strike",
        "inputs": [
            {"tag": "tinder", "label": "dry tinder"},
            {"tag": "kindling", "label": "kindling", "qty": 3},
        ],
        "tools": [{"item": "striker"}],
        "output": [{"item": "ember"}],
        "minutes": 30,
    },
]


def library(
    root: Path,
    *,
    carrying: dict[str, int] | None = None,
    crafting: Any = True,
    recipes: list[dict[str, Any]] | None = None,
    verbs: list[dict[str, Any]] | None = None,
    items: list[dict[str, Any]] | None = None,
    extra: dict[str, Any] | None = None,
) -> Library:
    """A small game with a Workbench.

    Parameters
    ----------
    root : Path
        Where to write it.
    carrying : dict or None
        What the hero starts with, item id to quantity.
    crafting : object
        The value of `game.rules.crafting`; None leaves it out entirely.
    recipes, verbs, items : list or None
        Content to use instead of the defaults.
    extra : dict or None
        More collections to put in the world file (scenes, say).

    Returns
    -------
    Library
        The loaded library.
    """
    rules = {} if crafting is None else {"crafting": crafting}
    world: dict[str, Any] = {
        "entities": [
            hero(**(carrying or {})),
            *(ITEMS if items is None else items),
        ],
        "verbs": VERBS if verbs is None else verbs,
        "recipes": RECIPES if recipes is None else recipes,
        **(extra or {}),
    }
    game_pack(root, game={"rules": rules}, world=world)
    return load_library(root / "tiny")


def opened(root: Path, **kwargs: Any) -> tuple[Library, GameState]:
    """Open a playthrough of a small crafting game.

    Parameters
    ----------
    root : Path
        Where to write it.
    **kwargs
        Passed to `library`.

    Returns
    -------
    tuple of (Library, GameState)
        The library and the opening state.
    """
    lib = library(root, **kwargs)
    return lib, begin(lib, "tiny").state


def act(state: GameState, lib: Library, action: Action) -> StepResult:
    """Take one action.

    Parameters
    ----------
    state : GameState
        The playthrough.
    lib : Library
        The library.
    action : Action
        What to do.

    Returns
    -------
    StepResult
        The step's result.
    """
    return step(state, action, lib)


def kinds(result: StepResult) -> list[str]:
    """The kinds of event a step produced, in order.

    Parameters
    ----------
    result : StepResult
        The step.

    Returns
    -------
    list of str
        Event kinds.
    """
    return [event.kind for event in result.events]


def payload(result: StepResult, kind: str) -> dict[str, Any]:
    """The payload of the first event of a kind.

    Parameters
    ----------
    result : StepResult
        The step.
    kind : str
        The event kind.

    Returns
    -------
    dict
        Its payload.
    """
    return next(event for event in result.events if event.kind == kind).payload()


def held(state: GameState) -> dict[str, int]:
    """What the hero carries, by local id.

    Parameters
    ----------
    state : GameState
        The playthrough.

    Returns
    -------
    dict
        Local item id to quantity.
    """
    return {key.split(":")[1]: qty for key, qty in state.protagonist.inventory.items()}
