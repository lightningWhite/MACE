import { describe, expect, it } from "vitest";

import type { GameEvent } from "./protocol";
import { transcribe } from "./transcript";

const rain = (text: string): GameEvent => ({
  kind: "weather.changed",
  region: "r",
  condition: text,
  text,
});

const passed = (elapsed: number, minutes: number): GameEvent => ({
  kind: "world.time",
  tick: 40,
  day: 2,
  dayPart: "dawn",
  season: "spring",
  elapsed,
  minutes,
});

describe("time passing", () => {
  it("marks a skip and folds its weather to the last line", () => {
    const lines = transcribe([
      { kind: "narrate", text: "You sleep.", pause: false, role: "say" },
      rain("The sky closes over."),
      rain("The rain sets in."),
      rain("The sky has cleared."),
      passed(40, 1200),
    ]);
    expect(lines.map((one) => one.text)).toEqual([
      "You sleep.",
      "— 20 hours pass · Day 2, dawn —",
      "The sky has cleared.",
    ]);
    expect(lines[1]?.tone).toBe("time");
  });

  it("says nothing about a single tick", () => {
    const lines = transcribe([rain("Rain."), passed(1, 30)]);
    expect(lines.map((one) => one.text)).toEqual(["Rain."]);
  });

  it("marks a skip that had no weather", () => {
    const lines = transcribe([passed(2, 60)]);
    expect(lines.map((one) => one.text)).toEqual(["— an hour pass · Day 2, dawn —"]);
  });

  it("counts days for a long skip", () => {
    const lines = transcribe([passed(200, 6000)]);
    expect(lines[0]?.text).toContain("4 days pass");
  });

  it("keeps a journey's weather, cues each leg and closes with the road", () => {
    const leg = (n: number, time: string): GameEvent => ({
      kind: "travel.leg",
      route: "r",
      leg: n,
      of: 2,
      waypoint: null,
      text: "You walk.",
      time,
    });
    const lines = transcribe([leg(1, "09:30"), rain("Rain."), leg(2, "10:00"), passed(4, 120)]);
    expect(lines.map((one) => one.text)).toEqual([
      "You walk. · 09:30",
      "Rain.",
      "You walk. · 10:00",
      "— 2 hours on the road · Day 2, dawn —",
    ]);
  });
});
