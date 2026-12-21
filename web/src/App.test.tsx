/**
 * The client, rendered.
 *
 * Every frame these tests feed it came out of the real engine, so what is
 * being checked is that the client draws what MACE actually sends — not what
 * a hand-written fixture wishes it sent.
 */

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { GAP } from "./scroll";
import {
  DeadSocket,
  LiveSocket,
  afterStep,
  afterCraft as afterCraftStep,
  craftOpening,
  craftSteps,
  fakeService,
  fight,
  opening,
  packSteps,
} from "./test/wire";

function stub(service: ReturnType<typeof fakeService>) {
  vi.stubGlobal("fetch", service.fetcher);
  vi.stubGlobal("WebSocket", DeadSocket);
}

/** Get past the opening screen and into the game. */
async function play(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
  await user.click(screen.getByRole("button", { name: "Begin" }));
  await screen.findByText(/You are a peasant/);
  await pastPauses(user);
}

/**
 * Click a choice, tapping Continue first for however long the story holds it
 * back (an author's `pause`).
 */
async function pick(user: ReturnType<typeof userEvent.setup>, name: RegExp | string) {
  for (let held = 0; held < 6; held += 1) {
    const found = await waitFor(() => {
      const option = screen.queryByRole("button", { name });
      const more = screen.queryByRole("button", { name: "Continue" });
      if (option === null && more === null) throw new Error("nothing to click yet");
      return option ?? more!;
    });
    await user.click(found);
    if (found.textContent !== "Continue") return;
  }
}

/** Tap Continue until the named button is on the page, leaving it unclicked. */
async function pickUntil(user: ReturnType<typeof userEvent.setup>, name: RegExp | string) {
  for (let held = 0; held < 6; held += 1) {
    await waitFor(() => {
      if (
        screen.queryByRole("button", { name }) === null &&
        screen.queryByRole("button", { name: "Continue" }) === null
      ) {
        throw new Error("nothing to click yet");
      }
    });
    if (screen.queryByRole("button", { name }) !== null) return;
    await user.click(screen.getByRole("button", { name: "Continue" }));
  }
}

/** Tap Continue for as long as the story is holding something back. */
async function pastPauses(user: ReturnType<typeof userEvent.setup>) {
  for (let held = 0; held < 5; held += 1) {
    const more = screen.queryByRole("button", { name: "Continue" });
    if (more === null) return;
    await user.click(more);
  }
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

// ── Before the first tick ─────────────────────────────────────────────────────

describe("the opening", () => {
  it("offers the worlds and the people you could be", async () => {
    stub(fakeService());
    render(<App />);

    expect(await screen.findByRole("button", { name: /Farmhand/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Poacher/ })).toBeTruthy();
  });

  it("shows what a background grants, in the engine's own words", async () => {
    stub(fakeService());
    render(<App />);

    const farmhand = await screen.findByRole("button", { name: /Farmhand/ });
    expect(farmhand.textContent).toContain("strength +8");
    expect(farmhand.textContent).toContain("2 × bread");
  });

  it("will not begin until the question is answered", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);

    await screen.findByRole("button", { name: /Farmhand/ });
    expect(screen.getByRole("button", { name: "Begin" })).toHaveProperty(
      "disabled",
      true,
    );

    await user.click(screen.getByRole("button", { name: /Poacher/ }));
    expect(screen.getByRole("button", { name: "Begin" })).toHaveProperty(
      "disabled",
      false,
    );
  });

  it("spends creation points without going past what is left", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    const more = await screen.findByRole("button", { name: "more strength" });
    for (let click = 0; click < 16; click += 1) await user.click(more);

    // Fifteen points exist; the sixteenth click has nothing to spend.
    expect(screen.getByText("0 left")).toBeTruthy();
    expect(more).toHaveProperty("disabled", true);
  });

  it("offers the clock a player wants, and sends it", async () => {
    // docs/10 § Accessibility: reflex mode for people who want it slower.
    // Half speed — a video player's "0.5x" — is twice the window.
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    const speed = screen.getByLabelText("Speed");
    await user.clear(speed);
    await user.type(speed, "0.5");
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    const opened = service.calls.find(
      (call) => call.path === "/api/sessions" && call.method === "POST",
    );
    expect(opened?.body).toMatchObject({ timePressure: 0.5 });
  });

  it("asks for the fight as written unless told otherwise", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    const opened = service.calls.find(
      (call) => call.path === "/api/sessions" && call.method === "POST",
    );
    expect(opened?.body).toMatchObject({ timePressure: 1 });
  });

  it("leaves combat mode to the game unless told otherwise", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    const opened = service.calls.find(
      (call) => call.path === "/api/sessions" && call.method === "POST",
    );
    expect(opened?.body).not.toHaveProperty("combatMode");
  });

  it("sends the combat mode a player picked, overriding the game's own", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: /Untimed/ }));
    // Choosing untimed hides the now-irrelevant clock section.
    expect(screen.queryByRole("heading", { name: "The clock" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    const opened = service.calls.find(
      (call) => call.path === "/api/sessions" && call.method === "POST",
    );
    expect(opened?.body).toMatchObject({ combatMode: "tactical" });
  });

  it("says so when the service will not open a session", async () => {
    const user = userEvent.setup();
    stub(fakeService({ failOpen: "no game packs found" }));
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    expect(await screen.findByText("no game packs found")).toBeTruthy();
  });
});

