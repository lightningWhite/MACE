/**
 * Opening a game from a link, start to first frame.
 *
 * The in-tab engine is faked (jsdom cannot run Pyodide; `check:pyodide` does
 * that for real), standing in front of the recorded wire. What is under test
 * is everything the client does around it: what it fetches, what it hands the
 * engine, what it shows while it waits and when something goes wrong, and
 * where the save goes.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { remote } from "./api";
import { LinkProblem, Linking } from "./Linked";
import { LinkError, parseGame } from "./remote";
import { DeadSocket, GAMES, fakeService } from "./test/wire";

const addGame = vi.fn();
const addGameFiles = vi.fn();

vi.mock("./local/engine", () => ({
  local: () => ({ ...remote, where: "here", addGame, addGameFiles }),
}));

const link = parseGame("github:ada/mace-games/games/old-road.zip");
const ZIP = new Uint8Array([80, 75, 3, 4]);

function raw(response: Response | Error) {
  return vi.fn(() =>
    response instanceof Error ? Promise.reject(response) : Promise.resolve(response),
  );
}

beforeEach(() => {
  window.localStorage.clear();
  addGame.mockReset();
  addGame.mockResolvedValue({ ...GAMES[0], name: "The Old Road" });
  vi.stubGlobal("fetch", fakeService().fetcher);
  vi.stubGlobal("WebSocket", DeadSocket);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("a linked game that opens", () => {
  it("hands the engine the zip it fetched, and says whose game it is", async () => {
    const fetcher = raw(new Response(ZIP));
    render(<Linking link={link} base="https://raw.test" fetcher={fetcher} />);

    const banner = await screen.findByRole("note");
    expect(banner.textContent).toBe(
      "Playing The Old Road from github.com/ada/mace-games — not reviewed by MACE.",
    );
    const repo = screen.getByRole("link", { name: "github.com/ada/mace-games" });
    expect(repo.getAttribute("href")).toBe("https://github.com/ada/mace-games");
    expect(repo.getAttribute("rel")).toContain("noopener");

    expect(fetcher).toHaveBeenCalledWith(
      "https://raw.test/ada/mace-games/HEAD/games/old-road.zip",
      { cache: "no-store" },
    );
    expect(addGame).toHaveBeenCalledWith("/remote/ada/mace-games/games/old-road", ZIP);
    expect(await screen.findByRole("button", { name: /Farmhand/ })).toBeTruthy();
  });

  it("keeps its save apart from the bundled games' save", async () => {
    const user = userEvent.setup();
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);

    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);

    await waitFor(() =>
      expect(window.localStorage.getItem(`mace.save:${link.key}`)).not.toBeNull(),
    );
    expect(window.localStorage.getItem("mace.save")).toBeNull();
  });

  it("does not offer a bundled game's save as its own", async () => {
    window.localStorage.setItem(
      "mace.save",
      JSON.stringify({ format: 1, pack: "peasants-quest", seed: "x", packs: {}, actions: [] }),
    );
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);

    await screen.findByRole("button", { name: /Farmhand/ });
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
  });

  it("offers its own save back", async () => {
    window.localStorage.setItem(
      `mace.save:${link.key}`,
      JSON.stringify({ format: 1, pack: "peasants-quest", seed: "x", packs: {}, actions: [] }),
    );
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);

    expect(await screen.findByRole("button", { name: "Continue" })).toBeTruthy();
  });
});

describe("a published game opened by its short link", () => {
  const short = parseGame("github:ada/mace-games/old-road");
  const index = JSON.stringify({
    games: [{ id: "old-road", name: "The Old Road", files: ["pack.yml", "people/hero.yml"] }],
  });
  const published = () =>
    vi.fn(async (url: RequestInfo | URL) => {
      const path = String(url).replace("https://raw.test", "");
      const bodies: Record<string, string> = {
        "/ada/mace-games/HEAD/games.json": index,
        "/ada/mace-games/HEAD/old-road/pack.yml": "id: old-road\n",
        "/ada/mace-games/HEAD/old-road/people/hero.yml": "hero\n",
      };
      const found = bodies[path];
      return found === undefined ? new Response("no", { status: 404 }) : new Response(found);
    });

  beforeEach(() => {
    addGame.mockReset();
    addGameFiles.mockReset();
    addGameFiles.mockResolvedValue({ ...GAMES[0], name: "The Old Road" });
  });

  it("hands the engine the files games.json lists, and shows the banner", async () => {
    const fetcher = published();
    render(<Linking link={short} base="https://raw.test" fetcher={fetcher as unknown as typeof fetch} />);

    const banner = await screen.findByRole("note");
    expect(banner.textContent).toBe(
      "Playing The Old Road from github.com/ada/mace-games — not reviewed by MACE.",
    );
    expect(addGame).not.toHaveBeenCalled();
    expect(addGameFiles).toHaveBeenCalledTimes(1);
    const [dir, files] = addGameFiles.mock.calls[0] as [string, { path: string; bytes: Uint8Array }[]];
    expect(dir).toBe("/remote/ada/mace-games/old-road");
    expect(files.map((one) => one.path)).toEqual(["pack.yml", "people/hero.yml"]);
    expect(new TextDecoder().decode(files[0]?.bytes)).toBe("id: old-road\n");
    expect(await screen.findByRole("button", { name: /Farmhand/ })).toBeTruthy();
  });

  it("keeps its save in a slot of its own", async () => {
    const user = userEvent.setup();
    render(<Linking link={short} base="https://raw.test" fetcher={published() as unknown as typeof fetch} />);
    await user.click(await screen.findByRole("button", { name: /Farmhand/ }));
    await user.click(screen.getByRole("button", { name: "Begin" }));
    await screen.findByText(/You are a peasant/);
    await waitFor(() => expect(window.localStorage.getItem(`mace.save:${short.key}`)).not.toBeNull());
    expect(window.localStorage.getItem("mace.save")).toBeNull();
  });

  it("says so when there is no such game", async () => {
    const other = parseGame("github:ada/mace-games/nope");
    render(<Linking link={other} base="https://raw.test" fetcher={published() as unknown as typeof fetch} />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/no game “nope” in ada\/mace-games\. It has: old-road/);
    expect(addGameFiles).not.toHaveBeenCalled();
  });

  it("says so when games.json is not there", async () => {
    render(
      <Linking
        link={short}
        base="https://raw.test"
        fetcher={raw(new Response("no", { status: 404 })) as unknown as typeof fetch}
      />,
    );
    expect((await screen.findByRole("alert")).textContent).toMatch(/no games\.json in ada\/mace-games/);
  });

  it("shows what the engine objected to, one to a line", async () => {
    addGameFiles.mockRejectedValue(new Error("this game does not pass validation:\nlocation `x` has no exits"));
    render(<Linking link={short} base="https://raw.test" fetcher={published() as unknown as typeof fetch} />);
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("does not pass validation");
    expect(alert.textContent).toContain("has no exits");
  });
});

describe("a linked game that does not open", () => {
  it("says so when the file is not there", async () => {
    render(
      <Linking
        link={link}
        base="https://raw.test"
        fetcher={raw(new Response("404: Not Found", { status: 404 }))}
      />,
    );
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("no games/old-road.zip in ada/mace-games");
    expect(screen.queryByRole("button", { name: "Try again" })).toBeNull();
    expect(addGame).not.toHaveBeenCalled();
  });

  it("says so when the network is down, and offers another go", async () => {
    const user = userEvent.setup();
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue(new Response(ZIP));
    render(<Linking link={link} base="https://raw.test" fetcher={fetcher} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/not kept for offline/);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("note")).toBeTruthy();
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("lists what the engine objected to, one to a line", async () => {
    addGame.mockRejectedValue(
      new Error("this game does not pass validation:\nscenes/a: no such place\nscenes/b: no way out"),
    );
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("This game will not open");
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "scenes/a: no such place",
      "scenes/b: no way out",
    ]);
  });

  it("names the library it needs when it needs one the engine lacks", async () => {
    addGame.mockRejectedValue(
      new Error("this game needs the library `elven.core`, which this copy of MACE does not have (it has: mace.core)"),
    );
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);
    expect((await screen.findByRole("alert")).textContent).toContain("`elven.core`");
  });

  it("shows nothing that was inside a refused game as markup", async () => {
    addGame.mockRejectedValue(new Error('<img src=x onerror="alert(1)">'));
    render(<Linking link={link} base="https://raw.test" fetcher={raw(new Response(ZIP))} />);
    const alert = await screen.findByRole("alert");
    expect(alert.querySelector("img")).toBeNull();
    expect(alert.textContent).toContain("<img");
  });
});

describe("a link that is not one", () => {
  it("gets a plain screen and a way back", () => {
    let error: LinkError | undefined;
    try {
      parseGame("github:ada/g/pack.yml");
    } catch (caught) {
      error = caught as LinkError;
    }
    render(<LinkProblem error={error!} />);
    expect(screen.getByRole("alert").textContent).toContain("That is not a game link");
    expect(screen.getByRole("link", { name: /games that come with MACE/ })).toBeTruthy();
  });
});
