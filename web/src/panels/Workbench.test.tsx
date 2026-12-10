/**
 * The Workbench, drawn from frames the engine really sent.
 *
 * `test/crafting.json` is recorded from a playthrough of the `spear-test`
 * fixture pack by `tests/test_web_craft_wire.py`. None of these tests match a
 * recipe or choose a part — they check that what the projection says is what
 * is drawn, and that a tap becomes the action the engine decodes.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import type { ChooseOption, Workbench as Bench } from "../protocol";
import highlight from "../test/highlight.json";
import { afterCraft, craftOpening } from "../test/wire";
import type { Line } from "../transcript";
import { Workbench } from "./Workbench";

// The explainer opens by itself the first time; the tests that are not about
// it have seen it.
beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem("mace:bench-help", "1");
});

afterEach(cleanup);

function benchOf(frame: { view: { workbench?: Bench } }): Bench {
  const bench = frame.view.workbench;
  if (bench === undefined) throw new Error("the recording has no workbench");
  return bench;
}

function draw(
  bench: Bench,
  extra: { busy?: boolean; latest?: Line[]; choose?: ChooseOption[] | null } = {},
) {
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  render(
    <Workbench
      bench={bench}
      busy={extra.busy ?? false}
      latest={extra.latest ?? []}
      choose={extra.choose ?? null}
      {...spies}
    />,
  );
  return spies;
}

/** The button for a thing on the bench, by the start of its name. */
const thing = (name: string) => screen.getByRole("button", { name: new RegExp(`^(. )?${name}`) });
const lit = (name: string) => thing(name).className.includes("bench-thing-lit");
const yellow = (name: string) => thing(name).className.includes("bench-thing-use");
const blue = (name: string) => thing(name).className.includes("bench-thing-on");
const role = (name: "Use" | "On") =>
  screen.getByRole("radio", { name: new RegExp(`^(. )?${name}$`) });
const tryIt = () => screen.getByRole("button", { name: "Try it" });
const sentence = () => document.querySelector(".bench-sentence")?.textContent ?? "";
const box = (name: "Use" | "On") => role(name).closest(".bench-box") as HTMLElement;
const chips = (name: "Use" | "On") =>
  [...box(name).querySelectorAll(".bench-chip")].map((one) => one.textContent);
const off = (button: HTMLElement) => button.getAttribute("aria-disabled") === "true";

// The spear-test recording at its opening, at guided help. Groups, as the
// engine numbered them: the sharp stones are used in recipe 0; the stick is
// worked on in 0 and 1, the pebble in 2 and 3, and the vine in all four.

it("lists the pack with quantities on one screen, with the Use role in hand", () => {
  draw(benchOf(craftOpening));
  expect(screen.getByText("In your pack")).toBeTruthy();
  expect(screen.queryByText(/Step 1 of 2/)).toBeNull();
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(role("On").getAttribute("aria-checked")).toBe("false");
  expect(screen.getByRole("button", { name: /Flint Shard\s*×3/ })).toBeTruthy();
  expect(screen.getByText("Tap things to use")).toBeTruthy();
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
  expect(off(tryIt())).toBe(true);
});

it("switches the role with the toggle", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(role("Use").getAttribute("aria-checked")).toBe("false");
  expect(screen.getByText("Tap what to use them on")).toBeTruthy();
});

it("marks a pick in its slot and in words for a reader, never in the tile's words", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));

  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Obsidian Blade")).toBe(false);
  expect(blue("Stick")).toBe(true);
  const slot = (name: string) => thing(name).querySelector(".bench-slot");
  expect(slot("Obsidian Blade")?.textContent).toBe("●");
  expect(slot("Stick")?.textContent).toBe("◆");
  expect(slot("Stick")?.getAttribute("aria-hidden")).toBe("true");
  expect(thing("Obsidian Blade").getAttribute("aria-pressed")).toBe("true");
  expect(thing("Obsidian Blade").querySelector(".visually-hidden")?.textContent).toMatch(
    /picked to use/i,
  );
  expect(thing("Stick").querySelector(".visually-hidden")?.textContent).toMatch(/to use on/i);
  expect(thing("Pebble").getAttribute("aria-pressed")).toBe("false");
});

