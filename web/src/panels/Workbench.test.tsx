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
  render(<Workbench bench={bench} busy={extra.busy ?? false} latest={extra.latest ?? []} {...spies} />);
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

  expect(onMake).toHaveBeenCalledWith("spear-test:crude-spear", { "2": "spear-test:flint-shard" });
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
      ? { ...part, using: "spear-test:pebble", usingName: "Pebble", alternatives: [] }
      : part,
  );
  rerender(
    <Workbench bench={{ ...later, knowHow: [{ ...card, parts }] }} busy={false} latest={[]} {...spies} />,
  );
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(spies.onMake).toHaveBeenCalledWith("spear-test:crude-spear", {});
});
