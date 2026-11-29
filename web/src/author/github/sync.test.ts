/**
 * Saving, pulling, opening and publishing, against a fake GitHub that refuses
 * a branch move that is not a fast-forward, as the real one does.
 */

import { beforeEach, describe, expect, it } from "vitest";

import { GitHub, type Repo } from "./client";
import { FakeGitHub } from "./fakeGitHub";
import {
  Conflict,
  NothingThere,
  Stale,
  blobSha,
  listGames,
  publish,
  pull,
  save,
  textToBase64,
  type ProjectFile,
  type Published,
} from "./sync";

const HOSTS = { api: "https://api.github.com", web: "https://github.com" };

function files(list: Record<string, string>): ProjectFile[] {
  return Object.entries(list).map(([path, text]) => ({ path, data: textToBase64(text) }));
}

let fake: FakeGitHub;
let gh: GitHub;
let repo: Repo;

beforeEach(async () => {
  fake = new FakeGitHub();
  fake.addRepo("mace-projects");
  gh = new GitHub("tok", HOSTS, fake.fetch);
  const found = await gh.repo("ada", "mace-projects");
  if (found === null) throw new Error("fake repo missing");
  repo = found;
  fake.calls.length = 0;
});

const TINY = {
  "pack.yml": "id: tiny\n",
  "locations.yml": "locations: []\n",
  ".mace/project.yml": "pitch: a tiny game\n",
  ".mace/reviewed/locations.yml": "locations: []\n",
};

describe("blobSha", () => {
  it("is the sha1 git would give", async () => {
    // `printf 'hello\n' | git hash-object --stdin`
    expect(await blobSha(btoa("hello\n"))).toBe("ce013625030ba8dba906f756967f9e9ca394464a");
  });
});

