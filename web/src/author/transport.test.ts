/**
 * Where the wizard answers from.
 *
 * `mace author --web` answers `/api/author` over HTTP; a static build has
 * nothing there and the same routes run in a worker in the tab. These tests
 * stand in for both ends — a fetch stub for the server, a fake worker for the
 * tab — and check that the client picks, sticks, and words a refusal the same
 * way whichever answered. Booting the real thing is `npm run check:pyodide`.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { fakeStudio } from "../test/authorWire";
import * as tab from "../local/engine";
import * as api from "./api";
import { StudioError } from "./api";

const asked: { method: string; path: string; body: string | undefined }[] = [];

function fakeTab(reply: (path: string) => { status: number; body?: unknown; detail?: string }) {
  vi.spyOn(tab, "localAuthoring").mockImplementation(() => ({
    request: async (method, path, body) => {
      asked.push({ method, path, body });
      return reply(path) as never;
    },
  }));
}

beforeEach(() => {
  asked.length = 0;
  api.resetTransport();
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("choosing a transport", () => {
  it("goes over HTTP when a wizard answers there", async () => {
    vi.stubGlobal("fetch", fakeStudio().fetcher);
    fakeTab(() => ({ status: 200, body: {} }));
    await api.desk();
    expect(api.whereAuthoring()).toBe("remote");
    expect(asked).toEqual([]);
  });

  it("falls through to the tab when the host answers with a page", async () => {
    vi.stubGlobal(
      "fetch",
      async () => new Response("<html>404</html>", { status: 404 }),
    );
    fakeTab(() => ({ status: 200, body: { open: false } }));
    expect(await api.desk()).toEqual({ open: false });
    expect(api.whereAuthoring()).toBe("local");
    expect(asked).toEqual([{ method: "GET", path: "", body: undefined }]);
  });

  it("falls through to the tab when a single-page host hands back its index", async () => {
    vi.stubGlobal("fetch", async () => new Response("<!doctype html>", { status: 200 }));
    fakeTab(() => ({ status: 200, body: { games: [] } }));
    expect(await api.games()).toEqual({ games: [] });
    expect(api.whereAuthoring()).toBe("local");
  });

  it("falls through to the tab when nothing is listening at all", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 200, body: { games: [] } }));
    await api.games();
    expect(api.whereAuthoring()).toBe("local");
  });

  it("stays in the tab once it has gone there", async () => {
    const fetcher = vi.fn(async () => new Response("<html/>", { status: 404 }));
    vi.stubGlobal("fetch", fetcher);
    fakeTab(() => ({ status: 200, body: {} }));
    await api.games();
    await api.libraries();
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(asked.map((one) => one.path)).toEqual(["/games", "/libraries"]);
  });

  it("does not leave a server it has found because it went quiet", async () => {
    vi.stubGlobal("fetch", fakeStudio().fetcher);
    await api.desk();
    vi.stubGlobal("fetch", () => Promise.reject(new Error("gone")));
    fakeTab(() => ({ status: 200, body: {} }));
    await expect(api.games()).rejects.toMatchObject({ status: 0 });
    expect(asked).toEqual([]);
  });

  it("sends the method and the body to the tab as text", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 200, body: {} }));
    await api.openGame("peasants-quest");
    await api.remove("locations", "inn");
    expect(asked).toEqual([
      {
        method: "POST",
        path: "/open",
        body: JSON.stringify({ pack: "peasants-quest", discard: false }),
      },
      { method: "DELETE", path: "/objects/locations/inn", body: undefined },
    ]);
  });
});

describe("refusals", () => {
  it("map the same from the tab as from the server", async () => {
    vi.stubGlobal("fetch", fakeStudio({ refuse: "`fenmoor` is already there" }).fetcher);
    const fromServer = await api.exportPack().catch((error: unknown) => error);

    api.resetTransport();
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 400, detail: "`fenmoor` is already there" }));
    const fromTab = await api.exportPack().catch((error: unknown) => error);

    expect(fromServer).toBeInstanceOf(StudioError);
    expect(fromTab).toBeInstanceOf(StudioError);
    expect(fromTab).toMatchObject({
      message: (fromServer as StudioError).message,
      status: (fromServer as StudioError).status,
    });
  });

  it("carry a 409 from a playtest the tab cannot open", async () => {
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 409, detail: "playtesting is off" }));
    await expect(
      api.playtest({} as Parameters<typeof api.playtest>[0]),
    ).rejects.toMatchObject({ status: 409, message: "playtesting is off" });
  });
});

describe("asking the browser to keep the work", () => {
  function storage(persist: () => Promise<boolean>) {
    vi.stubGlobal("navigator", { storage: { persist } });
    const kept = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => kept.get(key) ?? null,
      setItem: (key: string, value: string) => void kept.set(key, value),
    });
  }

  it("asks once when the wizard first runs in the tab, and not again", async () => {
    const persist = vi.fn(async () => true);
    storage(persist);
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 200, body: {} }));

    await api.games();
    await api.libraries();
    expect(persist).toHaveBeenCalledTimes(1);

    // A new page load remembers it was asked.
    api.resetTransport();
    await api.games();
    expect(persist).toHaveBeenCalledTimes(1);
  });

  it("does not ask when the server has the projects", async () => {
    const persist = vi.fn(async () => true);
    storage(persist);
    vi.stubGlobal("fetch", fakeStudio().fetcher);
    await api.desk();
    expect(persist).not.toHaveBeenCalled();
  });

  it("carries on when the browser has no storage manager", async () => {
    vi.stubGlobal("navigator", {});
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    fakeTab(() => ({ status: 200, body: { games: [] } }));
    await expect(api.games()).resolves.toEqual({ games: [] });
  });
});
