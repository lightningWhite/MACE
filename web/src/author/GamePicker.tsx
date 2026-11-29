/**
 * Which game to author, before there is a task list to show.
 *
 * `mace dev` opens with nothing picked — which game to work on is a browser
 * decision now, not a command-line argument. This is that choice: every
 * authorable game pack, plus a form for a new one, drawn with the same list
 * styling the play side's own chooser uses (`../panels/Opening.tsx`), since
 * it is the same kind of decision for a different purpose.
 */

import { useEffect, useRef, useState } from "react";
import { frontEndHref } from "../frontEnds";

import * as api from "./api";
import { StudioError } from "./api";
import { upload } from "./files";
import { Kept } from "./Kept";
import type { ReactNode } from "react";
import type { AuthorableGame, Clash, Frame } from "./protocol";

/** A zip the author handed over whose id is already taken, waiting on a word. */
interface Waiting {
  kind: "import" | "restore";
  data: string;
  id: string;
  name: string;
}

export function GamePicker({
  onOpened,
  onCancel,
  github = null,
}: {
  /** Called once a pack is open, with its first frame. */
  onOpened: (frame: Frame) => void;
  /** Omitted when there is nothing to go back to yet — the very first pack. */
  onCancel?: () => void;
  /** Where the GitHub panel goes, when the build has one. */
  github?: ReactNode;
}) {
  const [games, setGames] = useState<AuthorableGame[] | null>(null);
  const [examples, setExamples] = useState<AuthorableGame[]>([]);
  const [libraries, setLibraries] = useState<AuthorableGame[]>([]);
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);
  // Set only when the last attempt failed because the pack open now has
  // unsaved edits — the one refusal a picker can do something about, by
  // retrying the same call with `discard` this time.
  const [discardable, setDiscardable] = useState<(() => void) | null>(null);
  // A shared pack or a backup whose id is taken: nothing is written until the
  // author says replace or keep both, so there is always a way out.
  const [waiting, setWaiting] = useState<Waiting | null>(null);
  const sharedInput = useRef<HTMLInputElement>(null);
  const backupInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    void api
      .games()
      .then(({ games: found, examples: shipped }) => {
        setGames(found);
        setExamples(shipped ?? []);
      })
      .catch((error: unknown) =>
        setFailure(
          error instanceof StudioError ? error.message : "could not list games",
        ),
      );
    // A missing dependency directory just means a new game has nothing to
    // depend on — not fatal to the rest of the picker.
    void api
      .libraries()
      .then(({ libraries: found }) => setLibraries(found))
      .catch(() => undefined);
  }, []);

  /**
   * Run one attempt to open or create a pack.
   *
   * @param reply - the call already in flight.
   * @param onDirty - the same call, asked again with `discard: true`. Kept
   *   only when `reply` was refused for exactly that reason, so the picker
   *   can offer "lose them and switch anyway" instead of leaving an author
   *   stuck re-reading a message that does not say what to do about it.
   */
  function settle(reply: Promise<Frame>, onDirty?: () => void): void {
    setBusy(true);
    setFailure(null);
    setDiscardable(null);
    reply
      .then(onOpened)
      .catch((error: unknown) => {
        const message = error instanceof StudioError ? error.message : "that did not work";
        setFailure(message);
        if (onDirty !== undefined && message.includes("unsaved changes")) {
          setDiscardable(() => onDirty);
        }
      })
      .finally(() => setBusy(false));
  }

  /**
   * Hand a zip to the wizard, and open what comes out of it.
   *
   * @param kind - a shared pack (`import`) or a project backup (`restore`).
   * @param data - the zip, base64.
   * @param clash - what to do if the id is taken; absent asks.
   */
  function receive(kind: Waiting["kind"], data: string, clash?: Clash): void {
    setBusy(true);
    setFailure(null);
    setDiscardable(null);
    setWaiting(null);
    const send = kind === "import" ? api.importShared : api.restoreProject;
    send(data, clash)
      .then((handed) => {
        if (handed.done) {
          const id = handed.id;
          settle(api.openGame(id), () => settle(api.openGame(id, true)));
          return;
        }
        setWaiting({ kind, data, id: handed.conflict, name: handed.name });
        setBusy(false);
      })
      .catch((error: unknown) => {
        setFailure(
          error instanceof StudioError ? error.message : "that did not open",
        );
        setBusy(false);
      });
  }

  function chosen(kind: Waiting["kind"], file: File | undefined): void {
    if (file === undefined) return;
    upload(file)
      .then((data) => receive(kind, data))
      .catch(() => setFailure("could not read that file"));
  }

  return (
    <main className="studio">
      <h1>Which game?</h1>
      <p>
        <a className="front-end-link" href={frontEndHref("play")}>
          ‹ Play games instead
        </a>
      </p>
      <Kept />
      {github}
      {failure === null ? null : (
        <p className="studio-failure" role="alert">
          {failure}
        </p>
      )}
      {discardable === null ? null : (
        <button type="button" className="link-button" disabled={busy} onClick={discardable}>
          Discard those changes and switch anyway
        </button>
      )}

      {games === null ? (
        <p className="empty">Looking…</p>
      ) : games.length === 0 ? (
        <p className="empty">Nothing here yet — start the first one below.</p>
      ) : (
        <ul className="games">
          {games.map((game) => (
            <li key={game.id}>
              <button
                type="button"
                className="game"
                disabled={busy}
                onClick={() =>
                  settle(api.openGame(game.id), () => settle(api.openGame(game.id, true)))
                }
              >
                <span className="game-name">{game.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}

      {examples.length > 0 && (
        <section className="examples" aria-labelledby="examples-heading">
          <h2 id="examples-heading">Start from a game MACE ships</h2>
          <p className="dim">
            Make your own copy to read, change or pull apart. The original stays as it is.
          </p>
          <ul className="games">
            {examples.map((game) => (
              <li key={game.id}>
                <button
                  type="button"
                  className="game"
                  disabled={busy}
                  onClick={() =>
                    settle(api.copyExample(game.id), () =>
                      settle(api.copyExample(game.id, true)),
                    )
                  }
                >
                  <span className="game-name">Copy {game.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {creating ? (
        <NewGame
          libraries={libraries}
          busy={busy}
          onCreate={(name, requires) =>
            settle(api.newGame(name, requires), () => settle(api.newGame(name, requires, true)))
          }
          onCancel={() => setCreating(false)}
        />
      ) : (
        <button type="button" disabled={busy} onClick={() => setCreating(true)}>
          + start a new game
        </button>
      )}

      {waiting === null ? null : (
        <div className="make" role="alert">
          <p>
            <strong>{waiting.name}</strong> is already here. Replace it with this
            one, or keep both?
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => receive(waiting.kind, waiting.data, "replace")}
          >
            Replace it
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => receive(waiting.kind, waiting.data, "keepBoth")}
          >
            Keep both
          </button>
          <button type="button" disabled={busy} onClick={() => setWaiting(null)}>
            Never mind
          </button>
        </div>
      )}

      {/* The two ways in from outside: somebody's shared pack, and the author's
          own backup. Hidden inputs behind ordinary buttons, so the picker
          looks like the rest of the studio. */}
      <button
        type="button"
        disabled={busy}
        title="Open a pack somebody sent you"
        onClick={() => sharedInput.current?.click()}
      >
        Open a shared game
      </button>
      <button
        type="button"
        disabled={busy}
        title="Bring back a project you backed up, notes and all"
        onClick={() => backupInput.current?.click()}
      >
        Restore a backup
      </button>
      <input
        ref={sharedInput}
        type="file"
        accept=".zip,application/zip"
        hidden
        aria-label="A shared game, as a zip"
        onChange={(event) => {
          chosen("import", event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <input
        ref={backupInput}
        type="file"
        accept=".zip,application/zip"
        hidden
        aria-label="A backup, as a zip"
        onChange={(event) => {
          chosen("restore", event.target.files?.[0]);
          event.target.value = "";
        }}
      />

      {onCancel === undefined ? null : (
        <button type="button" disabled={busy} onClick={onCancel}>
          Never mind
        </button>
      )}
    </main>
  );
}

function NewGame({
  libraries,
  busy,
  onCreate,
  onCancel,
}: {
  libraries: AuthorableGame[];
  busy: boolean;
  onCreate: (name: string, requires: Record<string, string>) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState("");
  const [picked, setPicked] = useState<string[]>([]);

  return (
    <form
      className="make"
      onSubmit={(event) => {
        event.preventDefault();
        const trimmed = name.trim();
        if (trimmed === "") return;
        const requires: Record<string, string> = {};
        for (const id of picked) requires[id] = "^0.1";
        onCreate(trimmed, requires);
      }}
    >
      <label>
        Its name
        <input
          className="field-input"
          value={name}
          disabled={busy}
          onChange={(event) => setName(event.target.value)}
        />
      </label>

      {libraries.length === 0 ? null : (
        <fieldset>
          <legend>What does it build on?</legend>
          {libraries.map((library) => (
            <label key={library.id} className="field-check">
              <input
                type="checkbox"
                checked={picked.includes(library.id)}
                disabled={busy}
                onChange={() =>
                  setPicked((current) =>
                    current.includes(library.id)
                      ? current.filter((one) => one !== library.id)
                      : [...current, library.id],
                  )
                }
              />
              <span>{library.name}</span>
            </label>
          ))}
        </fieldset>
      )}

      <button type="submit" disabled={busy || name.trim() === ""}>
        Create
      </button>
      <button type="button" disabled={busy} onClick={onCancel}>
        Never mind
      </button>
    </form>
  );
}
