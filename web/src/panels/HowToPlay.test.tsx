/**
 * The how-to-play sheet: from the menu, from the fight, and fair mid-fight.
 */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Combat, type Fight } from "../combat/Combat";
import { fight as recordedFight } from "../test/wire";
import type { Action, CombatBegan, CombatTell, ResponsesOffered } from "../protocol";
import { isKind } from "../protocol";
import { HOW_TO_PLAY, HOW_TO_PLAY_CHAPTERS } from "../howToPlay";
import { Opening } from "./Opening";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

function recorded(): Fight {
  const events = recordedFight.flatMap((step) => step.frame.events);
  const began = events.find((e): e is CombatBegan => isKind(e, "combat.begin"));
  const tell = events.filter((e): e is CombatTell => isKind(e, "combat.tell")).at(-1);
  const responses = events
    .filter((e): e is ResponsesOffered => isKind(e, "combat.responses"))
    .at(-1);
  if (began === undefined || tell === undefined || responses === undefined) {
    throw new Error("the recorded fight is missing its events");
  }
  const vitals = Object.fromEntries(began.combatants.map((one) => [one.actor, one.vital]));
  return { began, tell, responses, vitals, openedAt: 0 };
}

function sheet() {
  return screen.queryByRole("dialog", { name: "How to play" });
}

describe("the how-to-play sheet", () => {
  it("covers each part of the fight in a few words", () => {
    const words = HOW_TO_PLAY.flatMap((one) => `${one.heading} ${one.text}`.split(/\s+/));
    expect(words.length).toBeLessThan(250);
    expect(HOW_TO_PLAY.map((one) => one.heading).join(" ")).toMatch(/tell.*clock.*wind.*tires/is);
  });

  it("opens from the main menu and closes with its button and with Escape", () => {
    render(
      <Opening
        service={null}
        progress={null}
        saves={{}}
        onBegin={vi.fn()}
        onResume={vi.fn()}
        onForget={vi.fn()}
        failure={null}
      />,
    );
    expect(sheet()).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "How to play" }));
    expect(sheet()).not.toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(sheet()).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "How to play" }));
    fireEvent.keyDown(window, { key: "Escape" });
    expect(sheet()).toBeNull();
  });

  it("covers the whole game in chapters, and the fight is one of them", () => {
    const headings = HOW_TO_PLAY_CHAPTERS.map((one) => one.heading).join(" | ");
    expect(headings).toMatch(/Getting started.*pages.*way.*Weather.*hurt.*pack.*Building.*Fighting/is);
    const fight = HOW_TO_PLAY_CHAPTERS.find((one) => one.id === "fight")!;
    for (const one of HOW_TO_PLAY) expect(fight.sections).toContain(one);
  });

  /** Which chapters are open, by heading. */
  const opened = () =>
    Array.from(document.querySelectorAll<HTMLDetailsElement>("details.howto-chapter"))
      .filter((one) => one.open)
      .map((one) => one.querySelector("summary")!.textContent);

  it("opens at Getting started from the main menu, every other chapter folded", () => {
    render(
      <Opening
        service={null}
        progress={null}
        saves={{}}
        onBegin={vi.fn()}
        onResume={vi.fn()}
        onForget={vi.fn()}
        failure={null}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "How to play" }));
    expect(opened()).toEqual(["Getting started"]);
  });

  it("opens at Fighting from a fight", () => {
    render(<Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} />);
    fireEvent.click(screen.getByRole("button", { name: "Help" }));
    expect(opened()).toEqual(["Fighting"]);
  });

  it("opens from a fight, and Escape closes it", () => {
    render(<Combat fight={recorded()} onAnswer={vi.fn()} busy={false} staminaOf={40} />);
    fireEvent.click(screen.getByRole("button", { name: "Help" }));
    expect(sheet()).not.toBeNull();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(sheet()).toBeNull();
  });

  it("costs nothing before the fight has begun", () => {
    const onAnswer = vi.fn<(action: Action) => void>();
    render(<Combat fight={recorded()} onAnswer={onAnswer} busy={false} staminaOf={40} />);
    fireEvent.click(screen.getByRole("button", { name: "Help" }));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onAnswer).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Begin the fight" })).toBeTruthy();
  });

  it("mid-window takes the blow like Pause, and the clock does not run behind it", () => {
    vi.useFakeTimers();
    const base = recorded();
    const onAnswer = vi.fn<(action: Action) => void>();
    render(<Combat fight={base} onAnswer={onAnswer} busy={false} staminaOf={40} />);
    fireEvent.click(screen.getByRole("button", { name: "Begin the fight" }));
    fireEvent.click(screen.getByRole("button", { name: "Help" }));

    expect(onAnswer).toHaveBeenCalledTimes(1);
    expect(onAnswer.mock.calls[0]![0]).toMatchObject({
      kind: "combat.input",
      response: "recover",
      elapsedMs: base.tell.windowMs,
    });
    expect(sheet()).not.toBeNull();
    expect(document.querySelector(".timing[role=timer]")).toBeNull();

    // Long past the window: nothing expires a second time behind the sheet.
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(onAnswer).toHaveBeenCalledTimes(1);

    // Closing the sheet lands on the hold, not on a running clock.
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(sheet()).toBeNull();
    expect(screen.getByRole("button", { name: "Resume" })).toBeTruthy();
    expect(document.querySelector(".timing[role=timer]")).toBeNull();
  });

  it("answers no keys while open", () => {
    const onAnswer = vi.fn<(action: Action) => void>();
    const base = recorded();
    const tactical: Fight = { ...base, began: { ...base.began, mode: "tactical" } };
    render(<Combat fight={tactical} onAnswer={onAnswer} busy={false} staminaOf={40} />);
    fireEvent.click(screen.getByRole("button", { name: "Help" }));
    fireEvent.keyDown(window, { key: "d" });
    expect(onAnswer).not.toHaveBeenCalled();
  });
});
