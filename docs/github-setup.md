# GitHub setup: Save to GitHub, one time

This is the checklist for the repository owner. Nothing in the MACE client
talks to GitHub until you have done it: with no configuration the GitHub panel
does not appear and no request is made. Design:
[ADR-0014](decisions/0014-games-live-in-their-authors-repos.md). It reuses
[my-schema](https://github.com/lightningWhite/my-schema)'s approach (see its
`worker/README.md`), as a separate app and a separate Worker.

Anything marked **verify:** is from memory of GitHub's and Cloudflare's current
screens and docs, and I could not check it against the live sites. If one is
wrong, fix this file.

## What you are setting up

Three things, none of which hold any author's games:

1. A **GitHub App** (not an "OAuth App"), which lets each author give MACE
   access to only the repos they choose.
2. A **Worker** (`worker/` in this repo) that holds the app's client secret and
   swaps GitHub's one-time sign-in code for a token. It stores and logs
   nothing.
3. Three **repository variables** that tell the Pages build where the app and
   Worker are.

## Part 1: register the GitHub App

1. Open https://github.com/settings/apps/new (GitHub, Settings, Developer
   settings, GitHub Apps, New GitHub App). Register it under your own account
   (or an organisation, if you would rather).
2. **GitHub App name:** `MACE Authoring` (must be unique across GitHub; the
   name becomes the slug, `github.com/apps/mace-authoring`). Write down the
   slug.
3. **Description:** *Keeps your MACE games in your own GitHub account. It can
   only see the repositories you choose.*
4. **Homepage URL:** `https://lightningwhite.github.io/MACE/`
5. **Callback URL:** add `https://lightningwhite.github.io/MACE/`, then add a
   second one, `http://localhost:5173/`, for development. The client sends the
   page's own address (origin plus path, no hash) as the redirect, so each
   address you will sign in from has to be listed exactly, trailing slash
   included. **verify:** GitHub Apps accept more than one callback URL (up to
   ten) on the same screen; if not, register a second app for development.
6. **Expire user authorization tokens:** **unchecked.** The client keeps the
   token and has no refresh logic (the Worker never forwards refresh tokens
   either), so an expiring token would sign authors out every 8 hours. If you
   leave it checked the client notices the 401 and asks them to sign in again.
   **verify:** the label of this checkbox.
7. **Request user authorization (OAuth) during installation:** **checked.**
   Installing the app on a repo then signs the author in and sends them back
   to the callback URL with a code, so setup is one trip rather than two.
8. **Enable Device Flow:** unchecked. **Setup URL** and **Redirect on update:**
   empty and unchecked.
9. **Webhook, Active:** **unchecked.** MACE uses no webhooks.
10. **Permissions, Repository permissions:** **Contents: Read and write.**
    **Metadata: Read-only** is added for you and is required. Nothing else, and
    no account or organisation permissions. **verify:** that "Administration"
    really is not needed: a GitHub App's user token cannot create a repository
    for the person, which is why the client sends authors to a pre-filled
    "new repository" page instead.
11. **Where can this GitHub App be installed?** **Any account.**
12. **Create GitHub App.**
13. On the app's page copy the **Client ID** (starts with `Iv`; not the numeric
    App ID). Under **Client secrets** choose **Generate a new client secret**
    and copy it now: GitHub shows it once. You do not need a private key and
    can ignore the "Generate a private key" section.

## Part 2: deploy the Worker

You need Node.js and a free Cloudflare account. From the `worker/` folder:

```sh
npx wrangler login
npx wrangler secret put GITHUB_CLIENT_ID       # paste the Client ID
npx wrangler secret put GITHUB_CLIENT_SECRET   # paste the client secret
npx wrangler deploy
```

If MACE is not served from `https://lightningwhite.github.io`, change
`ALLOWED_ORIGIN` in `worker/wrangler.toml` first (scheme and host only, no
path). `http://localhost` and `http://127.0.0.1` on any port are allowed
besides, for development. `deploy` prints the Worker's address, something like
`https://mace-signin.<your-name>.workers.dev`. **verify:** the first
`wrangler secret put` may offer to create the Worker if it does not exist yet;
answer yes, then `deploy` pushes the code.

The secret lives only in Cloudflare. Never put it in a `vars` block, in the
repo, or in a repository variable.

## Part 3: tell the Pages build

In this repository: Settings, Secrets and variables, Actions, **Variables**
tab, New repository variable (variables, not secrets: these three values are
public by design, since they ship in the page). GitHub does not allow names
starting with `GITHUB_`, hence the `MACE_` prefix:

| Variable | Value |
|---|---|
| `MACE_GITHUB_APP_CLIENT_ID` | the app's Client ID |
| `MACE_GITHUB_APP_SLUG` | the slug, e.g. `mace-authoring` |
| `MACE_AUTH_WORKER_URL` | the Worker's address, no trailing slash |

