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
  for (const button of screen.getAllByRole("button")) {
    expect(button).toHaveProperty("disabled", true);
  }
  expect(screen.getByText(/wait for the fight to end/)).toBeTruthy();
});
