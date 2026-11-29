/**
 * Save, Pull, Open and Publish, as plain functions over the GitHub client.
 *
 * Saving is one commit (blobs, then a tree, then a commit, then the branch
 * moved with `force: false`). There is no merge. If what is on GitHub for a
 * game is not what this device last saw, saving refuses and says so, and the
 * author brings the other changes in first through the studio's own reload
 * (ADR-0014, ADR-0013), where an object changed on both sides becomes a
 * keep-mine or keep-theirs question.
 *
 * To tell "GitHub has something new" from "only I changed things", each device
 * remembers the file listing (path to git blob sha) of the last save or pull.
 * Nothing here touches the project: it takes files in and hands files back.
 */

import { GitHubError, Moved, type GitHub, type Repo, type TreeChange } from "./client";

/** One file of a project, as the author routes carry it. */
export interface ProjectFile {
  path: string;
  /** The bytes, base64. */
  data: string;
}

/** What a device last saw on GitHub for one game. */
export interface Synced {
  commit: string;
  files: Record<string, string>;
}

/** GitHub has changes for this game that this device has not brought in. */
export class Stale extends Error {
  constructor(
    /** Files whose copy on GitHub differs from the last one this device saw. */
    readonly changed: string[],
    /** Of those, the ones also changed here since. */
    readonly conflicts: string[],
  ) {
    super("There are newer changes on GitHub.");
    this.name = "Stale";
  }
}

/** Bringing changes in would replace files that were also changed here. */
export class Conflict extends Error {
  constructor(readonly paths: string[]) {
    super("Some files changed both here and on GitHub.");
    this.name = "Conflict";
  }
}

/** There is nothing on GitHub for that game. */
export class NothingThere extends Error {
  constructor(readonly pack: string) {
    super(`There is nothing on GitHub for \`${pack}\` yet.`);
    this.name = "NothingThere";
  }
}

export const BACKUP_README = `# My MACE games

This private repository is where MACE keeps the games I'm building: one folder
per game, with the content and the notes MACE keeps beside it. Only I can see
it. MACE keeps it up to date; there is nothing to do here.
`;

export const GAMES_README = `# My MACE games

Games published from MACE, one folder per game, plus games.json listing them.
`;

// ── Helpers ─────────────────────────────────────────────────────────────────

