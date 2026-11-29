/**
 * A game opened from a link: fetch it, hand it to the engine, then play it.
 *
 * Everything that can go wrong between the address bar and the first frame
 * ends on a screen here that says what, in words — a link that is not a link,
 * a file that is not there, a game that does not validate, a library this
 * copy of MACE lacks, a network that is down. None of those is a crash, and
 * none of them leaves a half-loaded game behind.
 *
 * The engine always runs in this tab for a linked game, even where a session
 * service is also answering: that service holds the games it was started with
 * and has no door for one somebody else wrote.
 */

import { useEffect, useRef, useState } from "react";

import { App } from "./App";
import { type Hosting, type Progress, local } from "./local/engine";
import type { Service } from "./api";
import type { GameSummary } from "./protocol";
import { type GameLink, LinkError, download, downloadPublished, rawBase } from "./remote";

/** What a linked game is being opened with, once it has been. */
export interface Linked {
  service: Service;
  game: GameSummary;
  link: GameLink;
}

type State =
  | { phase: "loading"; step: string }
  | { phase: "failed"; error: LinkError }
  | { phase: "ready"; linked: Linked };

/** A screen that says why the link did not open, and what to do next. */
export function LinkProblem({
  error,
  link,
  onRetry,
}: {
  error: LinkError;
  link?: GameLink;
  onRetry?: () => void;
}) {
  const lines = error.message.split("\n").filter((line) => line.trim() !== "");
  const [first, ...more] = lines;
  const title =
    error.kind === "game"
      ? "This game will not open"
      : error.kind === "invalid"
        ? "That is not a game link"
        : "Could not get that game";
  return (
    <main className="opening">
      <header className="opening-lead">
        <h1>MACE</h1>
        <p className="dim tagline">Modular Adventure Creation Engine</p>
      </header>
      <section className="link-problem" role="alert">
        <h2>{title}</h2>
        <p className="trouble">{first === undefined ? "" : first.charAt(0).toUpperCase() + first.slice(1)}</p>
        {more.length > 0 && (
          <ul>
            {more.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        )}
        {link !== undefined && (
          <p className="dim">
            It was looking in{" "}
            <a href={link.repoUrl} target="_blank" rel="noopener noreferrer">
              github.com/{link.owner}/{link.repo}
            </a>
            .
          </p>
        )}
        <div className="row">
          {onRetry !== undefined && (
            <button type="button" className="primary" onClick={onRetry}>
              Try again
            </button>
          )}
          <a className="button" href={window.location.pathname}>
            Play the games that come with MACE
          </a>
        </div>
      </section>
    </main>
  );
}

export function Linking({
  link,
  base,
  fetcher,
}: {
  link: GameLink;
  /** Where raw files are read from; defaults to what the page's address allows. */
  base?: string;
  fetcher?: typeof fetch;
}) {
  const [state, setState] = useState<State>({ phase: "loading", step: "Fetching the game…" });
  const [attempt, setAttempt] = useState(0);
  // One engine for the life of the page: a retry should not start Python again.
  const engine = useRef<(Service & Hosting) | null>(null);
  const progress = useRef<(step: Progress) => void>(() => undefined);
  progress.current = (step) => {
    if (step !== null)
      setState((now) => (now.phase === "loading" ? { phase: "loading", step } : now));
  };

  useEffect(() => {
    let live = true;
    setState({ phase: "loading", step: "Fetching the game…" });
    engine.current ??= local((step) => progress.current(step));
    const service = engine.current;
    (async () => {
      const from = base ?? rawBase(window.location);
      const got =
        link.kind === "published"
          ? await downloadPublished(link, from, fetcher)
          : await download(link, from, fetcher);
      setState({ phase: "loading", step: "Opening the game…" });
      try {
        const game =
          !Array.isArray(got)
            ? await service.addGame(link.dir, got)
            : await service.addGameFiles(link.dir, got);
        if (live) setState({ phase: "ready", linked: { service, game, link } });
      } catch (error) {
        throw new LinkError(error instanceof Error ? error.message : String(error), "game");
      }
    })().catch((error: unknown) => {
      if (!live) return;
      setState({
        phase: "failed",
        error:
          error instanceof LinkError
            ? error
            : new LinkError(error instanceof Error ? error.message : String(error), "game"),
      });
    });
    return () => {
      live = false;
    };
  }, [link, base, fetcher, attempt]);

  if (state.phase === "failed") {
    return (
      <LinkProblem
        error={state.error}
        link={link}
        {...(state.error.kind === "network" || state.error.kind === "http"
          ? { onRetry: () => setAttempt((n) => n + 1) }
          : {})}
      />
    );
  }
  if (state.phase === "loading") {
    return (
      <main className="opening">
        <header className="opening-lead">
          <h1>MACE</h1>
          <p className="dim tagline">Modular Adventure Creation Engine</p>
        </header>
        <p className="progress" role="status">
          {state.step}
        </p>
        <p className="dim">
          From github.com/{link.owner}/{link.repo}.
        </p>
      </main>
    );
  }
  return <App linked={state.linked} />;
}
