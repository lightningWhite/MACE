/**
 * The standing line says what the weather is doing to you, where you look.
 *
 * A phone player never opens the Character tab, so a slow death by cold must
 * be on the always-visible line, with a text cue as well as a colour.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { StatusLine } from "./StatusLine";
import type { Sheet, WorldStatus } from "../protocol";

const status: WorldStatus = {
  kind: "world.status",
  tick: 40,
  season: "winter",
  time: "18:00",
  location: "camp",
  day: 2,
  dayPart: "dusk",
  place: "Camp",
  region: null,
  weather: null,
  sky: "snow",
  temperature: null,
  temperatureUnit: "celsius",
  light: 0.3,
  indoors: false,
  exposure: 0.4,
};

function sheet(overrides: Partial<Sheet> = {}): Sheet {
  return {
    entity: "hero",
    name: "Hero",
    background: null,
    stats: [],
    exposure: 0.4,
    protection: { cold: 0 },
    hazards: [{ tag: "cold", say: "the cold", keptOff: 0, biting: true }],
    shelteredBy: [],
    exposureTrend: "rising",
    exposureBand: 2,
    exposureStatus: "exposed",
    hazardSay: { cold: "the cold" },
    ...overrides,
  };
}

afterEach(cleanup);

const LABELS = [
  ["sheltered", "Sheltered from the cold"],
  ["exposed", "Exposed: the cold, getting worse"],
  ["hurting", "Being hurt by the cold"],
] as const;

it.each(LABELS)("shows a mark for %s with the words in its name", (exposureStatus, name) => {
  render(<StatusLine status={status} sheet={sheet({ exposureStatus })} />);
  const mark = screen.getByRole("button", { name });
  expect(mark.getAttribute("data-status")).toBe(exposureStatus);
  expect(mark.querySelector("svg")).not.toBeNull();
  // An icon, not a sentence: the words are only the button's own, unseen.
  expect(document.querySelector(".status-text")?.textContent).not.toMatch(/worse|exposure/);
});

it("shows nothing at all when the status is none", () => {
  render(<StatusLine status={status} sheet={sheet({ exposureStatus: "none", hazards: [] })} />);
  expect(screen.queryByRole("button", { name: /sheltered|exposed|hurt/i })).toBeNull();
});

it("shows nothing for a game without exposure", () => {
  const bare: Sheet = { entity: "hero", name: "Hero", background: null, stats: [], exposure: 0 };
  render(<StatusLine status={status} sheet={bare} />);
  expect(screen.queryByRole("button", { name: /sheltered|exposed|hurt/i })).toBeNull();
});

it("names the hazards the game names when none is present", () => {
  render(
    <StatusLine
      status={status}
      sheet={sheet({ exposureStatus: "sheltered", hazards: [], hazardSay: { cold: "the night chill" } })}
    />,
  );
  expect(screen.getByRole("button", { name: "Sheltered from the night chill" })).toBeTruthy();
});

it("has no icon when recovering, and the Character panel says so instead", () => {
  render(<StatusLine status={status} sheet={sheet({ exposureStatus: "recovering", hazards: [] })} />);
  expect(screen.queryByRole("button", { name: /sheltered|exposed|hurt|recover/i })).toBeNull();
});

it("names only what bites when exposed or hurting, and all that is present when sheltered", () => {
  const hazards = [
    { tag: "cold", say: "the cold", keptOff: 0.8, biting: false },
    { tag: "wet", say: "the wet", keptOff: 0, biting: true },
    { tag: "wind", say: "the wind", keptOff: 0.5, biting: true },
  ];
  const { rerender } = render(<StatusLine status={status} sheet={sheet({ exposureStatus: "exposed", hazards })} />);
  expect(screen.getByRole("button", { name: "Exposed: the wet and the wind, getting worse" })).toBeTruthy();
  rerender(<StatusLine status={status} sheet={sheet({ exposureStatus: "hurting", hazards })} />);
  expect(screen.getByRole("button", { name: "Being hurt by the wet and the wind" })).toBeTruthy();
  rerender(<StatusLine status={status} sheet={sheet({ exposureStatus: "sheltered", hazards })} />);
  expect(screen.getByRole("button", { name: "Sheltered from the cold, the wet and the wind" })).toBeTruthy();
});

it("speaks its words as text inside the button, so a change is announced", () => {
  render(<StatusLine status={status} sheet={sheet()} />);
  const mark = screen.getByRole("button", { name: /Exposed/ });
  expect(mark.hasAttribute("aria-label")).toBe(false);
  expect(mark.querySelector(".visually-hidden")?.textContent).toBe("Exposed: the cold, getting worse");
});

it("opens the Character panel when tapped", async () => {
  const open = vi.fn();
  render(<StatusLine status={status} sheet={sheet()} onExposure={open} />);
  await userEvent.click(screen.getByRole("button", { name: /Exposed/ }));
  expect(open).toHaveBeenCalledOnce();
});
