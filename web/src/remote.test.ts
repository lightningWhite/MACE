/**
 * Playing from a link: what is accepted, and what is fetched.
 *
 * The link is untrusted input, so most of what follows is a list of things it
 * must not be allowed to say.
 */

import { describe, expect, it, vi } from "vitest";

import {
  LinkError,
  MAX_DOWNLOAD_BYTES,
  MAX_FILES,
  MAX_INDEX_BYTES,
  asked,
  download,
  downloadPublished,
  parseGame,
  rawBase,
  rawUrl,
} from "./remote";

const UP = "." + ".";

describe("a game link", () => {
  it("names the owner, repo and zip", () => {
    const link = parseGame("github:ada/mace-games/games/old-road.zip");
    expect(link.owner).toBe("ada");
    expect(link.repo).toBe("mace-games");
    expect(link.path).toBe("games/old-road.zip");
    expect(link.ref).toBeUndefined();
    expect(link.repoUrl).toBe("https://github.com/ada/mace-games");
    expect(link.dir).toBe("/remote/ada/mace-games/games/old-road");
  });

  it("may name a branch, tag or commit", () => {
    expect(parseGame("github:ada/g/x.zip@v1.2").ref).toBe("v1.2");
    expect(parseGame("github:ada/g/x.zip@feature/new-map").ref).toBe("feature/new-map");
    expect(parseGame(`github:ada/g/x.zip@${"a".repeat(40)}`).ref).toHaveLength(40);
  });

  it("keys saves by where the game lives, not by which version", () => {
    const one = parseGame("github:Ada/G/Games/X.zip@main");
    const two = parseGame("github:ada/g/games/x.zip@v2");
    expect(one.key).toBe("github:ada/g/games/x.zip");
    expect(one.key).toBe(two.key);
  });

  it("is read from the page's query string", () => {
    expect(asked("")).toBeNull();
    expect(asked("?other=1")).toBeNull();
    const found = asked("?game=github%3Aada%2Fg%2Fx.zip");
    expect(found !== null && "link" in found && found.link.repo).toBe("g");
  });

  it.each([
    ["not github", "gitlab:ada/g/x.zip"],
    ["a bare url", "https://evil.example/x.zip"],
    ["no scheme", "ada/g/x.zip"],
    ["no path", "github:ada/g"],
    ["an empty owner", "github:/g/x.zip"],
    ["an owner that starts with a dash", "github:-ada/g/x.zip"],
    ["an owner with a dot", "github:a.da/g/x.zip"],
    ["an owner over 39 characters", `github:${"a".repeat(40)}/g/x.zip`],
    ["a repo of dots", `github:ada/${UP}/x.zip`],
    ["a repo with spaces", "github:ada/my repo/x.zip"],
    ["a path that climbs", `github:ada/g/${UP}/${UP}/x.zip`],
    ["a path with a hidden climb", `github:ada/g/a/${UP}/x.zip`],
    ["an empty path segment", "github:ada/g/a//x.zip"],
    ["a path with a backslash", "github:ada/g/a\\x.zip"],
    ["a path with a query", "github:ada/g/x.zip?token=1"],
    ["a path with an encoded slash", "github:ada/g/a%2Fb/x.zip"],
    ["something that is not a zip", "github:ada/g/pack.yml"],
    ["a directory", "github:ada/g/games/old-road"],
    ["an empty ref", "github:ada/g/x.zip@"],
    ["a ref that climbs", `github:ada/g/x.zip@${UP}/${UP}`],
    ["a ref with a space", "github:ada/g/x.zip@a b"],
    ["a ref that is an option", "github:ada/g/x.zip@-x"],
    ["a ref over 100 characters", `github:ada/g/x.zip@${"a".repeat(101)}`],
  ])("is refused with %s", (_what, value) => {
    expect(() => parseGame(value)).toThrow(LinkError);
    try {
      parseGame(value);
    } catch (error) {
      expect((error as LinkError).kind).toBe("invalid");
    }
  });

  it("explains itself when it is refused", () => {
    expect(() => parseGame("gitlab:ada/g/x.zip")).toThrow(/github:owner\/repo/);
  });

  it("is reported by `asked` rather than thrown", () => {
    const found = asked("?game=nonsense");
    expect(found !== null && "error" in found).toBe(true);
  });
});

