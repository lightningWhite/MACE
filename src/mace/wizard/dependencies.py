"""What a game needs, and what gives it: the requires/provides reading.

Every condition in a pack is something the player must *have* — an item, a
flag, a quest stage, a place — and every effect is something that *gives* one.
Lay those side by side and a game's shape falls out: a scene that asks for a
locket nothing hands out, or a chapel that only opens for the locket that is
lying inside it. This module does that reading, and nothing else. It is not a
solver. It cannot say a game is winnable; it can say, with some care, where it
plainly is not.

The pieces:

- A **key** is a thing a condition can ask for: an item, a flag, a quest stage
  (or a quest being complete), a place, or a scene having been reached.
- A **gate** is a thing that asks for keys and gives keys — a scene, a choice
  in one, a quest stage finishing, an exit, a route, the start of the game,
  and the game's own `winConditions`, which is the **goal** every chart ends
  at.
- The **analysis** plays the graph forward optimistically (a condition it
  cannot see through counts as met) to find what can be had at all, and reads
  three kinds of finding off the result: a missing key, a deadlock, and a flag
  that is set and never checked.

The validator runs this, so the chart and the problem list cannot disagree.
Everything here is plain Python over the compiled content — no files, no clock,
no randomness — so it runs in a browser tab as readily as a terminal.

See docs/decisions/0011-story-first-authoring.md and
docs/09-authoring-and-wizard.md § The dependency chart.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import TYPE_CHECKING, Any

from mace.content import ContentError, Library, LoadedPack
from mace.content.library import COLLECTION_MODELS
from mace.content.validation import references
from mace.engine.expr import Expression
from mace.model import Condition, Effect, Entity
from mace.model.base import ContentModel
from mace.wizard.language import Names, say_condition

if TYPE_CHECKING:
    from mace.wizard.project import Project

__all__ = [
    "CONDITION_ROLES",
    "EFFECT_ROLES",
    "Analysis",
    "Finding",
    "Gate",
    "Key",
    "Req",
    "Branch",
    "analyze",
    "analyze_project",
    "render_mermaid",
    "render_text",
]

#: How the dependency reading treats each condition tag. The guard test holds
#: this table to the vocabulary, so a new tag cannot ship unclassified.
#:
#: - `item`, `flag`, `place`, `stage`, `complete`, `scene`: a **key** the player
#:   needs (`scene`: a scene having been reached).
#: - `all`, `any`, `not`: structure. `any` is alternatives; `not` needs nothing.
#: - `opaque`: something the reading cannot see through. Counts as met, and is
#:   said out loud on the chart ("depends on an expression").
#: - `world`: the weather or the calendar. Not a key; counts as met.
#: - `none`: deliberately not a key (a quest failing is not something to earn).
CONDITION_ROLES: dict[str, str] = {
    "all": "all",
    "any": "any",
    "atLocation": "place",
    "chance": "opaque",
    "dayPart": "world",
    "expr": "opaque",
    "flag": "flag",
    "hasItem": "item",
    "holding": "world",
    "knowsRecipe": "world",
    "nearby": "world",
    "not": "not",
    "priceOf": "opaque",
    "questComplete": "complete",
    "questFailed": "none",
    "questStage": "stage",
    "scenePlayed": "scene",
    "season": "world",
    "statAtLeast": "opaque",
    "statAtMost": "opaque",
    "weather": "world",
    "weatherTag": "world",
}

#: How the dependency reading treats each effect tag.
#:
#: - `item`, `flag`, `place`, `quest`, `scene`: **provides** that kind of key.
#: - `none`: changes the world but gives no key.
EFFECT_ROLES: dict[str, str] = {
    "adjustNeed": "none",
    "adjustStat": "none",
    "advanceQuest": "quest",
    "advanceTime": "none",
    "applyModifier": "none",
    "clearModifier": "none",
    "combatState": "none",
    "attachAlly": "none",
    "closeRoute": "none",
    "damage": "none",
    "dismissAlly": "none",
    "endGame": "none",
    "equip": "none",
    "fireEvent": "none",
    "giveItem": "item",
    "learnRecipe": "none",
    "learnVerb": "none",
    "marketShock": "none",
    "move": "place",
    "openRoute": "place",
    "place": "none",
    "playScene": "scene",
    "raiseMax": "none",
    "rest": "none",
    "removeEntity": "none",
    "replaceEntity": "none",
    "restart": "none",
    "reveal": "none",
    "say": "none",
    "setDisposition": "none",
    "setFlag": "flag",
    "setLight": "none",
    "setName": "none",
    "setPressure": "none",
    "setRouteTicks": "none",
    "setStat": "none",
    "setVar": "none",
    "spawnEntity": "item",
    "spawnFront": "none",
    "startCombat": "scene",
    "takeItem": "none",
    "unequip": "none",
    "tellNews": "none",
    "transferContents": "item",
}

#: Key kinds that a missing-key warning is raised for. Places and scenes are
#: reached in too many ways (journeys, portals, combat, restarts) for "nothing
#: leads here" to be worth saying, and unreached scenes already have a warning.
REPORTED = frozenset({"item", "flag", "stage", "complete"})

#: What each kind of key is called in "nothing in this game ..." messages.
_SUPPLY_VERBS = {
    "item": "gives it",
    "flag": "sets it",
    "stage": "gets the quest there",
    "complete": "completes it",
}

#: The longest chain the text chart will follow before it stops.
MAX_DEPTH = 14


@dataclass(frozen=True, slots=True)
class Key:
    """One thing a condition can ask for.

    Attributes
    ----------
    kind : str
        `item`, `flag`, `place`, `stage`, `complete`, `quest` (a quest having
        been started), or `scene` (a scene having been reached).
    ref : str
        What it is: a qualified id, a flag name, or `quest/stage`.
    """

    kind: str
    ref: str

    @property
    def id(self) -> str:
        """A stable string for this key.

        Returns
        -------
        str
            `kind:ref`.
        """
        return f"{self.kind}:{self.ref}"


@dataclass(frozen=True, slots=True)
class Req:
    """What a gate asks for, as a small tree.

    Attributes
    ----------
    op : str
        `key`, `all`, `any`, `opaque`, or `world`.
    key : Key or None
        For `key`.
    parts : tuple of Req
        For `all` and `any`.
    text : str
        For `opaque` and `world`: what it depends on, in words.
    implicit : bool
        True for the requirement a gate has by *being* where it is — a scene
        asks for being reached, an exit for standing at its start — rather
        than one an author wrote. The chart hides these unless they are
        unmet.
    """

    op: str
    key: Key | None = None
    parts: tuple[Req, ...] = ()
    text: str = ""
    implicit: bool = False

    def leaves(self) -> Iterator[Req]:
        """Every `key`, `opaque`, and `world` leaf beneath this requirement.

        Yields
        ------
        Req
            Each leaf.
        """
        if self.op in {"all", "any"}:
            for part in self.parts:
                yield from part.leaves()
        else:
            yield self

    def met(self, have: set[Key] | frozenset[Key]) -> bool:
        """Whether this is satisfied, given what can be had.

        Parameters
        ----------
        have : set of Key
            The keys on hand.

        Returns
        -------
        bool
            Opaque and world requirements always count as met.
        """
        if self.op == "key":
            return self.key in have
        if self.op == "all":
            return all(part.met(have) for part in self.parts)
        if self.op == "any":
            return any(part.met(have) for part in self.parts)
        return True

    def unmet(self, have: set[Key] | frozenset[Key]) -> set[Key]:
        """The keys standing between this requirement and being met.

        Parameters
        ----------
        have : set of Key
            The keys on hand.

        Returns
        -------
        set of Key
            Empty when met.
        """
        if self.met(have):
            return set()
        if self.op == "key":
            assert self.key is not None
            return {self.key}
        found: set[Key] = set()
        for part in self.parts:
            found |= part.unmet(have)
        return found


@dataclass(frozen=True, slots=True)
class Gate:
    """Something that asks for keys and gives keys.

    Attributes
    ----------
    id : str
        Unique within the graph.
    kind : str
        `start`, `world`, `scene`, `choice`, `stage`, `exit`, `route`,
        `portal`, `placed`, `entity`, or `goal`.
    label : str
        What to call it in a sentence.
    needs : Req or None
        What it asks for.
    gives : tuple of Key
        What it provides.
    pack : str
        The pack it is in.
    collection, object_id, field : str or None
        Where it lives, for a problem to point at.
    """

    id: str
    kind: str
    label: str
    needs: Req | None
    gives: tuple[Key, ...]
    pack: str
    collection: str | None = None
    object_id: str | None = None
    field: str | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    """One thing the reading found wrong.

    Attributes
    ----------
    kind : str
        `missing-key`, `deadlock`, or `dead-end`.
    severity : str
        `error`, `warning`, or `note`.
    message : str
        Phrased for the author.
    pack : str
        The pack it is in.
    collection, object_id, field : str or None
        Where to point.
    """

    kind: str
    severity: str
    message: str
    pack: str
    collection: str | None = None
    object_id: str | None = None
    field: str | None = None

    def record(self) -> dict[str, Any]:
        """Project this finding as plain JSON-safe data.

        Returns
        -------
        dict
            The finding's fields.
        """
        return {
            "kind": self.kind,
            "severity": self.severity,
            "message": self.message,
            "collection": self.collection,
            "id": self.object_id,
            "field": self.field,
        }


@dataclass(slots=True)
class Branch:
    """One line of the chart, with what it rests on beneath it.

    Attributes
    ----------
    id : str
        The key or gate this line stands for.
    lead : str
        How the line is introduced: `needs`, `given by`, `any one of`.
    label : str
        What it is.
    kind : str
        The key's kind, or `gate`, `any`, `goal`.
    status : str
        `ok`, `missing` (nothing gives it), `deadlock`, `blocked`, or
        `again` (shown already, elsewhere on the chart).
    notes : list of str
        Conditions the reading could not see through.
    children : list of Branch
        What this line rests on.
    where : tuple of (str, str) or None
        The authored object this line stands for, as `(collection, local id)`,
        when it is one of this pack's own. A chart opens it on a click.
    """

    id: str
    lead: str
    label: str
    kind: str
    status: str = "ok"
    notes: list[str] = field(default_factory=list)
    children: list[Branch] = field(default_factory=list)
    where: tuple[str, str] | None = None

    def record(self) -> dict[str, Any]:
        """Project this branch as plain JSON-safe data.

        Returns
        -------
        dict
            The branch and its children.
        """
        return {
            "id": self.id,
            "lead": self.lead,
            "label": self.label,
            "kind": self.kind,
            "status": self.status,
            "notes": list(self.notes),
            "where": _where_record(self.where),
            "children": [child.record() for child in self.children],
        }


@dataclass(frozen=True, slots=True)
class Analysis:
    """The graph, what can be had from it, and what is wrong with it.

    Attributes
    ----------
    pack : str
        The pack read.
    gates : tuple of Gate
        Everything that asks for or gives keys, across the pack and what it
        builds on.
    goal : str or None
        The goal gate's id, or None when the pack is not a game.
    achieved : frozenset of Key
        Every key that can be had, reading optimistically.
    provided : frozenset of Key
        Every key something gives, whether or not it can be reached.
    deadlocked : frozenset of Key
        The keys caught in a deadlock.
    findings : tuple of Finding
        What is wrong, in a stable order.
    names : Names
        Turns ids into the words authors used.
    """

    pack: str
    gates: tuple[Gate, ...]
    goal: str | None
    achieved: frozenset[Key]
    provided: frozenset[Key]
    deadlocked: frozenset[Key]
    findings: tuple[Finding, ...]
    names: Names

    @property
    def by_id(self) -> dict[str, Gate]:
        """Gates by id.

        Returns
        -------
        dict
            Id to gate.
        """
        return {gate.id: gate for gate in self.gates}

    def tree(self) -> Branch | None:
        """The chart: the goal, and everything it rests on, backwards.

        Returns
        -------
        Branch or None
            The root, or None when there is no goal.
        """
        if self.goal is None:
            return None
        return _Tracer(self).root()

    def record(self) -> dict[str, Any]:
        """Project the analysis as plain JSON-safe data, for a web chart.

        Returns
        -------
        dict
            `pack`, whether the game `hasGoal` (any win conditions at all),
            the chart `tree`, flat `nodes` and `edges` (edges run from what
            gives to what needs), and the `problems`. A node's `where` is
            `{"collection", "id"}` when it is an object of this pack, which a
            client can open, and null otherwise.
        """
        tree = self.tree()
        nodes: dict[str, dict[str, Any]] = {}
        edges: list[dict[str, str]] = []
        if tree is not None:
            _flatten(tree, nodes, edges)
        goal = self.by_id.get(self.goal) if self.goal is not None else None
        return {
            "pack": self.pack,
            "hasGoal": goal is not None and goal.needs is not None,
            "tree": tree.record() if tree is not None else None,
            "nodes": list(nodes.values()),
            "edges": edges,
            "problems": [finding.record() for finding in self.findings],
        }


def analyze_project(project: Project) -> Analysis:
    """Read a project being authored.

    Parameters
    ----------
    project : Project
        The open project. Compiled in memory; nothing touches the disk.

    Returns
    -------
    Analysis
        The reading of what it compiles to.
    """
    library = project.compile().library
    return analyze(library, library.pack(project.manifest.id))


def analyze(library: Library, pack: LoadedPack) -> Analysis:
    """Read one pack's dependencies.

    Parameters
    ----------
    library : Library
        Every loaded pack.
    pack : LoadedPack
        The pack to read. A pack that is not a game has no start and no goal,
        so it yields an empty reading.

    Returns
    -------
    Analysis
        The graph and its findings.
    """
    names = Names(library, pack.id)
    if not pack.manifest.is_game or pack.game is None:
        return Analysis(
            pack.id, (), None, frozenset(), frozenset(), frozenset(), (), names
        )
    builder = _Builder(library.reachable(pack.id), pack, names)
    gates = tuple(builder.build())
    return _read(pack, gates, builder.goal_id, names, builder.flag_uses)


# ── Reading the graph ─────────────────────────────────────────────────────


def _read(
    pack: LoadedPack,
    gates: tuple[Gate, ...],
    goal: str,
    names: Names,
    flag_uses: _Uses,
) -> Analysis:
    """Play the graph forward and read the findings off it.

    Parameters
    ----------
    pack : LoadedPack
        The pack being read.
    gates : tuple of Gate
        The graph.
    goal : str
        The goal gate's id.
    names : Names
        For wording.
    flag_uses : _Uses
        Where flags are checked.

    Returns
    -------
    Analysis
        The result.
    """
    providers: dict[Key, list[Gate]] = {}
    for gate in gates:
        for key in gate.gives:
            providers.setdefault(key, []).append(gate)

    achieved: set[Key] = set()
    changed = True
    while changed:
        changed = False
        for gate in gates:
            if gate.needs is not None and not gate.needs.met(achieved):
                continue
            for key in gate.gives:
                if key not in achieved:
                    achieved.add(key)
                    changed = True

    findings: list[Finding] = []
    findings.extend(_missing_keys(pack, gates, providers, names))
    deadlocked = _deadlocks(pack, gates, providers, achieved, names, findings)
    findings.extend(_dead_ends(pack, gates, flag_uses, names))
    return Analysis(
        pack.id,
        gates,
        goal,
        frozenset(achieved),
        frozenset(providers),
        frozenset(deadlocked),
        tuple(findings),
        names,
    )


def _missing_keys(
    pack: LoadedPack,
    gates: Sequence[Gate],
    providers: Mapping[Key, list[Gate]],
    names: Names,
) -> Iterator[Finding]:
    """Gates asking for a key that nothing gives.

    An `any` group is only a problem when every alternative in it is: one
    alternative that can be met is a way through.

    Parameters
    ----------
    pack : LoadedPack
        The pack being read; only its own gates are reported.
    gates : sequence of Gate
        The graph.
    providers : mapping
        Key to the gates that give it.
    names : Names
        For wording.

    Yields
    ------
    Finding
        One warning per gate and key.
    """

    def lacking(req: Req) -> list[Key]:
        if req.op == "key":
            key = req.key
            assert key is not None
            gone = key.kind in REPORTED and key not in providers and not req.implicit
            return [key] if gone else []
        if req.op == "all":
            return [key for part in req.parts for key in lacking(part)]
        if req.op == "any":
            groups = [lacking(part) for part in req.parts]
            return [] if any(not group for group in groups) else sum(groups, [])
        return []

    for gate in gates:
        if gate.pack != pack.id or gate.needs is None:
            continue
        seen: set[Key] = set()
        for key in lacking(gate.needs):
            if key in seen:
                continue
            seen.add(key)
            what = _phrase(key, names)
            how = _SUPPLY_VERBS[key.kind]
            yield Finding(
                "missing-key",
                "warning",
                f"{gate.label} requires {what}; nothing in this game {how}",
                gate.pack,
                gate.collection,
                gate.object_id,
                gate.field,
            )


def _deadlocks(
    pack: LoadedPack,
    gates: Sequence[Gate],
    providers: Mapping[Key, list[Gate]],
    achieved: set[Key],
    names: Names,
    findings: list[Finding],
) -> set[Key]:
    """Keys whose every source can only be reached by already having them.

    The rule is deliberately strict, because this is an error and an error
    that is wrong fails somebody's build. A key is deadlocked when it cannot be
    had at all, reading optimistically, and *every* gate that gives it is held
    shut by a chain of keys that leads back to it — with nothing in that chain
    that nobody gives (that is a missing key, a different problem). Anything
    less certain is left alone.

    Parameters
    ----------
    pack : LoadedPack
        The pack being read.
    gates : sequence of Gate
        The graph.
    providers : mapping
        Key to the gates that give it.
    achieved : set of Key
        What can be had.
    names : Names
        For wording.
    findings : list of Finding
        Where to add the errors.

    Returns
    -------
    set of Key
        Every key caught in a deadlock.
    """

    def blockers(key: Key) -> set[Key]:
        out: set[Key] = set()
        for gate in providers.get(key, ()):
            if gate.needs is not None:
                out |= gate.needs.unmet(achieved)
        return out

    def closure(start: set[Key]) -> tuple[set[Key], bool]:
        seen: set[Key] = set()
        queue = deque(start)
        pure = True
        while queue:
            key = queue.popleft()
            if key in seen:
                continue
            seen.add(key)
            if key not in providers:
                pure = False
                continue
            queue.extend(blockers(key))
        return seen, pure

    stuck: set[Key] = set()
    for key in providers:
        if key in achieved:
            continue
        shut = True
        for gate in providers[key]:
            held_by = gate.needs.unmet(achieved) if gate.needs else set()
            reach, pure = closure(held_by)
            if not (held_by and pure and key in reach):
                shut = False
                break
        if shut:
            stuck.add(key)

    # One error per knot, named after a key an author would recognise rather
    # than a place or a scene, which are only how the knot is tied.
    reported: set[Key] = set()
    for key in sorted(stuck, key=lambda one: one.id):
        if key.kind not in REPORTED or key in reported:
            continue
        knot = {other for other in stuck if key in closure({other})[0]}
        reported |= knot
        gate = next(
            (one for one in providers[key] if one.pack == pack.id),
            providers[key][0],
        )
        if gate.pack != pack.id:
            continue
        findings.append(
            Finding(
                "deadlock",
                "error",
                _deadlock_story(key, providers, achieved, names),
                gate.pack,
                gate.collection,
                gate.object_id,
                gate.field,
            )
        )
    return stuck


def _deadlock_story(
    key: Key,
    providers: Mapping[Key, list[Gate]],
    achieved: set[Key],
    names: Names,
) -> str:
    """Say how a deadlock is tied, following the chain back round to its key.

    Parameters
    ----------
    key : Key
        The key the error is named after.
    providers : mapping
        Key to the gates that give it.
    achieved : set of Key
        What can be had.
    names : Names
        For wording.

    Returns
    -------
    str
        A sentence an author can act on.
    """
    steps: list[str] = []
    here = key
    seen: set[Key] = set()
    while here not in seen:
        seen.add(here)
        gate = providers[here][0]
        held = sorted(
            gate.needs.unmet(achieved) if gate.needs else (), key=lambda k: k.id
        )
        # Prefer the way back to where we started; otherwise the first lock.
        back = next((one for one in held if one == key), None)
        onward = back or next((one for one in held if one in providers), None)
        if onward is None:  # pragma: no cover — a deadlock always has a chain
            break
        steps.append(f"{_phrase(here, names)} comes from {gate.label}")
        if onward == key:
            steps.append(f"which needs {_phrase(key, names)}")
            break
        steps.append(f"which needs {_phrase(onward, names)}")
        here = onward
    return (
        f"deadlock: {_phrase(key, names)} can never be had, because "
        + ", ".join(steps)
        + " — nothing else gives any of them"
    )


def _dead_ends(
    pack: LoadedPack, gates: Sequence[Gate], uses: _Uses, names: Names
) -> Iterator[Finding]:
    """Flags that are set and never checked.

    Flags only: an item nothing asks for is often just useful kit, and a quest
    stage moves the story on by itself.

    Parameters
    ----------
    pack : LoadedPack
        The pack being read.
    gates : sequence of Gate
        The graph.
    uses : _Uses
        Where flags are checked.
    names : Names
        For wording.

    Yields
    ------
    Finding
        One note per flag.
    """
    seen: set[str] = set()
    for gate in gates:
        if gate.pack != pack.id or gate.kind in {"start", "world"}:
            continue
        for key in gate.gives:
            if key.kind != "flag" or key.ref in seen:
                continue
            flag = key.ref.partition("/")[2]
            if uses.flag_checked(flag):
                continue
            seen.add(key.ref)
            yield Finding(
                "dead-end",
                "note",
                f"{_phrase(key, names)} is set but nothing checks it",
                gate.pack,
                gate.collection,
                gate.object_id,
                gate.field,
            )


# ── Wording ───────────────────────────────────────────────────────────────


def _phrase(key: Key, names: Names) -> str:
    """Name a key the way an author would.

    Parameters
    ----------
    key : Key
        The key.
    names : Names
        For wording.

    Returns
    -------
    str
        A noun phrase.
    """
    if key.kind == "item":
        return names.of(key.ref, "entities")
    if key.kind == "flag":
        owner, _, flag = key.ref.partition("/")
        if owner == "player":
            return f"the `{flag}` flag"
        return f"the `{flag}` flag on {names.of(owner, 'entities')}"
    if key.kind == "place":
        return f"being at {names.of(key.ref, 'locations')}"
    if key.kind == "scene":
        return f"the scene `{key.ref.split(':', 1)[-1]}`"
    if key.kind == "quest":
        return f"{names.of(key.ref, 'quests')} being started"
    quest, _, stage = key.ref.partition("/")
    if key.kind == "complete":
        return f"{names.of(quest, 'quests')} complete"
    return f"{names.of(quest, 'quests')} at the `{stage}` stage"


# ── Building the graph ────────────────────────────────────────────────────


@dataclass(slots=True)
class _Uses:
    """Where the content checks things, for the notes about what is never used.

    Attributes
    ----------
    flags : set of str
        Every flag any condition mentions, however it is wrapped.
    expressions : list of str
        Every expression's source, because an expression can read a flag in a
        way no condition shows.
    """

    flags: set[str] = field(default_factory=set)
    expressions: list[str] = field(default_factory=list)

    def flag_checked(self, name: str) -> bool:
        """Whether anything might check a flag.

        Parameters
        ----------
        name : str
            The flag.

        Returns
        -------
        bool
            True if a condition names it or an expression mentions it.
        """
        return name in self.flags or any(name in text for text in self.expressions)


def _get(body: Any, name: str) -> Any:
    """Read a field off a payload whose type is only known by its tag.

    Parameters
    ----------
    body : object
        A condition or effect payload.
    name : str
        The field.

    Returns
    -------
    object
        Its value.
    """
    return getattr(body, name)


def _walk(value: Any) -> Iterator[Any]:
    """Every model and expression inside a value, however deep.

    Parameters
    ----------
    value : object
        A definition, or anything inside one.

    Yields
    ------
    object
        Each `ContentModel` and `Expression` found, outermost first.
    """
    if isinstance(value, ContentModel):
        yield value
        for name in type(value).model_fields:
            yield from _walk(getattr(value, name))
    elif isinstance(value, Expression):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, Sequence) and not isinstance(value, str):
        for item in value:
            yield from _walk(item)


def _nested(condition: Condition) -> Iterator[Condition]:
    """A condition and every condition inside it.

    Parameters
    ----------
    condition : Condition
        The outer condition.

    Yields
    ------
    Condition
        It, then its children.
    """
    yield condition
    body = condition.payload
    if condition.tag in {"all", "any"}:
        for one in _get(body, "conditions"):
            yield from _nested(one)
    elif condition.tag == "not":
        yield from _nested(_get(body, "condition"))


class _Builder:
    """Turns a compiled library into gates.

    Parameters
    ----------
    library : Library
        The game's pack and everything it builds on.
    pack : LoadedPack
        The game.
    names : Names
        For wording.
    """

    def __init__(self, library: Library, pack: LoadedPack, names: Names) -> None:
        self.library = library
        self.pack = pack
        self.names = names
        self.gates: list[Gate] = []
        self.goal_id = "goal"
        self.flag_uses = _Uses()
        self.world: list[Key] = []
        self.spawned: set[str] = set()
        self.quests: dict[str, Any] = {}
        game = pack.game
        assert game is not None
        self.protagonist = self._resolve(game.player.entity, "entities", pack.id)
        for each in library.packs:
            for local, quest in each.quests.items():
                self.quests[f"{each.id}:{local}"] = quest

    # -- helpers --

    def _resolve(self, reference: str, collection: str, within: str) -> str | None:
        """Resolve a reference, or None when it does not resolve.

        Parameters
        ----------
        reference : str
            As written.
        collection : str
            Where it points.
        within : str
            The pack it was written in.

        Returns
        -------
        str or None
            A qualified id.
        """
        try:
            return self.library.resolve(reference, collection, within=within)
        except (ContentError, KeyError):
            return None

    def _find(self, qualified: str, collection: str) -> Any:
        """Look a qualified id up.

        Parameters
        ----------
        qualified : str
            `pack:id`.
        collection : str
            Its collection.

        Returns
        -------
        object or None
            The definition.
        """
        pack_id, _, local = qualified.partition(":")
        try:
            return self.library.pack(pack_id).collection(collection).get(local)
        except (ContentError, KeyError):
            return None

    def _is_player(self, actor: str, within: str) -> bool:
        """Whether an actor reference means the protagonist.

        Parameters
        ----------
        actor : str
            As written.
        within : str
            The pack it was written in.

        Returns
        -------
        bool
            True for `player`, or the protagonist's own id.
        """
        if actor == "player":
            return True
        return (
            self.protagonist is not None
            and self._resolve(actor, "entities", within) == self.protagonist
        )

    def _flag(self, entity: str, flag: str, within: str) -> Key:
        """The key for a flag on an entity.

        Flags belong to the entity they are set on: a `has-spoken` on the
        captain is not the one on the peddler. The protagonist is always
        `player`, however the content names them.

        Parameters
        ----------
        entity : str
            Whose flag, as written.
        flag : str
            The flag.
        within : str
            The pack it was written in.

        Returns
        -------
        Key
            A flag key.
        """
        if self._is_player(entity, within):
            owner = "player"
        else:
            owner = self._resolve(entity, "entities", within) or entity
        return Key("flag", f"{owner}/{flag}")

    def _add(self, gate: Gate) -> None:
        """Record a gate.

        Parameters
        ----------
        gate : Gate
            The gate.
        """
        self.gates.append(gate)

    # -- requirements --

    def require(self, conditions: Sequence[Condition], within: str) -> Req | None:
        """Read a list of ANDed conditions.

        Parameters
        ----------
        conditions : sequence of Condition
            The conditions.
        within : str
            The pack they were written in.

        Returns
        -------
        Req or None
            None for an empty list.
        """
        parts = [one for c in conditions if (one := self._req(c, within))]
        if not parts:
            return None
        return parts[0] if len(parts) == 1 else Req("all", parts=tuple(parts))

    def _req(self, condition: Condition, within: str) -> Req | None:
        """Read one condition.

        Parameters
        ----------
        condition : Condition
            The condition.
        within : str
            The pack it was written in.

        Returns
        -------
        Req or None
            None when it asks for nothing.
        """
        role = CONDITION_ROLES[condition.tag]
        body = condition.payload
        get = partial(_get, body)
        if role in {"all", "any"}:
            parts = tuple(
                one for c in get("conditions") if (one := self._req(c, within))
            )
            if not parts:
                return None
            if role == "any" and len(parts) < len(get("conditions")):
                # An alternative that asks for nothing is a way through.
                return None
            return parts[0] if len(parts) == 1 else Req(role, parts=parts)
        if role == "not":
            return None
        if role == "opaque":
            text = say_condition(condition, self.names)
            return Req("opaque", text=f"depends on {text}")
        if role == "world":
            return Req(
                "world", text=f"depends on {say_condition(condition, self.names)}"
            )
        if role == "item":
            item = self._resolve(get("item"), "entities", within)
            return Req("key", Key("item", item)) if item else None
        if role == "flag":
            # `is: false` asks for the flag to be absent, which nothing gives.
            if not get("is_"):
                return None
            return Req("key", self._flag(get("entity"), get("flag"), within))
        if role == "place":
            if not self._is_player(get("actor"), within):
                text = f"depends on where {self.names.of(get('actor'), 'entities')} is"
                return Req("opaque", text=text)
            place = self._resolve(get("location"), "locations", within)
            return Req("key", Key("place", place)) if place else None
        if role == "scene":
            scene = self._resolve(get("scene"), "scenes", within)
            return Req("key", Key("scene", scene)) if scene else None
        if role in {"stage", "complete"}:
            quest = self._resolve(get("quest"), "quests", within)
            if quest is None:
                return None
            ref = f"{quest}/{get('stage')}" if role == "stage" else f"{quest}/"
            return Req("key", Key(role, ref))
        return None  # `none`

    def _entry(self, key: Key) -> Req:
        """The requirement a gate has by being where it is.

        Parameters
        ----------
        key : Key
            What it is entered through.

        Returns
        -------
        Req
            An implicit key requirement.
        """
        return Req("key", key, implicit=True)

    @staticmethod
    def _all(*parts: Req | None) -> Req | None:
        """Combine requirements with AND.

        Parameters
        ----------
        *parts : Req or None
            The requirements; None is skipped.

        Returns
        -------
        Req or None
            The combination.
        """
        have = tuple(part for part in parts if part is not None)
        if not have:
            return None
        return have[0] if len(have) == 1 else Req("all", parts=have)

    # -- provisions --

    def provide(self, effects: Sequence[Effect], within: str) -> list[Key]:
        """Read what a list of effects gives.

        Parameters
        ----------
        effects : sequence of Effect
            The effects.
        within : str
            The pack they were written in.

        Returns
        -------
        list of Key
            Everything given, in order, without repeats.
        """
        keys: list[Key] = []
        for effect in effects:
            for key in self._gives(effect, within):
                if key not in keys:
                    keys.append(key)
        return keys

    def _gives(self, effect: Effect, within: str) -> Iterator[Key]:
        """Read what one effect gives.

        Parameters
        ----------
        effect : Effect
            The effect.
        within : str
            The pack it was written in.

        Yields
        ------
        Key
            Each key it gives.
        """
        role = EFFECT_ROLES[effect.tag]
        body = effect.payload
        get = partial(_get, body)
        if role == "scene":
            for found in references(effect):
                if found.collection == "scenes":
                    scene = self._resolve(found.reference, "scenes", within)
                    if scene:
                        yield Key("scene", scene)
        elif effect.tag == "giveItem":
            item = self._resolve(get("item"), "entities", within)
            if item:
                yield Key("item", item)
        elif effect.tag == "spawnEntity":
            spawned = self._resolve(get("entity"), "entities", within)
            if spawned:
                self.spawned.add(spawned)
                found = self._find(spawned, "entities")
                if isinstance(found, Entity) and found.kind == "item":
                    yield Key("item", spawned)
        elif effect.tag == "transferContents":
            source = self._resolve(get("source"), "entities", within)
            yield from self._holdings(source)
        elif effect.tag == "setFlag":
            if get("value"):
                yield self._flag(get("entity"), get("flag"), within)
        elif effect.tag == "advanceQuest":
            yield from self._advance(get("quest"), get("stage"), within)
        elif effect.tag == "move":
            if self._is_player(get("actor"), within):
                place = self._resolve(get("to"), "locations", within)
                if place:
                    yield Key("place", place)
        elif effect.tag == "openRoute":
            route = self._resolve(get("route"), "routes", within)
            yield from self._route_places(route)

    def _holdings(self, holder: str | None) -> Iterator[Key]:
        """The items an entity carries or holds.

        Parameters
        ----------
        holder : str or None
            A qualified entity id.

        Yields
        ------
        Key
            An item key per entry.
        """
        found = self._find(holder, "entities") if holder else None
        if not isinstance(found, Entity):
            return
        pack_id = holder.partition(":")[0] if holder else ""
        entries = [*found.inventory]
        if found.container is not None:
            entries.extend(found.container.contents)
        for entry in entries:
            item = self._resolve(entry.item, "entities", pack_id)
            if item:
                yield Key("item", item)

    def _advance(self, quest: str, stage: str | None, within: str) -> Iterator[Key]:
        """What advancing a quest can give.

        Parameters
        ----------
        quest : str
            The quest, as written.
        stage : str or None
            The stage named, or None for "the next one".
        within : str
            The pack it was written in.

        Yields
        ------
        Key
            The quest being started, its stages, and its completion.
        """
        qualified = self._resolve(quest, "quests", within)
        found = self.quests.get(qualified or "")
        if qualified is None or found is None:
            return
        yield Key("quest", qualified)
        stages = [one.id for one in found.stages]
        for one in stages if stage is None else [stage]:
            yield Key("stage", f"{qualified}/{one}")
        if stage is None or stage == stages[-1]:
            yield Key("complete", f"{qualified}/")

    def _route_places(self, route: str | None) -> Iterator[Key]:
        """Every place a route touches.

        Parameters
        ----------
        route : str or None
            A qualified route id.

        Yields
        ------
        Key
            A place per end and waypoint.
        """
        found = self._find(route, "routes") if route else None
        if found is None or route is None:
            return
        pack_id = route.partition(":")[0]
        ends = [found.origin, found.destination]
        ends.extend(stop.location for stop in found.waypoints)
        for end in ends:
            place = self._resolve(end, "locations", pack_id)
            if place:
                yield Key("place", place)

    # -- the graph --

    def build(self) -> Iterator[Gate]:
        """Build every gate.

        Yields
        ------
        Gate
            Each gate, the start first and the goal last.
        """
        self._start()
        for pack in self.library.packs:
            self._scenes(pack)
            self._quests(pack)
            self._places(pack)
            self._routes(pack)
            self._generic(pack)
        self._goal()
        yield from self.gates
        # `_world` last: it needs everything the other passes learned (which
        # entities are spawned, which flags are checked).
        yield self._world()

    def _start(self) -> None:
        """The start of the game: where, with what, and which quests."""
        pack, game = self.pack, self.pack.game
        assert game is not None
        gives: list[Key] = []
        place = self._resolve(game.player.start_location, "locations", pack.id)
        if place:
            gives.append(Key("place", place))
        gives.extend(self._holdings(self.protagonist))
        found = self._find(self.protagonist, "entities") if self.protagonist else None
        if isinstance(found, Entity):
            gives.extend(Key("flag", f"player/{flag}") for flag in found.flags)
        for background in game.player.backgrounds:
            qualified = self._resolve(background, "backgrounds", pack.id)
            chosen = self._find(qualified, "backgrounds") if qualified else None
            if qualified is None or chosen is None:
                continue
            for entry in chosen.inventory:
                item = self._resolve(
                    entry.item, "entities", qualified.partition(":")[0]
                )
                if item:
                    gives.append(Key("item", item))
            if chosen.grants_flag:
                gives.append(Key("flag", f"player/{chosen.grants_flag}"))
        for quest in game.quests:
            qualified = self._resolve(quest, "quests", pack.id)
            if qualified:
                gives.append(Key("quest", qualified))
        if game.opening_scene:
            opening = self._resolve(game.opening_scene, "scenes", pack.id)
            if opening:
                gives.append(Key("scene", opening))
        self._add(
            Gate("start", "start", "the start of the game", None, tuple(gives), pack.id)
        )

    def _goal(self) -> None:
        """The game's win conditions."""
        pack, game = self.pack, self.pack.game
        assert game is not None
        needs = self.require(game.win_conditions, pack.id)
        self._add(
            Gate(
                self.goal_id,
                "goal",
                "winning the game",
                needs,
                (),
                pack.id,
                "game",
                None,
                "winConditions",
            )
        )

    def _scenes(self, pack: LoadedPack) -> None:
        """Scenes and the choices in them.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        """
        for local, scene in pack.scenes.items():
            qualified = f"{pack.id}:{local}"
            label = (
                f"the scene `{local}`"
                if pack.id == self.pack.id
                else (f"the scene `{qualified}`")
            )
            entered = Key("scene", qualified)
            when = self.require(scene.when or (), pack.id)
            onward = [*self.provide(scene.effects, pack.id)]
            resolved = (
                self._resolve(scene.goto, "scenes", pack.id) if scene.goto else None
            )
            if resolved:
                onward.append(Key("scene", resolved))
            self._add(
                Gate(
                    f"scene:{qualified}",
                    "scene",
                    label,
                    self._all(self._entry(entered), when),
                    tuple(onward),
                    pack.id,
                    "scenes",
                    local,
                    "when",
                )
            )
            if scene.otherwise:
                resolved = self._resolve(scene.otherwise, "scenes", pack.id)
                if resolved:
                    self._add(
                        Gate(
                            f"else:{qualified}",
                            "scene",
                            f"the fallback from {label}",
                            self._entry(entered),
                            (Key("scene", resolved),),
                            pack.id,
                            "scenes",
                            local,
                            "else",
                        )
                    )
            for index, choice in enumerate(scene.choices):
                gives = self.provide(choice.effects, pack.id)
                if choice.goto:
                    resolved = self._resolve(choice.goto, "scenes", pack.id)
                    if resolved:
                        gives.append(Key("scene", resolved))
                self._add(
                    Gate(
                        f"choice:{qualified}:{index}",
                        "choice",
                        f"the choice “{choice.prompt}” in {label}",
                        self._all(
                            self._entry(entered),
                            when,
                            self.require(choice.when or (), pack.id),
                        ),
                        tuple(gives),
                        pack.id,
                        "scenes",
                        local,
                        f"choices[{index}].when",
                    )
                )

    def _quests(self, pack: LoadedPack) -> None:
        """Quest stages: entering one, and finishing it.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        """
        for local, quest in pack.quests.items():
            qualified = f"{pack.id}:{local}"
            name = self.names.of(qualified, "quests")
            stages = quest.stages
            first = self.provide(stages[0].on_enter, pack.id)
            self._add(
                Gate(
                    f"stage-in:{qualified}",
                    "stage",
                    f"starting {name}",
                    self._entry(Key("quest", qualified)),
                    (Key("stage", f"{qualified}/{stages[0].id}"), *first),
                    pack.id,
                    "quests",
                    local,
                )
            )
            for index, stage in enumerate(stages):
                last = index == len(stages) - 1
                if last:
                    gives = [
                        Key("complete", f"{qualified}/"),
                        *self.provide(quest.on_complete, pack.id),
                    ]
                else:
                    following = stages[index + 1]
                    gives = [
                        Key("stage", f"{qualified}/{following.id}"),
                        *self.provide(following.on_enter, pack.id),
                    ]
                self._add(
                    Gate(
                        f"stage:{qualified}/{stage.id}",
                        "stage",
                        f"finishing the `{stage.id}` stage of {name}",
                        self._all(
                            Req("key", Key("stage", f"{qualified}/{stage.id}")),
                            self.require(stage.complete, pack.id),
                        ),
                        tuple(gives),
                        pack.id,
                        "quests",
                        local,
                        f"stages[{index}].complete",
                    )
                )

    def _places(self, pack: LoadedPack) -> None:
        """Exits, what lies in a place, and what a place plays.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        """
        for local, location in pack.locations.items():
            qualified = f"{pack.id}:{local}"
            here = Key("place", qualified)
            name = location.name
            for index, exit_ in enumerate(location.exits):
                target = self._resolve(exit_.to, "locations", pack.id)
                if target is None:
                    continue
                route = (
                    self._resolve(exit_.route, "routes", pack.id)
                    if exit_.route
                    else None
                )
                found = self._find(route, "routes") if route else None
                self._add(
                    Gate(
                        f"exit:{qualified}:{index}",
                        "exit",
                        f"the way from {name} to {self.names.of(target, 'locations')}",
                        self._all(
                            self._entry(here),
                            self.require(exit_.when or (), pack.id),
                            self.require(exit_.hidden_until or (), pack.id),
                            self.require(
                                (found.when or ()) if found else (),
                                route.partition(":")[0] if route else pack.id,
                            ),
                        ),
                        (Key("place", target),),
                        pack.id,
                        "locations",
                        local,
                        f"exits[{index}].when",
                    )
                )
            scenes = [*location.scenes]
            if location.on_arrive:
                scenes.append(location.on_arrive)
            gives = []
            for scene in scenes:
                resolved = self._resolve(scene, "scenes", pack.id)
                if not resolved:
                    continue
                # A menu scene with conditions on its `visible` is offered only
                # while they hold, so it gets a gate of its own.
                found_scene = self._find(resolved, "scenes")
                shown = getattr(found_scene, "visible", True)
                needs = (
                    None
                    if isinstance(shown, bool)
                    else self.require(shown, resolved.partition(":")[0])
                )
                if needs is None:
                    gives.append(Key("scene", resolved))
                    continue
                self._add(
                    Gate(
                        f"place-scene:{qualified}:{resolved}",
                        "scene",
                        f"the menu entry for {self.names.of(resolved, 'scenes')}",
                        self._all(self._entry(here), needs),
                        (Key("scene", resolved),),
                        pack.id,
                        "locations",
                        local,
                    )
                )
            if gives:
                self._add(
                    Gate(
                        f"place-scenes:{qualified}",
                        "scene",
                        f"arriving at {name}",
                        self._entry(here),
                        tuple(gives),
                        pack.id,
                        "locations",
                        local,
                    )
                )
            for reference in location.entities:
                entity = self._resolve(reference, "entities", pack.id)
                found_entity = self._find(entity, "entities") if entity else None
                if entity is None or not isinstance(found_entity, Entity):
                    continue
                lying: list[Key] = []
                if found_entity.kind == "item":
                    lying.append(Key("item", entity))
                if found_entity.container is not None:
                    lying.extend(self._holdings(entity))
                if lying:
                    self._add(
                        Gate(
                            f"placed:{qualified}:{entity}",
                            "placed",
                            f"{found_entity.name} lying in {name}",
                            self._entry(here),
                            tuple(lying),
                            pack.id,
                            "locations",
                            local,
                            "entities",
                        )
                    )
                if found_entity.portal is not None:
                    self._portal(pack, qualified, local, entity, found_entity)
                if found_entity.scenes:
                    gives_scenes = [
                        Key("scene", resolved)
                        for scene in found_entity.scenes
                        if (
                            resolved := self._resolve(
                                scene, "scenes", entity.partition(":")[0]
                            )
                        )
                    ]
                    self._add(
                        Gate(
                            f"talk:{qualified}:{entity}",
                            "scene",
                            f"{found_entity.name} in {name}",
                            self._entry(here),
                            tuple(gives_scenes),
                            pack.id,
                            "locations",
                            local,
                            "entities",
                        )
                    )

    def _portal(
        self, pack: LoadedPack, place: str, local: str, entity: str, found: Entity
    ) -> None:
        """A portal fixture: a way between places that may need an item.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        place : str
            The qualified location it stands in.
        local : str
            That location's local id.
        entity : str
            The portal's qualified id.
        found : Entity
            The portal.
        """
        assert found.portal is not None
        within = entity.partition(":")[0]
        route = self._resolve(found.portal.route, "routes", within)
        item = (
            self._resolve(found.portal.requires_item, "entities", within)
            if found.portal.requires_item
            else None
        )
        self._add(
            Gate(
                f"portal:{place}:{entity}",
                "portal",
                f"{found.name} in {self.names.of(place, 'locations')}",
                self._all(
                    self._entry(Key("place", place)),
                    Req("key", Key("item", item)) if item else None,
                ),
                tuple(self._route_places(route)),
                pack.id,
                "locations",
                local,
                "entities",
            )
        )

    def _routes(self, pack: LoadedPack) -> None:
        """Routes: the roads, usable from either end where they run both ways.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        """
        for local, route in pack.routes.items():
            when = self.require(route.when or (), pack.id)
            name = route.name or local.replace("-", " ")
            ends = [
                (
                    self._resolve(route.origin, "locations", pack.id),
                    self._resolve(route.destination, "locations", pack.id),
                )
            ]
            if route.bidirectional:
                ends.append((ends[0][1], ends[0][0]))
            stops = [
                self._resolve(stop.location, "locations", pack.id)
                for stop in route.waypoints
            ]
            for index, (start, end) in enumerate(ends):
                if start is None or end is None:
                    continue
                gives = tuple(
                    Key("place", one) for one in (end, *stops) if one is not None
                )
                self._add(
                    Gate(
                        f"route:{pack.id}:{local}:{index}",
                        "route",
                        f"the road {name}",
                        self._all(self._entry(Key("place", start)), when),
                        gives,
                        pack.id,
                        "routes",
                        local,
                        "when",
                    )
                )

    def _generic(self, pack: LoadedPack) -> None:
        """Uses of conditions and expressions anywhere in a pack.

        Parameters
        ----------
        pack : LoadedPack
            The pack to read.
        """
        sources = [definition for _c, _i, definition in self._each(pack)]
        if pack.game is not None:
            sources.append(pack.game)
        for source in sources:
            for found in _walk(source):
                if isinstance(found, Expression):
                    self.flag_uses.expressions.append(found.source)
                elif isinstance(found, Condition):
                    for one in _nested(found):
                        if one.tag == "flag":
                            self.flag_uses.flags.add(_get(one.payload, "flag"))

    @staticmethod
    def _each(pack: LoadedPack) -> Iterator[tuple[str, str, ContentModel]]:
        """Every modelled definition in a pack.

        Parameters
        ----------
        pack : LoadedPack
            The pack.

        Yields
        ------
        tuple
            Collection, local id, definition.
        """
        for collection in COLLECTION_MODELS:
            for local, definition in pack.collection(collection).items():
                yield collection, local, definition

    def _world(self) -> Gate:
        """What the world supplies without anyone asking.

        Anything the reading cannot place behind a gate is given freely — an
        item somebody carries, a good in a market, a scene an effect somewhere
        plays, an effect in an item's `use`. That is generous on purpose: a
        provider the reading cannot see is better assumed than reported
        missing, and a deadlock is only ever called when nothing generous
        could break it.

        Returns
        -------
        Gate
            The world gate.
        """
        gives: list[Key] = []
        placed: set[str] = set()
        game_pack = self.pack.id
        for pack in self.library.packs:
            for location in pack.locations.values():
                for reference in location.entities:
                    entity = self._resolve(reference, "entities", pack.id)
                    if entity:
                        placed.add(entity)
        # Two passes: the first learns which entities are spawned, which the
        # second needs to know whether an entity's scenes are ever reachable.
        for pack in self.library.packs:
            for collection, _local, definition in self._each(pack):
                if collection in {"scenes", "quests"}:
                    continue
                for found in _walk(definition):
                    if isinstance(found, Effect):
                        gives.extend(self._gives(found, pack.id))
        for pack in self.library.packs:
            for collection, local, definition in self._each(pack):
                if collection not in {"scenes", "quests"}:
                    gives.extend(
                        self._supplies(pack, collection, local, definition, placed)
                    )
            if pack.game is not None:
                for target in (pack.game.on_win, pack.game.on_lose):
                    scene = self._resolve(target, "scenes", pack.id) if target else None
                    if scene:
                        gives.append(Key("scene", scene))
        unique = tuple(dict.fromkeys(gives))
        return Gate("world", "world", "the world", None, unique, game_pack)

    def _supplies(
        self,
        pack: LoadedPack,
        collection: str,
        local: str,
        definition: ContentModel,
        placed: set[str],
    ) -> Iterator[Key]:
        """Keys the world gives that no gate can be blamed for.

        Parameters
        ----------
        pack : LoadedPack
            The pack the definition is in.
        collection : str
            Its collection.
        local : str
            Its id.
        definition : ContentModel
            The definition.
        placed : set of str
            Entities that stand in some place.

        Yields
        ------
        Key
            Items carried, sold, or granted; scenes nobody stands to start.
        """
        qualified = f"{pack.id}:{local}"
        if collection == "goods":
            item = self._resolve(_get(definition, "item"), "entities", pack.id)
            if item:
                yield Key("item", item)
        elif collection == "backgrounds":
            for entry in _get(definition, "inventory"):
                item = self._resolve(entry.item, "entities", pack.id)
                if item:
                    yield Key("item", item)
            opening = _get(definition, "opening_scene")
            scene = self._resolve(opening, "scenes", pack.id) if opening else None
            if scene:
                yield Key("scene", scene)
        elif collection == "entities" and isinstance(definition, Entity):
            if qualified != self.protagonist:
                yield from self._carried(pack, definition)
            if qualified not in placed or qualified in self.spawned:
                for scene_ref in definition.scenes:
                    scene = self._resolve(scene_ref, "scenes", pack.id)
                    if scene:
                        yield Key("scene", scene)
        elif collection != "locations":
            for found in references(definition):
                if found.collection == "scenes":
                    scene = self._resolve(found.reference, "scenes", pack.id)
                    if scene:
                        yield Key("scene", scene)

    def _carried(self, pack: LoadedPack, entity: Entity) -> Iterator[Key]:
        """Items an entity carries, equips, sells, or holds.

        Parameters
        ----------
        pack : LoadedPack
            The pack the entity is in.
        entity : Entity
            The entity.

        Yields
        ------
        Key
            An item key per item.
        """
        for found in references(entity):
            if found.collection != "entities":
                continue
            if not found.field.startswith(
                ("inventory[", "equipment.", "container.contents[", "merchant.")
            ):
                continue
            item = self._resolve(found.reference, "entities", pack.id)
            target = self._find(item, "entities") if item else None
            if item and isinstance(target, Entity) and target.kind == "item":
                yield Key("item", item)


