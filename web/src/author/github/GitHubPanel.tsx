/**
 * Your backup on GitHub: sign in, save, bring changes in, open, publish.
 *
 * Draws nothing at all unless the build has been given a GitHub App and a
 * sign-in Worker (`config.ts`), so until the owner has done
 * `docs/github-setup.md` the author client is exactly what it was. The words
 * "repository", "commit" and "branch" stay out of what the author reads: it
 * says *your backup on GitHub* and *your published games*.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import * as api from "../api";
import { StudioError } from "../api";
import type { Frame } from "../protocol";
import {
  SignInError,
  createRepoUrl,
  finishSignInIfReturning,
  forgetToken,
  isShared,
  loadToken,
  startInstall,
  startSignIn,
} from "./auth";
import { readAutoSaveSetting, statusText, useAutoSave, writeAutoSaveSetting } from "./autosave";
import { GitHub, GitHubError, TokenError, type Repo } from "./client";
import {
  GAMES_REPO,
  PROJECTS_REPO,
  githubConfig,
  githubHosts,
  type GitHubConfig,
} from "./config";
import {
  Conflict,
  NothingThere,
  Stale,
  listGames,
  movedOnGitHub,
  publish,
  pull,
  readSynced,
  save,
  writeSynced,
} from "./sync";
import { submissionUrl, type Submission } from "./submit";

/** The wizard calls the panel makes; swapped for fakes in tests. */
export type Author = Pick<typeof api, "projectFiles" | "sendFiles" | "publishedFiles">;

interface Props {
  /** The open game's id, or null where nothing is open yet. */
  pack: string | null;
  /** The wizard answered with a frame: files came in. */
  onFrame: (frame: Frame) => void;
  /** A game was brought in from GitHub and is now the open one. */
  onOpened: (frame: Frame) => void;
  /** For tests: the build configuration, `null` meaning "not set up". */
  config?: GitHubConfig | null;
  author?: Author;
  fetcher?: typeof fetch;
  /** How to leave for GitHub's own pages; the browser's by default. */
  go?: (url: string) => void;
  /** How to open a page in a new tab; `window.open` by default. */
  open?: (url: string) => void;
  /** Bumped by the studio on every successful wizard Save: auto-save's cue. */
  saves?: number;
  /** Outside changes or a clash wait for the author; auto-save holds off. */
  blocked?: boolean;
}

type Phase = "out" | "checking" | "setup" | "ready";

interface Account {
  login: string;
  repo: Repo | null;
}

type Note =
  | { kind: "ok" | "error"; text: string; link?: { href: string; label: string } }
  | { kind: "stale"; conflicts: string[]; raced: boolean }
  | { kind: "conflict"; paths: string[] };

export function GitHubPanel({ config, ...rest }: Props) {
  // One object for the life of the panel: a new one on every render would
  // re-run the sign-in effect, and look at GitHub again, each time.
  const here = useMemo(() => (config === undefined ? githubConfig() : config), [config]);
  if (here === null) return null;
  return <Connected config={here} {...rest} />;
}