describe("where raw files are read from", () => {
  const here = { hostname: "lightningwhite.github.io" };

  it("is GitHub, with HEAD standing for the default branch", () => {
    const link = parseGame("github:ada/g/games/x.zip");
    expect(rawBase({ ...here, search: "" })).toBe("https://raw.githubusercontent.com");
    expect(rawUrl(link)).toBe("https://raw.githubusercontent.com/ada/g/HEAD/games/x.zip");
    expect(rawUrl(parseGame("github:ada/g/x.zip@v2"))).toContain("/ada/g/v2/x.zip");
  });

  it("may be redirected, but only on a page served from this machine", () => {
    const search = "?raw=http://localhost:8123/fixtures/";
    expect(rawBase({ hostname: "localhost", search })).toBe("http://localhost:8123/fixtures");
    expect(rawBase({ ...here, search })).toBe("https://raw.githubusercontent.com");
  });

  it("may not be redirected to somewhere that is not this machine", () => {
    const search = "?raw=https://evil.example/";
    expect(rawBase({ hostname: "localhost", search })).toBe("https://raw.githubusercontent.com");
    expect(rawBase({ hostname: "localhost", search: "?raw=nonsense" })).toBe(
      "https://raw.githubusercontent.com",
    );
  });
});

describe("downloading", () => {
  const link = parseGame("github:ada/g/games/x.zip");
  const answering = (response: Response) => vi.fn(() => Promise.resolve(response));

  it("returns the bytes and asks for them fresh", async () => {
    const fetcher = answering(new Response(new Uint8Array([80, 75, 3, 4])));
    const bytes = await download(link, "https://raw.example", fetcher);
    expect(Array.from(bytes)).toEqual([80, 75, 3, 4]);
    expect(fetcher).toHaveBeenCalledWith("https://raw.example/ada/g/HEAD/games/x.zip", {
      cache: "no-store",
    });
  });

  it("says when there is no such file", async () => {
    const fetcher = answering(new Response("404: Not Found", { status: 404 }));
    await expect(download(link, undefined, fetcher)).rejects.toMatchObject({
      kind: "notfound",
      message: expect.stringContaining("no games/x.zip in ada/g"),
    });
  });

  it("says when GitHub is unhappy", async () => {
    const fetcher = answering(new Response("", { status: 429, statusText: "Slow down" }));
    await expect(download(link, undefined, fetcher)).rejects.toMatchObject({
      kind: "http",
      message: expect.stringContaining("429"),
    });
  });

  it("says when the network is down, and that nothing is kept for offline", async () => {
    const fetcher = vi.fn(() => Promise.reject(new TypeError("Failed to fetch")));
    await expect(download(link, undefined, fetcher)).rejects.toMatchObject({
      kind: "network",
      message: expect.stringMatching(/not kept for offline/),
    });
  });

  it("refuses a file that says it is too big, without reading it", async () => {
    const response = new Response("x", {
      headers: { "content-length": String(MAX_DOWNLOAD_BYTES + 1) },
    });
    const body = vi.spyOn(response, "arrayBuffer");
    await expect(download(link, undefined, answering(response))).rejects.toMatchObject({
      kind: "toobig",
    });
    expect(body).not.toHaveBeenCalled();
  });

  it("refuses a file that is too big whatever it says", async () => {
    const fetcher = answering(new Response(new Uint8Array(MAX_DOWNLOAD_BYTES + 1)));
    await expect(download(link, undefined, fetcher)).rejects.toMatchObject({
      kind: "toobig",
    });
  });
});

