/**
 * The story menu is the place: options about something carried are the Pack's.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Choices } from "./Choices";
import type { Option } from "../protocol";

const options: Option[] = [
  { prompt: "Follow the shore", available: true, hint: null },
  { prompt: "Eat Roast Crab", available: true, hint: null, item: { kind: "use", id: "x:crab" } },
  { prompt: "Wield Pocketknife", available: true, hint: null, item: { kind: "equip", id: "x:knife" } },
  { prompt: "Take off Palm Cape", available: true, hint: null, item: { kind: "unequip", id: "x:cape" } },
  { prompt: "Rest until morning", available: true, hint: null },
];

afterEach(cleanup);

it("leaves out options about carried things", () => {
  render(<Choices options={options} onChoose={() => {}} busy={false} />);
  expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual([
    "Follow the shore",
    "Rest until morning",
  ]);
});

it("still sends the engine's own index for what is shown", async () => {
  const onChoose = vi.fn();
  render(<Choices options={options} onChoose={onChoose} busy={false} />);
  await userEvent.setup().click(screen.getByRole("button", { name: "Rest until morning" }));
  expect(onChoose).toHaveBeenCalledWith(4);
});

it("points to the Pack when only item options remain", () => {
  render(<Choices options={options.slice(1, 4)} onChoose={() => {}} busy={false} />);
  expect(screen.getByText("Nothing to do here but what's in your Pack.")).toBeTruthy();
});

it("says there is nothing to do when there are no options at all", () => {
  render(<Choices options={[]} onChoose={() => {}} busy={false} />);
  expect(screen.getByText("There is nothing to do here.")).toBeTruthy();
});
