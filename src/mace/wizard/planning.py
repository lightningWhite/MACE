"""Planning backwards: the story built from the end toward the start.

Authors know where a story finishes long before they know how it begins, so
the question this flow asks is always the same one: *what does the player need
before they can do this?* Each answer becomes a beat that the one just asked
about follows, and then — because a beat usually needs somebody or something —
the flow offers to leave a stub for each. Blank stops it.

It is a small state machine over pure data, not a loop: `plan_start` gives the
first prompt, and `plan_step(story, plan, answer)` takes one answer and returns
the new story, the new state, and the next prompt. The terminal calls it in a
`while`; the browser will call it once per button press. Neither holds any
logic.

Nothing here touches a project or the disk: stubs are made only on the story,
and become real objects the first time a picker uses one
(`mace.wizard.story.realize`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from mace.wizard.story import Beat, Story, Stub, StubKind

__all__ = ["KIND_WORDS", "Plan", "Prompt", "parse_stub", "plan_start", "plan_step"]

#: What an author may type for each kind of stub.
KIND_WORDS: dict[str, StubKind] = {
    "character": "character",
    "person": "character",
    "npc": "character",
    "item": "item",
    "thing": "item",
    "place": "place",
    "location": "place",
    "quest": "quest",
    "flag": "flag",
}

_DONE = "That is the plan so far."


@dataclass(frozen=True, slots=True)
class Plan:
    """Where the flow is.

    Attributes
    ----------
    stage : str
        `need` (asking what comes before `target`), `make` (asking what to
        make for `target`), or `done`.
    target : str or None
        The beat being asked about, or None for the goal itself.
    """

    stage: Literal["need", "make", "done"]
    target: str | None = None


@dataclass(frozen=True, slots=True)
class Prompt:
    """What to ask next.

    Attributes
    ----------
    kind : str
        `need`, `make`, or `done`, so a front-end can pick the right input.
    text : str
        The question.
    note : str
        What just happened, or what went wrong with the last answer. Empty
        when there is nothing to say.
    """

    kind: Literal["need", "make", "done"]
    text: str
    note: str = ""


def plan_start(story: Story, beat_id: str | None = None) -> tuple[Plan, Prompt]:
    """Begin planning backwards from the goal, or from one beat.

    Parameters
    ----------
    story : Story
        The story.
    beat_id : str or None
        The beat to plan before, or None for the goal.

    Returns
    -------
    tuple of (Plan, Prompt)
        The starting state and the first question. An unknown beat id plans
        from the goal instead.
    """
    target = beat_id if beat_id and story.beat(beat_id) else None
    plan = Plan("need", target)
    return plan, _ask_need(story, plan)


def plan_step(story: Story, plan: Plan, answer: str) -> tuple[Story, Plan, Prompt]:
    """Take one answer.

    Parameters
    ----------
    story : Story
        The story so far.
    plan : Plan
        The current state.
    answer : str
        What the author typed. Blank moves on: out of the stub questions, or
        out of the flow.

    Returns
    -------
    tuple of (Story, Plan, Prompt)
        The story with the answer applied, the next state, and what to ask.
    """
    answer = answer.strip()
    if plan.stage == "done":
        return story, plan, Prompt("done", _DONE)

    if plan.stage == "need":
        if not answer:
            return story, Plan("done", plan.target), Prompt("done", _DONE)
        beat = Beat(id=story.fresh_beat_id(answer), title=answer)
        story = story.with_beat(beat)
        if plan.target is not None:
            earlier = story.beat(plan.target)
            if earlier is not None:
                story = story.with_beat(
                    earlier.model_copy(update={"after": (*earlier.after, beat.id)})
                )
        return story, Plan("make", beat.id), _ask_make(f"Added the beat “{answer}”.")

    # stage == "make"
    if not answer:
        moved = Plan("need", plan.target)
        return story, moved, _ask_need(story, moved)
    parsed = parse_stub(answer)
    if parsed is None:
        return (
            story,
            plan,
            _ask_make(
                "Start with what it is: character, item, place, quest or flag "
                "— for example “character the ferryman”."
            ),
        )
    kind, name = parsed
    needed_for = story.beat(plan.target or "")
    why = f"Needed for “{needed_for.title}”." if needed_for else ""
    stub = Stub(id=story.fresh_stub_id(name), kind=kind, name=name, notes=why)
    return story.with_stub(stub), plan, _ask_make(f"Noted the {kind} “{name}”.")


def parse_stub(text: str) -> tuple[StubKind, str] | None:
    """Read `character the ferryman` as a kind and a name.

    Parameters
    ----------
    text : str
        What the author typed: a kind, then the name.

    Returns
    -------
    tuple or None
        The kind and name, or None when it does not start with a kind or has
        no name. A leading article on the name is dropped.
    """
    word, _, rest = text.strip().partition(" ")
    kind = KIND_WORDS.get(word.lower().rstrip(":,"))
    name = rest.strip()
    for article in ("the ", "a ", "an "):
        if name.lower().startswith(article):
            name = name[len(article) :].strip()
            break
    if kind is None or not name:
        return None
    return kind, name[0].upper() + name[1:]


def _ask_need(story: Story, plan: Plan) -> Prompt:
    """The question that grows the plan backwards.

    Parameters
    ----------
    story : Story
        The story.
    plan : Plan
        The state, whose target is what the question is about.

    Returns
    -------
    Prompt
        The question.
    """
    beat = story.beat(plan.target) if plan.target else None
    about = beat.title if beat else (story.goal or "reach the goal")
    return Prompt(
        "need",
        f"What does the player need before they can do “{about}”? (blank to stop)",
    )


def _ask_make(note: str) -> Prompt:
    """The question that leaves stubs for a beat's people and things.

    Parameters
    ----------
    note : str
        What just happened.

    Returns
    -------
    Prompt
        The question.
    """
    return Prompt(
        "make",
        "Anything to make for this? (a character, item, place… blank to skip)",
        note,
    )