describe("save", () => {
  it("makes one commit of the whole project, .mace included, under the game's id", async () => {
    const done = await save(gh, repo, "tiny", files(TINY), null);

    expect(done.outcome).toBe("saved");
    expect(fake.paths("mace-projects").filter((p) => p !== "README.md")).toEqual(
      Object.keys(TINY)
        .map((p) => `tiny/${p}`)
        .sort(),
    );
    expect(fake.read("mace-projects", "tiny/.mace/project.yml")).toBe("pitch: a tiny game\n");
    // The empty repo got a first commit so it could take blobs, then exactly one of ours.
    expect(fake.commitCount("mace-projects")).toBe(2);
  });

  it("calls blobs, then a tree, then a commit, then moves the ref with force: false", async () => {
    await save(gh, repo, "tiny", files(TINY), null);
    const calls = fake.calls.filter((c) => c.method !== "GET");
    const sequence = calls.map((c) => `${c.method} ${c.path}`);
    expect(sequence[0]).toBe("PUT /repos/ada/mace-projects/contents/README.md");
    expect(sequence.slice(1, 5)).toEqual(Array(4).fill("POST /repos/ada/mace-projects/git/blobs"));
    expect(sequence.slice(5)).toEqual([
      "POST /repos/ada/mace-projects/git/trees",
      "POST /repos/ada/mace-projects/git/commits",
      "PATCH /repos/ada/mace-projects/git/refs/heads/main",
    ]);
    const tree = calls.find((c) => c.path.endsWith("/git/trees"));
    const entries = (tree?.body?.tree ?? []) as { path: string; mode: string; type: string }[];
    expect(entries.map((e) => e.path).sort()).toEqual(
      Object.keys(TINY)
        .map((p) => `tiny/${p}`)
        .sort(),
    );
    expect(entries.every((e) => e.mode === "100644" && e.type === "blob")).toBe(true);
    const ref = calls.at(-1);
    expect(ref?.body?.force).toBe(false);
    const commit = calls.find((c) => c.path.endsWith("/git/commits"));
    expect((commit?.body?.parents as string[]).length).toBe(1);
  });

  it("sends every request without a cache", async () => {
    const seen: RequestInit[] = [];
    const spy: typeof fetch = (input, init) => {
      seen.push(init ?? {});
      return fake.fetch(input, init);
    };
    await save(new GitHub("tok", HOSTS, spy), repo, "tiny", files(TINY), null);
    expect(seen.length).toBeGreaterThan(5);
    expect(seen.every((init) => init.cache === "no-store")).toBe(true);
    expect(seen.every((init) => (init.headers as Record<string, string>).Authorization === "Bearer tok")).toBe(true);
  });

  it("uploads only what changed, and takes away what was deleted", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    fake.calls.length = 0;
    const { "locations.yml": _gone, ...rest } = TINY;
    const next = await save(gh, repo, "tiny", files({ ...rest, "pack.yml": "id: tiny\nversion: 0.2.0\n" }), first.synced);

    expect(next.outcome).toBe("saved");
    expect(fake.calls.filter((c) => c.path.endsWith("/git/blobs"))).toHaveLength(1);
    expect(fake.paths("mace-projects")).not.toContain("tiny/locations.yml");
    expect(fake.read("mace-projects", "tiny/pack.yml")).toContain("0.2.0");
  });

  it("makes no commit when GitHub already has exactly this", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    const before = fake.commitCount("mace-projects");
    const again = await save(gh, repo, "tiny", files(TINY), first.synced);
    expect(again.outcome).toBe("nothing");
    expect(fake.commitCount("mace-projects")).toBe(before);
  });

  it("leaves other games alone", async () => {
    await fake.push("mace-projects", { "other/pack.yml": "id: other\n" });
    await save(gh, repo, "tiny", files(TINY), null);
    expect(fake.read("mace-projects", "other/pack.yml")).toBe("id: other\n");
  });

  it("refuses when GitHub has changes this device has not seen, and changes nothing", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    const before = fake.commitCount("mace-projects");

    const attempt = save(gh, repo, "tiny", files({ ...TINY, "pack.yml": "id: tiny\nmine: 1\n" }), first.synced);
    await expect(attempt).rejects.toBeInstanceOf(Stale);
    await expect(attempt).rejects.toMatchObject({ changed: ["locations.yml"], conflicts: [] });
    expect(fake.commitCount("mace-projects")).toBe(before);
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: [theirs]\n");
  });

  it("names the files changed on both sides", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    await expect(
      save(gh, repo, "tiny", files({ ...TINY, "locations.yml": "locations: [mine]\n" }), first.synced),
    ).rejects.toMatchObject({ conflicts: ["locations.yml"] });
  });

  it("refuses a first save over a different copy that is already there", async () => {
    await fake.push("mace-projects", { "tiny/pack.yml": "id: tiny\nelsewhere: true\n" });
    await expect(save(gh, repo, "tiny", files(TINY), null)).rejects.toBeInstanceOf(Stale);
  });

  it("refuses, and does not move the branch, if somebody saves between the read and the move", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    fake.racing = () => fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    await expect(
      save(gh, repo, "tiny", files({ ...TINY, "pack.yml": "id: tiny\nmine: 1\n" }), first.synced),
    ).rejects.toMatchObject({ changed: [] });
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: [theirs]\n");
    expect(fake.read("mace-projects", "tiny/pack.yml")).toBe("id: tiny\n");
  });

  it("goes ahead over their changes only when told to", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    const done = await save(gh, repo, "tiny", files(TINY), first.synced, true);
    expect(done.outcome).toBe("saved");
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: []\n");
  });
});

describe("pull", () => {
  it("fetches only what GitHub changed, and says how to remember it", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    fake.calls.length = 0;

    const plan = await pull(gh, repo, "tiny", files(TINY), first.synced);
    expect(plan.files).toEqual(files({ "locations.yml": "locations: [theirs]\n" }));
    expect(plan.deleted).toEqual([]);
    expect(fake.calls.filter((c) => c.path.includes("/git/blobs/"))).toHaveLength(1);
    expect(Object.keys(plan.synced.files).sort()).toEqual(Object.keys(TINY).sort());
  });

  it("leaves files changed only here alone", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    const plan = await pull(gh, repo, "tiny", files({ ...TINY, "pack.yml": "id: tiny\nmine: 1\n" }), first.synced);
    expect(plan.files.map((f) => f.path)).toEqual(["locations.yml"]);
  });

  it("removes what GitHub dropped, but not what was never there", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": null });
    const plan = await pull(gh, repo, "tiny", files({ ...TINY, "new-here.yml": "x: 1\n" }), first.synced);
    expect(plan.deleted).toEqual(["locations.yml"]);
  });

  it("will not replace a file changed on both sides without being told", async () => {
    const first = await save(gh, repo, "tiny", files(TINY), null);
    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    const mine = files({ ...TINY, "locations.yml": "locations: [mine]\n" });

    await expect(pull(gh, repo, "tiny", mine, first.synced)).rejects.toBeInstanceOf(Conflict);
    await expect(pull(gh, repo, "tiny", mine, first.synced)).rejects.toMatchObject({ paths: ["locations.yml"] });
    const plan = await pull(gh, repo, "tiny", mine, first.synced, true);
    expect(plan.files.map((f) => f.path)).toEqual(["locations.yml"]);
  });

  it("says plainly when GitHub has nothing for the game", async () => {
    await expect(pull(gh, repo, "tiny", [], null)).rejects.toBeInstanceOf(NothingThere);
    await fake.push("mace-projects", { "other/pack.yml": "id: other\n" });
    await expect(pull(gh, repo, "tiny", [], null)).rejects.toBeInstanceOf(NothingThere);
  });

  it("brings in a whole game that is not here yet", async () => {
    await save(gh, repo, "tiny", files(TINY), null);
    const plan = await pull(gh, repo, "tiny", [], null);
    expect(plan.files.map((f) => f.path).sort()).toEqual(Object.keys(TINY).sort());
    expect(plan.files.find((f) => f.path === "pack.yml")?.data).toBe(textToBase64("id: tiny\n"));
  });
});

