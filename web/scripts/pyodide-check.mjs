/**
 * Boot the real thing and play it.
 *
 * The client's own tests replay recorded frames, which is right for testing a
 * renderer and useless for testing whether the engine runs at all under
 * WebAssembly. This does what the worker does — start Pyodide, install the
 * bundle, drive `Runtime.handle` — and checks the frames against the ones
 * recorded from CPython.
 *
 * That is ADR-0005's claim made falsifiable: one implementation, and a
 * playthrough in a browser tab is the same playthrough as in a terminal. It
 * takes about half a minute, so it is `npm run check:pyodide` rather than
 * part of `npm test`.
 *
 * It has to boot against `public/pyodide/` specifically — the directory
 * `pyodide.mjs` wrote and the one a deployment actually ships — not against
 * whatever `loadPyodide()` defaults to. Pyodide's own loader will quietly
 * fetch a wheel it can't find from jsdelivr and cache it into node_modules
 * "for future use," which is exactly the bug that shipped a site missing
 * pydantic and pyyaml while this very check kept passing: it never looked at
 * the directory that got deployed, so a hole in it went unnoticed. Asserting
 * every wanted file is on disk *before* booting closes that gap even on a
 * runner with network access, where the fallback would otherwise succeed
 * quietly again.
 */

import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { loadPyodide } from "pyodide";

import { packageFiles } from "./pyodide-packages.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const runtime = join(here, "..", "public", "pyodide");
const bundle = join(here, "..", "public", "mace-bundle.zip");
const recorded = JSON.parse(
  readFileSync(join(here, "..", "src", "test", "frames.json"), "utf8"),
);

function assert(ok, what) {
  if (!ok) {
    console.error(`✗ ${what}`);
    process.exitCode = 1;
    return false;
  }
  console.log(`✓ ${what}`);
  return true;
}

const lock = JSON.parse(readFileSync(join(runtime, "pyodide-lock.json"), "utf8"));
const missing = packageFiles(lock)
  .map((info) => info.file_name)
  .filter((name) => !existsSync(join(runtime, name)));
if (
  !assert(
    missing.length === 0,
    "public/pyodide/ has every wheel loadPackage needs, without fetching one",
  )
) {
  console.error(`  missing: ${missing.join(", ")}`);
  process.exit(1);
}

const started = Date.now();
const py = await loadPyodide({ indexURL: `${runtime}/` });
await py.loadPackage(["pydantic", "pyyaml", "ruamel.yaml"]);
const booted = Date.now() - started;

py.FS.writeFile("/bundle.zip", readFileSync(bundle));
py.runPython(`
import sys, zipfile
with zipfile.ZipFile("/bundle.zip") as archive:
    archive.extractall("/mace")
sys.path.insert(0, "/mace")
from mace.browser import Runtime
_mace = Runtime.load("/mace")
`);
const ready = Date.now() - started;

/** The worker's one call, exactly. */
function handle(request) {
  py.globals.set("_request", JSON.stringify(request));
  return JSON.parse(py.runPython(`
import json
json.dumps(_mace.handle(json.loads(_request)))
`));
}

const opened = handle({
  type: "open",
  request: {
    pack: "peasants-quest",
    seed: "mace",
    combatMode: "tactical",
    character: { background: "peasants-quest:farmhand", spend: {} },
  },
});

/**
 * Two frames, compared on everything a player would notice.
 *
 * The session id is the one thing that legitimately differs — a tab plays one
 * game and has nothing to address across a network — and `warnings` only ever
 * appears on the frame that opens a session, which is not what the recording
 * captured.
 */
const same = (a, b) => {
  const strip = ({ session: _s, warnings: _w, ...rest }) => JSON.stringify(rest);
  return strip(a) === strip(b);
};

assert(same(opened, recorded.opening), "the opening frame matches CPython's");
assert(
  Array.isArray(opened.warnings) && opened.warnings.length === 0,
  "the content it loaded is the content the save expects",
);

let step = 0;
for (const { action, frame } of recorded.steps) {
  step += 1;
  const here = handle({ type: "act", action });
  if (!assert(same(here, frame), `step ${step} (${action.prompt ?? action.kind}) matches`)) {
    console.error("  wasm:", JSON.stringify(here).slice(0, 400));
    console.error("  host:", JSON.stringify(frame).slice(0, 400));
    break;
  }
}

