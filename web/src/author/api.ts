/**
 * Talking to the authoring service.
 *
 * Thinner than `src/api.ts` on purpose. Authoring has no clock in it — nobody
 * is answering a troll inside a 700ms window — so there is no socket, no
 * fallback and no transport to report. Every call is a request that comes back
 * as one frame, and every frame carries the task list, which is what makes the
 * problem count in the header move as an author types.
 *
 * Paths resolve against the page's base for the same reason the game's do: one
 * build has to work at the root and under a project subpath.
 */

import type { Service } from "../api";
import { type Authoring, localAuthoring } from "../local/engine";
import type { Authored } from "../local/worker";
import type { Published } from "./github/sync";
import type {
  Atlas,
  AuthorableGames,
  AuthorableLibraries,
  Built,
  Chart,
  Exported,
  Handed,
  Clash,
  Frame,
  GuideState,
  Graph,
  NothingOpen,
  Preview,
  PlanState,
  Problem,
  Rehearsal,
  Setup,
  Shapes,
  Spark,
  Vocabulary,
} from "./protocol";

export const API = `${import.meta.env.BASE_URL}api/author`;

/** What the service said when it refused. */
export class StudioError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "StudioError";
  }
}

/**
 * Where the wizard is answering from.
 *
 * Decided by the first call, the way the game client decides (`serviceIsUp`),
 * and for the same reason: one build serves two deployments. `mace author
 * --web` answers `/api/author` over HTTP; the static build has nothing there
 * (a host with no such file answers with a page, not JSON), so the same
 * routes run in a worker in this tab. Sticky once chosen, so a page does not
 * flip between two sets of projects.
 */
let transport: "remote" | "local" | null = null;
let here: Authoring | null = null;

/**
 * The game client's door into the worker the wizard is using, when the wizard
 * runs in this tab: where a playtest it opened can be played. Null against the
 * service, where a playtest is a session id the game client reaches over HTTP.
 */
export function playingService(): Service | null {
  return transport === "local" ? (here?.game ?? null) : null;
}

/** Forget where the wizard answers from. For tests. */
export function resetTransport(): void {
  transport = null;
  here = null;
  awake = false;
  setWorking(null);
}

/** Where calls are going, once the first has decided. */
export function whereAuthoring(): "remote" | "local" | null {
  return transport;
}

const ASKED_TO_KEEP = "mace.author.askedToKeep";

/**
 * Ask the browser not to clear this site's storage, once.
 *
 * The projects live in IndexedDB, which a browser may evict under pressure
 * unless the site is persistent. Some browsers answer silently, some ask; a
 * remembered flag keeps it to a single question either way, so a refusal is
 * never nagged. Not being granted changes nothing but how safe the work is,
 * which is what *Back up my project* is for.
 */
function askToKeep(): void {
  try {
    if (localStorage.getItem(ASKED_TO_KEEP) !== null) return;
    localStorage.setItem(ASKED_TO_KEEP, "1");
  } catch {
    // Storage blocked: ask anyway, once, for this page.
  }
  try {
    void navigator.storage?.persist?.().catch(() => undefined);
  } catch {
    // No storage manager here.
  }
}

/**
 * What the tab's engine is doing before it can answer, for the author client
 * to say out loud: the first `#author` visit boots Python and a game runtime
 * and then loads the YAML writer, several seconds in which nothing else would
 * move. Null once the first request has been answered, or when nothing is
 * local at all.
 */
export interface Working {
  headline: string;
  detail: string;
}

let working: Working | null = null;
// True once the first request has come back; later progress lines (a failed
// browser-storage write) are not a boot and must not look like one.
let awake = false;
const watchers = new Set<() => void>();

function setWorking(next: Working | null): void {
  working = next;
  for (const watcher of watchers) watcher();
}

