"""Hunger and thirst (docs/05 § Hunger and thirst).

Two needs that rise with the clock and fall by an act. These pin the rule one
piece at a time: rising, bands, what each band costs, what relieves it, and
how it is shown. The recorded playthrough is `golden_craft/hunger-and-thirst`.
"""

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from mace.content import Library, Severity, load_library, validate_library
from mace.engine import needs
from mace.engine.actions import Use, Wait
from mace.engine.conditions import holds
from mace.engine.state import GameState
from mace.engine.step import StepResult, begin, context_for, step
from mace.model import Condition
from mace.session import Session
from mace.session.saves import load, write

REPO = Path(__file__).resolve().parent.parent
FIXTURE = REPO / "tests" / "golden_craft" / "needs-test"
PACK = "needs-test"

Edit = Callable[[dict[str, Any], dict[str, Any]], None]


def build(tmp_path: Path, edit: Edit | None = None) -> Library:
    """Load the needs-test pack, edited.

    Parameters
    ----------
    tmp_path : Path
        Where to put the copy.
    edit : callable or None
        Called with the `game` mapping and the whole file's mapping to change
        in place.

    Returns
    -------
    Library
        The core library and the edited pack.
    """
    root = tmp_path / PACK
    shutil.copytree(FIXTURE, root)
    if edit is not None:
        game_file = root / "game.yml"
        document = yaml.safe_load(game_file.read_text())
        edit(document["game"], document)
        game_file.write_text(yaml.safe_dump(document))
    return load_library(REPO / "packs" / "mace.core", root)


def begun(library: Library) -> GameState:
    """Open the playthrough."""
    return begin(library, PACK, seed="needs").state


def changes(result: StepResult) -> list[dict[str, Any]]:
    """The `need.changed` payloads of a step, in order."""
    return [e.payload() for e in result.events if e.kind == "need.changed"]


