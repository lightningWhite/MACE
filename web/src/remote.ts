/**
 * Playing a game from somebody else's GitHub repo, by link.
 *
 * `…/MACE/?game=github:<owner>/<repo>/<path-to>/<game>.zip[@<ref>]`
 * `…/MACE/?game=github:<owner>/mace-games/<id>[@<ref>]`
 *
 * The first names a Share zip anywhere. The second is the short link for a
 * game *published* to its author's `mace-games` repository: `games.json` there
 * lists each game's files, and they are fetched one by one.
 *
 * [ADR-0014](../../docs/decisions/0014-games-live-in-their-authors-repos.md):
 * the game is a *Share* zip in a public repo, read from
 * `raw.githubusercontent.com`, which needs no token, has no rate limit and
 * allows cross-origin reads. Nothing here talks to the GitHub API and nothing
 * goes through a server of ours.
 *
 * The link is untrusted input, and so is whatever it points at. This file is
 * the first of the two places that says so: it accepts a link only if every
 * part of it is made of the characters GitHub itself allows, and it refuses to
 * download more than a game could plausibly be. The second place is the engine
 * (`Runtime.add_remote`), which treats the zip as hostile and runs the same
 * validators as anything in `packs/`.
 */

/** A link that has been checked, and what it means. */
export interface GameLink {
  owner: string;
  repo: string;
  /** `zip`: a Share zip at `path`. `published`: a game `id` in `mace-games`. */
  kind: "zip" | "published";
  /** The game's id, for a published game; null for a zip. */
  id: string | null;
  /**
   * Path of the zip inside the repo, no leading slash. For a published game,
   * its id (what `games.json` is searched for).
   */
  path: string;
  /** A branch, tag or commit; `undefined` is the repo's default branch. */
  ref: string | undefined;
  /**
   * What identifies this game on this device: its saves are kept under it.
   * Deliberately without the ref — a newer version of the same game should
   * carry on the same save — and lower-cased, because GitHub names are not
   * case-sensitive.
   */
  key: string;
  /** Where to read the repo, for a person. */
  repoUrl: string;
  /** Where the engine's copy of it goes in the tab's filesystem. */
  dir: string;
}

/** Why a link did not become a game. The `kind` is for the screen's wording. */
export class LinkError extends Error {
  constructor(
    message: string,
    readonly kind: "invalid" | "notfound" | "network" | "toobig" | "http" | "game",
  ) {
    super(message);
    this.name = "LinkError";
  }
}

/** The most the zip may weigh. A game is kilobytes of YAML. */
export const MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024;

const OWNER = /^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$/;
const REPO = /^[A-Za-z0-9._-]{1,100}$/;
const SEGMENT = /^[A-Za-z0-9._-]{1,100}$/;
const REF = /^[A-Za-z0-9._/-]{1,100}$/;
const SCHEME = "github:";
/** The repository name a published game's short link is only valid for. */
export const GAMES_REPO = "mace-games";
/** A published game's id: what the wizard's slugs make. */
const GAME_ID = /^[a-z0-9][a-z0-9-]{0,62}$/;
/** A file inside a published game, as `games.json` lists it. */
const FILE = /^[A-Za-z0-9._-]{1,100}(?:\/[A-Za-z0-9._-]{1,100}){0,9}$/;
/** The most files a published game lists; the engine's own cap, checked early. */
export const MAX_FILES = 2000;
/** The most `games.json` may weigh. */
export const MAX_INDEX_BYTES = 1024 * 1024;

const usage =
  "A game link looks like ?game=github:owner/mace-games/game-id, or " +
  "?game=github:owner/repo/path/to/game.zip " +
  "(optionally ending @branch, @tag or @commit).";

function dots(part: string): boolean {
  return part === "." || part === "..";
}

/**
 * Read a `game=` value.
 *
 * @param value - what came after `game=`, already URL-decoded.
 * @returns the link.
 * @throws {LinkError} if any part of it is not what GitHub allows. Nothing is
 *   normalised or repaired: a link that is slightly wrong is a link that is
 *   wrong, and guessing is how `..` gets through.
 */
