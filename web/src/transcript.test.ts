/**
 * Turning the engine's events into something to read.
 *
 * Every event here came out of the real engine — see `test/wire.ts` — so a
 * test that passes is a test against the protocol as it is, not as this file
 * imagines it.
 */

import { describe, expect, it } from "vitest";

import type { GameEvent } from "./protocol";
import { menuOf, statusOf, transcribe } from "./transcript";
import { afterStep, fight, opening, winded } from "./test/wire";

describe("transcribe", () => {
  it("reads the opening prose in the order it was narrated", () => {
    const lines = transcribe(opening.events);
    expect(lines[0]?.text).toContain("You are a peasant");
    expect(lines.every((line) => line.text.length > 0)).toBe(true);
  });

  it("drops the events a reader has no use for", () => {
    // `scene.entered` and `character.created` are in the stream and are not
    // prose; rendering them would be debris.
    const text = transcribe(opening.events).map((line) => line.text);
    expect(text.some((one) => one.includes("scene.entered"))).toBe(false);
    expect(text.some((one) => one.includes("fenmoor-arrival"))).toBe(false);
  });

  it("gives a journey its own tone", () => {
    const tones = transcribe(afterStep(0).events).map((line) => line.tone);
    expect(tones).toContain("journey");
  });

  it("tells a place's name and its description apart from what is said", () => {
    const lines = transcribe(opening.events);
    // Arriving somewhere narrates the location's name, then its
    // description, then whatever scene plays — three different roles, and
    // a reader should be able to tell which is which without reading the
    // words.
    expect(lines.map((line) => line.tone)).toEqual(
      expect.arrayContaining(["location", "description", "prose"]),
    );
  });

  it("reads the opening's own introduction as plain prose", () => {
    // Nothing else exists yet at that point in the transcript to confuse it
    // with, so it gets no tone of its own.
    const first = transcribe(opening.events)[0];
    expect(first?.tone).toBe("prose");
    expect(first?.text).toContain("You are a peasant");
  });

  it("says why a journey stopped", () => {
    const text = transcribe(afterStep(0).events).map((line) => line.text);
    expect(text.some((one) => one.startsWith("The journey stops:"))).toBe(true);
  });

  it("collapses a run of identical leg text into one line and a count", () => {
    const leg = (n: number): GameEvent => ({
      kind: "travel.leg",
      route: "north-road",
      leg: n,
      of: 6,
      waypoint: null,
      text: "The barley gives out and the wood starts.",
    });
    const events: GameEvent[] = [leg(1), leg(2), leg(3), leg(4)];

    const lines = transcribe(events);

    expect(lines).toHaveLength(1);
    expect(lines[0]?.text).toBe("The barley gives out and the wood starts. (×4)");
    expect(lines[0]?.tone).toBe("journey");
  });

  it("does not collapse leg lines that actually differ", () => {
    const events: GameEvent[] = [
      { kind: "travel.leg", route: "r", leg: 1, of: 3, waypoint: null, text: "One." },
      { kind: "travel.leg", route: "r", leg: 2, of: 3, waypoint: null, text: "Two." },
      { kind: "travel.leg", route: "r", leg: 3, of: 3, waypoint: null, text: "One." },
    ];

    const text = transcribe(events).map((line) => line.text);
    expect(text).toEqual(["One.", "Two.", "One."]);
  });

  it("does not let a repeated line elsewhere in the stream count toward a run", () => {
    const events: GameEvent[] = [
      { kind: "travel.leg", route: "r", leg: 1, of: 2, waypoint: null, text: "Same." },
      { kind: "narrate", text: "Something happens.", pause: false, role: "say" },
      { kind: "travel.leg", route: "r", leg: 2, of: 2, waypoint: null, text: "Same." },
    ];

    const text = transcribe(events).map((line) => line.text);
    expect(text).toEqual(["Same.", "Something happens.", "Same."]);
  });

  it("never collapses repetition outside a journey — that is still two things said", () => {
    const events: GameEvent[] = [
      { kind: "narrate", text: "The elder nods.", pause: false, role: "say" },
      { kind: "narrate", text: "The elder nods.", pause: false, role: "say" },
    ];

    const text = transcribe(events).map((line) => line.text);
    expect(text).toEqual(["The elder nods.", "The elder nods."]);
  });

  it("phrases a stat change the way a player reads one", () => {
    const events: GameEvent[] = [
      {
        kind: "stat.changed",
        actor: "hero",
        stat: "stamina",
        delta: -6,
        value: 34,
        reason: "the road",
      },
      {
        kind: "inventory.changed",
        actor: "hero",
        item: "fantasy.core:bread",
        delta: -1,
        quantity: 1,
      },
    ];
    expect(transcribe(events).map((line) => line.text)).toEqual([
      "-6 stamina (the road)",
      "-1 bread",
    ]);
  });

  it("leaves out what changed in anybody else's pack", () => {
    // Peasant's Quest sells bread as a scene: four effects, two of them the
    // peddler's. Only the player's half is theirs to read.
    const events: GameEvent[] = [
      { kind: "inventory.changed", actor: "hero", item: "core:gold", delta: -2, quantity: 8 },
      { kind: "inventory.changed", actor: "hero", item: "core:bread", delta: 1, quantity: 3 },
      { kind: "inventory.changed", actor: "peddler", item: "core:gold", delta: 2, quantity: 2 },
      { kind: "inventory.changed", actor: "peddler", item: "core:bread", delta: -1, quantity: 5 },
    ];
    expect(transcribe(events, { current: false }, "hero").map((line) => line.text)).toEqual([
      "-2 gold, +1 bread",
    ]);
  });

  it("says a deal at a stall once, as the deal", () => {
    const events: GameEvent[] = [
      { kind: "inventory.changed", actor: "hero", item: "v:grain", delta: 1, quantity: 1 },
      { kind: "inventory.changed", actor: "hero", item: "v:gold", delta: -11, quantity: 489 },
      {
        kind: "trade.done",
        merchant: "v:keeper",
        market: "v:farm-market",
        good: "v:grain",
        item: "v:grain",
        qty: 1,
        sell: false,
        coin: 11,
      },
    ];
    expect(transcribe(events, { current: false }, "hero").map((line) => line.text)).toEqual([
      "Bought 1 grain for 11 coin.",
    ]);
  });

  it("does not render a whole number as a decimal", () => {
    const events: GameEvent[] = [
      { kind: "stat.changed", actor: "h", stat: "hp", delta: 8, value: 8, reason: null },
    ];
    expect(transcribe(events)[0]?.text).toBe("+8 hp");
  });
});

