## What this changes

<!-- A sentence or two. Link the issue or roadmap item if there is one. -->

## Checklist

- [ ] `pre-commit run --all-files`, `pytest -q`, `mace validate packs/` and the web `check`/`test` pass (CI runs them too)
- [ ] Rules changes have a unit test; simulation changes have a golden replay test
- [ ] Any changed golden file or `web/src/test/frames.json` is called out in the commit message
- [ ] New content fields are in the pydantic model, the JSON Schema in `schemas/`, and the docs
- [ ] Design decisions the docs didn't cover are written into `docs/`

<!-- Adding a game? The checks above cover it, and it must fit the content
policy in docs/11-library-and-community.md and name a license in pack.yml. -->
