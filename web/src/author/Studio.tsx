/**
 * The wizard, in a browser.
 *
 * Three screens, and you can leave any of them — the same three the terminal
 * walks, because they come from the same projection:
 *
 *     the task list  →  a section  →  one object
 *
 * There is no model of the pack here. Every screen is `frame.screen`, which
 * the studio projected, and the header is `frame.desk`, which it recomputed.
 * The one thing this file decides is what to do when the wizard says no.
 *
 * Nothing blocks. A section can be left half-done, an object can be left with
 * one answer in it, and saving is explicit and always allowed — an author has
 * to be able to stop mid-thought.
 */

import { useCallback, useEffect, useState } from "react";

import { App } from "../App";
import * as api from "./api";
import { StudioError } from "./api";
import { CopyBrief } from "./CopyBrief";
import { Field } from "./Field";
import { MadeFrom } from "./madeFrom";
import { GamePicker } from "./GamePicker";
import { ImportChanges } from "./ImportChanges";
import { MapEditor } from "./MapEditor";
import { Outside } from "./Outside";
import { Playtest, playing } from "./Playtest";
import { Preview } from "./Preview";
import { Review } from "./Review";
import { SceneGraph } from "./SceneGraph";
import { StoryChart } from "./StoryChart";
import { StoryEditor } from "./StoryEditor";
import { download } from "./files";
import { Kept } from "./Kept";
import { GitHubPanel } from "./github/GitHubPanel";
import { Working, useWorking } from "./Working";
import { frontEndHref } from "../frontEnds";
import { useUnsavedWarning } from "./unsaved";
import {
  isObject,
  isOpen,
  isReview,
  isSection,
  isStory,
  type Frame,
  type NothingOpen,
  type ObjectScreen,
  type Problem,
  type GuideScreen,
  type PlanScreen,
  type SectionScreen,
  type StoryRow,
  type Task,
} from "./protocol";

/** `api.desk()`'s reply, narrowed to a real frame — or a clear refusal when
 * there somehow still isn't one, which `run`'s callers never expect. */
function opened(reply: Frame | NothingOpen): Frame {
  if (!isOpen(reply)) {
    throw new StudioError("no pack open — pick one first", 409);
  }
  return reply;
}

/** Which screen the client is showing, and what it takes to fetch it again. */
type Where =
  | { at: "desk" }
  | { at: "section"; section: string }
  | {
      at: "chart";
      /** References to mark, when opened from Review. */
      changed?: string[];
      via?: "review";
    }
  | { at: "story" }
  | { at: "review" }
  | { at: "import" }
  | {
      at: "object";
      collection: string;
      id: string | null;
      section: string | null;
      /** Opened from the chart or from Review, so back returns to it. */
      via?: "chart" | "review";
    };

const MARKS: Record<string, string> = {
  empty: "○",
  started: "◐",
  done: "✓",
};

/** What one member of a collection is called — `locations` reads as
 * `location`. Good enough for every collection this labels a list with
 * today; a plural English cannot derive this way would need its own entry
 * here, the same as `mace.content.library.SINGULAR` does on the Python side. */
function singular(collection: string): string {
  return collection.endsWith("s") ? collection.slice(0, -1) : collection;
}

/**
 * The wizard, and the game client beside it.
 *
 * When the wizard runs in this tab a playtest is played right here, on the
 * session the worker holds, and *Back to the wizard* returns to exactly the
 * screen the author left: the workshop stays mounted (only hidden) so nothing
 * it holds is lost, and the unsaved edits live in the worker besides.
 */
export function Studio() {
  const [playing, setPlaying] = useState<string | null>(null);
  const service = playing === null ? null : api.playingService();
  return (
    <>
      <div hidden={playing !== null}>
        <Workshop onPlay={setPlaying} />
      </div>
      {playing === null || service === null ? null : (
        <App
          playtest={playing}
          via={service}
          onBack={() => {
            setPlaying(null);
            window.scrollTo(0, 0);
          }}
        />
      )}
    </>
  );
}