// ── Playing ───────────────────────────────────────────────────────────────────

describe("the game", () => {
  it("reads the opening prose and offers what may be done", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(screen.getByRole("button", { name: /Take the north road/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /Say goodbye to Hallam/ })).toBeTruthy();
  });

  it("scrolls the page to the top so a resumed scroll position doesn't hide the opening", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    const scrollTo = vi.fn();
    vi.stubGlobal("scrollTo", scrollTo);
    render(<App />);
    scrollTo.mockClear(); // only the transition into the game itself is asserted
    await play(user);

    expect(scrollTo).toHaveBeenCalledWith(0, 0);
  });

  it("appends what happens next rather than replacing it", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    // The opening is still there: a transcript, not a teleprompter. Memory
    // starts collapsed, so opening it is what makes that transcript visible
    // again rather than losing it.
    await user.click(screen.getByRole("button", { name: "Memory" }));
    expect(screen.getByText(/You are a peasant/)).toBeTruthy();
  });

  it("sends the choice the player clicked, by index", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await waitFor(() => expect(service.taken()).toBe(1));

    const acted = service.calls.filter((call) => call.path.endsWith("/actions"));
    expect(acted[0]?.body).toEqual({ kind: "choose", option: 3 });
  });

  it("sends a combat mode change from the settings panel", async () => {
    // The recorded fixture opened `tactical` (docs/07-combat.md's own
    // untimed baseline), so `Untimed` is already the standing choice —
    // picking `Timed` is the one that actually asks for something new.
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await user.click(screen.getByRole("button", { name: "Timed" }));
    await waitFor(() => expect(service.taken()).toBe(1));

    const acted = service.calls.filter((call) => call.path.endsWith("/actions"));
    expect(acted[0]?.body).toEqual({
      kind: "settings.combat-mode",
      combatMode: "reflex",
    });
  });

  it("shows an unavailable option, and why", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await pick(user, /Speak to the troll/);
    await pickUntil(user, /Pay the toll/);

    const toll = await screen.findByRole("button", { name: /Pay the toll/ });
    expect(toll).toHaveProperty("disabled", true);
    expect(toll.textContent).toContain("gold");
  });

  it("can be left for the picker without ending the session", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await user.click(screen.getByRole("button", { name: /Choose a different game/ }));

    // Back at the picker — nothing was sent to close or discard the session.
    expect(await screen.findByRole("button", { name: "Continue" })).toBeTruthy();
    expect(service.calls.some((call) => call.path.includes("/actions"))).toBe(false);
  });
});

// ── Memory, and what stays on show whether it is open or not ─────────────────

describe("memory", () => {
  it("starts collapsed, since a fresh game's memory is empty", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(screen.getByRole("button", { name: "Memory" }).getAttribute("aria-expanded")).toBe(
      "false",
    );
  });

  it("keeps the latest tick on show once memory is collapsed", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    // A second tick, so the opening is no longer the latest thing that
    // happened and has somewhere to fall back into.
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    // Memory starts collapsed (an empty one at the very start of a game
    // would otherwise look broken rather than quiet); open it first so
    // there is something to collapse back down from.
    const toggle = screen.getByRole("button", { name: "Memory" });
    await user.click(toggle);
    await user.click(toggle);

    // The opening was folded into history the moment it stopped being the
    // latest thing that happened, so collapsing memory hides it —
    expect(screen.queryByText(/You are a peasant/)).toBeNull();
    // — but this tick's own prose survives, because collapsing memory is not
    // the same as leaving the room.
    expect(screen.getByText(/The journey stops:/)).toBeTruthy();
  });

  it("shows history again once memory is reopened", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    const toggle = screen.getByRole("button", { name: "Memory" });
    await user.click(toggle); // open
    await user.click(toggle); // collapse
    await user.click(toggle); // reopen

    expect(screen.getByText(/You are a peasant/)).toBeTruthy();
  });

  it("opens scrolled to its foot, at what happened last", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    // jsdom lays nothing out, so give the box a height to scroll through and
    // watch where it is sent.
    const sent: number[] = [];
    const height = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "scrollHeight");
    Object.defineProperty(HTMLElement.prototype, "scrollHeight", {
      configurable: true,
      get: () => 900,
    });
    const scrollTo = HTMLElement.prototype.scrollTo;
    HTMLElement.prototype.scrollTo = function (options?: ScrollToOptions | number) {
      if (typeof options === "object" && options.top !== undefined) sent.push(options.top);
    } as typeof HTMLElement.prototype.scrollTo;
    try {
      await user.click(screen.getByRole("button", { name: "Memory" }));
      expect(sent).toContain(900);
    } finally {
      HTMLElement.prototype.scrollTo = scrollTo;
      if (height !== undefined) {
        Object.defineProperty(HTMLElement.prototype, "scrollHeight", height);
      } else {
        delete (HTMLElement.prototype as { scrollHeight?: number }).scrollHeight;
      }
    }
  });
});

// ── Where the game runs ───────────────────────────────────────────────────────