# ── The chart ─────────────────────────────────────────────────────────────


class _Tracer:
    """Walks the graph backwards from the goal, one line at a time.

    Parameters
    ----------
    analysis : Analysis
        The reading to chart.
    """

    def __init__(self, analysis: Analysis) -> None:
        self.analysis = analysis
        self.gates = analysis.by_id
        self.providers: dict[Key, list[Gate]] = {}
        for gate in analysis.gates:
            for key in gate.gives:
                self.providers.setdefault(key, []).append(gate)
        self.shown: set[str] = set()

    def root(self) -> Branch:
        """The goal and everything it rests on.

        Returns
        -------
        Branch
            The root of the chart.
        """
        goal = self.gates[self.analysis.goal or "goal"]
        branch = Branch("goal", "goal:", "win the game", "goal")
        self.shown.add("goal")
        if goal.needs is not None:
            branch.children = self._needs(goal.needs, (), 0)
            branch.notes = self._notes(goal.needs)
        return branch

    def _notes(self, req: Req) -> list[str]:
        """What a requirement depends on that the reading cannot see through.

        Parameters
        ----------
        req : Req
            The requirement.

        Returns
        -------
        list of str
            Phrases like "depends on `world.day > 7` is true".
        """
        return [leaf.text for leaf in req.leaves() if leaf.op in {"opaque", "world"}]

    def _needs(self, req: Req, path: tuple[str, ...], depth: int) -> list[Branch]:
        """The lines under a requirement.

        Parameters
        ----------
        req : Req
            The requirement.
        path : tuple of str
            Ids on the way down, to stop a loop.
        depth : int
            How far down this is.

        Returns
        -------
        list of Branch
            One per key; an `any` group becomes one line over its alternatives.
        """
        if req.op == "key":
            assert req.key is not None
            if req.implicit and req.key in self.analysis.achieved:
                return []
            return [self._key(req.key, path, depth)]
        if req.op == "all":
            return [
                line for part in req.parts for line in self._needs(part, path, depth)
            ]
        if req.op == "any":
            group = Branch(f"any:{len(self.shown)}", "any one of", "these", "any")
            for part in req.parts:
                group.children.extend(self._needs(part, path, depth))
            return [group] if group.children else []
        return []

    def _key(self, key: Key, path: tuple[str, ...], depth: int) -> Branch:
        """One key, and where it comes from.

        Parameters
        ----------
        key : Key
            The key.
        path : tuple of str
            Ids on the way down.
        depth : int
            How far down this is.

        Returns
        -------
        Branch
            The key's line.
        """
        names = self.analysis.names
        provided = key in self.providers
        if key in self.analysis.deadlocked:
            status = "deadlock"
        elif not provided:
            status = "missing" if key.kind in REPORTED else "blocked"
        elif key not in self.analysis.achieved:
            status = "blocked"
        else:
            status = "ok"
        branch = Branch(key.id, "needs", _phrase(key, names), key.kind, status)
        branch.where = _key_where(key, self.analysis.pack)
        if key.id in path:
            branch.status = "again"
            branch.notes.append("a loop: already above")
            return branch
        if key.id in self.shown:
            branch.status = status if status != "ok" else "again"
            if branch.status == "again":
                branch.notes.append("shown above")
            return branch
        self.shown.add(key.id)
        if depth >= MAX_DEPTH or (
            key.kind in {"place", "scene"} and key in self.analysis.achieved
        ):
            return branch
        sources = self.providers.get(key, [])
        if key in self.analysis.achieved:
            live = [
                one
                for one in sources
                if one.needs is None or one.needs.met(self.analysis.achieved)
            ]
            extra = len(live) - 1
            sources = live[:1]
            if extra > 0:
                branch.notes.append(f"{extra} other way{'s' if extra > 1 else ''}")
        for gate in sources:
            branch.children.append(self._gate(gate, (*path, key.id), depth + 1))
        return branch

    def _gate(self, gate: Gate, path: tuple[str, ...], depth: int) -> Branch:
        """One thing that gives a key, and what it asks for.

        Parameters
        ----------
        gate : Gate
            The gate.
        path : tuple of str
            Ids on the way down.
        depth : int
            How far down this is.

        Returns
        -------
        Branch
            The gate's line.
        """
        branch = Branch(f"gate:{gate.id}", "given by", gate.label, "gate")
        if (
            gate.pack == self.analysis.pack
            and gate.collection is not None
            and gate.object_id is not None
            and gate.collection != "game"
        ):
            branch.where = (gate.collection, gate.object_id)
        if gate.needs is not None:
            branch.notes = self._notes(gate.needs)
            branch.children = self._needs(gate.needs, path, depth)
        return branch