it("never changes the size of a tile when it is picked: same classes but its colour, no extra words", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  const stable = (name: string) =>
    thing(name)
      .className.split(" ")
      .filter((one) => !/^bench-thing-(use|on|picked|lit)$/.test(one))
      .join(" ");
  const before = { stick: stable("Stick"), text: thing("Stick").querySelector(".bench-thing-name")?.textContent };
  await user.click(thing("Stick"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  expect(stable("Stick")).toBe(before.stick);
  expect(thing("Stick").querySelector(".bench-thing-name")?.textContent).toBe(before.text);
  // No USE/ON word, no ghost mark, no tick: only the slot at the right edge.
  const seen = [...thing("Stick").children]
    .filter((one) => !one.className.includes("visually-hidden"))
    .map((one) => one.textContent)
    .join(" ");
  expect(seen).not.toMatch(/\b(use|on)\b/i);
  expect(document.querySelector(".bench-ghost, .bench-role-tag, .bench-mark")).toBeNull();
  expect(thing("Stick").querySelector(".bench-slot")?.textContent).toBe("●◆");
});

it("keeps what is picked as chips in its box, and a chip takes it out", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(thing("Flint Shard"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  expect(chips("Use")).toEqual(["Obsidian Blade", "Flint Shard"]);
  expect(chips("On")).toEqual(["Stick"]);

  await user.click(screen.getByRole("button", { name: "Take Flint Shard out of Use" }));
  expect(chips("Use")).toEqual(["Obsidian Blade"]);
  expect(yellow("Flint Shard")).toBe(false);
  // Taking a chip out does not change which box is being filled.
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  await user.click(screen.getByRole("button", { name: "Take Stick out of On" }));
  expect(chips("On")).toEqual([]);
  expect(blue("Stick")).toBe(false);
});

it("reads the picks back as a sentence", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(sentence()).toBe("Nothing picked yet.");
  await user.click(thing("Obsidian Blade"));
  expect(sentence()).toBe("Use the obsidian blade on …");
  await user.click(thing("Flint Shard"));
  expect(sentence()).toBe("Use the obsidian blade and the flint shard on …");
  await user.click(role("On"));
  await user.click(thing("Stick"));
  expect(sentence()).toBe("Use the obsidian blade and the flint shard on the stick.");
  await user.click(thing("Vine"));
  expect(sentence()).toBe(
    "Use the obsidian blade and the flint shard on the stick and the vine.",
  );
  expect(document.querySelector(".bench-sentence")?.getAttribute("aria-live")).toBe("polite");
  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(sentence()).toBe("Nothing picked yet.");

  // Something to work on and nothing to use.
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  expect(sentence()).toBe("Use nothing on the pebble.");
});

it("says what to do in the box being filled", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(screen.getByText("Tap things to use")).toBeTruthy();
  await user.click(role("On"));
  // Nothing in Use yet.
  expect(screen.getByText("Tap what to use them on")).toBeTruthy();
  await user.click(role("Use"));
  await user.click(thing("Pebble"));
  await user.click(role("On"));
  expect(screen.getByText("Now tap what to use them on")).toBeTruthy();
});

it("lets go of a thing tapped twice in the same role", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Stick"));
  await user.click(thing("Stick"));
  expect(yellow("Stick")).toBe(false);
  expect(off(tryIt())).toBe(true);
});

it("moves a thing held singly to the other role when it is tapped there", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const stick = bench.pack.find((one) => one.name === "Pebble");
  expect(stick?.qty).toBe(1);
  draw(bench);
  await user.click(thing("Pebble"));
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  expect(yellow("Pebble")).toBe(false);
  expect(blue("Pebble")).toBe(true);
  expect(sentence()).toBe("Use nothing on the pebble.");
});

it("lets a thing held in quantity carry both marks, and each is let go on its own", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  // Flint Shard x3.
  await user.click(thing("Flint Shard"));
  await user.click(role("On"));
  await user.click(thing("Flint Shard"));
  expect(yellow("Flint Shard")).toBe(true);
  expect(blue("Flint Shard")).toBe(true);
  expect(thing("Flint Shard").querySelector(".bench-slot")?.textContent).toBe("●◆");
  expect(chips("Use")).toEqual(["Flint Shard"]);
  expect(chips("On")).toEqual(["Flint Shard"]);

  await user.click(thing("Flint Shard"));
  expect(blue("Flint Shard")).toBe(false);
  expect(yellow("Flint Shard")).toBe(true);
});

it("hints what goes with a use pick with a faint ✦ of its own", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);

  await user.click(thing("Obsidian Blade"));
  // Used with it in a recipe, or what it would be used on.
  expect(lit("Flint Shard")).toBe(true);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);
  // Colour is not the only cue: a ✦, and words for a screen reader.
  expect(thing("Flint Shard").querySelector(".bench-slot")?.textContent).toBe("✦");
  expect(thing("Flint Shard").textContent).toContain("Might go with your picks");
  expect(thing("Pebble").querySelector(".bench-slot")?.textContent).toBe("");
  // The key line says whose hint it is.
  expect(document.querySelector(".bench-key")?.textContent).toBe(
    "✦ might go with the obsidian blade",
  );
  // A pick beats a light.
  expect(lit("Obsidian Blade")).toBe(false);
});

it("lights, in the On role, what the things used can be used on", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  expect(yellow("Stick")).toBe(false);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);

  await user.click(thing("Stick"));
  expect(blue("Stick")).toBe(true);
  expect(lit("Stick")).toBe(false);
});

it("lights nothing under On with nothing picked, then follows the owner's scenario", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  expect(lit("Pebble")).toBe(false);
  expect(lit("Stick")).toBe(false);
  expect(lit("Flint Shard")).toBe(false);

  // Pebble and vine are worked on together (recipes 2 and 3), so the stick,
  // which is not, stays dark once the pebble is picked.
  await user.click(thing("Pebble"));
  expect(lit("Vine")).toBe(true);
  expect(lit("Stick")).toBe(false);
});