export function parseGame(value: string): GameLink {
  if (!value.startsWith(SCHEME)) {
    throw new LinkError(`Only GitHub games can be played from a link. ${usage}`, "invalid");
  }
  let rest = value.slice(SCHEME.length);
  let ref: string | undefined;
  const at = rest.indexOf("@");
  if (at !== -1) {
    ref = rest.slice(at + 1);
    rest = rest.slice(0, at);
    if (
      !REF.test(ref) ||
      ref.split("/").some((part) => part === "" || dots(part)) ||
      ref.startsWith("-")
    ) {
      throw new LinkError(`“${ref}” is not a branch, tag or commit name. ${usage}`, "invalid");
    }
  }

  const parts = rest.split("/");
  const [owner, repo, ...path] = parts;
  if (owner === undefined || repo === undefined || path.length === 0) {
    throw new LinkError(`The link is missing something. ${usage}`, "invalid");
  }
  if (!OWNER.test(owner)) {
    throw new LinkError(`“${owner}” is not a GitHub user or organisation name. ${usage}`, "invalid");
  }
  if (!REPO.test(repo) || dots(repo)) {
    throw new LinkError(`“${repo}” is not a GitHub repository name. ${usage}`, "invalid");
  }
  for (const segment of path) {
    if (!SEGMENT.test(segment) || dots(segment)) {
      throw new LinkError(
        `“${segment}” cannot be part of the path to a game. ${usage}`,
        "invalid",
      );
    }
  }
  const file = path[path.length - 1] ?? "";
  if (path.length === 1 && !file.toLowerCase().endsWith(".zip")) {
    if (repo !== GAMES_REPO) {
      throw new LinkError(
        `A link that names a game by its id has to point at a repository called ` +
          `${GAMES_REPO}, not “${repo}”. ${usage}`,
        "invalid",
      );
    }
    if (!GAME_ID.test(file)) {
      throw new LinkError(
        `“${file}” is not a game id (lower-case letters, numbers and dashes). ${usage}`,
        "invalid",
      );
    }
    return {
      owner,
      repo,
      kind: "published",
      id: file,
      path: file,
      ref,
      key: `github:${owner}/${repo}/${file}`.toLowerCase(),
      repoUrl: `https://github.com/${owner}/${repo}`,
      dir: `/remote/${owner}/${repo}/${file}`,
    };
  }
  if (!file.toLowerCase().endsWith(".zip")) {
    throw new LinkError(
      `The link has to point at a game's .zip (the file the wizard's Share button makes), ` +
        `not “${file}”. ${usage}`,
      "invalid",
    );
  }

  const where = path.join("/");
  const stem = where.replace(/\.zip$/i, "");
  return {
    owner,
    repo,
    kind: "zip",
    id: null,
    path: where,
    ref,
    key: `github:${owner}/${repo}/${where}`.toLowerCase(),
    repoUrl: `https://github.com/${owner}/${repo}`,
    dir: `/remote/${owner}/${repo}/${stem}`,
  };
}

/** What the page's address asked for, if anything. */
export type Asked = { link: GameLink } | { error: LinkError } | null;

/**
 * Look for a game link in the page's query string.
 *
 * @param search - `location.search`.
 * @returns null when the page has no `game=`, else the link or why it is bad.
 */
export function asked(search: string): Asked {
  const value = new URLSearchParams(search).get("game");
  if (value === null) return null;
  try {
    return { link: parseGame(value) };
  } catch (error) {
    if (error instanceof LinkError) return { error };
    throw error;
  }
}

const RAW = "https://raw.githubusercontent.com";

function isLocal(host: string): boolean {
  return host === "localhost" || host === "127.0.0.1" || host === "[::1]";
}

