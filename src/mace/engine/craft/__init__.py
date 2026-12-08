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
    Option,
    Part,
    Scoped,
    ScopedFallback,
    definition_of,
    fallbacks_in_scope,
    find_recipe,
    help_level,
    holdings,
    parts_of,
    recipe_verb,
    recipes_in_scope,
    rules,
)
from mace.engine.craft.think import glimpse, makeable, think
from mace.engine.craft.use import groups
from mace.engine.craft.warmth import warmth
from mace.engine.craft.work import Result, craft, make

__all__ = [
    "Holdings",
    "Matched",
    "Option",
    "Part",
    "PartPlan",
    "Plan",
    "Result",
    "Scoped",
    "ScopedFallback",
    "Short",
    "craft",
    "definition_of",
    "expire",
    "fallbacks_in_scope",
    "find_recipe",
    "glimpse",
    "groups",
    "help_level",
    "holdings",
    "knows",
    "learn",
    "make",
    "makeable",
    "match",
    "parts_of",
    "plan",
    "recipes_in_scope",
    "recipe_verb",
    "rules",
    "settle",
    "starting_recipes",
    "think",
    "ticks_for",
    "warmth",
]