it("lights nothing at strict help, where the engine sends no groups", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const strip = (things: Bench["pack"]) =>
    things.map(({ asUsing: _u, asTarget: _t, ...rest }) => rest);
  draw({ ...bench, help: "strict", pack: strip(bench.pack), around: strip(bench.around) });
  await user.click(thing("Obsidian Blade"));
  expect(yellow("Obsidian Blade")).toBe(true);
  await user.click(role("On"));
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);
  await user.click(thing("Stick"));
  expect(blue("Stick")).toBe(true);
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);
});

it("pins the tray under the list, with the sentence above Try", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  const list = screen.getByText("In your pack");
  const tray = document.querySelector(".bench-tray") as HTMLElement;
  const follows = (a: Node, b: Node) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
  expect(follows(list, tray)).toBe(true);
  expect(tray.contains(role("Use"))).toBe(true);
  expect(tray.contains(tryIt())).toBe(true);
  expect(follows(role("On"), document.querySelector(".bench-sentence") as Node)).toBe(true);
  expect(follows(document.querySelector(".bench-sentence") as Node, tryIt())).toBe(true);
  expect(off(tryIt())).toBe(false);
});

it("sends Craft with what was used and what it was used on", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(thing("Vine"));
  await user.click(tryIt());

  expect(onCraft).toHaveBeenCalledTimes(1);
  const [using, targets, choice] = onCraft.mock.calls[0] as [string[], string[], unknown];
  expect(using).toEqual(["spear-test:obsidian-blade"]);
  expect([...targets].sort()).toEqual(["spear-test:stick", "spear-test:vine"]);
  expect(choice).toBeUndefined();
});

it("can try with only things to work on, and sends nothing to use", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
  expect(onCraft.mock.calls[0]?.slice(0, 2)).toEqual([
    [],
    ["spear-test:pebble", "spear-test:vine"].sort(),
  ]);
  expect(sentence()).toBe("Use nothing on the pebble and the vine.");
});

it("Clear drops every pick and goes back to Use", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(document.querySelectorAll(".bench-thing-picked")).toHaveLength(0);
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
});

it("asks which was meant when the engine does, and sends the same attempt with the choice", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const options = [
    { index: 0, verb: "Lash", prompt: "Bind them together" },
    { index: 1, verb: "Combine", n: 1 },
    { index: 2, verb: "Combine", n: 2 },
    { index: 3, n: 1 },
    { index: 4 },
  ];
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
  rerender(
    <Workbench bench={bench} busy={false} latest={[]} choose={options} {...spies} />,
  );

  const question = screen.getByRole("group", { name: "Which did you mean?" });
  expect(within(question).getByRole("button", { name: /Lash\s*Bind them together/ })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "Combine (another way)" })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "One way" })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "Another way" })).toBeTruthy();
  await user.click(within(question).getByRole("button", { name: "Combine (one way)" }));

  expect(spies.onCraft).toHaveBeenLastCalledWith(
    [],
    ["spear-test:pebble", "spear-test:vine"],
    1,
  );
});

it("withdraws the question once the picks are not the ones it was asked of", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const options = [{ index: 0 }, { index: 1 }];
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(tryIt());
  rerender(<Workbench bench={bench} busy={false} latest={[]} choose={options} {...spies} />);
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).not.toBeNull();
  await user.click(thing("Vine"));
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).toBeNull();
});

it("keeps the picks when the engine asks which was meant", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[]}
      choose={[{ index: 0 }, { index: 1 }]}
      {...spies}
    />,
  );
  expect(blue("Pebble")).toBe(true);
  expect(chips("On")).toEqual(["Pebble"]);
});

it("thinks, and says what it costs", async () => {
  const user = userEvent.setup();
  const { onThink } = draw(benchOf(craftOpening));

  const think = screen.getByRole("button", { name: /^Think/ });
  expect(think.textContent).toContain("10 minutes");
  await user.click(think);
  expect(onThink).toHaveBeenCalledTimes(1);
});

it("shows what just happened on the bench itself", () => {
  draw(benchOf(craftOpening), {
    latest: [{ id: 1, tone: "aside", text: "You turn over what you have." }],
  });
  expect(screen.getByRole("status").textContent).toContain("You turn over what you have.");
});

it("stops everything while the engine is busy", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(screen.getByRole("button", { name: /^Think/ })).toHaveProperty("disabled", true);
  await user.click(thing("Stick"));
  expect(off(tryIt())).toBe(true);
});

it("says so when there is nothing known how to make yet", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(screen.getByRole("button", { name: "Know-how" }));
  expect(screen.getByText(/Nothing yet/)).toBeTruthy();
});

// Step 5 of the recording is the discovery of the crude spear, with one
// obsidian blade left and three flint shards: the sharp stone is swappable.
const DISCOVERED = 5;

