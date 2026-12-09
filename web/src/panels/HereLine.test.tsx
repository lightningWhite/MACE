/**
 * The "Here" line is the engine's facts worded; nothing is decided here.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { nightFrames } from "../test/wire";
import { HereLine, hereText } from "./HereLine";

afterEach(cleanup);

it("says nothing when nothing stands here", () => {
  expect(hereText([])).toBeNull();
  const { container } = render(<HereLine fixtures={[]} />);
  expect(container.textContent).toBe("");
});

it("words the engine's codes and counts", () => {
  render(
    <HereLine
      fixtures={[
        { name: "Campfire", note: null, count: 1 },
        { name: "Torch", note: null, count: 2 },
        { name: "Lean-To", note: "under", count: 1 },
        { name: "Fire", note: "beside", count: 1 },
      ]}
    />,
  );
  expect(
    screen.getByText(
      "Here: Campfire · Torch ×2 · Lean-To (you're under it) · Fire (you're beside it)",
    ),
  ).toBeTruthy();
});

it("reads the real First Night frame, with a fire and a lean-to made", () => {
  const frame = nightFrames[nightFrames.length - 1];
  expect(frame).toBeDefined();
  expect(hereText(frame?.view.here ?? [])).toBe(
    "Here: Campfire (you're beside it) · Lean-To (you're under it)",
  );
});
