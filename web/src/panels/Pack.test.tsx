/**
 * The pack groups what you carry by what you can do with it, from flags the
 * engine sent, and offers a verb button for anything with a `use`.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Pack, packGroups } from "./Pack";
import type { Carried } from "../protocol";

function stack(overrides: Partial<Carried> & Pick<Carried, "item" | "name">): Carried {
  return { qty: 1, value: null, use: null, wear: null, ...overrides };
}

const crab = stack({ item: "fn:roast-crab", name: "Roast Crab", use: "Eat" });
const cloak = stack({ item: "fn:cloak", name: "Cloak", wear: "back" });
const cobble = stack({ item: "fn:cobble", name: "Beach Cobble", qty: 3 });

afterEach(cleanup);

it("groups by use, then wear, then the rest, and hides the empty ones", () => {
  expect(packGroups([cobble, cloak, crab]).map((g) => [g.id, g.stacks.length])).toEqual([
    ["use", 1],
    ["wear", 1],
    ["other", 1],
  ]);
  expect(packGroups([cobble]).map((g) => g.id)).toEqual(["other"]);
  expect(packGroups([])).toEqual([]);
});

it("puts something you can both use and wear under use", () => {
  const both = stack({ item: "x", name: "Charm", use: "Use", wear: "neck" });
  expect(packGroups([both]).map((g) => g.id)).toEqual(["use"]);
});

it("offers an Eat button named for the thing, which sends that item", async () => {
  const onUse = vi.fn();
  render(<Pack carried={[crab, cobble]} onUse={onUse} />);
  expect(screen.getByRole("heading", { name: "To eat and use" })).toBeTruthy();
  const button = screen.getByRole("button", { name: "Eat Roast Crab" });
  expect(button.textContent).toBe("Eat");
  await userEvent.setup().click(button);
  expect(onUse).toHaveBeenCalledWith("fn:roast-crab");
});

it("offers no button for what has no use, and lists wearables plainly", () => {
  render(<Pack carried={[cloak, cobble]} onUse={() => {}} />);
  expect(screen.queryAllByRole("button")).toEqual([]);
  const wear = screen.getByRole("heading", { name: "To wear or wield" }).parentElement!;
  expect(within(wear).getByText("Cloak")).toBeTruthy();
  const other = screen.getByRole("heading", { name: "Other things" }).parentElement!;
  expect(within(other).getByText("Beach Cobble")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "To eat and use" })).toBeNull();
});

it("disables the button while something is in flight", () => {
  render(<Pack carried={[crab]} busy onUse={() => {}} />);
  expect((screen.getByRole("button", { name: "Eat Roast Crab" }) as HTMLButtonElement).disabled).toBe(true);
});

it("wraps each group in a labelled section", () => {
  render(<Pack carried={[crab, cobble]} onUse={() => {}} />);
  expect(screen.getByRole("region", { name: "To eat and use" })).toBeTruthy();
  expect(screen.getByRole("region", { name: "Other things" })).toBeTruthy();
});

it("says so when the pack is empty", () => {
  render(<Pack carried={[]} />);
  expect(screen.getByText("Nothing but your hands.")).toBeTruthy();
});
