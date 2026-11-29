/**
 * Configuration, the sign-in redirect, the code-for-token exchange, and the
 * Worker on the other end of it.
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  SignInError,
  authorizeUrl,
  createRepoUrl,
  finishSignInIfReturning,
  forgetToken,
  isShared,
  loadToken,
  resetReturn,
  returningFromGitHub,
  startInstall,
  startSignIn,
} from "./auth";
import { githubConfig, githubHosts } from "./config";

const CONFIG = { clientId: "Iv1.abc", appSlug: "mace-authoring", workerUrl: "https://worker.example", galleryRepo: "lightningWhite/MACE" };
const HOSTS = { api: "https://api.github.com", web: "https://github.com" };

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  resetReturn();
  history.replaceState(null, "", "/MACE/");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("configuration", () => {
  it("is absent unless all three values are given", () => {
    expect(githubConfig({})).toBeNull();
    expect(githubConfig({ VITE_GITHUB_APP_CLIENT_ID: "x", VITE_GITHUB_APP_SLUG: "y" })).toBeNull();
    expect(
      githubConfig({ VITE_GITHUB_APP_CLIENT_ID: "x", VITE_GITHUB_APP_SLUG: "", VITE_AUTH_WORKER_URL: "https://w" }),
    ).toBeNull();
    expect(
      githubConfig({ VITE_GITHUB_APP_CLIENT_ID: " ", VITE_GITHUB_APP_SLUG: "y", VITE_AUTH_WORKER_URL: "https://w" }),
    ).toBeNull();
  });

  it("reads the three values and drops a trailing slash", () => {
    expect(
      githubConfig({
        VITE_GITHUB_APP_CLIENT_ID: "Iv1.abc",
        VITE_GITHUB_APP_SLUG: "mace-authoring",
        VITE_AUTH_WORKER_URL: "https://worker.example/",
      }),
    ).toEqual(CONFIG);
  });

  it("is absent in this very build, which was given none", () => {
    expect(githubConfig()).toBeNull();
  });
});

describe("where GitHub is", () => {
  const keep = () => {
    const map = new Map<string, string>();
    return { getItem: (k: string) => map.get(k) ?? null, setItem: (k: string, v: string) => void map.set(k, v) };
  };

  it("is GitHub on a real site, whatever the query says", () => {
    expect(githubHosts({ hostname: "lightningwhite.github.io", search: "?gh=http://localhost:9" }, keep())).toEqual(HOSTS);
  });

  it("can be a local stand-in on localhost, and is remembered for the trip to GitHub and back", () => {
    const store = keep();
    expect(githubHosts({ hostname: "localhost", search: "?gh=http://localhost:9000" }, store)).toEqual({
      api: "http://localhost:9000/api",
      web: "http://localhost:9000",
    });
    expect(githubHosts({ hostname: "localhost", search: "" }, store).web).toBe("http://localhost:9000");
  });

  it("refuses a stand-in that is not local, even on localhost", () => {
    expect(githubHosts({ hostname: "localhost", search: "?gh=https://evil.example" }, keep())).toEqual(HOSTS);
    expect(githubHosts({ hostname: "localhost", search: "?gh=nonsense" }, keep())).toEqual(HOSTS);
  });
});

describe("the links", () => {
  it("pre-fills the private backup", () => {
    const url = new URL(createRepoUrl(HOSTS, "mace-projects", true));
    expect(url.origin + url.pathname).toBe("https://github.com/new");
    expect(url.searchParams.get("name")).toBe("mace-projects");
    expect(url.searchParams.get("visibility")).toBe("private");
  });

  it("pre-fills the public games repository", () => {
    expect(new URL(createRepoUrl(HOSTS, "mace-games", false)).searchParams.get("visibility")).toBe("public");
  });
});

describe("signing in", () => {
  it("sends the person to GitHub with PKCE, a state, and this page as the way back", async () => {
    const go = vi.fn();
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);

    await startSignIn(CONFIG, HOSTS, go, "https://lightningwhite.github.io/MACE/");

    expect(go).toHaveBeenCalledTimes(1);
    const url = new URL(go.mock.calls[0]?.[0] as string);
    expect(url.origin + url.pathname).toBe("https://github.com/login/oauth/authorize");
    expect(url.searchParams.get("client_id")).toBe("Iv1.abc");
    expect(url.searchParams.get("redirect_uri")).toBe("https://lightningwhite.github.io/MACE/");
    expect(url.searchParams.get("code_challenge_method")).toBe("S256");
    expect(url.searchParams.get("code_challenge")).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(url.searchParams.get("state")).toMatch(/^[A-Za-z0-9_-]{20,}$/);
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("builds the authorize address from its parts", () => {
    const url = new URL(authorizeUrl(CONFIG, HOSTS, "https://x/", "s", "c"));
    expect(url.searchParams.get("state")).toBe("s");
  });

  it("sends the person to the app's install page, remembering the state", () => {
    const go = vi.fn();
    startInstall(CONFIG, HOSTS, go);
    const url = new URL(go.mock.calls[0]?.[0] as string);
    expect(url.origin + url.pathname).toBe("https://github.com/apps/mace-authoring/installations/new");
    const state = url.searchParams.get("state");
    history.replaceState(null, "", `/MACE/?code=c&state=${state}`);
    expect(returningFromGitHub()).toBe(true);
  });

  it("does not take a stranger's return for its own", () => {
    expect(returningFromGitHub("?code=c&state=s")).toBe(false);
    expect(returningFromGitHub("")).toBe(false);
  });
});

describe("coming back from GitHub", () => {
  async function leave() {
    const go = vi.fn();
    await startSignIn(CONFIG, HOSTS, go, "http://localhost:3000/MACE/");
    return new URL(go.mock.calls[0]?.[0] as string).searchParams.get("state");
  }

  it("trades the code for a token through the Worker, and keeps it", async () => {
    const state = await leave();
    history.replaceState(null, "", `/MACE/?code=thecode&state=${state}`);
    const worker = vi.fn(async () => new Response(JSON.stringify({ access_token: "ghu_secret" }), { status: 200 }));
    vi.stubGlobal("fetch", worker);

    const back = await finishSignInIfReturning(CONFIG);

    expect(back).toEqual({ token: "ghu_secret", fromInstall: false });
    expect(worker).toHaveBeenCalledTimes(1);
    const [address, init] = worker.mock.calls[0] as unknown as [string, RequestInit];
    expect(address).toBe("https://worker.example");
    expect(init.method).toBe("POST");
    const sent = JSON.parse(String(init.body)) as Record<string, string>;
    expect(sent.code).toBe("thecode");
    expect(sent.redirect_uri).toBe(`${location.origin}/MACE/`);
    expect(sent.code_verifier).toMatch(/^[A-Za-z0-9_-]{43}$/);
    expect(loadToken()).toBe("ghu_secret");
    // The code is out of the address bar and the wizard is where the person lands.
    expect(location.search).toBe("");
    expect(location.hash).toBe("#author");
  });

  it("asks the Worker only once however many times it is asked", async () => {
    const state = await leave();
    history.replaceState(null, "", `/MACE/?code=thecode&state=${state}`);
    const worker = vi.fn(async () => new Response(JSON.stringify({ access_token: "t" }), { status: 200 }));
    vi.stubGlobal("fetch", worker);
    await Promise.all([finishSignInIfReturning(CONFIG), finishSignInIfReturning(CONFIG)]);
    expect(worker).toHaveBeenCalledTimes(1);
  });

  it("refuses a code that this browser did not ask for", async () => {
    await leave();
    history.replaceState(null, "", "/MACE/?code=thecode&state=someone-elses");
    const worker = vi.fn();
    vi.stubGlobal("fetch", worker);
    await expect(finishSignInIfReturning(CONFIG)).rejects.toBeInstanceOf(SignInError);
    expect(worker).not.toHaveBeenCalled();
    expect(loadToken()).toBeNull();
  });

  it("says so when the person cancelled", async () => {
    const state = await leave();
    history.replaceState(null, "", `/MACE/?error=access_denied&state=${state}`);
    await expect(finishSignInIfReturning(CONFIG)).rejects.toThrow(/cancelled/);
  });

  it("says so, kindly, when the Worker refuses", async () => {
    const state = await leave();
    history.replaceState(null, "", `/MACE/?code=thecode&state=${state}`);
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ error: "bad_verification_code" }), { status: 400 }));
    await expect(finishSignInIfReturning(CONFIG)).rejects.toThrow(/Couldn't finish/);
    expect(loadToken()).toBeNull();
  });

  it("is nothing at all on an ordinary page load", async () => {
    const worker = vi.fn();
    vi.stubGlobal("fetch", worker);
    expect(await finishSignInIfReturning(CONFIG)).toBeNull();
    expect(worker).not.toHaveBeenCalled();
  });
});

describe("the kept token", () => {
  it("is forgotten on sign-out", async () => {
    const state = await (async () => {
      const go = vi.fn();
      await startSignIn(CONFIG, HOSTS, go, "http://localhost/");
      return new URL(go.mock.calls[0]?.[0] as string).searchParams.get("state");
    })();
    history.replaceState(null, "", `/MACE/?code=c&state=${state}`);
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ access_token: "t" }), { status: 200 }));
    await finishSignInIfReturning(CONFIG);
    expect(loadToken()).toBe("t");
    forgetToken();
    expect(loadToken()).toBeNull();
  });

  it("runs out when the app was set to expire tokens", () => {
    localStorage.setItem("mace.github.token", JSON.stringify({ token: "t", expiresAt: Date.now() - 1 }));
    expect(loadToken()).toBeNull();
    localStorage.setItem("mace.github.token", JSON.stringify({ token: "t", expiresAt: Date.now() + 60_000 }));
    expect(loadToken()).toBe("t");
  });
});

describe("a shared computer", () => {
  async function signIn(shared: boolean, token = "ghu_shared") {
    const go = vi.fn();
    await startSignIn(CONFIG, HOSTS, go, "http://localhost:3000/MACE/", shared);
    const state = new URL(go.mock.calls[0]?.[0] as string).searchParams.get("state");
    history.replaceState(null, "", `/MACE/?code=c&state=${state}`);
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ access_token: token }), { status: 200 }));
    resetReturn();
    await finishSignInIfReturning(CONFIG);
  }

  it("keeps the token in this tab only, and nowhere persistent, through the redirect", async () => {
    const go = vi.fn();
    await startSignIn(CONFIG, HOSTS, go, "http://localhost:3000/MACE/", true);
    // The choice rides the redirect in the tab's own storage, and no token exists yet.
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.getItem("mace.github.signin")).toContain('"shared":true');
    const state = new URL(go.mock.calls[0]?.[0] as string).searchParams.get("state");
    history.replaceState(null, "", `/MACE/?code=c&state=${state}`);
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ access_token: "ghu_shared" }), { status: 200 }));
    await finishSignInIfReturning(CONFIG);

    expect(loadToken()).toBe("ghu_shared");
    expect(isShared()).toBe(true);
    expect(localStorage.length).toBe(0);
    expect(sessionStorage.getItem("mace.github.signin")).toBeNull();
  });

  it("is signed in again on a reload of the tab, and signed out in a fresh one", async () => {
    await signIn(true);
    expect(loadToken()).toBe("ghu_shared"); // same tab, a reload
    sessionStorage.clear(); // closing the tab and opening another
    expect(loadToken()).toBeNull();
  });

  it("is not the default: an ordinary sign-in goes to localStorage only", async () => {
    await signIn(false, "ghu_mine");
    expect(JSON.parse(localStorage.getItem("mace.github.token") ?? "{}").token).toBe("ghu_mine");
    expect(sessionStorage.getItem("mace.github.token")).toBeNull();
    expect(isShared()).toBe(false);
  });

  it("replaces a remembered token rather than leaving it behind", async () => {
    await signIn(false, "ghu_old");
    await signIn(true, "ghu_new");
    expect(localStorage.getItem("mace.github.token")).toBeNull();
    expect(loadToken()).toBe("ghu_new");
  });

  it("reads the token from either store", () => {
    localStorage.setItem("mace.github.token", JSON.stringify({ token: "from-local" }));
    expect(loadToken()).toBe("from-local");
    localStorage.clear();
    sessionStorage.setItem("mace.github.token", JSON.stringify({ token: "from-session" }));
    expect(loadToken()).toBe("from-session");
  });

  it("signs out of both stores, and drops a half-finished sign-in", async () => {
    localStorage.setItem("mace.github.token", JSON.stringify({ token: "a" }));
    sessionStorage.setItem("mace.github.token", JSON.stringify({ token: "b" }));
    await startSignIn(CONFIG, HOSTS, vi.fn(), "http://localhost/", false);
    forgetToken();
    expect(loadToken()).toBeNull();
    expect(localStorage.getItem("mace.github.token")).toBeNull();
    expect(sessionStorage.getItem("mace.github.token")).toBeNull();
    expect(localStorage.getItem("mace.github.signin")).toBeNull();
  });

  it("keeps the mode when the install trip (which signs in too) goes out", () => {
    sessionStorage.setItem("mace.github.token", JSON.stringify({ token: "b" }));
    startInstall(CONFIG, HOSTS, vi.fn());
    expect(sessionStorage.getItem("mace.github.signin")).toContain('"shared":true');
    expect(localStorage.getItem("mace.github.signin")).toBeNull();
  });
});

describe("the Worker", () => {
  type Env = { ALLOWED_ORIGIN: string; GITHUB_CLIENT_ID: string; GITHUB_CLIENT_SECRET: string };
  const env: Env = {
    ALLOWED_ORIGIN: "https://lightningwhite.github.io",
    GITHUB_CLIENT_ID: "Iv1.abc",
    GITHUB_CLIENT_SECRET: "shh",
  };

  async function worker() {
    // The Worker lives beside web/, outside what the test runner will import,
    // and is one plain ES module: read it and take its default export. This is
    // our own file in a test, never author content.
    const source = readFileSync(resolve(import.meta.dirname, "../../../../worker/index.js"), "utf8");
    const made = new Function(source.replace("export default", "return ")) as () => {
      fetch: (request: Request, env: Env) => Promise<Response>;
    };
    return made();
  }

  function ask(origin: string | null, body: unknown, method = "POST") {
    return new Request("https://worker.example/", {
      method,
      headers: { ...(origin === null ? {} : { Origin: origin }), "Content-Type": "application/json" },
      ...(method === "POST" ? { body: JSON.stringify(body) } : {}),
    });
  }

  it("swaps a code for a token, with the secret, for the Pages origin", async () => {
    const upstream = vi.fn(async () => new Response(JSON.stringify({ access_token: "ghu_x", refresh_token: "r", expires_in: 28800 })));
    vi.stubGlobal("fetch", upstream);
    const res = await (await worker()).fetch(
      ask(env.ALLOWED_ORIGIN, { code: "c", redirect_uri: "https://lightningwhite.github.io/MACE/", code_verifier: "v" }),
      env,
    );
    expect(res.status).toBe(200);
    expect(res.headers.get("Access-Control-Allow-Origin")).toBe(env.ALLOWED_ORIGIN);
    // The refresh token is never handed on.
    expect(await res.json()).toEqual({ access_token: "ghu_x", expires_in: 28800 });
    const [address, init] = upstream.mock.calls[0] as unknown as [string, RequestInit];
    expect(address).toBe("https://github.com/login/oauth/access_token");
    expect(JSON.parse(String(init.body))).toEqual({
      client_id: "Iv1.abc",
      client_secret: "shh",
      code: "c",
      redirect_uri: "https://lightningwhite.github.io/MACE/",
      code_verifier: "v",
    });
  });

  it("allows localhost for development, and nobody else", async () => {
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ access_token: "t" })));
    const mine = await (await worker()).fetch(ask("http://localhost:5173", { code: "c", redirect_uri: "http://localhost:5173/" }), env);
    expect(mine.status).toBe(200);
    const evil = await (await worker()).fetch(ask("https://evil.example", { code: "c", redirect_uri: "https://evil.example/" }), env);
    expect(evil.status).toBe(403);
    expect(evil.headers.get("Access-Control-Allow-Origin")).toBeNull();
    const none = await (await worker()).fetch(ask(null, { code: "c", redirect_uri: "https://lightningwhite.github.io/" }), env);
    expect(none.status).toBe(403);
  });

  it("refuses a redirect that goes somewhere else, without calling GitHub", async () => {
    const upstream = vi.fn();
    vi.stubGlobal("fetch", upstream);
    const res = await (await worker()).fetch(ask(env.ALLOWED_ORIGIN, { code: "c", redirect_uri: "https://evil.example/" }), env);
    expect(res.status).toBe(400);
    expect(upstream).not.toHaveBeenCalled();
  });

  it("does nothing but POST", async () => {
    const res = await (await worker()).fetch(ask(env.ALLOWED_ORIGIN, null, "GET"), env);
    expect(res.status).toBe(405);
    const pre = await (await worker()).fetch(ask(env.ALLOWED_ORIGIN, null, "OPTIONS"), env);
    expect(pre.status).toBe(204);
  });

  it("passes GitHub's refusal on without the secret in it", async () => {
    vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ error: "bad_verification_code", error_description: "The code passed is incorrect or expired." })));
    const res = await (await worker()).fetch(ask(env.ALLOWED_ORIGIN, { code: "c", redirect_uri: "https://lightningwhite.github.io/MACE/" }), env);
    expect(res.status).toBe(400);
    expect(JSON.stringify(await res.json())).not.toContain("shh");
  });
});