`.github/workflows/pages.yml` passes them to the build as
`VITE_GITHUB_APP_CLIENT_ID`, `VITE_GITHUB_APP_SLUG` and `VITE_AUTH_WORKER_URL`.
When any of the three is empty or missing the build still succeeds and the
GitHub panel stays hidden. Re-run the **Pages** workflow (Actions, Pages, Run
workflow) after setting them.

Optionally set `MACE_GALLERY_REPO` (passed as `VITE_GALLERY_REPO`) to `owner/name` if a fork should receive gallery submissions; it defaults to `lightningWhite/MACE`.

For local development put the same three in `web/.env.local` as the `VITE_`
names, and `npm --prefix web run dev` will show the panel. Sign in from
`http://localhost:5173/` (matching the second callback URL).

## Part 4: test it

None of this was tried against the real GitHub when it was written (only
against a stand-in), so expect to fix a detail or two.

1. Open https://lightningwhite.github.io/MACE/#author, open or create a game.
   A **GitHub** panel should now be under the header.
2. Press **Sign in with GitHub**. GitHub asks to authorise the app and sends
   you back to the wizard. If it says the callback URL does not match, the URL
   in Part 1 step 5 is not exactly the page's address.
3. The panel says it cannot find your backup. Follow its two steps:
   **Create the backup on GitHub** opens a pre-filled new-repository page
   (`mace-projects`, private); create it. **Let MACE use it** opens the app's
   install page; choose **Only select repositories**, pick `mace-projects`,
   Install. **verify:** the pre-filled `name`, `visibility` and `description`
   query parameters on `github.com/new` are honoured; if `visibility` is not,
   the author just ticks Private.
4. Back in the wizard press **Check again**. GitHub can take up to a minute
   after an install before the new token sees the repo.
5. **Save to GitHub.** The repo should get one commit with
   `<game-id>/pack.yml`, the content YAML and `<game-id>/.mace/…`.
6. In the repo on github.com, edit a content file in the browser and commit.
   In the wizard press **Bring in changes**: the Outside notice says the file
   changed and Review counts it.
7. Edit something in the wizard, then edit the same file on github.com, and
   press **Save to GitHub**: it must refuse, say so plainly, and offer
   **Bring in their changes**.
8. **Open from GitHub** on a second browser profile (sign in again there)
   should list the game and open a copy.
9. **Publish** needs a public `mace-games`
   repo made the same way, with the app installed on it as well (use **Only
   select repositories** and add it to the existing installation:
   github.com/settings/installations).

## What the author sees

Authors do none of Parts 1 to 3. Their one-time setup is the panel's two
steps: create `mace-projects` (private) from the pre-filled link, and install
the app on just that repo. `mace-games` (public) is the same two steps, asked
for the first time they publish. After that, **Save to GitHub** is one button.
The words "repository", "commit" and "branch" stay out of the panel; it says
*your backup on GitHub*.

**What the token can do.** Only read and write file contents, and only in the
repositories the author installed the app on (their backup, and their published
games once they publish). It cannot see their other repositories or account
settings. It is kept in that browser and nowhere else.

**Shared computers.** The panel always shows *Signed in to GitHub as <login>*
with a **Sign out** button, which deletes the token from that browser. Before
signing in there is a checkbox, *This is a shared computer — forget me when I
close the tab*: when ticked the token is kept for that tab only and is gone
when it closes. (Sign out keeps each game's remembered file list, names and
content hashes only, so the next save can tell whether GitHub has changes; it
holds nothing the game's own files in that browser do not.)

**Revoking.** Sign out only forgets the token on one device. To cut MACE off
everywhere at once, the author uses GitHub, Settings, Applications, Authorized
GitHub Apps, MACE Authoring, Revoke, or uninstalls the app from their
repositories (Settings, Applications, Installed GitHub Apps).

**For the maintainer:** every site on `lightningwhite.github.io` shares one
origin's browser storage, so another project page there could read MACE's
saved token; serving MACE from a custom domain would isolate it.

## If something goes wrong

- *Panel does not appear:* a variable is missing, or the build predates them.
  Re-run the Pages workflow.
- *"Couldn't finish signing in":* the Worker refused. Open its logs in
  Cloudflare (`npx wrangler tail`); usual causes are a wrong secret, or the
  page's origin not matching `ALLOWED_ORIGIN`.
- *Callback URL error from GitHub:* see Part 1 step 5.
- *Rotating the secret:* generate a new one on the app's page, run
  `npx wrangler secret put GITHUB_CLIENT_SECRET`, delete the old one. No
  redeploy of the site.
