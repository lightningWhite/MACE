"""The Workbench screen: try things, and make what you know how to make.

Everything on this screen is drawn from the view-model's `workbench`
projection and answered with `Craft` and `Make` actions. Nothing here matches
a recipe, picks a part, or decides whether a verb can be done: the engine does
that, and says so in its events.

Things the engine marks as junk (nothing could use them) carry a "(no use)"
suffix. `goesWith`, which lets the web client highlight what shares a recipe
with the selection, is not used here: the terminal takes the whole selection
in one line, so there is no half-made selection to highlight against.

One numbered list holds everything that can be put on the bench: the pack
first, then whatever is around the player (docs/15-crafting.md § The CLI
Workbench). The player types the numbers they want, `2 5 7`, and then picks a
verb from a second numbered list.
"""

from __future__ import annotations

from typing import Any

from mace.engine.actions import Craft, Make, Think
from mace.session import Session

__all__ = ["workbench"]

#: Events a Workbench attempt does not repeat: the main menu and the standing
#: line are for the main screen, and would bury the one line the player asked
#: about under a page of options after every try.
QUIET = frozenset({"choices", "world.status"})

#: Events that mean the world took over while the player worked.
INTERRUPTIONS = frozenset({"scene.entered", "encounter", "game.over"})


class _Interrupted(Exception):
    """Time spent working brought something the main screen must handle."""


def workbench(renderer: Any, session: Session) -> bool:
    """Run the Workbench until the player goes back.

    Performs the player's attempts itself, through the session, so the log
    records them like any other action.

    Parameters
    ----------
    renderer : Renderer
        For printing, and for showing what each attempt did.
    session : Session
        The playthrough.

    Returns
    -------
    bool
        True when anything was done at the bench, so the caller must redraw
        its own menu: the time spent may have started an encounter, a fight,
        or ended the game, and even a quiet attempt changes what the menu
        offers (a new thing to wield, a used-up thing no longer to use). False
        when the player only looked and went back.
    """
    done = len(session.log)
    try:
        _run(renderer, session)
    except _Interrupted:
        return True
    return len(session.log) != done


