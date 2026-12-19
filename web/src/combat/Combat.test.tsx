/**
 * The fight, on and off the clock.
 *
 * The frames here are a real reflex playthrough of the troll on the bridge,
 * so the windows, the tells and the counter matrix are the engine's own. What
 * these check is that the browser's window is neither kinder nor crueller
 * than the terminal's, because that is the one thing a second front-end must
 * never get wrong.
 */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type {
  Action,
  CombatBegan,
  CombatResolved,
  CombatTell,
  ResponsesOffered,
} from "../protocol";
import { isKind } from "../protocol";
import { Combat, MOVE_STEP, type Fight } from "./Combat";
import { IDEAL, OPENS } from "./TimingBar";
import { fight, winded } from "../test/wire";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/**
 * Pull the fight out of the recorded frames.
 *
 * `combat.begin` arrives once, on the frame that starts the fight; the tell
 * and the answers to it come with every exchange. So this takes the first of
 * the one and the last of the others, which is exactly what the client does.
 */
function recorded(): Fight {
  const events = fight.flatMap((step) => step.frame.events);

  const began = events.find((event): event is CombatBegan =>
    isKind(event, "combat.begin"),
  );
  const tell = events
    .filter((event): event is CombatTell => isKind(event, "combat.tell"))
    .at(-1);
  const responses = events
    .filter((event): event is ResponsesOffered => isKind(event, "combat.responses"))
    .at(-1);

  if (began === undefined || tell === undefined || responses === undefined) {
    throw new Error("the recorded fight is missing its events");
  }
  const vitals = Object.fromEntries(began.combatants.map((one) => [one.actor, one.vital]));
  return { began, tell, responses, vitals, openedAt: 0 };
}

/** Past the fresh-reflex-fight gate, for a test that isn't about the gate
 * itself — a reflex fight otherwise renders no timer, range, or answers to
 * find. No-ops for a tactical fight, which never gates in the first place. */
function pressBegin() {
  const begin = screen.queryByRole("button", { name: "Begin the fight" });
  if (begin !== null) fireEvent.click(begin);
}

function show(fight: Fight, busy = false) {
  const onAnswer = vi.fn<(action: Action) => void>();
  render(
    <Combat fight={fight} onAnswer={onAnswer} busy={busy} staminaOf={40} />,
  );
  pressBegin();
  return onAnswer;
}

function tactical(fight: Fight): Fight {
  return { ...fight, began: { ...fight.began, mode: "tactical" } };
}

// ── The tell ──────────────────────────────────────────────────────────────────

