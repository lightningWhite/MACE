/**
 * The Browse page: what it lists, what it will not fetch, and how it says no.
 *
 * The author's repo is faked at the `fetch` seam, so what is under test is
 * the page and `remote.ts`'s reading of `games.json`, not the network.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "../App";
import { DeadSocket, GAMES, fakeService } from "../test/wire";
import { Browse } from "./Browse";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const BASE = "https://raw.test";

function answer(response: Response | Error) {
  return vi.fn((..._: Parameters<typeof fetch>) =>
    response instanceof Error ? Promise.reject(response) : Promise.resolve(response),
  );
}

function index(games: unknown, status = 200) {
  return new Response(JSON.stringify({ games }), { status });
}

async function lookup(fetcher: ReturnType<typeof answer>, typed: string) {
  const user = userEvent.setup();
  render(
    <Browse
      games={[]}
      onPick={vi.fn()}
      onBack={vi.fn()}
      base={BASE}
      fetcher={fetcher as unknown as typeof fetch}
    />,
  );
  await user.type(screen.getByLabelText("GitHub username"), typed);
  await user.click(screen.getByRole("button", { name: "Look" }));
}

describe("featured", () => {
  it("lists the shipped games and starts the one chosen", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn();
    render(<Browse games={GAMES} onPick={onPick} onBack={vi.fn()} />);
    const one = screen.getByRole("button", { name: /A Peasant's Quest/ });
    expect(one.textContent).toContain("Seven days to reach Hagan's Castle.");
    expect(one.textContent).toContain("v0.1.0");
    await user.click(one);
    expect(onPick).toHaveBeenCalledWith("peasants-quest");
  });

  it("is reached from the main menu and hands the game back to it", async () => {
    const user = userEvent.setup();
    const service = fakeService();
    vi.stubGlobal("fetch", service.fetcher);
    vi.stubGlobal("WebSocket", DeadSocket);
    window.localStorage.clear();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "Browse games" }));
    await user.click(screen.getByRole("button", { name: /A Peasant's Quest/ }));
    await screen.findByRole("button", { name: /Farmhand/ });
    expect(screen.getByRole("button", { name: "Begin" })).toBeTruthy();
  });
});

describe("games by an author", () => {
  it("lists what the repo publishes, as text, each linking to its play link", async () => {
    const fetcher = answer(
      index([
        {
          id: "old-road",
          name: "The <b>Old</b> Road",
          version: "1.2.0",
          description: "<img src=x onerror=alert(1)>",
          files: ["pack.yml"],
        },
        { id: "Bad Id!", name: "Skipped", files: [] },
      ]),
    );
    await lookup(fetcher, "ada");
    const link = await screen.findByRole("link", { name: /Old/ });
    expect(link.getAttribute("href")).toBe("?game=github:ada/mace-games/old-road");
    expect(link.textContent).toContain("The <b>Old</b> Road");
    expect(link.textContent).toContain("<img src=x onerror=alert(1)>");
    expect(link.textContent).toContain("v1.2.0");
    expect(link.querySelector("b, img")).toBeNull();
    expect(screen.queryByText(/Skipped/)).toBeNull();
    expect(String(fetcher.mock.calls[0]?.[0])).toBe(`${BASE}/ada/mace-games/HEAD/games.json`);
  });

  it("accepts owner/mace-games and a leading @", async () => {
    const fetcher = answer(index([{ id: "a", name: "Alpha", files: ["pack.yml"] }]));
    await lookup(fetcher, "@ada/mace-games");
    await screen.findByRole("link", { name: /Alpha/ });
    expect(String(fetcher.mock.calls[0]?.[0])).toContain("/ada/mace-games/");
  });

  it("says so when the list is empty", async () => {
    await lookup(answer(index([])), "ada");
    expect(await screen.findByText(/nothing is on it yet/)).toBeTruthy();
  });

  it.each(["-ada", "ada-", "a b", "ada/other-repo", "ada/mace-games/x", "../etc", "a".repeat(40)])(
    "refuses %j without fetching",
    async (typed) => {
      const fetcher = answer(index([]));
      await lookup(fetcher, typed);
      expect((await screen.findByRole("alert")).textContent).toMatch(/username|mace-games/);
      expect(fetcher).not.toHaveBeenCalled();
    },
  );

  it("is friendly about a repo or games.json that is not there", async () => {
    await lookup(answer(new Response("", { status: 404 })), "ghost");
    expect((await screen.findByRole("alert")).textContent).toContain(
      "no games.json in ghost/mace-games",
    );
  });

  it("is friendly about a games.json that is not MACE's", async () => {
    await lookup(answer(new Response("<html>", { status: 200 })), "ada");
    expect((await screen.findByRole("alert")).textContent).toContain("not something MACE wrote");
  });

  it("is friendly when GitHub cannot be reached", async () => {
    await lookup(answer(new TypeError("offline")), "ada");
    expect((await screen.findByRole("alert")).textContent).toContain("Could not reach GitHub");
  });

  it("reports a server error", async () => {
    await lookup(answer(new Response("", { status: 503, statusText: "Unavailable" })), "ada");
    await waitFor(() =>
      expect(screen.getByRole("alert").textContent).toContain("GitHub answered 503"),
    );
  });

  it("refuses a games.json bigger than the cap", async () => {
    const big = new Response("{}", { headers: { "content-length": String(2 * 1024 * 1024) } });
    await lookup(answer(big), "ada");
    expect((await screen.findByRole("alert")).textContent).toContain("larger than");
  });
});
