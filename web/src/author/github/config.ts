/**
 * Whether Save to GitHub is set up in this build, and where it talks to.
 *
 * Everything here is decided at build time, from values that are public
 * by design (they ship in the page): the GitHub App's client id, the app's
 * slug, and the address of the sign-in Worker. With any of them missing the
 * author client draws no GitHub panel and makes no request, which is the state
 * the site is in until the owner has done `docs/github-setup.md`.
 *
 * This is the one module that reads the environment.
 */

export interface GitHubConfig {
  /** The GitHub App's client id (not its numeric id). */
  clientId: string;
  /** The app's URL name, as in `github.com/apps/<slug>`. */
  appSlug: string;
  /** The sign-in Worker, without a trailing slash. */
  workerUrl: string;
  /**
   * The MACE repository gallery submissions are filed in, `owner/name`. Public
   * by design like the rest; a fork sets `VITE_GALLERY_REPO` to its own.
   */
  galleryRepo: string;
}

/** Where gallery submissions go unless a build says otherwise. */
export const DEFAULT_GALLERY_REPO = "lightningWhite/MACE";

/** The names of the repositories an author's work goes to. */
export const PROJECTS_REPO = "mace-projects";
export const GAMES_REPO = "mace-games";

type Env = Record<string, unknown>;

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/**
 * The build's configuration, or null when GitHub is not set up.
 *
 * @param env - the build environment; the page's own by default.
 */
export function githubConfig(env: Env = import.meta.env): GitHubConfig | null {
  const clientId = text(env.VITE_GITHUB_APP_CLIENT_ID);
  const appSlug = text(env.VITE_GITHUB_APP_SLUG);
  const workerUrl = text(env.VITE_AUTH_WORKER_URL).replace(/\/+$/, "");
  if (clientId === "" || appSlug === "" || workerUrl === "") return null;
  const wanted = text(env.VITE_GALLERY_REPO);
  const galleryRepo = /^[\w.-]+\/[\w.-]+$/.test(wanted) ? wanted : DEFAULT_GALLERY_REPO;
  return { clientId, appSlug, workerUrl, galleryRepo };
}

/** Where GitHub's API and its web pages are. */
export interface Hosts {
  api: string;
  web: string;
}

const GITHUB: Hosts = { api: "https://api.github.com", web: "https://github.com" };
const OVERRIDE = "mace.github.host";

function isLocal(host: string): boolean {
  return host === "localhost" || host === "127.0.0.1" || host === "[::1]";
}

/**
 * Where GitHub is, which is GitHub except on a page served from this machine.
 *
 * There `?gh=<origin>` points the client at a stand-in server (its API under
 * `/api`, its sign-in page at `/login/oauth/authorize`), so the whole flow can
 * be tried without a real app, the way `?raw=` does for linked games. The
 * override is remembered for the tab, because signing in leaves the page and
 * comes back without the query. It is refused anywhere but localhost, and for
 * a non-local target even there, so a link can never make somebody's browser
 * send its token to a server the link-writer chose.
 *
 * @param page - the page's location.
 * @param keep - where the override is remembered; the tab's session by default.
 */
export function githubHosts(
  page: Pick<Location, "hostname" | "search">,
  keep: Pick<Storage, "getItem" | "setItem"> | null = safeSession(),
): Hosts {
  if (!isLocal(page.hostname)) return GITHUB;
  let wanted: string | null = new URLSearchParams(page.search).get("gh");
  try {
    if (wanted !== null) keep?.setItem(OVERRIDE, wanted);
    else wanted = keep?.getItem(OVERRIDE) ?? null;
  } catch {
    // Storage blocked: the query alone has to do.
  }
  if (wanted === null) return GITHUB;
  try {
    const target = new URL(wanted);
    if (isLocal(target.hostname) && /^https?:$/.test(target.protocol)) {
      const base = target.origin;
      return { api: `${base}/api`, web: base };
    }
  } catch {
    // Not a URL; fall through to GitHub.
  }
  return GITHUB;
}

function safeSession(): Storage | null {
  try {
    return sessionStorage;
  } catch {
    return null;
  }
}