/** Call `watcher` whenever `currentWorking` changes. Returns the way to stop. */
export function watchWorking(watcher: () => void): () => void {
  watchers.add(watcher);
  return () => {
    watchers.delete(watcher);
  };
}

/** What the tab's engine is doing right now, if it is still waking. */
export function currentWorking(): Working | null {
  return working;
}

const WAKING = "Waking the engine…";
const OPENING = "Opening your games…";

/** Turn the worker's boot lines into two calm ones. */
function sayProgress(line: string | null): void {
  if (awake) return;
  if (line === null) {
    // The game runtime is up; the wizard's own load (ruamel.yaml) is next.
    setWorking({ headline: OPENING, detail: "" });
  } else if (line === "loading the wizard…") {
    setWorking({ headline: OPENING, detail: "loading the editor" });
  } else {
    setWorking({
      headline: WAKING,
      detail: `first visit takes a few seconds (${line.replace(/…$/, "")})`,
    });
  }
}

function asLocal(): Authoring {
  if (here === null) {
    awake = false;
    setWorking({ headline: WAKING, detail: "first visit takes a few seconds" });
    here = localAuthoring(sayProgress);
    askToKeep();
  }
  return here;
}

/** The refusal's message, the way the service words it. */
function detailOf(text: string, fallback: string): string {
  try {
    const body = JSON.parse(text) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : fallback;
  } catch {
    return fallback;
  }
}

async function askLocal<T>(path: string, init?: RequestInit): Promise<T> {
  let reply: Authored;
  try {
    reply = await asLocal().request(
      init?.method ?? "GET",
      path,
      typeof init?.body === "string" ? init.body : undefined,
    );
  } finally {
    awake = true;
    setWorking(null);
  }
  if ("detail" in reply) throw new StudioError(reply.detail, reply.status);
  return reply.body as T;
}

async function ask<T>(path: string, init?: RequestInit): Promise<T> {
  if (transport === "local") return askLocal<T>(path, init);

  let response: Response | null = null;
  try {
    response = await fetch(`${API}${path}`, {
      headers: { "content-type": "application/json" },
      ...init,
    });
  } catch {
    // Nothing is listening at all, which is what a static build opened from
    // a file or an offline tab looks like.
  }

  if (response === null) {
    if (transport === "remote") {
      throw new StudioError(
        "the wizard is not answering — is `mace author --web` still running?",
        0,
      );
    }
    transport = "local";
    return askLocal<T>(path, init);
  }

  const text = await response.text();
  if (!response.ok) {
    // A refusal that is not JSON did not come from the wizard: it is the
    // static host saying it has no such file.
    if (transport === null && !/^\s*[{[]/.test(text)) {
      transport = "local";
      return askLocal<T>(path, init);
    }
    throw new StudioError(detailOf(text, response.statusText), response.status);
  }
  try {
    const body = JSON.parse(text) as T;
    transport = "remote";
    return body;
  } catch {
    // A 200 that is not JSON is a single-page host handing back its index.
    if (transport !== null) throw new StudioError("the wizard sent something unreadable", 502);
    transport = "local";
    return askLocal<T>(path, init);
  }
}

function sending(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body) };
}

/**
 * The task list, and nothing else — or `{open: false}` before anyone has
 * picked a game to author. Check with `isOpen` before reading it as a frame.
 */
export function desk(): Promise<Frame | NothingOpen> {
  return ask<Frame | NothingOpen>("");
}

/** Every game a `mace dev` desk can open, switch to, or already has open. */
export function games(): Promise<AuthorableGames> {
  return ask<AuthorableGames>("/games");
}

/** Every library pack a new game could depend on. */
export function libraries(): Promise<AuthorableLibraries> {
  return ask<AuthorableLibraries>("/libraries");
}

/**
 * Start a new game pack, from as little as its title, and open it.
 *
 * Refused while the pack open now has unsaved edits, unless `discard` says
 * to lose them.
 */
