"""Verbs of the same local id: crafting no longer minds, `learnVerb` still does.

Before ADR-0022 a game's own `strike` hid core's on the Workbench. Crafting does
not list or gate on verbs any more, so what is left of shadowing is the verb a
`learnVerb` effect teaches (docs/15-crafting.md § Verbs).
"""

import shutil
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from mace.content import load_library
from mace.engine.actions import Craft
from mace.session import Session

REPO_ROOT = Path(__file__).resolve().parent.parent

LIBRARY = """recipes:
  - id: bundle
    name: "Bundle"
    verb: {verb}
    targets:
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
    del say
    return f"verbs:\n  - id: combine\n    name: Bundle\n    known: {known}\n"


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


def test_a_library_recipe_crafts_whatever_its_verb_is_called(tmp_path: Path) -> None:
    """A recipe's verb is only a word: a game's own `combine` changes nothing."""
    session = build(tmp_path)
    session.perform(Craft(targets=("stick", "vine")))
    # Two recipes want these (the library's and the game's own kindling
    # bundle): the engine asks, naming neither.
    asked = [e for e in session.events if e.kind == "craft.choose"]
    assert len(asked) == 1 and len(asked[0].payload()["options"]) == 2
    session.perform(Craft(targets=("stick", "vine"), choice=0))
    assert any(e.kind == "craft.made" for e in session.events)


def test_learning_a_hidden_verb_teaches_the_one_that_hides_it(tmp_path: Path) -> None:
    from mace.engine.craft import know  # noqa: PLC0415

    session = build(tmp_path, known="false")
    # `learn_verb` reads only the library and the state.
    context: Any = SimpleNamespace(library=session.library, state=session.state)
    assert know.learn_verb(context, "mace.core:combine") is True
    assert session.state.known_verbs == ["spear-test:combine"]
    assert know.learn_verb(context, "mace.core:combine") is False


def test_the_terminal_says_a_tool_wore_out() -> None:
    from mace.cli.play import ASIDES, _describe  # noqa: PLC0415

    assert "item.wornOut" in ASIDES
    assert (
        _describe("item.wornOut", {"item": "tiny:flint-striker"})
        == "The flint-striker is worn out."
    )
