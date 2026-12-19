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
  return { qty: 1, value: null, use: null, wear: null, equip: null, ...overrides };
}

const crab = stack({ item: "fn:roast-crab", name: "Roast Crab", use: "Eat" });
const cloak = stack({ item: "fn:cloak", name: "Cloak", wear: "back", equip: "Wear" });
const knife = stack({ item: "fn:knife", name: "Pocketknife", wear: "mainHand", equip: "Wield" });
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
  const onAct = vi.fn();
  render(<Pack carried={[crab, cobble]} onAct={onAct} />);
  expect(screen.getByRole("heading", { name: "To eat and use" })).toBeTruthy();
  const button = screen.getByRole("button", { name: "Eat Roast Crab" });
  expect(button.textContent).toBe("Eat");
  await userEvent.setup().click(button);
  expect(onAct).toHaveBeenCalledWith({ kind: "use", item: "fn:roast-crab" });
});

it("offers no button for what can do nothing, and a Wear button for a wearable", () => {
  render(<Pack carried={[cloak, cobble]} onAct={() => {}} />);
  expect(screen.queryAllByRole("button").map((b) => b.textContent)).toEqual(["Wear"]);
  const wear = screen.getByRole("heading", { name: "To wear or wield" }).parentElement!;
  expect(within(wear).getByText("Cloak")).toBeTruthy();
  const other = screen.getByRole("heading", { name: "Other things" }).parentElement!;
  expect(within(other).getByText("Beach Cobble")).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "To eat and use" })).toBeNull();
});

it("disables the button while something is in flight", () => {
  render(<Pack carried={[crab]} busy onAct={() => {}} />);
  expect((screen.getByRole("button", { name: "Eat Roast Crab" }) as HTMLButtonElement).disabled).toBe(true);
});

it("wraps each group in a labelled section", () => {
  render(<Pack carried={[crab, cobble]} onAct={() => {}} />);
  expect(screen.getByRole("region", { name: "To eat and use" })).toBeTruthy();
  expect(screen.getByRole("region", { name: "Other things" })).toBeTruthy();
});

it("says so when the pack is empty", () => {
  render(<Pack carried={[]} />);
  expect(screen.getByText("Nothing but your hands.")).toBeTruthy();
});

it("wields a weapon and wears a cloak, sending the equip action", async () => {
  const onAct = vi.fn();
  render(<Pack carried={[cloak, knife]} onAct={onAct} />);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Wield Pocketknife" }));
  expect(onAct).toHaveBeenLastCalledWith({ kind: "equip", item: "fn:knife" });
  await user.click(screen.getByRole("button", { name: "Wear Cloak" }));
  expect(onAct).toHaveBeenLastCalledWith({ kind: "equip", item: "fn:cloak" });
});

it("offers no Wear button once the thing is the one on (equip is null)", () => {
  render(<Pack carried={[stack({ item: "fn:cloak", name: "Cloak", wear: "back" })]} onAct={() => {}} />);
  expect(screen.queryAllByRole("button")).toEqual([]);
});

it("lists what is worn or wielded, with Take off sending unequip", async () => {
  const onAct = vi.fn();
  render(
    <Pack
      carried={[cobble]}
      worn={[
        { item: "fn:knife", name: "Pocketknife", slot: "mainHand", wielded: true },
        { item: "fn:cape", name: "Palm Cape", slot: "back", wielded: false },
      ]}
      onAct={onAct}
    />,
  );
  const region = screen.getByRole("region", { name: "Worn and wielded" });
  expect(within(region).getByText("wielded")).toBeTruthy();
  expect(within(region).getByText("worn")).toBeTruthy();
  await userEvent.setup().click(screen.getByRole("button", { name: "Take off Pocketknife" }));
  expect(onAct).toHaveBeenCalledWith({ kind: "unequip", item: "fn:knife" });
});

it("is not empty when only worn things are left", () => {
  render(
    <Pack
      carried={[]}
      worn={[{ item: "fn:cape", name: "Palm Cape", slot: "back", wielded: false }]}
    />,
  );
  expect(screen.queryByText("Nothing but your hands.")).toBeNull();
  expect(screen.getByText("Palm Cape")).toBeTruthy();
});
