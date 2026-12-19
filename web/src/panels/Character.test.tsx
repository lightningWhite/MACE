/**
 * The character panel.
 *
 * Ability stats used to render as a 3-letter abbreviation with no cap shown
 * at all — easy to miss, and no way to see growth happen even once it was
 * possible. These check the fuller rendering: the stat's real name, and its
 * cap only when there's one worth showing.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";

import { Character } from "./Character";
import type { Gauge, Sheet } from "../protocol";

function gauge(overrides: Partial<Gauge> = {}): Gauge {
  return {
    stat: "strength",
    value: 50,
    maximum: null,
    role: "ability",
    ...overrides,
  };
}

function sheet(stats: Gauge[]): Sheet {
  return { entity: "hero", name: "Hero", background: null, stats, exposure: 0 };
}

afterEach(cleanup);

it("shows an ability stat by its full name, not a 3-letter abbreviation", () => {
  render(<Character sheet={sheet([gauge({ stat: "strength", value: 72 })])} />);
  expect(screen.getByText("strength")).toBeTruthy();
  expect(screen.queryByText("str")).toBeNull();
});

it("shows a cap once there is one to show", () => {
  render(<Character sheet={sheet([gauge({ stat: "stamina", value: 8, maximum: 100 })])} />);
  expect(screen.getByText("8")).toBeTruthy();
  expect(screen.getByText("/100")).toBeTruthy();
});

it("shows no cap when the projection reports none", () => {
  render(<Character sheet={sheet([gauge({ stat: "speed", maximum: null })])} />);
  expect(screen.queryByText(/\//)).toBeNull();
});

it("never shows a living pool as zero: 0.4 hitpoints is 1, and only nothing is 0", () => {
  const pool = (value: number) =>
    sheet([gauge({ stat: "hitpoints", value, maximum: 24, role: "vital" })]);
  const { rerender } = render(<Character sheet={pool(0.4)} />);
  expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("1");
  rerender(<Character sheet={pool(0)} />);
  expect(screen.getByRole("meter").getAttribute("aria-valuenow")).toBe("0");
});

function chilled(overrides: Partial<Sheet> = {}): Sheet {
  return {
    ...sheet([]),
    exposure: 0.5,
    protection: { cold: 0.8, wet: 0 },
    hazards: [
      { tag: "cold", say: "the cold", keptOff: 0.8, biting: true },
      { tag: "wet", say: "the wet", keptOff: 0, biting: true },
    ],
    shelteredBy: [{ kind: "fixture", name: "Campfire", protects: { cold: 0.8 } }],
    exposureTrend: "rising",
    exposureBand: 2,
    hazardSay: { cold: "the cold", wet: "the wet" },
    ...overrides,
  };
}

it("says why you are cold, which way it is going, and what keeps it off", () => {
  render(<Character sheet={chilled()} />);
  expect(screen.getByText(/getting worse/)).toBeTruthy();
  expect(screen.getByText(/the cold bites/)).toBeTruthy();
  expect(screen.getByText(/kept off 80%/)).toBeTruthy();
  expect(screen.getByText(/the wet bites/)).toBeTruthy();
  expect(screen.getByText(/Campfire \(the cold 80%\)/)).toBeTruthy();
  expect(screen.getByText(/badly exposed, and getting worse/)).toBeTruthy();
});

it("says plainly when nothing keeps a biting hazard off", () => {
  render(<Character sheet={chilled({ shelteredBy: [], protection: { cold: 0, wet: 0 } })} />);
  expect(screen.getByText("Nothing here keeps it off.")).toBeTruthy();
});

it("says recovering when it is easing, and shows nothing for a game without exposure", () => {
  const { rerender } = render(<Character sheet={chilled({ exposureTrend: "easing", hazards: [] })} />);
  expect(screen.getByText(/recovering/)).toBeTruthy();
  rerender(<Character sheet={sheet([])} />);
  expect(screen.queryByLabelText("Against the weather")).toBeNull();
});

it("says plainly when it is rising from nothing", () => {
  render(<Character sheet={chilled({ exposure: 0, exposureBand: 0 })} />);
  expect(screen.getByText(/not feeling it yet, but it's getting worse/)).toBeTruthy();
});

it("words each band the same way the terminal does", () => {
  const words = ["", "feeling it", "badly exposed", "being hurt by it", "in a bad way"];
  for (const [band, word] of words.entries()) {
    if (band === 0) continue;
    cleanup();
    render(<Character sheet={chilled({ exposureBand: band, exposureTrend: "steady" })} />);
    expect(screen.getByText(`Exposure: ${word}`)).toBeTruthy();
  }
});

it("leads with the same status word the status bar's mark is named by", () => {
  const { rerender } = render(<Character sheet={chilled({ exposureStatus: "sheltered" })} />);
  const region = screen.getByLabelText("Against the weather");
  expect(region.firstElementChild?.textContent).toBe("Sheltered · the cold and the wet");
  rerender(<Character sheet={chilled({ exposureStatus: "exposed" })} />);
  expect(screen.getByLabelText("Against the weather").firstElementChild?.textContent).toMatch(/^Exposed/);
  rerender(<Character sheet={chilled({ exposureStatus: "hurting" })} />);
  expect(screen.getByLabelText("Against the weather").firstElementChild?.textContent).toMatch(/^Being hurt/);
});

it("says recovering when nothing is sheltering you and it is easing", () => {
  render(
    <Character
      sheet={chilled({ exposureStatus: "recovering", exposureTrend: "easing", hazards: [], shelteredBy: [], exposureBand: 1 })}
    />,
  );
  expect(screen.getByLabelText("Against the weather").firstElementChild?.textContent).toMatch(/^Recovering/);
});

it("shows each need that is on, with its word and what relieves it", () => {
  render(
    <Character
      sheet={{
        ...sheet([]),
        needs: [
          { need: "hunger", value: 60, band: 2, say: "hunger", relievedBy: ["Roast Crab"] },
          { need: "thirst", value: 10, band: 0, say: "thirst", relievedBy: [] },
        ],
      }}
    />,
  );
  const hunger = document.querySelector("[data-need='hunger']");
  expect(hunger?.textContent).toBe("Hunger: hungry · you have Roast Crab");
  expect(document.querySelector("[data-need='thirst']")?.textContent).toBe("Thirst: fine");
});

it("shows no needs for a game without them", () => {
  render(<Character sheet={sheet([])} />);
  expect(document.querySelector(".needs")).toBeNull();
});

it("lists what is worn and wielded by name, and nothing when there is none", () => {
  const { rerender } = render(
    <Character
      sheet={sheet([])}
      worn={[
        { item: "fn:knife", name: "Pocketknife", slot: "mainHand", wielded: true },
        { item: "fn:cape", name: "Palm Cape", slot: "back", wielded: false },
      ]}
    />,
  );
  const list = screen.getByRole("region", { name: "Worn and wielded" });
  expect(list.textContent).toContain("Pocketknife");
  expect(list.textContent).toContain("Palm Cape");
  rerender(<Character sheet={sheet([])} worn={[]} />);
  expect(screen.queryByRole("region", { name: "Worn and wielded" })).toBeNull();
});