def test_each_need_rises_by_its_rate_per_tick(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    assert state.protagonist.needs == {"hunger": 20.0, "thirst": 30.0}

    result = step(state, Wait(10), library)

    # perDay x minutesPerTick / 1440 a tick: 40 and 70 a day, 30 minutes a tick.
    assert round(result.state.protagonist.needs["hunger"], 4) == round(
        20 + 40 * 30 / 1440 * 10, 4
    )
    assert round(result.state.protagonist.needs["thirst"], 4) == round(
        30 + 70 * 30 / 1440 * 10, 4
    )


def test_a_thirst_block_that_names_only_start_keeps_thirsts_own_rate(
    tmp_path: Path,
) -> None:
    library = build(tmp_path)
    rules = context_for(library, begun(library)).game.rules
    assert rules.thirst.start == 30
    assert rules.thirst.per_day == 70
    assert rules.thirst.harm == 1.0
    assert rules.thirst.say == "thirst"
    assert rules.hunger.per_day == 40


def test_a_need_that_is_off_has_no_key_and_is_never_touched(tmp_path: Path) -> None:
    library = build(
        tmp_path, lambda game, _doc: game["rules"].update(survival=["rest", "hunger"])
    )
    state = begun(library)
    assert set(state.protagonist.needs) == {"hunger"}

    result = step(state, Wait(30), library)
    assert set(result.state.protagonist.needs) == {"hunger"}
    assert all(c["need"] == "hunger" for c in changes(result))


def test_a_game_without_needs_carries_none_and_says_nothing(tmp_path: Path) -> None:
    library = build(
        tmp_path, lambda game, _doc: game["rules"].update(survival=["rest"])
    )
    result = step(begun(library), Wait(48), library)
    assert result.state.protagonist.needs == {}
    assert changes(result) == []
    assert "needs" not in Session.begin(library, PACK, seed="x").view().sheet.record()


def test_need_changed_only_on_a_change_of_band(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    # Hunger starts at 20 (band 0) and gains 0.83 a tick: band 1 at tick 6.
    first = step(state, Wait(5), library)
    assert changes(first) == []
    second = step(first.state, Wait(2), library)
    assert changes(second) == [{"need": "hunger", "band": 1, "from": 0}]
    # Climbing inside a band is not news.
    third = step(second.state, Wait(3), library)
    assert changes(third) == []


def test_modifiers_come_from_band_two_and_go_in_the_action_that_eats(
    tmp_path: Path,
) -> None:
    library = build(tmp_path)
    state = begun(library)
    result = step(state, Wait(40), library)
    held = [
        (m.stat, m.source, m.add, m.label)
        for m in result.state.protagonist.modifiers
        if m.source.startswith("need:")
    ]
    assert ("stamina", "need:hunger", -3.0, "hunger") in held
    # Thirst's modifier is the multiplier the fixture wrote; its add stays 0.
    thirst = [
        m for m in result.state.protagonist.modifiers if m.source == "need:thirst"
    ]
    assert [(m.stat, m.add, m.mult, m.label) for m in thirst] == [
        ("stamina", 0.0, 0.5, "thirst")
    ]

    eaten = step(result.state, Use("roast-crab"), library)
    sources = {m.source for m in eaten.state.protagonist.modifiers}
    assert "need:hunger" not in sources  # lifted by the meal itself, not a tick later
    assert "need:thirst" in sources


def test_band_three_takes_a_share_of_the_vital_max_each_tick(tmp_path: Path) -> None:
    library = build(
        tmp_path,
        lambda game, _doc: game["rules"].update(
            survival=["rest", "hunger"], hunger={"start": 79.5, "perDay": 48}
        ),
    )
    result = step(begun(library), Wait(3), library)

    hurts = [
        e
        for e in result.events
        if e.kind == "stat.changed" and e.payload()["stat"] == "hitpoints"
    ]
    assert hurts and all(e.payload()["reason"] == "hunger" for e in hurts)
    # harm 0.5 x max 30 / 48 ticks a day, a tick at a time.
    assert [e.payload()["delta"] for e in hurts] == [-0.312] * len(hurts)


def test_no_harm_when_the_rule_says_so(tmp_path: Path) -> None:
    library = build(
        tmp_path,
        lambda game, _doc: game["rules"].update(
            survival=["hunger"], hunger={"start": 95, "harm": 0}
        ),
    )
    result = step(begun(library), Wait(10), library)
    assert result.state.protagonist.pools["hitpoints"] == 30


def test_starving_can_kill_through_the_games_own_lose_conditions(
    tmp_path: Path,
) -> None:
    def deadly(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 95, "harm": 48})
        game["loseConditions"] = [{"expr": "player.pools.hitpoints.current <= 0"}]

    library = build(tmp_path, deadly)
    result = step(begun(library), Wait(48), library)
    assert result.state.protagonist.pools["hitpoints"] == 0
    assert any(e.kind == "game.over" for e in result.events)


def test_adjust_need_clamps_at_both_ends(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    state.protagonist.needs["hunger"] = 10.0

    eaten = step(state, Use("roast-crab"), library)
    assert eaten.state.protagonist.needs["hunger"] == 0.0

    state.protagonist.needs["thirst"] = 99.0
    context = context_for(library, state)
    events: list[Any] = []
    needs.adjust(context, events, "thirst", 50)
    assert state.protagonist.needs["thirst"] == 100.0
    assert events == []  # 99 and 100 are the same band: not news


def test_adjust_need_on_a_need_that_is_off_does_nothing(tmp_path: Path) -> None:
    library = build(
        tmp_path, lambda game, _doc: game["rules"].update(survival=["rest", "thirst"])
    )
    state = begun(library)
    before = dict(state.protagonist.needs)

    eaten = step(state, Use("roast-crab"), library)  # relieves hunger: off here

    assert eaten.state.protagonist.needs.keys() == before.keys()
    assert eaten.state.protagonist.needs == before
    assert changes(eaten) == []
    assert "hunger" not in eaten.state.protagonist.needs


def test_library_bread_relieves_hunger_and_is_harmless_without_it() -> None:
    library = load_library(REPO / "packs")
    bread = library.find("fantasy.core:bread", "entities", within="fantasy.core")
    effects = bread.item.use.effects  # type: ignore[attr-defined]
    adjust = [e for e in effects if e.tag == "adjustNeed"]
    assert len(adjust) == 1
    assert adjust[0].payload.need == "hunger"
    assert adjust[0].payload.delta == -25


def test_expressions_read_player_needs_and_zero_when_off(tmp_path: Path) -> None:
    library = build(tmp_path)
    state = begun(library)
    context = context_for(library, state)
    hungry = Condition.model_validate({"expr": "player.needs.hunger >= 50"})
    assert not holds(hungry, context)

    state.protagonist.needs["hunger"] = 60.0
    assert holds(hungry, context_for(library, state))
    assert context_for(library, state).entity_view(state.protagonist)["needs"] == {
        "hunger": 60.0,
        "thirst": 30.0,
    }

    off = build(
        tmp_path / "off",
        lambda game, _doc: game["rules"].update(survival=["rest"]),
    )
    quiet = begun(off)
    assert (
        context_for(off, quiet).entity_view(quiet.protagonist)["needs"]["hunger"] == 0
    )
    assert not holds(hungry, context_for(off, quiet))


def rest_of(result: StepResult) -> dict[str, Any] | None:
    """The `rest.interrupted` payload of a step, if it had one."""
    found = [e for e in result.events if e.kind == "rest.interrupted"]
    return found[0].payload() if found else None


def test_a_rest_is_cut_short_by_hunger_entering_band_three(tmp_path: Path) -> None:
    def hungry(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["rest", "hunger"], hunger={"start": 78})
        game["world"]["startTick"] = 36  # dusk

    library = build(tmp_path, hungry)
    result = step(begun(library), Wait(until="dawn"), library)
    stopped = rest_of(result)
    assert stopped is not None
    # Reported as hunger, though its damage would also have said `hurt`.
    assert stopped["reason"] == "hunger"
    assert stopped["slept"] < 22


def test_a_rest_is_cut_short_by_thirst_the_same_way(tmp_path: Path) -> None:
    def parched(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["rest", "thirst"], thirst={"start": 78})
        game["world"]["startTick"] = 36

    library = build(tmp_path, parched)
    result = step(begun(library), Wait(until="dawn"), library)
    stopped = rest_of(result)
    assert stopped is not None and stopped["reason"] == "thirst"


def test_bands_one_and_two_never_wake_a_sleeper(tmp_path: Path) -> None:
    def fed(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["rest", "hunger"], hunger={"start": 40})
        game["world"]["startTick"] = 36

    library = build(tmp_path, fed)
    result = step(begun(library), Wait(until="dawn"), library)
    assert rest_of(result) is None
    assert any(e.kind == "rest.ended" for e in result.events)
    # It crossed into band 2 on the way, and said so, but nobody was woken.
    assert [c["band"] for c in changes(result)] == [2]


def test_the_sheet_shows_needs_with_what_relieves_them(tmp_path: Path) -> None:
    library = build(tmp_path)
    session = Session.begin(library, PACK, seed="x")
    session.state.protagonist.needs.update(hunger=60.0, thirst=10.0)

    shown = session.view().sheet.record()["needs"]

    assert [(n["need"], n["band"], n["say"]) for n in shown] == [
        ("hunger", 2, "hunger"),
        ("thirst", 0, "thirst"),
    ]
    assert shown[0]["relievedBy"] == ["Roast Crab"]
    assert shown[1]["relievedBy"] == ["Water Skin"]


def test_relievers_are_carried_items_with_a_negative_adjust_need(
    tmp_path: Path,
) -> None:
    library = build(tmp_path)
    session = Session.begin(library, PACK, seed="x")
    needs_now = {n["need"]: n for n in session.view().sheet.record()["needs"]}
    assert needs_now["hunger"]["relievedBy"] == ["Roast Crab"]
    assert needs_now["thirst"]["relievedBy"] == ["Water Skin"]

    session.state.protagonist.inventory.clear()
    emptied = {n["need"]: n for n in session.view().sheet.record()["needs"]}
    assert emptied["hunger"]["relievedBy"] == []
    assert emptied["thirst"]["relievedBy"] == []


def test_an_item_that_worsens_a_need_is_not_a_reliever(tmp_path: Path) -> None:
    def salty(_game: dict[str, Any], document: dict[str, Any]) -> None:
        skin = next(e for e in document["entities"] if e["id"] == "water-skin")
        skin["item"]["use"]["effects"] = [
            {"adjustNeed": {"need": "thirst", "delta": 20}}
        ]

    library = build(tmp_path, salty)
    session = Session.begin(library, PACK, seed="x")
    needs_now = {n["need"]: n for n in session.view().sheet.record()["needs"]}
    assert needs_now["thirst"]["relievedBy"] == []


def test_saving_and_loading_replays_to_the_same_needs(tmp_path: Path) -> None:
    library = build(tmp_path)
    session = Session.begin(library, PACK, seed="saved")
    session.perform(Wait(25))
    session.perform(Use("roast-crab"))
    session.perform(Wait(5))
    expected = dict(session.state.protagonist.needs)
    assert expected["hunger"] != 20.0

    path = write(session, tmp_path / "save.json")
    loaded, _drifted = load(path, library)

    assert loaded.state.protagonist.needs == expected
    assert loaded.view().sheet.record() == session.view().sheet.record()


def warnings_for(library: Library) -> list[str]:
    """The messages of every warning the validator gives the needs-test game."""
    report = validate_library(library)
    return [
        p.message
        for p in report.problems
        if p.severity is Severity.WARNING and p.pack == PACK and "relieves" in p.message
    ]


def test_validate_warns_when_nothing_relieves_a_need_that_is_on(
    tmp_path: Path,
) -> None:
    def barren(game: dict[str, Any], document: dict[str, Any]) -> None:
        for entity in document["entities"]:
            use = (entity.get("item") or {}).get("use")
            if use is not None:
                use["effects"] = [{"say": "Nothing happens."}]

    library = build(tmp_path, barren)
    said = warnings_for(library)
    assert len(said) == 2
    assert any("`hunger`" in m for m in said) and any("`thirst`" in m for m in said)


def test_validate_is_quiet_when_something_relieves_each(tmp_path: Path) -> None:
    assert warnings_for(build(tmp_path)) == []


def test_validate_is_quiet_for_a_need_a_scene_relieves(tmp_path: Path) -> None:
    def scene(game: dict[str, Any], document: dict[str, Any]) -> None:
        game["rules"].update(survival=["rest", "thirst"])
        for entity in document["entities"]:
            use = (entity.get("item") or {}).get("use")
            if use is not None:
                use["effects"] = [{"say": "Nothing happens."}]
        document["scenes"] = [
            {
                "id": "drink-at-the-stream",
                "effects": [{"adjustNeed": {"need": "thirst", "delta": -100}}],
            }
        ]

    assert warnings_for(build(tmp_path, scene)) == []


def test_the_terminal_words_a_change_and_shows_needs_on_the_character_screen(
    tmp_path: Path,
) -> None:
    from mace.cli.character import character_screen, need_line  # noqa: PLC0415

    assert need_line({"need": "hunger", "band": 3, "from": 2}) == "You are starving."
    assert (
        need_line({"need": "thirst", "band": 1, "from": 2})
        == "You are only thirsty now."
    )
    assert need_line({"need": "thirst", "band": 0, "from": 1}) == "Your thirst is gone."

    library = build(tmp_path)
    session = Session.begin(library, PACK, seed="x")
    session.state.protagonist.needs.update(hunger=60.0, thirst=10.0)
    screen = character_screen(session.view().sheet)
    assert "    Hunger: hungry (you have Roast Crab)" in screen
    assert "    Thirst: fine" in screen
    assert "  Nothing is weighing on you." not in screen

    session.state.protagonist.needs.update(hunger=0.0)
    calm = character_screen(session.view().sheet)
    assert "  Nothing is weighing on you." in calm


def test_the_effort_pool_is_capped_from_band_two_and_emptied_from_band_three(
    tmp_path: Path,
) -> None:
    def hungry(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 49.5, "perDay": 48})

    library = build(tmp_path, hungry)
    state = begun(library)
    assert state.protagonist.pools["stamina"] == 10

    band2 = step(state, Wait(1), library)
    assert band2.state.protagonist.pools["stamina"] == 5  # 0.5 x max 10
    capped = [
        e.payload()
        for e in band2.events
        if e.kind == "stat.changed" and e.payload()["stat"] == "stamina"
    ]
    assert [(c["delta"], c["reason"]) for c in capped] == [(-5, "hunger")]

    # Nothing more to say while it stays at the cap.
    again = step(band2.state, Wait(1), library)
    assert not [e for e in again.events if e.kind == "stat.changed"]

    band3 = step(again.state, Wait(30), library)
    assert band3.state.protagonist.pools["stamina"] == 0


def test_eating_that_drops_the_band_lifts_the_cap_but_does_not_refill(
    tmp_path: Path,
) -> None:
    def hungry(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 60})

    library = build(tmp_path, hungry)
    capped = step(begun(library), Wait(1), library)
    assert capped.state.protagonist.pools["stamina"] == 5

    eaten = step(capped.state, Use("roast-crab"), library)  # -35: back to band 1
    # The crab's own +2 stamina lands, and the cap no longer holds it down...
    assert eaten.state.protagonist.pools["stamina"] == 7
    # ...and nothing topped it up to the max by itself.
    later = step(eaten.state, Wait(1), library)
    assert later.state.protagonist.pools["stamina"] == 7