describe("losing the vital pool", () => {
  const lost = (stat: string): GameEvent[] => [
    { kind: "stat.changed", actor: "hero", stat, delta: -2, value: 8, reason: "the cold" },
  ];

  it("is a warning, not a dim aside", () => {
    const [one] = transcribe(lost("hitpoints"), { current: false }, "hero", {}, "hitpoints");
    expect(one?.tone).toBe("warning");
    expect(one?.text).toBe("-2 hitpoints (the cold)");
  });

  it("leaves other stats, and gains, as asides", () => {
    expect(transcribe(lost("stamina"), { current: false }, "hero", {}, "hitpoints")[0]?.tone).toBe(
      "aside",
    );
    const heal: GameEvent[] = [
      { kind: "stat.changed", actor: "hero", stat: "hitpoints", delta: 3, value: 9, reason: null },
    ];
    expect(transcribe(heal, { current: false }, "hero", {}, "hitpoints")[0]?.tone).toBe("aside");
  });
});

describe("an exchange", () => {
  /**
   * Every exchange the recorded reflex fight resolved, as lines.
   *
   * One `fighting` flag shared across every frame, the way the client's own
   * ref is: the recording's fight spans several frames, and whether a frame
   * is mid-fight is state carried forward, not something one frame says on
   * its own.
   */
  function lines() {
    const fighting = { current: false };
    return fight
      .flatMap((step) => transcribe(step.frame.events, fighting))
      .map((one) => one.text);
  }

  it("names the result and the read, not the arithmetic", () => {
    // The recording reads the first tell right and the second one wrong.
    const said = lines();
    expect(said).toContain(
      "Clean counter — you read it, perfectly timed. Your opening lands for 3.7.",
    );
    expect(
      said.some((one) => one.startsWith("Caught square — you misread it,")),
    ).toBe(true);
  });

  it("says what a blow cost", () => {
    expect(lines().some((one) => one.includes("You take 15."))).toBe(true);
  });

  it("names who the fight is with", () => {
    expect(lines()).toContain("Fighting: Gorm");
  });

  it("does not also print the bare pool number combat.resolve already named", () => {
    // The recording's mid-fight frames carry a `stat.changed` for both
    // fighters' vital pool alongside `combat.resolve` — the terminal drops
    // the former on purpose, and so should this.
    expect(lines().some((one) => /^[-+]\d/.test(one))).toBe(false);
  });

  it("stops swallowing pool changes once the fight is over", () => {
    const fighting = { current: false };
    transcribe(
      [{ kind: "combat.begin", combat: "c", mode: "reflex", combatants: [], canFlee: true, matrix: [] }],
      fighting,
    );
    transcribe(
      [{ kind: "combat.end", combat: "c", outcome: "won", exchanges: 1, spoils: [] }],
      fighting,
    );
    const after = transcribe(
      [{ kind: "stat.changed", actor: "hero", stat: "stamina", delta: 4, value: 20, reason: null }],
      fighting,
    );
    expect(after.map((one) => one.text)).toEqual(["+4 stamina"]);
  });

  it("still says what eating bread gave mid-fight", () => {
    const fighting = { current: true };
    const said = transcribe(
      [
        { kind: "stat.changed", actor: "hero", stat: "stamina", delta: 6, value: 20, reason: "bread" },
        { kind: "inventory.changed", actor: "hero", item: "core:bread", delta: -1, quantity: 2 },
        { kind: "stat.changed", actor: "hero", stat: "hp", delta: -3, value: 7, reason: "the troll" },
      ],
      fighting,
      "hero",
    );
    expect(said.map((one) => one.text)).toEqual(["+6 stamina (bread)", "-1 bread"]);
  });

  it("uses the words the terminal uses", () => {
    const events: GameEvent[] = [
      {
        kind: "combat.resolve",
        combat: "c",
        exchange: 1,
        attacker: "a",
        defender: "d",
        move: "m",
        response: "parry",
        read: "correct",
        result: "absorbed",
        precision: 0.7,
        damageTaken: 0,
        damageDealt: 0,
        critical: false,
        momentum: 1,
        stamina: 20,
        feint: false,
      },
    ];
    expect(transcribe(events)[0]?.text).toBe(
      "Taken on the guard — you read it, well timed.",
    );
  });

  it("owns up to a feint the player fell for", () => {
    const events: GameEvent[] = [
      {
        kind: "combat.resolve",
        combat: "c",
        exchange: 1,
        attacker: "a",
        defender: "d",
        move: "m",
        response: "block",
        read: "wrong",
        result: "clean",
        precision: 0.1,
        damageTaken: 4,
        damageDealt: 0,
        critical: false,
        momentum: 1,
        stamina: 20,
        feint: true,
      },
    ];
    expect(transcribe(events)[0]?.text).toContain("It was a feint.");
  });

  it("says what pressing a winded enemy's opening did, in the terminal's words", () => {
    const said = transcribe(winded.at(-1)?.frame.events ?? []).map((one) => one.text);
    const pattern = /^You press the attack\. (Your opening lands|Critical opening) for \d/;
    expect(said.some((one) => pattern.test(one))).toBe(true);
  });

  it("says how a fight ended, in the terminal's words", () => {
    const events: GameEvent[] = [
      { kind: "combat.end", combat: "c", outcome: "fled", exchanges: 3, spoils: [] },
    ];
    expect(transcribe(events)[0]?.text).toBe(
      "You are away, and it is behind you.",
    );
  });
});