def _where_record(where: tuple[str, str] | None) -> dict[str, str] | None:
    """Project an object address for the wire.

    Parameters
    ----------
    where : tuple of (str, str) or None
        `(collection, local id)`.

    Returns
    -------
    dict or None
        `{"collection", "id"}`, or None.
    """
    return None if where is None else {"collection": where[0], "id": where[1]}


def _key_where(key: Key, pack: str) -> tuple[str, str] | None:
    """The object of this pack a key is, if it is one an author can open.

    Parameters
    ----------
    key : Key
        The key.
    pack : str
        The pack being charted; keys that belong to a library are not
        openable from here.

    Returns
    -------
    tuple of (str, str) or None
        `(collection, local id)`; None for flags on the player, scenes, and
        anything from another pack.
    """
    collection = {
        "item": "entities",
        "place": "locations",
        "quest": "quests",
        "stage": "quests",
        "complete": "quests",
        "flag": "entities",
    }.get(key.kind)
    if collection is None:
        return None
    qualified = key.ref.split("/", 1)[0]
    owner, _, local = qualified.partition(":")
    if not local or owner != pack:
        return None
    return collection, local


def _flatten(
    branch: Branch, nodes: dict[str, dict[str, Any]], edges: list[dict[str, str]]
) -> None:
    """Collect a chart's lines as nodes and the edges between them.

    Parameters
    ----------
    branch : Branch
        The line to collect, with everything beneath it.
    nodes : dict
        Id to node, added to.
    edges : list of dict
        Edges, added to. They run from what gives to what needs.
    """
    if branch.kind != "any":
        nodes.setdefault(
            branch.id,
            {
                "id": branch.id,
                "label": branch.label,
                "kind": branch.kind,
                "status": branch.status,
                "notes": list(branch.notes),
                "where": _where_record(branch.where),
            },
        )
    for child in branch.children:
        below = child.children if child.kind == "any" else [child]
        for one in below:
            edge = {"from": one.id, "to": branch.id, "alt": str(child.kind == "any")}
            if edge not in edges:
                edges.append(edge)
        _flatten(child, nodes, edges)