function Workshop({ onPlay }: { onPlay: (session: string) => void }) {
  const [frame, setFrame] = useState<Frame | null>(null);
  const [where, setWhere] = useState<Where>({ at: "desk" });
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // True either at first load, before anything is open, or because the
  // author asked to switch games. `frame` is what tells the two apart —
  // there is something to cancel back to only once one has ever opened.
  const [picking, setPicking] = useState(false);
  const [saved, setSaved] = useState<string[] | null>(null);
  // Counts the wizard's successful Saves: the cue for saving to GitHub.
  const [saves, setSaves] = useState(0);
  const waking = useWorking();
  // The playtest form, open or not; `from` is a place it was asked to start.
  const [trying, setTrying] = useState<{ from: string | null } | null>(null);
  const [handed, setHanded] = useState<string | null>(null);
  // Files the wizard found changed on disk, said in one frame and kept here
  // until the author dismisses them. Collisions need no copy: every frame
  // repeats them until they are answered.
  const [noticed, setNoticed] = useState<string[]>([]);
  // Bumped on every answer, so the preview refetches. The wizard recompiles
  // on demand and never touches the disk, which is what makes a preview of
  // unsaved work true rather than approximately true.
  const [written, setWritten] = useState(0);
  // Closing the tab with edits the wizard has not written is the one way to
  // lose work without having done anything wrong.
  useUnsavedWarning((frame?.dirty.length ?? 0) > 0);

  /** Take in a frame, and note any files it says changed outside. */
  const take = useCallback((next: Frame) => {
    setFrame(next);
    const files = next.desk.reloaded?.files ?? [];
    if (files.length > 0) {
      setNoticed((held) => [...new Set([...held, ...files])]);
    }
  }, []);

  /**
   * Run one call and take in what came back.
   *
   * Every reply carries the desk, so the header is never stale and no screen
   * has to remember to refresh it. A refusal leaves the screen exactly where
   * it was: being told a name is taken should not lose the form.
   */
  /** A call that answers with something other than a frame (a list, a line):
   * its refusal is shown the same way, and nothing on screen is replaced. */
  const plain = useCallback(async <T,>(call: () => Promise<T>): Promise<T | null> => {
    try {
      return await call();
    } catch (error) {
      setFailure(
        error instanceof StudioError ? error.message : "something went wrong",
      );
      return null;
    }
  }, []);

  const run = useCallback(
    async (call: () => Promise<Frame>, next?: Where): Promise<Frame | null> => {
      setBusy(true);
      setFailure(null);
      try {
        const answered = await call();
        take(answered);
        if (next !== undefined) setWhere(next);
        return answered;
      } catch (error) {
        setFailure(
          error instanceof StudioError ? error.message : "something went wrong",
        );
        return null;
      } finally {
        setBusy(false);
      }
    },
    [take],
  );

  useEffect(() => {
    setBusy(true);
    setFailure(null);
    api
      .desk()
      .then((reply) => {
        if (isOpen(reply)) {
          take(reply);
        } else {
          setPicking(true);
        }
      })
      .catch((error: unknown) =>
        setFailure(error instanceof StudioError ? error.message : "something went wrong"),
      )
      .finally(() => setBusy(false));
  }, [take]);

  /** A game was opened, from the picker or brought in from GitHub. */
  const afterOpen = (next: Frame) => {
    take(next);
    setNoticed([]);
    setWhere({ at: "desk" });
    setPicking(false);
  };

  if (picking) {
    return (
      <GamePicker
        onOpened={afterOpen}
        github={<GitHubPanel pack={null} onFrame={take} onOpened={afterOpen} />}
        {...(frame === null ? {} : { onCancel: () => setPicking(false) })}
      />
    );
  }

  if (frame === null) {
    return (
      <main className="studio">
        {failure === null && waking !== null ? (
          <Working />
        ) : (
          <p className="empty">{failure ?? "Opening the pack…"}</p>
        )}
      </main>
    );
  }

  const screen = frame.screen;

  return (
    <main className={where.at === "chart" ? "studio studio-wide" : "studio"}>
      <Header
        frame={frame}
        busy={busy}
        onSave={() =>
          void run(async () => {
            const done = await api.save();
            setSaved(
              isSaved(done) ? done.screen.saved : [],
            );
            setSaves((n) => n + 1);
            return done;
          })
        }
        onPlaytest={() => setTrying((open) => (open === null ? { from: null } : null))}
        onSwitch={() => setPicking(true)}
        onExport={() => {
          setBusy(true);
          setFailure(null);
          setHanded(null);
          // In the tab there is no disk to name, so the zip comes back in the
          // reply and the browser saves it; against the service it is written
          // beside the pack, as it always was.
          const inline = api.whereAuthoring() === "local";
          api
            .exportPack(null, inline)
            .then((written) => {
              if (written.data !== undefined) {
                download(written.name ?? "pack.zip", written.data);
                setHanded(`Downloaded ${written.name ?? "the pack"}.`);
              } else {
                setHanded(`Wrote ${written.path ?? "the pack"}.`);
              }
            })
            .catch((error: unknown) =>
              setFailure(
                error instanceof StudioError
                  ? error.message
                  : "it would not export",
              ),
            )
            .finally(() => setBusy(false));
        }}
        onBackup={() => {
          setBusy(true);
          setFailure(null);
          setHanded(null);
          api
            .backupProject()
            .then((written) => {
              download(written.name ?? "backup.zip", written.data ?? "");
              setHanded(`Downloaded ${written.name ?? "the backup"}.`);
            })
            .catch((error: unknown) =>
              setFailure(
                error instanceof StudioError
                  ? error.message
                  : "it would not back up",
              ),
            )
            .finally(() => setBusy(false));
        }}
      />

      <Kept />

      <GitHubPanel
        pack={frame.pack.id}
        onFrame={take}
        onOpened={afterOpen}
        saves={saves}
        blocked={
          (frame.desk.toReview ?? 0) > 0 ||
          (frame.desk.reloaded?.collisions.length ?? 0) > 0
        }
      />

      <Outside
        files={noticed}
        toReview={frame.desk.toReview ?? 0}
        collisions={frame.desk.reloaded?.collisions ?? []}
        busy={busy}
        onDismiss={() => setNoticed([])}
        onReview={() => {
          setNoticed([]);
          void run(() => api.review(), { at: "review" });
        }}
        onResolve={(ref, keep) => void run(() => api.resolveChange(ref, keep))}
      />

      {trying === null ? null : (
        <Playtest
          key={trying.from ?? ""}
          startAt={trying.from}
          onPlay={onPlay}
          onClose={() => setTrying(null)}
        />
      )}

      {failure === null ? null : (
        <p className="studio-failure" role="alert">
          {failure}
        </p>
      )}
      {frame.unreadable.length === 0 ? null : (
        <ul className="studio-unreadable" role="status">
          {frame.unreadable.map((one) => (
            <li key={one}>{one}</li>
          ))}
        </ul>
      )}
      {handed === null ? null : (
        <p className="studio-saved" role="status">
          {handed}
        </p>
      )}
      {saved === null ? null : (
        <p className="studio-saved" role="status">
          {saved.length === 0
            ? "Nothing had changed."
            : `Saved ${saved.join(", ")}.`}
        </p>
      )}

      {where.at !== "desk" ? (
        <button
          type="button"
          className="studio-back"
          onClick={() => {
            if (where.at === "object" && where.section !== null) {
              const section = where.section;
              void run(() => api.section(section), { at: "section", section });
            } else if (
              (where.at === "object" || where.at === "chart") &&
              where.via === "review"
            ) {
              void run(() => api.review(), { at: "review" });
            } else {
              const chart = where.at === "object" && where.via === "chart";
              void run(() => api.desk().then(opened), {
                at: chart ? "chart" : "desk",
              });
            }
          }}
        >
          ← back
        </button>
      ) : null}

      {where.at === "chart" ? (
        <StoryChart
          {...(where.changed === undefined ? {} : { changed: where.changed })}
          onOpen={(collection, id) =>
            void run(() => api.object(collection, id), {
              at: "object",
              collection,
              id,
              section: null,
              via: "chart",
            })
          }
        />
      ) : null}

      {where.at === "review" && isReview(screen) ? (
        <Review
          screen={screen}
          busy={busy}
          onAccept={(refs) => void run(() => api.acceptChanges(refs))}
          onAcceptAll={() => void run(() => api.acceptAllChanges())}
          onReject={(refs, note) => void run(() => api.rejectChanges(refs, note))}
          onEdit={(change) => {
            const [collection = "", id = ""] = change.ref.split("/");
            void run(
              () => (collection === "game" ? api.object("game") : api.object(collection, id)),
              {
                at: "object",
                collection,
                id: collection === "game" ? null : id,
                section: null,
                via: "review",
              },
            );
          }}
          onChart={(changed) => setWhere({ at: "chart", changed, via: "review" })}
        />
      ) : null}

      {where.at === "import" ? (
        <ImportChanges
          onFrame={take}
          onReview={() => void run(() => api.review(), { at: "review" })}
        />
      ) : null}

      {where.at === "story" && isStory(screen) ? (
        <div className="story-tools">
          <button
            type="button"
            className="quiet"
            onClick={() => setWhere({ at: "import" })}
          >
            Import changes
          </button>
          <CopyBrief />
        </div>
      ) : null}

      {where.at === "story" && isStory(screen) ? (
        <StoryEditor
          story={screen}
          busy={busy}
          onEdit={async (op, fields) =>
            (await run(() => api.editStory(op, fields))) !== null
          }
          starters={{
            onGuide: async (state, answer, move) => {
              const reply = await run(() => api.guideStory(state, answer, move));
              const next = reply?.screen;
              return next !== undefined && next !== null && "guide" in next
                ? (next as unknown as GuideScreen)
                : null;
            },
            onShapes: () => plain(() => api.storyShapes()),
            onApplyShape: async (shape, flavour, seed) =>
              (await run(() => api.applyShape(shape, flavour, seed))) !== null,
            onSpark: (flavour, seed) => plain(() => api.storySpark(flavour, seed)),
          }}
          onPlaytestBeat={async (beat) => {
            try {
              const opened = await api.playtestBeat(beat);
              if (api.whereAuthoring() === "local") onPlay(opened.session);
              else
                window.open(playing(opened.session), "_blank", "noopener");
              return null;
            } catch (error: unknown) {
              return error instanceof StudioError
                ? error.message
                : "it would not start";
            }
          }}
          onPlan={async (plan, answer, beat) => {
            const reply = await run(() => api.planStory(plan, answer, beat));
            const next = reply?.screen;
            return next !== undefined && next !== null && "prompt" in next
              ? (next as unknown as PlanScreen)
              : null;
          }}
        />
      ) : null}

      {where.at === "desk" ? (
        <Desk
          tasks={frame.desk.tasks}
          story={frame.desk.story ?? null}
          toReview={frame.desk.toReview ?? 0}
          onReview={() => void run(() => api.review(), { at: "review" })}
          onImport={() => setWhere({ at: "import" })}
          onChart={() => setWhere({ at: "chart" })}
          onOpen={(task) => {
            if (task.section === "story") {
              void run(() => api.story(), { at: "story" });
              return;
            }
            if (task.section === "game") {
              void run(() => api.object("game"), {
                at: "object",
                collection: "game",
                id: null,
                section: null,
              });
              return;
            }
            void run(() => api.section(task.section), {
              at: "section",
              section: task.section,
            });
          }}
        />
      ) : null}

      {isSection(screen) ? (
        <Section
          screen={screen}
          busy={busy}
          onRefresh={() => void run(() => api.section(screen.section))}
          onOpen={(collection, id) =>
            void run(() => api.object(collection, id), {
              at: "object",
              collection,
              id,
              section: screen.section,
            })
          }
          onCreate={(collection, name) =>
            void run(() => api.create(collection, name, screen.section), {
              at: "object",
              collection,
              id: null,
              section: screen.section,
            })
          }
          onDelete={(collection, id) =>
            void run(async () => {
              await api.remove(collection, id);
              return api.section(screen.section);
            })
          }
        />
      ) : null}

      {isObject(screen) && screen.collection === "locations" && screen.id !== null ? (
        <p className="playtest-here">
          <button
            type="button"
            className="quiet"
            disabled={busy}
            onClick={() => setTrying({ from: screen.id })}
          >
            Playtest from here
          </button>
        </p>
      ) : null}

      {isObject(screen) ? (
        <ObjectForm
          screen={screen}
          busy={busy}
          written={written}
          onAnswer={(step, value) =>
            void run(async () => {
              await api.answer(screen.collection, step, value, screen.id);
              setWritten((count) => count + 1);
              return api.object(screen.collection, screen.id);
            })
          }
        />
      ) : null}
    </main>
  );
}