/**
 * Where raw files are read from.
 *
 * Always GitHub, except on a page that is itself being served from this
 * machine, where `?raw=<url>` points it at a fixture server so the whole path
 * can be tried without a real repo. The override is refused anywhere else, and
 * refused for a non-local target even on localhost, so a link can never use it
 * to make somebody's browser fetch from a server of the link-writer's choosing.
 *
 * @param page - the page's location.
 * @returns the base, without a trailing slash.
 */
export function rawBase(page: Pick<Location, "hostname" | "search">): string {
  const override = new URLSearchParams(page.search).get("raw");
  if (override === null || !isLocal(page.hostname)) return RAW;
  try {
    const target = new URL(override);
    if (isLocal(target.hostname) && /^https?:$/.test(target.protocol)) {
      return target.href.replace(/\/+$/, "");
    }
  } catch {
    // Not a URL; fall through to GitHub.
  }
  return RAW;
}

/** The address the zip is read from. */
export function rawUrl(link: GameLink, base: string = RAW): string {
  const ref = link.ref ?? "HEAD";
  return `${base}/${link.owner}/${link.repo}/${ref}/${link.path}`;
}

/**
 * Download the game.
 *
 * @param link - a checked link.
 * @param base - where raw files are read from; see `rawBase`.
 * @param fetcher - `fetch`, replaceable for tests.
 * @returns the zip's bytes.
 * @throws {LinkError} with a reason a player can act on.
 */
export async function download(
  link: GameLink,
  base: string = RAW,
  fetcher: typeof fetch = fetch,
): Promise<Uint8Array> {
  let response: Response;
  try {
    // `no-store`: a game the author has just fixed should not be served stale
    // from the browser's own cache while they are asking a friend to try it.
    response = await fetcher(rawUrl(link, base), { cache: "no-store" });
  } catch {
    throw new LinkError(
      "Could not reach GitHub. Games played from a link are fetched each time you open " +
        "them and are not kept for offline play — check your connection and try again.",
      "network",
    );
  }
  if (response.status === 404) {
    throw new LinkError(
      `There is no ${link.path} in ${link.owner}/${link.repo}` +
        `${link.ref === undefined ? "" : ` at ${link.ref}`}. ` +
        "Check the spelling, and that the repository is public.",
      "notfound",
    );
  }
  if (!response.ok) {
    throw new LinkError(`GitHub answered ${response.status} ${response.statusText}.`, "http");
  }
  const declared = Number(response.headers.get("content-length"));
  if (Number.isFinite(declared) && declared > MAX_DOWNLOAD_BYTES) throw tooBig();
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.length > MAX_DOWNLOAD_BYTES) throw tooBig();
  return bytes;
}

function tooBig(): LinkError {
  const megabytes = MAX_DOWNLOAD_BYTES / (1024 * 1024);
  return new LinkError(
    `That file is larger than the ${megabytes} MB a game may be, so MACE will not load it.`,
    "toobig",
  );
}

/** One file of a published game, fetched. */
export interface LooseFile {
  path: string;
  bytes: Uint8Array;
}

async function reach(
  url: string,
  fetcher: typeof fetch,
): Promise<Response> {
  try {
    return await fetcher(url, { cache: "no-store" });
  } catch {
    throw new LinkError(
      "Could not reach GitHub. Games played from a link are fetched each time you open " +
        "them and are not kept for offline play — check your connection and try again.",
      "network",
    );
  }
}

/** Read a body, refusing more than `room` bytes by what it says and by what it is. */
async function readWithin(response: Response, room: number): Promise<Uint8Array> {
  const declared = Number(response.headers.get("content-length"));
  if (Number.isFinite(declared) && declared > room) throw tooBig();
  const bytes = new Uint8Array(await response.arrayBuffer());
  if (bytes.length > room) throw tooBig();
  return bytes;
}

function where(link: GameLink): string {
  return `${link.owner}/${link.repo}${link.ref === undefined ? "" : ` at ${link.ref}`}`;
}