describe("a published game's short link", () => {
  it("names the owner and the game's id, in the mace-games repo", () => {
    const link = parseGame("github:ada/mace-games/old-road");
    expect(link).toMatchObject({
      kind: "published",
      id: "old-road",
      owner: "ada",
      repo: "mace-games",
      ref: undefined,
      key: "github:ada/mace-games/old-road",
      repoUrl: "https://github.com/ada/mace-games",
      dir: "/remote/ada/mace-games/old-road",
    });
  });

  it("may name a branch, tag or commit, and is a zip link no longer", () => {
    expect(parseGame(`github:ada/mace-games/old-road@${"a".repeat(40)}`).ref).toHaveLength(40);
    expect(parseGame("github:ada/mace-games/old-road@v2").ref).toBe("v2");
    expect(parseGame("github:ada/mace-games/old-road.zip").kind).toBe("zip");
    expect(parseGame("github:ada/g/x.zip").kind).toBe("zip");
  });

  it("keys saves by where the game lives, lower-cased", () => {
    expect(parseGame("github:Ada/mace-games/old-road@main").key).toBe(
      parseGame("github:ada/mace-games/old-road@v2").key,
    );
  });

  it.each([
    ["another repository", "github:ada/games/old-road"],
    ["a repository that only looks similar", "github:ada/mace-games2/old-road"],
    ["an upper-case id", "github:ada/mace-games/Old-Road"],
    ["an id with a dot", "github:ada/mace-games/old.road"],
    ["an id that is a file", "github:ada/mace-games/pack.yml"],
    ["an id that climbs", `github:ada/mace-games/${UP}`],
    ["an id that starts with a dash", "github:ada/mace-games/-x"],
    ["an id with a space", "github:ada/mace-games/old road"],
    ["an id with a query", "github:ada/mace-games/old-road?x=1"],
    ["an id with an underscore", "github:ada/mace-games/old_road"],
    ["an id over 63 characters", `github:ada/mace-games/${"a".repeat(64)}`],
    ["a deeper path", "github:ada/mace-games/games/old-road"],
    ["an empty ref", "github:ada/mace-games/old-road@"],
    ["a ref that climbs", `github:ada/mace-games/old-road@${UP}/${UP}`],
    ["a ref that is an option", "github:ada/mace-games/old-road@-x"],
    ["an owner with a dot", "github:a.da/mace-games/old-road"],
  ])("is refused with %s", (_what, value) => {
    expect(() => parseGame(value)).toThrow(LinkError);
    try {
      parseGame(value);
    } catch (error) {
      expect((error as LinkError).kind).toBe("invalid");
    }
  });

  it("explains the short form when it is refused", () => {
    expect(() => parseGame("github:ada/games/old-road")).toThrow(/mace-games/);
  });
});

