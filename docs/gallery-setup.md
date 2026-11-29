# Gallery setup (maintainer)

The one-time steps for the gallery's submission flow, and how to review what
it sends you. What the flow does and why is in
[Library & community](11-library-and-community.md#contribution-flow) and
[ADR-0014](decisions/0014-games-live-in-their-authors-repos.md).

Nothing here needs a server, a token of your own, or a secret. The Action uses
the repository's built-in `GITHUB_TOKEN`.

## One time

1. **Create two labels** on the repository (Issues, then Labels):
   - `gallery-submission`: the issue form applies this one itself. It only
     says "this is a submission". It is **not** permission to run anything.
   - `gallery-check`: yours alone. Adding it is what starts the check. Only
     people with triage access can add labels, and the form never applies this
     one, so a stranger cannot start a run.
2. **Let Actions open pull requests.** Settings, then Actions, then General,
   then Workflow permissions: tick **Allow GitHub Actions to create and approve
   pull requests**. Without it the bot can push its branch but the PR step
   fails with "GitHub Actions is not permitted to create or approve pull
   requests".
3. **Leave the default workflow permissions on "Read repository contents".**
   The workflow declares what each job needs, and a job can only narrow what
   the repository allows, never widen it.
4. **Check the default branch is what you want running.** An issue-triggered
   workflow always runs the copy of `gallery.yml` and `scripts/gallery/` that
   is on the default branch. Changing the check means merging to main, which
   is the review.
5. Optional: add a branch protection rule on `main` requiring review, so that
   even a bot-opened PR cannot merge itself. The bot never merges.

Pull requests the bot opens with `GITHUB_TOKEN` do **not** trigger other
workflows (a GitHub rule, to prevent loops). That is fine here: the check
already ran before the PR was opened. If you later add a CI workflow that you
want to run on gallery PRs, close and reopen the PR by hand to start it.

## The flow, from the maintainer's side

1. An author's issue arrives, labelled `gallery-submission`. **Glance at it**:
   is the title sensible, is the repository theirs, does it look like a game
   rather than spam? You are not reviewing the game yet, only deciding it is
   worth a check.
2. Add the `gallery-check` label. The workflow runs three jobs:
   - **vet** (read only) fetches the author's repo at the exact commit,
     refuses anything odd, runs `mace validate` and `mace smoke`, and saves
     the vetted pack;
   - **publish** (write) runs only if vet passed. It copies the pack to
     `packs/games/community/<id>/`, pushes `gallery/<id>-<short-sha>` and
     opens the PR, linked to the issue;
   - **report** (issues only) runs if vet did not pass and comments in plain
     words with what to fix.

   Either way the bot removes `gallery-check` afterwards, so adding it again
   re-runs the check (after the author fixes things and edits the commit
   field, or files a fresh submission).
3. Review the PR (below) and merge. Merging redeploys Pages, and the game is
   in the gallery and the bundle.

## Reviewing a gallery PR

The PR touches only `packs/games/community/<id>/` (the workflow refuses to
commit anything else). It says where the game came from: a link to the exact
commit in the author's repo, the smoke test's five playthroughs, and the
author's content notes (as quoted text).

- **Read the content, not just the checks.** The validator and smoke test say
  the game works. They cannot say it is acceptable. Skim the YAML for tone,
  licensing and the
  [content policy](11-library-and-community.md#content-policy). Check the
  `license` and `authors` in `pack.yml`. Look for text lifted from published
  work.
- **`SOURCE.json`** in the folder records the repo, path and commit. It is how
  a later submission from the same repo is recognised as an update rather than
  a clash. Leave it.
- **An update** (the PR title is the same game) shows exactly what changed
  between versions in the diff. Older open PRs for the same game are closed as
  superseded.
- **Play it.** `mace play packs/ --pack <id>` after checking out the branch.
- Merge, or close with a comment. The issue closes on merge.

## What the check refuses

Plain-words comments go on the issue for each of these.

| Refused | Why |
|---|---|
| A branch or tag instead of a 40-character commit | It could change after the check |
| A repo not owned by the person filing the issue | Nobody can submit another person's game. Organisation games: handle by hand |
| Paths with `..`, absolute paths, hidden segments, odd characters | Path tricks |
| Symlinks, hard links, special files anywhere in the pack folder | They can point outside it |
| Files that are not `.yml`, `.yaml`, `.md`, `.txt`, `LICENSE`, `NOTICE` | Games are content only |
| More than 400 files, 512 KB per file, 3 MB total, repo over 25 MB | Size caps |
| A nested `pack.yml` | It would load as a second pack |
| An id already used by a bundled pack or by a *different* repo's game | Collisions |
| A pack that fails `mace validate`, or whose smoke playthroughs crash or leave the player with a menu they cannot pick from | Broken games |
| A pack that `requires` something other than the bundled libraries | The gallery builds on `mace.core` and `fantasy.core` for now |

## If something looks wrong

- **The workflow did not start.** Check the label is exactly `gallery-check`
  and the issue also carries `gallery-submission`.
- **"not permitted to create pull requests".** Step 2 above.
- **A run failed in the `vet` job with no comment.** The `report` job comments
  a generic message and links the run for you.
- **You want to stop a submission.** Close the issue. Nothing is merged
  without your review.