def test_a_game_with_no_effort_pool_ignores_the_cap(tmp_path: Path) -> None:
    def odd(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(
            survival=["hunger"], effortPool="grit", hunger={"start": 60}
        )

    library = build(tmp_path, odd)
    result = step(begun(library), Wait(2), library)
    assert result.state.protagonist.pools["stamina"] == 10


def test_harm_slows_below_the_linger_line_and_still_kills(tmp_path: Path) -> None:
    def starving(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 99, "harm": 12})
        game["loseConditions"] = [{"expr": "player.pools.hitpoints.current <= 0"}]

    library = build(tmp_path, starving)
    state = begun(library)
    # 12 x 30 / 48 = 7.5 a tick at full rate, down to 7.5 (the line), then 1.5.
    steps = []
    last = 30.0
    ended = False
    for _ in range(80):
        result = step(state, Wait(1), library)
        state = result.state
        now = state.protagonist.pools["hitpoints"]
        steps.append(last - now)
        last = now
        if any(e.kind == "game.over" for e in result.events):
            ended = True
            break
    assert ended and last == 0
    assert steps[:3] == [7.5, 7.5, 7.5]
    assert all(abs(d - 1.5) < 1e-9 for d in steps[3:])
    assert len(steps) == 3 + 5


def test_the_cap_and_linger_default_for_both_needs() -> None:
    from mace.model.game import GameRules  # noqa: PLC0415

    rules = GameRules()
    for rule in (rules.hunger, rules.thirst):
        assert rule.effort_cap == (0.5, 0.0)
        assert rule.linger_below == 0.25
        assert rule.linger == 0.2