function Header({
  frame,
  busy,
  onSave,
  onPlaytest,
  onSwitch,
  onExport,
  onBackup,
}: {
  frame: Frame;
  busy: boolean;
  onSave: () => void;
  onPlaytest: () => void;
  onSwitch: () => void;
  onExport: () => void;
  onBackup: () => void;
}) {
  const { desk, dirty } = frame;
  return (
    <header className="studio-head">
      <div>
        <h1>{desk.name}</h1>
        <p className="dim">
          {desk.percent}% complete ·{" "}
          {desk.problems === 0
            ? "no problems"
            : `${desk.problems} problem${desk.problems === 1 ? "" : "s"}`}
          {desk.errors === 0 ? "" : `, ${desk.errors} of them errors`}
          {dirty.length === 0 ? "" : ` · unsaved: ${dirty.join(", ")}`}
        </p>
      </div>
      <div className="studio-actions">
        <a className="front-end-link" href={frontEndHref("play")}>
          Play games
        </a>
        <button
          type="button"
          className="quiet"
          disabled={busy}
          title={
            dirty.length === 0
              ? "Open a different game"
              : "Save first — switching loses unsaved changes"
          }
          onClick={onSwitch}
        >
          Switch game
        </button>
        <button type="button" disabled={busy} onClick={onPlaytest}>
          Playtest
        </button>
        <button type="button" className="studio-save" disabled={busy} onClick={onSave}>
          Save
        </button>
        {/* Errors block this and never block saving. An author has to be able
            to stop mid-thought; handing somebody a pack that will not load is
            a different thing, and the one place the wizard says no. */}
        <button
          type="button"
          className="quiet"
          disabled={busy || desk.errors > 0}
          title={
            desk.errors === 0
              ? "Write it out as one file somebody else can open"
              : "Fix the errors first — a pack that will not load cannot be handed on"
          }
          onClick={onExport}
        >
          Share
        </button>
        {/* Nothing blocks this. A project that does not load yet is the one
            that most wants a copy, and it keeps the author's notes too. */}
        <button
          type="button"
          className="quiet"
          disabled={busy}
          title="Download the whole project, notes and all, to restore later"
          onClick={onBackup}
        >
          Back up
        </button>
        <a
          className="quiet"
          href="#"
          onClick={(event) => {
            event.preventDefault();
            window.location.hash = "";
            window.location.reload();
          }}
        >
          Play instead
        </a>
      </div>
    </header>
  );
}

