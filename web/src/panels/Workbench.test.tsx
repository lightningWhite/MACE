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
import { afterEach, expect, it, vi } from "vitest";

import type { Workbench as Bench } from "../protocol";
import { afterCraft, craftOpening } from "../test/wire";
import type { Line } from "../transcript";
import { Workbench } from "./Workbench";

afterEach(cleanup);

function benchOf(frame: { view: { workbench?: Bench } }): Bench {
  const bench = frame.view.workbench;
  if (bench === undefined) throw new Error("the recording has no workbench");
  return bench;
}

function draw(bench: Bench, extra: { busy?: boolean; latest?: Line[] } = {}) {
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  render(
    <Workbench bench={bench} busy={extra.busy ?? false} latest={extra.latest ?? []} {...spies} />,
  );
  return spies;
}

it("lists the pack with quantities, and sends a Craft for what was tapped", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));

  expect(screen.getByText("In your pack")).toBeTruthy();
  expect(screen.getByRole("button", { name: /Flint Shard\s*×3/ })).toBeTruthy();

  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  await user.click(screen.getByRole("button", { name: /^Pebble/ }));
  expect(screen.getByRole("button", { name: /^Stick/ }).getAttribute("aria-pressed")).toBe("true");
  await user.click(screen.getByRole("button", { name: /^Lash/ }));

  expect(onCraft).toHaveBeenCalledTimes(1);
  const [things, verb] = onCraft.mock.calls[0] as [string[], string];
  expect([...things].sort()).toEqual(["spear-test:pebble", "spear-test:stick"]);
  expect(verb).toBe("spear-test:lash");
});

it("clears the selection after an attempt", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));

  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  await user.click(screen.getByRole("button", { name: /^Lash/ }));
  expect(screen.getByRole("button", { name: /^Stick/ }).getAttribute("aria-pressed")).toBe("false");
});

it("toggles a thing off when it is tapped twice", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));

  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  expect(screen.getByRole("button", { name: /^Lash/ })).toHaveProperty("disabled", true);
  expect(onCraft).not.toHaveBeenCalled();
});

it("greys a disabled verb and prints its reason, not just a tooltip", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(screen.getByRole("button", { name: /^Stick/ }));

  const heat = screen.getByRole("button", { name: /^Heat/ });
  expect(heat).toHaveProperty("disabled", true);
  expect(screen.getByText("You'd need a fire to hold them over.")).toBeTruthy();
  await user.click(heat);
  expect(onCraft).not.toHaveBeenCalled();
});

it("needs something tapped before a verb can be used", () => {
  draw(benchOf(craftOpening));
  expect(screen.getByRole("button", { name: /^Lash/ })).toHaveProperty("disabled", true);
  expect(screen.getByText(/Tap what to work with/)).toBeTruthy();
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

it("stops everything while the engine is busy", () => {
  draw(benchOf(craftOpening), { busy: true });
  expect(screen.getByRole("button", { name: /^Think/ })).toHaveProperty("disabled", true);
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

it("shows a know-how card with what Make would use and a swap marker", async () => {
  const user = userEvent.setup();
  draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getByRole("article");
  expect(within(card).getByText("Crude Spear")).toBeTruthy();
  expect(within(card).getByRole("button", { name: /Obsidian Blade.*⇄/ })).toBeTruthy();
  expect(card.textContent).toContain("Stick");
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
    "2": "spear-test:flint-shard",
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
  // The last step: no stick and no vine left.
  const { onMake } = draw(benchOf(afterCraft(11)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getByRole("article");
  expect(within(card).getByRole("button", { name: "Make" })).toHaveProperty("disabled", true);
  expect(card.textContent).toContain("✗ missing: a straight stick, something to bind with");
  expect(onMake).not.toHaveBeenCalled();
});

it("prints a card's own reason before what is missing, and marks an unmade recipe", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(11));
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
    part.index === 2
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

function withThings(
  bench: Bench,
  change: (thing: Bench["pack"][number], index: number) => object,
): Bench {
  return {
    ...bench,
    pack: bench.pack.map((thing, at) => ({ ...thing, ...change(thing, at) })),
  };
}

it("greys junk but leaves it selectable, and says so to a screen reader", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  draw(withThings(bench, (_thing, at) => ({ junk: at === 0 })));

  const [first] = bench.pack;
  if (first === undefined) throw new Error("empty pack");
  const junk = screen.getByRole("button", {
    name: new RegExp(`^${first.name}`),
  });
  expect(junk.className).toContain("bench-thing-junk");
  expect(junk.textContent).toContain("(no use)");
  await user.click(junk);
  expect(junk.getAttribute("aria-pressed")).toBe("true");
  expect(
    screen.getAllByRole("button").filter((one) => one.className.includes("junk")),
  ).toHaveLength(1);
});

it("highlights what shares a recipe group with everything picked, from opaque groups alone", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const groups = [[1, 2], [2, 3], [3], [2], [9]];
  draw(withThings(bench, (_thing, at) => ({ goesWith: groups[at] ?? [] })));
  const names = bench.pack.map((one) => one.name);
  const button = (at: number) => screen.getByRole("button", { name: new RegExp(`^${names[at]}`) });

  await user.click(button(0));
  // Shares group 2 with things 1 and 3.
  expect(button(1).className).toContain("bench-thing-with");
  expect(button(3).className).toContain("bench-thing-with");
  expect(button(2).className).not.toContain("bench-thing-with");

  await user.click(button(1));
  // Now it must share a group with both picked: only group 2 is in both, so 3 stays.
  expect(button(3).className).toContain("bench-thing-with");
  expect(button(4).className).not.toContain("bench-thing-with");
});

it("highlights nothing when the engine sent no groups (guided and strict)", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  expect(document.querySelectorAll(".bench-thing-with")).toHaveLength(0);
});

it("draws the result under the verbs the player tapped, and scrolls it into view", async () => {
  const user = userEvent.setup();
  const scroll = vi.fn();
  window.HTMLElement.prototype.scrollIntoView = scroll;
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);

  await user.click(screen.getByRole("button", { name: /^Stick/ }));
  await user.click(screen.getByRole("button", { name: /^Lash/ }));
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: "You're onto something." }]}
      {...spies}
    />,
  );

  const result = screen.getByRole("status");
  const think = screen.getByRole("button", { name: /^Think/ });
  // Below the verbs and Think, not at the top of the panel.
  expect(think.compareDocumentPosition(result) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(scroll).toHaveBeenCalledWith({ behavior: "smooth", block: "nearest" });
  expect(screen.getAllByRole("status")).toHaveLength(1);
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
});

it("lights only what shares one recipe with everything picked, not pairwise", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  // A {0}, B {1}: picked together they share nothing, so C {0,1} stays dark.
  const groups = [[0], [1], [0, 1]];
  draw(withThings(bench, (_thing, at) => ({ goesWith: groups[at] ?? [] })));
  const names = bench.pack.map((one) => one.name);
  const button = (at: number) => screen.getByRole("button", { name: new RegExp(`^${names[at]}`) });
  await user.click(button(0));
  expect(button(2).className).toContain("bench-thing-with");
  await user.click(button(1));
  expect(button(2).className).not.toContain("bench-thing-with");
});
