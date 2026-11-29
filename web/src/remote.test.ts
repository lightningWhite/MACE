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
  asked,
  download,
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