describe("choosing an engine", () => {
  it("says it is playing against a server when there is one", async () => {
    stub(fakeService());
    render(<App />);
    expect(
      await screen.findByText(/Playing against a MACE server/),
    ).toBeTruthy();
  });

  it("falls through to the engine in the tab when there is not", async () => {
    // A static deployment has no `/api` at all. The client asks rather than
    // being told at build time, so one build serves both. See ADR-0005.
    const booting = vi.fn();
    vi.stubGlobal("fetch", fakeService({ absent: true }).fetcher);
    vi.stubGlobal(
      "Worker",
      class {
        postMessage = booting;
        terminate() {}
        onmessage: unknown = null;
      },
    );
    render(<App />);

    expect(
      await screen.findByText(/The engine is running in this tab/),
    ).toBeTruthy();
    // And it has started asking the worker to boot.
    await waitFor(() => expect(booting).toHaveBeenCalled());
  });
});

// ── Offline ───────────────────────────────────────────────────────────────────

describe("with no network", () => {
  it("opens, and says what it can and cannot do", async () => {
    // The shell is cached, so the app loads. The game is not, and will not be
    // until the engine moves into the tab. Saying so beats a spinner.
    vi.spyOn(navigator, "onLine", "get").mockReturnValue(false);
    stub(fakeService());
    render(<App />);

    expect(await screen.findByRole("status")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("your save is here");
    vi.restoreAllMocks();
  });

  it("says nothing about it when the network is there", async () => {
    stub(fakeService());
    render(<App />);
    await screen.findByRole("button", { name: /Farmhand/ });
    expect(screen.queryByRole("status")).toBeNull();
  });
});

// ── Playing it with a keyboard ────────────────────────────────────────────────

describe("keyboard play", () => {
  it("keeps focus in the game after a turn", async () => {
    // The button the player pressed is gone by the time the frame lands.
    // Without this a keyboard player tabs back in from the top of the page
    // after every single turn.
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    await waitFor(() => {
      expect(document.activeElement?.tagName).toBe("BUTTON");
      expect(document.activeElement?.closest(".action")).toBeTruthy();
    });
  });

  it("does not take focus before the player has done anything", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    // The player is reading. Nothing has stolen the caret.
    expect(document.activeElement?.className).not.toContain("choice");
  });

  it("says it is waiting, so a screen reader does not read a stale menu", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    const pane = document.querySelector(".action");
    expect(pane?.getAttribute("aria-busy")).toBe("false");
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);
    expect(pane?.getAttribute("aria-busy")).toBe("false");
  });
});

// ── The panels ────────────────────────────────────────────────────────────────

describe("the panels", () => {
  it("draws the pools the game's rules named", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Character" }));
    const vital = opening.view.sheet.stats.find((gauge) => gauge.role === "vital");
    expect(vital).toBeDefined();
    const meter = screen.getByRole("meter", { name: vital!.stat });
    expect(meter.getAttribute("aria-valuenow")).toBe(String(Math.round(vital!.value)));
  });

  it("opens the Character panel from the status bar's exposure mark", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(opening.view.sheet.exposureStatus).toBe("exposed");
    await user.click(screen.getByRole("button", { name: /^Exposed: .*getting worse$/ }));
    expect(screen.getByRole("tab", { name: "Character" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByLabelText("Against the weather")).toBeTruthy();
  });

  it("names what is in the pack", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Pack" }));
    const pack = screen.getByRole("region", { name: "Pack" });
    for (const stack of opening.view.carried) {
      expect(within(pack).getAllByText(stack.name).length).toBeGreaterThan(0);
    }
  });

  it("sends a use action for a stack with a use, and stays in the Pack to show what it did", async () => {
    const user = userEvent.setup();
    // A reply with nothing the story must show (the recording's own Pack step).
    const service = fakeService({ script: packSteps });
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Pack" }));
    const pack = screen.getByRole("region", { name: "Pack" });
    await user.click(within(pack).getByRole("button", { name: "Use Bread" }));
    const sent = service.calls.find((call) => call.path.endsWith("/actions"));
    expect(sent?.body).toEqual({ kind: "use", item: "fantasy.core:bread" });
    // The sheet stays up, so a player can eat again without leaving the Pack,
    // and what happened is told at the top of it.
    expect(document.querySelector(".shell")!.classList.contains("sheet-open")).toBe(true);
    const result = await within(pack).findByRole("status");
    expect(result.textContent?.length ?? 0).toBeGreaterThan(0);
  });

  it("stays on the map after a journey from it, with where it led above the map", async () => {
    const user = userEvent.setup();
    // A reply with nothing the story must show: no lead-in, fight or stop.
    const service = fakeService({ script: packSteps });
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Map" }));
    const node = document.querySelector<SVGGElement>(".place-reachable");
    expect(node).not.toBeNull();
    await user.click(node!);
    const sent = service.calls.find((call) => call.path.endsWith("/actions"));
    expect(sent?.body).toMatchObject({ kind: "choose" });
    expect(document.querySelector(".shell")!.classList.contains("sheet-open")).toBe(true);
    await waitFor(() => expect(document.querySelector(".map-latest")).not.toBeNull());
  });

  it("brings the story back when a journey from the map is stopped on the road", async () => {
    const user = userEvent.setup();
    // The recording's north road ends on the road, at the troll.
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Map" }));
    await user.click(document.querySelector<SVGGElement>(".place-reachable")!);
    await screen.findByText(/The journey stops:/);
    expect(document.querySelector(".shell")!.classList.contains("sheet-open")).toBe(false);
  });

  it("keeps item options out of the story menu, and takes things off from the Pack", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);
    await play(user);

    // The engine offered them (the terminal needs that), the story leaves them out.
    const offered = (opening.events.filter((e) => e.kind === "choices").at(-1) as {
      options: { prompt: string; item?: unknown }[];
    }).options;
    expect(offered.some((o) => o.prompt === "Take off Reaping Hook" && o.item !== undefined)).toBe(true);
    expect(screen.queryByRole("button", { name: "Take off Reaping Hook" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Use Bread" })).toBeNull();
    // The place stays, and sends the engine's own index.
    await user.click(screen.getByRole("button", { name: "Take the north road" }));
    const first = service.calls.find((call) => call.path.endsWith("/actions"));
    expect(first?.body).toEqual({
      kind: "choose",
      option: offered.findIndex((o) => o.prompt === "Take the north road"),
    });
  });

  it("lists what is worn in the Pack and on the Character tab, and the Pack takes it off", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    stub(service);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Character" }));
    expect(
      within(screen.getByRole("region", { name: "Worn and wielded" })).getByText("Reaping Hook"),
    ).toBeTruthy();
    await user.click(screen.getByRole("tab", { name: "Pack" }));
    const pack = screen.getByRole("region", { name: "Pack" });
    await user.click(within(pack).getByRole("button", { name: "Take off Reaping Hook" }));
    const sent = service.calls.find((call) => call.path.endsWith("/actions"));
    expect(sent?.body).toEqual({ kind: "unequip", item: "peasants-quest:reaping-hook" });
  });

  it("reads the journal's current stage", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Journal" }));
    const journal = screen.getByRole("region", { name: "Journal" });
    const quest = opening.view.journal[0];
    expect(quest).toBeDefined();
    expect(within(journal).getByText(quest!.name)).toBeTruthy();
  });

  it("keeps a standing line, because the world runs whether you act or not", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(screen.getByRole("contentinfo").textContent).toContain(
      "Day 1 · day · Fenmoor",
    );

    // It follows the player down the road rather than going stale.
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await waitFor(() =>
      expect(screen.getByRole("contentinfo").textContent).toContain(
        "The Old Bridge",
      ),
    );
  });
});