describe("the tell", () => {
  it("is prose, and it is the loudest thing on the screen", () => {
    const fight = recorded();
    show(fight);
    const said = screen.getByText(fight.tell.text);
    expect(said.className).toBe("tell");
    expect(said.getAttribute("aria-live")).toBe("assertive");
  });

  it("names the move when the player has learned to read it", () => {
    const fight = recorded();
    show({ ...fight, tell: { ...fight.tell, type: "overhead" } });
    expect(screen.getByText("(overhead)")).toBeTruthy();
  });

  it("says nothing about a tell that was not legible", () => {
    const fight = recorded();
    show({ ...fight, tell: { ...fight.tell, type: "" } });
    expect(screen.queryByText(/^\(/)).toBeNull();
  });

  it("names who is swinging", () => {
    show(recorded());
    expect(screen.getByRole("heading", { name: /Gorm/ })).toBeTruthy();
  });
});

describe("a combatant's vital pool", () => {
  it("draws a bar for the foe, seeded from combat.begin", () => {
    const fight = recorded();
    show(fight);
    const foe = fight.began.combatants.find((one) => one.side === "enemy");
    if (foe === undefined) throw new Error("the recorded fight has no foe");
    const meter = screen.getByRole("meter", { name: new RegExp(foe.name) });
    expect(meter.getAttribute("aria-valuenow")).toBe(String(Math.round(foe.vital.value)));
  });

  it("reads from the running vitals, not the opening one, once it changes", () => {
    const fight = recorded();
    const foe = fight.began.combatants.find((one) => one.side === "enemy");
    if (foe === undefined) throw new Error("the recorded fight has no foe");
    const wounded = { ...fight, vitals: { ...fight.vitals, [foe.actor]: { ...foe.vital, value: 1 } } };
    show(wounded);
    const meter = screen.getByRole("meter", { name: new RegExp(foe.name) });
    expect(meter.getAttribute("aria-valuenow")).toBe("1");
  });
});

describe("a foe that breaks and runs", () => {
  const routed = (text: string | null) => {
    const base = recorded();
    const foe = base.began.combatants.find((one) => one.side === "enemy")!;
    return {
      foe,
      fight: {
        ...base,
        fled: [foe.actor],
        routs: [
          { kind: "combat.routed" as const, combat: "c", actor: foe.actor, name: foe.name, text },
        ],
      },
    };
  };

  it("says what the author wrote, and marks the gauge fled", () => {
    const { foe, fight } = routed("It bolts into the dark.");
    show(fight);
    expect(screen.getByText("It bolts into the dark.")).toBeTruthy();
    expect(screen.getByText("fled")).toBeTruthy();
    expect(screen.getByRole("meter", { name: new RegExp(foe.name) }).closest("li")?.className).toContain(
      "side-fled",
    );
  });

  it("falls back to a plain line when the author wrote none", () => {
    const { foe, fight } = routed(null);
    show(fight);
    expect(screen.getByText(`${foe.name} breaks and runs.`)).toBeTruthy();
  });
});

describe("what you know about the other side", () => {
  it("shows a read once there is one", () => {
    const base = recorded();
    const foe = base.began.combatants.find((one) => one.side === "enemy");
    if (foe === undefined) throw new Error("the recorded fight has no foe");
    const began = {
      ...base.began,
      combatants: base.began.combatants.map((one) =>
        one.actor === foe.actor ? { ...one, reads: ["Hits hard.", "Quick."] } : one,
      ),
    };
    show({ ...base, began });
    expect(screen.getByText("Hits hard. Quick.")).toBeTruthy();
  });

  it("says nothing about a stranger", () => {
    show(recorded());
    expect(screen.queryByText(/Hits|Quick|Slow|Strength|Speed/)).toBeNull();
  });
});

// ── The window ────────────────────────────────────────────────────────────────

describe("the window", () => {
  it("marks the spot the engine actually rewards", () => {
    // `precision_of` puts the sweet spot three quarters of the way through,
    // falling off half a window either side. A bar that marked a different
    // spot would be worse than no bar.
    expect(IDEAL).toBeCloseTo(0.75, 5);
    expect(OPENS).toBeCloseTo(0.25, 5);

    const { container } = render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    const ideal = container.querySelector<HTMLElement>(".timing-ideal");
    expect(ideal?.style.insetInlineStart).toBe("75%");
    const sweet = container.querySelector<HTMLElement>(".timing-sweet");
    expect(sweet?.style.insetInlineStart).toBe("25%");
  });

  it("drains as the window passes, not just once it has run out", () => {
    vi.useFakeTimers();
    const f = { ...recorded(), openedAt: performance.now() };
    const { container } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    const drain = () => container.querySelector<HTMLElement>(".timing-drain");
    expect(drain()?.style.inlineSize).toBe("100%");

    act(() => vi.advanceTimersByTime(Math.round(f.tell.windowMs / 2)));
    // Close to half rather than exactly: the fake clock's own frame stepping
    // doesn't necessarily land the last tick on precisely half of whatever
    // windowMs a real recording happens to carry.
    expect(parseFloat(drain()?.style.inlineSize ?? "")).toBeCloseTo(50, 0);
  });

  it("draws the drain under the sweet band and the ideal mark, not over them", () => {
    // Both are landmarks a player is watching *for* — a drain painted on top
    // of its own target would hide the one thing it exists to point at for
    // most of the window, which is worse than not drawing a target at all.
    const { container } = render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    const order = [...container.querySelectorAll(".timing > *")].map(
      (node) => node.className,
    );
    expect(order.indexOf("timing-drain")).toBeLessThan(order.indexOf("timing-sweet"));
    expect(order.indexOf("timing-drain")).toBeLessThan(order.indexOf("timing-ideal"));
  });

  it("is absent in tactical mode, and nothing else changes", () => {
    const fight = recorded();
    const { container } = render(
      <Combat
        fight={tactical(fight)}
        onAnswer={() => {}}
        busy={false}
        staminaOf={40}
      />,
    );
    expect(container.querySelector(".timing")).toBeNull();
    expect(screen.getByText(fight.tell.text)).toBeTruthy();
    expect(screen.getByRole("button", { name: /dodge/ })).toBeTruthy();
  });

  it("counts down in numbers for a reader who asked for less motion", () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    const { container } = render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    expect(container.querySelector(".timing")).toBeNull();
    expect(screen.getByRole("timer").textContent).toMatch(/^\d+\.\ds$/);
  });
});

// ── Getting oriented before the clock starts ────────────────────────────────────