function bytesOf(base64: string): Uint8Array {
  const raw = atob(base64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

/** The sha1 git would give a file with these bytes. */
export async function blobSha(base64: string): Promise<string> {
  const body = bytesOf(base64);
  const head = new TextEncoder().encode(`blob ${body.length}\0`);
  const whole = new Uint8Array(head.length + body.length);
  whole.set(head, 0);
  whole.set(body, head.length);
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-1", whole));
  return Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Text as base64, for a file the client writes itself. */
export function textToBase64(text: string): string {
  let binary = "";
  for (const byte of new TextEncoder().encode(text)) binary += String.fromCharCode(byte);
  return btoa(binary);
}

function textOf(base64: string): string {
  return new TextDecoder().decode(bytesOf(base64));
}

/** Path to sha for a game's files in a listing. */
function under(entries: { path: string; sha: string }[], prefix: string): Map<string, string> {
  const found = new Map<string, string>();
  for (const one of entries) {
    if (one.path.startsWith(prefix)) found.set(one.path.slice(prefix.length), one.sha);
  }
  return found;
}

async function shas(files: ProjectFile[]): Promise<Map<string, string>> {
  const found = new Map<string, string>();
  for (const one of files) found.set(one.path, await blobSha(one.data));
  return found;
}

function sameMap(a: Map<string, string>, b: Map<string, string>): boolean {
  if (a.size !== b.size) return false;
  for (const [path, sha] of a) if (b.get(path) !== sha) return false;
  return true;
}

/** Run `work` over `items` a few at a time, keeping the order of the results. */
async function inBatches<T, R>(items: T[], work: (one: T) => Promise<R>, size = 6): Promise<R[]> {
  const done: R[] = [];
  for (let i = 0; i < items.length; i += size) {
    done.push(...(await Promise.all(items.slice(i, i + size).map(work))));
  }
  return done;
}

/** The branch's head, starting an empty repository if that is what it is. */
async function headOf(gh: GitHub, repo: Repo, readme: string): Promise<string> {
  const found = await gh.head(repo);
  if (found !== null) return found;
  await gh.initialize(repo, readme);
  const started = await gh.head(repo);
  if (started === null) throw new GitHubError("GitHub did not start the repository.", 500);
  return started;
}

/** Make a commit of `changes` on top of `head` and move the branch to it. */
async function commit(
  gh: GitHub,
  repo: Repo,
  head: string,
  base: string,
  changes: TreeChange[],
  message: string,
): Promise<string> {
  const tree = await gh.createTree(repo, base, changes);
  const made = await gh.createCommit(repo, message, tree, head);
  await gh.moveBranch(repo, made);
  return made;
}

// ── Save ────────────────────────────────────────────────────────────────────

export interface Saved {
  /** `nothing` when GitHub already had exactly this. */
  outcome: "saved" | "nothing";
  /** How many files the commit changed. */
  changed: number;
  synced: Synced;
}

/**
 * Put the whole project on GitHub as one commit.
 *
 * @param files - every file of the project, `.mace/` included.
 * @param synced - what this device last saw there, or null if it never has.
 * @param overwrite - go ahead although GitHub has changes this device has not
 *   seen. Only ever set after the author was told what that means.
 * @throws Stale if GitHub has changes that were not brought in, or the branch
 *   moved while saving.
 */
export async function save(
  gh: GitHub,
  repo: Repo,
  pack: string,
  files: ProjectFile[],
  synced: Synced | null,
  overwrite = false,
): Promise<Saved> {
  const head = await headOf(gh, repo, BACKUP_README);
  const { tree, entries } = await gh.files(repo, head);
  const prefix = `${pack}/`;
  const remote = under(entries, prefix);
  const local = await shas(files);
  const known = synced?.files ?? {};

  if (sameMap(remote, local)) {
    return { outcome: "nothing", changed: 0, synced: { commit: head, files: Object.fromEntries(remote) } };
  }
  if (!overwrite) {
    const paths = new Set([...remote.keys(), ...Object.keys(known)]);
    const moved = [...paths].filter((path) => remote.get(path) !== known[path]);
    if (moved.length > 0) {
      const mine = moved.filter((path) => local.get(path) !== known[path] && local.get(path) !== remote.get(path));
      throw new Stale(moved.sort(), mine.sort());
    }
  }

  const put = files.filter((one) => remote.get(one.path) !== local.get(one.path));
  const gone = [...remote.keys()].filter((path) => !local.has(path));
  const blobs = await inBatches(put, (one) => gh.createBlob(repo, one.data));
  const changes: TreeChange[] = [
    ...put.map((one, i) => ({ path: prefix + one.path, sha: blobs[i] ?? null })),
    ...gone.map((path) => ({ path: prefix + path, sha: null })),
  ];
  let made: string;
  try {
    made = await commit(gh, repo, head, tree, changes, `Save ${pack} from MACE`);
  } catch (error) {
    if (error instanceof Moved) throw new Stale([], []);
    throw error;
  }
  return {
    outcome: "saved",
    changed: changes.length,
    synced: { commit: made, files: Object.fromEntries(local) },
  };
}

/**
 * Whether GitHub has changes to this game that this device has not brought in.
 *
 * Cheap on purpose: one ref read, and only when the branch is not where this
 * device left it, one tree read to see whether *this game's* files differ (the
 * branch also moves when another game is saved). A game this device has never
 * synced is never "moved": there is nothing it could have missed.
 */
export async function movedOnGitHub(gh: GitHub, repo: Repo, pack: string, synced: Synced | null): Promise<boolean> {
  if (synced === null) return false;
  const head = await gh.head(repo);
  if (head === null || head === synced.commit) return false;
  const { entries } = await gh.files(repo, head);
  const remote = under(entries, `${pack}/`);
  const paths = new Set([...remote.keys(), ...Object.keys(synced.files)]);
  return [...paths].some((path) => remote.get(path) !== synced.files[path]);
}

// ── Pull and Open ───────────────────────────────────────────────────────────

export interface Pulled {
  /** Files to write into the project. */
  files: ProjectFile[];
  /** Files to remove from it: GitHub dropped them since the last sync. */
  deleted: string[];
  /** What to remember once they are written. */
  synced: Synced;
}

/**
 * Work out what to bring in from GitHub for one game.
 *
 * Only files GitHub changed since this device last saw it, and that differ
 * from what is here, are fetched. Files changed only here are left alone.
 *
 * @param local - the project's files as they are on disk now (not unsaved
 *   edits, which the studio protects itself).
 * @param useTheirs - replace files that were changed on both sides.
 * @throws NothingThere if GitHub has no copy of the game.
 * @throws Conflict for files changed on both sides, unless `useTheirs`.
 */
export async function pull(
  gh: GitHub,
  repo: Repo,
  pack: string,
  local: ProjectFile[],
  synced: Synced | null,
  useTheirs = false,
): Promise<Pulled> {
  const head = await gh.head(repo);
  if (head === null) throw new NothingThere(pack);
  const { entries } = await gh.files(repo, head);
  const remote = under(entries, `${pack}/`);
  if (remote.size === 0) throw new NothingThere(pack);
  const here = await shas(local);
  const known = synced?.files ?? {};

  const changed = [...remote.keys()]
    .filter((path) => remote.get(path) !== known[path] && remote.get(path) !== here.get(path))
    .sort();
  const dropped = Object.keys(known)
    .filter((path) => !remote.has(path) && here.has(path))
    .sort();
  const clash = [...changed, ...dropped].filter((path) => here.has(path) && here.get(path) !== known[path]);
  if (clash.length > 0 && !useTheirs) throw new Conflict(clash);

  const fetched = await inBatches(changed, async (path) => ({
    path,
    data: await gh.blob(repo, remote.get(path) ?? ""),
  }));
  return { files: fetched, deleted: dropped, synced: { commit: head, files: Object.fromEntries(remote) } };
}

/** The games in the backup: every folder holding a `pack.yml`. */
export async function listGames(gh: GitHub, repo: Repo): Promise<string[]> {
  const head = await gh.head(repo);
  if (head === null) return [];
  const { entries } = await gh.files(repo, head);
  const found = new Set<string>();
  for (const one of entries) {
    const match = /^([^/]+)\/pack\.yml$/.exec(one.path);
    if (match?.[1] !== undefined) found.add(match[1]);
  }
  return [...found].sort();
}

// ── Publish ─────────────────────────────────────────────────────────────────

/**
 * What `POST /published` hands back: the game laid out for the public games
 * repository. Python makes the layout (`mace.wizard.share.published_pack`, the
 * same code `mace publish` runs), so nothing here builds a `games.json`.
 */
export interface Published {
  id: string;
  manifest: {
    name: string;
    version: string;
    description: string | null;
    license: string | null;
    requires: { id: string; version: string }[];
  };
  files: ProjectFile[];
  /** The whole new `games.json`, this game merged into the one that was sent. */
  index: string;
}

export interface Listed {
  outcome: "published" | "nothing";
  changed: number;
  synced: Synced;
  published: Published;
}

/**
 * Copy a game, as Share would carry it, into the public games repository, and
 * list it in `games.json`. One commit. Only the author writes here, so there is
 * no stale check; if the branch moves under the commit it says so and stops.
 *
 * @param layout - asks the wizard for the game laid out, given the `games.json`
 *   text already in the repository (null if none). It refuses, in words, a
 *   `games.json` MACE did not write.
 */
export async function publish(
  gh: GitHub,
  repo: Repo,
  layout: (existingIndex: string | null) => Promise<Published>,
): Promise<Listed> {
  // Ask for the layout before writing anything, so a game with errors (or a
  // games.json that is not ours) leaves even an empty repository untouched.
  const seen = await gh.head(repo);
  const before = seen === null ? undefined : (await gh.files(repo, seen)).entries.find((one) => one.path === "games.json");
  const published = await layout(before === undefined ? null : textOf(await gh.blob(repo, before.sha)));
  const head = await headOf(gh, repo, GAMES_README);
  const { tree, entries } = await gh.files(repo, head);
  const old = entries.find((one) => one.path === "games.json");
  const prefix = `${published.id}/`;
  const remote = under(entries, prefix);
  const local = await shas(published.files);

  const indexData = textToBase64(published.index);
  const indexSame = old !== undefined && old.sha === (await blobSha(indexData));

  const put = published.files.filter((one) => remote.get(one.path) !== local.get(one.path));
  const gone = [...remote.keys()].filter((path) => !local.has(path));
  const synced: Synced = { commit: head, files: Object.fromEntries(local) };
  if (put.length === 0 && gone.length === 0 && indexSame) {
    return { outcome: "nothing", changed: 0, synced, published };
  }
  const blobs = await inBatches(put, (one) => gh.createBlob(repo, one.data));
  const changes: TreeChange[] = [
    ...put.map((one, i) => ({ path: prefix + one.path, sha: blobs[i] ?? null })),
    ...gone.map((path) => ({ path: prefix + path, sha: null })),
  ];
  if (!indexSame) changes.push({ path: "games.json", sha: await gh.createBlob(repo, indexData) });
  const { name, version } = published.manifest;
  try {
    const made = await commit(gh, repo, head, tree, changes, `Publish ${name} ${version}`);
    return { outcome: "published", changed: changes.length, synced: { commit: made, files: synced.files }, published };
  } catch (error) {
    if (error instanceof Moved) {
      throw new GitHubError("Your published games changed while publishing. Please try again.", 409);
    }
    throw error;
  }
}

// ── What this device last saw ───────────────────────────────────────────────

const KEY = "mace.github.synced";

/** The remembered listing for one game in one repository, or null. */
export function readSynced(repo: Repo, pack: string): Synced | null {
  try {
    const raw = localStorage.getItem(`${KEY}/${repo.owner}/${repo.name}/${pack}`);
    return raw === null ? null : (JSON.parse(raw) as Synced);
  } catch {
    return null;
  }
}

export function writeSynced(repo: Repo, pack: string, synced: Synced): void {
  try {
    localStorage.setItem(`${KEY}/${repo.owner}/${repo.name}/${pack}`, JSON.stringify(synced));
  } catch {
    // Not remembered: the next save will ask to bring changes in first.
  }
}
