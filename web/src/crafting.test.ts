/** The Workbench's words, and the events that take the player off the bench. */

import { describe, expect, it } from "vitest";

import { asked, way, interrupts, litForTargets, litForUsing, onlyTargetsLeft, thought, warmth } from "./crafting";
import type { BenchThing, CraftThought } from "./protocol";
import highlight from "./test/highlight.json";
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

  it("names which side a part is on when neither recipe nor verb said anything", () => {
    const base = { part: "g:knife", name: "Pocket Knife", hintFrom: "generic" as const };
    expect(thought(think({ ...base, role: "using" }))).toMatch(
      /catching your eye\. You could use the pocket knife on something\.$/,
    );
    expect(thought(think({ ...base, role: "target" }))).toMatch(
      /catching your eye\. You could use something on the pocket knife\.$/,
    );
  });

  it("turns a verb's prompt into advice, and leaves a recipe's own hint alone", () => {
    const part = { part: "g:vine", name: "Vine" };
    expect(thought(think({ ...part, hint: "Bind them together", hintFrom: "verb" }))).toMatch(
      /catching your eye\. You could bind them together\.$/,
    );
    expect(
      thought(
        think({
          ...part,
          hint: "You could take the edge to it.",
          hintFrom: "recipe",
        }),
      ),
    ).toMatch(/catching your eye\. You could take the edge to it\.$/);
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
      "You turn over what you have. There are four things here you haven't thought of yet.",
    ]);
  });

  it("says a failure once: the narration, and not the craft.failed beside it", () => {
    expect(said(3)).toEqual(["Nothing comes of it."]);
  });

  it("adds the warmth of a guess that was onto something", () => {
    expect(said(4)).toEqual([
      "Nothing comes of it.",
      "You're onto something. It still wants a sharp stone.",
    ]);
  });

  it("says nothing about a question: the Workbench asks it", () => {
    expect(said(8)).toEqual([]);
    expect(asked(afterCraft(8).events)).toEqual([
      { index: 0, verb: "Lash", prompt: "Bind them together" },
      { index: 1, verb: "Combine", prompt: "Put them together" },
    ]);
    expect(asked(afterCraft(9).events)).toBeNull();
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
    expect(
      transcribe(worn, { current: false }, null, {
        "g:flint-knife": "Flint Knife",
      })[0]?.text,
    ).toBe("The flint knife is worn out.");
    expect(transcribe(worn)[0]?.text).toBe("The flint-knife is worn out.");
  });

  it("does not say it learned something it already knew", () => {
    expect(said(6).some((text) => text.startsWith("You know how to make"))).toBe(false);
  });

  it("says a refusal in the engine's words", () => {
    expect(said(7)).toEqual(["You'll need more Stick than that (2)."]);
  });

  it("says a change of help level", () => {
    expect(said(10)).toEqual(["Crafting help set to open."]);
    expect(said(11)).toEqual(["Crafting help set to as the game sets it."]);
  });
});

describe("warmth", () => {
  // The same sentences as `warmth()` in mace/cli/play.py.
  it("says it is onto something, and what it still wants in the recipe's own words", () => {
    expect(warmth({ kind: "closer", part: "something to strike it with" })).toBe(
      "You're onto something. It still wants something to strike it with.",
    );
    expect(warmth({ kind: "closer" })).toBe("You're onto something. It wants something more.");
  });

  it("says when the things belong together the other way round, or something is in the way", () => {
    expect(warmth({ kind: "swapped" })).toBe("These belong together, but the other way round.");
    expect(warmth({ kind: "extra" })).toBe("Something here is getting in the way.");
  });

  it("is said beside the failure's narration in the transcript, and nothing otherwise", () => {
    const said = (extra: object) =>
      transcribe([
        {
          kind: "narrate",
          text: "Nothing comes of it.",
          pause: false,
          role: "say",
        },
        { kind: "craft.failed", using: [], targets: [], lost: [], ...extra },
      ]).map((one) => one.text);
    expect(said({ warmth: { kind: "extra" } })).toEqual([
      "Nothing comes of it.",
      "Something here is getting in the way.",
    ]);
    expect(said({})).toEqual(["Nothing comes of it."]);
  });
});