def render_text(analysis: Analysis) -> str:
    """Draw the chart as an indented tree in plain English.

    Parameters
    ----------
    analysis : Analysis
        The reading to draw.

    Returns
    -------
    str
        The tree, one line per link, with problems marked where they are.
    """
    tree = analysis.tree()
    if tree is None:
        return "this pack is not a game, so there is nothing to chart"
    lines = [_line(tree, root=True)]
    lines.extend(_indent(tree.children, ""))
    return "\n".join(lines)


_BADGES = {
    "missing": "  ✗ MISSING: nothing in this game provides it",
    "deadlock": "  ✗ DEADLOCK: it can only be had by already having it",
    "blocked": "  ✗ cannot be reached",
}


def _line(branch: Branch, *, root: bool = False) -> str:
    """One line of the tree.

    Parameters
    ----------
    branch : Branch
        The branch.
    root : bool
        Whether this is the goal line.

    Returns
    -------
    str
        The line, without its indent.
    """
    text = f"{branch.lead} {branch.label}"
    if branch.kind == "any":
        text = "any one of:"
    if root:
        text = f"GOAL  {branch.label}"
    text += _BADGES.get(branch.status, "")
    notes = [*branch.notes]
    if notes:
        text += f"  ({'; '.join(notes)})"
    return text