function Connected({
  config,
  pack,
  onFrame,
  onOpened,
  author = api,
  fetcher,
  go,
  open = (url) => void window.open(url, "_blank", "noopener,noreferrer"),
  saves = 0,
  blocked = false,
}: Props & { config: GitHubConfig }) {
  const hosts = useMemo(() => githubHosts(window.location), []);
  const [token, setToken] = useState<string | null>(() => loadToken());
  const [phase, setPhase] = useState<Phase>(token === null ? "out" : "checking");
  const [account, setAccount] = useState<Account | null>(null);
  const [note, setNote] = useState<Note | null>(null);
  const [working, setWorking] = useState(false);
  const [games, setGames] = useState<string[] | null>(null);
  const [needsGames, setNeedsGames] = useState(false);
  const [shared, setShared] = useState(false);
  const [playLink, setPlayLink] = useState<{ id: string; url: string; submission: Submission } | null>(null);
  const [autoOn, setAutoOn] = useState(readAutoSaveSetting);
  const [now, setNow] = useState(() => Date.now());

  const client = useCallback(
    (tok: string) => new GitHub(tok, hosts, fetcher),
    [hosts, fetcher],
  );

  const signedOut = useCallback((text: string) => {
    forgetToken();
    setToken(null);
    setAccount(null);
    setGames(null);
    setNeedsGames(false);
    setPlayLink(null);
    setPhase("out");
    setNote({ kind: "error", text });
  }, []);

  /** The author's own choice: say so plainly, not as an error. */
  const signOut = () => {
    forgetToken();
    setToken(null);
    setAccount(null);
    setGames(null);
    setNeedsGames(false);
    setPlayLink(null);
    setPhase("out");
    setNote({ kind: "ok", text: "Signed out of GitHub on this device." });
  };

  const look = useCallback(
    async (tok: string) => {
      setPhase("checking");
      try {
        const gh = client(tok);
        const login = await gh.login();
        const repo = await gh.repo(login, PROJECTS_REPO);
        setAccount({ login, repo });
        setPhase(repo === null ? "setup" : "ready");
      } catch (error) {
        if (error instanceof TokenError) {
          signedOut("Your GitHub sign-in ran out. Please sign in again.");
        } else {
          setPhase("out");
          setNote({ kind: "error", text: wording(error) });
        }
      }
    },
    [client, signedOut],
  );

  // Coming back from GitHub, or already signed in on this device.
  useEffect(() => {
    let live = true;
    void (async () => {
      let found = loadToken();
      try {
        const back = await finishSignInIfReturning(config);
        if (back !== null) found = back.token;
      } catch (error) {
        if (live) {
          setNote({
            kind: "error",
            text: error instanceof SignInError ? error.message : wording(error),
          });
        }
      }
      if (!live) return;
      setToken(found);
      if (found === null) setPhase("out");
      else await look(found);
    })();
    return () => {
      live = false;
    };
  }, [config, look]);

  /** Run one action: busy while it runs, and every way it can end said plainly. */
  async function act(work: (gh: GitHub, repo: Repo) => Promise<void>) {
    if (token === null || account?.repo == null) return;
    setWorking(true);
    setNote(null);
    try {
      await work(client(token), account.repo);
    } catch (error) {
      if (error instanceof TokenError) {
        signedOut("Your GitHub sign-in ran out. Please sign in again.");
      } else if (error instanceof Stale) {
        setNote({ kind: "stale", conflicts: error.conflicts, raced: error.changed.length === 0 });
      } else if (error instanceof Conflict) {
        setNote({ kind: "conflict", paths: error.paths });
      } else {
        setNote({ kind: "error", text: wording(error) });
      }
    } finally {
      setWorking(false);
    }
  }

  // Auto-save only for a game already on GitHub: the first Save to GitHub is
  // the author's own choice to put it there.
  const repoNow = account?.repo ?? null;
  const onGitHub = repoNow !== null && pack !== null && readSynced(repoNow, pack) !== null;
  const auto = useAutoSave({
    active: autoOn && phase === "ready" && token !== null && onGitHub,
    saves,
    blocked,
    game: pack,
    onToken: () => signedOut("Your GitHub sign-in ran out. Please sign in again."),
    push: async () => {
      if (token === null || repoNow === null || pack === null) return;
      // What is saved (on disk), never what is still being typed.
      const { files } = await author.projectFiles(false);
      const done = await save(client(token), repoNow, pack, files, readSynced(repoNow, pack));
      writeSynced(repoNow, pack, done.synced);
      // The last manual save's "Saved to your backup (2 files)" is out of
      // date once auto-save has pushed something newer.
      setNote((current) => (current?.kind === "ok" ? null : current));
    },
    check: async () => {
      if (token === null || repoNow === null || pack === null) return false;
      return movedOnGitHub(client(token), repoNow, pack, readSynced(repoNow, pack));
    },
  });
  const autoStatus = auto.status;

  // The "2 min ago" moves on by itself.
  useEffect(() => {
    if (autoStatus.kind !== "saved") return undefined;
    setNow(Date.now());
    const tick = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(tick);
  }, [autoStatus.kind]);

  const chooseAuto = (on: boolean) => {
    setAutoOn(on);
    writeAutoSaveSetting(on);
  };

  const saveNow = (overwrite = false) =>
    act(async (gh, repo) => {
      if (pack === null) return;
      const { files } = await author.projectFiles(true);
      let done;
      try {
        done = await save(gh, repo, pack, files, readSynced(repo, pack), overwrite);
      } catch (error) {
        if (error instanceof Stale) auto.hold();
        throw error;
      }
      writeSynced(repo, pack, done.synced);
      auto.saved();
      setNote({
        kind: "ok",
        text:
          done.outcome === "nothing"
            ? "Your backup on GitHub already has everything."
            : `Saved to your backup on GitHub (${done.changed} file${done.changed === 1 ? "" : "s"}).`,
      });
    });

  const pullNow = (useTheirs = false) =>
    act(async (gh, repo) => {
      if (pack === null) return;
      // What is on disk, not what is being typed: the wizard protects unsaved
      // edits itself, with a question for anything changed on both sides.
      const { files } = await author.projectFiles(false);
      const plan = await pull(gh, repo, pack, files, readSynced(repo, pack), useTheirs);
      if (plan.files.length === 0 && plan.deleted.length === 0) {
        writeSynced(repo, pack, plan.synced);
        auto.release();
        setNote({ kind: "ok", text: "Nothing new on GitHub." });
        return;
      }
      const frame = await author.sendFiles(plan.files, plan.deleted);
      writeSynced(repo, pack, plan.synced);
      auto.release();
      onFrame(frame);
      const count = plan.files.length + plan.deleted.length;
      const review = frame.desk.toReview ?? 0;
      setNote({
        kind: "ok",
        text:
          `Brought in ${count} file${count === 1 ? "" : "s"} from GitHub. ` +
          (review === 0 ? "" : `${review} change${review === 1 ? "" : "s"} to review.`),
      });
    });

  const openList = () =>
    act(async (gh, repo) => {
      const found = await listGames(gh, repo);
      setGames(found);
      if (found.length === 0) setNote({ kind: "ok", text: "No games in your backup on GitHub yet." });
    });

  const openOne = (id: string) =>
    act(async (gh, repo) => {
      const plan = await pull(gh, repo, id, [], null);
      try {
        const frame = await author.sendFiles(plan.files, [], id);
        writeSynced(repo, id, plan.synced);
        setGames(null);
        onOpened(frame);
      } catch (error) {
        if (error instanceof StudioError && error.status === 409) {
          throw new GitHubError(
            `\`${id}\` is already in this browser. Open it with Switch game, then press Bring in changes.`,
            409,
          );
        }
        throw error;
      }
    });

  const publishNow = () =>
    act(async (gh) => {
      if (account === null) return;
      const repo = await gh.repo(account.login, GAMES_REPO);
      if (repo === null) {
        setNeedsGames(true);
        return;
      }
      if (repo.private) {
        setNote({
          kind: "error",
          text: `Your ${GAMES_REPO} is private, so nobody could play from it. Make it public on GitHub, then publish again.`,
        });
        return;
      }
      setNeedsGames(false);
      setPlayLink(null);
      const done = await publish(gh, repo, (existing) => author.publishedFiles(existing));
      setNote({
        kind: "ok",
        text:
          done.outcome === "nothing"
            ? "Your published games already have this version."
            : `Published ${done.published.manifest.name}.`,
        link: { href: repo.url, label: "See your published games" },
      });
      setPlayLink({
        id: done.published.id,
        url: playUrl(repo.owner, done.published.id),
        // `synced.commit` holds this version whether or not this publish made a
        // new commit, so the submission names exactly what is playable now.
        submission: {
          title: done.published.manifest.name,
          repo: `${repo.owner}/${GAMES_REPO}`,
          path: done.published.id,
          commit: done.synced.commit,
        },
      });
    });

  if (phase === "checking" && token !== null && account === null) {
    return (
      <section className="github-panel" aria-label="GitHub">
        <p className="dim" role="status">
          Looking for your backup on GitHub…{" "}
          <button type="button" className="link-button" onClick={signOut}>
            Sign out
          </button>
        </p>
      </section>
    );
  }

  const failure = note?.kind === "error" ? note : null;
  return (
    <section className="github-panel" aria-label="GitHub">
      <h3>Your backup on GitHub</h3>

      {phase === "out" ? (
        <>
          <p className="dim">
            Keep your games safe in your own GitHub account, and pick them up on any device.
          </p>
          <div className="github-buttons">
            <button type="button" onClick={() => void startSignIn(config, hosts, go, undefined, shared)}>
              Sign in with GitHub
            </button>
          </div>
          <label className="github-shared">
            <input type="checkbox" checked={shared} onChange={(event) => setShared(event.target.checked)} />{" "}
            This is a shared computer — forget me when I close the tab
          </label>
        </>
      ) : null}

      {phase === "setup" && account !== null ? (
        <>
          <SignedIn login={account.login} onOut={signOut} />
          <p>MACE cannot see your backup yet. Two steps, once:</p>
          <ol className="github-steps">
            <li>
              <a href={createRepoUrl(hosts, PROJECTS_REPO, true)} target="_blank" rel="noopener noreferrer">
                Create your backup on GitHub
              </a>{" "}
              <span className="dim">(it is private; just press Create)</span>
            </li>
            <li>
              <button type="button" className="link-button" onClick={() => startInstall(config, hosts, go)}>
                Let MACE use it
              </button>{" "}
              <span className="dim">(choose “Only select repositories” and pick {PROJECTS_REPO})</span>
            </li>
          </ol>
          <div className="github-buttons">
            <button type="button" disabled={working} onClick={() => token !== null && void look(token)}>
              Check again
            </button>
          </div>
        </>
      ) : null}

      {phase === "ready" && account !== null ? (
        <>
          <SignedIn login={account.login} onOut={signOut} />
          <div className="github-buttons">
            <button
              type="button"
              disabled={working || pack === null || autoStatus.kind === "saving"}
              onClick={() => void saveNow()}
            >
              Save to GitHub
            </button>
            <button
              type="button"
              className="quiet"
              disabled={working || pack === null}
              onClick={() => void pullNow()}
            >
              Bring in changes
            </button>
            <button type="button" className="quiet" disabled={working} onClick={() => void openList()}>
              Open from GitHub
            </button>
            <button
              type="button"
              className="quiet"
              disabled={working || pack === null}
              title="Copy this game, without your notes, to your public games"
              onClick={() => void publishNow()}
            >
              Publish
            </button>
          </div>
          {pack !== null ? (
            <label className="github-autosave-setting">
              <input type="checkbox" checked={autoOn} onChange={(event) => chooseAuto(event.target.checked)} />{" "}
              Save to GitHub automatically
            </label>
          ) : null}
          {autoOn && pack !== null ? (
            onGitHub ? (
              <p className="github-autosave dim" role="status">
                {statusText(autoStatus, now)}
              </p>
            ) : (
              <p className="github-autosave dim" role="status">
                Press Save to GitHub once; after that, saves here go to GitHub by themselves.
              </p>
            )
          ) : null}
          {autoStatus.kind === "waiting" && note?.kind !== "stale" ? (
            <div className="github-stale" role="alert">
              <p>
                Your backup on GitHub has newer changes to this game (from another device, or Claude Code).
                Automatic saving is paused so nothing is overwritten. Bring them in to carry on.
              </p>
              <button type="button" disabled={working} onClick={() => void pullNow()}>
                Bring in their changes
              </button>
            </div>
          ) : null}
        </>
      ) : null}

      {games === null || games.length === 0 ? null : (
        <ul className="github-games" aria-label="Games in your backup">
          {games.map((id) => (
            <li key={id}>
              <span>{id}</span>{" "}
              <button type="button" className="link-button" disabled={working} onClick={() => void openOne(id)}>
                Open {id}
              </button>
            </li>
          ))}
        </ul>
      )}

      {needsGames && account !== null ? (
        <div className="github-games-setup" role="note">
          <p>
            Publishing needs a public place for your games, once. Two steps:
          </p>
          <ol className="github-steps">
            <li>
              <a href={createRepoUrl(hosts, GAMES_REPO, false)} target="_blank" rel="noopener noreferrer">
                Create your published games on GitHub
              </a>{" "}
              <span className="dim">(it is public; just press Create)</span>
            </li>
            <li>
              <button type="button" className="link-button" onClick={() => startInstall(config, hosts, go)}>
                Let MACE use it
              </button>{" "}
              <span className="dim">(add {GAMES_REPO} to the repositories MACE can see)</span>
            </li>
          </ol>
          <button type="button" disabled={working} onClick={() => void publishNow()}>
            Publish again
          </button>
        </div>
      ) : null}

      {playLink !== null && playLink.id === pack ? (
        <>
          <PlayLink url={playLink.url} />
          <SubmitToGallery
            url={submissionUrl(hosts.web, config.galleryRepo, playLink.submission)}
            onOpen={open}
          />
        </>
      ) : null}

      {note === null ? null : note.kind === "ok" ? (
        <p className="studio-saved" role="status">
          {note.text}{" "}
          {note.link === undefined ? null : (
            <a href={note.link.href} target="_blank" rel="noopener noreferrer">
              {note.link.label}
            </a>
          )}
        </p>
      ) : null}
      {failure === null ? null : (
        <p className="studio-failure" role="alert">
          {failure.text}
        </p>
      )}
      {note?.kind === "stale" ? (
        <div className="github-stale" role="alert">
          <p>
            {note.raced
              ? "Your backup on GitHub changed while saving, so nothing was saved."
              : "Your backup on GitHub has newer changes to this game (from another device, or Claude Code), so nothing was saved."}{" "}
            Bring them in first, then save again.
          </p>
          <button type="button" disabled={working} onClick={() => void pullNow()}>
            Bring in their changes
          </button>
        </div>
      ) : null}
      {note?.kind === "conflict" ? (
        <div className="github-stale" role="alert">
          <p>
            These files were changed here and on GitHub, so MACE will not choose for you:
          </p>
          <ul>
            {note.paths.map((one) => (
              <li key={one}>{one}</li>
            ))}
          </ul>
          <div className="github-buttons">
            <button type="button" disabled={working} onClick={() => void pullNow(true)}>
              Use GitHub’s version
            </button>
            <button type="button" className="quiet" disabled={working} onClick={() => void saveNow(true)}>
              Keep mine and replace GitHub’s
            </button>
          </div>
        </div>
      ) : null}
    </section>
  );
}

