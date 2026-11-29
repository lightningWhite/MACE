/**
 * Signing in with the MACE GitHub App (ADR-0014), after my-schema's.
 *
 * First time: create the private backup repo from a pre-filled GitHub page,
 * then install the app on just that repo. Because the app asks for user
 * authorization during installation, GitHub signs the person in and sends them
 * back here with a code. Another device: just sign in. Either way the one step
 * a browser cannot do, swapping the code for a token, goes through the tiny
 * Worker in `worker/`, which holds the app's client secret.
 *
 * The token stays on this device, in this browser's storage. Nothing here
 * reaches GitHub except by navigating the page there, and the Worker.
 */

import type { GitHubConfig, Hosts } from "./config";

const PENDING = "mace.github.signin";
const TOKEN = "mace.github.token";
const PENDING_MAX_AGE = 30 * 60_000;

interface Pending {
  state: string;
  verifier: string | null;
  at: number;
}

interface Stored {
  token: string;
  /** Milliseconds since the epoch, only if the app was set to expire tokens. */
  expiresAt?: number;
}

/** Why a sign-in did not finish, in words to show the author. */
export class SignInError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SignInError";
  }
}

function random(bytes: number): string {
  return base64url(crypto.getRandomValues(new Uint8Array(bytes)));
}

function base64url(bytes: Uint8Array): string {
  let s = "";
  for (const b of bytes) s += String.fromCharCode(b);
  return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

/**
 * The "this sign-in is really yours" marker. In localStorage rather than
 * sessionStorage: on phones GitHub often sends people back into a different
 * tab than the one they left from, and sessionStorage is per tab.
 */
function savePending(state: string, verifier: string | null): void {
  const value = JSON.stringify({ state, verifier, at: Date.now() } satisfies Pending);
  try {
    localStorage.setItem(PENDING, value);
  } catch {
    sessionStorage.setItem(PENDING, value);
  }
}

function peekPending(): Pending | null {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(PENDING);
  } catch {
    // fall through
  }
  try {
    raw ??= sessionStorage.getItem(PENDING);
  } catch {
    // no storage at all
  }
  if (raw === null) return null;
  try {
    const found = JSON.parse(raw) as Pending;
    return Date.now() - found.at < PENDING_MAX_AGE ? found : null;
  } catch {
    return null;
  }
}

function dropPending(): void {
  try {
    localStorage.removeItem(PENDING);
  } catch {
    // nothing to drop
  }
  try {
    sessionStorage.removeItem(PENDING);
  } catch {
    // nothing to drop
  }
}

/** The page's own address with no query or hash: what GitHub returns to. */
export function redirectUri(page: Pick<Location, "origin" | "pathname"> = location): string {
  return page.origin + page.pathname;
}

/**
 * GitHub's new-repository page, filled in. Opens in a new tab.
 *
 * @param hosts - where GitHub's pages are.
 * @param name - the repository's name.
 * @param isPrivate - whether to ask for a private one.
 */
export function createRepoUrl(hosts: Hosts, name: string, isPrivate: boolean): string {
  const url = new URL(`${hosts.web}/new`);
  url.searchParams.set("name", name);
  url.searchParams.set("visibility", isPrivate ? "private" : "public");
  url.searchParams.set(
    "description",
    isPrivate
      ? "My MACE games, notes and all: my backup. Kept up to date by MACE."
      : "Games I made with MACE, published so anyone can play them.",
  );
  return url.toString();
}

/** The app's install page: GitHub asks which repositories to share. */
export function installUrl(config: GitHubConfig, hosts: Hosts, state: string): string {
  const url = new URL(`${hosts.web}/apps/${config.appSlug}/installations/new`);
  url.searchParams.set("state", state);
  return url.toString();
}

/** The address that signs the person in. */
export function authorizeUrl(
  config: GitHubConfig,
  hosts: Hosts,
  redirect: string,
  state: string,
  challenge: string,
): string {
  const url = new URL(`${hosts.web}/login/oauth/authorize`);
  url.searchParams.set("client_id", config.clientId);
  url.searchParams.set("redirect_uri", redirect);
  url.searchParams.set("state", state);
  url.searchParams.set("code_challenge", challenge);
  url.searchParams.set("code_challenge_method", "S256");
  return url.toString();
}

/** Step 2 of first-time setup: let MACE use the repository. */
export function startInstall(
  config: GitHubConfig,
  hosts: Hosts,
  go: (url: string) => void = (url) => location.assign(url),
): void {
  const state = random(16);
  savePending(state, null);
  go(installUrl(config, hosts, state));
}

