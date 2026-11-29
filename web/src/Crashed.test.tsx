/**
 * A render that throws shows a way forward, not a blank page.
 */

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Crashed } from "./Crashed";

function Boom(): never {
  throw new Error("features is undefined");
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Crashed", () => {
  it("shows its children while nothing is wrong", () => {
    render(
      <Crashed>
        <p>the game</p>
      </Crashed>,
    );
    expect(screen.getByText("the game")).toBeTruthy();
  });

  it("catches a throw and offers a reload", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(
      <Crashed>
        <Boom />
      </Crashed>,
    );
    expect(screen.getByRole("alert").textContent).toContain("Something broke");
    expect(screen.getByRole("button", { name: "Reload" })).toBeTruthy();
    expect(screen.getByText("features is undefined")).toBeTruthy();
  });
});
