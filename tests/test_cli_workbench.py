"""The Workbench screen in the terminal: numbers in, events out, no rules of its own."""

import shutil
from pathlib import Path

import pytest

from mace.cli import main

REPO_ROOT = Path(__file__).resolve().parent.parent
PACK = str(REPO_ROOT / "tests" / "golden_craft" / "spear-test")
CORE = str(REPO_ROOT / "packs" / "mace.core")


def scripted(monkeypatch: pytest.MonkeyPatch, answers: list[str]) -> None:
    """Feed `input()` a script, and fail loudly if the screen asks for more."""
    remaining = list(answers)

    def typed(prompt: str = "") -> str:
        print(prompt, end="")
        if not remaining:
            raise AssertionError(f"the screen asked for more input at {prompt!r}")
        return remaining.pop(0)

    monkeypatch.setattr("builtins.input", typed)


def play(capsys: pytest.CaptureFixture[str], *extra: str) -> str:
    assert main(["play", CORE, PACK, "--pack", "spear-test", *extra]) == 0
    return capsys.readouterr().out


def test_play_says_where_the_workbench_is(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["q"])
    assert "`w` for the Workbench" in play(capsys)


def test_the_workbench_lists_the_pack_as_one_numbered_list(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["w", "b", "q"])
    out = play(capsys)
    assert "In your pack:" in out
    assert "1. Flint Shard ×3" in out
    assert "2. Obsidian Blade ×2" in out
    assert "5. Vine ×3" in out
    assert "Around you:" not in out


def test_a_player_can_discover_a_spear_and_remake_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    # Pack order is by id: 1 flint, 2 obsidian, 3 pebble, 4 stick, 5 vine.
    scripted(
        monkeypatch,
        [
            "w",
            "",  # use nothing
            "3 4",  # on a pebble and a stick: nothing
            "1",  # use the flint
            "4 5",  # on the stick and the vine: a spear
            "k",  # what is known now
            "1",  # make it again
            "b",
            "b",
            "q",
        ],
    )
    save = tmp_path / "save.json"
    out = play(capsys, "--save", str(save))

    assert "(use) >" in out and "(on) >" in out
    assert "(verb)" not in out
    assert "Nothing comes of it." in out
    assert "You split the end of the stick" in out
    assert "You know how to make Crude Spear now." in out
    assert "What you know how to make" in out
    assert "using: 1) Flint Shard" in out and "on: 2) Stick" in out
    assert "✓ all here — takes 45 minutes" in out
    # The second make is the known recipe, with its parts gathered for it.
    assert out.count("You split the end of the stick") == 2
    assert "-1 stick" in out and "+1 crude-spear" in out
    assert '"kind": "craft"' in save.read_text()
    assert '"kind": "make"' in save.read_text()