// ── The layout: one story column, and the panels beside it ──────────────────

describe("the layout", () => {
  it("opens one panel at a time from its tab", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    // The map is what the side shows first.
    expect(screen.getByRole("tab", { name: "Map" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByRole("region", { name: "Pack" })).toBeNull();

    await user.click(screen.getByRole("tab", { name: "Pack" }));
    expect(screen.getByRole("tab", { name: "Pack" }).getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tab", { name: "Map" }).getAttribute("aria-selected")).toBe("false");
    expect(screen.getByRole("tabpanel").id).toBe("panel-pack");
  });

  it("brings a phone's sheet up with a tab, and puts it away with Story", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    const { container } = render(<App />);
    await play(user);
    const shell = container.querySelector(".shell");

    expect(shell?.classList.contains("sheet-open")).toBe(false);
    await user.click(screen.getByRole("tab", { name: "Journal" }));
    expect(shell?.classList.contains("sheet-open")).toBe(true);
    await user.click(screen.getByRole("button", { name: /Back to the story/ }));
    expect(shell?.classList.contains("sheet-open")).toBe(false);
    await user.click(screen.getByRole("tab", { name: "Journal" }));
    await user.click(screen.getByRole("button", { name: "Story" }));
    expect(shell?.classList.contains("sheet-open")).toBe(false);
  });

  it("keeps the choices in the story column, right after what just happened", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);
    const story = screen.getByRole("main");
    expect(within(story).getByRole("button", { name: /Take the north road/ })).toBeTruthy();
    const latest = story.querySelector(".current-tick");
    const action = story.querySelector(".action");
    expect(latest?.nextElementSibling).toBe(action);
  });

  it("states the player's pools in the top bar, on every tab", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    const { container } = render(<App />);
    await play(user);
    const vital = opening.view.sheet.stats.find((gauge) => gauge.role === "vital")!;
    const pool = container.querySelector(".topbar-pool-vital");
    expect(pool?.textContent).toContain(String(Math.round(vital.value)));
  });
});

/** The recorded opening with its narration replaced by the given lines. */
function told(lines: Array<[string, boolean]>, over: Partial<typeof opening> = {}) {
  const events = opening.events.filter((event) => event.kind !== "narrate");
  const said = lines.map(([text, pause]) => ({
    kind: "narrate" as const,
    text,
    pause,
    role: "say" as const,
  }));
  return { ...opening, ...over, events: [...said, ...events] };
}