it("shows a know-how card by role, with what Make would use and a swap marker", async () => {
  const user = userEvent.setup();
  draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getByRole("article");
  expect(within(card).getByText("Crude Spear")).toBeTruthy();
  const [using, on] = within(card).getAllByRole("listitem").filter((one) =>
    one.className.includes("card-role"),
  );
  expect(using?.textContent).toMatch(/^Use:\s*Obsidian Blade/);
  expect(on?.textContent).toMatch(/^On:\s*Stick\s*·?\s*Vine/);
  expect(within(card).getByRole("button", { name: /Obsidian Blade.*⇄/ })).toBeTruthy();
  expect(card.textContent).toContain("✓ all here — takes 45 minutes");
  expect(within(card).getByRole("button", { name: "Make" })).toHaveProperty("disabled", false);
});

it("sends Make with the part the player chose", async () => {
  const user = userEvent.setup();
  const { onMake } = draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  await user.click(screen.getByRole("button", { name: /Obsidian Blade.*⇄/ }));
  await user.click(screen.getByRole("button", { name: /Flint Shard/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(onMake).toHaveBeenCalledWith("spear-test:crude-spear", {
    "1": "spear-test:flint-shard",
  });
});

it("sends Make with no picks when the player took what the engine chose", async () => {
  const user = userEvent.setup();
  const { onMake } = draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(onMake).toHaveBeenCalledWith("spear-test:crude-spear", {});
});

it("disables Make and says what is missing", async () => {
  const user = userEvent.setup();
  // The last step: no vine left. (Bolas is on the list too.)
  const { onMake } = draw(benchOf(afterCraft(13)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getAllByRole("article")[0];
  if (card === undefined) throw new Error("no card drawn");
  expect(within(card).getByRole("button", { name: "Make" })).toHaveProperty("disabled", true);
  expect(card.textContent).toContain("✗ missing: something to bind with");
  expect(onMake).not.toHaveBeenCalled();
});

it("prints a card's own reason before what is missing, and marks an unmade recipe", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(13));
  const [card] = bench.knowHow;
  if (card === undefined) throw new Error("no card recorded");
  draw({
    ...bench,
    knowHow: [{ ...card, reason: "Too wet out here to light anything.", made: false }],
  });
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  expect(screen.getByText("not yet made")).toBeTruthy();
  expect(screen.getByText(/Too wet out here to light anything/)).toBeTruthy();
});

it("does not send a remembered choice that is no longer on offer", async () => {
  const user = userEvent.setup();
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(
    <Workbench bench={benchOf(afterCraft(DISCOVERED))} busy={false} latest={[]} {...spies} />,
  );
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: /Obsidian Blade.*⇄/ }));
  await user.click(screen.getByRole("button", { name: /Flint Shard/ }));

  // The next frame: the obsidian is spent and nothing else can fill the part.
  const later = benchOf(afterCraft(6));
  const [card] = later.knowHow;
  if (card === undefined) throw new Error("no card recorded");
  const parts = card.parts.map((part) =>
    part.index === 1
      ? {
          ...part,
          using: "spear-test:pebble",
          usingName: "Pebble",
          alternatives: [],
        }
      : part,
  );
  rerender(
    <Workbench
      bench={{ ...later, knowHow: [{ ...card, parts }] }}
      busy={false}
      latest={[]}
      {...spies}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(spies.onMake).toHaveBeenCalledWith("spear-test:crude-spear", {});
});

it("draws the result at the top of the tray, over the boxes, and scrolls it into view", async () => {
  const user = userEvent.setup();
  const scroll = vi.fn();
  window.HTMLElement.prototype.scrollIntoView = scroll;
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);

  await user.click(thing("Stick"));
  await user.click(role("On"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: "You're onto something." }]}
      {...spies}
    />,
  );

  const result = screen.getByRole("status");
  const list = screen.getByText("In your pack");
  const think = screen.getByRole("button", { name: /^Think/ });
  const follows = (a: Node, b: Node) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
  const tray = document.querySelector(".bench-tray") as HTMLElement;
  expect(tray.contains(result)).toBe(true);
  expect(follows(list, result)).toBe(true);
  expect(follows(result, role("Use"))).toBe(true);
  expect(follows(result, tryIt())).toBe(true);
  // Think stays with the list, and Know-how is in the heading row above it.
  expect(follows(list, think)).toBe(true);
  expect(tray.contains(think)).toBe(false);
  expect(follows(screen.getByRole("button", { name: /^Know-how/ }), list)).toBe(true);
  expect(scroll).toHaveBeenCalledWith({ behavior: "smooth", block: "nearest" });
  expect(screen.getAllByRole("status")).toHaveLength(1);
});

/** Pick one thing in each role, try, and let the answer come back. */
async function tryThenAnswer(
  answer: { made?: boolean; choose?: ChooseOption[] | null; text: string },
) {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: answer.text }]}
      choose={answer.choose ?? null}
      answered={answer.made === undefined ? null : { id: 1, made: answer.made }}
      {...spies}
    />,
  );
  return { user, spies };
}