export function newGame(
  name: string,
  requires: Record<string, string> = {},
  discard = false,
): Promise<Frame> {
  return ask<Frame>("/games", sending({ name, requires, discard }));
}

/**
 * Switch to an existing game pack.
 *
 * Refused while the pack open now has unsaved edits, unless `discard` says
 * to lose them.
 */
export function openGame(pack: string, discard = false): Promise<Frame> {
  return ask<Frame>("/open", sending({ pack, discard }));
}

/**
 * Copy a game MACE ships into the author's own games, and open the copy.
 *
 * Refused while the pack open now has unsaved edits, unless `discard` says
 * to lose them.
 */
export function copyExample(pack: string, discard = false): Promise<Frame> {
  return ask<Frame>("/examples", sending({ pack, discard }));
}

/** One section's contents. */
export function section(id: string): Promise<Frame> {
  return ask<Frame>(`/sections/${encodeURIComponent(id)}`);
}

/**
 * One object's steps.
 *
 * A collection with no object id is the game manifest, which is one object
 * rather than a list.
 */
export function object(collection: string, id?: string | null): Promise<Frame> {
  const where = encodeURIComponent(collection);
  return ask<Frame>(
    id === undefined || id === null
      ? `/objects/${where}`
      : `/objects/${where}/${encodeURIComponent(id)}`,
  );
}

/** Record one answer. The value is authored, not typed text. */
export function answer(
  collection: string,
  step: string,
  value: unknown,
  object?: string | null,
): Promise<Frame> {
  return ask<Frame>(
    "/answers",
    sending({ collection, step, value, object: object ?? null }),
  );
}

/** Make a new object from as little as its name, and open it. */
export function create(
  collection: string,
  name: string,
  section?: string | null,
  answers?: Record<string, unknown>,
  /** `id` overrides the suggested id; `context` is the `collection/id` of the
   * object the author was editing, which a new scene is named after. */
  extra?: { id?: string; context?: string | null },
): Promise<Frame> {
  return ask<Frame>(
    `/objects/${encodeURIComponent(collection)}`,
    sending({
      name,
      section: section ?? null,
      answers: answers ?? {},
      ...(extra?.id ? { id: extra.id } : {}),
      ...(extra?.context ? { context: extra.context } : {}),
    }),
  );
}

/** Remove an object. What it breaks shows up in the problem list. */
export function remove(collection: string, id: string): Promise<Frame> {
  return ask<Frame>(
    `/objects/${encodeURIComponent(collection)}/${encodeURIComponent(id)}`,
    { method: "DELETE" },
  );
}

/** Write every changed file. */
export function save(): Promise<Frame> {
  return ask<Frame>("/save", sending({}));
}

/** Everything the validator found, worst first. */
export function problems(): Promise<{ problems: Problem[] }> {
  return ask<{ problems: Problem[] }>("/problems");
}

/** The world map as the author has drawn it. */
export function atlas(): Promise<Atlas> {
  return ask<Atlas>("/map");
}

/** One object as the engine will see it, not as the file writes it. */
export function preview(collection: string, id: string): Promise<Preview> {
  return ask<Preview>(
    `/preview/${encodeURIComponent(collection)}/${encodeURIComponent(id)}`,
  );
}

/** Every scene, what leads to it, and what it leads to. */
export function graph(): Promise<Graph> {
  return ask<Graph>("/graph");
}

/** The Story screen: pitch, goal, beats, stubs. */
export function story(): Promise<Frame> {
  return ask<Frame>("/story");
}

/**
 * Make one small edit to the story.
 *
 * `op` is one of `say`, `addBeat`, `editBeat`, `removeBeat`, `addStub`,
 * `editStub`, `removeStub`, `link`, `unlink`, `done`; the wizard answers with
 * the story as it now is, so the screen never works out the result itself.
 */
export function editStory(
  op: string,
  fields: Record<string, unknown> = {},
): Promise<Frame> {
  return ask<Frame>("/story", {
    method: "POST",
    body: JSON.stringify({ op, fields }),
  });
}