describe("thought, aimed", () => {
  it("says what is lacking, then which aim it is toward", () => {
    expect(
      thought({ kind: "craft.thought", count: 2, lacking: "dry tinder", toward: "Campfire" }),
    ).toContain("You'd need dry tinder. It might be a step toward the campfire.");
  });

  it("adds which aim a part leads toward", () => {
    expect(
      thought({
        kind: "craft.thought",
        count: 1,
        part: "g:grass",
        name: "Dry Grass",
        toward: "Campfire",
      }),
    ).toContain("It might be a step toward the campfire.");
  });
});

it("leaves the bench when the game ends there", () => {
  expect(interrupts([{ kind: "stat.changed" }, { kind: "game.over" }])).toBe(true);
});

describe("what goes with the pick", () => {
  // The owner's scenario of tests/test_craft_roles.py, shared with it through
  // test/highlight.json: the knife lights the flint and the husk, not the axe.
  // Python checks its own copy of the rule against the same cases.
  const bench = highlight.bench as BenchThing[];
  const sorted = (lit: Set<string>) => [...lit].sort();

  for (const [at, one] of highlight.cases.entries()) {
    const picks = `${one.using.join("+") || "nothing"}${
      one.step === "targets" || one.targets !== undefined
        ? ` on ${(one.targets ?? []).join("+") || "nothing"}`
        : ""
    }`;
    it(`step ${one.step}, case ${at}: ${picks}`, () => {
      const lit =
        one.step === "using"
          ? litForUsing(bench, one.using, one.targets ?? [])
          : litForTargets(bench, one.using, one.targets ?? []);
      expect(sorted(lit)).toEqual(one.lit);
    });
  }

  for (const [at, one] of highlight.onlyTargetsLeft.entries()) {
    it(`only targets left, case ${at}: ${one.using.join("+") || "nothing"} on ${
      one.targets.join("+") || "nothing"
    }`, () => {
      expect(onlyTargetsLeft(bench, one.using, one.targets)).toBe(one.expect);
    });
  }

  it("sends nothing to light at strict help", () => {
    const strict = bench.map(({ asUsing: _u, asTarget: _t, ...rest }) => rest);
    expect(litForUsing(strict, ["tiny:knife"]).size).toBe(0);
    expect(litForTargets(strict, ["tiny:knife"], []).size).toBe(0);
  });

  it("works on plain records, as the Python helper does", () => {
    const things = [
      { item: "a", asUsing: [0], asTarget: [] },
      { item: "b", asUsing: [0], asTarget: [] },
      { item: "c", asUsing: [], asTarget: [0, 1] },
      { item: "d", asUsing: [], asTarget: [1] },
      { item: "e" },
    ].map((one) => ({ name: one.item, qty: 1, equipped: false, ...one }));
    expect(sorted(litForUsing(things, ["a"]))).toEqual(["b", "c"]);
    expect(sorted(litForTargets(things, ["a", "b"], []))).toEqual(["c"]);
    expect(sorted(litForTargets(things, [], ["c"]))).toEqual(["d"]);
  });
});

describe("way", () => {
  it("names options as the terminal does", () => {
    expect(way({ index: 0, verb: "Lash" })).toBe("Lash");
    expect(way({ index: 0, verb: "Lash", n: 1 })).toBe("Lash (one way)");
    expect(way({ index: 1, verb: "Lash", n: 2 })).toBe("Lash (another way)");
    expect(way({ index: 1, verb: "Lash", n: 5 })).toBe("Lash (way 5)");
    expect(way({ index: 0, n: 1 })).toBe("One way");
    expect(way({ index: 0, n: 3 })).toBe("A third way");
    expect(way({ index: 0 })).toBe("Another way");
  });
});
