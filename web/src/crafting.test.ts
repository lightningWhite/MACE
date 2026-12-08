/** The Workbench's words, and the events that take the player off the bench. */

import { describe, expect, it } from "vitest";

import { interrupts, thought } from "./crafting";
import type { CraftThought } from "./protocol";
import { transcribe } from "./transcript";
import { afterCraft } from "./test/wire";

const craftBefore = afterCraft(4);

function think(extra: Partial<CraftThought>): CraftThought {
  return { kind: "craft.thought", count: 1, ...extra };
}

describe("thought", () => {
  // The same sentences as `thought()` in mace/cli/play.py.
  it("says nothing comes to mind for none", () => {
    expect(thought(think({ count: 0 }))).toBe(
      "You turn over what you have. Nothing comes to mind.",
    );
  });

  it("counts in words, singular and plural", () => {
    expect(thought(think({ count: 1 }))).toBe(
      "You turn over what you have. There is one thing here you haven't thought of yet.",
    );
    expect(thought(think({ count: 2 }))).toBe(
      "You turn over what you have. There are two things here you haven't thought of yet.",
    );
    expect(thought(think({ count: 12 }))).toContain("There are 12 things");
  });

  it("names a part from the second think", () => {
    expect(thought(think({ part: "g:vine", name: "Hanging Vine" }))).toBe(
      "You turn over what you have. There is one thing here you haven't thought of yet. " +
        "The hanging vine keeps catching your eye.",
    );
  });

  it("turns a verb's prompt into advice, and leaves a recipe's own hint alone", () => {
    const part = { part: "g:vine", name: "Vine" };
    expect(thought(think({ ...part, hint: "Bind them together", hintFrom: "verb" }))).toMatch(
      /catching your eye\. You could bind them together\.$/,
    );
    expect(thought(think({ ...part, hint: "You could take the edge to it.", hintFrom: "recipe" }))).toMatch(
      /catching your eye\. You could take the edge to it\.$/,
    );
  });
});

describe("interrupts", () => {
  it("is true for what the terminal leaves the bench for", () => {
    for (const kind of ["scene.entered", "encounter", "game.over", "combat.begin"]) {
      expect(interrupts([{ kind: "say" }, { kind }])).toBe(true);
    }
  });

  it("is false for an ordinary attempt", () => {
    expect(interrupts(afterCraft(5).events)).toBe(false);
    expect(interrupts(afterCraft(0).events)).toBe(false);
  });
});

describe("the transcript of a Workbench attempt", () => {
  const said = (index: number) => transcribe(afterCraft(index).events).map((one) => one.text);

  it("phrases a think with the shared helper", () => {
    expect(said(0)).toEqual([
      "You turn over what you have. There are two things here you haven't thought of yet.",
    ]);
  });

  it("says a failure once: the narration, and not the craft.failed beside it", () => {
    expect(said(3)).toEqual(["You bind them together. It falls apart in your hands."]);
  });

  it("says a discovery as its narration, the recipe learned, and what the pack lost and gained", () => {
    const lines = said(5);
    expect(lines.filter((text) => text.startsWith("You split the end"))).toHaveLength(1);
    expect(lines).toContain("You know how to make Crude Spear now.");
    expect(lines.some((text) => text.includes("-1 stick"))).toBe(true);
  });

  it("calls items by the names the engine projected, not their ids", () => {
    const names = Object.fromEntries(
      (craftBefore.view.workbench?.pack ?? []).map((one) => [one.item, one.name]),
    );
    const lines = transcribe(afterCraft(5).events, { current: false }, null, names).map(
      (one) => one.text,
    );
    expect(lines.some((text) => text.includes("-1 Stick"))).toBe(true);
    expect(lines.some((text) => text.includes("-1 stick"))).toBe(false);
  });

  it("says a tool wore out, with its name in lower case mid-sentence", () => {
    const worn = [{ kind: "item.wornOut", item: "g:flint-knife" }];
    expect(transcribe(worn, { current: false }, null, { "g:flint-knife": "Flint Knife" })[0]?.text).toBe(
      "The flint knife is worn out.",
    );
    expect(transcribe(worn)[0]?.text).toBe("The flint-knife is worn out.");
  });

  it("does not say it learned something it already knew", () => {
    expect(said(6).some((text) => text.startsWith("You know how to make"))).toBe(false);
  });

  it("says a refusal in the engine's words", () => {
    expect(said(7)).toEqual(["You'll need more Stick than that (2)."]);
  });

  it("says a change of help level", () => {
    expect(said(8)).toEqual(["Crafting help set to open."]);
    expect(said(9)).toEqual(["Crafting help set to as the game sets it."]);
  });
});
