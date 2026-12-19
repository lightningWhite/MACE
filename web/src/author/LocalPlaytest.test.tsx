/**
 * Playing a playtest in the tab the wizard runs in.
 *
 * The wizard's worker is faked as a thin adapter over the recorded wizard
 * (`fakeStudio`), and the game side of it as the recorded game wire. What is
 * under test is the navigation: the playtest opens in this tab on the engine
 * the wizard shares, an action reaches it, and *Back to the wizard* returns to
 * the very screen the author left. The real worker is `check:pyodide`.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { remote, type Service } from "../api";
import * as tab from "../local/engine";
import { afterStep, opening } from "../test/wire";
import { fakeStudio } from "../test/authorWire";
import * as api from "./api";
import { Studio } from "./Studio";

const sent: unknown[] = [];

function tabWizard() {
  const studio = fakeStudio();
  const game: Service & { looked: number } = {
    ...remote,
    where: "here",
    looked: 0,
    // A method that needs its `this`, as the worker's engine (a class) does:
    // the client must call it on the service, not pull it off.
    async look() {
      this.looked += 1;
      return opening;
    },
    connect: (_session, handlers) => {
      handlers.onTransport("local");
      return {
        send: async (action) => {
          sent.push(action);
          handlers.onFrame(afterStep(0));
        },
        close: () => undefined,
      };
    },
  };
  vi.spyOn(tab, "localAuthoring").mockImplementation(() => ({
    game,
    request: async (method, path, body) => {
      const response = await studio.fetcher(`/api/author${path}`, {
        method,
        ...(body === undefined ? {} : { body }),
      });
      const parsed = (await response.json()) as Record<string, unknown>;
      return response.ok
        ? { status: response.status, body: parsed }
        : { status: response.status, detail: String(parsed.detail) };
    },
  }));
  return studio;
}

beforeEach(() => {
  sent.length = 0;
  api.resetTransport();
  // Nothing is serving /api/author: the wizard answers from the tab.
  vi.stubGlobal("fetch", async () => new Response("<html>404</html>", { status: 404 }));
  window.scrollTo = () => undefined;
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  api.resetTransport();
});

describe("a playtest in the tab", () => {
  it("opens here from a place, takes an action, and comes back to the same screen", async () => {
    const user = userEvent.setup();
    const studio = tabWizard();
    window.open = vi.fn();
    render(<Studio />);
    await screen.findByText("A Peasant's Quest");

    await user.click(await screen.findByRole("button", { name: /World map/ }));
    await user.click(await screen.findByRole("button", { name: "Open Fenmoor" }));
    await screen.findByLabelText(/What is this place called/);

    await user.click(screen.getByRole("button", { name: "Playtest from here" }));
    expect(
      within(await screen.findByLabelText(/Start where/)).getByRole("option", {
        name: "Fenmoor",
        selected: true,
      }),
    ).toBeTruthy();
    expect(screen.getByText(/It opens right here/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Play it" }));

    const asked = studio.calls.find((call) => call.path.endsWith("/playtest") && call.method === "POST");
    expect(asked?.body).toMatchObject({ startLocation: "fenmoor" });
    // The game, in this tab: no second window.
    expect(window.open).not.toHaveBeenCalled();
    await screen.findByText(/You are a peasant/);
    // The opening ends on an author's `pause`: the menu waits for a tap.
    await user.click(await screen.findByRole("button", { name: "Continue" }));

    await user.click((await screen.findAllByRole("button", { name: /\S/ })).find(
      (button) => button.closest(".action") !== null,
    )!);
    expect(sent).toHaveLength(1);

    await user.click(screen.getAllByRole("button", { name: /Back to the wizard/ })[0]!);

    // The author is where they were: the same object, with its form.
    const name = await screen.findByLabelText(/What is this place called/);
    expect((name as HTMLInputElement).value).toBe("Fenmoor");
    expect(screen.queryByText(/You are a peasant/)).toBeNull();
  });

  it("offers Playtest from here on a place, and not on other things", async () => {
    const user = userEvent.setup();
    tabWizard();
    render(<Studio />);
    await screen.findByText("A Peasant's Quest");
    expect(screen.queryByRole("button", { name: "Playtest from here" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: /World map/ }));
    await user.click(await screen.findByRole("button", { name: "Open Fenmoor" }));
    expect(await screen.findByRole("button", { name: "Playtest from here" })).toBeTruthy();
  });
});
