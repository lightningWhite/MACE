/**
 * The standing line says what the weather is doing to you, where you look.
 *
 * A phone player never opens the Character tab, so a slow death by cold must
 * be on the always-visible line, with a text cue as well as a colour.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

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
    hazardSay: { cold: "the cold" },
    ...overrides,
  };
}

afterEach(cleanup);

it("names the cause and the direction when exposure is biting", () => {
  render(<StatusLine status={status} sheet={sheet()} />);
  const cue = screen.getByText(/the cold: badly exposed, and getting worse/);
  expect(cue.textContent).toContain("⚠");
  expect(cue.getAttribute("data-biting")).toBe("true");
});

it("is quiet when nothing is wrong", () => {
  render(
    <StatusLine
      status={status}
      sheet={sheet({ exposure: 0, exposureBand: 0, exposureTrend: "steady", hazards: [] })}
    />,
  );
  expect(screen.queryByText(/exposure|getting worse/)).toBeNull();
});

it("shows recovery without the warning", () => {
  render(
    <StatusLine
      status={status}
      sheet={sheet({ exposureTrend: "easing", hazards: [] })}
    />,
  );
  const cue = screen.getByText(/exposure: badly exposed, and recovering/);
  expect(cue.getAttribute("data-biting")).toBe("false");
});