describe("pause", () => {
  it("steps through two pauses in one frame, one tap each, with focus after", async () => {
    const user = userEvent.setup();
    stub(
      fakeService({
        opening: told([
          ["First beat.", true],
          ["Second beat.", true],
          ["Third beat.", false],
        ]),
      }),
    );
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText("First beat.");
    expect(screen.queryByText("Second beat.")).toBeNull();

    await user.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByText("Second beat.");
    expect(screen.queryByText("Third beat.")).toBeNull();
    expect(screen.queryByRole("button", { name: /Take the north road/ })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Continue" }));
    await screen.findByText("Third beat.");
    expect(screen.getByRole("button", { name: /Take the north road/ })).toBeTruthy();
    expect(document.activeElement?.tagName).toBe("BUTTON");
  });

  it("leads with the lines a Continue lets through, not the foot of the column", async () => {
    const user = userEvent.setup();
    stub(
      fakeService({
        opening: told([
          ["First beat.", true],
          ["Second beat.", false],
        ]),
      }),
    );
    // jsdom has no layout: the revealed line sits far down the column, below
    // the line already read, and everything else sits at its top.
    const measure = vi
      .spyOn(HTMLElement.prototype, "getBoundingClientRect")
      .mockImplementation(function (this: HTMLElement) {
        const top = this.textContent === "Second beat." ? 900 : 0;
        return { top, bottom: top + 10 } as DOMRect;
      });
    const focus = vi.spyOn(HTMLElement.prototype, "focus");
    try {
      render(<App />);
      await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
      await user.click(screen.getByRole("button", { name: "Begin" }));
      await screen.findByText("First beat.");
      const column = document.querySelector<HTMLElement>("main.story")!;
      column.scrollTop = 0;

      await user.click(screen.getByRole("button", { name: "Continue" }));
      await screen.findByText("Second beat.");
      await waitFor(() => expect(column.scrollTop).toBe(900 - GAP));
      // Focus moved to the choices without scrolling the column to them.
      expect(document.activeElement?.tagName).toBe("BUTTON");
      expect(focus).toHaveBeenLastCalledWith({ preventScroll: true });
    } finally {
      measure.mockRestore();
      focus.mockRestore();
    }
  });

  it("does not hold the ending behind a pause", async () => {
    const user = userEvent.setup();
    stub(
      fakeService({
        opening: told([["It is over.", true]], {
          playing: false,
          view: { ...opening.view, outcome: "won", endedBecause: null },
        }),
      }),
    );
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText("It is over.");
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    expect(screen.getByRole("button", { name: "Again" })).toBeTruthy();
  });

  it("holds the menu behind Continue, and shows nothing held back twice", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/They tell you the king has called/);

    // Lines after the pause, and the choices, wait.
    expect(screen.queryByText(/The geese scatter/)).toBeNull();
    expect(screen.queryByRole("button", { name: /Take the north road/ })).toBeNull();

    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/The geese scatter/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /Take the north road/ })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
  });
});

// ── A fight takes over the pane ───────────────────────────────────────────────

describe("combat", () => {
  /** Walk the recorded reflex fight up to the troll. */
  async function reach(user: ReturnType<typeof userEvent.setup>) {
    stub(fakeService({ script: fight }));
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await pick(user, /Speak to the troll/);
    await pick(user, /Refuse, and put a hand/);
    // The scene's lead-in, then the one tap that starts the fight.
    await pick(user, "Face it");
    // A fresh fight's first tell waits on this before its window starts —
    // see the note beside `gated` in `Combat.tsx`. Not what these tests are
    // about, so `reach` clears it the same way `Combat.test.tsx`'s own
    // `show` helper does.
    await user.click(await screen.findByRole("button", { name: "Begin the fight" }));
  }

  it("shows the tell and the answers instead of the menu", async () => {
    const user = userEvent.setup();
    await reach(user);

    expect(await screen.findByText(/The troll drops its weight low/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /dodge/ })).toBeTruthy();
    // The world's options are gone: this is a fight now.
    expect(screen.queryByRole("button", { name: /Turn back to Fenmoor/ })).toBeNull();
  });

  it("shows the lead-in and one button, and no fight until it is tapped", async () => {
    const user = userEvent.setup();
    stub(fakeService({ script: fight }));
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await pick(user, /Speak to the troll/);
    await pick(user, /Refuse, and put a hand/);
    await pickUntil(user, "Face it");

    // The scene's narration is on the page, the foe is introduced, and the
    // fight (and so any clock) has not opened.
    expect(screen.getByRole("button", { name: "Face it" })).toBeTruthy();
    expect(screen.getByRole("list", { name: "Who you face" }).textContent).toMatch(
      /moss in its hair/,
    );
    expect(screen.queryByRole("button", { name: /dodge/ })).toBeNull();
    // The tab bar is away while the fight is pending, so nothing skips it.
    expect(document.querySelector(".shell")!.classList.contains("shell-fighting")).toBe(true);

    await user.click(screen.getByRole("button", { name: "Face it" }));
    // Focus follows the tap onto a button, not the page.
    expect(document.activeElement?.tagName).toBe("BUTTON");
    expect(await screen.findByText(/The troll drops its weight low/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Face it" })).toBeNull();
  });

  it("holds the window until the reader clicks past the fight's first tell", async () => {
    const user = userEvent.setup();
    stub(fakeService({ script: fight }));
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await pick(user, /Speak to the troll/);
    await pick(user, /Refuse, and put a hand/);
    // The scene's lead-in, then the one tap that starts the fight.
    await pick(user, "Face it");

    expect(await screen.findByText(/The troll drops its weight low/)).toBeTruthy();
    expect(screen.queryByRole("timer")).toBeNull();
    // Visible so a reader can find it by hand before the clock starts, but
    // inert until they do.
    expect(screen.getByRole("button", { name: /dodge/ })).toHaveProperty(
      "disabled",
      true,
    );

    await user.click(screen.getByRole("button", { name: "Begin the fight" }));
    expect(screen.getByRole("button", { name: /dodge/ })).toHaveProperty(
      "disabled",
      false,
    );
  });

  it("does not let the pack's use buttons act in a fight", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);
    await user.click(screen.getByRole("tab", { name: "Pack" }));
    const pack = screen.getByRole("region", { name: "Pack" });
    const button = within(pack).getByRole("button", { name: "Use Bread" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
  });

  it("turns the top bar into the fight bar, with both pools, and puts the tab bar away", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);
    const bar = document.querySelector(".topbar .fightbar");
    expect(bar).not.toBeNull();
    expect(bar!.querySelectorAll("[role=meter]").length).toBeGreaterThanOrEqual(3);
    expect(bar!.textContent).toMatch(/You/);
    expect(bar!.textContent).toMatch(/Gorm/);
    expect(document.querySelector(".shell")!.classList.contains("shell-fighting")).toBe(true);
    // The story's own lines stay out of the fight's column.
    expect(document.querySelector(".current-tick")!.textContent).toBe("");
  });

  it("draws the window, because this recording is on the clock", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);
    expect(document.querySelector(".timing")).toBeTruthy();
  });

  it("says why an exchange went the way it did", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);

    await user.click(screen.getByRole("button", { name: /dodge/ }));

    // Attribution, not arithmetic: "-8 hp" teaches nobody anything. Said in
    // the fight panel's result beat, where the player is already looking.
    const beat = await screen.findByRole("status");
    expect(within(beat).getByText("Clean counter")).toBeTruthy();
    expect(within(beat).getByText(/You read it, perfectly timed/)).toBeTruthy();
  });

  it("holds the outcome in the fight panel before the next tell", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);

    await user.click(screen.getByRole("button", { name: /dodge/ }));
    expect(await screen.findByRole("status")).toBeTruthy();
    expect(screen.getByText("Clean counter")).toBeTruthy();
    // No tell, no clock, no live answers while the beat holds.
    expect(screen.queryByText(/heaves its club high over its head/)).toBeNull();
    expect(document.querySelector(".timing[role=timer]")).toBeNull();
    expect(screen.getByRole("button", { name: /dodge/ }).hasAttribute("disabled")).toBe(true);

    await user.click(screen.getByRole("button", { name: /^Continue$/ }));
    expect(await screen.findByText(/heaves its club high over its head/)).toBeTruthy();
    expect(screen.getByRole("button", { name: /dodge/ }).hasAttribute("disabled")).toBe(false);
  });

  it("carries the fight's mode and matrix across exchanges", async () => {
    const user = userEvent.setup();
    await reach(user);
    await screen.findByText(/The troll drops its weight low/);

    await user.click(screen.getByRole("button", { name: /dodge/ }));
    await user.click(await screen.findByRole("button", { name: /^Continue$/ }));
    // The next tell arrives without another `combat.begin`.
    await screen.findByText(/heaves its club high over its head/);
    expect(document.querySelector(".timing")).toBeTruthy();
    expect(screen.getByRole("button", { name: "What beats what" })).toBeTruthy();
  });
});