it("clears both roles, and goes back to Use, when something was made", async () => {
  await tryThenAnswer({ made: true, text: "You make a Crude Spear." });
  expect(document.querySelectorAll(".bench-thing-picked")).toHaveLength(0);
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
  expect(off(tryIt())).toBe(true);
  // The result stays, beside what produced it.
  expect(screen.getByRole("status").textContent).toContain("You make a Crude Spear.");
});

it("keeps the picks after a failure, so one thing can be changed and tried again", async () => {
  const { user, spies } = await tryThenAnswer({ text: "You're onto something." });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
  expect(sentence()).toBe("Use the obsidian blade on the stick.");
  await user.click(thing("Vine"));
  await user.click(tryIt());
  expect(spies.onCraft).toHaveBeenCalledTimes(2);
});

it("keeps the picks after a refusal", async () => {
  await tryThenAnswer({ text: "You'll need more kindling than that (3)." });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
});

it("keeps the picks when the engine asks which was meant, and answers with them", async () => {
  const { user, spies } = await tryThenAnswer({
    choose: [{ index: 0, verb: "Lash" }, { index: 1, verb: "Bind" }],
    text: "",
  });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
  await user.click(screen.getByRole("button", { name: "Bind" }));
  expect(spies.onCraft).toHaveBeenLastCalledWith(
    ["spear-test:obsidian-blade"],
    ["spear-test:stick"],
    1,
  );
});

it("keeps the picks when a Try is refused and a later Make is the only frame to arrive", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(5));
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Obsidian Blade"));
  await user.click(tryIt());
  // The transport refused it: no answer ever arrives for the Try.
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));
  // The Make's frame made something, but it answers no Try (App does not bump
  // `answered` for it), so only the result changes.
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 2, tone: "aside", text: "You make a Crude Spear." }]}
      {...spies}
    />,
  );
  await user.click(screen.getByRole("button", { name: "‹ Back to the bench" }));
  expect(yellow("Obsidian Blade")).toBe(true);
});

it("acts on an answer once, not again when the bench is closed and opened", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const answered = { id: 1, made: true };
  const { rerender } = render(
    <Workbench bench={bench} busy={false} latest={[]} answered={answered} {...spies} />,
  );
  await user.click(thing("Stick"));
  rerender(<Workbench bench={bench} busy={false} latest={[]} answered={answered} {...spies} />);
  expect(yellow("Stick")).toBe(true);
});

it("does not bring back a pick that went from the bench and returned", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Pebble"));
  const without = { ...bench, pack: bench.pack.filter((one) => one.name !== "Pebble") };
  rerender(<Workbench bench={without} busy={false} latest={[]} {...spies} />);
  rerender(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  expect(yellow("Pebble")).toBe(false);
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
});

it("keeps only Use on a thing in both roles once there is just one of it", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Flint Shard"));
  await user.click(role("On"));
  await user.click(thing("Flint Shard"));
  expect(yellow("Flint Shard") && blue("Flint Shard")).toBe(true);
  const one = {
    ...bench,
    pack: bench.pack.map((it) => (it.name === "Flint Shard" ? { ...it, qty: 1 } : it)),
  };
  rerender(<Workbench bench={one} busy={false} latest={[]} {...spies} />);
  expect(yellow("Flint Shard")).toBe(true);
  expect(blue("Flint Shard")).toBe(false);
});

it("stops picking while busy, but not the hint of what is lit", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(thing("Stick")).toHaveProperty("disabled", true);
  await user.click(thing("Stick"));
  expect(yellow("Stick")).toBe(false);
  expect(off(screen.getByRole("button", { name: "Clear" }))).toBe(true);
});

it("keeps Try focusable when it cannot be used, so the answer does not drop focus", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(tryIt()).toHaveProperty("disabled", false);
  expect(off(tryIt())).toBe(true);
  tryIt().focus();
  await user.click(tryIt());
  expect(document.activeElement).toBe(tryIt());
});

it("lights a target's tools in the Use role when the target is picked first", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(role("Use"));
  // The stick is worked on in recipes 0 and 1: the sharp stones are used in 0.
  expect(lit("Obsidian Blade")).toBe(true);
  expect(lit("Flint Shard")).toBe(true);
  expect(lit("Pebble")).toBe(false);
  // A pick, in either role, is never lit.
  expect(lit("Stick")).toBe(false);
});

it("gives the boxes radio semantics and moves between them with the arrow keys", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(screen.getByRole("radiogroup", { name: "Fill which box" })).toBeTruthy();
  role("Use").focus();
  await user.keyboard("{ArrowRight}");
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(document.activeElement).toBe(role("On"));
  await user.keyboard("{ArrowLeft}");
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
});

it("draws a Make's result inside the card that was made", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(DISCOVERED));
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 2, tone: "aside", text: "You make a Crude Spear." }]}
      {...spies}
    />,
  );
  expect(within(screen.getByRole("article")).getByRole("status").textContent).toContain(
    "You make a Crude Spear.",
  );
});

