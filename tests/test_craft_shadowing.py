"""A verb shadows a same-local-id verb in what its pack requires.

docs/15-crafting.md § Decisions made building the web Workbench.
"""

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from mace.content import load_library, validate_paths
from mace.engine.actions import Craft, Make, Think
from mace.session import Session, frame

REPO_ROOT = Path(__file__).resolve().parent.parent

LIBRARY = """recipes:
  - id: bundle
    name: "Bundle"
    verb: {verb}
    inputs:
      - {{tag: kindling, label: "kindling"}}
      - {{tag: cordage, label: "cord"}}
    minutes: 5
    output:
      - {{item: spear-test:crude-spear}}
    nearMisses:
      - missing: [cordage]
        say: "NEAR MISS FIRED"
"""


def pack_yml(name: str, *needs: str, kind: str = "library") -> str:
    """A manifest requiring mace.core and whatever else is named."""
    requires = "".join(f'  - {{id: {one}, version: "^0.1"}}\n' for one in needs)
    return (
        f"id: {name}\nname: {name}\nversion: 0.1.0\nkind: {kind}\n"
        f'maceVersion: "^0.1"\nlicense: CC-BY-4.0\nrequires:\n'
        f'  - {{id: mace.core, version: "^0.1"}}\n{requires}'
    )


def verb_yml(say: str, known: str = "true") -> str:
    """A `combine` of the pack's own."""
    return (
        f"verbs:\n  - id: combine\n    name: Bundle\n    minutes: 5\n"
        f'    known: {known}\n    say: "{say}"\n'
    )


def build(tmp_path: Path, *, known: str = "true", chain: bool = False) -> Session:
    """The session over `layout`'s packs."""
    return Session.begin(
        load_library(*layout(tmp_path, known, chain)), "spear-test", seed="shadow"
    )


def layout(tmp_path: Path, known: str, chain: bool) -> list[Path]:
    """A game whose own `combine` shadows core's under a library's recipe.

    With `chain`, a middle library also defines `combine`, so three packs
    (game, middle, core) each have one and the game's is the one that counts.
    """
    library = tmp_path / "shadow-lib"
    library.mkdir()
    (library / "pack.yml").write_text(pack_yml("shadow-lib"))
    (library / "crafting.yml").write_text(LIBRARY.format(verb="mace.core:combine"))
    needs = ["shadow-lib"]
    paths = [REPO_ROOT / "packs" / "mace.core", library]
    if chain:
        middle = tmp_path / "middle"
        middle.mkdir()
        (middle / "pack.yml").write_text(pack_yml("middle", "shadow-lib"))
        (middle / "crafting.yml").write_text(verb_yml("MIDDLE COMBINE"))
        needs = ["middle"]
        paths.append(middle)
    game = tmp_path / "spear-test"
    shutil.copytree(REPO_ROOT / "tests" / "golden_craft" / "spear-test", game)
    manifest = game / "pack.yml"
    manifest.write_text(
        manifest.read_text()
        + "".join(f'  - {{id: {one}, version: "^0.1"}}\n' for one in needs)
    )
    crafting = game / "crafting.yml"
    crafting.write_text(
        crafting.read_text().replace("verbs:\n", verb_yml("GAME COMBINE", known), 1)
    )
    paths.append(game)
    return paths


def said(session: Session) -> list[str]:
    """What the last action narrated or refused."""
    return [
        str(e.payload().get("text") or e.payload().get("reason"))
        for e in session.events
        if e.kind in {"narrate", "craft.refused"}
    ]


def test_only_the_nearest_verb_is_listed(tmp_path: Path) -> None:
    bench = frame("x", build(tmp_path))["view"]["workbench"]
    combines = [v for v in bench["verbs"] if v["verb"].endswith(":combine")]
    assert [(v["verb"], v["name"]) for v in combines] == [
        ("spear-test:combine", "Bundle")
    ]
    assert "mace.core:strike" in [v["verb"] for v in bench["verbs"]]


def test_a_chain_of_three_packs_lists_and_uses_the_nearest(tmp_path: Path) -> None:
    session = build(tmp_path, chain=True)
    bench = frame("x", session)["view"]["workbench"]
    assert [v["verb"] for v in bench["verbs"] if v["verb"].endswith(":combine")] == [
        "spear-test:combine"
    ]
    session.perform(Craft(("pebble",), "mace.core:combine"))
    assert "GAME COMBINE" in said(session)
    # The same guess under another spelling of the verb is the same guess.
    session.perform(Craft(("pebble",), "middle:combine"))
    assert "You've tried that already." in said(session)