def test_the_screen_shows_what_the_engine_refused_and_why(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The kindling bundle takes two sticks. One bundle later one is left. The
    # pack is then: 1 spear, 2 flint, 3 obsidian, 4 pebble, 5 stick, 6 vine.
    scripted(monkeypatch, ["w", "", "4 5", "", "5 6", "b", "q"])
    out = play(capsys)
    assert "You'll need more Stick than that (2)." in out


def test_the_screen_complains_about_what_is_not_on_the_list(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["w", "9", "stick", "b", "q"])
    out = play(capsys)
    assert out.count("Type some numbers from 1 to 5") == 2


def test_a_swap_picks_what_make_will_use(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(
        monkeypatch,
        [
            "w",
            "1",
            "4 5",  # discovered with the flint
            "k",
            "1 1",  # swap part 1: flint or obsidian
            "2",  # the obsidian blade
            "b",
            "b",
            "q",
        ],
    )
    out = play(capsys)
    assert "Use what for a sharp stone?" in out
    assert "-1 obsidian-blade" in out
    assert "-1 flint-shard" not in out.split("(part)")[-1]


def test_a_game_without_crafting_has_no_workbench(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["w", "q"])
    assert main(["play", str(REPO_ROOT / "packs"), "--pack", "peasants-quest"]) == 0
    out = capsys.readouterr().out
    assert "nothing to make things with" in out


def test_work_that_brings_an_encounter_hands_back_to_the_main_menu(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Time at the bench is time in the world: a visitor stops the work."""
    pack = tmp_path / "spear-test"
    shutil.copytree(PACK, pack)
    world = pack / "world.yml"
    world.write_text(
        world.read_text().replace(
            '    name: "The Beach"\n',
            '    name: "The Beach"\n    encounters: visitor\n',
        )
        + """
encounterTables:
  - id: visitor
    name: "Visitor"
    chance: 1.0
    entries:
      - {id: gull, weight: 1, scene: gull-lands}

scenes:
  - id: gull-lands
    say: "A gull lands beside you and eyes the vine."
    choices:
      - {prompt: "Shoo it", effects: [{say: "It hops off."}]}
      - {prompt: "Let it be", effects: [{say: "It stays."}]}
"""
    )
    # Work, get the gull, then answer it from the main menu with its second
    # line: the number must pick what the redrawn menu shows.
    scripted(monkeypatch, ["w", "1", "4 5", "2", "q"])
    assert main(["play", CORE, str(pack), "--pack", "spear-test"]) == 0
    out = capsys.readouterr().out
    assert "A gull lands beside you" in out
    assert "1. Shoo it" in out
    assert "It stays." in out
    # Back on the main screen after the interruption, not on the bench prompt.
    assert out.rindex("(on) >") < out.index("1. Shoo it")


def test_a_fixture_here_that_a_recipe_names_is_listed_after_the_pack(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    pack = tmp_path / "fire-test"
    shutil.copytree(REPO_ROOT / "tests" / "golden_craft" / "fire-test", pack)
    world = pack / "world.yml"
    world.write_text(
        world.read_text().replace(
            '    region: coast\n    description: "A dry hollow',
            '    region: coast\n    entities: [embers]\n    description: "A dry hollow',
        )
    )
    # The pack is 1 flint, 2 fish, 3 stick, 4 tinder; the embers around are 5.
    scripted(monkeypatch, ["w", "5", "3", "b", "q"])
    assert main(["play", CORE, str(pack), "--pack", "fire-test"]) == 0
    out = capsys.readouterr().out
    assert "In your pack:" in out and "Around you:" in out
    assert out.index("In your pack:") < out.index("Around you:")
    assert "5. Embers" in out
    assert "*" in out


TRYING = str(REPO_ROOT / "tests" / "golden_craft" / "trying-test")


def trying(capsys: pytest.CaptureFixture[str], *extra: str) -> str:
    assert main(["play", CORE, TRYING, "--pack", "trying-test", *extra]) == 0
    return capsys.readouterr().out


def test_thinking_at_the_bench_counts_at_strict_and_says_more_when_asked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(
        monkeypatch,
        ["w", "t", "b", "crafting guided", "w", "t", "t", "t", "b", "q"],
    )
    out = trying(capsys)
    # Strict help, the first think: how many, and nothing else.
    assert "There are four things here you haven't thought of yet." in out
    # The strict think already counted as the first step, so all three guided
    # thoughts name the part.
    assert out.count("keeps catching your eye") == 3
    assert "Crafting help set to guided." in out
    assert "You could bind something with it." in out


def test_a_guess_already_made_is_refused_without_a_second_charge(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Pack order is by id: 1 flint, 2 pebble, 3 fish, 4 reeds, 5 stick, 6 vine.
    scripted(monkeypatch, ["w", "", "2 5", "", "2 5", "b", "q"])
    out = trying(capsys)
    assert out.count("Nothing comes of it.") == 1
    assert "You've tried that already." in out


def test_a_near_miss_and_a_fallback_read_from_events(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["w", "", "1 6", "1", "1", "b", "q"])
    out = trying(capsys)
    assert "It wants something to be tied to." in out
    assert "One of them cracks." in out


def test_open_help_marks_what_has_not_been_made(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["crafting", "crafting open", "w", "k", "b", "b", "q"])
    out = trying(capsys)
    assert "Crafting help is strict" in out
    assert "(not yet made)" in out


def test_a_bad_help_level_is_complained_about(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    scripted(monkeypatch, ["crafting lavish", "q"])
    assert "not a crafting help level" in trying(capsys)


FEEDBACK = str(REPO_ROOT / "tests" / "golden_craft" / "feedback-test")


def test_what_goes_with_the_pick_is_marked_and_a_wrong_guess_is_answered(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Pack order by id: 1 cobble, 2 dry grass, 3 flint, 4 knife, 5 shell,
    # 6 wet shirt, 7 twig, 8 wet tinder; the glowing tinder around is 9.
    scripted(monkeypatch, ["w", "2", "3", "3", "2", "7", "", "b", "q"])
    assert main(["play", CORE, FEEDBACK, "--pack", "feedback-test"]) == 0
    out = capsys.readouterr().out
    # The flint picked to use: the dry grass goes with it, the picked one is starred.
    assert "+ 2. Dry Grass" in out and "* 3. Flint" in out
    assert "(no use)" not in out
    assert "You're onto something. It still wants the glowing tinder." in out
    # Dry grass used on flint: the right things, the wrong way round.
    assert "These belong together, but the other way round." in out


def test_the_cli_phrases_what_is_lacking() -> None:
    from mace.cli.play import thought

    line = thought({"count": 2, "lacking": "dry tinder", "toward": "Campfire"})
    assert "You'd need dry tinder. It might be a step toward the campfire." in line
