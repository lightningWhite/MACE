/**
 * The engine, running in this tab.
 *
 * A Web Worker rather than the main thread, because Pyodide's first load is
 * seconds of WebAssembly compilation and a page that freezes while it starts
 * is a page people close. Everything here is off the main thread; the only
 * things that cross back are JSON frames, which are the same frames the HTTP
 * service sends.
 *
 * The Python half is `mace.browser`, in the package, so it is linted, typed
 * and tested with the rest of the engine rather than living as a string in a
 * JavaScript file. This worker's whole job is: fetch two files, unzip one,
 * put it on `sys.path`, and pass messages.
 */

import type { PyodideInterface } from "pyodide";

import type { Action, Frame, SaveRecord } from "../protocol";
import { type PersistentFS, Projects } from "./persist";

/** What the main thread asks for. The request types are the service's routes. */
export type Body =
  | { type: "boot" }
  | { type: "games" }
  | { type: "creation"; pack: string; background?: string }
  | { type: "open"; request: Record<string, unknown> }
  | { type: "act"; action: Action }
  | { type: "look" }
  | { type: "save" }
  | { type: "remote"; dir: string; bytes: Uint8Array }
  | { type: "remote-files"; dir: string; files: { path: string; bytes: Uint8Array }[] }
  | { type: "author"; method: string; path: string; body?: string };

/**
 * What an `author` ask answers with: the status and body the HTTP service would
 * have sent, so `web/src/author/api.ts` maps a refusal the same way either way.
 */
export type Authored =
  | { status: number; body: unknown }
  | { status: number; detail: string };

/** One of those, with something to answer it against. */
export type Ask = Body & { id: number };

/** What it gets back. `progress` arrives unsolicited while booting. */
export type Reply =
  | { id: number; ok: true; body: unknown }
  | { id: number; ok: false; error: string }
  | { id: -1; progress: string };

/**
 * Where the runtime and the bundle are served from.
 *
 * Resolved against the *app's* base rather than this file's own location: a
 * bundled worker lives in `assets/`, and a build under `/<repo>/` on Pages
 * would otherwise go looking for `/<repo>/assets/pyodide/`.
 */
const BASE = new URL(import.meta.env.BASE_URL, self.location.origin).href;
const RUNTIME = new URL("pyodide/", BASE).href;
const BUNDLE = new URL("mace-bundle.zip", BASE).href;

let engine: PyodideInterface | null = null;
let authoring: Promise<void> | null = null;
let projects: Projects | null = null;

function say(progress: string): void {
  self.postMessage({ id: -1, progress } satisfies Reply);
}

/**
 * Start Python, install the engine, and load the worlds.
 *
 * Done once, on the first ask. The steps are announced as they happen because
 * this is the multi-megabyte first load ADR-0005 warned about, and a progress
 * line is the difference between "slow" and "broken".
 */
async function boot(): Promise<string> {
  if (engine !== null) return "already running";

  say("starting Python…");
  const { loadPyodide } = (await import(
    /* @vite-ignore */ `${RUNTIME}pyodide.mjs`
  )) as typeof import("pyodide");

  const py = await loadPyodide({ indexURL: RUNTIME });

  say("loading pydantic…");
  await py.loadPackage(["pydantic", "pyyaml"]);

  say("unpacking the engine…");
  const archive = await fetch(BUNDLE);
  if (!archive.ok) throw new Error(`no bundle at ${BUNDLE}`);
  py.FS.writeFile("/bundle.zip", new Uint8Array(await archive.arrayBuffer()));

  // `mace` has to be importable before `mace.browser` can do anything, so the
  // extracting is done here with stdlib and nothing else.
  py.runPython(`
import sys, zipfile
with zipfile.ZipFile("/bundle.zip") as archive:
    archive.extractall("/mace")
sys.path.insert(0, "/mace")
`);

  say("loading the worlds…");
  py.runPython(`
from mace.browser import Runtime
_mace = Runtime.load("/mace")
`);

  engine = py;
  return "ready";
}

/**
 * Hand one request to the Python runtime and bring the JSON back.
 *
 * JSON in and JSON out rather than Pyodide's object proxies, deliberately.
 * The dispatch is `Runtime.handle`, in the package, where it is typed and
 * tested; this side stays glue, and nothing crosses the boundary that a
 * `postMessage` could not have carried anyway.
 */
function ask(request: Record<string, unknown>): unknown {
  if (engine === null) throw new Error("the engine is not running");
  engine.globals.set("_request", JSON.stringify(request));
  return JSON.parse(
    engine.runPython(`
import json
json.dumps(_mace.handle(json.loads(_request)))
`) as string,
  );
}

/**
 * Put a game fetched from somebody's repo into the tab's filesystem and ask
 * `Runtime.add_remote` to take it in.
 *
 * The zip is written under `/remote/` and nowhere else. `dir` comes from a
 * link the main thread has already checked, but this is the last stop before
 * a path is used, so it is checked again rather than trusted.
 */
