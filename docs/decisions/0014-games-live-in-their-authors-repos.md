# ADR-0014 — Games live in their authors' repos; the gallery takes submissions

**Status:** Accepted

## Context

With the wizard in the tab ([ADR-0013](0013-the-wizard-runs-in-the-tab.md)),
anyone can build a game in a browser. Three things are then missing:

- **Somewhere durable to keep it.** Browser storage can be cleared, and a
  zip in a downloads folder is easy to lose track of.
- **A way to let someone play it.** Today a game is playable on the Pages
  site only if it's in this repo's `packs/`.
- **A way into the gallery.** [Library & community](../11-library-and-community.md)
  describes forking, building, validating locally and opening a PR. That's
  fine for a developer and impossible for most of the people the wizard is
  for.

The companion app *Schema* (`lightningWhite/my-schema`) already solved the
first one for a static site with no server of its own: data in a repo the
person owns, reached through a GitHub App limited to that repo, with a tiny
Cloudflare Worker doing only the sign-in step a browser can't do. MACE
reuses that design.

## Decision

### Two repos per author, like Schema's private and public schemas

- **`<user>/mace-projects`, private: the author's backup.** It holds whole
  projects: `<game-id>/pack.yml`, the content YAML and `.mace/` (project
  file, `story.yml`, `changes.yml`, `reviewed/`), exactly as they'd sit on
  disk under `mace author`. This is the author's own working copy, never
  shared. It has to include `.mace/`, otherwise a second device would lose
  the pitch and start with no review baseline. Under ADR-0012's "no baseline
  means approved" rule, that would quietly approve Claude's unreviewed work.
- **`<user>/mace-games`, public: what the author has published.** It holds
  packs only, with no `.mace/`, exactly what the *Share* zip carries. At the
  root is a generated `games.json` listing each game, its manifest fields and
  its files, so a static page can load a game without the GitHub API (no
  rate limit, no token). It's created the first time the author publishes.

**Publish** copies a game from the project into `mace-games`. It follows
`share.export_pack`'s rules: errors block it, warnings and unreviewed changes
are pointed out but don't block, and `.mace/` never goes. Keeping drafts
private until published is the same line ADR-0011 draws between the author's
working notes (which carry spoilers) and the content players download.

### Sign-in and saving, from Schema

- **A MACE GitHub App** with only *Contents: read & write*, installed by the
  author on *only select repositories*. Setup is two pre-filled GitHub pages
  (create `mace-projects`, then install the app on it), and the same again
  the first time they publish. The words "repository", "commit" and "branch"
  stay out of the normal flow: the client says *your backup on GitHub* and
  *your published games*.
- **A sign-in Worker** (Cloudflare, free tier) that only swaps GitHub's
  one-time code for a token. It holds the app's client secret, accepts
  requests only from the Pages origin, and stores and logs nothing. Same code
  as Schema's, separate deployment, because it's a separate app. The token
  stays on the device.
- **Saving is one commit**, using the Git Data API (tree, then commit, then
  move the branch with `force: false`). It runs a few seconds after an edit,
  and also on open and when the device comes back online. Browser storage
  stays the working copy (ADR-0013), so saving never blocks the author and
  works offline.
- **No three-way merge, to start.** A game usually has one author on one
  device at a time. If the branch moved since the last save, the client
  pulls first and goes through ADR-0013's single reload: each object that
  changed on both sides gets a *keep mine / keep theirs* question. Schema's
  merge engine is there to borrow if this turns out to be common.
- Every GitHub request is `cache: 'no-store'`, for the reason Schema's
  design gives: a stale listing makes a file uploaded seconds ago look
  deleted.

**A bridge to Claude Code, for free.** `mace-projects` is an ordinary repo of
ordinary MACE projects. An author can clone it, run Claude Code over a game
the way ADR-0012 describes, and push. The tab's next pull brings the changes
in, and because `.mace/reviewed/` came along unchanged, they show up as
changes to review. That gives the browser the same review flow as the
terminal without any new mechanism.

