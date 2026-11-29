"""The Story screen of `mace author`: the plan, beside the build.

A thin renderer. What a story *is* — beats, stubs, the order they hang in, what
planning backwards asks next — lives in `mace.wizard.story` and
`mace.wizard.planning` as pure data, so the web client can draw the same
screen. This module only prints it and reads answers.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from mace.cli.author import Leave, _short, _wrap
from mace.wizard.flows import FLOWS
from mace.wizard.generators import FLAVOURS
from mace.wizard.guide import (
    SHAPES,
    SPARK_FLAVOURS,
    apply_shape,
    guide_start,
    guide_step,
    shape_outline,
    spark,
)
from mace.wizard.planning import KIND_WORDS, plan_start, plan_step
from mace.wizard.query import Query
from mace.wizard.story import Beat, Stub

if TYPE_CHECKING:  # pragma: no cover — types only
    from mace.cli.author import Wizard

__all__ = ["StoryScreen"]

#: What each key does, in the order the screen offers them.
_ACTIONS = (
    "[p] pitch   [g] goal   [a] add beat   [e] edit beat   [r] remove beat",
    "[l] link beat to content   [n] new stub   [m] edit stub   [d] drop stub",
    "[G] the Creator's Guide   [s] story shape   [k] spark   [b] plan backwards",
    "[c] mark done   [q] back",
)


class StoryScreen:
    """One visit to the Story screen.

    Parameters
    ----------
    wizard : Wizard
        The session, for its project and its way of talking.
    """

    def __init__(self, wizard: Wizard) -> None:
        self.wizard = wizard
        self.say = wizard.say
        self.ask = wizard.ask
        self.project = wizard.project

    # ── The screen ────────────────────────────────────────────────────────

    def run(self) -> None:
        """Show the story and act on what the author picks.

        Raises
        ------
        Leave
            When the author goes back.
        """
        while True:
            self.draw()
            raw = self.ask()
            typed = raw.lower()
            if typed in {"", "q", "back"}:
                raise Leave
            if raw == "G" or typed == "guide":
                self._guide()
                continue
            if typed == "p":
                self._words("pitch")
            elif typed == "g":
                self._words("goal")
            elif typed == "a":
                self._add_beat()
            elif typed == "e":
                self._edit_beat()
            elif typed == "r":
                self._remove_beat()
            elif typed == "l":
                self._link_beat()
            elif typed == "n":
                self._new_stub()
            elif typed == "m":
                self._edit_stub()
            elif typed == "d":
                self._drop_stub()
            elif typed == "s":
                self._shape()
            elif typed == "k":
                self._spark()
            elif typed == "b":
                self._plan_backwards()
            elif typed == "c":
                self._toggle_done()
            else:
                self.say("  One of the letters above, or blank to go back.")

    def draw(self) -> None:
        """Print the whole story."""
        story = self.project.story
        self.say("")
        self.say("  STORY — what you mean to build, and how far you are")
        self.say("")
        self.say("  Pitch")
        self._paragraph(story.pitch, "(not written yet)")
        self.say("")
        self.say("  Goal")
        self._paragraph(story.goal, "(not written yet)")
        self.say("")
        self.say("  Beats")
        if story.empty:
            self.say("    (nothing yet — start with [G], the Creator's Guide)")
        elif not story.beats:
            self.say("    (none yet — try [b] to plan backwards from the goal)")
        for number, (depth, beat) in enumerate(self._ordered(), start=1):
            mark = "✓" if beat.realized_by else "○"
            where = f"  → {', '.join(beat.realized_by)}" if beat.realized_by else ""
            self.say(f"  {number:>2}. {'  ' * depth}{mark} {beat.title}{where}")
        self.say("")
        self.say("  Still to make")
        if not story.stubs:
            self.say("    (nothing planned)")
        for number, stub in enumerate(story.stubs, start=1):
            state = f"→ {stub.becomes}" if stub.becomes else "not made yet"
            self.say(
                f"  {number:>2}. {stub.kind:<10}{_short(stub.name, 26):<28}{state}"
            )
        for problem in self.project.report().problems:
            if problem.collection == "story" and problem.severity.value == "warning":
                self.say(f"    ! {problem.message}")
        self.say("")
        for line in _ACTIONS:
            self.say(f"      {line}")

    def _paragraph(self, text: str, empty: str) -> None:
        """Print wrapped text, keeping the author's own line breaks.

        Parameters
        ----------
        text : str
            The text.
        empty : str
            What to show when there is none.
        """
        if not text:
            self.say(f"    {empty}")
            return
        for paragraph in text.splitlines():
            for line in _wrap(paragraph, 64) or [""]:
                self.say(f"    {line}")

    def _ordered(self) -> list[tuple[int, Beat]]:
        """The beats in the order they are shown and numbered.

        Returns
        -------
        list of tuple
            Depth and beat.
        """
        return list(self.project.story.tree())

    # ── Words ─────────────────────────────────────────────────────────────

    def _words(self, which: str) -> None:
        """Edit the pitch or the goal, a line at a time.

        Parameters
        ----------
        which : str
            `pitch` or `goal`.
        """
        current = getattr(self.project.story, which)
        if current:
            self.say(f"  Now: {current}")
            self.say(
                "  Type the new one; a blank line ends it. "
                "Blank straight away keeps it."
            )
        else:
            self.say("  A blank line ends it.")
        lines: list[str] = []
        while True:
            typed = self.ask("  + ")
            if not typed:
                break
            lines.append(typed)
        if not lines:
            return
        self.project.tell(self.project.story.say(**{which: "\n".join(lines)}))
        self.say(f"  ✓ {which} set")

    # ── Beats ─────────────────────────────────────────────────────────────

    def _which_beat(self, prompt: str) -> Beat | None:
        """Ask which beat, by number as drawn.

        Parameters
        ----------
        prompt : str
            The question.

        Returns
        -------
        Beat or None
            The beat, or None if the answer was blank or not a beat.
        """
        shown = self._ordered()
        if not shown:
            self.say("  No beats yet.")
            return None
        typed = self.ask(prompt)
        if typed.isdigit() and 1 <= int(typed) <= len(shown):
            return shown[int(typed) - 1][1]
        return None

    def _add_beat(self) -> None:
        """Add a beat, optionally following another."""
        title = self.ask("What happens?  ")
        if not title:
            return
        story = self.project.story
        beat = Beat(id=story.fresh_beat_id(title), title=title)
        story = story.with_beat(beat)
        self.project.tell(story)
        self.say(f"  ✓ added “{title}”")

    def _edit_beat(self) -> None:
        """Change a beat's title, notes, and what comes before it."""
        beat = self._which_beat("Edit which beat? (number)  ")
        if beat is None:
            return
        story = self.project.story
        title = self.ask(f"Title [{beat.title}]  ") or beat.title
        if beat.notes:
            self.say(f"  Notes now: {beat.notes}")
        notes = self.ask("Notes (blank keeps, `-` clears)  ")
        notes = beat.notes if not notes else "" if notes == "-" else notes

        others = [one for _, one in self._ordered() if one.id != beat.id]
        after = beat.after
        if others:
            for number, one in enumerate(others, start=1):
                mark = "*" if one.id in beat.after else " "
                self.say(f"   {mark}{number:>2}. {one.title}")
            typed = self.ask(
                "Comes after which? (numbers, e.g. `1 3`; `-` for none; blank keeps)  "
            )
            if typed == "-":
                after = ()
            elif typed:
                picked = [
                    others[int(n) - 1].id
                    for n in typed.replace(",", " ").split()
                    if n.isdigit() and 1 <= int(n) <= len(others)
                ]
                after = tuple(dict.fromkeys(picked))
        self.project.tell(
            story.with_beat(
                beat.model_copy(update={"title": title, "notes": notes, "after": after})
            )
        )
        self.say("  ✓ saved")

    def _remove_beat(self) -> None:
        """Remove a beat, once."""
        beat = self._which_beat("Remove which beat? (number)  ")
        if beat is None:
            return
        if self.ask(f"Remove “{beat.title}”? [y/N]  ").lower() not in {"y", "yes"}:
            return
        self.project.tell(self.project.story.without_beat(beat.id))
        self.say("  Removed. Anything that came after it no longer waits on it.")

    def _link_beat(self) -> None:
        """Say which content makes a beat real, picking from what exists."""
        beat = self._which_beat("Link which beat? (number)  ")
        if beat is None:
            return
        if beat.realized_by:
            self.say(f"  Built by: {', '.join(beat.realized_by)}")
            if self.ask("[a]dd another or [c]lear?  ").lower() in {"c", "clear"}:
                self.project.tell(
                    self.project.story.with_beat(
                        beat.model_copy(update={"realized_by": ()})
                    )
                )
                self.say("  ✓ cleared")
                return
        collections = [
            collection
            for collection in ("scenes", "quests", "locations", "entities")
            if collection in FLOWS
            and Query(collection, scope="project").options(self.wizard.catalog)
        ]
        if not collections:
            self.say("  Nothing in the game yet to link to.")
            return
        for number, collection in enumerate(collections, start=1):
            self.say(f"  {number:>2}. {collection}")
        typed = self.ask("What kind of thing?  ")
        if not (typed.isdigit() and 1 <= int(typed) <= len(collections)):
            return
        collection = collections[int(typed) - 1]
        options = Query(collection, scope="project").options(self.wizard.catalog)
        for number, option in enumerate(options, start=1):
            self.say(f"  {number:>2}. {_short(option.label, 30):<32}{option.value}")
        typed = self.ask("Which one?  ")
        if not (typed.isdigit() and 1 <= int(typed) <= len(options)):
            return
        reference = f"{collection}/{options[int(typed) - 1].value}"
        if reference not in beat.realized_by:
            self.project.tell(
                self.project.story.with_beat(
                    beat.model_copy(
                        update={"realized_by": (*beat.realized_by, reference)}
                    )
                )
            )
        self.say(f"  ✓ “{beat.title}” is built by {reference}")

    # ── Stubs ─────────────────────────────────────────────────────────────

    def _which_stub(self, prompt: str) -> Stub | None:
        """Ask which stub, by number as drawn.

        Parameters
        ----------
        prompt : str
            The question.

        Returns
        -------
        Stub or None
            The stub, or None.
        """
        stubs = self.project.story.stubs
        if not stubs:
            self.say("  No stubs yet.")
            return None
        typed = self.ask(prompt)
        if typed.isdigit() and 1 <= int(typed) <= len(stubs):
            return stubs[int(typed) - 1]
        return None

    def _kind(self, current: str | None = None) -> str | None:
        """Ask what kind of thing a stub is.

        Parameters
        ----------
        current : str or None
            The kind it has now, kept on a blank answer.

        Returns
        -------
        str or None
            The kind, or None if the answer was not one.
        """
        shown = f" [{current}]" if current else ""
        typed = self.ask(f"What is it? (character, item, place, quest, flag){shown}  ")
        if not typed:
            return current
        return KIND_WORDS.get(typed.lower())

    def _new_stub(self) -> None:
        """Plan something to make later."""
        kind = self._kind()
        if kind is None:
            self.say("  A character, item, place, quest or flag.")
            return
        name = self.ask("What is it called?  ")
        if not name:
            return
        story = self.project.story
        notes = self.ask("What do you know about it? (blank to skip)  ")
        stub = Stub(
            id=story.fresh_stub_id(name),
            kind=kind,  # type: ignore[arg-type]
            name=name,
            notes=notes,
        )
        self.project.tell(story.with_stub(stub))
        self.say(
            f"  ✓ planned the {kind} “{name}” — it will appear in pickers as "
            "“not made yet”, and become real the first time you choose it."
        )

    def _edit_stub(self) -> None:
        """Change a stub's name, kind, or notes."""
        stub = self._which_stub("Edit which stub? (number)  ")
        if stub is None:
            return
        if stub.becomes:
            self.say(f"  It is already {stub.becomes}; edit that one instead.")
            return
        kind = self._kind(stub.kind)
        if kind is None:
            self.say("  Not a kind of thing — nothing changed.")
            return
        name = self.ask(f"Name [{stub.name}]  ") or stub.name
        notes = self.ask(f"Notes [{_short(stub.notes, 30)}] (`-` clears)  ")
        notes = stub.notes if not notes else "" if notes == "-" else notes
        self.project.tell(
            self.project.story.with_stub(
                stub.model_copy(update={"kind": kind, "name": name, "notes": notes})
            )
        )
        self.say("  ✓ saved")

    def _drop_stub(self) -> None:
        """Forget a stub. A thing it already became is left alone."""
        stub = self._which_stub("Drop which stub? (number)  ")
        if stub is None:
            return
        self.project.tell(self.project.story.without_stub(stub.id))
        self.say(f"  Dropped “{stub.name}”.")

    # ── The Creator's Guide, shapes and sparks ────────────────────────────

    def _guide(self) -> None:
        """Walk the eight questions. Blank skips one; `<` goes back; `q` stops."""
        state, prompt = guide_start(self.project.story)
        self.say("")
        self.say("  THE CREATOR'S GUIDE — blank skips a question, < goes back, q stops")
        while prompt.kind != "done":
            self.say("")
            if prompt.note:
                self.say(f"  ✓ {prompt.note}")
            self.say(f"  {prompt.step} of {prompt.total} — {prompt.title}")
            for line in _wrap(prompt.help, 64):
                self.say(f"    {line}")
            self.say(f"    e.g. {prompt.example}")
            typed = self.ask(f"  {prompt.text}\n  > ").strip()
            if typed.lower() == "q":
                self.say("  Stopped. What you have written is kept.")
                return
            back = typed == "<"
            story, state, prompt = guide_step(
                self.project.story,
                state,
                "" if back else typed,
                move="back" if back else "next",
            )
            self.project.tell(story)
        self.say("")
        for line in _wrap(prompt.text, 64):
            self.say(f"  {line}")

    def _shape(self) -> None:
        """Pick a story shape, see its beats, and add it on confirmation."""
        self.say("")
        for number, shape in enumerate(SHAPES, start=1):
            self.say(f"  {number}. {shape.name} — {shape.blurb}")
        typed = self.ask("  Which shape? (number, blank to cancel)  ").strip()
        if not typed.isdigit() or not 1 <= int(typed) <= len(SHAPES):
            return
        shape = SHAPES[int(typed) - 1]
        for beat in shape_outline(shape)["beats"]:
            self.say(f"    ○ {beat['title']}")
        for number, palette in enumerate(FLAVOURS, start=1):
            self.say(f"  {number}. {palette.label}")
        picked = self.ask("  Names from which? (number, blank for 1)  ").strip()
        index = int(picked) - 1 if picked.isdigit() else 0
        flavour = FLAVOURS[index if 0 <= index < len(FLAVOURS) else 0].id
        if (
            self.ask("  Add these beats and stubs to your story? [y/N]  ").lower()
            != "y"
        ):
            self.say("  Left alone.")
            return
        self.project.tell(apply_shape(self.project.story, shape.id, flavour))
        self.say(f"  Added “{shape.name}”. Rename anything — they are only names.")

    def _spark(self) -> None:
        """Show sparks one at a time: Enter for another, q to stop."""
        flavours = list(SPARK_FLAVOURS)
        picked = self.ask(
            f"  A spark from which flavour? ({', '.join(flavours)}; "
            f"blank for {flavours[0]})  "
        ).strip()
        flavour = picked if picked in flavours else flavours[0]
        seed = 0
        while True:
            line = spark(flavour, seed)
            self.say(f"\n    ✦ {line[0].upper()}{line[1:]}.")
            if self.ask("  Enter for another, q to stop  ").lower() == "q":
                return
            seed += 1

    # ── Planning backwards ────────────────────────────────────────────────

    def _plan_backwards(self) -> None:
        """Work back from the goal, or from a beat, one question at a time."""
        story = self.project.story
        beat_id = None
        if story.beats:
            beat = self._which_beat(
                "Plan before which beat? (number, blank for the goal)  "
            )
            beat_id = beat.id if beat else None
        if not story.goal and beat_id is None:
            self.say("  (No goal written yet — [g] sets one; going on without it.)")
        plan, prompt = plan_start(story, beat_id)
        while prompt.kind != "done":
            if prompt.note:
                self.say(f"  ✓ {prompt.note}")
            answer = self.ask(f"{prompt.text}\n  > ")
            story, plan, prompt = plan_step(self.project.story, plan, answer)
            self.project.tell(story)
        self.say(f"  {prompt.text}")

    def _toggle_done(self) -> None:
        """Mark the story finished, or take the mark off."""
        notes = self.project.notes
        done = "story" in notes.completed
        completed = (
            tuple(one for one in notes.completed if one != "story")
            if done
            else (*notes.completed, "story")
        )
        self.project.remember(notes.model_copy(update={"completed": completed}))
        self.say("  Marked not done." if done else "  Marked done.")
