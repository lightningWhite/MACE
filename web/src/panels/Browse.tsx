/**
 * The noticeboard: games to play that are not yet yours.
 *
 * Two shelves. *Featured* is what shipped in this copy of MACE, which is to
 * say the gallery, as the engine lists it. *By an author* reads one person's
 * `mace-games/games.json` from GitHub and offers what they have published.
 * Choosing a featured game hands it back to the main menu to start as ever;
 * choosing an author's game goes to its play link, so there is one road from
 * a stranger's repo to a first frame and it is the one in `Linked.tsx`.
 *
 * No rules live here. Everything shown was given by the engine or fetched
 * from the author's repo, and the fetched text is untrusted: it is rendered
 * as text and never as markup, and never becomes anything but a link whose id
 * `remote.ts` has already checked.
 */

import { type FormEvent, useState } from "react";

import type { GameSummary } from "../protocol";
import { type IndexedGame, LinkError, browseAuthor, parseAuthor, rawBase } from "../remote";

type Shelf =
  | { phase: "idle" }
  | { phase: "looking"; owner: string }
  | { phase: "found"; owner: string; games: IndexedGame[] }
  | { phase: "failed"; message: string };

export function Browse({
  games,
  onPick,
  onBack,
  base,
  fetcher,
}: {
  /** What this copy of MACE ships, already listed by the engine. */
  games: GameSummary[];
  /** Start one of those: the main menu takes it from here. */
  onPick: (id: string) => void;
  onBack: () => void;
  /** Where raw files are read from; defaults to what the page's address allows. */
  base?: string;
  fetcher?: typeof fetch;
}) {
  const [typed, setTyped] = useState("");
  const [shelf, setShelf] = useState<Shelf>({ phase: "idle" });

  async function look(event: FormEvent): Promise<void> {
    event.preventDefault();
    let owner: string;
    try {
      owner = parseAuthor(typed);
    } catch (error) {
      setShelf({ phase: "failed", message: (error as Error).message });
      return;
    }
    setShelf({ phase: "looking", owner });
    try {
      const found = await browseAuthor(owner, base ?? rawBase(window.location), fetcher);
      setShelf({ phase: "found", owner, games: found });
    } catch (error) {
      setShelf({
        phase: "failed",
        message:
          error instanceof LinkError
            ? error.message
            : "Something went wrong reading that list. Try again in a moment.",
      });
    }
  }

  return (
    <main className="opening browse">
      <header className="opening-lead">
        <h1>MACE</h1>
        <p className="dim tagline">Modular Adventure Creation Engine</p>
      </header>

      <button type="button" className="link-button" onClick={onBack}>
        ‹ Back to the menu
      </button>

      <section aria-labelledby="featured-title">
        <h2 id="featured-title">Featured</h2>
        <p className="dim aside">The worlds that travel with MACE, ready when you are.</p>
        {games.length === 0 ? (
          <p className="empty">The shelf is bare. Nothing ships with this copy.</p>
        ) : (
          <ul className="games">
            {games.map((game) => (
              <li key={game.id}>
                <button type="button" className="game" onClick={() => onPick(game.id)}>
                  <span className="game-name">{game.name}</span>
                  {game.description !== null && (
                    <span className="game-blurb">{game.description}</span>
                  )}
                  <span className="game-blurb">v{game.version}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="author-title">
        <h2 id="author-title">Games by an author</h2>
        <p className="dim aside">
          Everyone who publishes from the wizard keeps their games in a repository of their own
          called <code>mace-games</code>. Name a GitHub user and see what they have made. Their
          games are not reviewed by MACE.
        </p>
        <form className="author-lookup" onSubmit={(event) => void look(event)}>
          <label>
            GitHub username
            <input
              type="text"
              value={typed}
              placeholder="ada"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              onChange={(event) => setTyped(event.target.value)}
            />
          </label>
          <button
            type="submit"
            className="primary"
            disabled={typed.trim() === "" || shelf.phase === "looking"}
          >
            Look
          </button>
        </form>

        {shelf.phase === "looking" && (
          <p className="progress" role="status">
            Asking GitHub what {shelf.owner} has been up to…
          </p>
        )}
        {shelf.phase === "failed" && (
          <p className="trouble" role="alert">
            {shelf.message}
          </p>
        )}
        {shelf.phase === "found" &&
          (shelf.games.length === 0 ? (
            <p className="empty">{shelf.owner} has a list, but nothing is on it yet.</p>
          ) : (
            <>
              <p className="dim aside">
                {shelf.games.length === 1 ? "One game" : `${shelf.games.length} games`} from{" "}
                <a
                  href={`https://github.com/${shelf.owner}/mace-games`}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  github.com/{shelf.owner}/mace-games
                </a>
                .
              </p>
              <ul className="games">
                {shelf.games.map((game) => (
                  <li key={game.id}>
                    <a className="game" href={game.href}>
                      <span className="game-name">{game.name}</span>
                      {game.description !== null && (
                        <span className="game-blurb">{game.description}</span>
                      )}
                      {game.version !== "" && <span className="game-blurb">v{game.version}</span>}
                    </a>
                  </li>
                ))}
              </ul>
            </>
          ))}
      </section>
    </main>
  );
}