// ── The socket ────────────────────────────────────────────────────────────────

describe("a connection that holds", () => {
  it("sends actions down the socket rather than by request", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    vi.stubGlobal("fetch", service.fetcher);
    vi.stubGlobal("WebSocket", LiveSocket);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    expect(await screen.findByText("connected")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    expect(await screen.findByText(/The journey stops:/)).toBeTruthy();

    expect(LiveSocket.last?.sent).toEqual([{ kind: "choose", option: 3 }]);
    expect(service.calls.some((call) => call.path.endsWith("/actions"))).toBe(false);
  });

  it("does not read the opening twice when the socket greets it", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", fakeService().fetcher);
    vi.stubGlobal("WebSocket", LiveSocket);
    render(<App />);
    await play(user);

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await screen.findByText("connected");
    // The greeting frame carries the opening prose the POST already rendered.
    expect(screen.getAllByText(/You are a peasant/)).toHaveLength(1);
  });
});

// ── When the socket dies ──────────────────────────────────────────────────────

describe("a connection that will not hold", () => {
  it("keeps playing over HTTP, and says that is what it is doing", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(await screen.findByText(/playing over HTTP/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    expect(await screen.findByText(/The journey stops:/)).toBeTruthy();
  });
});

// ── The save is the durability ────────────────────────────────────────────────

describe("the save", () => {
  it("is kept where a reload finds it", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    await waitFor(() =>
      expect(window.localStorage.getItem("mace.game.save:peasants-quest")).not.toBeNull(),
    );
    const kept = JSON.parse(window.localStorage.getItem("mace.game.save:peasants-quest")!) as {
      pack: string;
    };
    expect(kept.pack).toBe("peasants-quest");
  });

  it("is offered back on the next visit", async () => {
    window.localStorage.setItem(
      "mace.save",
      JSON.stringify({
        format: 1,
        pack: "peasants-quest",
        seed: "mace",
        packs: {},
        actions: [{ kind: "choose", prompt: "Take the north road" }],
      }),
    );
    stub(fakeService());
    render(<App />);

    expect(await screen.findByRole("button", { name: "Continue" })).toBeTruthy();
    expect(screen.getByText(/In progress · 1 move/)).toBeTruthy();
  });

  it("carries a playthrough on without re-reading the whole thing", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(
      "mace.save",
      JSON.stringify({
        format: 1,
        pack: "peasants-quest",
        seed: "mace",
        packs: {},
        actions: [],
      }),
    );
    stub(fakeService());
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Continue" }));
    expect(await screen.findByText(/You are a peasant/)).toBeTruthy();
  });
});