function Desk({
  tasks,
  story,
  toReview,
  onOpen,
  onChart,
  onReview,
  onImport,
}: {
  tasks: Task[];
  story: StoryRow | null;
  toReview: number;
  onOpen: (task: Task) => void;
  onChart: () => void;
  onReview: () => void;
  onImport: () => void;
}) {
  // The Story row leads, like the terminal's: it is where an author starts
  // when they know the ending before they know the map. It is not a section,
  // so it carries no collections and does not count toward "complete".
  const rows: Task[] =
    story === null ? tasks : [{ ...story, flow: null, collections: [] }, ...tasks];
  return (
    <>
      {/* A link to the repo, not a relative path: this page is served from a
          build with no docs in it, so a link into its own origin would only
          sometimes resolve — worse than none, for whoever is running the
          hosted build rather than `mace author` beside a checkout. GitHub
          itself always resolves regardless of which one that is. */}
      <p className="dim">
        New to this?{" "}
        <a
          href="https://github.com/lightningWhite/MACE/blob/main/docs/14-how-tos.md"
          target="_blank"
          rel="noopener noreferrer"
        >
          docs/14-how-tos.md
        </a>{" "}
        walks through building a conversation, having someone show up when
        the player makes noise, gating a choice on the weather, and closing a
        road when a world event fires — the parts the docs describe that
        aren't obvious from the task list alone.
      </p>
      {toReview === 0 ? null : (
        <button type="button" className="review-banner" onClick={onReview}>
          <span className="review-banner-mark" aria-hidden="true">
            ~
          </span>
          Review — {toReview} change{toReview === 1 ? "" : "s"} since you last looked
        </button>
      )}
      <ul className="task-list">
        {rows.map((task) => (
          <li key={task.section}>
            <button
              type="button"
              className="task"
              onClick={() => onOpen(task)}
              aria-label={`${task.title} — ${task.state}`}
            >
              {/* The mark and the word both, because nothing is carried by a
                  glyph alone any more than by a colour. */}
              <span className="task-mark" aria-hidden="true">
                {MARKS[task.state] ?? "·"}
              </span>
              <span className="task-title">{task.title}</span>
              <span className="task-summary dim">{task.summary}</span>
              <span className="task-note">{task.note}</span>
            </button>
          </li>
        ))}
      </ul>
      <p className="dim">
        <button type="button" className="link-button" onClick={onChart}>
          What it takes to win
        </button>{" "}
        charts what the game's ending needs, step by step, and where a step is
        missing or stuck.
      </p>
      <div className="claude-tools">
        <h2>Work with Claude</h2>
        <CopyBrief />
        <p>
          <button type="button" className="quiet" onClick={onImport}>
            Import changes
          </button>
        </p>
      </div>
    </>
  );
}