/** What `games.json` says about the game this link names, checked. */
interface Listed {
  id: string;
  files: string[];
}

/**
 * Parse `games.json` down to its entries: the one reader of that file, for
 * playing a game and for browsing a repo alike.
 *
 * @param text - the file's text.
 * @param label - where it came from, for the message.
 * @returns the entries, each known to be an object with a string `id`.
 * @throws {LinkError} if the file is not what MACE writes.
 */
function indexEntries(text: string, label: string): { id: string; [key: string]: unknown }[] {
  const bad = () =>
    new LinkError(
      `The games.json in ${label} is not something MACE wrote, so no game can be read from it.`,
      "game",
    );
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw bad();
  }
  const games = (parsed as { games?: unknown } | null)?.games;
  if (!Array.isArray(games)) throw bad();
  const entries = games.filter(
    (one): one is { id: string; files?: unknown } =>
      typeof one === "object" && one !== null && typeof (one as { id?: unknown }).id === "string",
  );
  if (entries.length !== games.length) throw bad();
  return entries;
}

function listed(link: GameLink, text: string): Listed {
  const bad = () =>
    new LinkError(
      `The games.json in ${where(link)} is not something MACE wrote, so no game can be read from it.`,
      "game",
    );
  const entries = indexEntries(text, where(link));
  const entry = entries.find((one) => one.id === link.id);
  if (entry === undefined) {
    const have = entries.map((one) => one.id).slice(0, 8);
    throw new LinkError(
      `There is no game “${link.id}” in ${where(link)}.` +
        (have.length === 0 ? " Nothing has been published there yet." : ` It has: ${have.join(", ")}.`),
      "notfound",
    );
  }
  const files = entry.files;
  if (!Array.isArray(files) || files.length === 0 || files.some((one) => typeof one !== "string")) {
    throw new LinkError(`The games.json entry for “${link.id}” does not list its files.`, "game");
  }
  if (files.length > MAX_FILES) {
    throw new LinkError(`“${link.id}” lists more than ${MAX_FILES} files, which is too many to be a game.`, "toobig");
  }
  const names = files as string[];
  for (const name of names) {
    if (!FILE.test(name) || name.split("/").some(dots)) {
      throw new LinkError(
        `“${link.id}” lists a file called “${name}”, which is not a plain path ` +
          `(letters, numbers, \`.\`, \`_\` and \`-\`). MACE will not load it.`,
        "game",
      );
    }
  }
  if (new Set(names).size !== names.length) throw bad();
  if (!names.includes("pack.yml")) {
    throw new LinkError(`The games.json entry for “${link.id}” does not list a pack.yml.`, "game");
  }
  return { id: entry.id, files: names };
}

/**
 * Download a published game: `games.json`, then each file it lists.
 *
 * The same caps as the zip form: 5 MB in all (by what is announced and by what
 * arrives) and the engine's file count. Only files `games.json` lists are
 * fetched, each by a path made of plain characters, so nothing the link or the
 * index says can reach another URL. The engine then takes the files in through
 * the same defences and validators as a zip.
 *
 * @param link - a checked link of kind `published`.
 * @param base - where raw files are read from; see `rawBase`.
 * @param fetcher - `fetch`, replaceable for tests.
 * @returns the game's files.
 * @throws {LinkError} with a reason a player can act on.
 */