describe("memory across a resume", () => {
  it("is kept beside the save as the story goes on", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await screen.findByText(/The journey stops:/);

    await waitFor(() => {
      const stored = window.localStorage.getItem("mace.game.memory:peasants-quest");
      expect(stored).not.toBeNull();
      const memory = JSON.parse(stored!) as { lines: Array<{ text: string }> };
      expect(memory.lines.some((line) => /You are a peasant/.test(line.text))).toBe(true);
    });
  });

  it("comes back when a playthrough is carried on", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(
      "mace.save",
      JSON.stringify({ format: 1, pack: "peasants-quest", seed: "mace", packs: {}, actions: [] }),
    );
    window.localStorage.setItem(
      "mace.save:memory",
      JSON.stringify({
        actions: 0,
        lines: [{ tone: "prose", text: "Earlier, the miller warned you about the bridge." }],
      }),
    );
    stub(fakeService());
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await screen.findByText(/You are a peasant/);
    // A room the player has read before does not pause again.
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Memory" }));
    expect(screen.getByText(/the miller warned you/)).toBeTruthy();
  });

  it("is left out when it does not end where the save does", async () => {
    const user = userEvent.setup();
    window.localStorage.setItem(
      "mace.save",
      JSON.stringify({ format: 1, pack: "peasants-quest", seed: "mace", packs: {}, actions: [] }),
    );
    window.localStorage.setItem(
      "mace.save:memory",
      JSON.stringify({
        actions: 7,
        lines: [{ tone: "prose", text: "A line from some other point in time." }],
      }),
    );
    stub(fakeService());
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await screen.findByText(/You are a peasant/);
    await user.click(screen.getByRole("button", { name: "Memory" }));
    expect(screen.queryByText(/some other point in time/)).toBeNull();
  });
});

// The recording has to reach a fight for the combat view's tests to have
// anything to stand on. Guarded here so the fixture cannot quietly stop.
it("the recording reaches a fight", () => {
  const kinds = afterStep(2).events.map((event) => event.kind);
  expect(kinds).toContain("combat.tell");
});

// ── A playtest, handed over ───────────────────────────────────────────────────