it("marks a thing that has just arrived on the bench as new", () => {
  const bench = benchOf(craftOpening);
  const [first, ...rest] = bench.pack;
  if (first === undefined) throw new Error("empty pack");
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(
    <Workbench bench={{ ...bench, pack: rest }} busy={false} latest={[]} {...spies} />,
  );
  expect(document.querySelectorAll(".bench-new")).toHaveLength(0);
  rerender(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  const fresh = document.querySelectorAll(".bench-new");
  expect(fresh).toHaveLength(1);
  expect(fresh[0]?.closest("button")?.textContent).toContain(first.name);
  // Said aloud, the badge is a word of its own and not run on to the name
  // ("Sticknew"). The text carries its own space; dom-accessibility-api drops
  // inline spaces, so the button's text is what can be checked here.
  expect(fresh[0]?.textContent).toBe(" new");
  expect(fresh[0]?.closest("button")?.textContent).toMatch(/\snew$/);
});

it("forgets a pick that has gone from the bench", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Pebble"));
  rerender(
    <Workbench
      bench={{ ...bench, pack: bench.pack.filter((one) => one.name !== "Pebble") }}
      busy={false}
      latest={[]}
      {...spies}
    />,
  );
  expect(off(tryIt())).toBe(true);
});

it("has no ghosts: an unpicked thing looks the same in either box", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  const before = thing("Stick").className;
  expect(thing("Stick").querySelector(".bench-slot")?.textContent).toBe("");
  await user.click(role("On"));
  expect(thing("Stick").className).toBe(before);
  expect(thing("Stick").textContent).not.toMatch(/[○◇]/);
  expect(document.querySelectorAll(".bench-thing-lit").length).toBe(0);
});

it("keeps a hint on a thing while its box is being filled and drops it once it is picked", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  const lights = [...document.querySelectorAll<HTMLElement>(".bench-thing-lit")];
  expect(lights.length).toBeGreaterThan(0);
  for (const one of lights) expect(one.querySelector(".bench-slot")?.textContent).toBe("✦");
  expect(thing("Obsidian Blade").querySelector(".bench-slot")?.textContent).toBe("●");
});

it("has no key line while nothing is hinted, and the On picks lead it when Use is empty", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(document.querySelector(".bench-key")).toBeNull();
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  expect(document.querySelector(".bench-key")?.textContent).toBe("✦ might go with the pebble");
});

// jsdom has no layout, so this pins the hooks the sticky CSS hangs on, not
// the stickiness itself; the phone screenshots (4f-2) checked that.
it("keeps the tray outside the list that scrolls, in the panel", () => {
  draw(benchOf(craftOpening));
  const tray = document.querySelector(".bench-tray") as HTMLElement;
  const list = document.querySelector(".bench-list") as HTMLElement;
  expect(tray.parentElement).toBe(list.parentElement);
  expect(list.contains(tray)).toBe(false);
  expect(document.querySelector(".bench-roles-sticky")).toBeNull();
});

// The highlight cases' own bench (also checked by tests/test_craft_roles.py):
// the axe is used on the branch and nothing else goes with it; the knife has
// the flint and the striker to go with it.
function tinyBench(): Bench {
  return { ...benchOf(craftOpening), pack: highlight.bench as Bench["pack"], around: [] };
}