export async function downloadPublished(
  link: GameLink,
  base: string = RAW,
  fetcher: typeof fetch = fetch,
): Promise<LooseFile[]> {
  const root = `${base}/${link.owner}/${link.repo}/${link.ref ?? "HEAD"}`;
  const index = await reach(`${root}/games.json`, fetcher);
  if (index.status === 404) {
    throw new LinkError(
      `There is no games.json in ${where(link)}. Nothing has been published there yet, ` +
        "or the repository is private. Check the spelling, and that the repository is public.",
      "notfound",
    );
  }
  if (!index.ok) throw new LinkError(`GitHub answered ${index.status} ${index.statusText}.`, "http");
  const text = new TextDecoder().decode(await readWithin(index, MAX_INDEX_BYTES));
  const game = listed(link, text);

  let room = MAX_DOWNLOAD_BYTES;
  const found: LooseFile[] = [];
  for (let i = 0; i < game.files.length; i += 6) {
    const batch = game.files.slice(i, i + 6);
    const got = await Promise.all(
      batch.map(async (path) => {
        const response = await reach(`${root}/${game.id}/${path}`, fetcher);
        if (response.status === 404) {
          throw new LinkError(
            `games.json lists ${game.id}/${path} but it is not in ${where(link)}. ` +
              "The author may be partway through publishing; try again in a minute.",
            "notfound",
          );
        }
        if (!response.ok) {
          throw new LinkError(`GitHub answered ${response.status} ${response.statusText}.`, "http");
        }
        return { path, bytes: await readWithin(response, room) };
      }),
    );
    for (const one of got) {
      room -= one.bytes.length;
      if (room < 0) throw tooBig();
      found.push(one);
    }
  }
  return found;
}

/** One game in an author's `games.json`, as a list shows it. All text is untrusted. */
export interface IndexedGame {
  id: string;
  name: string;
  version: string;
  description: string | null;
  /** The address that plays it, relative to this page. */
  href: string;
}

/**
 * Read a GitHub username, or `owner/mace-games`, as typed.
 *
 * @param typed - what the player wrote.
 * @returns the owner.
 * @throws {LinkError} of kind `invalid`, before anything has been fetched.
 */
export function parseAuthor(typed: string): string {
  const [owner, repo, ...extra] = typed.trim().replace(/^@/, "").split("/");
  if (owner === undefined || !OWNER.test(owner) || owner.endsWith("-") || extra.length > 0) {
    throw new LinkError(
      "That does not look like a GitHub username: letters, numbers and single dashes, " +
        "up to 39 of them. Try something like “ada”.",
      "invalid",
    );
  }
  if (repo !== undefined && repo !== GAMES_REPO) {
    throw new LinkError(
      `Games are published to a repository called ${GAMES_REPO}, so that is the only one ` +
        "MACE can browse. Just the username will do.",
      "invalid",
    );
  }
  return owner;
}

/**
 * List the games an author has published: their `mace-games/games.json`.
 *
 * Same caps and the same reader as playing a game; entries whose id could not
 * be made into a play link are left out rather than shown unplayable.
 *
 * @param owner - a checked GitHub name; see `parseAuthor`.
 * @param base - where raw files are read from; see `rawBase`.
 * @param fetcher - `fetch`, replaceable for tests.
 * @returns the games, in the order the author's index has them.
 * @throws {LinkError} with a reason a player can act on.
 */
export async function browseAuthor(
  owner: string,
  base: string = RAW,
  fetcher: typeof fetch = fetch,
): Promise<IndexedGame[]> {
  const label = `${owner}/${GAMES_REPO}`;
  const index = await reach(`${base}/${owner}/${GAMES_REPO}/HEAD/games.json`, fetcher);
  if (index.status === 404) {
    throw new LinkError(
      `There is no games.json in ${label}. Either ${owner} has not published anything yet, ` +
        "the repository is private, or the name is spelled differently.",
      "notfound",
    );
  }
  if (!index.ok) throw new LinkError(`GitHub answered ${index.status} ${index.statusText}.`, "http");
  const body = new TextDecoder().decode(await readWithin(index, MAX_INDEX_BYTES));
  const found: IndexedGame[] = [];
  const text = (value: unknown) => (typeof value === "string" ? value : null);
  for (const entry of indexEntries(body, label)) {
    if (!GAME_ID.test(entry.id)) continue;
    found.push({
      id: entry.id,
      name: text(entry.name) ?? entry.id,
      version: text(entry.version) ?? "",
      description: text(entry.description),
      href: `?game=github:${owner}/${GAMES_REPO}/${entry.id}`,
    });
  }
  return found;
}
