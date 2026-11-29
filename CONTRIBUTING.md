# Contributing to MACE

Thanks for wanting to help. MACE is a hobby project built in scattered bits
of time, so small, self-contained changes are the easiest to review and the
most likely to land.

There are two ways in, depending on what you're bringing.

## Bringing a game

You don't need to touch git. Build the game with the wizard (in the browser
at <https://lightningwhite.github.io/MACE/#author>, or `mace author` in a
terminal), publish it, and press **Submit to the gallery**. A maintainer
looks at the issue, a GitHub Action checks the game, and if it passes a pull
request appears for review. The whole path is described in
[Library & community](docs/11-library-and-community.md).

You can also open a pull request yourself that adds a folder under
`packs/games/`. The same checks run on it. A game that isn't finished yet
belongs in `wip/` (see [`wip/README.md`](wip/README.md)), not `packs/`,
because everything under `packs/` has to validate.

Either way, your game must fit the
[content policy](docs/11-library-and-community.md#content-policy) and carry a
license in its `pack.yml`.

## Bringing code

### Read first

- [`docs/README.md`](docs/README.md). The docs are the source of truth for
  the design, and the code is catching up to them.
- [`CLAUDE.md`](CLAUDE.md). It's written for AI assistants, but it's also the
  shortest accurate summary of the rules every change has to follow.

The rules that matter most:

1. **The engine core is pure and deterministic.** Nothing in `mace.engine`
   prints, reads input, touches the filesystem or network, or reads the
   clock. The same content, seed and action log always give the same result.
2. **No direct `random`.** Randomness comes from a named stream on the
   seeded RNG service.
3. **Content and state stay separate.** Runtime values never go into
   content models.
4. **Front-ends render events.** The CLI and the web client hold no rules.
5. **No `eval` or `exec` on content.** Packs are untrusted input.
6. **Every authored field is schema-validated.** A new content field goes
   into the pydantic model, the JSON Schema in `schemas/`, and an example in
   the docs.

### Set up

```sh
python3.12 -m venv env
env/bin/pip install -e '.[dev]'
env/bin/pre-commit install --hook-type pre-commit --hook-type pre-push
npm --prefix web ci
```

### Before you open a pull request

These all run in CI on every pull request (`.github/workflows/checks.yml`),
and the pre-push hook runs most of them locally:

```sh
env/bin/pre-commit run --all-files   # black, ruff, mypy
env/bin/pytest -q
env/bin/mace validate packs/
env/bin/mace smoke --all packs/
npm --prefix web run check
npm --prefix web test
```

If you touched the engine, the bundle or `mace.browser`, also run
`npm --prefix web run assets && npm --prefix web run check:pyodide`. It plays
a recorded game under WebAssembly and checks it matches CPython frame for
frame.

### Tests

- A rules change needs a unit test.
- A change to simulation behavior needs a **golden replay test** (a seed, an
  action log and a recorded event stream, in `tests/golden/`). If your change
  legitimately alters a golden file, regenerate it with
  `MACE_UPDATE_GOLDEN=1 pytest tests/test_golden_replay.py` and say so in the
  commit message.
- A change to the wire (what the engine sends front-ends) fails
  `tests/test_web_wire.py`. Regenerate with
  `MACE_UPDATE_FIXTURES=1 pytest tests/test_web_wire.py` and say so in the
  commit message, because every front-end is written against it.

### Style

- Python 3.12+, `snake_case`, numpy-style docstrings. Formatting is
  `black`'s.
- YAML content keys are `camelCase`. Content ids are `kebab-case` and
  namespaced `pack-id:local-id`.
- Don't add dependencies casually. The engine stays on the stdlib plus
  pydantic so it runs in the browser.
- If you answer a design question the docs don't cover, write the answer
  into `docs/` (or `docs/decisions/` for a real fork in the road) in the same
  change.

## Conduct

Everyone taking part is expected to follow the
[code of conduct](CODE_OF_CONDUCT.md).