/** Sign in, with PKCE. */
export async function startSignIn(
  config: GitHubConfig,
  hosts: Hosts,
  go: (url: string) => void = (url) => location.assign(url),
  redirect: string = redirectUri(),
): Promise<void> {
  const verifier = random(32);
  const state = random(16);
  const challenge = base64url(
    new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier))),
  );
  savePending(state, verifier);
  go(authorizeUrl(config, hosts, redirect, state, challenge));
}

/**
 * Whether this page load is GitHub sending the person back from signing in or
 * installing, with a marker saved by this browser. Checked before the page
 * decides what to show, because GitHub's redirect drops the `#author`.
 */
export function returningFromGitHub(search: string = location.search): boolean {
  const params = new URLSearchParams(search);
  const coming = params.has("code") || params.has("setup_action") || params.has("error");
  return coming && params.has("state") && peekPending() !== null;
}

let returning: Promise<{ token: string; fromInstall: boolean } | null> | null = null;

/**
 * If GitHub just sent the person back, trade the code for a token and keep it.
 * Null if this is not such a return. Throws `SignInError` in plain words if it
 * did not work out. Runs at most once per page load, so two mounts of the panel
 * (React's strict mode) do not spend the one-time code twice.
 */
export function finishSignInIfReturning(
  config: GitHubConfig,
): Promise<{ token: string; fromInstall: boolean } | null> {
  returning ??= finish(config);
  return returning;
}

/** Forget that the page load was inspected. For tests. */
export function resetReturn(): void {
  returning = null;
}

async function finish(config: GitHubConfig): Promise<{ token: string; fromInstall: boolean } | null> {
  const params = new URLSearchParams(location.search);
  const code = params.get("code");
  const state = params.get("state");
  const error = params.get("error");
  const fromInstall = params.has("setup_action") || params.has("installation_id");
  if (!code && !error && !fromInstall) return null;

  // Clean the address bar either way, and land back in the wizard.
  history.replaceState(null, "", `${redirectUri()}#author`);
  const pending = peekPending();
  dropPending();

  if (error) {
    throw new SignInError(
      error === "access_denied" ? "Sign-in was cancelled." : "GitHub sign-in did not finish. Please try again.",
    );
  }
  if (!code) throw new SignInError('Almost there: press "Sign in with GitHub" to finish connecting.');
  // The state check stops someone else's sign-in being slipped into this
  // browser, which would send your games to their backup.
  if (pending === null || pending.state !== state) {
    throw new SignInError(
      fromInstall
        ? 'Almost there: press "Sign in with GitHub" to finish connecting.'
        : "That sign-in link is out of date. Please try again.",
    );
  }

  let body: { access_token?: string; expires_in?: number; error?: string };
  try {
    const res = await fetch(config.workerUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({
        code,
        redirect_uri: redirectUri(),
        ...(pending.verifier === null ? {} : { code_verifier: pending.verifier }),
      }),
    });
    body = (await res.json()) as typeof body;
  } catch {
    throw new SignInError("Couldn't finish signing in with GitHub. Please try again.");
  }
  if (!body.access_token) throw new SignInError("Couldn't finish signing in with GitHub. Please try again.");
  keepToken(body.access_token, body.expires_in);
  return { token: body.access_token, fromInstall };
}

function keepToken(token: string, expiresIn?: number): void {
  const value: Stored = {
    token,
    ...(typeof expiresIn === "number" ? { expiresAt: Date.now() + expiresIn * 1000 } : {}),
  };
  try {
    localStorage.setItem(TOKEN, JSON.stringify(value));
  } catch {
    // Storage blocked: the token lives for this page only.
    memory = value;
  }
}

let memory: Stored | null = null;

/** The kept token, or null if there is none or it has run out. */
export function loadToken(): string | null {
  let stored: Stored | null = memory;
  try {
    const raw = localStorage.getItem(TOKEN);
    if (raw !== null) stored = JSON.parse(raw) as Stored;
  } catch {
    // unreadable: treat as signed out
  }
  if (stored === null || typeof stored.token !== "string") return null;
  if (stored.expiresAt !== undefined && Date.now() >= stored.expiresAt) {
    forgetToken();
    return null;
  }
  return stored.token;
}

/** Sign out of this browser. Uninstalling the app on GitHub revokes it everywhere. */
export function forgetToken(): void {
  memory = null;
  try {
    localStorage.removeItem(TOKEN);
  } catch {
    // nothing kept
  }
}