/**
 * One step of planning backwards. Send `plan: null` to begin (optionally
 * before one beat), then the state each reply carried with the author's
 * answer; nothing is held on the other side between calls.
 */
export function planStory(
  plan: PlanState | null,
  answer: string,
  beat: string | null = null,
): Promise<Frame> {
  return ask<Frame>("/story/plan", {
    method: "POST",
    body: JSON.stringify({ plan, answer, beat }),
  });
}

/**
 * One step of the Creator's Guide. Send `state: null` to begin; then the
 * state each reply carried, with the answer, or a move (`skip`, `back`, or
 * `resume` to be handed the question the state was waiting on). Nothing is
 * held on the other side between calls.
 */
export function guideStory(
  state: GuideState | null,
  answer: string,
  move: "next" | "skip" | "back" | "resume" = "next",
): Promise<Frame> {
  return ask<Frame>("/story/guide", {
    method: "POST",
    body: JSON.stringify({ state, answer, move }),
  });
}

/** The story shapes on offer, and the palettes their names come from. */
export function storyShapes(): Promise<Shapes> {
  return ask<Shapes>("/story/shapes");
}

/** Seed the story with a shape; the wizard keeps whatever is already there. */
export function applyShape(
  shape: string,
  flavour: string | null,
  seed: number,
): Promise<Frame> {
  return ask<Frame>("/story/shape", {
    method: "POST",
    body: JSON.stringify({ shape, flavour, seed }),
  });
}

/** One line to push against; the next seed is "another". */
export function storySpark(flavour: string | null, seed: number): Promise<Spark> {
  return ask<Spark>("/story/spark", {
    method: "POST",
    body: JSON.stringify({ flavour, seed }),
  });
}

/** What it takes to win: the dependency chart, both layers. */
export function chart(): Promise<Chart> {
  return ask<Chart>("/chart");
}

/**
 * Draw a road between two places, and the ways onto it.
 *
 * One call rather than three, because drawing a road is one authoring
 * intention: a route is a road and an exit is the option to walk down it.
 */
export function link(
  origin: string,
  destination: string,
  ticks: number,
  name?: string,
): Promise<Frame> {
  return ask<Frame>(
    "/roads",
    sending({ origin, destination, ticks, name: name ?? null }),
  );
}

/** Rub out a road, and the ways onto it. */
export function unlink(route: string): Promise<Frame> {
  return ask<Frame>(`/roads/${encodeURIComponent(route)}`, { method: "DELETE" });
}

/** The cascades, with this pack's options on them. */
export function vocabulary(): Promise<Vocabulary> {
  return ask<Vocabulary>("/vocabulary");
}

/** The playtest form: the setup used last, and the pickers to change it. */
export function rehearsal(): Promise<Rehearsal> {
  return ask<Rehearsal>("/playtest");
}

/**
 * Open a playthrough of the pack as it stands, unsaved changes and all.
 *
 * What comes back is a session id, and the *game* client plays it from there
 * through the ordinary session routes. Two front-ends, one engine: a playtest
 * is a playthrough, not a special mode.
 */
export function playtest(setup: Setup): Promise<{ session: string }> {
  return ask<{ session: string }>("/playtest", sending(setup));
}

/**
 * Open a playthrough that starts at a story beat, with the beats before it
 * already done. The same route and the same session as `playtest`; the setup
 * the wizard worked out is recorded with the session, not sent from here.
 */
export async function playtestBeat(beat: string): Promise<{ session: string }> {
  const form = await rehearsal();
  return ask<{ session: string }>("/playtest", sending({ ...form.setup, beat }));
}

/**
 * Write the pack out as one file somebody else can open.
 *
 * `inline` hands the zip back in the reply, for a client with no disk to
 * point at: the tab always, and the service when the browser is to download it.
 */