function Section({
  screen,
  busy,
  onOpen,
  onCreate,
  onDelete,
  onRefresh,
}: {
  screen: SectionScreen;
  busy: boolean;
  onOpen: (collection: string, id: string) => void;
  onCreate: (collection: string, name: string) => void;
  onDelete: (collection: string, id: string) => void;
  onRefresh: () => void;
}) {
  const [naming, setNaming] = useState("");
  const [making, setMaking] = useState(screen.creates[0] ?? "");

  // The world section lists locations, routes, and regions together — one
  // map, three kinds of thing on it — and nothing about a bare label like
  // "The Lowlands" says which of those it is until you open it. A section
  // that only ever holds one collection (every other section) needs no such
  // badge, so it only appears once there is actually something to tell apart.
  const mixed = new Set(screen.objects.map((one) => one.collection)).size > 1;

  return (
    <section className="studio-section">
      <h2>{screen.title}</h2>
      <p className="dim">{screen.help}</p>

      {/* The world map is the one section a browser can do something with
          that a terminal cannot, so it gets the thing a browser is for. The
          list below it stays: dragging is a way to place a location, not a
          way to write everything else about one. */}
      {/* The two screens a browser draws that a terminal cannot. Neither
          replaces the list under it: they are ways *in*, and a graph that
          were the only way to reach a scene would be worse than the list. */}
      {screen.section === "scenes" ? (
        <SceneGraph onOpen={(id) => onOpen("scenes", id)} />
      ) : null}
      {screen.section === "world" ? (
        <MapEditor
          busy={busy}
          onChanged={onRefresh}
          onOpen={(id) =>
            onOpen(
              screen.objects.find((one) => one.id === id)?.collection ??
                "locations",
              id,
            )
          }
        />
      ) : null}

      {screen.objects.length === 0 ? (
        <p className="empty">Nothing here yet.</p>
      ) : (
        <ObjectList
          objects={screen.objects}
          mixed={mixed}
          busy={busy}
          onOpen={onOpen}
          onDelete={onDelete}
        />
      )}

      {screen.creates.length === 0 ? (
        <p className="dim">This one is hand-written for now — no flow yet.</p>
      ) : (
        <form
          className="make"
          onSubmit={(event) => {
            event.preventDefault();
            if (naming.trim() === "") return;
            onCreate(making, naming.trim());
            setNaming("");
          }}
        >
          {screen.creates.length > 1 ? (
            <select
              className="field-input"
              value={making}
              aria-label="What kind?"
              onChange={(event) => setMaking(event.target.value)}
            >
              {screen.creates.map((one) => (
                <option key={one} value={one}>
                  {one}
                </option>
              ))}
            </select>
          ) : null}
          <input
            className="field-input"
            value={naming}
            placeholder="What is the new one called?"
            aria-label="What is the new one called?"
            disabled={busy}
            onChange={(event) => setNaming(event.target.value)}
          />
          <button type="submit" disabled={busy || naming.trim() === ""}>
            Make it
          </button>
        </form>
      )}

      <Problems problems={screen.problems} />
    </section>
  );
}