def _run(renderer: Any, session: Session) -> None:
    """The Workbench loop, leaving by return or by `_Interrupted`.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    session : Session
        The playthrough.
    """
    while True:
        bench = _bench(session)
        if bench is None:
            renderer.line("  There is nothing to make things with here.")
            return

        things = [*bench["pack"], *bench["around"]]
        _draw(renderer, bench, things)
        while True:
            try:
                typed = input("\n(bench) > ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                return
            if typed in {"", "b", "back", "q", "quit"}:
                return
            if typed in {"k", "know", "know-how"}:
                _know_how(renderer, session)
                break
            if typed in {"t", "think"}:
                _perform(renderer, session, Think())
                break
            if typed in {"?", "help"}:
                _help(renderer)
                continue
            picked = _numbers(typed, len(things))
            if picked is None:
                renderer.line(f"  Type some numbers from 1 to {len(things)}.")
                continue
            if _try(renderer, session, bench, [things[n - 1] for n in picked]):
                break


def _bench(session: Session) -> dict[str, Any] | None:
    """The Workbench projection, as the wire carries it.

    Parameters
    ----------
    session : Session
        The playthrough.

    Returns
    -------
    dict or None
        The record, or None when the game has crafting off.
    """
    bench = session.view().workbench
    return None if bench is None else bench.record()


def _draw(renderer: Any, bench: dict[str, Any], things: list[dict[str, Any]]) -> None:
    """Print the numbered list of things on the bench.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    bench : dict
        The `workbench` projection's record.
    things : list of dict
        The pack's things and then those around the player, in list order.
    """
    renderer.line("")
    renderer.line("  The Workbench")
    if not things:
        renderer.line("  You have nothing to work with.")
    pack = len(bench["pack"])
    for number, thing in enumerate(things, start=1):
        if number == 1 and pack:
            renderer.line("  In your pack:")
        if number == pack + 1:
            renderer.line("  Around you:")
        count = f" ×{thing['qty']}" if thing["qty"] > 1 else ""
        worn = " (worn)" if thing["equipped"] else ""
        junk = "  (no use)" if thing["junk"] else ""
        renderer.line(f"    {number}. {thing['name']}{count}{worn}{junk}")
    renderer.line("")
    renderer.line(
        "  Type the numbers of what to work with (`2 5 7`), `t` to think, `k` "
        "for what you know how to make, `b` to go back."
    )


def _help(renderer: Any) -> None:
    """Say how the bench works.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    """
    renderer.line(
        "  Pick some of what you have, then say what to do with it. Everything "
        "you pick has to matter: nothing extra, nothing missing. A failed try "
        "costs a little time, and so does thinking, but a guess you have "
        "already made is not charged twice."
    )


def _numbers(typed: str, limit: int) -> list[int] | None:
    """Read a line of numbers, each once.

    Parameters
    ----------
    typed : str
        What the player typed.
    limit : int
        The highest number that is on the list.

    Returns
    -------
    list of int or None
        The numbers, in order and without repeats; None when the line is not
        numbers from the list.
    """
    parts = typed.replace(",", " ").split()
    if not parts or not all(part.isdigit() for part in parts):
        return None
    found = list(dict.fromkeys(int(part) for part in parts))
    if any(not 1 <= number <= limit for number in found):
        return None
    return found


def _try(
    renderer: Any, session: Session, bench: dict[str, Any], chosen: list[dict[str, Any]]
) -> bool:
    """Ask for a verb and try the selection with it.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    session : Session
        The playthrough.
    bench : dict
        The `workbench` projection's record.
    chosen : list of dict
        The things selected.

    Returns
    -------
    bool
        Whether an attempt was made, so the bench should be drawn afresh.
    """
    verbs = bench["verbs"]
    names = ", ".join(one["name"] for one in chosen)
    renderer.line("")
    renderer.line(f"  Do what with {names}?")
    for number, verb in enumerate(verbs, start=1):
        prompt = f" — {verb['prompt']}" if verb["prompt"] else ""
        if verb["enabled"]:
            renderer.line(f"    {number}. {verb['name']}{prompt}")
        else:
            renderer.line(f"    {number}. {verb['name']}  ({verb['reason']})")
    while True:
        try:
            typed = input("\n(verb) > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        if typed in {"", "b", "back"}:
            return False
        if typed.isdigit() and 1 <= int(typed) <= len(verbs):
            break
        renderer.line(f"  Pick a number between 1 and {len(verbs)}, or `b`.")

    verb = verbs[int(typed) - 1]
    _perform(renderer, session, Craft(tuple(t["item"] for t in chosen), verb["verb"]))
    return True


def _perform(renderer: Any, session: Session, action: Craft | Make | Think) -> None:
    """Take an action and show what it did, without the main menu.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    session : Session
        The playthrough.
    action : Craft, Make or Think
        What to do.

    Raises
    ------
    _Interrupted
        If the attempt left something pending, started a fight, or ended the
        game.
    """
    session.perform(action)
    if _interrupted(session):
        # An encounter, a fight or the end: the main screen's, so show all of
        # it, the menu included, and leave.
        renderer.show(session.events)
        raise _Interrupted
    renderer.show(event for event in session.events if event.kind not in QUIET)


def _interrupted(session: Session) -> bool:
    """Whether what just happened belongs to the main screen.

    The ordinary menu (what can be wielded, say) is pending after every
    action, so the test is what happened rather than what is on offer: a
    scene entered, a fight under way, or the game over.

    Parameters
    ----------
    session : Session
        The playthrough, after an action.

    Returns
    -------
    bool
        True if the bench must be left.
    """
    if session.state.combat is not None or not session.playing:
        return True
    return any(event.kind in INTERRUPTIONS for event in session.events)


def _know_how(renderer: Any, session: Session) -> None:
    """List what the player knows how to make, and make it on request.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    session : Session
        The playthrough.
    """
    while True:
        bench = _bench(session)
        cards = [] if bench is None else bench["knowHow"]
        renderer.line("")
        renderer.line("  What you know how to make")
        if not cards:
            renderer.line("  Nothing yet. Try putting things together.")
            return
        for number, card in enumerate(cards, start=1):
            _card(renderer, number, card)
        renderer.line("")
        renderer.line(
            "  Type a number to make it, a number and a part (`1 2`) to swap "
            "what it uses, or `b` to go back."
        )
        try:
            typed = input("\n(know-how) > ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return
        if typed in {"", "b", "back"}:
            return
        parts = typed.split()
        if not all(part.isdigit() for part in parts) or len(parts) not in {1, 2}:
            renderer.line("  Type a number, or a number and a part number.")
            continue
        number = int(parts[0])
        if not 1 <= number <= len(cards):
            renderer.line(f"  Pick a number between 1 and {len(cards)}.")
            continue
        card = cards[number - 1]
        using: tuple[tuple[int, str], ...] = ()
        if len(parts) == 2:
            swap = _swap(renderer, card, int(parts[1]))
            if swap is None:
                continue
            using = (swap,)
        _perform(renderer, session, Make(card["recipe"], using))


def _card(renderer: Any, number: int, card: dict[str, Any]) -> None:
    """Print one know-how card.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    number : int
        Its place on the list.
    card : dict
        A card record from the projection.
    """
    note = "" if card["made"] else "  (not yet made)"
    renderer.line(f"    {number}. {card['name']}{note}")
    parts = []
    for part in card["parts"]:
        called = part["usingName"] or part["label"]
        count = f" ×{part['qty']}" if part["qty"] > 1 else ""
        mark = " ⇄" if part["alternatives"] else ""
        parts.append(f"{part['index']}) {called}{count}{mark}")
    renderer.line(f"       {' · '.join(parts)}")
    if card["ready"]:
        renderer.line(f"       ✓ all here — takes {_minutes(card['minutes'])}")
    elif card["reason"]:
        renderer.line(f"       ✗ {card['reason']}")
    else:
        renderer.line(f"       ✗ missing: {', '.join(card['missing'])}")


def _minutes(minutes: int) -> str:
    """Say how long something takes.

    Parameters
    ----------
    minutes : int
        Minutes of work.

    Returns
    -------
    str
        "45 minutes", "an hour", "2 hours".
    """
    from mace.cli.play import _duration  # noqa: PLC0415 — play imports this module

    return _duration(minutes)


def _swap(renderer: Any, card: dict[str, Any], position: int) -> tuple[int, str] | None:
    """Ask which alternative to use for a part.

    Parameters
    ----------
    renderer : Renderer
        For printing.
    card : dict
        The card.
    position : int
        The part's number on the card.

    Returns
    -------
    tuple of (int, str) or None
        The part and the item chosen for it; None when there is nothing to
        swap or the player changed their mind.
    """
    part = next((one for one in card["parts"] if one["index"] == position), None)
    if part is None:
        renderer.line(f"  {card['name']} has no part {position}.")
        return None
    options = [
        {"item": part["using"], "name": part["usingName"], "qty": None},
        *part["alternatives"],
    ][(0 if part["using"] else 1) :]
    if len(options) < 2:
        renderer.line(f"  Nothing else will do for {part['label']}.")
        return None
    renderer.line("")
    renderer.line(f"  Use what for {part['label']}?")
    for number, option in enumerate(options, start=1):
        renderer.line(f"    {number}. {option['name']}")
    try:
        typed = input("\n(part) > ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not typed.isdigit() or not 1 <= int(typed) <= len(options):
        return None
    return position, str(options[int(typed) - 1]["item"])
