/**
 * The settings panel.
 *
 * Speed is a playback-speed dial, not a duration, and combat mode only
 * takes effect on the next fight — both are refused by the engine mid-fight,
 * and `locked` is this panel's own reflection of that (see the note at the
 * top of `Settings.tsx`).
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import { Settings } from "./Settings";

afterEach(cleanup);

it("commits a speed typed into the field, unlike the raw input event", () => {
  const onChangeSpeed = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={onChangeSpeed}
      onChangeCombatMode={vi.fn()}
    />,
  );

  const field = screen.getByLabelText("Speed");
  fireEvent.change(field, { target: { value: "2" } });
  expect(onChangeSpeed).not.toHaveBeenCalled();
  fireEvent.blur(field);
  expect(onChangeSpeed).toHaveBeenCalledWith(2);
});

it("commits a speed via the Set button, not just blur", async () => {
  const user = userEvent.setup();
  const onChangeSpeed = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={onChangeSpeed}
      onChangeCombatMode={vi.fn()}
    />,
  );

  const field = screen.getByLabelText("Speed");
  const set = screen.getByRole("button", { name: "Set" });
  expect(set).toHaveProperty("disabled", true);

  fireEvent.change(field, { target: { value: "2" } });
  expect(set).toHaveProperty("disabled", false);
  await user.click(set);
  expect(onChangeSpeed).toHaveBeenCalledWith(2);
});

it("does not resend the same speed", () => {
  const onChangeSpeed = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={onChangeSpeed}
      onChangeCombatMode={vi.fn()}
    />,
  );

  fireEvent.blur(screen.getByLabelText("Speed"));
  expect(onChangeSpeed).not.toHaveBeenCalled();
});

it("asks to change combat mode by clicking a choice", async () => {
  const user = userEvent.setup();
  const onChangeCombatMode = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={onChangeCombatMode}
    />,
  );

  await user.click(screen.getByRole("button", { name: "Untimed" }));
  expect(onChangeCombatMode).toHaveBeenCalledWith("tactical");
});

it("disables every control while locked, and says why", () => {
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={true}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={vi.fn()}
    />,
  );

  expect(screen.getByLabelText("Speed")).toHaveProperty("disabled", true);
  // Text size is the player's own, and never waits for a fight.
  const sizes = ["Smaller", "Normal", "Larger", "Largest"];
  for (const button of screen.getAllByRole("button")) {
    if (sizes.includes(button.textContent ?? "")) continue;
    expect(button).toHaveProperty("disabled", true);
  }
  expect(screen.getByText(/wait for the fight to end/)).toBeTruthy();
});

it("offers crafting help only for a game that has crafting", () => {
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={vi.fn()}
    />,
  );
  expect(screen.queryByText("Crafting help")).toBeNull();
  expect(screen.queryByRole("button", { name: /Strict/ })).toBeNull();
});

it("sends the crafting help level the player picks, and marks the standing one", async () => {
  const user = userEvent.setup();
  const onChangeCraftingHelp = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={vi.fn()}
      craftingHelp="guided"
      onChangeCraftingHelp={onChangeCraftingHelp}
    />,
  );

  expect(screen.getByRole("button", { name: /Guided/ }).getAttribute("aria-pressed")).toBe("true");
  await user.click(screen.getByRole("button", { name: /Open/ }));
  expect(onChangeCraftingHelp).toHaveBeenLastCalledWith("open");
  await user.click(screen.getByRole("button", { name: /Strict/ }));
  expect(onChangeCraftingHelp).toHaveBeenLastCalledWith("strict");
});

it("hands crafting help back to the game with null", async () => {
  const user = userEvent.setup();
  const onChangeCraftingHelp = vi.fn();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={false}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={vi.fn()}
      craftingHelp="open"
      onChangeCraftingHelp={onChangeCraftingHelp}
    />,
  );

  // Two "as the game sets it" buttons: combat mode's, then crafting help's.
  const buttons = screen.getAllByRole("button", { name: /As the game sets it/ });
  await user.click(buttons[1] as HTMLElement);
  expect(onChangeCraftingHelp).toHaveBeenCalledWith(null);
});

it("sets the text size on the page and keeps it on the device", async () => {
  const user = userEvent.setup();
  window.localStorage.clear();
  render(
    <Settings
      speed={1}
      combatMode={null}
      locked={true}
      onChangeSpeed={vi.fn()}
      onChangeCombatMode={vi.fn()}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Largest" }));
  expect(document.documentElement.style.fontSize).toBe("125%");
  expect(window.localStorage.getItem("mace.textSize")).toBe("largest");
  expect(screen.getByRole("button", { name: "Largest" }).getAttribute("aria-pressed")).toBe("true");
  await user.click(screen.getByRole("button", { name: "Normal" }));
  expect(document.documentElement.style.fontSize).toBe("100%");
});