describe("statusOf", () => {
  it("finds the standing line the frame ended on", () => {
    const status = statusOf(opening.events);
    expect(status?.place).toBe("Fenmoor");
    expect(status?.day).toBe(1);
  });

  it("is null for a frame that carried none", () => {
    expect(statusOf([{ kind: "narrate", text: "x", pause: false, role: "say" }])).toBeNull();
  });
});

describe("combat states", () => {
  const base = { kind: "combat.state", combat: "combat#1", actor: "demo:hero" } as const;

  it("says when a state begins, turns a blow, and ends", () => {
    const events: GameEvent[] = [
      { ...base, state: "warded", phase: "begin", exchanges: 3 },
      { ...base, state: "obscured", phase: "trigger", exchanges: 0 },
      { ...base, state: "warded", phase: "end", exchanges: 0 },
    ];
    expect(transcribe(events).map((one) => one.text)).toEqual([
      "hero is warded for 3 exchanges.",
      "hero is obscured: the blow goes wide.",
      "hero is no longer warded.",
    ]);
  });

  it("says a worn state, which has no length, without one", () => {
    const events: GameEvent[] = [{ ...base, state: "obscured", phase: "begin", exchanges: 0 }];
    expect(transcribe(events).map((one) => one.text)).toEqual(["hero is obscured."]);
  });
});

describe("menuOf", () => {
  it("finds the options on offer", () => {
    const options = menuOf(opening.events);
    expect(options?.map((option) => option.prompt)).toContain("Take the north road");
  });

  it("is null when the frame offered none, so the last menu stands", () => {
    expect(menuOf(afterStep(2).events)).toBeNull();
  });
});

describe("rest until morning", () => {
  const woken = (reason: string, detail: string | null): GameEvent => ({
    kind: "rest.interrupted",
    reason,
    tick: 50,
    slept: 6,
    detail,
  });

  it("says why the sleeper woke, in words, as a warning", () => {
    const [fire] = transcribe([woken("protection", "Campfire")]);
    expect(fire?.text).toBe("You wake shivering: the Campfire has given out.");
    expect(fire?.tone).toBe("warning");
    expect(transcribe([woken("hurt", null)])[0]?.text).toBe("You wake hurting.");
    expect(transcribe([woken("weather", "Squall")])[0]?.text).toBe(
      "You wake as the Squall comes in.",
    );
    expect(transcribe([woken("protection", null)])[0]?.text).toContain("what was keeping");
  });

  it("says nothing for a game that ended, and plain words for a code it does not know", () => {
    expect(transcribe([woken("ended", null)])).toEqual([]);
    expect(transcribe([woken("never-heard-of-it", null)])[0]?.text).toBe("You wake.");
  });

  it("says a rest that ran its course slept until first light", () => {
    const [line] = transcribe([{ kind: "rest.ended", reason: "dawn", tick: 58, slept: 22 }]);
    expect(line?.text).toBe("You sleep until first light.");
  });
});

