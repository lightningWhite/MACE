/**
 * What the author sees while the engine in the tab wakes.
 *
 * The worker is faked with a request that stays pending until the test lets it
 * answer, and the test plays the boot lines the real worker posts. The real
 * boot is `check:pyodide`.
 */

import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as tab from "../local/engine";
import { desk } from "../test/authorWire";
import * as api from "./api";
import { Studio } from "./Studio";

let progress: (line: string | null) => void = () => undefined;
let answer: (reply: { status: number; body: unknown }) => void = () => undefined;

beforeEach(() => {
  api.resetTransport();
  vi.stubGlobal("fetch", async () => new Response("<html>404</html>", { status: 404 }));
  vi.spyOn(tab, "localAuthoring").mockImplementation((onProgress) => {
    progress = onProgress;
    return {
      request: () =>
        new Promise((resolve) => {
          answer = resolve as typeof answer;
        }),
    };
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  api.resetTransport();
});

describe("the first open on the static build", () => {
  it("says it is waking, follows the boot, and gets out of the way", async () => {
    render(<Studio />);

    expect(await screen.findByText("Waking the engine…")).toBeTruthy();
    expect(screen.getByRole("status").textContent).toMatch(/first visit takes a few seconds/);
    expect(screen.queryByText("Opening the pack…")).toBeNull();

    act(() => progress("starting Python…"));
    expect(screen.getByRole("status").textContent).toMatch(/starting Python\)/);

    // The game runtime is up; the wizard's YAML writer is what is left.
    act(() => progress(null));
    expect(screen.getByRole("status").textContent).toMatch(/^Opening your games…/);
    act(() => progress("loading the wizard…"));
    expect(screen.getByRole("status").textContent).toMatch(/loading the editor/);

    await act(async () => answer({ status: 200, body: desk }));
    expect(await screen.findByText("A Peasant's Quest")).toBeTruthy();
    expect(screen.queryByRole("status", { name: "" })?.textContent ?? "").not.toMatch(
      /Opening your games/,
    );
  });

  it("does not mistake a later storage complaint for a boot", async () => {
    render(<Studio />);
    await screen.findByText("Waking the engine…");
    await act(async () => answer({ status: 200, body: desk }));
    await screen.findByText("A Peasant's Quest");

    act(() => progress("could not save to this browser: quota"));
    expect(screen.queryByText("Waking the engine…")).toBeNull();
  });
});
