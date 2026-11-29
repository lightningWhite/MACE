/**
 * Playing a game from somebody else's GitHub repo, by link.
 *
 * `…/MACE/?game=github:<owner>/<repo>/<path-to>/<game>.zip[@<ref>]`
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
  /** Path of the zip inside the repo, no leading slash. */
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

const usage =
  "A game link looks like ?game=github:owner/repo/path/to/game.zip " +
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
