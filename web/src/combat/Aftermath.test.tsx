/**
 * The fight, looked back on.
 *
 * The recorded playthrough never finishes a fight, so these build the end of
 * one from the wire's own types: the opening and the tells are the recorded
 * troll's, and only the outcomes are written here.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CombatBegan, CombatEnded, CombatResolved, CombatTell } from "../protocol";
import { isKind } from "../protocol";
import { fight } from "../test/wire";
import { Aftermath, tally, type Exchange, type Fought } from "./Aftermath";

afterEach(cleanup);

const events = fight.flatMap((step) => step.frame.events);
const began = events.find((event): event is CombatBegan => isKind(event, "combat.begin"))!;
const aTell = events.find((event): event is CombatTell => isKind(event, "combat.tell"))!;
const self = began.combatants.find((one) => one.side === "player")!;
const foe = began.combatants.find((one) => one.side === "enemy")!;

function exchange(
  type: string,
  response: string,
  read: "correct" | "wrong",
  numbers: Partial<CombatResolved> = {},
): Exchange {
  return {
    tell: { ...aTell, type },
    resolved: {
      kind: "combat.resolve",
      combat: aTell.combat,
      exchange: 1,
      attacker: foe.actor,
      defender: self.actor,
      move: "x",
      response,
      read,
      result: read === "correct" ? "counter" : "clean",
      precision: read === "correct" ? 0.8 : 0.1,
      damageTaken: read === "correct" ? 0 : 10,
      damageDealt: read === "correct" ? 5 : 0,
      critical: false,
      momentum: 1,
      staggered: false,
      needed: 0,
      stamina: 30,
      feint: false,
      distance: 3.5,
      moveBy: 0,
      opening: false,
      ...numbers,
    },
  };
}

const ended: CombatEnded = {
  kind: "combat.end",
  combat: aTell.combat,
  outcome: "won",
  exchanges: 5,
  spoils: [{ item: "fantasy.core:coin", qty: 14 }],
  fates: [],
};

const exchanges = [
  exchange("overhead", "dodge", "correct"),
  exchange("overhead", "dodge", "correct"),
  exchange("sweep", "block", "wrong"),
  exchange("sweep", "block", "wrong"),
  exchange("", "dodge", "correct"),
];

const won: Fought = { began, ended, exchanges };

describe("the tally", () => {
  it("counts reads by the move the tell named, worst first", () => {
    const { moves } = tally(exchanges);
    expect(moves.map((one) => [one.type, one.right, one.total])).toEqual([
      ["sweep", 0, 2],
      ["overhead", 2, 2],
    ]);
    expect(moves[0]?.wrong).toEqual([{ response: "block", times: 2 }]);
  });

  it("counts a vague tell without naming the move behind it", () => {
    expect(tally(exchanges).unclear).toEqual({ right: 1, total: 1 });
  });
});

describe("the summary", () => {
  it("says how it ended and how many tells were read", () => {
    render(<Aftermath fought={won} onContinue={vi.fn()} />);
    expect(screen.getByRole("heading", { name: "Victory" })).toBeTruthy();
    expect(screen.getByText("tells read right").nextSibling?.textContent).toBe("3 of 5");
    expect(screen.getByText("damage taken").nextSibling?.textContent).toBe("20");
  });

  it("turns the move the player kept missing into the lesson", () => {
    render(<Aftermath fought={won} onContinue={vi.fn()} />);
    // The troll's matrix: a sweep is beaten by jump or dodge.
    expect(screen.getByText(/You chose block twice\./).textContent).toMatch(
      /jump or dodge beats a sweep/,
    );
    expect(screen.getByText("Read every time.")).toBeTruthy();
  });

  it("says how the final exchange went, since no result beat can follow it", () => {
    render(<Aftermath fought={won} onContinue={vi.fn()} />);
    expect(document.querySelector(".aftermath-last")?.textContent).toBe(
      "Last exchange: Clean counter, you dealt 5.",
    );
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Continue" }));
  });

  it("says who fell and who fled, so a routed foe is not taken for dead", () => {
    const mixed: Fought = {
      began,
      ended: {
        ...ended,
        fates: [
          { actor: "a", name: "Goblin", fate: "fell" },
          { actor: "b", name: "Goblin Skulker", fate: "fled" },
        ],
      },
      exchanges,
    };
    render(<Aftermath fought={mixed} onContinue={vi.fn()} />);
    const said = document.querySelector(".aftermath-fates")?.textContent;
    expect(said).toContain("Fell: Goblin.");
    expect(said).toContain("Fled: Goblin Skulker.");
  });

  it("lists what was won", () => {
    render(<Aftermath fought={won} onContinue={vi.fn()} />);
    expect(screen.getByText(/14 coin/)).toBeTruthy();
  });

  it("only times a fight that was on the clock", () => {
    render(
      <Aftermath fought={{ ...won, began: { ...began, mode: "tactical" } }} onContinue={vi.fn()} />,
    );
    expect(screen.queryByText("average timing")).toBeNull();
  });

  it("waits for the player to move on", async () => {
    const user = userEvent.setup();
    const onContinue = vi.fn();
    render(<Aftermath fought={won} onContinue={onContinue} />);
    await user.click(screen.getByRole("button", { name: "Continue" }));
    expect(onContinue).toHaveBeenCalledOnce();
  });
});

describe("when the player ran out of stamina", () => {
  const tired = exchange("sweep", "jump", "wrong", { staggered: true, needed: 5, stamina: 0 });
  const withTired: Fought = { began, ended, exchanges: [...exchanges, tired, tired] };

  it("counts the answers that failed for it, and says how to avoid it", () => {
    render(<Aftermath fought={withTired} onContinue={vi.fn()} />);
    const advice = screen.getByText(/2 answers failed because you were out of stamina/);
    expect(advice.textContent).toMatch(
      /Recover when the bar turns amber, eat before a fight, and rest before setting out\./,
    );
  });

  it("says nothing of it when nobody was tired", () => {
    render(<Aftermath fought={won} onContinue={vi.fn()} />);
    expect(screen.queryByText(/out of stamina/)).toBeNull();
  });

  it("does not blame the choice of answer for a staggered one", () => {
    const { moves } = tally(withTired.exchanges);
    const sweep = moves.find((one) => one.type === "sweep")!;
    expect(sweep.total).toBe(4);
    expect(sweep.wrong).toEqual([{ response: "block", times: 2 }]);
  });
});
