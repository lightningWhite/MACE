/**
 * Give the offline shell's cache a version nobody has to remember to bump.
 *
 * `public/sw.js` ships with a placeholder in its `CACHE` name, so the file
 * under version control never itself needs editing. This runs after `vite
 * build` has copied it to `dist/sw.js` unchanged, and replaces the
 * placeholder with the commit being deployed — so every build a player's
 * browser has not already seen gets a cache name it has not already seen,
 * and the old one is dropped in `sw.js`'s own `activate` handler. Local,
 * uncommitted edits get a `-dirty` suffix rather than silently reusing
 * whatever commit HEAD happens to be, so testing a change under `mace dev`
 * still busts the cache from one run to the next.
 */

import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = join(here, "..", "..");
const target = join(here, "..", "dist", "sw.js");

function build() {
  try {
    const sha = execFileSync("git", ["rev-parse", "--short", "HEAD"], {
      cwd: repo,
      encoding: "utf8",
    }).trim();
    const dirty = execFileSync("git", ["status", "--porcelain"], {
      cwd: repo,
      encoding: "utf8",
    }).trim();
    return dirty === "" ? sha : `${sha}-dirty`;
  } catch {
    // No git (an archive export, say). A fixed fallback still lets the SW
    // install; it just cannot tell one such build from the next.
    return "unversioned";
  }
}

const stamped = readFileSync(target, "utf8").replaceAll("__MACE_BUILD__", build());
writeFileSync(target, stamped);
console.log(`stamped: dist/sw.js cache version → ${stamped.match(/mace-shell-(\S+)"/)?.[1]}`);