def stamina_lines(result: StepResult) -> list[tuple[float, str | None]]:
    """The (delta, reason) of each stamina change in a step."""
    return [
        (e.payload()["delta"], e.payload()["reason"])
        for e in result.events
        if e.kind == "stat.changed" and e.payload()["stat"] == "stamina"
    ]


def test_a_rest_refills_effort_only_up_to_the_cap_without_a_second_line(
    tmp_path: Path,
) -> None:
    def hungry(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(
            survival=["rest", "hunger"], hunger={"start": 60, "perDay": 0}
        )
        game["world"]["startTick"] = 36

    library = build(tmp_path, hungry)
    state = begun(library)
    state.protagonist.pools["stamina"] = 1.0
    result = step(state, Wait(until="dawn"), library)

    assert any(e.kind == "rest.ended" for e in result.events)
    # +4 to the cap of 5, and nothing taken back afterwards.
    assert stamina_lines(result) == [(4.0, "rest")]
    assert result.state.protagonist.pools["stamina"] == 5


def test_adjust_stat_on_effort_stops_at_the_cap_but_never_lowers(
    tmp_path: Path,
) -> None:
    def hungry(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 60, "perDay": 0})

    library = build(tmp_path, hungry)
    state = begun(library)
    state.protagonist.pools["stamina"] = 3.0
    context = context_for(library, state)

    from mace.engine.effects import apply_all  # noqa: PLC0415
    from mace.model import Effect  # noqa: PLC0415

    gain = Effect.model_validate({"adjustStat": {"stat": "stamina", "delta": 9}})
    apply_all([gain], context, source="test")
    assert state.protagonist.pools["stamina"] == 5  # cap 0.5 x 10

    # Already above the cap (it will be clamped at the sync): a gain adds nothing,
    # and does not pull it down either.
    state.protagonist.pools["stamina"] = 8.0
    apply_all([gain], context_for(library, state), source="test")
    assert state.protagonist.pools["stamina"] == 8