it("moves to On by itself, and says why, when only things to work on are left", async () => {
  const user = userEvent.setup();
  draw(tinyBench());
  await user.click(thing("Axe"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(document.querySelector(".bench-note")?.textContent).toBe(
    "Nothing else goes with the axe. Now tap what to use it on.",
  );
  expect(document.querySelector(".bench-note")?.getAttribute("aria-live")).toBe("polite");
  // The note goes with the next tap.
  await user.click(thing("Branch"));
  expect(document.querySelector(".bench-note")?.textContent).toBe("");
  expect(sentence()).toBe("Use the axe on the branch.");
});

it("says them when several things are used", async () => {
  const user = userEvent.setup();
  const bench = tinyBench();
  // Two axes' worth: the second thing shares the axe's group and nothing else does.
  const axe = bench.pack.find((one) => one.name === "Axe");
  if (axe === undefined) throw new Error("no axe");
  draw({
    ...bench,
    pack: [...bench.pack.filter((one) => one.name !== "Striker" && one.name !== "Knife" && one.name !== "Flint"), { ...axe, item: "tiny:hatchet", name: "Hatchet" }].map(
      (one) => (one.name === "Hatchet" ? { ...one, asUsing: [1] } : one),
    ),
  });
  await user.click(thing("Axe"));
  // The hatchet is a partner in group 1, so the bench stays on Use.
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  await user.click(thing("Hatchet"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(document.querySelector(".bench-note")?.textContent).toBe(
    "Nothing else goes with the axe and the hatchet. Now tap what to use them on.",
  );
});

/** The axe with two more things that go with it, so three can be used at once. */
function threeBench(): Bench {
  const bench = tinyBench();
  const axe = bench.pack.find((one) => one.name === "Axe");
  if (axe === undefined) throw new Error("no axe");
  const partner = (item: string, name: string) => ({ ...axe, item, name, asUsing: [1] });
  return {
    ...bench,
    pack: [
      ...bench.pack.filter((one) => !["Striker", "Knife", "Flint"].includes(one.name)),
      partner("tiny:hatchet", "Hatchet"),
      partner("tiny:mallet", "Mallet"),
    ],
  };
}

const note = () => document.querySelector(".bench-note")?.textContent;

it("lists three names as a, b and c", async () => {
  const user = userEvent.setup();
  draw(threeBench());
  await user.click(thing("Axe"));
  await user.click(thing("Hatchet"));
  await user.click(role("Use"));
  await user.click(thing("Mallet"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(note()).toBe(
    "Nothing else goes with the axe, the hatchet and the mallet. Now tap what to use them on.",
  );
});

it("clears the note on a tap of a box, of a chip, and on Try", async () => {
  const user = userEvent.setup();
  const spies = draw(tinyBench());
  const said = "Nothing else goes with the axe. Now tap what to use it on.";

  await user.click(thing("Axe"));
  expect(note()).toBe(said);
  await user.click(role("Use"));
  expect(note()).toBe("");

  await user.click(thing("Axe"));
  await user.click(thing("Axe"));
  expect(note()).toBe(said);
  await user.click(screen.getByRole("button", { name: "Take Axe out of Use" }));
  expect(note()).toBe("");

  await user.click(role("Use"));
  await user.click(thing("Axe"));
  expect(note()).toBe(said);
  await user.click(tryIt());
  expect(spies.onCraft).toHaveBeenCalled();
  expect(note()).toBe("");
});

it("does not switch on a tap that takes something out of Use", async () => {
  const user = userEvent.setup();
  draw(threeBench());
  await user.click(thing("Axe"));
  await user.click(thing("Hatchet"));
  await user.click(role("Use"));
  await user.click(thing("Mallet"));
  await user.click(role("Use"));
  // Axe and hatchet alone would switch, but this tap only let go of the mallet.
  await user.click(thing("Mallet"));
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(note()).toBe("");
  expect(chips("Use")).toEqual(["Axe", "Hatchet"]);
});

it("shows no key line when the only things lit are already picked", async () => {
  const user = userEvent.setup();
  const bench = tinyBench();
  const axe = bench.pack.find((one) => one.name === "Axe");
  if (axe === undefined) throw new Error("no axe");
  // Only two things, each the other's partner and nothing to work on.
  draw({
    ...bench,
    pack: [
      { ...axe, asTarget: [] },
      { ...axe, item: "tiny:hatchet", name: "Hatchet", asUsing: [1], asTarget: [] },
    ],
  });
  await user.click(thing("Axe"));
  expect(document.querySelector(".bench-thing-lit")).not.toBeNull();
  expect(document.querySelector(".bench-key")).not.toBeNull();
  await user.click(thing("Hatchet"));
  expect(document.querySelector(".bench-thing-lit")).toBeNull();
  expect(document.querySelector(".bench-key")).toBeNull();
});

it("stays on Use when something else goes with the pick, and never switches on a tap in On", async () => {
  const user = userEvent.setup();
  draw(tinyBench());
  await user.click(thing("Knife"));
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(document.querySelector(".bench-note")?.textContent).toBe("");
  // Tapping the box itself, then a thing, never moves it again.
  await user.click(role("On"));
  await user.click(thing("Husk"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  await user.click(role("Use"));
  await user.click(thing("Flint"));
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
});

it("does not switch when something to work on is already picked", async () => {
  const user = userEvent.setup();
  draw(tinyBench());
  await user.click(role("On"));
  await user.click(thing("Branch"));
  await user.click(role("Use"));
  await user.click(thing("Axe"));
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
});

it("opens the explainer by itself the first time, and not the second", async () => {
  const user = userEvent.setup();
  window.localStorage.removeItem("mace:bench-help");
  const first = draw(benchOf(craftOpening));
  void first;
  const sheet = screen.getByRole("dialog", { name: "How the workbench works" });
  expect(sheet).toBeTruthy();
  // Focus is in the sheet.
  const gotIt = within(sheet).getByRole("button", { name: "Got it" });
  expect(document.activeElement).toBe(gotIt);
  expect(sheet.textContent).toContain("✦");
  await user.click(gotIt);
  expect(screen.queryByRole("dialog")).toBeNull();
  // And back to the ? that opens it.
  expect(document.activeElement).toBe(screen.getByRole("button", { name: "How the workbench works" }));
  expect(window.localStorage.getItem("mace:bench-help")).toBe("1");

  cleanup();
  draw(benchOf(craftOpening));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("opens the explainer from the ? and closes it with Escape", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  const help = screen.getByRole("button", { name: "How the workbench works" });
  await user.click(help);
  expect(screen.getByRole("dialog", { name: "How the workbench works" })).toBeTruthy();
  await user.keyboard("{Escape}");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.activeElement).toBe(help);
});

it("shows the explainer every time where the browser has no storage", () => {
  const broken = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("no storage");
  });
  draw(benchOf(craftOpening));
  expect(screen.getByRole("dialog", { name: "How the workbench works" })).toBeTruthy();
  broken.mockRestore();
});

it("leaves Try off with nothing picked, and on once something is", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(off(tryIt())).toBe(true);
  expect(off(screen.getByRole("button", { name: "Clear" }))).toBe(true);
  await user.click(thing("Stick"));
  expect(off(tryIt())).toBe(false);
});

it("gives Try its own ready class, muted only when idle", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(tryIt().className).toContain("bench-go-idle");
  expect(tryIt().className).not.toContain("bench-go-ready");
  await user.click(thing("Stick"));
  expect(tryIt().className).toContain("bench-go-ready");
  expect(off(tryIt())).toBe(false);
});

// The tray can shrink to the sentence and Try, and the choice is kept on the device.
const handle = () => document.querySelector(".bench-tray-handle") as HTMLButtonElement;
const longResult: Line[] = [
  { id: 1, tone: "aside", text: "The knife bites the flint and sparks fly." },
  { id: 2, tone: "aside", text: "A second line that the one-line view leaves out." },
];

it("starts with the tray open", () => {
  draw(benchOf(craftOpening));
  expect(handle().getAttribute("aria-expanded")).toBe("true");
  expect(handle().textContent).toContain("Shrink");
  expect(screen.getByRole("radiogroup", { name: "Fill which box" })).toBeTruthy();
  expect(handle().getAttribute("aria-controls")).toBe(
    document.querySelector(".bench-tray-body")?.id,
  );
});

it("shrinks to the sentence and Try, and expands again, keeping focus on the handle", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Stick"));
  await user.click(handle());
  expect(handle().getAttribute("aria-expanded")).toBe("false");
  expect(handle().textContent).toContain("Show all");
  expect(screen.queryByRole("radiogroup", { name: "Fill which box" })).toBeNull();
  expect(document.querySelector(".bench-note")?.closest("[hidden]")).not.toBeNull();
  expect(sentence()).toBe("Use the stick on …");
  expect(tryIt()).toBeTruthy();
  expect(screen.getByRole("button", { name: "Clear" })).toBeTruthy();
  expect(document.activeElement).toBe(handle());
  await user.click(handle());
  expect(handle().getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByRole("radiogroup", { name: "Fill which box" })).toBeTruthy();
  expect(document.activeElement).toBe(handle());
});

it("still fills the box in hand from the list while shrunk", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(handle());
  await user.click(thing("Stick"));
  expect(sentence()).toBe("Use the stick on …");
});

it("shows a shrunk result as one line that opens the tray", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { latest: longResult });
  await user.click(thing("Stick"));
  await user.click(tryIt());
  // Open: the whole result, in the tray.
  expect(screen.getByText(/A second line/)).toBeTruthy();
  await user.click(handle());
  expect(screen.queryByText(/A second line/)).toBeNull();
  const glance = screen.getByRole("button", { name: /The knife bites the flint/ });
  expect(glance.className).toContain("bench-tray-glance");
  await user.click(glance);
  expect(handle().getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText(/A second line/)).toBeTruthy();
});