type Held = SectionScreen["objects"][number];

/** How a long list is broken up. A short one is not. */
type Grouping = "none" | "file" | "beat";

/** More than this and the list starts grouped by file, collapsed. */
const LONG_LIST = 40;

/**
 * A section's objects, with a search box and optional grouping.
 *
 * A pack with a thousand objects across fifteen files is unusable as one flat
 * list. Search matches the label, the id, the file, and the story beat the
 * object realizes; grouping by file (or by beat) folds the list into sections
 * that open on demand, and a search opens every group that still has a match.
 */
export function ObjectList({
  objects,
  mixed,
  busy,
  onOpen,
  onDelete,
}: {
  objects: Held[];
  mixed: boolean;
  busy: boolean;
  onOpen: (collection: string, id: string) => void;
  onDelete: (collection: string, id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [grouping, setGrouping] = useState<Grouping>(
    objects.length > LONG_LIST ? "file" : "none",
  );
  const needle = query.trim().toLowerCase();
  const shown = objects.filter((one) =>
    needle === ""
      ? true
      : [one.label, one.id, one.file ?? "", one.beat ?? "", one.collection]
          .join("\n")
          .toLowerCase()
          .includes(needle),
  );
  const hasBeats = objects.some((one) => (one.beat ?? "") !== "");

  const row = (one: Held) => (
    <li key={`${one.collection}/${one.id}`}>
      <button
        type="button"
        className="object"
        aria-label={`Open ${one.label}`}
        onClick={() => onOpen(one.collection, one.id)}
      >
        <span className="object-label">{one.label}</span>
        {mixed ? (
          <span className="object-kind dim">{singular(one.collection)}</span>
        ) : null}
        <span className="dim">{one.id}</span>
        {one.unfinished ? <span className="object-unfinished">unfinished</span> : null}
      </button>
      <button
        type="button"
        className="object-delete"
        disabled={busy}
        onClick={() => onDelete(one.collection, one.id)}
        aria-label={`Delete ${one.label}`}
      >
        delete
      </button>
    </li>
  );

  const groups = new Map<string, Held[]>();
  if (grouping !== "none") {
    for (const one of shown) {
      const key =
        grouping === "file"
          ? one.file || "(from a library)"
          : one.beat || "(not linked to a beat)";
      groups.set(key, [...(groups.get(key) ?? []), one]);
    }
  }

  return (
    <div className="object-browser">
      {objects.length > 8 || grouping !== "none" ? (
        <div className="object-tools">
          <input
            type="search"
            className="field-input"
            value={query}
            placeholder="Search by name, id, file or beat"
            aria-label="Search this list"
            onChange={(event) => setQuery(event.target.value)}
          />
          <select
            className="field-input"
            value={grouping}
            aria-label="Group by"
            onChange={(event) => setGrouping(event.target.value as Grouping)}
          >
            <option value="none">no grouping</option>
            <option value="file">group by file</option>
            {hasBeats ? <option value="beat">group by story beat</option> : null}
          </select>
          <span className="dim">
            {shown.length === objects.length
              ? `${objects.length}`
              : `${shown.length} of ${objects.length}`}
          </span>
        </div>
      ) : null}
      {shown.length === 0 ? <p className="empty">Nothing matches.</p> : null}
      {grouping === "none" ? (
        <ul className="object-list">{shown.map(row)}</ul>
      ) : (
        [...groups.entries()].map(([name, held]) => (
          <details key={name} className="object-group" open={needle !== ""}>
            <summary>
              {name} <span className="dim">{held.length}</span>
            </summary>
            <ul className="object-list">{held.map(row)}</ul>
          </details>
        ))
      )}
    </div>
  );
}

function ObjectForm({
  screen,
  busy,
  written,
  onAnswer,
}: {
  screen: ObjectScreen;
  busy: boolean;
  written: number;
  onAnswer: (step: string, value: unknown) => void;
}) {
  return (
    <section className="studio-object">
      <h2>{screen.label}</h2>
      {screen.id === null ? null : <p className="dim">{screen.id}</p>}
      {/* The game manifest is not an object with a preview: it has no
          `extends` and nothing to render. */}
      {screen.id === null ? null : (
        <Preview
          collection={screen.collection}
          id={screen.id}
          version={written}
        />
      )}
      <MadeFrom.Provider
        value={screen.id === null ? null : `${screen.collection}/${screen.id}`}
      >
        <div className="fields">
          {screen.steps
            .filter((step) => step.visible)
            .map((step) => (
              <Field
                key={step.id}
                step={step}
                busy={busy}
                onAnswer={(value) => onAnswer(step.id, value)}
              />
            ))}
        </div>
      </MadeFrom.Provider>
    </section>
  );
}

function Problems({ problems }: { problems: Problem[] }) {
  if (problems.length === 0) return null;
  return (
    <ul className="problems">
      {problems.map((one, index) => (
        <li key={`${one.severity}-${index}`} className={`problem-${one.severity}`}>
          <span className="problem-severity">{one.severity}</span>
          <span className="problem-message">
            {one.message}
            {one.object === null ? null : <span className="dim"> — {one.object}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Narrower than the protocol's guard: it reads the whole frame, not a screen. */
function isSaved(frame: Frame): frame is Frame & { screen: { saved: string[] } } {
  return frame.screen !== null && "saved" in frame.screen;
}