describe("a fresh fight's first tell", () => {
  it("waits on a click before starting the timer, but shows the answers to find them by hand first", () => {
    render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    expect(screen.getByRole("button", { name: "Begin the fight" })).toBeTruthy();
    expect(screen.queryByRole("timer")).toBeNull();
    // Visible and findable, but inert: `nudge`/`answer` already no-op while
    // gated, and disabling the button says so instead of leaving what looks
    // like a live control that silently does nothing.
    const dodge = screen.getByRole("button", { name: /dodge/ });
    expect(dodge).toBeTruthy();
    expect(dodge).toHaveProperty("disabled", true);
    // The tell itself is exactly why the gate exists — it's readable while
    // the clock waits.
    expect(screen.getByText(recorded().tell.text)).toBeTruthy();
  });

  it("does not answer for a click on a disabled answer while gated", async () => {
    const user = userEvent.setup();
    const onAnswer = vi.fn<(action: Action) => void>();
    render(
      <Combat fight={recorded()} onAnswer={onAnswer} busy={false} staminaOf={40} />,
    );
    await user.click(screen.getByRole("button", { name: /dodge/ }));
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it("starts the window on the click, not on however long reading it took", () => {
    vi.useFakeTimers();
    // A stand-in for time already spent orienting before the click: if the
    // window measured from here, it would already show as half drained (or
    // worse, already expired) the moment it appeared.
    const f = { ...recorded(), openedAt: performance.now() - recorded().tell.windowMs };
    const { container } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    act(() => vi.advanceTimersByTime(5000));
    fireEvent.click(screen.getByRole("button", { name: "Begin the fight" }));
    expect(container.querySelector<HTMLElement>(".timing-drain")?.style.inlineSize).toBe(
      "100%",
    );
  });

  it("never gates a tactical fight, which has no clock to protect", () => {
    render(
      <Combat fight={tactical(recorded())} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    expect(screen.queryByRole("button", { name: "Begin the fight" })).toBeNull();
    expect(screen.getByRole("button", { name: /dodge/ })).toBeTruthy();
  });

  it("does not gate the next tell of the same fight", async () => {
    const user = userEvent.setup();
    const f = recorded();
    const { rerender } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    await user.click(screen.getByRole("button", { name: /dodge/ }));

    rerender(
      <Combat
        fight={{ ...f, openedAt: f.openedAt + 1 }}
        onAnswer={() => {}}
        busy={false}
        staminaOf={40}
      />,
    );
    expect(screen.queryByRole("button", { name: "Begin the fight" })).toBeNull();
    expect(screen.getByRole("timer")).toBeTruthy();
  });
});

// ── Range ─────────────────────────────────────────────────────────────────────

describe("range", () => {
  it("marks the band and the sweet spot from the wire's own weaponRange", () => {
    const f = recorded();
    const { container } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    const scale = Math.max(f.responses.weaponRange.max, f.tell.distance, 1) * 1.15;
    const pct = (v: number) => (v / scale) * 100;

    const band = container.querySelector<HTMLElement>(".range-band");
    expect(parseFloat(band?.style.insetInlineStart ?? "")).toBeCloseTo(
      pct(f.responses.weaponRange.min),
      3,
    );
    const sweet = container.querySelector<HTMLElement>(".range-sweet");
    expect(parseFloat(sweet?.style.insetInlineStart ?? "")).toBeCloseTo(
      pct(f.responses.weaponRange.sweetMin),
      3,
    );
  });

  it("shows the marker as in range when distance sits inside the band", () => {
    const { container } = render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    expect(container.querySelector(".range-marker")?.className).not.toMatch(
      /range-marker-out/,
    );
  });

  it("flags the marker once distance is pushed outside the weapon's reach", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Combat fight={recorded()} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    await user.keyboard("---");
    expect(container.querySelector(".range-marker")?.className).toMatch(
      /range-marker-out/,
    );
  });

  it("sends the accumulated moveBy with the next answer", async () => {
    const user = userEvent.setup();
    const onAnswer = show(tactical(recorded()));

    await user.keyboard("++-"); // open, open, close — net -1
    await user.click(screen.getByRole("button", { name: /dodge/ }));
    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "dodge",
      moveBy: -1,
    });
  });

  it("carries no moveBy at all when nothing was pressed", async () => {
    const user = userEvent.setup();
    const onAnswer = show(tactical(recorded()));
    await user.click(screen.getByRole("button", { name: /dodge/ }));
    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "dodge",
    });
  });

  it("carries whatever was pressed even into a window that ran out", () => {
    vi.useFakeTimers();
    const f = recorded();
    const onAnswer = show({ ...f, openedAt: performance.now() });

    act(() => {
      screen.getByRole("button", { name: /close the distance/ }).click();
    });
    vi.advanceTimersByTime(f.tell.windowMs + 50);

    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "recover",
      elapsedMs: f.tell.windowMs,
      moveBy: MOVE_STEP,
    });
  });

  it("resets once a new tell replaces the old one", async () => {
    const user = userEvent.setup();
    const f = recorded();
    const { rerender } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    pressBegin();
    await user.keyboard("--"); // closes the distance, so it goes down
    expect(
      screen.getByText(new RegExp(`distance ${f.tell.distance - 2}ft`)),
    ).toBeTruthy();

    rerender(
      <Combat
        fight={{ ...f, tell: { ...f.tell, distance: 10 }, openedAt: f.openedAt + 1 }}
        onAnswer={() => {}}
        busy={false}
        staminaOf={40}
      />,
    );
    expect(screen.getByText(/distance 10ft/)).toBeTruthy();
  });
});

// ── Answering ─────────────────────────────────────────────────────────────────

describe("answering", () => {
  it("sends how long the player took", async () => {
    const user = userEvent.setup();
    const fight = recorded();
    const onAnswer = show({ ...fight, openedAt: performance.now() });

    await user.click(screen.getByRole("button", { name: /dodge/ }));
    const sent = onAnswer.mock.calls[0]?.[0];
    expect(sent?.kind).toBe("combat.input");
    expect(sent).toHaveProperty("response", "dodge");
    expect(sent).toHaveProperty("elapsedMs");
  });

  it("sends no time at all in tactical mode", async () => {
    const user = userEvent.setup();
    const onAnswer = show(tactical(recorded()));

    await user.click(screen.getByRole("button", { name: /parry/ }));
    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "parry",
    });
  });

  it("takes the answer from the keyboard, the way the terminal does", async () => {
    const user = userEvent.setup();
    const onAnswer = show(tactical(recorded()));

    await user.keyboard("b");
    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "block",
    });
  });

  it("does nothing while an answer is already in flight", async () => {
    const user = userEvent.setup();
    const onAnswer = show(tactical(recorded()), true);
    await user.click(screen.getByRole("button", { name: /dodge/ }));
    expect(onAnswer).not.toHaveBeenCalled();
  });
});

describe("a window that runs out", () => {
  it("spends the whole of it, and takes the blow on purpose", () => {
    // The terminal spends the window on a wrong key as readily as a right
    // one. A browser that quietly gave the time back would be a kinder window
    // than the terminal's, and the two have to be the same fight.
    vi.useFakeTimers();
    const fight = recorded();
    const onAnswer = show({ ...fight, openedAt: performance.now() });

    vi.advanceTimersByTime(fight.tell.windowMs + 50);

    expect(onAnswer).toHaveBeenCalledWith({
      kind: "combat.input",
      response: "recover",
      elapsedMs: fight.tell.windowMs,
    });
  });

  it("only gives up once", () => {
    vi.useFakeTimers();
    const fight = recorded();
    const onAnswer = show({ ...fight, openedAt: performance.now() });

    vi.advanceTimersByTime(fight.tell.windowMs * 3);
    expect(onAnswer).toHaveBeenCalledTimes(1);
  });
});