describe("listGames", () => {
  it("lists the folders that hold a pack.yml", async () => {
    expect(await listGames(gh, repo)).toEqual([]);
    await fake.push("mace-projects", {
      "b/pack.yml": "id: b\n",
      "a/pack.yml": "id: a\n",
      "a/.mace/pack.yml": "no\n",
      "notes/readme.md": "x\n",
    });
    expect(await listGames(gh, repo)).toEqual(["a", "b"]);
  });
});

describe("publish", () => {
  const PUBLISHED: Published = {
    id: "tiny",
    manifest: { name: "Tiny", version: "0.1.0", description: null, license: "CC0-1.0", requires: [] },
    files: files({ "pack.yml": "id: tiny\n", "locations.yml": "locations: []\n" }),
    index: '{"games": [{"id": "tiny"}]}\n',
  };
  /** A wizard stand-in: hands the layout back and remembers what index it was given. */
  const asks: (string | null)[] = [];
  const layout = (published: Published) => async (existing: string | null) => {
    asks.push(existing);
    return published;
  };
  let games: Repo;

  beforeEach(async () => {
    asks.length = 0;
    fake.addRepo("mace-games", false);
    const found = await gh.repo("ada", "mace-games");
    if (found === null) throw new Error("missing");
    games = found;
  });

  it("commits what the wizard laid out, with no .mace, and its games.json, in one commit", async () => {
    const done = await publish(gh, games, layout(PUBLISHED));
    expect(done.outcome).toBe("published");
    expect(asks).toEqual([null]);
    expect(fake.paths("mace-games")).toEqual(["README.md", "games.json", "tiny/locations.yml", "tiny/pack.yml"]);
    expect(fake.read("mace-games", "games.json")).toBe(PUBLISHED.index);
    expect(fake.commitCount("mace-games")).toBe(2);
  });

  it("hands the wizard the games.json that is already there, to merge into", async () => {
    await publish(gh, games, layout(PUBLISHED));
    await publish(gh, games, layout({ ...PUBLISHED, id: "aaa", index: "second\n" }));
    expect(asks).toEqual([null, PUBLISHED.index]);
    expect(fake.read("mace-games", "games.json")).toBe("second\n");
  });

  it("removes files the game no longer has", async () => {
    await publish(gh, games, layout(PUBLISHED));
    await publish(gh, games, layout({ ...PUBLISHED, files: files({ "pack.yml": "id: tiny\nv: 2\n" }) }));
    expect(fake.paths("mace-games")).not.toContain("tiny/locations.yml");
  });

  it("does nothing the second time", async () => {
    await publish(gh, games, layout(PUBLISHED));
    const before = fake.commitCount("mace-games");
    expect((await publish(gh, games, layout(PUBLISHED))).outcome).toBe("nothing");
    expect(fake.commitCount("mace-games")).toBe(before);
  });

  it("commits nothing when the wizard refuses (errors, or a games.json it did not write)", async () => {
    await fake.push("mace-games", { "games.json": "not json" });
    const before = fake.commitCount("mace-games");
    await expect(
      publish(gh, games, async () => {
        throw new Error("games.json in your published games is not something MACE wrote, so it was left alone.");
      }),
    ).rejects.toThrow(/left alone/);
    expect(fake.read("mace-games", "games.json")).toBe("not json");
    expect(fake.commitCount("mace-games")).toBe(before);
  });
});