describe("downloading a published game", () => {
  const link = parseGame("github:ada/mace-games/old-road");
  const BASE = "https://raw.example";
  const index = (games: unknown) => JSON.stringify({ games });
  const entry = (files: unknown = ["pack.yml", "people/hero.yml"]) => ({ id: "old-road", name: "Old Road", files });

  /** A raw server: path (after the base) to a body or a status. */
  function server(routes: Record<string, string | Uint8Array | number>) {
    return vi.fn(async (url: RequestInfo | URL, _init?: RequestInit) => {
      const path = String(url).slice(BASE.length);
      const found = routes[path];
      if (found === undefined || typeof found === "number") {
        return new Response("404: Not Found", { status: found ?? 404 });
      }
      return new Response(found as BodyInit);
    });
  }
  const text = (bytes: Uint8Array) => new TextDecoder().decode(bytes);

  it("reads games.json, then exactly the files it lists, fresh", async () => {
    const fetcher = server({
      "/ada/mace-games/HEAD/games.json": index([{ id: "other", files: ["pack.yml"] }, entry()]),
      "/ada/mace-games/HEAD/old-road/pack.yml": "id: old-road\n",
      "/ada/mace-games/HEAD/old-road/people/hero.yml": "hero\n",
    });
    const files = await downloadPublished(link, BASE, fetcher as unknown as typeof fetch);
    expect(files.map((one) => one.path)).toEqual(["pack.yml", "people/hero.yml"]);
    expect(text(files[1]?.bytes ?? new Uint8Array())).toBe("hero\n");
    expect(fetcher.mock.calls.map((call) => String(call[0]).slice(BASE.length))).toEqual([
      "/ada/mace-games/HEAD/games.json",
      "/ada/mace-games/HEAD/old-road/pack.yml",
      "/ada/mace-games/HEAD/old-road/people/hero.yml",
    ]);
    for (const call of fetcher.mock.calls) expect(call[1]).toEqual({ cache: "no-store" });
  });

  it("reads at the ref the link names", async () => {
    const pinned = parseGame("github:ada/mace-games/old-road@abc123");
    const fetcher = server({
      "/ada/mace-games/abc123/games.json": index([entry(["pack.yml"])]),
      "/ada/mace-games/abc123/old-road/pack.yml": "x",
    });
    const files = await downloadPublished(pinned, BASE, fetcher as unknown as typeof fetch);
    expect(files).toHaveLength(1);
  });

  it("says there is no such game, and what there is", async () => {
    const fetcher = server({
      "/ada/mace-games/HEAD/games.json": index([{ id: "aaa", files: ["pack.yml"] }, { id: "bbb", files: ["pack.yml"] }]),
    });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "notfound",
      message: expect.stringMatching(/no game “old-road” in ada\/mace-games\. It has: aaa, bbb/),
    });
  });

  it("says when nothing has been published at all", async () => {
    const fetcher = server({ "/ada/mace-games/HEAD/games.json": index([]) });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "notfound",
      message: expect.stringContaining("Nothing has been published"),
    });
  });

  it("says when games.json is missing, or the repository is not public", async () => {
    await expect(downloadPublished(link, BASE, server({}) as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "notfound",
      message: expect.stringMatching(/no games\.json in ada\/mace-games.*public/s),
    });
  });

  it("says when GitHub is unhappy, and when the network is down", async () => {
    await expect(
      downloadPublished(link, BASE, server({ "/ada/mace-games/HEAD/games.json": 429 }) as unknown as typeof fetch),
    ).rejects.toMatchObject({ kind: "http", message: expect.stringContaining("429") });
    const down = vi.fn(() => Promise.reject(new TypeError("Failed to fetch")));
    await expect(downloadPublished(link, BASE, down as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "network",
    });
  });

  it.each([
    ["not JSON", "<html>"],
    ["not an object", "[]"],
    ["no games list", "{}"],
    ["games that is not a list", '{"games": 3}'],
    ["an entry that is not an object", '{"games": [1]}'],
    ["an entry with no id", '{"games": [{}]}'],
  ])("refuses a games.json that is %s", async (_what, body) => {
    const fetcher = server({ "/ada/mace-games/HEAD/games.json": body });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "game",
      message: expect.stringContaining("not something MACE wrote"),
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["no file list", { id: "old-road", name: "Old Road" }],
    ["an empty file list", entry([])],
    ["a file list that is not strings", entry(["pack.yml", 3])],
    ["a file that climbs", entry(["pack.yml", `${UP}/x.yml`])],
    ["a file inside a climb", entry(["pack.yml", `a/${UP}/x.yml`])],
    ["an absolute file", entry(["pack.yml", "/etc/x"])],
    ["a file with a backslash", entry(["pack.yml", "a\\b.yml"])],
    ["a file with a space", entry(["pack.yml", "a b.yml"])],
    ["a file with a query", entry(["pack.yml", "a.yml?x=1"])],
    ["a file with an encoded slash", entry(["pack.yml", "a%2Fb.yml"])],
    ["a full URL", entry(["pack.yml", "https://evil.example/x.yml"])],
    ["an empty segment", entry(["pack.yml", "a//b.yml"])],
    ["no pack.yml", entry(["people/hero.yml"])],
    ["a file listed twice", entry(["pack.yml", "pack.yml"])],
  ])("refuses an entry with %s, before fetching any file", async (_what, one) => {
    const fetcher = server({ "/ada/mace-games/HEAD/games.json": index([one]) });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toBeInstanceOf(LinkError);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("refuses an entry that lists too many files", async () => {
    const many = ["pack.yml", ...Array.from({ length: MAX_FILES }, (_, i) => `f${i}.yml`)];
    const fetcher = server({ "/ada/mace-games/HEAD/games.json": index([entry(many)]) });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "toobig",
    });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("says which listed file is missing", async () => {
    const fetcher = server({
      "/ada/mace-games/HEAD/games.json": index([entry()]),
      "/ada/mace-games/HEAD/old-road/pack.yml": "x",
    });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "notfound",
      message: expect.stringContaining("old-road/people/hero.yml"),
    });
  });

  it("refuses a games.json that is too big, without reading it", async () => {
    const response = new Response("x", { headers: { "content-length": String(MAX_INDEX_BYTES + 1) } });
    const body = vi.spyOn(response, "arrayBuffer");
    await expect(
      downloadPublished(link, BASE, vi.fn(async () => response) as unknown as typeof fetch),
    ).rejects.toMatchObject({ kind: "toobig" });
    expect(body).not.toHaveBeenCalled();
  });

  it("refuses a game that adds up to more than 5 MB, however it is split", async () => {
    const half = new Uint8Array(Math.floor(MAX_DOWNLOAD_BYTES / 2) + 1);
    const fetcher = server({
      "/ada/mace-games/HEAD/games.json": index([entry()]),
      "/ada/mace-games/HEAD/old-road/pack.yml": half,
      "/ada/mace-games/HEAD/old-road/people/hero.yml": half,
    });
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "toobig",
    });
  });

  it("refuses a single file that announces more than is left", async () => {
    const big = new Response("x", { headers: { "content-length": String(MAX_DOWNLOAD_BYTES + 1) } });
    const spy = vi.spyOn(big, "arrayBuffer");
    const fetcher = vi.fn(async (url: RequestInfo | URL) =>
      String(url).endsWith("games.json") ? new Response(index([entry(["pack.yml"])])) : big,
    );
    await expect(downloadPublished(link, BASE, fetcher as unknown as typeof fetch)).rejects.toMatchObject({
      kind: "toobig",
    });
    expect(spy).not.toHaveBeenCalled();
  });
});