/** The short link that plays a published game, for anyone. */
export function playUrl(owner: string, id: string, page: Pick<Location, "origin" | "pathname"> = location): string {
  return `${page.origin}${page.pathname}?game=github:${owner}/${GAMES_REPO}/${id}`;
}

/** The way into the gallery, with what will happen said first. */
function SubmitToGallery({ url, onOpen }: { url: string; onOpen: (url: string) => void }) {
  return (
    <div className="github-submit">
      <button type="button" onClick={() => onOpen(url)}>
        Submit to the gallery
      </button>{" "}
      <span className="dim">
        A maintainer looks at it, an automatic check plays it, and if it passes it's added to the gallery. Your
        game is already playable from your link either way.
      </span>
    </div>
  );
}

/** The play link, to read and to copy. */
function PlayLink({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
    } catch {
      // No clipboard here: the box is selectable, so the person can copy by hand.
      setCopied(false);
    }
  };
  return (
    <div className="github-playlink">
      <label>
        Anyone can play this game from this link:{" "}
        <input
          type="text"
          readOnly
          value={url}
          onFocus={(event) => event.currentTarget.select()}
          aria-label="Play link"
        />
      </label>{" "}
      <button type="button" className="quiet" onClick={() => void copy()}>
        {copied ? "Copied" : "Copy link"}
      </button>
    </div>
  );
}

/** Who is signed in, always in view, with the way out. */
function SignedIn({ login, onOut }: { login: string; onOut: () => void }) {
  return (
    <p className="github-signed-in">
      Signed in to GitHub as <strong>{login}</strong>
      {isShared() ? <span className="dim"> (this tab only)</span> : null}.{" "}
      <button type="button" className="link-button" onClick={onOut}>
        Sign out
      </button>
    </p>
  );
}

/** What went wrong, in words an author can act on. */
function wording(error: unknown): string {
  if (error instanceof NothingThere) {
    return "Your backup on GitHub has nothing for this game yet. Save to GitHub first.";
  }
  if (error instanceof StudioError || error instanceof GitHubError || error instanceof SignInError) {
    return error.message;
  }
  return "Something went wrong talking to GitHub.";
}