it("remembers the choice across a remount", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(handle());
  expect(window.localStorage.getItem("mace:bench-tray")).toBe("shrunk");
  cleanup();
  draw(benchOf(craftOpening));
  expect(handle().getAttribute("aria-expanded")).toBe("false");
  await user.click(handle());
  expect(window.localStorage.getItem("mace:bench-tray")).toBeNull();
  cleanup();
  draw(benchOf(craftOpening));
  expect(handle().getAttribute("aria-expanded")).toBe("true");
});

it("opens, and still shrinks, where the browser has no storage", async () => {
  const user = userEvent.setup();
  const get = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("no storage");
  });
  const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("no storage");
  });
  const remove = vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
    throw new Error("no storage");
  });
  draw(benchOf(craftOpening));
  expect(handle().getAttribute("aria-expanded")).toBe("true");
  await user.click(handle());
  expect(handle().getAttribute("aria-expanded")).toBe("false");
  expect(screen.queryByRole("radiogroup", { name: "Fill which box" })).toBeNull();
  get.mockRestore();
  set.mockRestore();
  remove.mockRestore();
});

it("keeps the Which question in full while shrunk", async () => {
  const user = userEvent.setup();
  window.localStorage.setItem("mace:bench-tray", "shrunk");
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Pebble"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[]}
      choose={[{ index: 0 }, { index: 1 }]}
      {...spies}
    />,
  );
  expect(handle().getAttribute("aria-expanded")).toBe("false");
  const question = screen.getByRole("group", { name: "Which did you mean?" });
  expect(within(question).getAllByRole("button")).toHaveLength(2);
});

it("expands the tray when the bench moves to On by itself, so the note is seen", async () => {
  const user = userEvent.setup();
  window.localStorage.setItem("mace:bench-tray", "shrunk");
  draw(tinyBench());
  expect(handle().getAttribute("aria-expanded")).toBe("false");
  await user.click(thing("Axe"));
  expect(handle().getAttribute("aria-expanded")).toBe("true");
  expect(document.querySelector(".bench-note")?.textContent).toBe(
    "Nothing else goes with the axe. Now tap what to use it on.",
  );
});
