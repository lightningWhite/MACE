/** Hunger and thirst in words. The terminal has the same table (`cli/character.py`). */

import { describe, expect, it } from "vitest";

import { needLabel, needLine, needWord, needsShown, relief } from "./needs";
import type { NeedNow, Sheet } from "./protocol";

function need(overrides: Partial<NeedNow> = {}): NeedNow {
  return { need: "hunger", value: 55, band: 2, say: "hunger", relievedBy: [], ...overrides };
}

const bare: Sheet = { entity: "hero", name: "Hero", background: null, stats: [], exposure: 0 };

describe("needWord", () => {
  it("words each band of hunger", () => {
    expect([0, 1, 2, 3].map((band) => needWord("hunger", band))).toEqual([
      "",
      "peckish",
      "hungry",
      "starving",
    ]);
  });

  it("words each band of thirst", () => {
    expect([0, 1, 2, 3].map((band) => needWord("thirst", band))).toEqual([
      "",
      "thirsty",
      "parched",
      "dying of thirst",
    ]);
  });

  it("holds at the ends for a band it was not told about", () => {
    expect(needWord("hunger", 9)).toBe("starving");
    expect(needWord("hunger", -1)).toBe("");
  });
});

describe("relief", () => {
  it("names what the player carries", () => {
    expect(relief(need({ relievedBy: ["Roast Crab"] }))).toBe("you have Roast Crab");
    expect(relief(need({ relievedBy: ["Bread", "Apple", "Cheese"] }))).toBe(
      "you have Bread, Apple and Cheese",
    );
  });

  it("says plainly when there is nothing", () => {
    expect(relief(need())).toBe("nothing to eat");
    expect(relief(need({ need: "thirst" }))).toBe("nothing to drink");
  });
});

describe("the status mark", () => {
  it("is for band 2 and worse only", () => {
    const sheet: Sheet = { ...bare, needs: [need({ band: 1 }), need({ need: "thirst", band: 2 })] };
    expect(needsShown(sheet).map((one) => one.need)).toEqual(["thirst"]);
    expect(needsShown(bare)).toEqual([]);
    expect(needsShown(null)).toEqual([]);
  });

  it("names the need and what relieves it", () => {
    expect(needLabel(need({ relievedBy: ["Roast Crab"] }))).toBe("Hungry: you have Roast Crab");
    expect(needLabel(need({ need: "thirst" }))).toBe("Parched: nothing to drink");
  });
});

describe("needLine", () => {
  it("says a need getting worse, and easing", () => {
    expect(needLine({ kind: "need.changed", need: "hunger", band: 3, from: 2 })).toBe(
      "You are starving.",
    );
    expect(needLine({ kind: "need.changed", need: "thirst", band: 1, from: 2 })).toBe(
      "You are only thirsty now.",
    );
    expect(needLine({ kind: "need.changed", need: "thirst", band: 0, from: 1 })).toBe(
      "Your thirst is gone.",
    );
  });
});