def test_a_large_harm_does_not_skip_the_slow_phase(tmp_path: Path) -> None:
    def brutal(game: dict[str, Any], _doc: dict[str, Any]) -> None:
        game["rules"].update(survival=["hunger"], hunger={"start": 99, "harm": 48})

    library = build(tmp_path, brutal)
    # 48 x 30 / 48 = 30 a tick, which would kill outright; it stops at the line
    # (a quarter of 30 = 7.5) and the remainder is not applied at full rate.
    result = step(begun(library), Wait(1), library)
    assert result.state.protagonist.pools["hitpoints"] == 7.5
    after = step(result.state, Wait(1), library)
    assert round(after.state.protagonist.pools["hitpoints"], 6) == round(7.5 - 6.0, 6)


def test_validate_counts_relief_a_quest_gives(tmp_path: Path) -> None:
    def quest(game: dict[str, Any], document: dict[str, Any]) -> None:
        game["rules"].update(survival=["rest", "thirst"])
        for entity in document["entities"]:
            use = (entity.get("item") or {}).get("use")
            if use is not None:
                use["effects"] = [{"say": "Nothing happens."}]
        document["quests"] = [
            {
                "id": "the-spring",
                "name": "The Spring",
                "stages": [
                    {
                        "id": "find",
                        "journal": "Find water.",
                        "complete": [{"expr": "true"}],
                    }
                ],
                "onComplete": [{"adjustNeed": {"need": "thirst", "delta": -100}}],
            }
        ]

    library = build(tmp_path, quest)
    assert warnings_for(library) == []