def _indent(children: Sequence[Branch], prefix: str) -> Iterator[str]:
    """Draw a list of branches with tree lines.

    Parameters
    ----------
    children : sequence of Branch
        The branches.
    prefix : str
        What precedes every line at this level.

    Yields
    ------
    str
        Lines.
    """
    for index, child in enumerate(children):
        last = index == len(children) - 1
        yield f"{prefix}{'└─ ' if last else '├─ '}{_line(child)}"
        yield from _indent(child.children, prefix + ("   " if last else "│  "))


def render_mermaid(analysis: Analysis) -> str:
    """Draw the chart as a Mermaid `flowchart LR`.

    Parameters
    ----------
    analysis : Analysis
        The reading to draw.

    Returns
    -------
    str
        Mermaid source. Arrows run from what gives to what needs, so it reads
        left to right from the start of the game to the goal. Dashed arrows
        are alternatives; red nodes are missing or deadlocked.
    """
    record = analysis.record()
    ids = {node["id"]: f"n{index}" for index, node in enumerate(record["nodes"])}
    out = ["flowchart LR"]
    for node in record["nodes"]:
        label = node["label"]
        if node["notes"]:
            label += "<br/>" + "; ".join(node["notes"])
        label = label.replace('"', "#quot;")
        name = ids[node["id"]]
        if node["kind"] == "goal":
            out.append(f'  {name}{{{{"{label}"}}}}')
        elif node["kind"] == "gate":
            out.append(f'  {name}["{label}"]')
        else:
            out.append(f'  {name}(["{label}"])')
    for edge in record["edges"]:
        arrow = "-.->" if edge["alt"] == "True" else "-->"
        out.append(f"  {ids[edge['from']]} {arrow} {ids[edge['to']]}")
    bad = [
        ids[n["id"]] for n in record["nodes"] if n["status"] in {"missing", "deadlock"}
    ]
    if bad:
        out.append("  classDef bad fill:#fdd,stroke:#c00,color:#900")
        out.append(f"  class {','.join(bad)} bad")
    return "\n".join(out)
