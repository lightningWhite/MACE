/**
 * "Playtest from here" on a beat of the story.
 *
 * What the wizard worked out for each beat arrives with it (`rehearsal`), so
 * the client holds no rules: an unlinked beat says plainly that nothing can be
 * set up, and a playable one lists what will already be done and opens the
 * playtest through the ordinary route with the beat's id.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { fakeStudio } from "../test/authorWire";
import { Studio } from "./Studio";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function intoStory(user: ReturnType<typeof userEvent.setup>, playable: boolean) {
  const studio = fakeStudio();
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    const response = await studio.fetcher(url, init);
    if (!url.endsWith("/story") || !playable) return response;
    const body = (await response.json()) as {
      screen: { beats: Array<{ rehearsal: unknown }> };
    };
    for (const beat of body.screen.beats) {
      beat.rehearsal = {
        playable: true,
        message: "2 things will already be done.",
        lines: ["raise the flag met-ferryman on the player"],
        startAt: null,
        unlinked: [],
      };
    }
    return new Response(JSON.stringify(body), { status: response.status });
  });
  window.open = vi.fn(() => null);
  render(<Studio />);
  await user.click(await screen.findByRole("button", { name: /^Story/ }));
  await screen.findByRole("heading", { name: "Story" });
  return studio;
}

describe("playtest from a beat", () => {
  it("says plainly that an unlinked beat has nothing to set up, and offers no Play", async () => {
    const user = userEvent.setup();
    await intoStory(user, false);
    await user.click(
      screen.getByRole("button", { name: "Playtest from Cross the river" }),
    );
    expect(
      screen.getByText(/isn't linked to anything the game can set up yet/),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Play it" })).toBeNull();
  });

  it("lists what will already be done and starts the playtest with the beat's id", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user, true);
    await user.click(
      screen.getByRole("button", { name: "Playtest from Talk to Gorm" }),
    );
    expect(screen.getByText("2 things will already be done.")).toBeTruthy();
    expect(
      screen.getByText("raise the flag met-ferryman on the player"),
    ).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Play it" }));
    const sent = studio.calls.find(
      (call) => call.path.endsWith("/playtest") && call.method === "POST",
    );
    expect(sent?.body).toMatchObject({ beat: "talk-to-gorm" });
    expect(window.open).toHaveBeenCalled();
  });
});
