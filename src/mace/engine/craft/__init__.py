"""Crafting: making things by discovery (docs/15-crafting.md).

The step runner only dispatches to this package. Matching is `matching`,
Make's choice of parts is `make`, know-how is `know`, and the clock's side of
it is `minutes`; `work` is the two actions that tie them together.
"""

from mace.engine.craft.know import knows, learn, starting_recipes
from mace.engine.craft.make import PartPlan, Plan, plan
from mace.engine.craft.matching import Matched, Short, match
from mace.engine.craft.minutes import ticks_for
from mace.engine.craft.place import expire, settle
from mace.engine.craft.scope import (
    Holdings,
    Part,
    Scoped,
    definition_of,
    find_recipe,
    find_verb,
    help_level,
    holdings,
    parts_of,
    recipe_verb,
    recipes_in_scope,
    rules,
    shadowing,
    usable,
    verbs_in_scope,
)
from mace.engine.craft.think import glimpse, makeable, think
from mace.engine.craft.use import groups, of_use
from mace.engine.craft.warmth import warmth
from mace.engine.craft.work import Result, craft, make

__all__ = [
    "Holdings",
    "Matched",
    "Part",
    "PartPlan",
    "Plan",
    "Result",
    "Scoped",
    "Short",
    "craft",
    "definition_of",
    "expire",
    "find_recipe",
    "find_verb",
    "glimpse",
    "groups",
    "help_level",
    "holdings",
    "knows",
    "learn",
    "make",
    "makeable",
    "match",
    "of_use",
    "parts_of",
    "plan",
    "recipes_in_scope",
    "recipe_verb",
    "rules",
    "shadowing",
    "settle",
    "starting_recipes",
    "think",
    "ticks_for",
    "usable",
    "verbs_in_scope",
    "warmth",
]