describe("pause", () => {
  it("marks a narrate line the author asked to hold after", () => {
    const lines = transcribe([
      { kind: "narrate", text: "The ground shudders.", pause: true, role: "say" },
      { kind: "narrate", text: "Something breaks cover.", pause: false, role: "say" },
    ]);
    expect(lines.map((one) => one.pause === true)).toEqual([true, false]);
  });
});

describe("a sky that goes round in a circle on the road", () => {
  const sky = (condition: string, text: string): GameEvent => ({
    kind: "weather.changed",
    region: "r",
    condition,
    name: condition,
    intensity: 0.5,
    tags: [],
    visibility: 1,
    temperature: null,
    temperatureUnit: "celsius",
    text,
  });
  const said = (events: GameEvent[]) => transcribe(events).map((line) => line.text);

  it("says overcast, clear, overcast, clear as two sentences", () => {
    expect(
      said([
        sky("overcast", "The sky closes over."),
        sky("clear", "The cloud breaks up."),
        sky("overcast", "The sky closes over."),
        sky("clear", "The cloud breaks up."),
      ]),
    ).toEqual(["The sky closes over.", "The cloud breaks up."]);
  });

  it("still says where the sky ended up", () => {
    expect(
      said([
        sky("drizzle", "A thin rain starts."),
        sky("overcast", "The sky closes over."),
        sky("drizzle", "A thin rain starts."),
        sky("rain", "The rain sets in."),
      ]),
    ).toEqual(["A thin rain starts.", "The rain sets in."]);
  });

  it("leaves a sky that only moves on alone", () => {
    expect(
      said([sky("overcast", "Grey."), sky("drizzle", "Wet."), sky("rain", "Rain.")]),
    ).toEqual(["Grey.", "Wet.", "Rain."]);
  });
});

describe("a skip whose sky goes round", () => {
  it("still says where the sky ended, after the marker", () => {
    const sky = (condition: string, text: string): GameEvent => ({
      kind: "weather.changed",
      region: "r",
      condition,
      name: condition,
      intensity: 0.5,
      tags: [],
      visibility: 1,
      temperature: null,
      temperatureUnit: "celsius",
      text,
    });
    const lines = transcribe([
      sky("overcast", "The sky closes over."),
      sky("clear", "The cloud breaks up."),
      sky("overcast", "The sky closes over again."),
      {
        kind: "world.time",
        tick: 40,
        day: 2,
        dayPart: "dawn",
        season: "spring",
        elapsed: 60,
        minutes: 1800,
      },
    ]);
    expect(lines.map((one) => one.text)).toEqual([
      "— 30 hours pass · Day 2, dawn —",
      "The sky closes over again.",
    ]);
  });
});

describe("needs", () => {
  it("says a need changing band, as a warning once it hurts", () => {
    const [worse] = transcribe([{ kind: "need.changed", need: "hunger", band: 2, from: 1 }]);
    expect(worse?.text).toBe("You are hungry.");
    expect(worse?.tone).toBe("aside");
    const [dire] = transcribe([{ kind: "need.changed", need: "thirst", band: 3, from: 2 }]);
    expect(dire?.text).toBe("You are dying of thirst.");
    expect(dire?.tone).toBe("warning");
  });

  it("says a rest woken by one", () => {
    const [woke] = transcribe([
      { kind: "rest.interrupted", reason: "hunger", tick: 5, slept: 2, detail: null },
    ]);
    expect(woke?.text).toBe("You wake, starving.");
  });
});

describe("a rest woken by a need", () => {
  it("says the waking, not the band change that caused it", () => {
    const lines = transcribe([
      { kind: "need.changed", need: "hunger", band: 3, from: 2 },
      { kind: "rest.interrupted", reason: "hunger", tick: 5, slept: 2, detail: null },
    ]);
    expect(lines.map((one) => one.text)).toEqual(["You wake, starving."]);
  });

  it("still says a band change the rest did not stop for", () => {
    const lines = transcribe([
      { kind: "need.changed", need: "thirst", band: 2, from: 1 },
      { kind: "rest.interrupted", reason: "hunger", tick: 5, slept: 2, detail: null },
    ]);
    expect(lines.map((one) => one.text)).toEqual(["You are parched.", "You wake, starving."]);
  });
});
