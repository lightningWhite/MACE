"""One worked example per condition and effect tag.

Each entry is a set of wizard answers (see `mace.wizard.builders`) that builds
a valid example of the tag. They feed two things that must agree: the
vocabulary in `mace brief`, which shows Claude one example of every tag, and
the builder tests, which prove every recipe builds valid content. Keeping one
table means an example in the brief is always one the builders accept.
"""

from typing import Any

__all__ = ["CONDITION_EXAMPLES", "EFFECT_EXAMPLES"]

#: Answers good enough to build each condition, by tag.
CONDITION_EXAMPLES: dict[str, dict[str, Any]] = {
    "hasItem": {"item": "gold"},
    "atLocation": {"location": "home"},
    "statAtLeast": {"stat": "strength", "value": 40},
    "statAtMost": {"stat": "stamina", "value": 5},
    "flag": {"entity": "gorm", "flag": "has-spoken"},
    "weather": {"": ["rain"]},
    "weatherTag": {"": ["wet"]},
    "season": {"": ["autumn"]},
    "dayPart": {"": ["dawn"]},
    "questComplete": {"": "the-summons"},
    "questFailed": {"": "the-summons"},
    "scenePlayed": {"": "the-ferryman-speaks"},
    "knowsRecipe": {"": "crude-spear"},
    "nearby": {"tag": "heat"},
    "holding": {"tag": "blade"},
    "questStage": {"quest": "the-summons", "stage": "set-out"},
    "chance": {"": 0.15},
    "all": {"": [{"chance": 0.5}, {"season": ["autumn"]}]},
    "any": {"": [{"chance": 0.5}, {"season": ["autumn"]}]},
    "not": {"": {"chance": 0.5}},
    "expr": {"": "world.day > 7"},
    "priceOf": {"good": "grain", "above": 1.5},
}

#: The same, for effects.
EFFECT_EXAMPLES: dict[str, dict[str, Any]] = {
    "giveItem": {"item": "gold"},
    "takeItem": {"item": "gold"},
    "equip": {"item": "mail-shirt"},
    "unequip": {"item": "ring-of-shadows"},
    "transferContents": {"from": "gorm"},
    "setDisposition": {"actor": "gorm", "to": "friendly"},
    "adjustNeed": {"need": "hunger", "delta": -35},
    "adjustStat": {"stat": "hitpoints", "delta": -8},
    "setStat": {"stat": "hitpoints", "value": 20},
    "raiseMax": {"stat": "stamina", "amount": 5},
    "applyModifier": {"stat": "speed", "add": 5, "ticks": 12},
    "clearModifier": {"label": "Elixir of Haste"},
    "combatState": {"state": "warded", "exchanges": 3},
    "damage": {"amount": 8},
    "rest": {},
    "marketShock": {"mult": 2.5, "decayTicks": 600},
    "move": {"to": "home"},
    "reveal": {"location": "castle"},
    "advanceTime": {"ticks": 4},
    "closeRoute": {"route": "road"},
    "openRoute": {"": "road"},
    "setRouteTicks": {"route": "road", "ticks": 12},
    "setLight": {"": 0.2},
    "spawnEntity": {"entity": "gorm"},
    "spawnFront": {"front": "gale", "at": "lowlands"},
    "startCombat": {"against": ["gorm"]},
    "attachAlly": {"entity": "gorm"},
    "dismissAlly": {"entity": "gorm"},
    "advanceQuest": {"quest": "the-summons"},
    "setFlag": {"entity": "gorm", "flag": "has-spoken"},
    "setName": {"actor": "player", "name": "Edran"},
    "setVar": {"name": "kingWarned", "value": "yes"},
    "say": {"": "The troll grunts."},
    "playScene": {"": "victory"},
    "learnRecipe": {"": "crude-spear"},
    "learnVerb": {"": "combine"},
    "place": {"entity": "campfire"},
    "removeEntity": {"entity": "campfire"},
    "replaceEntity": {"entity": "campfire", "with": "embers"},
    "fireEvent": {"": "the-storm"},
    "setPressure": {"event": "the-storm", "value": 0.8},
    "tellNews": {},
    "endGame": {},
    "restart": {},
}