// ── What is being spent ───────────────────────────────────────────────────────

describe("the resources", () => {
  it("shows stamina against the cap the character sheet gave", () => {
    const fight = recorded();
    show(fight);
    const meter = screen.getByRole("meter", { name: "stamina" });
    expect(meter.getAttribute("aria-valuemax")).toBe("40");
    expect(meter.getAttribute("aria-valuenow")).toBe(
      String(Math.round(fight.responses.stamina)),
    );
  });

  it("shows the player's own vital pool beside stamina", () => {
    const fight = recorded();
    const self = fight.began.combatants.find((one) => one.side === "player");
    expect(self).toBeDefined();
    show(fight);
    const meter = screen.getByRole("meter", { name: self!.vital.stat });
    expect(meter.getAttribute("aria-valuenow")).toBe(String(Math.round(self!.vital.value)));
    expect(meter.getAttribute("aria-valuemax")).toBe(String(Math.round(self!.vital.maximum!)));
  });

  it("shows momentum as the multiplier the wire carries, not as a bar", () => {
    // `combat.responses` sends 1.0 through 1.5. A bar would need a ceiling
    // the wire does not state.
    const fight = recorded();
    show({ ...fight, responses: { ...fight.responses, momentum: 1.15 } });
    expect(screen.getByText(/momentum ×1.15/)).toBeTruthy();
  });
});

