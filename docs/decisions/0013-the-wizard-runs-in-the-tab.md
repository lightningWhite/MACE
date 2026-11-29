# ADR-0013 — The wizard runs in the tab

**Status:** Accepted

## Context

The game already runs with no server: `mace bundle` packs the engine and the
worlds into one zip, and `mace.browser` drives it from a Web Worker under
Pyodide ([ADR-0005](0005-python-core-with-pyodide.md)). Anyone with the
Pages link can play.

Authoring can't. The author client (`web/src/author/`) talks to
`mace.api.author` over HTTP, which means `mace author --web` running on the
author's own machine. Showing someone the wizard on a computer that isn't set
up for MACE is impossible, and so is building a game on a phone or a borrowed
laptop, which is most of the people the wizard exists for.

Nothing in the wizard needs a server. `mace.wizard` imports the standard
library, pydantic and PyYAML. The worker already loads all three. The only
FastAPI code is `mace.api.author`, and it's a thin layer of routes over
`Studio` and `Desk`. Files are reached through `pathlib`, and Pyodide gives
Python a filesystem.

## Decision

**The authoring studio runs in the same worker as the game, and the author
client can't tell it apart from the service.** It's the same arrangement the
game already has, applied to the other half of the client.

1. **One dispatcher, two front-ends.** The body of each `/api/author` route
   moves out of its FastAPI handler into a plain function over a `Desk`
   (`mace.wizard.desk_routes`, or similar). `mace.api.author` becomes a thin
   adapter over that table, and so does a new `mace.browser` entry point the
   worker calls. A route changes once, in one place, which is the same rule
   `mace.session.frame` already enforces for play.
2. **A transport in the author client.** `web/src/author/api.ts` gets the
   local/remote split `web/src/local/engine.ts` already has: over HTTP when
   `mace author --web` is serving the page, in the worker otherwise. Every
   call already goes through one `ask()` helper.
3. **Projects live in the tab's filesystem and persist to IndexedDB.**
   Author projects sit under `/projects/` in Pyodide's filesystem, mounted on
   Emscripten's IndexedDB filesystem and synced after every save. Libraries
   (`mace.core`, `fantasy.core`) come read-only from the bundle, the way a
   `Desk` already separates a games root from its search path. The whole
   project goes into storage, `.mace/` included: the pitch, the notes and the
   review baseline ([ADR-0011](0011-story-first-authoring.md),
   [ADR-0012](0012-claude-as-collaborator.md)) are the author's work too.
4. **Browser storage is a cache, not a home.** A browser can clear it, so
   the client says plainly where the work is and offers two ways out:
   - **Share** is the existing `export_pack` zip: the pack only, `.mace/`
     never included, errors block it.
   - **Back up my project** is a new zip of the whole project, `.mace/`
     included, and nothing blocks it. It's the same project an author would
     have on disk under `mace author`, so it opens in the terminal, and
     *Restore* brings it back into a tab.

   The client also asks for persistent storage (`navigator.storage.persist`).
   Saving to GitHub ([ADR-0014](0014-games-live-in-their-authors-repos.md)) is
   the durable answer for anyone with an account.
5. **Playtest stays in the worker.** A playtest opens a session over the
   project's packs in the same Python that holds the studio, so "play from
   here" never leaves the tab.
6. **Changes from outside reach the studio through one door.** ADR-0012
   gives the studio a reload when files change on disk under it. The tab has
   no disk to watch, but it does have changes that arrive from outside: a
   restored backup, or a pull from GitHub. Both go through the same
   `Studio` reload, with the same rule. An object the author has unsaved
   edits to, which also changed underneath them, gets a question about which
   one to keep, and is never silently overwritten.

## Alternatives

- **Rewrite the wizard in TypeScript for the browser.** Rejected for the
  same reasons ADR-0005 rejected rewriting the engine: two implementations,
  one maintainer.
- **Host `mace.api.author` somewhere.** Rejected: it writes files, so it
  would need accounts, storage and a bill, which is everything the static
  build exists to avoid.
- **The browser's File System Access API** (edit a folder on the author's
  disk directly). Rejected as the default: it isn't in Firefox or on phones.
  It's worth adding later as a third storage option on desktop Chrome, since
  it would let Claude Code and a tab share one folder.

## Consequences

- The Pages build can author as well as play, offline once it's cached.
- The bundle grows by `mace.wizard`, which is kilobytes of Python next to
  Pyodide's megabytes.
- **Every authoring feature has to run in the tab.** That's already true of
  anything in `mace.wizard` that keeps to the engine's rules: no subprocess,
  no threads, no watching files. It now has to stay true. Watching files is a
  front-end's job (the CLI polls; the tab is told by its sync). This applies
  to all of Phase 6½: the requires/provides analysis, `story.yml`, the brief
  and review are all plain Python over a `Project`.
- Of ADR-0012's two routes for Claude's work, a tab author has the **chat
  route** (paste a bundle into *Import changes*) out of the box. The Claude
  Code route reaches a tab through GitHub (ADR-0014).
- The worker now holds an author's unsaved work. Closing the tab with unsaved
  edits gets the same warning the terminal gives.