describe("a playtest the wizard opened", () => {
  it("attaches to it rather than offering to start one", async () => {
    const service = fakeService();
    stub(service);
    render(<App playtest="handed" />);

    // Straight into the world: the seed, the weather and the kit were all
    // chosen on the author's form, and asking again here would ask twice.
    expect(await screen.findByText(/You are a peasant/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Begin" })).toBeNull();
    expect(
      service.calls.some((call) => call.path === "/api/sessions/handed"),
    ).toBe(true);
  });

  it("does not keep its save, because that save would be a lie", async () => {
    stub(fakeService());
    render(<App playtest="handed" />);
    await screen.findByText(/You are a peasant/);

    // The weather and the extra kit are set on the opening state rather than
    // smuggled into content, so they are not in the action log and would not
    // come back. A "carry on" pointing at a half-finished pack is worse than
    // no "carry on".
    await waitFor(() => expect(window.localStorage.length).toBe(0));
  });

  it("keeps the way back to the wizard in the fight bar mid-fight", async () => {
    const user = userEvent.setup();
    stub(fakeService({ script: fight }));
    const back = vi.fn();
    render(<App playtest="handed" onBack={back} />);
    await screen.findByText(/You are a peasant/);
    await pastPauses(user);
    await user.click(screen.getByRole("button", { name: /Take the north road/ }));
    await pick(user, /Speak to the troll/);
    await pick(user, /Refuse, and put a hand/);
    await pick(user, "Face it");
    await user.click(await screen.findByRole("button", { name: "Begin the fight" }));
    await screen.findByText(/The troll drops its weight low/);

    expect(document.querySelector(".shell")!.classList.contains("shell-fighting")).toBe(true);
    const leave = document.querySelector(".topbar-fight .playtest-back-fight")!;
    expect(leave.textContent).toMatch(/Back to the wizard/);
    await user.click(leave);
    expect(back).toHaveBeenCalled();
  });

  it("says so when the wizard that opened it is gone", async () => {
    stub(fakeService({ absent: true }));
    render(<App playtest="handed" />);

    expect(await screen.findByText(/not found/)).toBeTruthy();
  });
});

// ── The Workbench ─────────────────────────────────────────────────────────────

describe("the workbench", () => {
  // The explainer opens by itself the first time; the tests that are not about
  // it have seen it.
  beforeEach(() => {
    window.localStorage.setItem("mace:bench-help", "1");
  });

  it("is absent from a game without crafting", async () => {
    const user = userEvent.setup();
    stub(fakeService());
    render(<App />);
    await play(user);

    expect(screen.queryByRole("tab", { name: "Bench" })).toBeNull();
    await user.click(screen.getByRole("tab", { name: "Settings" }));
    expect(screen.queryByText("Crafting help")).toBeNull();
  });

  it("is a tab in a crafting game, asks which was meant, and sends what is done at it", async () => {
    const user = userEvent.setup();
    // The recording's own question and its answer, then a think.
    const service = fakeService({
      opening: craftOpening,
      script: [craftSteps[8], craftSteps[9], craftSteps[0]].filter((one) => one !== undefined),
    });
    stub(service);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You wash up on a beach/);

    await user.click(screen.getByRole("tab", { name: "Bench" }));
    await user.click(screen.getByRole("radio", { name: "On" }));
    await user.click(screen.getByRole("button", { name: /^Pebble/ }));
    await user.click(screen.getByRole("button", { name: /^Vine/ }));
    await user.click(screen.getByRole("button", { name: "Try it" }));
    await waitFor(() => expect(service.taken()).toBe(1));
    // Two recipes fit: the engine asks, in the verbs' words.
    await user.click(await screen.findByRole("button", { name: /^Combine/ }));
    await waitFor(() => expect(service.taken()).toBe(2));
    expect(screen.queryByRole("group", { name: "Which did you mean?" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: /^Think/ }));
    await waitFor(() => expect(service.taken()).toBe(3));

    const acted = service.calls.filter((call) => call.path.endsWith("/actions"));
    expect(acted[0]?.body).toEqual({
      kind: "craft",
      using: [],
      targets: ["spear-test:pebble", "spear-test:vine"],
    });
    expect(acted[1]?.body).toEqual({
      kind: "craft",
      using: [],
      targets: ["spear-test:pebble", "spear-test:vine"],
      choice: 1,
    });
    expect(acted[2]?.body).toEqual({ kind: "think" });
  });

  /** Open the crafting game and its Bench tab. */
  async function toBench(user: ReturnType<typeof userEvent.setup>, service: ReturnType<typeof fakeService>) {
    stub(service);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByRole("tab", { name: "Bench" });
    await user.click(screen.getByRole("tab", { name: "Bench" }));
  }
  const picked = () => document.querySelectorAll(".bench-thing-picked").length;

  it("clears the picks only when the frame that answers a Try made something", async () => {
    const user = userEvent.setup();
    // Recorded frames: a Try that failed, a Make that made something, then a
    // Try that made something.
    const service = fakeService({
      opening: afterCraftStep(5),
      script: [craftSteps[7], craftSteps[6], craftSteps[5]].filter((one) => one !== undefined),
    });
    await toBench(user, service);

    await user.click(screen.getByRole("button", { name: /^Stick/ }));
    await user.click(screen.getByRole("button", { name: "Try it" }));
    await waitFor(() => expect(service.taken()).toBe(1));
    expect(picked()).toBe(1);

    // A Make's frame has craft.made, but it answers no Try.
    await user.click(screen.getByRole("button", { name: /^Know-how/ }));
    await user.click(screen.getByRole("button", { name: "Make" }));
    await waitFor(() => expect(service.taken()).toBe(2));
    await user.click(screen.getByRole("button", { name: "‹ Back to the bench" }));
    expect(picked()).toBe(1);

    await user.click(screen.getByRole("button", { name: "Try it" }));
    await waitFor(() => expect(service.taken()).toBe(3));
    await waitFor(() => expect(picked()).toBe(0));
  });

  it("keeps the picks while another panel is open, and drops them with the game", async () => {
    const user = userEvent.setup();
    await toBench(user, fakeService({ opening: craftOpening, script: craftSteps }));
    await user.click(screen.getByRole("radio", { name: "On" }));
    await user.click(screen.getByRole("button", { name: /^Stick/ }));
    await user.click(screen.getByRole("radio", { name: "Use" }));
    await user.click(screen.getByRole("button", { name: /^Pebble/ }));

    await user.click(screen.getByRole("tab", { name: "Pack" }));
    await user.click(screen.getByRole("tab", { name: "Bench" }));
    expect(picked()).toBe(2);
    expect(document.querySelector(".bench-thing-on")?.textContent).toContain("Stick");
    expect(document.querySelector(".bench-thing-use")?.textContent).toContain("Pebble");
  });

  it("opens its explainer the first time the bench is opened, and not the next", async () => {
    const user = userEvent.setup();
    window.localStorage.removeItem("mace:bench-help");
    await toBench(user, fakeService({ opening: craftOpening, script: craftSteps }));
    const sheet = await screen.findByRole("dialog", { name: "How the workbench works" });
    await user.click(within(sheet).getByRole("button", { name: "Got it" }));
    expect(screen.queryByRole("dialog", { name: "How the workbench works" })).toBeNull();

    await user.click(screen.getByRole("tab", { name: "Pack" }));
    await user.click(screen.getByRole("tab", { name: "Bench" }));
    expect(screen.queryByRole("dialog", { name: "How the workbench works" })).toBeNull();
  });

  it("comes down for what the world asks of the player", async () => {
    const user = userEvent.setup();
    const asked = {
      ...afterCraftStep(0),
      events: [...afterCraftStep(0).events, { kind: "scene.entered", scene: "x:y" }],
    };
    const service = fakeService({ opening: craftOpening, script: [{ action: {}, frame: asked }] });
    stub(service);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You wash up on a beach/);

    await user.click(screen.getByRole("tab", { name: "Bench" }));
    const shell = document.querySelector(".shell");
    expect(shell?.classList.contains("sheet-open")).toBe(true);
    await user.click(screen.getByRole("button", { name: /^Think/ }));
    await waitFor(() => expect(service.taken()).toBe(1));
    await waitFor(() => expect(shell?.classList.contains("sheet-open")).toBe(false));
  });

  it("changes crafting help from Settings", async () => {
    const user = userEvent.setup();
    const service = fakeService({ opening: craftOpening, script: craftSteps });
    stub(service);
    render(<App />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You wash up on a beach/);

    await user.click(screen.getByRole("tab", { name: "Settings" }));
    await user.click(screen.getByRole("button", { name: /Strict/ }));
    await waitFor(() => expect(service.taken()).toBe(1));

    const acted = service.calls.filter((call) => call.path.endsWith("/actions"));
    expect(acted[0]?.body).toEqual({ kind: "settings.crafting-help", level: "strict" });
  });
});