def test_the_effect_reads_back_in_words_for_odd_deltas() -> None:
    from mace.model import Effect  # noqa: PLC0415
    from mace.wizard.language import Names, say_effect  # noqa: PLC0415

    def said(delta: Any) -> str:
        effect = Effect.model_validate(
            {"adjustNeed": {"need": "hunger", "delta": delta}}
        )
        return say_effect(effect, Names())

    assert said(-10) == "hunger eases"
    assert said(5) == "hunger worsens"
    assert said(0) == "the player's hunger does not change"
    assert said("a lot") == "the player's hunger changes"


def _with_skips(game: dict[str, Any], doc: dict[str, Any]) -> None:
    """Two scrolls: one skips 20 ticks held, the other 20 plain."""
    castaway = next(e for e in doc["entities"] if e["id"] == "castaway")
    castaway["inventory"] += [
        {"item": name} for name in ("montage", "plain-skip", "until-held", "mixed")
    ]
    skips: dict[str, list[dict[str, Any]]] = {
        "montage": [{"ticks": 20, "holdNeeds": True}],
        "plain-skip": [{"ticks": 20}],
        "until-held": [{"until": {"dayPart": ["night"]}, "holdNeeds": True}],
        # ten plain ticks, then ten held ones
        "mixed": [{"ticks": 10}, {"ticks": 10, "holdNeeds": True}],
    }
    for name, advances in skips.items():
        doc["entities"].append(
            {
                "id": name,
                "kind": "item",
                "name": name,
                "description": "a skip of time",
                "item": {
                    "baseValue": 0,
                    "use": {
                        "consumed": False,
                        "effects": [{"advanceTime": one} for one in advances],
                    },
                },
            }
        )


START_TICK = 14


def _skip(tmp_path: Path, item: str, start: float = 20.0) -> GameState:
    library = build(tmp_path / item, _with_skips)
    state = begun(library)
    state.protagonist.needs.update(hunger=start, thirst=start)
    return step(state, Use(item), library).state


def test_a_held_skip_passes_the_time_but_not_the_needs(tmp_path: Path) -> None:
    state = _skip(tmp_path, "montage")
    assert state.tick == START_TICK + 20
    assert state.protagonist.needs == {"hunger": 20.0, "thirst": 20.0}


def test_a_plain_skip_still_raises_them(tmp_path: Path) -> None:
    state = _skip(tmp_path, "plain-skip")
    assert state.tick == START_TICK + 20
    assert state.protagonist.needs["hunger"] > 20.0
    assert state.protagonist.needs["thirst"] > 20.0


def test_a_held_skip_does_no_harm_even_in_band_three(tmp_path: Path) -> None:
    held = _skip(tmp_path, "montage", start=95.0)
    plain = _skip(tmp_path, "plain-skip", start=95.0)
    assert held.protagonist.pools["hitpoints"] == 30
    assert plain.protagonist.pools["hitpoints"] < 30


def test_a_held_skip_leaves_no_trace_on_the_next_wait(tmp_path: Path) -> None:
    library = build(tmp_path, _with_skips)
    state = begun(library)
    state = step(state, Use("montage"), library).state
    assert state.protagonist.needs["hunger"] == 20.0
    state = step(state, Wait(10), library).state
    assert round(state.protagonist.needs["hunger"], 4) == round(
        20 + 40 * 30 / 1440 * 10, 4
    )


def test_an_until_skip_can_be_held(tmp_path: Path) -> None:
    state = _skip(tmp_path, "until-held", start=60.0)
    assert state.tick > START_TICK + 1
    assert state.protagonist.needs == {"hunger": 60.0, "thirst": 60.0}
    assert state.protagonist.pools["hitpoints"] == 30


def test_a_plain_then_held_block_holds_exactly_the_held_ticks(
    tmp_path: Path,
) -> None:
    state = _skip(tmp_path, "mixed")
    assert state.tick == START_TICK + 20
    # Only the first ten ticks (the plain ones) raised hunger.
    assert round(state.protagonist.needs["hunger"], 4) == round(
        20 + 40 * 30 / 1440 * 10, 4
    )