def test_craft_naming_the_hidden_verb_means_the_shadowing_one(tmp_path: Path) -> None:
    session = build(tmp_path)
    session.perform(Craft(("pebble",), "mace.core:combine"))
    failed = [e for e in session.events if e.kind == "craft.failed"]
    assert failed and failed[0].payload()["verb"] == "spear-test:combine"
    assert "GAME COMBINE" in said(session)


def test_a_library_recipe_under_a_shadowed_verb_crafts_and_makes(
    tmp_path: Path,
) -> None:
    session = build(tmp_path)
    session.perform(Craft(("stick", "vine"), "combine"))
    assert any(e.kind == "craft.made" for e in session.events)
    session.perform(Make("shadow-lib:bundle"))
    assert any(e.kind == "craft.made" for e in session.events)


def test_a_near_miss_of_a_library_recipe_fires_under_the_shadowing_verb(
    tmp_path: Path,
) -> None:
    session = build(tmp_path)
    session.perform(Craft(("stick",), "combine"))
    assert "NEAR MISS FIRED" in said(session)


def test_think_counts_a_recipe_whose_verb_is_shadowed_and_learned(
    tmp_path: Path,
) -> None:
    session = build(tmp_path, known="false")
    # Hidden until taught: nothing to count, nothing to craft with.
    session.perform(Think())
    before = next(e for e in session.events if e.kind == "craft.thought")
    session.state.known_verbs.append("spear-test:combine")
    session.perform(Think())
    after = next(e for e in session.events if e.kind == "craft.thought")
    assert after.payload()["count"] > before.payload()["count"]
    session.perform(Craft(("stick", "vine"), "combine"))
    assert any(e.kind == "craft.made" for e in session.events)


def test_learning_a_hidden_verb_teaches_the_one_that_hides_it(tmp_path: Path) -> None:
    from mace.engine.craft import know  # noqa: PLC0415

    session = build(tmp_path, known="false")
    # `learn_verb` reads only the library and the state.
    context: Any = SimpleNamespace(library=session.library, state=session.state)
    assert know.learn_verb(context, "mace.core:combine") is True
    assert session.state.known_verbs == ["spear-test:combine"]
    assert know.learn_verb(context, "mace.core:combine") is False


def warnings(paths: list[Path]) -> list[str]:
    """The messages of every warning validating these packs raises."""
    report = validate_paths(*paths)
    return [one.message for one in report.problems if one.severity.name == "WARNING"]


def test_validation_warns_when_a_shadow_strands_a_library_recipe(
    tmp_path: Path,
) -> None:
    stranded = [
        one for one in warnings(layout(tmp_path, "false", False)) if "shadows" in one
    ]
    assert len(stranded) == 1 and "shadow-lib:bundle" in stranded[0]


def test_validation_is_quiet_about_a_harmless_shadow(tmp_path: Path) -> None:
    assert not [
        one for one in warnings(layout(tmp_path, "true", False)) if "shadow" in one
    ]


def test_validation_warns_about_a_diamond_that_lists_a_verb_twice(
    tmp_path: Path,
) -> None:
    paths = layout(tmp_path, "true", True)
    # The game's own is last in `paths`; a second library defines it too.
    other = tmp_path / "other"
    other.mkdir()
    (other / "pack.yml").write_text(pack_yml("other"))
    (other / "crafting.yml").write_text(verb_yml("OTHER COMBINE"))
    game = paths[-1] / "pack.yml"
    game.write_text(game.read_text() + '  - {id: other, version: "^0.1"}\n')
    (paths[-1] / "crafting.yml").write_text(
        (paths[-1] / "crafting.yml")
        .read_text()
        .replace(
            "  - id: combine\n    name: Bundle", "  - id: combine2\n    name: Bundle", 1
        )
    )
    found = warnings([*paths[:-1], other, paths[-1]])
    assert any(
        "combine" in one and "none of them requires another" in one for one in found
    )


def test_the_terminal_says_a_tool_wore_out() -> None:
    from mace.cli.play import ASIDES, _describe  # noqa: PLC0415

    assert "item.wornOut" in ASIDES
    assert (
        _describe("item.wornOut", {"item": "tiny:flint-striker"})
        == "The flint-striker is worn out."
    )
