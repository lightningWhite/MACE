"""Playtest from a beat: what "the beats before it are already done" means.

A beat is a plan; the content it points at (`realizedBy`) is what carries it
out. So "done" is read from that content and nothing else:

- a **scene**: its own effects count, limited to the ones a setup may contain
  (`mace.engine.rehearsal.SETUP_TAGS` — flags raised, items given, quests moved
  on, places revealed, stats set or raised, variables and names set). Its
  choices are branches the player picks between, so
  none is assumed.
- a **quest**: complete.
- a **location**: known to the player, on the map.
- anything else (a character, an item, a note-only beat): nothing the game can
  set up. It is listed as such rather than guessed at.

The beats before one are its `after` ancestors, transitively, each once and
oldest first, so a beat's setup is built on the setups of what came before it.
The chosen beat's *own* content is not done — that is what is being played —
but a location it points at is where the playtest begins.

The result is a list of ordinary recorded effects. `mace.wizard.playtest`
hands them to `Session.begin`, which applies them before the first frame and
keeps them with the session, so a rehearsal replays and saves like any other
playthrough. This module only reads; it changes nothing.

See docs/09-authoring-and-wizard.md § Playtest from a beat.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from mace.content import ContentError, Library
from mace.engine.rehearsal import SETUP_TAGS
from mace.model import Effect, Quest, Scene
from mace.wizard.language import Names, say_effect
from mace.wizard.story import Story

__all__ = ["BeatSetup", "derive"]


@dataclass(frozen=True, slots=True)
class BeatSetup:
    """What starting at one beat would set up.

    Attributes
    ----------
    beat : str
        The beat's id.
    steps : tuple of dict
        Authored-form effects, references qualified, in the order they apply.
    lines : tuple of str
        The same steps in the author's words, for the screen.
    start_at : str or None
        The place the beat itself points at, where the playtest opens.
    unlinked : tuple of str
        Titles of earlier beats that contribute nothing — not linked to
        anything the game can set up.
    """

    beat: str
    steps: tuple[dict[str, Any], ...]
    lines: tuple[str, ...]
    start_at: str | None
    unlinked: tuple[str, ...]

    @property
    def playable(self) -> bool:
        """Whether there is anything to start from.

        Returns
        -------
        bool
            False when nothing the beat or the beats before it point at can
            be set up.
        """
        return bool(self.steps or self.start_at)

    @property
    def message(self) -> str:
        """What to tell the author about this beat, plainly.

        Returns
        -------
        str
            A sentence; for a playable beat, what will already be done and
            what will not.
        """
        if not self.playable:
            return (
                "This beat isn't linked to anything the game can set up yet. "
                "Link it, or the beats before it, to a scene, quest or place."
            )
        parts = [
            (
                f"{len(self.steps)} thing{'s' if len(self.steps) != 1 else ''} "
                "will already be done."
                if self.steps
                else "Nothing before it can be set up; it opens at its own place."
            )
        ]
        if self.unlinked:
            parts.append(
                "Not set up, because they are not linked to anything the game "
                f"can set up: {', '.join(self.unlinked)}."
            )
        return " ".join(parts)

    def record(self) -> dict[str, Any]:
        """The setup as plain JSON-safe data, for a client.

        Returns
        -------
        dict
            `playable`, `message`, `lines`, `startAt` and `unlinked`.
        """
        return {
            "playable": self.playable,
            "message": self.message,
            "lines": list(self.lines),
            "startAt": self.start_at,
            "unlinked": list(self.unlinked),
        }


def derive(library: Library, pack_id: str, story: Story, beat_id: str) -> BeatSetup:
    """Work out what starting at a beat sets up.

    Parameters
    ----------
    library : Library
        The compiled content, this pack and what it builds on.
    pack_id : str
        The game pack the story belongs to.
    story : Story
        The story.
    beat_id : str
        The beat to start at.

    Returns
    -------
    BeatSetup
        What would be done before the first frame.

    Raises
    ------
    ContentError
        If the story has no such beat.
    """
    chosen = story.beat(beat_id)
    if chosen is None:
        raise ContentError(f"the story has no beat `{beat_id}`", pack=pack_id)

    names = Names(library, pack_id)
    steps: list[dict[str, Any]] = []
    lines: list[str] = []
    unlinked: list[str] = []
    for earlier in _before(story, beat_id):
        gained = False
        for reference in earlier.realized_by:
            for effect in _done_by(library, pack_id, reference):
                step = effect.authored()
                if step in steps:
                    continue
                steps.append(step)
                lines.append(say_effect(effect, names))
                gained = True
        if not gained:
            unlinked.append(earlier.title)

    start_at = None
    for reference in chosen.realized_by:
        collection, _, local = reference.partition("/")
        if collection == "locations":
            try:
                start_at = library.resolve(local, "locations", within=pack_id)
            except ContentError:
                continue
            break
    return BeatSetup(beat_id, tuple(steps), tuple(lines), start_at, tuple(unlinked))


def _before(story: Story, beat_id: str) -> list[Any]:
    """The beats that must come before one, oldest first.

    Parameters
    ----------
    story : Story
        The story.
    beat_id : str
        The beat.

    Returns
    -------
    list of Beat
        Ancestors through `after`, each once. A beat missing from the story
        or a cycle is skipped, not an error: a plan is allowed to be wrong.
    """
    ordered: list[Any] = []
    seen = {beat_id}

    def visit(current: str) -> None:
        beat = story.beat(current)
        if beat is None:
            return
        for parent in beat.after:
            if parent in seen:
                continue
            seen.add(parent)
            visit(parent)
            found = story.beat(parent)
            if found is not None:
                ordered.append(found)

    visit(beat_id)
    return ordered


def _done_by(library: Library, pack_id: str, reference: str) -> list[Effect]:
    """The setup steps that one piece of content being done stands for.

    Parameters
    ----------
    library : Library
        The compiled content.
    pack_id : str
        The game pack.
    reference : str
        A beat's `realizedBy` entry, `collection/id`.

    Returns
    -------
    list of Effect
        Qualified steps, empty when the content is missing or is not
        something a setup can express.
    """
    collection, _, local = reference.partition("/")
    try:
        if collection == "scenes":
            qualified = library.resolve(local, "scenes", within=pack_id)
            scene = library.find(local, "scenes", within=pack_id)
            assert isinstance(scene, Scene)
            home = qualified.partition(":")[0]
            return [
                _qualified(effect, library, home)
                for effect in scene.effects
                if effect.tag in SETUP_TAGS
            ]
        if collection == "quests":
            qualified = library.resolve(local, "quests", within=pack_id)
            quest = library.find(local, "quests", within=pack_id)
            assert isinstance(quest, Quest)
            if not quest.stages:
                return []
            last = quest.stages[-1].id
            return [
                Effect.model_validate(
                    {"advanceQuest": {"quest": qualified, "stage": last}}
                ),
                Effect.model_validate({"advanceQuest": {"quest": qualified}}),
            ]
        if collection == "locations":
            qualified = library.resolve(local, "locations", within=pack_id)
            return [Effect.model_validate({"reveal": {"location": qualified}})]
    except ContentError:
        return []
    return []


#: Which field of each setup effect names which collection, so a reference
#: written inside a library pack means the same thing once it is lifted out.
_REFERENCES = {
    "setFlag": (("entity", "entities"),),
    "giveItem": (("actor", "entities"), ("item", "entities")),
    "advanceQuest": (("quest", "quests"),),
    "reveal": (("location", "locations"),),
    "setStat": (("actor", "entities"),),
    "raiseMax": (("actor", "entities"),),
    "equip": (("actor", "entities"), ("item", "entities")),
    "unequip": (("actor", "entities"), ("item", "entities")),
    "setVar": (),
    "setName": (("actor", "entities"),),
}


def _qualified(effect: Effect, library: Library, within: str) -> Effect:
    """Spell out every reference in an effect, against the pack it came from.

    Parameters
    ----------
    effect : Effect
        An effect written in some pack.
    library : Library
        The compiled content.
    within : str
        The pack it was written in.

    Returns
    -------
    Effect
        The same effect with qualified ids. References that name nothing, and
        the actor `player`, are left as written.
    """
    body = dict(effect.authored()[effect.tag])
    for key, collection in _REFERENCES[effect.tag]:
        value = body.get(key)
        if not isinstance(value, str) or value in ("player", "opponent"):
            continue
        try:
            body[key] = library.resolve(value, collection, within=within)
        except ContentError:
            continue
    return Effect.model_validate({effect.tag: body})