assert(
  handle({ type: "save" }).actions.length === recorded.steps.length,
  "the save it writes is the playthrough it played",
);

// The wizard in the tab: what the worker's `author` message does, against the
// real runtime. The writer needs ruamel.yaml, which only a real load proves.
py.runPython(`
from mace.browser import Authoring
_wizard = Authoring.install("/mace", "/projects")
`);
function author(method, path, body) {
  py.globals.set("_a", JSON.stringify([method, path, body ?? null]));
  return JSON.parse(py.runPython(`
import json
_m, _p, _b = json.loads(_a)
_wizard.handle(_m, _p, None if _b is None else json.dumps(_b))
`));
}
const games = author("GET", "/games");
assert(
  games.status === 200 && games.body.games.some((one) => one.id === "peasants-quest"),
  "the wizard lists the game seeded into /projects",
);
const desk = author("POST", "/open", { pack: "peasants-quest" });
assert(desk.status === 200 && desk.body.pack.id === "peasants-quest", "the wizard opens it");
const edited = author("POST", "/answers", {
  collection: "game",
  step: "game.name",
  value: "Peasant's Quest, Revised",
});
assert(edited.status === 200, "an answer lands");
const saved = author("POST", "/save", {});
assert(saved.status === 200, "and saves, through ruamel.yaml, to the in-memory filesystem");

// The story layer: read it, plan one step backwards, and save the sidecar.
const story = author("GET", "/story");
assert(
  story.status === 200 && Array.isArray(story.body.screen.beats),
  "GET /story answers on the seeded game",
);
const began = author("POST", "/story/plan", {});
assert(began.body.screen.prompt.kind === "need", "planning backwards asks what comes first");
const planned = author("POST", "/story/plan", {
  plan: began.body.screen.plan,
  answer: "Find the road",
});
assert(
  planned.status === 200 && planned.body.screen.beats.length === 1 && planned.body.dirty.length > 0,
  "an answer adds a beat and marks the story dirty",
);
const storySaved = author("POST", "/save", {});
assert(
  storySaved.body.screen.saved.some((one) => one.endsWith("story.yml")),
  "and the story is saved with the pack",
);
// The Creator's Guide, a shape and a spark, under WebAssembly: the seeded
// RNG has to give the same line here as it does anywhere.
const guided = author("POST", "/story/guide", {});
assert(
  guided.body.screen.prompt.id === "who" && guided.body.screen.prompt.total === 8,
  "the guide asks its first of eight questions",
);
const answeredGuide = author("POST", "/story/guide", {
  state: guided.body.screen.guide,
  answer: "A tinker on a long road",
});
assert(
  answeredGuide.body.screen.prompt.id === "ending" &&
    answeredGuide.body.screen.pitch.startsWith("A tinker"),
  "an answer goes into the pitch and the guide moves on",
);
const shaped = author("POST", "/story/shape", { shape: "escort", flavour: "stations", seed: 2 });
assert(shaped.status === 200 && shaped.body.screen.stubs.length >= 4, "a shape seeds beats and stubs");
const sparked = author("POST", "/story/spark", { flavour: "frontier", seed: 3 });
assert(
  sparked.body.spark === "a water ration that is slightly more generous for one family",
  "a spark is the very line CPython draws for the same seed",
);
const refused = author("GET", "/no-such-route");
assert(refused.status === 404 && typeof refused.detail === "string", "a refusal carries its status");

// Keeping and sharing: the zips the tab hands to the browser, and takes back.
// IndexedDB itself is not here — Node has none, so `/projects` stays in memory
// under this check and the real mount is exercised in a browser.
const shared = author("POST", "/export", { inline: true });
assert(
  shared.status === 200 && shared.body.name.endsWith(".zip") && shared.body.data.length > 0,
  "Share hands back a zip instead of a path",
);
const backup = author("POST", "/backup", { inline: true });
assert(
  backup.status === 200 && backup.body.name === "peasants-quest-backup.zip",
  "Back up hands back the whole project",
);
const clash = author("POST", "/restore", { data: backup.body.data });
assert(clash.status === 200 && clash.body.done === false, "Restore asks before replacing");
const kept = author("POST", "/restore", { data: backup.body.data, keepBoth: true });
assert(kept.status === 200 && kept.body.id === "peasants-quest-2", "Restore can keep both");

console.log(
  `\npyodide booted in ${(booted / 1000).toFixed(1)}s, engine ready in ${(ready / 1000).toFixed(1)}s`,
);
