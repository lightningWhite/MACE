"""The Review and Import screens of `mace author`: what changed, and what to keep.

A thin renderer, like `story_screen`. What a change *is* — one object, added,
changed or removed since the author last looked — and what accepting, rejecting
and importing do all live in `mace.wizard.review`, as plain Python the web
client will wrap. This module prints it and reads answers.
See docs/decisions/0012-claude-as-collaborator.md.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from mace.cli.author import Leave, _short
from mace.content import ContentError
from mace.wizard import review
from mace.wizard.flows import FLOWS, GAME
from mace.wizard.review import Change

if TYPE_CHECKING:  # pragma: no cover — types only
    from mace.cli.author import Wizard

__all__ = ["ImportScreen", "ReviewScreen"]

#: The mark in front of each kind of change.
MARKS = {"added": "+", "changed": "~", "removed": "-"}

#: How each kind reads in the right-hand column, before the noun.
WORDS = {"added": "new", "changed": "changed", "removed": "removed"}

#: Where a bundle ends when it is pasted rather than read from a file.
END = "."


def flat(value: Any, width: int = 70) -> str:
    """A value on one line, as compact YAML.

    Parameters
    ----------
    value : object
        Anything authored.
    width : int
        The most to show.

    Returns
    -------
    str
        The value, trimmed with an ellipsis if it is long.
    """
    if value is None:
        return "(not set)"
    text = yaml.safe_dump(value, default_flow_style=True, width=10**6).strip()
    if text.endswith("\n..."):
        text = text[:-4].strip()
    return _short(text.removesuffix("...").strip(), width)


class ReviewScreen:
    """One visit to the Review screen.

    Parameters
    ----------
    wizard : Wizard
        The session, for its project and its way of talking.
    """

    def __init__(self, wizard: Wizard) -> None:
        self.wizard = wizard
        self.project = wizard.project
        self.say = wizard.say

    def run(self) -> None:
        """Show the list and act on what the author picks.

        Raises
        ------
        Leave
            When the author goes back, or there is nothing left to review.
        Stop
            When the author closes the wizard.
        """
        while True:
            changes = review.pending(self.project)
            if not changes:
                self.say("\n  Nothing to review. Everything is as you last left it.")
                raise Leave
            self._list(changes)
            typed = self.wizard.ask()
            if typed.lower() in {"b", "back", ""}:
                raise Leave
            if typed.lower() in {"q", "quit"}:
                from mace.cli.author import Stop

                raise Stop
            if typed == "A" or typed.lower() == "all":
                done = review.accept_all(self.project)
                self.say(f"  Accepted all {len(done)}.")
                continue
            if typed.isdigit() and 1 <= int(typed) <= len(changes):
                self._one(changes[int(typed) - 1])
                continue
            self.say("  A number, [A] to accept all, or [b] to go back.")

    def _list(self, changes: list[Change]) -> None:
        """Draw the changes, grouped by the beat they serve.

        Parameters
        ----------
        changes : list of Change
            What is waiting, in the order `review.pending` gave.
        """
        titles = {one.id: one.title for one in self.project.story.beats}
        count = len(changes)
        self.say("")
        self.say("─" * 72)
        plural = "" if count == 1 else "s"
        self.say(f"  REVIEW — {count} change{plural} since you last looked")
        self.say("─" * 72)
        group: str | None = "\0"
        for number, one in enumerate(changes, start=1):
            beat = one.beats[0] if one.beats else None
            if beat != group:
                group = beat
                self.say("")
                self.say(
                    f"  Beat: {titles.get(beat, beat)}"
                    if beat
                    else "  Not tied to a beat"
                )
            reason = f'"{_short(one.why, 40)}"' if one.why else "(no reason given)"
            self.say(
                f"  {number:>3}. {MARKS[one.kind]} {_short(one.name, 24):<25}"
                f"{WORDS[one.kind] + ' ' + one.noun:<22}{reason}"
            )
        self.say("")
        self.say("      [number] look at one   [A] accept all   [b] back")

    def _one(self, change: Change) -> None:
        """Show one change, and act on what the author picks.

        Parameters
        ----------
        change : Change
            The change.

        Raises
        ------
        Stop
            When the author closes the wizard.
        """
        self._detail(change)
        while True:
            typed = self.wizard.ask("[a]ccept  [r]eject  [e]dit  [b]ack  ").lower()
            if typed in {"b", "back", ""}:
                return
            if typed in {"a", "accept"}:
                review.accept(self.project, [change.ref])
                self.say(f"  Accepted {change.name}.")
                return
            if typed in {"r", "reject"}:
                note = self.wizard.ask(
                    "Why? (optional — it goes into the next brief for Claude)  "
                )
                review.reject(self.project, [change.ref], note or None)
                self._save()
                self.say(f"  Rejected {change.name}: {_undone(change)}.")
                return
            if typed in {"e", "edit"}:
                self._edit(change)
                return
            self.say("  One of a / r / e / b.")

    def _detail(self, change: Change) -> None:
        """Print what one change is, before and after.

        Parameters
        ----------
        change : Change
            The change.
        """
        self.say("")
        self.say(
            f"  {MARKS[change.kind]} {change.name} — {WORDS[change.kind]} {change.noun}"
            f"  ({change.ref} in {change.home})"
        )
        self.say(f'    why: "{change.why}"' if change.why else "    why: (none given)")
        if change.kind == "added":
            self._reads(change)
            self._fields(change.after or {})
        elif change.kind == "removed":
            self.say("    it used to be:")
            self._fields(change.before or {})
        else:
            before, after = change.before or {}, change.after or {}
            for key in [*before, *(k for k in after if k not in before)]:
                if before.get(key) != after.get(key):
                    self.say(f"    {key}:")
                    self.say(f"      was: {flat(before.get(key))}")
                    self.say(f"      now: {flat(after.get(key))}")
            self._reads(change)

    def _reads(self, change: Change) -> None:
        """Say how the object now reads, in the wizard's own English.

        Parameters
        ----------
        change : Change
            The change.
        """
        from mace.wizard.studio import Studio, Unknown

        if change.collection not in FLOWS:
            return
        try:
            shown = Studio(self.project).preview(change.collection, change.local_id)
        except (Unknown, ContentError, KeyError):  # pragma: no cover — defensive
            return
        if not shown["built"]:
            self.say("    (it does not build yet — validate to see why)")
            return
        for line in shown["lines"][:2]:
            self.say(f"    reads: {_short(str(line['text']), 62)}")
        for fact in shown["facts"][:4]:
            self.say(f"    {fact['label']}: {_short(str(fact['value']), 52)}")

    def _fields(self, value: Any) -> None:
        """Print an object's fields, compactly.

        Parameters
        ----------
        value : mapping
            The object as authored.
        """
        for key, one in value.items():
            if key != "id":
                self.say(f"      {key}: {flat(one)}")

    def _edit(self, change: Change) -> None:
        """Open the object in its ordinary editor, then save, which approves it.

        Parameters
        ----------
        change : Change
            The change.

        Raises
        ------
        Stop
            When the author closes the wizard.
        """
        if change.ref == review.PACK_REF:
            self.say("  That is pack.yml — edit it by hand, then accept it here.")
            return
        if change.kind == "removed":
            self.say("  It is gone. Reject to bring it back, or accept the removal.")
            return
        if change.collection == "game":
            flow, local_id = GAME, None
        elif change.collection in FLOWS:
            flow, local_id = FLOWS[change.collection], change.local_id
        else:
            self.say("  That one is hand-written for now — edit the file, then accept.")
            return
        self.wizard._edit(flow, local_id)  # type: ignore[arg-type]
        edited = change.ref in self.project.authored
        self._save()
        if edited:
            self.say("  Saved; your own edit counts as reviewed.")
        else:
            self.say("  You changed nothing, so it is still waiting for review.")

    def _save(self) -> None:
        """Write the project, so what is on screen is what is on disk."""
        try:
            self.project.save()
        except (ContentError, OSError) as error:
            self.say(f"  ! could not save: {error}")


def _undone(change: Change) -> str:
    """What rejecting did, in a phrase.

    Parameters
    ----------
    change : Change
        The change that was rejected.

    Returns
    -------
    str
        `deleted`, `brought back` or `put back as it was`.
    """
    return {
        "added": "deleted",
        "removed": "brought back",
        "changed": "put back as it was",
    }[change.kind]


class ImportScreen:
    """Paste a chat's bundle, or point at a file holding one.

    Parameters
    ----------
    wizard : Wizard
        The session.
    """

    def __init__(self, wizard: Wizard) -> None:
        self.wizard = wizard
        self.say = wizard.say

    def run(self) -> None:
        """Read a bundle and import it.

        Raises
        ------
        Stop
            When there is nobody there to answer.
        """
        first = self.wizard.ask(
            "Path to a bundle file, or paste it here and finish with a line "
            f"holding only `{END}`\n"
        )
        if not first:
            self.say("  Nothing imported.")
            return
        text = self._file(first)
        if text is None:
            text = self._pasted(first)
        try:
            result = review.import_bundle(self.wizard.project, text)
        except ContentError as error:
            self.say(f"  ! {error}")
            self.say("  Nothing was written.")
            return
        self.wizard._catalog = None
        self.say("")
        self.say(f"  Imported: {result.title}")
        if result.summary:
            self.say(f"    {result.summary}")
        self.say(
            f"    {len(result.added)} new, {len(result.replaced)} replaced"
            + (f"; story: {', '.join(result.story)}" if result.story else "")
        )
        if result.problems:
            self.say("  The new content has problems (imported anyway):")
            self.wizard.problem_lines(result.problems)
        waiting = len(review.pending(self.wizard.project))
        self.say(
            f"  {waiting} change{'' if waiting == 1 else 's'} to review — press [r]."
        )

    def _file(self, typed: str) -> str | None:
        """Read the text of a file the author named, if they named one.

        Parameters
        ----------
        typed : str
            What the author typed.

        Returns
        -------
        str or None
            The file's text, or None when it was not a file.
        """
        try:
            path = Path(typed).expanduser()
            return path.read_text() if path.is_file() else None
        except (OSError, ValueError):
            return None

    def _pasted(self, first: str) -> str:
        """Read the rest of a pasted bundle.

        Parameters
        ----------
        first : str
            The line already read.

        Returns
        -------
        str
            Every line up to a lone `.`, or the end of the input.
        """
        lines = [first]
        while first != END:
            try:
                line = input("")
            except EOFError:
                break
            if line.strip() == END:
                break
            lines.append(line)
        return "\n".join(lines if lines[0] != END else [])
