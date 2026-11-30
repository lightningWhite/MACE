/**
 * Saves are per game, and the old single save is not lost.
 */

import { beforeEach, describe, expect, it } from "vitest";

import type { SaveRecord } from "./protocol";
import { allKept, forget, glanceOf, keep, keepMemory, kept, keptMemory, migrate } from "./storage";

function save(pack: string, moves = 1): SaveRecord {
  return {
    format: 1,
    pack,
    seed: "s",
    packs: {},
    actions: Array.from({ length: moves }, () => ({ kind: "choose", option: 0 })),
  };
}

beforeEach(() => window.localStorage.clear());

describe("per-game slots", () => {
  it("keeps two games side by side", () => {
    keep(save("peasants-quest", 2));
    keep(save("the-lost-heir", 5));
    expect(kept("peasants-quest")?.actions).toHaveLength(2);
    expect(kept("the-lost-heir")?.actions).toHaveLength(5);
    expect(kept("dead-air")).toBeNull();
  });

  it("keeps each game's story beside its own save", () => {
    keepMemory([{ id: 1, tone: "prose", text: "Peasant words" }], 2, "peasants-quest");
    keepMemory([{ id: 2, tone: "prose", text: "Heir words" }], 5, "the-lost-heir");
    expect(keptMemory("peasants-quest", 2)?.[0]?.text).toBe("Peasant words");
    expect(keptMemory("the-lost-heir", 5)?.[0]?.text).toBe("Heir words");
    expect(keptMemory("the-lost-heir", 2)).toBeNull();
  });

  it("forgets one game and leaves the other", () => {
    keep(save("a"), undefined, { day: 1, place: "x", finished: false });
    keep(save("b"));
    keepMemory([], 1, "a");
    forget("a");
    expect(kept("a")).toBeNull();
    expect(glanceOf("a")).toBeNull();
    expect(keptMemory("a", 1)).toBeNull();
    expect(kept("b")).not.toBeNull();
  });

  it("lists every saved game with where it had got to", () => {
    keep(save("a"), undefined, { day: 3, place: "Fenmoor", finished: false });
    keep(save("b"), undefined, { day: 9, place: "Keep", finished: true });
    keep(save("c"));
    const all = allKept();
    expect(Object.keys(all).sort()).toEqual(["a", "b", "c"]);
    expect(all.a?.glance).toEqual({ day: 3, place: "Fenmoor", finished: false });
    expect(all.b?.glance?.finished).toBe(true);
    expect(all.c?.glance).toBeNull();
  });

  it("keeps a linked game in a slot of its own", () => {
    keep(save("peasants-quest"), "github:me/repo/x");
    expect(kept("peasants-quest")).toBeNull();
    expect(kept("peasants-quest", "github:me/repo/x")).not.toBeNull();
    expect(Object.keys(allKept())).toEqual([]);
  });
});

describe("migrating the old single save", () => {
  const legacy = JSON.stringify(save("the-lost-heir", 4));

  it("files it under its own game, with its story", () => {
    window.localStorage.setItem("mace.save", legacy);
    window.localStorage.setItem(
      "mace.save:memory",
      JSON.stringify({ actions: 4, lines: [{ tone: "prose", text: "Old story" }] }),
    );
    expect(kept("the-lost-heir")?.actions).toHaveLength(4);
    expect(keptMemory("the-lost-heir", 4)?.[0]?.text).toBe("Old story");
    expect(window.localStorage.getItem("mace.save")).toBeNull();
    expect(window.localStorage.getItem("mace.save:memory")).toBeNull();
    expect(Object.keys(allKept())).toEqual(["the-lost-heir"]);
  });

  it("happens once, and never overwrites a newer save", () => {
    keep(save("the-lost-heir", 9));
    window.localStorage.setItem("mace.save", legacy);
    migrate();
    migrate();
    expect(kept("the-lost-heir")?.actions).toHaveLength(9);
    expect(window.localStorage.getItem("mace.save")).toBeNull();
  });

  it("leaves a linked game's slot alone", () => {
    window.localStorage.setItem("mace.save:github:me/repo/x", legacy);
    migrate();
    expect(window.localStorage.getItem("mace.save:github:me/repo/x")).toBe(legacy);
  });

  it("drops a legacy value that is not a save without throwing", () => {
    window.localStorage.setItem("mace.save", "not json");
    expect(() => migrate()).not.toThrow();
  });
});