### Playing from a link

`…/MACE/?game=github:<user>/mace-games/<game-id>` (optionally `@<commit>`)
reads `games.json` and the game's files from `raw.githubusercontent.com`,
which allows cross-origin reads and needs no token. The pack loads in the
worker next to the bundled libraries. **Sharing a game with friends no longer
needs anyone's approval**: send the link. A linked game may `require` only the
libraries in the bundle and other packs in the same `mace-games` repo.

**First cut, shipped:** the link may also name a game's **Share zip**
directly, `?game=github:<owner>/<repo>/<path>.zip[@<ref>]`, in any public
repo. It needs nothing the author has not already got (the wizard's *Share*
button makes the file) and nothing from `mace publish`, so it works today for
games built anywhere. It is the same trust model: the zip goes through
`Runtime.add_remote`, which extracts it defensively (entries outside the
directory refused, 2000 files and 5 MB), refuses an id the bundle already
has, and validates it like any pack. The `games.json` form above sits
beside the zip form, not in place of it (now built; see "As built"); saves are
keyed by `owner/repo/path` either way. See
[Playing from a link](../10-clients-and-interface.md#playing-from-a-link).

A linked pack is untrusted community content, which rule 5 already covers:
the same loader, the same schema validation, no `eval`, and text rendered as
text. The client caps how many files and bytes it will fetch.

### Submitting to the gallery: an issue in, a PR out

The author never opens a PR or forks anything.

1. **Submit to the gallery** opens a pre-filled issue form on this repo: the
   `mace-games` repo, the game id, the commit, the license from `pack.yml`,
   and a checkbox confirming they made it ([content policy](../11-library-and-community.md#content-policy)).
   The app needs no permission for this. It's a link.
2. **A GitHub Action** triggered by that issue form:
   - parses the form fields with a script and checks each one against a
     strict pattern (owner, repo, id, a 40-character SHA). It **never puts
     issue text into a shell command**;
   - checks the person who filed the issue owns the source repo, so nobody
     can submit someone else's game;
   - fetches that exact commit and runs `mace validate` (including
     ADR-0011's deadlock check) and the autoplay smoke test;
   - on failure, comments on the issue in plain words with the validator's
     problems;
   - on success, copies the pack into `packs/games/community/<id>/` on a bot
     branch, opens the PR linked to the issue, and posts the balance report
     on it.
3. **The maintainer reviews and merges.** Merging redeploys Pages, and the
   game is in the gallery and the bundle.

An update to a game already accepted is the same flow. The PR then shows
what changed between versions.

The developer path in docs/11 (fork, `mace validate`, open a PR) still works
and runs the same checks.

## Alternatives

- **The browser opens the PR itself.** Rejected: it needs a fork of the whole
  engine for one folder, and app permissions far wider than one repo's
  contents. That breaks the one-repo promise that keeps the install screen
  short and the worst case small.
- **One public repo for everything.** Simpler setup, but the pitch, the
  midnight notes and unreviewed drafts would all be public. ADR-0011 rejected
  shipping those to players for good reason.
- **A registry instead of in-tree copies** (the gallery lists repo links and
  loads them at play time). Rejected for now: a game would disappear when its
  author deletes a repo, and every update would skip review.
  [Library & community](../11-library-and-community.md#repository-layout-for-the-community)
  already says in-tree first, registry when the repo gets too big.
  `games.json` and play-by-link keep that door open.
- **Google Drive or Nextcloud for backup.** Possible later through the same
  small store interface Schema uses, for authors without GitHub.
  Publishing and the gallery would still need GitHub.

## Consequences

- Three pieces outside this repo that the maintainer sets up once: the
  GitHub App, the Worker, and the Pages variables naming them. Schema's
  `worker/README.md` is the checklist.
- Without signing in, everything still works: the wizard, *Back up my
  project*, *Share*, and playing links from other people.
- The Action is the most security-sensitive code in the project. It handles
  untrusted input with a write token, so it gets its own tests and the
  narrowest permissions a workflow can declare.
- The Pages bundle grows with every accepted game. That's the "good problem"
  docs/11 already names.

## As built (Save to GitHub)

Where the first implementation refined the text above. Nothing here reverses
a decision.

- **The client does all the GitHub work** (`web/src/author/github/`). Python
  stays filesystem-only: three routes (`GET /files`, `GET /files/disk`,
  `POST /files`, plus `GET /published`) read and write the project directory,
  and `POST /files` writes through the studio's own reload, so pulled files
  arrive as changes to review and as keep-mine/keep-theirs questions. Paths are
  confined to the project and the sizes are capped, because the body is
  untrusted.
- **"If the branch moved" is detected per game, not per branch.** Each device
  remembers the file listing (path to git blob sha) of its last save or pull. A
  save refuses when GitHub's listing for that game differs from it, whoever
  moved the branch, and also when the branch moves under the commit
  (`force: false`). Other games' commits do not get in the way. The message is
  plain and the one offer is *Bring in their changes*.
- **A pull lists the files on disk, not unsaved edits** (`GET /files/disk`).
  Unsaved edits are protected by the studio's questions; saving them first
  would make every one a whole-file conflict. Files changed on both sides
  *on disk* are not chosen between: the author is shown the names and picks
  *Use GitHub's version* or *Keep mine and replace GitHub's*.
- **Auto-save** (`autosave.ts`). The wizard's Save bumps a counter; the panel
  turns it into one push after 20 quiet seconds (saves coalesce; a save during
  a push queues one more). It pushes what is on disk (`GET /files/disk`), never
  unsaved typing, and uses the same `force: false` save, so a refusal is the
  same refusal: auto-save then *holds* (status "Waiting for you: GitHub has
  newer changes", with *Bring in their changes*) until a pull or a manual save
  succeeds. It also holds while changes from outside await review or a clash
  is unanswered (the studio's own 409 cases). On open and on the browser's
  `online` event it compares the branch head with the one this device last saw
  and, only if different, that game's tree, so another game's saves do not
  count; it never pulls by itself. Offline it queues and resumes on `online`.
  A failure other than the refusal keeps the push queued for the next save; it
  never loops. Only a game this device has already synced (a first manual
  *Save to GitHub*, or *Open from GitHub*) is auto-saved: putting a game on
  GitHub the first time stays the author's choice. The setting, "Save to
  GitHub automatically", is per device in localStorage (`mace.github.autosave`,
  on unless `off`).
- **Submit to the gallery** is a link, not an API call: `submit.ts` builds
  `<web>/<MACE repo>/issues/new?template=gallery-submission.yml&title=...&game_title=&repo=&path=&commit=`
  from the form's field ids (a test reads the template to keep them in step).
  The commit is `synced.commit` from the publish, which holds the published
  version even when the publish itself changed nothing. The MACE repo defaults
  to `lightningWhite/MACE`; a fork sets `VITE_GALLERY_REPO`.
- **The token is kept in the browser's localStorage**, not refreshed. The
  setup asks for non-expiring user tokens (as Schema does); if the app is set
  to expire them anyway, the client notices the 401 (or `expires_in`, which the
  Worker passes on; refresh tokens it never does) and asks the author to sign in
  again.
- **An empty repository cannot take blobs**, so the first save starts it with
  a README through the Contents API.
- **Creating a repository stays the author's job.** A GitHub App user token
  cannot create one for the person, so the client links to GitHub's pre-filled
  "new repository" page for both `mace-projects` and `mace-games`.
- **Publish** writes the Share files (errors block it, no `.mace/`) under
  `<id>/` in `mace-games` plus a `games.json` entry (`id`, `name`, `version`,
  `description`, `license`, `requires`, `files`) in one commit, and refuses to
  publish into a private repo or to overwrite a `games.json` it did not write.
  **The layout is made in Python, once** (`mace.wizard.share.published_pack`):
  the client sends the `games.json` text already in the repo to
  `POST /published` and commits what comes back, and `mace publish <pack>
  <dir>` writes the same files into a local clone. A test compares the two byte
  for byte. The client asks for the layout before it writes anything, so a game
  with errors leaves even an empty `mace-games` untouched.
- **The short link is built**: `?game=github:<owner>/mace-games/<id>[@ref]`.
  The repo name must be exactly `mace-games`, so a short link can never be
  confused with a zip link or made to read an arbitrary repo's layout. The
  client fetches `games.json`, then only the files the entry lists (each a
  plain relative path; `pack.yml` required; 2000 files, 5 MB, index 1 MB) and
  hands them to `Runtime.add_remote_files`, which checks them again and goes
  through the zip path's defences. Publish shows the link with a Copy button.
- **Signing out, and shared computers.** The panel always shows who is signed
  in, with *Sign out*. A sign-in checkbox, *This is a shared computer*, keeps
  the token in sessionStorage only (and the sign-in marker, which carries the
  choice across GitHub's redirect, in sessionStorage too). Sign out clears the
  token from both stores but keeps each game's synced listing: paths and blob
  hashes of what the device last saw, which the game's own files in the same
  browser already reveal, and which a safe save needs.
- **Off unless configured.** With no GitHub App, Worker address or slug in the
  build, the panel is not drawn and nothing calls GitHub. On localhost,
  `?gh=<local origin>` points the client at a stand-in server, the way `?raw=`
  does for linked games.

## As built (the gallery Action)

Where the receiving end of *Submit to the gallery* refined the text above.
Nothing here reverses a decision.

- **A maintainer label starts the check, not the form.** The issue form
  applies `gallery-submission`, but a form-applied label proves nothing about
  who filed the issue, so the workflow runs only when a maintainer adds a
  second label, `gallery-check`. That is the "glance" before any untrusted
  repo is fetched, and it stops strangers from spending Actions minutes. The
  bot removes the label when it finishes, so adding it again re-runs.
- **Three jobs, not two.** `vet` (`contents: read`), `publish` (the write
  token, only if vet passed) and `report` (`issues: write` and nothing else,
  only if it did not). The job that holds a write token never sees an
  unvetted byte: it takes a vetted artifact and re-checks it, re-parsing the
  issue from the event itself.
- **A tarball, not a git fetch.** `codeload.github.com/<owner>/<repo>/tar.gz/<sha>`
  is read through a streaming tar reader that selects one folder and writes
  only regular files under names it accepts. That sidesteps hooks, submodules,
  LFS, attributes and symlink checkout entirely. The commit has to be a full
  SHA so what is checked is exactly what is submitted.
- **A pack folder holds content only**: `.yml`, `.yaml`, `.md`, `.txt`,
  `LICENSE`, `NOTICE`; no hidden names, no symlinks, one `pack.yml` at the top,
  400 files, 512 KB each, 3 MB total.
- **Only bundled libraries as dependencies**, for now: validation loads the
  libraries under `packs/` beside the submitted game, so a community game
  cannot depend on another game.
- **`SOURCE.json`** is written next to the pack (repo, path, commit). A later
  submission from the same repo and path replaces the game; the same id from
  anywhere else is refused.
- **`mace smoke`** is the smoke test: five seeded runs of a random-but-seeded
  agent in `auto` combat, failing on a crash or a menu with nothing pickable.
  "Lost" or "ran out of steps" is not a failure: the agent is deliberately
  dumb, and it is checking the game cannot be broken, not that it can be won.
  It does not yet check winnability.
- **Organisation-owned games are refused** by the owner check (the owner must
  equal the issue's author) and are for a maintainer to handle by hand.
- **PRs made with `GITHUB_TOKEN` do not trigger other workflows.** Acceptable
  because the checks ran before the PR was opened.
- Maintainer setup: [gallery-setup.md](../gallery-setup.md).