describe("what beats what", () => {
  it("is a disclosure, closed until the player opens it", async () => {
    const user = userEvent.setup();
    const fight = recorded();
    show(fight);

    const row = fight.began.matrix[0];
    expect(row).toBeDefined();
    const toggle = screen.getByRole("button", { name: "What beats what" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(document.querySelector(".counters")).toBeNull();

    await user.click(toggle);
    expect(document.querySelector(".counters")?.textContent).toContain(row!.type);

    await user.click(screen.getByRole("button", { name: /Hide what beats what/ }));
    expect(document.querySelector(".counters")).toBeNull();
  });
});

describe("each answer says what it beats", () => {
  it("reads the counter matrix backwards, naming only this foe's moves", () => {
    const fight = recorded();
    show(fight);
    // The troll's matrix: sweep is beaten by jump or dodge, overhead by dodge.
    const dodge = screen.getByRole("button", { name: /dodge/ });
    expect(dodge.textContent).toMatch(/beats overhead, sweep/);
    const jump = screen.getByRole("button", { name: /jump/ });
    expect(jump.textContent).toMatch(/beats sweep/);
    // Block beats nothing this troll throws, so it claims nothing.
    const block = screen.getByRole("button", { name: /block/ });
    expect(block.textContent).not.toMatch(/beats/);
  });

  it("keeps the cost apart from the counters, so a phone can set it by the name", () => {
    show(recorded());
    const dodge = screen.getByRole("button", { name: /dodge/ });
    const what = dodge.querySelector(".answer-what");
    const cost = dodge.querySelector(".answer-cost");
    expect(what?.textContent).toMatch(/^beats /);
    if (cost !== null) expect(cost.textContent).toMatch(/stamina$/);
    expect(dodge.querySelector(".answer-what .answer-cost")).toBeNull();
  });

  it("keeps saying so while the table is closed", () => {
    show(recorded());
    expect(screen.getByRole("button", { name: /dodge/ }).textContent).toMatch(/beats/);
    expect(document.querySelector(".counters")).toBeNull();
  });

  it("keeps fleeing, eating and taking the blow out of the main grid", () => {
    const { container } = render(
      <Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} />,
    );
    const aside = container.querySelector(".answers-aside");
    expect(aside?.textContent).toMatch(/flee/);
    expect(aside?.textContent).toMatch(/recover/);
    expect(aside?.textContent).toMatch(/Bread/);
    expect(aside?.textContent).not.toMatch(/dodge/);
  });
});

describe("both sides, as numbers", () => {
  it("states each pool as a count against its cap, not only a bar", () => {
    const fight = recorded();
    const { container } = render(
      <Combat fight={fight} onAnswer={vi.fn()} busy={false} staminaOf={40} />,
    );
    const counts = [...container.querySelectorAll(".side-count")].map((one) => one.textContent);
    expect(counts).toEqual(["50 / 50", "80 / 80"]);
  });
});

describe("the window names its own marks", () => {
  it("labels the ideal instant and the moving now", () => {
    const { container } = render(
      <Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Begin the fight" }));
    const ideal = container.querySelector<HTMLElement>(".timing-label-ideal");
    expect(ideal?.textContent).toBe("perfect");
    expect(ideal?.style.insetInlineStart).toBe(`${IDEAL * 100}%`);
    expect(container.querySelector(".timing-label-now")?.textContent).toBe("now");
    expect(container.querySelector(".timing-now")).not.toBeNull();
  });
});

/** The recorded fight, as it stands right after the player's last answer. */
function afterAnswer(read: "correct" | "wrong"): Fight {
  const base = recorded();
  const self = base.began.combatants.find((one) => one.side === "player")!;
  const foe = base.began.combatants.find((one) => one.side === "enemy")!;
  const last = {
    kind: "combat.resolve" as const,
    combat: base.tell.combat,
    exchange: 2,
    attacker: foe.actor,
    defender: self.actor,
    move: "fantasy.core:club-sweep",
    response: read === "correct" ? "jump" : "block",
    read,
    result: read === "correct" ? "counter" : "clean",
    precision: read === "correct" ? 0.92 : 0.1,
    damageTaken: read === "correct" ? 0 : 12,
    damageDealt: read === "correct" ? 9 : 0,
    critical: false,
    momentum: 1,
    staggered: false,
    needed: 0,
    stamina: 30,
    feint: false,
    distance: 3.5,
    moveBy: 0,
    opening: false,
  };
  const lastTell = { ...base.tell, type: "sweep", text: "The club drops low." };
  return { ...base, last, lastTell, openedAt: 1000 };
}

describe("the result beat", () => {
  it("shows the outcome instead of the next tell, with nothing live", () => {
    show(afterAnswer("correct"));
    expect(screen.getByText("Clean counter")).toBeTruthy();
    expect(screen.queryByText(recorded().tell.text)).toBeNull();
    expect(screen.getByRole("button", { name: /dodge/ }).hasAttribute("disabled")).toBe(true);
    expect(document.querySelector(".timing[role=timer]")).toBeNull();
  });

  it("puts the damage on the side that took it", () => {
    const { container } = render(
      <Combat fight={afterAnswer("wrong")} onAnswer={vi.fn()} busy={false} staminaOf={40} />,
    );
    const hit = container.querySelector(".side-self .side-chip");
    expect(hit?.textContent).toBe("−12");
    expect(container.querySelector(".side-foe .side-chip")).toBeNull();
  });

  it("after a misread, names the move and what beats it — when the tell had named it", () => {
    show(afterAnswer("wrong"));
    expect(screen.getByText("Misread")).toBeTruthy();
    expect(screen.getByText(/You chose block\. Caught square/)).toBeTruthy();
    const lesson = document.querySelector(".beat-lesson");
    expect(lesson?.textContent).toMatch(/That was a sweep — beaten by jump or dodge/);
  });

  it("reveals nothing after the fact about a tell that was vague", () => {
    const fight = afterAnswer("wrong");
    show({ ...fight, lastTell: { ...fight.lastTell!, type: "" } });
    expect(document.querySelector(".beat-lesson")).toBeNull();
  });

  it("opens the next window only on Continue, so reading buys no time", async () => {
    vi.useFakeTimers({ toFake: ["performance", "requestAnimationFrame"] });
    const onAnswer = show(afterAnswer("correct"));
    // A very long look at the result: the tell is not shown and no clock runs.
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.queryByText(recorded().tell.text)).toBeNull();
    expect(document.querySelector(".timing[role=timer]")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    act(() => {
      vi.advanceTimersByTime(500);
    });
    fireEvent.click(screen.getByRole("button", { name: /dodge/ }));
    const sent = onAnswer.mock.calls[0]?.[0];
    expect(sent).toMatchObject({ kind: "combat.input", response: "dodge" });
    // Only the half second since the tell appeared counts.
    const elapsed = sent && "elapsedMs" in sent ? (sent.elapsedMs ?? -1) : -1;
    expect(elapsed).toBeGreaterThanOrEqual(500);
    expect(elapsed).toBeLessThan(700);
  });

  it("stays until Continue, however long, and focuses the button", () => {
    vi.useFakeTimers({ toFake: ["performance", "requestAnimationFrame"] });
    show(afterAnswer("wrong"));
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.getByText("Misread")).toBeTruthy();
    expect(screen.queryByText(recorded().tell.text)).toBeNull();
    const button = screen.getByRole("button", { name: "Continue" });
    expect(document.activeElement).toBe(button);
    fireEvent.click(button);
    expect(screen.getByText(recorded().tell.text)).toBeTruthy();
  });

  it("holds an untimed result the same way, then shows the next tell", () => {
    show(tactical(afterAnswer("correct")));
    expect(screen.getByText("Clean counter")).toBeTruthy();
    expect(screen.queryByText(recorded().tell.text)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByText(recorded().tell.text)).toBeTruthy();
    expect(screen.queryByText("Clean counter")).toBeNull();
  });

  it("continues with Enter", async () => {
    const user = userEvent.setup();
    show(afterAnswer("correct"));
    await user.keyboard("{Enter}");
    expect(screen.getByText(recorded().tell.text)).toBeTruthy();
  });

  it("continues with space, once, and ignores answer keys it cannot be an answer to", async () => {
    const user = userEvent.setup();
    const onAnswer = show(afterAnswer("correct"));
    await user.keyboard("d");
    expect(onAnswer).not.toHaveBeenCalled();
    expect(screen.getByText("Clean counter")).toBeTruthy();
    // Space on the focused button both clicks it and reaches the window; the
    // tell must appear and the next window must not be opened twice over.
    await user.keyboard(" ");
    expect(screen.getByText(recorded().tell.text)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it("does not pass the beat by repeating", () => {
    show(afterAnswer("correct"));
    for (const key of ["Enter", " "]) {
      const event = new KeyboardEvent("keydown", { key, repeat: true, cancelable: true });
      window.dispatchEvent(event);
      expect(event.defaultPrevented).toBe(true);
    }
    expect(screen.getByText("Clean counter")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Continue" })).toBeTruthy();
  });
});

describe("the fight bar", () => {
  it("draws both pools and stamina in the slot it is given, not in the panel", () => {
    const slot = document.createElement("div");
    document.body.append(slot);
    const { container } = render(
      <Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} barSlot={slot} />,
    );
    expect([...slot.querySelectorAll(".side-count")].map((one) => one.textContent)).toEqual([
      "50 / 50",
      "80 / 80",
    ]);
    expect(slot.querySelector("[role=meter][aria-label=stamina]")).not.toBeNull();
    expect(container.querySelector(".sides")).toBeNull();
    slot.remove();
  });

  it("carries the damage chip on the bar that took the hit", () => {
    const slot = document.createElement("div");
    document.body.append(slot);
    const base = recorded();
    const self = base.began.combatants.find((one) => one.side === "player")!;
    const foe = base.began.combatants.find((one) => one.side === "enemy")!;
    const last = {
      kind: "combat.resolve" as const,
      combat: base.tell.combat,
      exchange: 2,
      attacker: foe.actor,
      defender: self.actor,
      move: "m",
      response: "block",
      read: "wrong" as const,
      result: "clean",
      precision: 0.1,
      damageTaken: 7,
      damageDealt: 0,
      critical: false,
      momentum: 1,
      staggered: false,
      needed: 0,
      stamina: 30,
      feint: false,
      distance: 3.5,
      moveBy: 0,
      opening: false,
    };
    render(
      <Combat
        fight={{ ...base, last, lastTell: base.tell, openedAt: 1000 }}
        onAnswer={vi.fn()}
        busy={false}
        staminaOf={40}
        barSlot={slot}
      />,
    );
    expect(slot.querySelector(".side-self .side-chip")?.textContent).toBe("−7");
    slot.remove();
  });
});

describe("pause", () => {
  it("takes the blow on a live window, then holds without showing the tell", () => {
    const fight = recorded();
    const onAnswer = show(fight);
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(onAnswer).toHaveBeenCalledTimes(1);
    expect(onAnswer.mock.calls[0]![0]).toMatchObject({
      kind: "combat.input",
      response: "recover",
      elapsedMs: fight.tell.windowMs,
    });
    expect(
      screen.getByText("Paused — you took the blow to stop the clock. Resume when ready."),
    ).toBeTruthy();
    expect(screen.queryByText(fight.tell.text)).toBeNull();
    expect(document.querySelector(".timing[role=timer]")).toBeNull();
    // The window is not left running to expire a second time.
    expect(screen.getByRole("button", { name: /dodge/ }).hasAttribute("disabled")).toBe(true);
  });

  it("resumes into the next tell with a fresh window, opened on Resume", () => {
    vi.useFakeTimers();
    const base = recorded();
    const onAnswer = vi.fn<(action: Action) => void>();
    const resolved = {
      kind: "combat.resolve" as const,
      combat: base.tell.combat,
      exchange: 2,
      attacker: "a",
      defender: "b",
      move: "m",
      response: "recover",
      read: "wrong" as const,
      result: "clean",
      precision: 0,
      damageTaken: 5,
      damageDealt: 0,
      critical: false,
      momentum: 1,
      staggered: false,
      needed: 0,
      stamina: 30,
      feint: false,
      distance: 3.5,
      moveBy: 0,
      opening: false,
    };
    const { rerender } = render(
      <Combat fight={base} onAnswer={onAnswer} busy={false} staminaOf={40} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Begin the fight" }));
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    // The engine's reply: the blow landed, and the next tell is on its way.
    rerender(
      <Combat
        fight={{ ...base, last: resolved, lastTell: base.tell, openedAt: 5000 }}
        onAnswer={onAnswer}
        busy={false}
        staminaOf={40}
      />,
    );
    // Long past any beat's hold: nothing advances while paused.
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.getByText(/Paused — you took the blow/)).toBeTruthy();
    expect(screen.queryByText(base.tell.text)).toBeNull();
    expect(onAnswer).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(screen.getByText(base.tell.text)).toBeTruthy();
    expect(screen.queryByText(/Paused/)).toBeNull();
    expect(screen.getByRole("timer")).toBeTruthy();
    // The clock started on Resume, so nothing has expired yet.
    expect(onAnswer).toHaveBeenCalledTimes(1);
  });

  it("holds through a breather without sending anything", () => {
    const base = recorded();
    const onAnswer = vi.fn<(action: Action) => void>();
    const resolved = {
      kind: "combat.resolve" as const,
      combat: base.tell.combat,
      exchange: 2,
      attacker: "a",
      defender: "b",
      move: "m",
      response: "dodge",
      read: "correct" as const,
      result: "counter",
      precision: 0.9,
      damageTaken: 0,
      damageDealt: 4,
      critical: false,
      momentum: 1,
      staggered: false,
      needed: 0,
      stamina: 30,
      feint: false,
      distance: 3.5,
      moveBy: 0,
      opening: false,
    };
    render(
      <Combat
        fight={{ ...base, last: resolved, lastTell: base.tell, openedAt: 5000 }}
        onAnswer={onAnswer}
        busy={false}
        staminaOf={40}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(onAnswer).not.toHaveBeenCalled();
    expect(screen.getByText(/Paused/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(screen.getByText(base.tell.text)).toBeTruthy();
    expect(onAnswer).not.toHaveBeenCalled();
  });

  it("is not offered in an untimed fight, which has no clock to stop", () => {
    show(tactical(recorded()));
    expect(screen.queryByRole("button", { name: "Pause" })).toBeNull();
  });
});

describe("stamina, and why an answer will fail", () => {
  /** The recorded fight with the player's stamina set to `stamina`, and each
   * answer's `affordable` worked out from the engine's own costs. */
  function spent(stamina: number): Fight {
    const base = recorded();
    const options = base.responses.options.map((one) => ({
      ...one,
      affordable: stamina >= one.cost,
    }));
    return { ...base, responses: { ...base.responses, stamina, options } };
  }

  const costs = recorded()
    .responses.options.map((one) => one.cost)
    .filter((cost) => cost > 0);
  const cheapest = Math.min(...costs);
  const dearest = Math.max(...costs);

  it("shows what each answer costs, small, on its button", () => {
    show(tactical(recorded()));
    const block = recorded().responses.options.find((one) => one.response === "block")!;
    expect(block.cost).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /block/ }).textContent).toMatch(
      new RegExp(`${block.cost} stamina`),
    );
  });

  it("marks an answer the player cannot afford, and leaves it pressable", async () => {
    const user = userEvent.setup();
    const block = recorded().responses.options.find((one) => one.response === "block")!;
    const onAnswer = show(tactical(spent(block.cost - 0.5)));
    const button = screen.getByRole("button", { name: /block/ });
    expect(button.textContent).toMatch(new RegExp(`too tired — needs ${block.cost}`));
    expect(button.className).toMatch(/answer-tired/);
    expect(button.hasAttribute("disabled")).toBe(false);
    await user.click(button);
    expect(onAnswer).toHaveBeenCalledOnce();
  });

  it("marks nothing while the player can afford everything", () => {
    show(tactical(recorded()));
    expect(document.querySelector(".answer-tired")).toBeNull();
    expect(document.querySelector(".effort-winded")).toBeNull();
  });

  it("turns the meter to 'winded' as soon as any answer is out of reach", () => {
    show(tactical(spent(dearest - 0.5)));
    const effort = document.querySelector(".side-effort");
    expect(effort?.className).toMatch(/effort-winded/);
    expect(effort?.textContent).toMatch(/winded/);
    expect(document.querySelector(".fight-winded")?.textContent).toMatch(/marked too tired/);
  });

  it("reads 'exhausted' once even the cheapest answer is out of reach", () => {
    show(tactical(spent(cheapest - 0.5)));
    expect(document.querySelector(".side-effort")?.textContent).toMatch(/exhausted/);
    expect(document.querySelector(".fight-winded")?.textContent).toMatch(/every answer will fail/);
  });

  it("reads 'exhausted' at zero", () => {
    show(tactical(spent(0)));
    expect(document.querySelector(".side-effort")?.textContent).toMatch(/exhausted/);
  });

  it("emphasises Recover when winded, with what it gives back", () => {
    show(tactical(spent(cheapest - 0.5)));
    const recover = screen.getByRole("button", { name: /recover/i });
    expect(recover.className).toMatch(/answer-urgent/);
    expect(recover.getAttribute("title")).toMatch(
      /catch your breath \(\+\d+(\.\d)? stamina, you take the blow\)/,
    );
    expect(document.querySelector(".fight-winded")?.textContent).toMatch(/catch your breath/);
  });

  it("leaves Recover plain while the player is fresh", () => {
    show(tactical(recorded()));
    expect(screen.getByRole("button", { name: /recover/i }).className).not.toMatch(/urgent/);
  });

  it("warns at the begin gate when the player starts a fight winded", () => {
    const winded = spent(0.2 * recorded().responses.staminaMax);
    render(<Combat fight={winded} onAnswer={vi.fn()} busy={false} staminaOf={40} />);
    expect(document.querySelector(".fight-gate-warning")?.textContent).toMatch(
      /You're winded \(\d+(\.\d)?\/\d+(\.\d)?\)\. Consider recovering early\./,
    );
  });

  it("says nothing at the gate to a player with stamina to spare", () => {
    render(<Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} />);
    expect(document.querySelector(".fight-gate-warning")).toBeNull();
  });

  it("calls a staggered result 'Too tired' and says why, not 'Misread'", () => {
    const base = recorded();
    const self = base.began.combatants.find((one) => one.side === "player")!;
    const foe = base.began.combatants.find((one) => one.side === "enemy")!;
    const last = {
      kind: "combat.resolve" as const,
      combat: base.tell.combat,
      exchange: 2,
      attacker: foe.actor,
      defender: self.actor,
      move: "fantasy.core:club-sweep",
      response: "parry",
      read: "wrong" as const,
      staggered: true,
      needed: 8,
      result: "clean",
      precision: 0,
      damageTaken: 12,
      damageDealt: 0,
      critical: false,
      momentum: 1,
      stamina: 0,
      feint: false,
      distance: 3.5,
      moveBy: 0,
      opening: false,
    };
    show({ ...base, last, lastTell: base.tell, lastHad: 3, openedAt: 1000 });
    expect(screen.getByText("Too tired")).toBeTruthy();
    expect(screen.queryByText("Misread")).toBeNull();
    expect(document.querySelector(".beat-said")?.textContent).toBe(
      "Parry needs 8 stamina; you had 3. The answer failed whatever your timing. " +
        "Recover to catch your breath. You take 12.",
    );
    expect(document.querySelector(".beat-lesson")).toBeNull();
  });
});

// ── A winded enemy's opening ─────────────────────────────────────────────────

/** The recorded fight, at the beat where the troll stops to breathe. */
function opening(): Fight {
  const events = winded.slice(0, -1).flatMap((step) => step.frame.events);
  const began = events.find((event): event is CombatBegan => isKind(event, "combat.begin"));
  const tell = events.filter((event): event is CombatTell => isKind(event, "combat.tell")).at(-1);
  const responses = events
    .filter((event): event is ResponsesOffered => isKind(event, "combat.responses"))
    .at(-1);
  if (began === undefined || tell === undefined || responses === undefined) {
    throw new Error("the recorded opening is missing its events");
  }
  const vitals = Object.fromEntries(began.combatants.map((one) => [one.actor, one.vital]));
  return { began, tell, responses, vitals, openedAt: 0 };
}

describe("a winded enemy's opening", () => {
  it("is a real opening on the wire, with two answers and no window", () => {
    const f = opening();
    expect(f.tell.opening).toBe(true);
    expect(f.tell.windowMs).toBe(0);
    expect(f.responses.opening).toBe(true);
    expect(f.responses.options.map((one) => one.response)).toEqual(["press", "recover"]);
  });

  it("says who is winded, shows the line, and offers two buttons", () => {
    const f = opening();
    show(f);
    expect(document.querySelector(".opening-banner")?.textContent).toMatch(
      /^Gorm is winded — your opening!$/,
    );
    expect(screen.getByText(f.tell.text)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Press the attack/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Catch your breath/ })).toBeTruthy();
    // No other answers: the beat is the choice between these two.
    expect(screen.queryByRole("button", { name: /dodge/i })).toBeNull();
  });

  it("runs no clock and offers no footwork or pause, even in reflex mode", () => {
    const f = opening();
    expect(f.began.mode).toBe("reflex");
    const { container } = render(
      <Combat fight={f} onAnswer={() => {}} busy={false} staminaOf={40} />,
    );
    expect(screen.queryByRole("button", { name: "Begin the fight" })).toBeNull();
    expect(container.querySelector(".timing")).toBeNull();
    expect(screen.queryByRole("timer")).toBeNull();
    expect(screen.queryByRole("button", { name: "close the distance" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Pause/ })).toBeNull();
  });

  it("sends press with no elapsed time and no footwork", async () => {
    const user = userEvent.setup();
    const onAnswer = show(opening());
    await user.click(screen.getByRole("button", { name: /Press the attack/ }));
    expect(onAnswer).toHaveBeenCalledWith({ kind: "combat.input", response: "press" });
  });

  it("sends recover for the breather, on its own key", async () => {
    const user = userEvent.setup();
    const onAnswer = show(opening());
    await user.keyboard("c");
    expect(onAnswer).toHaveBeenCalledWith({ kind: "combat.input", response: "recover" });
  });

  it("shows how the free hit went in the result beat", () => {
    const f = opening();
    const resolved = winded
      .at(-1)
      ?.frame.events.find((event): event is CombatResolved => isKind(event, "combat.resolve"));
    if (resolved === undefined) throw new Error("the recording never took the opening");
    expect(resolved.opening).toBe(true);
    show({ ...f, last: resolved, lastTell: f.tell, openedAt: 1000 });
    expect(screen.getByText("Pressed the attack")).toBeTruthy();
    expect(document.querySelector(".beat-said")?.textContent).toMatch(
      /^You press the attack\. (Your opening lands|Critical opening) for/,
    );
    expect(screen.queryByText("Misread")).toBeNull();
  });
});

describe("a tiring enemy", () => {
  function withFoe(wind: { tired: boolean; winded: boolean }): Fight {
    const base = recorded();
    const foe = base.began.combatants.find((one) => one.side === "enemy");
    if (foe === undefined) throw new Error("no foe");
    return {
      ...base,
      responses: {
        ...base.responses,
        foes: [{ actor: foe.actor, stamina: 0.3, ...wind }],
      },
    };
  }

  it("says nothing about a fresh one", () => {
    show(withFoe({ tired: false, winded: false }));
    expect(document.querySelector(".side-wind")).toBeNull();
  });

  it("marks one that is flagging", () => {
    show(withFoe({ tired: true, winded: false }));
    expect(document.querySelector(".side-wind")?.textContent).toBe("tiring");
  });

  it("marks one that cannot afford another swing", () => {
    show(withFoe({ tired: true, winded: true }));
    expect(document.querySelector(".side-wind")?.textContent).toBe("winded");
  });
});

// ── Who you face ─────────────────────────────────────────────────────────────

describe("who you face", () => {
  /** The recorded fight with a description on every foe, so the block shows. */
  function described(fight: Fight): Fight {
    return {
      ...fight,
      began: {
        ...fight.began,
        combatants: fight.began.combatants.map((one) =>
          one.side === "enemy" ? { ...one, description: "Moss in its hair." } : one,
        ),
      },
    };
  }

  const fold = () => document.querySelector("details.foes-fold") as HTMLDetailsElement;

  it("is whole on the first tell", () => {
    show(described(recorded()));
    expect(fold().open).toBe(true);
    expect(screen.getByText(/Moss in its hair/)).toBeTruthy();
  });

  it("folds to one line after the first exchange, and opens again on a tap", () => {
    show(described(afterAnswer("correct")));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(fold().open).toBe(false);
    expect(fold().querySelector("summary")!.textContent).toMatch(/^Who you face: /);
    act(() => {
      fold().open = true;
      fold().dispatchEvent(new Event("toggle"));
    });
    expect(fold().open).toBe(true);
  });

  it("stays as the player left it", () => {
    const first = described(recorded());
    const onAnswer = vi.fn<(action: Action) => void>();
    const { rerender } = render(
      <Combat fight={first} onAnswer={onAnswer} busy={false} staminaOf={40} />,
    );
    pressBegin();
    act(() => {
      fold().open = false;
      fold().dispatchEvent(new Event("toggle"));
    });
    rerender(
      <Combat
        fight={{ ...first, tell: { ...first.tell }, openedAt: 1 }}
        onAnswer={onAnswer}
        busy={false}
        staminaOf={40}
      />,
    );
    expect(fold().open).toBe(false);
  });
});