function addRemote(request: { dir: string; bytes: Uint8Array }): unknown {
  if (engine === null) throw new Error("the engine is not running");
  const parts = request.dir.split("/");
  if (
    !/^\/remote\/[A-Za-z0-9._-]+(?:\/[A-Za-z0-9._-]+)+$/.test(request.dir) ||
    parts.some((part) => part === "." || part === "..")
  ) {
    throw new Error("that is not somewhere a game can be put");
  }
  engine.FS.mkdirTree("/remote-in");
  engine.FS.writeFile("/remote-in/game.zip", request.bytes);
  try {
    return ask({ type: "remote", archive: "/remote-in/game.zip", into: request.dir });
  } catch (error) {
    // Python's own errors arrive wrapped in a traceback. What the engine
    // *said* is the last part, and it is written for a person.
    const said = /^(?:[\w.]*\.)?ContentError: ([\s\S]*)$/m.exec(String(error));
    throw said?.[1] === undefined ? error : new Error(said[1].trim());
  } finally {
    engine.FS.unlink("/remote-in/game.zip");
  }
}

/** Whether `dir` is somewhere a fetched game may be put. */
function remoteDir(dir: string): boolean {
  return (
    /^\/remote\/[A-Za-z0-9._-]+(?:\/[A-Za-z0-9._-]+)+$/.test(dir) &&
    !dir.split("/").some((part) => part === "." || part === "..")
  );
}

/** Take a file or directory away, and everything under it. */
function removeTree(py: PyodideInterface, path: string): void {
  if (!py.FS.analyzePath(path).exists) return;
  if (py.FS.isDir(py.FS.stat(path).mode)) {
    for (const name of py.FS.readdir(path)) {
      if (name !== "." && name !== "..") removeTree(py, `${path}/${name}`);
    }
    py.FS.rmdir(path);
  } else {
    py.FS.unlink(path);
  }
}

/**
 * The same as `addRemote`, for a published game that arrived as loose files
 * (`games.json` lists them) instead of a zip. The files are written under
 * `/remote-in/files/` with each path checked again here, and Python reads that
 * directory back through `Runtime.add_remote_files`, which applies the zip's
 * own defences and validators.
 */
function addRemoteFiles(request: {
  dir: string;
  files: { path: string; bytes: Uint8Array }[];
}): unknown {
  if (engine === null) throw new Error("the engine is not running");
  if (!remoteDir(request.dir)) throw new Error("that is not somewhere a game can be put");
  const staging = "/remote-in/files";
  removeTree(engine, staging);
  try {
    for (const file of request.files) {
      const parts = file.path.split("/");
      if (
        !/^[A-Za-z0-9._-]+(?:\/[A-Za-z0-9._-]+)*$/.test(file.path) ||
        parts.some((part) => part === "." || part === "..")
      ) {
        throw new Error(`“${file.path}” is not a plain path, so the game was not loaded`);
      }
      if (parts.length > 1) engine.FS.mkdirTree(`${staging}/${parts.slice(0, -1).join("/")}`);
      else engine.FS.mkdirTree(staging);
      engine.FS.writeFile(`${staging}/${file.path}`, file.bytes);
    }
    return ask({ type: "remote", files_dir: staging, into: request.dir });
  } catch (error) {
    const said = /^(?:[\w.]*\.)?ContentError: ([\s\S]*)$/m.exec(String(error));
    throw said?.[1] === undefined ? error : new Error(said[1].trim());
  } finally {
    removeTree(engine, staging);
  }
}

/**
 * Open the wizard's desk, once: its writer needs `ruamel.yaml`, which a player
 * never does, so it is only loaded when somebody asks to author.
 */
function openDesk(py: PyodideInterface): Promise<void> {
  authoring ??= (async () => {
    say("loading the wizard…");
    await py.loadPackage(["ruamel.yaml"]);
    // Mounted and loaded *before* the install, which seeds a starter game
    // only into an empty directory: seeding first would bury the author's own
    // projects under a fresh copy on every reload.
    projects = await Projects.open(py.FS as unknown as PersistentFS, "/projects");
    py.runPython(`
from mace.browser import Authoring
_wizard = Authoring.install("/mace", "/projects", runtime=_mace)
`);
    await keep();
  })();
  return authoring;
}

/**
 * Write the projects out to browser storage. A failure is not the author's to
 * handle: the work is still in the tab, and the next write tries again.
 */
async function keep(): Promise<void> {
  try {
    await projects?.flush();
  } catch (error) {
    say(`could not save to this browser: ${String(error)}`);
  }
}

/** Hand one authoring request to `mace.browser.Authoring`, JSON text both ways. */
async function author(request: {
  method: string;
  path: string;
  body?: string;
}): Promise<Authored> {
  if (engine === null) throw new Error("the engine is not running");
  await openDesk(engine);
  engine.globals.set("_method", request.method);
  engine.globals.set("_path", request.path);
  engine.globals.set("_body", request.body ?? null);
  const reply = JSON.parse(
    engine.runPython("_wizard.handle(_method, _path, _body)") as string,
  ) as Authored;
  // Anything that was not a read may have written files (a save, a new game, a
  // restore), and it is cheap to sync when nothing changed. The answer waits
  // for it, so a reload straight after *Save* finds the save.
  if (request.method.toUpperCase() !== "GET" && reply.status === 200) await keep();
  return reply;
}

self.onmessage = async (message: MessageEvent<Ask>) => {
  const { id, ...request } = message.data;
  try {
    const body =
      request.type === "boot"
        ? await boot()
        : request.type === "author"
          ? await author(request)
          : request.type === "remote"
            ? addRemote(request)
            : request.type === "remote-files"
              ? addRemoteFiles(request)
              : ask(request as Record<string, unknown>);
    self.postMessage({ id, ok: true, body } satisfies Reply);
  } catch (error) {
    self.postMessage({
      id,
      ok: false,
      error: error instanceof Error ? error.message : String(error),
    } satisfies Reply);
  }
};

export type { Frame, SaveRecord };
