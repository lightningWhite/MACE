"""The Creator's Guide: eight questions that turn "I have no idea" into a pitch.

Planning backwards (`mace.wizard.planning`) is for an author who has a goal.
This is for the one who does not have a pitch yet, and the blank page is where
most would-be authors stop. The guide asks eight short questions in order; each
answer is written into `story.yml` as it is given, so an author who quits after
the third has still got something, and one who finishes has a readable pitch, a
goal, a start of a spine, stubs to make, and a note of what the world does
about it.

Like planning, it is a small state machine over pure data. `guide_start` gives
the first prompt; `guide_step(story, state, answer)` takes one answer (or a
move: skip, back) and returns the new story, the new state, and the next
prompt. The state is plain JSON, so it round-trips through a browser and a
half-finished guide can be picked up tomorrow. The terminal and the browser
render prompts and hold no logic.

Beside it sit two more ways out of the blank page, both pure and both seeded
through the same RNG service the world starter uses:

**Story shapes** — a fetch chain, a locked valley, a race against time, a
mystery with three clues, an escort. Each is a graph of beats and stubs, the
way the world starter is a graph of places. Like it they are **genre-neutral**:
a shape is a structure, and a flavour only supplies the names an author is
expected to rename.

**Sparks** — a line to push against ("a debt nobody will admit to"). *Another*
is the next seed, and the one that was liked can be got back.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

from mace.engine.rng import RandomSource
from mace.wizard.generators import FLAVOURS, Flavour
from mace.wizard.planning import Plan, plan_start, plan_step
from mace.wizard.story import Beat, Story, Stub, StubKind

__all__ = [
    "GUIDE",
    "SHAPES",
    "SPARKS",
    "GuideState",
    "GuideStep",
    "Prompt",
    "Shape",
    "apply_shape",
    "guide_start",
    "guide_step",
    "shape_outline",
    "spark",
]

DEFAULT_FLAVOUR = "settled-land"

#: Where the guide ends, and what it points at.
_DONE_TEXT = (
    "You have a pitch now. If you would like a first draft of the game, "
    "run `mace brief` (the author client's “Copy brief for Claude” button "
    "will do the same) and ask Claude for a first draft of the opening: it "
    "turns what you have written into a request Claude can answer."
)


# ── The guide ─────────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class GuideStep:
    """One question of the guide, as data.

    Attributes
    ----------
    id : str
        Stable name, and the key of the answer in the state.
    title : str
        A few words, for a heading.
    question : str
        What is asked.
    help : str
        Why it is asked, and how to think about it.
    example : str
        An answer, to show the size and spirit of one.
    feeds : str
        What the answer becomes in `story.yml`: `pitch`, `goal`, `beats`,
        `places`, `characters` or `note`.
    feeds_text : str
        The same, in words an author would use.
    """

    id: str
    title: str
    question: str
    help: str
    example: str
    feeds: Literal["pitch", "goal", "beats", "places", "characters", "note"]
    feeds_text: str


#: The eight prompts. Flavour lives here and nowhere in the engine, and the
#: examples are deliberately not a genre: a ferry-hand, a valley and a lamp
#: could be in any of them.
GUIDE: tuple[GuideStep, ...] = (
    GuideStep(
        id="who",
        title="Someone who wants something",
        question=(
            "Who is the player, and what do they want badly enough to leave "
            "home for?"
        ),
        help=(
            "Every journey starts with a want. It does not have to be noble — "
            "a debt, a grudge, a promise made at a graveside — only strong "
            "enough to get them out of the door."
        ),
        example=(
            "A ferry-hand's apprentice who needs her master's debt cleared "
            "before the harvest fair."
        ),
        feeds="pitch",
        feeds_text="Opens the pitch.",
    ),
    GuideStep(
        id="ending",
        title="How it ends",
        question="What does winning look like?",
        help=(
            "Say it as a picture you could see: a door opening, a ship "
            "leaving, a name cleared. It becomes the goal, and later the "
            "game's real win condition."
        ),
        example="She stands at the fair with the debt-book burned and the ferry hers.",
        feeds="goal",
        feeds_text="Becomes the goal, and goes in the pitch.",
    ),
    GuideStep(
        id="obstacle",
        title="Something in the way",
        question="What one big thing stops them getting it outright?",
        help=(
            "A person, a place or a problem. If the player could simply walk "
            "up and take it there would be no game, so what says no?"
        ),
        example="The creditor owns every boat on the river, and he will not sell.",
        feeds="pitch",
        feeds_text="Goes in the pitch.",
    ),
    GuideStep(
        id="take",
        title="What would it take?",
        question="What does the player need before they can win?",
        help=(
            "This is planning backwards. Answer with a step (“find the old "
            "ledger”), then it asks what that step needs, and so on. A blank "
            "answer ends it, or press Skip to come back later."
        ),
        example="Prove the debt was already paid",
        feeds="beats",
        feeds_text="Each answer becomes a beat, and may leave stubs.",
    ),
    GuideStep(
        id="places",
        title="A place for each step",
        question="Where does it all happen? Name the places, separated by commas.",
        help=(
            "Think of the map as the answers so far, standing in the world: "
            "where is the creditor, where is the ledger, where does it end? "
            "Each becomes a place to make when you open the map."
        ),
        example="The ferry landing, the creditor's counting-house, the fair green",
        feeds="places",
        feeds_text="Each becomes a place stub, and the pitch says where it is set.",
    ),
    GuideStep(
        id="faces",
        title="A face for each step",
        question=(
            "Who helps, who blocks, who is lying? Name a few, separated by "
            "commas or semicolons."
        ),
        help=(
            "Games are remembered for their people. For each, a few words on "
            "what they are to the player makes them easier to write later: "
            "“Orla - the creditor's clerk, secretly on her side”."
        ),
        example=(
            "Orla - the creditor's clerk, secretly on her side; "
            "Mr Venn - the creditor"
        ),
        feeds="characters",
        feeds_text="Each becomes a character stub, and the pitch says who matters.",
    ),
    GuideStep(
        id="push-back",
        title="The world pushes back",
        question="What is the world doing while the player dawdles?",
        help=(
            "A flood rising, a festival ending, winter coming. This is where "
            "MACE earns its keep: weather that moves, seasons that turn, and "
            "pressures that build with the clock make a story feel alive "
            "rather than waiting. You do not have to build it yet — "
            "writing it down is enough."
        ),
        example="The river is rising, and the ferry cannot run once it floods.",
        feeds="note",
        feeds_text="Kept as a note on the story.",
    ),
    GuideStep(
        id="losing",
        title="What losing costs",
        question="What does failing cost the player?",
        help=(
            "A deadline, a death, a door that closes for good. Without a "
            "cost there is no tension, and a cost does not have to be death: "
            "the fair ending with the debt unpaid is a loss."
        ),
        example="If the fair ends with the debt unpaid, the creditor takes the ferry.",
        feeds="note",
        feeds_text="Kept as a note on the story, as the lose condition.",
    ),
)

#: How many questions there are, for “3 of 8”.
TOTAL = len(GUIDE)

#: What the world-pushes-back answer is met with, in text: which MACE features
#: to look at when it is time to build it. Presentation only.
_WORLD_TIP = (
    "When you build it, MACE can do the pushing: a climate gives a region "
    "weather and seasons, and a world event can build pressure as days pass."
)

_TAKE = next(i for i, one in enumerate(GUIDE) if one.id == "take")


@dataclass(frozen=True, slots=True)
class GuideState:
    """Where the guide is, and what has been said so far.

    Attributes
    ----------
    step : int
        The question being asked, 0-based. `len(GUIDE)` means finished.
    said : tuple of (str, str)
        Step id and the answer given, in step order. Kept so that answering a
        step again replaces what the first answer wrote instead of adding to it.
    plan : Plan or None
        While the "what would it take?" step is under way, planning
        backwards' own state.
    """

    step: int = 0
    said: tuple[tuple[str, str], ...] = ()
    plan: Plan | None = None

    def answer_of(self, step_id: str) -> str | None:
        """What was said at a step.

        Parameters
        ----------
        step_id : str
            The step.

        Returns
        -------
        str or None
            The answer, or None when there was none.
        """
        return next((text for key, text in self.said if key == step_id), None)

    def record(self) -> dict[str, Any]:
        """Render for the wire.

        Returns
        -------
        dict
            JSON-safe; `GuideState.read` is its inverse.
        """
        return {
            "step": self.step,
            "said": {key: text for key, text in self.said},
            "plan": (
                None
                if self.plan is None
                else {"stage": self.plan.stage, "target": self.plan.target}
            ),
        }

    @classmethod
    def read(cls, raw: Any) -> GuideState:
        """Read a state a client sent back.

        Parameters
        ----------
        raw : object
            Whatever `record` made, after a round trip through JSON.

        Returns
        -------
        GuideState
            The state.

        Raises
        ------
        ValueError
            When it is not a state this guide gave out.
        """
        if not isinstance(raw, dict):
            raise ValueError("that is not a guide state")
        step, said, plan = raw.get("step"), raw.get("said", {}), raw.get("plan")
        if not isinstance(step, int) or isinstance(step, bool):
            raise ValueError("that is not a guide state")
        if not 0 <= step <= TOTAL:
            raise ValueError("that is not a step of the guide")
        known = {one.id for one in GUIDE}
        if not isinstance(said, dict) or not all(
            key in known and isinstance(text, str) for key, text in said.items()
        ):
            raise ValueError("that is not what the guide was told")
        order = {one.id: n for n, one in enumerate(GUIDE)}
        held = tuple(sorted(said.items(), key=lambda pair: order[pair[0]]))
        if plan is None:
            return cls(step, held)
        target = plan.get("target") if isinstance(plan, dict) else 0
        stage = plan.get("stage") if isinstance(plan, dict) else None
        if stage not in {"need", "make", "done"} or not (
            target is None or isinstance(target, str)
        ):
            raise ValueError("that is not a plan state")
        return cls(step, held, Plan(stage, target))


@dataclass(frozen=True, slots=True)
class Prompt:
    """What to show next.

    Attributes
    ----------
    kind : str
        `ask` or `done`.
    step : int
        Which question, 1-based; the total on `done`.
    total : int
        How many there are.
    id, title, text, help, example, feeds_text : str
        The question's parts. `text` is what to ask; during the planning step
        it is planning backwards' own question.
    note : str
        What just happened, or what to try. Empty when there is nothing to say.
    """

    kind: Literal["ask", "done"]
    step: int
    total: int
    id: str
    title: str
    text: str
    help: str = ""
    example: str = ""
    feeds_text: str = ""
    note: str = ""

    def record(self) -> dict[str, Any]:
        """Render for the wire.

        Returns
        -------
        dict
            JSON-safe.
        """
        return {
            "kind": self.kind,
            "step": self.step,
            "total": self.total,
            "id": self.id,
            "title": self.title,
            "text": self.text,
            "help": self.help,
            "example": self.example,
            "feedsText": self.feeds_text,
            "note": self.note,
        }


def guide_start(
    story: Story, state: GuideState | None = None
) -> tuple[GuideState, Prompt]:
    """Begin the guide, or pick it up where it stopped.

    Parameters
    ----------
    story : Story
        The story (the planning step reads its goal).
    state : GuideState or None
        A saved state to resume, or None for the beginning.

    Returns
    -------
    tuple of (GuideState, Prompt)
        The state and the question to ask.
    """
    state = state or GuideState()
    state, prompt = _arrive(story, state, state.step)
    return state, prompt


def guide_step(
    story: Story,
    state: GuideState,
    answer: str = "",
    *,
    move: Literal["next", "skip", "back"] = "next",
) -> tuple[Story, GuideState, Prompt]:
    """Take one answer, or one move.

    Parameters
    ----------
    story : Story
        The story so far.
    state : GuideState
        The current state.
    answer : str
        What the author typed. Blank leaves the step as it was and moves on.
    move : str
        `next` (the default) answers; `skip` moves on without answering; `back`
        returns to the previous question without undoing anything — answering
        it again replaces what it wrote.

    Returns
    -------
    tuple of (Story, GuideState, Prompt)
        The story with the answer applied, the next state, and what to ask.
    """
    answer = answer.strip()
    if move == "back":
        step = max(0, min(state.step, TOTAL) - 1)
        state, prompt = _arrive(story, replace(state, plan=None), step)
        return story, state, prompt
    if state.step >= TOTAL:
        return story, state, _done(story)

    if state.step == _TAKE:
        if move == "skip" or state.plan is None:
            return _leave(story, state, "")
        story, plan, asked = plan_step(story, state.plan, answer)
        if plan.stage == "done":
            return _leave(story, state, "That is the plan so far.")
        return (
            story,
            replace(state, plan=plan),
            _prompt(state.step, text=asked.text, note=asked.note),
        )

    if move == "skip" or not answer:
        return _leave(story, state, "")
    story, state = _answer(story, state, GUIDE[state.step], answer)
    return _leave(story, state, _after(GUIDE[state.step].id))


def _leave(
    story: Story, state: GuideState, note: str
) -> tuple[Story, GuideState, Prompt]:
    """Move on from the current step.

    Parameters
    ----------
    story : Story
        The story.
    state : GuideState
        The state.
    note : str
        What to say on arrival.

    Returns
    -------
    tuple of (Story, GuideState, Prompt)
        The same story, the next state, and its question.
    """
    state, prompt = _arrive(story, replace(state, plan=None), state.step + 1, note)
    return story, state, prompt


def _arrive(
    story: Story, state: GuideState, step: int, note: str = ""
) -> tuple[GuideState, Prompt]:
    """Land on a step.

    Parameters
    ----------
    story : Story
        The story.
    state : GuideState
        The state to move.
    step : int
        Where to.
    note : str
        What to say.

    Returns
    -------
    tuple of (GuideState, Prompt)
        The state there, and its question.
    """
    if step >= TOTAL:
        return replace(state, step=TOTAL, plan=None), _done(story, note)
    if step == _TAKE:
        plan, asked = plan_start(story)
        return replace(state, step=step, plan=plan), _prompt(
            step, text=asked.text, note=note
        )
    return replace(state, step=step, plan=None), _prompt(step, note=note)


def _prompt(step: int, *, text: str | None = None, note: str = "") -> Prompt:
    """Build the question for a step.

    Parameters
    ----------
    step : int
        Which, 0-based.
    text : str or None
        The question, when it is not the step's own.
    note : str
        What to say with it.

    Returns
    -------
    Prompt
        The prompt.
    """
    one = GUIDE[step]
    return Prompt(
        "ask",
        step + 1,
        TOTAL,
        one.id,
        one.title,
        text or one.question,
        one.help,
        one.example,
        one.feeds_text,
        note,
    )


def _done(story: Story, note: str = "") -> Prompt:
    """The last prompt, which points at the brief.

    Parameters
    ----------
    story : Story
        The story.
    note : str
        What to say with it.

    Returns
    -------
    Prompt
        The prompt.
    """
    return Prompt(
        "done", TOTAL, TOTAL, "done", "That is the guide", _DONE_TEXT, note=note
    )


def _after(step_id: str) -> str:
    """What to say after a step is answered.

    Parameters
    ----------
    step_id : str
        The step.

    Returns
    -------
    str
        A note, or nothing.
    """
    return {
        "push-back": _WORLD_TIP,
        "ending": "That is your goal now.",
        "places": "Each place is waiting to be made on the map.",
        "faces": "Each person is waiting to be written.",
    }.get(step_id, "Noted.")


# ── Writing an answer into the story ──────────────────────────────────────


def _sentence(lead: str, text: str) -> str:
    """Make an answer into a sentence of the pitch.

    Parameters
    ----------
    lead : str
        What to open with, or nothing.
    text : str
        The answer.

    Returns
    -------
    str
        One sentence, with its full stop.
    """
    text = (f"{lead} {text}" if lead else text).strip()
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else f"{text}."


def _split_item(part: str) -> tuple[str, str]:
    """Split one list item into a name and what is said about it.

    Parameters
    ----------
    part : str
        `Orla - the clerk`.

    Returns
    -------
    tuple of (str, str)
        The name, and the notes.
    """
    pieces = re.split(r"\s[-–—]\s|:\s*", part.strip(), maxsplit=1)
    return pieces[0].strip(), pieces[1].strip() if len(pieces) > 1 else ""


def _listing(text: str) -> list[tuple[str, str]]:
    """Read a list of names, each with an optional few words on it.

    Parameters
    ----------
    text : str
        `Orla - the clerk; Mr Venn - the creditor`, or plain commas.

    Returns
    -------
    list of (str, str)
        Name and notes, in order.
    """
    if re.search(r"[;\n]", text):
        parts = re.split(r"[;\n]", text)
    elif re.search(r"\s[-–—]\s|:", text):
        parts = [text]  # commas belong to the notes
    else:
        parts = text.split(",")
    pairs = [_split_item(part) for part in parts if part.strip()]
    return [(name[0].upper() + name[1:], notes) for name, notes in pairs if name]


def _plain_names(text: str) -> list[str]:
    """Just the names out of a list.

    Parameters
    ----------
    text : str
        An answer to a list question.

    Returns
    -------
    list of str
        The names.
    """
    return [name for name, _ in _listing(text)]


def _join_names(names: Sequence[str]) -> str:
    """`A, B and C`.

    Parameters
    ----------
    names : sequence of str
        The names.

    Returns
    -------
    str
        The names, as a phrase.
    """
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _contribution(step_id: str, answer: str) -> dict[str, Any]:
    """What an answer writes, as a function of the answer alone.

    Purely a function of the step and the answer, so that the same call can be
    made on the *old* answer to take its writing back out.

    Parameters
    ----------
    step_id : str
        The step.
    answer : str
        What was said.

    Returns
    -------
    dict
        Any of `pitch` (a sentence), `goal`, `notes` (a line), and `stubs` (a
        list of kind, name and notes).
    """
    if step_id == "who":
        return {"pitch": _sentence("", answer)}
    if step_id == "ending":
        return {
            "goal": answer,
            "pitch": _sentence("The story ends like this:", answer),
        }
    if step_id == "obstacle":
        return {"pitch": _sentence("Standing in the way:", answer)}
    if step_id == "places":
        pairs = _listing(answer)
        return {
            "pitch": _sentence(
                "It takes place around", _join_names(_plain_names(answer))
            ),
            "stubs": [
                ("place", name, notes or "Where the story happens.")
                for name, notes in pairs
            ],
        }
    if step_id == "faces":
        pairs = _listing(answer)
        return {
            "pitch": _sentence(
                "The people who matter:", _join_names(_plain_names(answer))
            ),
            "stubs": [("character", name, notes) for name, notes in pairs],
        }
    if step_id == "push-back":
        return {"notes": _sentence("The world pushes back:", answer)}
    if step_id == "losing":
        return {"notes": _sentence("Losing costs:", answer)}
    return {}


def _answer(
    story: Story, state: GuideState, step: GuideStep, answer: str
) -> tuple[Story, GuideState]:
    """Write one answer, taking back what an earlier one wrote.

    Parameters
    ----------
    story : Story
        The story.
    state : GuideState
        The state.
    step : GuideStep
        The step answered.
    answer : str
        What was said.

    Returns
    -------
    tuple of (Story, GuideState)
        The edited story and the state remembering the answer.
    """
    pitch, goal, notes = story.pitch, story.goal, story.notes
    old = state.answer_of(step.id)
    if old is not None:
        before = _contribution(step.id, old)
        pitch = _without(pitch, before.get("pitch"))
        notes = _without(notes, before.get("notes"))
        if before.get("goal") and goal == before["goal"]:
            goal = ""
        for kind, name, note in before.get("stubs", ()):
            found = next(
                (
                    one
                    for one in story.stubs
                    if (one.kind, one.name, one.notes) == (kind, name, note)
                    and not one.becomes
                ),
                None,
            )
            if found:
                story = story.without_stub(found.id)
    now = _contribution(step.id, answer)
    if now.get("pitch"):
        pitch = f"{pitch} {now['pitch']}".strip()
    if now.get("notes"):
        notes = f"{notes}\n{now['notes']}".strip()
    if now.get("goal"):
        goal = now["goal"]
    story = story.model_copy(update={"pitch": pitch, "goal": goal, "notes": notes})
    for kind, name, note in now.get("stubs", ()):
        if any(
            one.kind == kind and one.name.lower() == name.lower() and not one.becomes
            for one in story.stubs
        ):
            continue  # planning backwards already left this one
        kind_: StubKind = kind
        story = story.with_stub(
            Stub(id=story.fresh_stub_id(name), kind=kind_, name=name, notes=note)
        )
    kept = tuple(pair for pair in state.said if pair[0] != step.id)
    order = {one.id: n for n, one in enumerate(GUIDE)}
    said = tuple(sorted((*kept, (step.id, answer)), key=lambda pair: order[pair[0]]))
    return story, replace(state, said=said)


def _without(text: str, piece: str | None) -> str:
    """Take one sentence or line back out of a text.

    Parameters
    ----------
    text : str
        The text.
    piece : str or None
        What was added.

    Returns
    -------
    str
        The text without it, tidied.
    """
    if not piece:
        return text
    lines = [one for one in text.replace(piece, "").splitlines()]
    return "\n".join(" ".join(one.split()) for one in lines).strip()


# ── Story shapes ──────────────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class Slot:
    """A name a shape needs filled in.

    Attributes
    ----------
    key : str
        What the beat titles call it, as `{key}`.
    kind : str
        The stub it becomes: `place`, `character`, `item` or `flag`.
    pool : str
        Where its name comes from: `hub`, `town`, `wild`, `person`, `thing`,
        or `fixed`.
    role : str
        What it is in the story, in a few words. Shown on a shape's card and
        kept on the stub as its note.
    """

    key: str
    kind: StubKind
    pool: Literal["hub", "town", "wild", "person", "thing", "fixed"]
    role: str


@dataclass(frozen=True, slots=True)
class ShapeBeat:
    """A beat of a shape.

    Attributes
    ----------
    key : str
        Names it inside the shape, so `after` can point at it.
    title : str
        With `{slot}` where a name goes.
    after : tuple of str
        Keys of the beats that come first.
    """

    key: str
    title: str
    after: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Shape:
    """A story shape: a graph of beats and stubs with the names left blank.

    Attributes
    ----------
    id, name : str
        Identity.
    blurb : str
        One line of what kind of story it is.
    goal : str
        The goal it suggests, with `{slot}` names; used only when the story
        has none.
    slots : tuple of Slot
        The names it needs.
    beats : tuple of ShapeBeat
        The spine, last beat last.
    """

    id: str
    name: str
    blurb: str
    goal: str
    slots: tuple[Slot, ...]
    beats: tuple[ShapeBeat, ...]


SHAPES: tuple[Shape, ...] = (
    Shape(
        id="fetch-chain",
        name="A fetch chain",
        blurb="Everybody has what you need, and wants something else first.",
        goal="Bring {prize} home to {home}.",
        slots=(
            Slot("home", "place", "hub", "where it starts and ends"),
            Slot("far", "place", "wild", "the far place the first thing is found"),
            Slot("holder", "character", "person", "whoever holds the prize"),
            Slot("token", "item", "thing", "what the holder wants first"),
            Slot("prize", "item", "thing", "what the player is really after"),
        ),
        beats=(
            ShapeBeat("learn", "Hear who has {prize}"),
            ShapeBeat("token", "Find {token} in {far}", ("learn",)),
            ShapeBeat(
                "trade", "Trade {token} to {holder} for {prize}", ("learn", "token")
            ),
            ShapeBeat("return", "Bring {prize} home to {home}", ("trade",)),
        ),
    ),
    Shape(
        id="locked-valley",
        name="A locked valley",
        blurb="One way in, one gate, and the world behind it is the prize.",
        goal="Get through {gate} and reach {inside}.",
        slots=(
            Slot("home", "place", "hub", "the safe place at the start"),
            Slot("gate", "place", "town", "the way in, shut"),
            Slot("inside", "place", "wild", "what lies behind the gate"),
            Slot("keeper", "character", "person", "whoever can open the gate"),
            Slot("key", "item", "thing", "what opens it"),
        ),
        beats=(
            ShapeBeat("shut", "Find out why {gate} is shut"),
            ShapeBeat("trust", "Win the trust of {keeper}", ("shut",)),
            ShapeBeat("key", "Get {key} from {keeper}", ("trust",)),
            ShapeBeat("open", "Open {gate} with {key}", ("key",)),
            ShapeBeat("inside", "Cross into {inside}", ("open",)),
        ),
    ),
    Shape(
        id="race-against-time",
        name="A race against time",
        blurb="It ends whether or not you are ready. Every day counts.",
        goal="Reach {far} and be back at {home} before {deadline}.",
        slots=(
            Slot("home", "place", "hub", "where the clock is felt"),
            Slot("far", "place", "wild", "where the answer is"),
            Slot(
                "helper", "character", "person", "someone who knows how long there is"
            ),
            Slot("cargo", "item", "thing", "what must be got there in time"),
            Slot("deadline", "flag", "fixed", "the moment it is too late"),
        ),
        beats=(
            ShapeBeat("warned", "Learn what is coming from {helper}"),
            ShapeBeat("gather", "Gather {cargo}", ("warned",)),
            ShapeBeat("go", "Reach {far} before {deadline}", ("gather",)),
            ShapeBeat("back", "Be back at {home} in time", ("go",)),
        ),
    ),
    Shape(
        id="three-clues",
        name="A mystery with three clues",
        blurb="Something happened. Three places each hold a piece of it.",
        goal="Name who is behind it, and prove it to {suspect}.",
        slots=(
            Slot("one", "place", "town", "the first clue lies here"),
            Slot("two", "place", "town", "the second clue lies here"),
            Slot("three", "place", "wild", "the third clue lies here"),
            Slot("suspect", "character", "person", "who it turns out to be"),
            Slot("witness", "character", "person", "someone who saw, and is afraid"),
        ),
        beats=(
            ShapeBeat("a", "Find the first clue at {one}"),
            ShapeBeat("b", "Find the second clue at {two}"),
            ShapeBeat("c", "Find the third clue at {three}"),
            ShapeBeat("truth", "Piece the clues together", ("a", "b", "c")),
            ShapeBeat("face", "Confront {suspect}", ("truth",)),
        ),
    ),
    Shape(
        id="escort",
        name="An escort",
        blurb="Somebody has to get there alive, and it is not you they trust.",
        goal="Deliver {charge} safely to {far}.",
        slots=(
            Slot("home", "place", "hub", "where the charge is met"),
            Slot("danger", "place", "wild", "the bad stretch of the road"),
            Slot("far", "place", "town", "where the charge is going"),
            Slot("charge", "character", "person", "who must be kept alive"),
            Slot("foe", "character", "person", "who would rather they were not"),
        ),
        beats=(
            ShapeBeat("meet", "Meet {charge} at {home} and agree terms"),
            ShapeBeat("past", "Get {charge} past {danger}", ("meet",)),
            ShapeBeat("foe", "Shake off {foe} on the road", ("meet",)),
            ShapeBeat("deliver", "Deliver {charge} to {far}", ("past", "foe")),
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class _Names:
    """Words for the people and things a flavour's shapes need.

    Attributes
    ----------
    people : tuple of str
        Character names.
    things : tuple of str
        Names of items.
    deadline : str
        What the deadline of a race against time is called.
    """

    people: tuple[str, ...]
    things: tuple[str, ...]
    deadline: str


#: Beside the place names every `Flavour` already has. Not a genre system: the
#: same list could be reskinned without touching a shape.
_NAMES: dict[str, _Names] = {
    "settled-land": _Names(
        people=(
            "Orla the Ferrywoman",
            "Old Hob",
            "Mistress Venn",
            "Brother Aldous",
            "Tam Fletcher",
            "The Reeve",
            "Wren",
            "Dunstan",
        ),
        things=(
            "the Lantern",
            "a Sealed Letter",
            "the Ledger",
            "a Silver Key",
            "the Heirloom",
            "a Bundle of Herbs",
            "the Old Map",
            "a Tinker's Charm",
        ),
        deadline="the first frost",
    ),
    "frontier": _Names(
        people=(
            "Marshal Cade",
            "Dr Imani",
            "Rook",
            "The Surveyor",
            "Juno Pike",
            "Old Sable",
            "Teodor",
            "The Quartermaster",
        ),
        things=(
            "the Seed Vault Key",
            "a Water Permit",
            "the Survey Chart",
            "a Spare Coupling",
            "the Beacon Core",
            "a Case of Medicine",
            "the Claim Papers",
            "a Signal Flare",
        ),
        deadline="the last supply drop",
    ),
    "stations": _Names(
        people=(
            "Chief Okafor",
            "Pilot Lin",
            "The Dockmaster",
            "Vesna",
            "Rho-9",
            "Quartermaster Bell",
            "Auditor Strand",
            "Kit",
        ),
        things=(
            "the Access Chit",
            "a Fuel Cell",
            "the Black Box",
            "a Pressure Seal",
            "the Manifest",
            "a Coolant Pump",
            "the Override Card",
            "a Data Spool",
        ),
        deadline="the air running out",
    ),
}


def _flavour(flavour: str | None) -> Flavour:
    """Look up a naming palette.

    Parameters
    ----------
    flavour : str or None
        Its id, or None for the default.

    Returns
    -------
    Flavour
        The palette.

    Raises
    ------
    KeyError
        When there is no such flavour.
    """
    wanted = flavour or DEFAULT_FLAVOUR
    found = next((one for one in FLAVOURS if one.id == wanted), None)
    if found is None:
        raise KeyError(f"no flavour `{wanted}`; try {[one.id for one in FLAVOURS]}")
    return found


def _fill(text: str, names: dict[str, str]) -> str:
    """Put names into a template.

    Parameters
    ----------
    text : str
        Text with `{slot}` in it.
    names : dict
        Slot key to name.

    Returns
    -------
    str
        The text.
    """
    return re.sub(r"\{(\w+)\}", lambda m: names.get(m.group(1), m.group(0)), text)


def shape_outline(shape: Shape) -> dict[str, Any]:
    """A shape as a card shows it, with roles where the names go.

    Parameters
    ----------
    shape : Shape
        The shape.

    Returns
    -------
    dict
        JSON-safe: `id`, `name`, `blurb`, `beats` (titles, with roles for
        names) and `stubs` (kind and role).
    """
    roles = {one.key: f"[{one.role}]" for one in shape.slots}
    return {
        "id": shape.id,
        "name": shape.name,
        "blurb": shape.blurb,
        "beats": [
            {
                "title": _fill(one.title, roles),
                "after": [b for b in one.after],
            }
            for one in shape.beats
        ],
        "stubs": [{"kind": one.kind, "role": one.role} for one in shape.slots],
    }


def apply_shape(
    story: Story,
    shape_id: str,
    flavour: str | None = None,
    seed: str | int = "mace",
) -> Story:
    """Seed a story with a shape, keeping everything already there.

    Beats and stubs are added through the story's own id rules, so one that
    collides with an author's gets a numbered id instead of replacing it. Names
    already used by a stub are not picked again while there are others. The
    goal is set from the shape only when the story has none.

    Parameters
    ----------
    story : Story
        The story.
    shape_id : str
        Which shape.
    flavour : str or None
        The naming palette; default `settled-land`.
    seed : str or int
        The same seed makes the same names, so a draft that was liked can be
        got back.

    Returns
    -------
    Story
        The story with the shape's beats and stubs added.

    Raises
    ------
    KeyError
        When the shape or the flavour does not exist.
    """
    shape = next((one for one in SHAPES if one.id == shape_id), None)
    if shape is None:
        raise KeyError(f"no shape `{shape_id}`; try {[one.id for one in SHAPES]}")
    palette = _flavour(flavour)
    words = _NAMES[palette.id]
    stream = RandomSource(str(seed)).stream("wizard.story-shape")
    pools = {
        "hub": list(palette.hub),
        "town": list(palette.settlements),
        "wild": list(palette.wilds),
        "person": list(words.people),
        "thing": list(words.things),
    }
    taken = {one.name for one in story.stubs}

    names: dict[str, str] = {}
    for slot in shape.slots:
        if slot.pool == "fixed":
            names[slot.key] = words.deadline
            continue
        options = [one for one in pools[slot.pool] if one not in taken] or pools[
            slot.pool
        ]
        pick = options[stream.below(len(options))]
        pools[slot.pool] = [one for one in pools[slot.pool] if one != pick] or [pick]
        names[slot.key] = pick
        taken.add(pick)

    ids: dict[str, str] = {}
    for one in shape.beats:
        title = _fill(one.title, names)
        beat = Beat(
            id=story.fresh_beat_id(title),
            title=title,
            after=tuple(ids[key] for key in one.after),
        )
        ids[one.key] = beat.id
        story = story.with_beat(beat)
    for slot in shape.slots:
        name = names[slot.key]
        story = story.with_stub(
            Stub(
                id=story.fresh_stub_id(name),
                kind=slot.kind,
                name=name,
                notes=f"{slot.role[0].upper()}{slot.role[1:]}. From “{shape.name}”.",
            )
        )
    if not story.goal:
        story = story.say(goal=_fill(shape.goal, names))
    return story


# ── Sparks ────────────────────────────────────────────────────────────────

#: One-line prompts to push against, per flavour. Not plots: each is a thing
#: that is true of the world and wants a reason.
SPARKS: dict[str, tuple[str, ...]] = {
    "settled-land": (
        "a debt nobody will admit to",
        "a bridge that is only safe at low water",
        "a bell that rang once, at the wrong hour, and nobody will say why",
        "the miller who has not ground a grain in a year and is still rich",
        "a road that the map and the milestones disagree about",
        "an inn where every guest arrived on the same night",
        "a well that is sweeter than it should be",
        "a boundary stone that has moved, and a neighbour who swears it has not",
        "the fair is in three days and the one person who can open it is missing",
        "a wedding that two families are quietly hoping will not happen",
        "a stranger who knows everyone's name and has never been here",
        "the lord's seal on a letter the lord did not write",
        "a hedge that grows back overnight, only on one side",
        "a ferry that will only cross for those who have paid twice",
        "someone is leaving small gifts at the old shrine, and it is not the priest",
        "a tithe barn locked from the inside",
        "a winter that came a month early to one valley only",
        "the apprentice who is better than the master, and knows it",
        "a map pinned inside a coffin lid",
        "the road to the next town is shorter going than coming back",
        "a festival with one rule that nobody remembers the reason for",
        "a market stall that is always there and never has a seller",
        "the well-meaning healer whose cures all work a little too slowly",
        "an orchard whose owner pays for apples nobody ever sees picked",
        "a river that is lower every morning than it was the night before",
        "a name carved on every gatepost in the parish, in the same hand",
    ),
    "frontier": (
        "a well that came up dry the day the survey team left",
        "a landing field with one more ship parked than was ever delivered",
        "the only doctor within a month's travel, and a debt to her",
        "a claim that two people filed on the same morning, in the same ink",
        "a radio that plays a voice at dusk and has no one to answer to",
        "a fence line that someone keeps moving at night",
        "the last supply run was late, and the manifest does not add up",
        "a town that voted to stay, and nobody will say what it voted against",
        "dust storms that stop, exactly, at one particular ridge",
        "a map with a settlement on it that nobody has ever been to",
        "the marshal is honest, and it is making everyone nervous",
        "a water ration that is slightly more generous for one family",
        "a lantern left burning in the one window that faces the waste",
        "a trader who accepts only the old coins, and pays double",
        "a grave with no name and fresh flowers",
        "a bridge built by someone who left no record of why",
        "a drift of wreckage with a locked door in the middle of it",
        "the settlers' pact has a clause nobody read until now",
        "a child who walked in from the waste with the right directions to somewhere",
        "a new boss at the depot who knows the old routes too well",
        "the rains are two weeks late and everyone is acting as though they are not",
        "a claim-jumper who turns out to be right",
        "an old track that goes straight through a place on no map",
        "a stolen engine part, and a mechanic with a very good alibi",
        "a long-wave signal that repeats the name of a town that burned a decade ago",
    ),
    "stations": (
        "an airlock log with a gap exactly one hour long",
        "a docking fee that was waived, once, for a ship nobody remembers",
        "the maintenance crew who never seem to go off shift",
        "a corridor that is a few metres longer than the plans say",
        "a cargo manifest that lists a thing the station has no use for",
        "the oxygen scrubbers are fine, and the readings say otherwise",
        "an automated voice that has started saying goodnight",
        "a station that ought to be dark but its lights blink in a pattern",
        "the pilot who landed without a flight plan and paid in cash",
        "a locked bay that is, on paper, empty",
        "a rumour that the next shuttle is not coming",
        "an inspection that arrived before anyone requested it",
        "a debt owed to a person who has not been aboard in years",
        "a bunk that is slept in by someone not on the crew list",
        "a distress beacon that stops whenever anyone gets close",
        "a station council with one chair that has never been filled",
        "the supply of something small that is quietly running low",
        "a window that someone painted over, from the outside",
        "a repair that holds, and nobody will say who did it",
        "a long shift schedule that, folded, makes a map",
        "the old hands will not use the third elevator",
        "a shipment of ordinary goods under heavy guard",
        "a priority message nobody can find the sender of",
        "a drydock in use at an hour when no ship is booked",
        "the one honest auditor, and a very full week",
    ),
}

#: The flavours that have sparks: the same ones the world starter has.
SPARK_FLAVOURS: tuple[str, ...] = tuple(one.id for one in FLAVOURS)


def spark(flavour: str | None = None, seed: str | int = 0) -> str:
    """A one-line prompt to push against.

    Parameters
    ----------
    flavour : str or None
        Which list to draw from; default `settled-land`.
    seed : str or int
        The same seed gives the same line. “Another” is the next seed.

    Returns
    -------
    str
        The line.

    Raises
    ------
    KeyError
        When there is no such flavour.
    """
    palette = _flavour(flavour)
    stream = RandomSource(str(seed)).stream("wizard.story-spark")
    return stream.choice(SPARKS[palette.id])