export function exportPack(
  into?: string | null,
  inline = false,
): Promise<Exported> {
  return ask<Exported>("/export", sending({ into: into ?? null, inline }));
}

/**
 * The whole project as one zip, `.mace/` included, for its author to keep.
 * Never blocked by problems in the pack. Always inline: it is for download.
 */
export function backupProject(): Promise<Exported> {
  return ask<Exported>("/backup", sending({ inline: true }));
}

function handing(path: string, data: string, clash?: Clash): Promise<Handed> {
  return ask<Handed>(
    path,
    sending({
      data,
      replace: clash === "replace",
      keepBoth: clash === "keepBoth",
    }),
  );
}

/**
 * Take somebody's shared pack in. The reply says `done: false` when its id is
 * already here, and writes nothing; ask again with `clash` to settle it.
 */
export function importShared(data: string, clash?: Clash): Promise<Handed> {
  return handing("/import", data, clash);
}

/** Bring a project backup back, `.mace/` and all. Settled like `importShared`. */
export function restoreProject(data: string, clash?: Clash): Promise<Handed> {
  return handing("/restore", data, clash);
}

/** One file of a project on the wire: a path inside it and base64 bytes. */
export interface WireFile {
  path: string;
  data: string;
}

/**
 * Every file of the open project, `.mace/` included, for keeping elsewhere.
 * Saves unsaved edits first unless `save` is false, which is what a pull wants.
 */
export function projectFiles(
  save = true,
): Promise<{ id: string; files: WireFile[] }> {
  return ask(save ? "/files" : "/files/disk");
}

/**
 * Files that arrived from outside, written into the open project (or a project
 * not here yet, named by `pack`) and taken in through the studio's reload, so
 * they show up in Review and as keep-mine/keep-theirs questions.
 */
export function sendFiles(
  files: WireFile[],
  deleted: string[] = [],
  pack?: string,
): Promise<Frame> {
  return ask<Frame>(
    "/files",
    sending({ files, deleted, ...(pack === undefined ? {} : { pack }) }),
  );
}

/**
 * The game laid out for the public games repository: what Share would carry,
 * unpacked, and the new `games.json`, given the one already there (or null).
 */
export function publishedFiles(existingIndex: string | null = null): Promise<Published> {
  return ask<Published>("/published", sending({ index: existingIndex }));
}

/** What is waiting for review, grouped by the beat it serves. */
export function review(): Promise<Frame> {
  return ask<Frame>("/review");
}

/** Accept some changes: they become what the author last approved. */
export function acceptChanges(refs: string[]): Promise<Frame> {
  return ask<Frame>("/review/accept", sending({ refs }));
}

/** Accept everything waiting. */
export function acceptAllChanges(): Promise<Frame> {
  return ask<Frame>("/review/accept-all", { method: "POST" });
}

/** Put the approved version back, and save. The note goes to Claude's next brief. */
export function rejectChanges(refs: string[], note?: string): Promise<Frame> {
  const said = note === undefined || note.trim() === "" ? null : note;
  return ask<Frame>("/review/reject", sending({ refs, note: said }));
}

/** Settle something changed both here and outside the wizard. */
export function resolveChange(
  ref: string,
  keep: "mine" | "theirs",
): Promise<Frame> {
  return ask<Frame>("/resolve", sending({ ref, keep }));
}

/** Write a pasted bundle of changes into the pack, for review. */
export function importChanges(text: string): Promise<Frame> {
  return ask<Frame>("/import-changes", sending({ text }));
}

/** The brief to paste into a chat with Claude. */
export function brief(): Promise<{ text: string }> {
  return ask<{ text: string }>("/brief");
}

/** Turn a cascade's answers into an authored condition or effect. */
export function build(
  kind: "conditions" | "effects",
  tag: string,
  answers: Record<string, unknown>,
): Promise<Built> {
  return ask<Built>("/build", sending({ kind, tag, answers }));
}
