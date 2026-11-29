/**
 * Choosing which game to author, before there is a task list.
 *
 * `mace dev` opens with nothing picked, so this is the first screen an
 * author with a fresh process sees — a plain fetch stub is enough here
 * (rather than the recorded `authorWire` fixture), since none of this
 * exists in that recording yet.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import * as tab from "../local/engine";
import * as api from "./api";
import { GamePicker } from "./GamePicker";

const OPENED_FRAME = {
  pack: { id: "castle-quest", name: "Castle Quest", kind: "game", version: "0.1.0" },
  dirty: [],
  unreadable: [],
  desk: { name: "Castle Quest", percent: 0, problems: 0, errors: 0, tasks: [] },
  screen: null,
};

/** Thrown from a handler to make the stub answer with a refusal. */
class Refused {
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {}
}

function stub(handlers: Record<string, (body: unknown) => unknown>) {
  vi.stubGlobal(
    "fetch",
    async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const path = String(input).replace(/^https?:\/\/[^/]+/, "");
      const key = `${init?.method ?? "GET"} ${path}`;
      const handler = handlers[key];
      if (handler === undefined) {
        return new Response(JSON.stringify({ detail: `no route for ${key}` }), {
          status: 404,
        });
      }
      const body = init?.body === undefined ? undefined : JSON.parse(String(init.body));
      try {
        return new Response(JSON.stringify(handler(body)), { status: 200 });
      } catch (error) {
        if (error instanceof Refused) {
          return new Response(JSON.stringify({ detail: error.detail }), {
            status: error.status,
          });
        }
        throw error;
      }
    },
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("the game picker", () => {
  it("lists authorable games and opens one on click", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    stub({
      "GET /api/author/games": () => ({
        games: [{ id: "castle-quest", name: "Castle Quest", path: "/x" }],
        open: null,
      }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
      "POST /api/author/open": () => OPENED_FRAME,
    });

    render(<GamePicker onOpened={onOpened} />);
    await user.click(await screen.findByRole("button", { name: "Castle Quest" }));

    expect(onOpened).toHaveBeenCalledWith(OPENED_FRAME);
  });

  it("offers the shipped games the author has no copy of, and copies one", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    let copied: unknown = null;
    stub({
      "GET /api/author/games": () => ({
        games: [{ id: "castle-quest", name: "Castle Quest", path: "/x" }],
        open: null,
        examples: [{ id: "dead-air", name: "Dead Air", path: "/mace/packs/dead-air" }],
      }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
      "POST /api/author/examples": (body) => {
        copied = body;
        return OPENED_FRAME;
      },
    });

    render(<GamePicker onOpened={onOpened} />);
    expect(await screen.findByText("Start from a game MACE ships")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Copy Dead Air" }));

    expect(copied).toEqual({ pack: "dead-air", discard: false });
    expect(onOpened).toHaveBeenCalledWith(OPENED_FRAME);
  });

  it("shows no shipped-games section when there is nothing to offer", async () => {
    stub({
      "GET /api/author/games": () => ({
        games: [{ id: "castle-quest", name: "Castle Quest", path: "/x" }],
        open: null,
      }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
    });

    render(<GamePicker onOpened={vi.fn()} />);
    await screen.findByRole("button", { name: "Castle Quest" });
    expect(screen.queryByText("Start from a game MACE ships")).toBeNull();
  });

  it("creates a new game with the libraries picked", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    let posted: unknown = null;
    stub({
      "GET /api/author/games": () => ({ games: [], open: null }),
      "GET /api/author/libraries": () => ({
        libraries: [{ id: "fantasy.core", name: "Fantasy Core", path: "/y" }],
      }),
      "POST /api/author/games": (body) => {
        posted = body;
        return OPENED_FRAME;
      },
    });

    render(<GamePicker onOpened={onOpened} />);
    expect(await screen.findByText(/Nothing here yet/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "+ start a new game" }));
    await user.type(screen.getByLabelText("Its name"), "A New Quest");
    await user.click(screen.getByRole("checkbox", { name: "Fantasy Core" }));
    await user.click(screen.getByRole("button", { name: "Create" }));

    expect(posted).toEqual({
      name: "A New Quest",
      requires: { "fantasy.core": "^0.1" },
      discard: false,
    });
    expect(onOpened).toHaveBeenCalledWith(OPENED_FRAME);
  });

  it("shows the wizard's own refusal rather than swallowing it", async () => {
    const user = userEvent.setup();
    stub({
      "GET /api/author/games": () => ({
        games: [{ id: "castle-quest", name: "Castle Quest", path: "/x" }],
        open: null,
      }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
      "POST /api/author/open": () => {
        throw new Refused(400, "this pack has unsaved changes");
      },
    });

    render(<GamePicker onOpened={vi.fn()} />);
    await user.click(await screen.findByRole("button", { name: "Castle Quest" }));

    expect(await screen.findByText("this pack has unsaved changes")).toBeTruthy();
  });

  it("offers to discard unsaved changes and switch anyway, then does", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    let posted: unknown = null;
    stub({
      "GET /api/author/games": () => ({
        games: [{ id: "castle-quest", name: "Castle Quest", path: "/x" }],
        open: null,
      }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
      "POST /api/author/open": (body) => {
        posted = body;
        if (body !== null && typeof body === "object" && "discard" in body && body.discard) {
          return OPENED_FRAME;
        }
        throw new Refused(400, "this pack has unsaved changes — save them first");
      },
    });

    render(<GamePicker onOpened={onOpened} />);
    await user.click(await screen.findByRole("button", { name: "Castle Quest" }));
    await user.click(
      await screen.findByRole("button", { name: "Discard those changes and switch anyway" }),
    );

    expect(posted).toEqual({ pack: "castle-quest", discard: true });
    expect(onOpened).toHaveBeenCalledWith(OPENED_FRAME);
  });

  it("offers a way back only once there is somewhere to go back to", async () => {
    stub({
      "GET /api/author/games": () => ({ games: [], open: null }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
    });

    render(<GamePicker onOpened={vi.fn()} />);
    expect(screen.queryByRole("button", { name: "Never mind" })).toBeNull();

    cleanup();
    render(<GamePicker onOpened={vi.fn()} onCancel={vi.fn()} />);
    expect(await screen.findByRole("button", { name: "Never mind" })).toBeTruthy();
  });
});

describe("bringing a game in from outside", () => {
  const zip = () => new File([new Uint8Array([80, 75, 3, 4])], "castle.zip");
  const bytes = "UEsDBA=="; // those four bytes, base64
  const games = {
    "GET /api/author/games": () => ({ games: [], open: null }),
    "GET /api/author/libraries": () => ({ libraries: [] }),
  };

  async function choose(user: ReturnType<typeof userEvent.setup>, label: string) {
    await user.upload(await screen.findByLabelText(label), zip());
  }

  it("opens a shared game once it is in", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    let sent: unknown;
    stub({
      ...games,
      "POST /api/author/import": (body) => {
        sent = body;
        return { done: true, id: "castle-quest" };
      },
      "POST /api/author/open": () => OPENED_FRAME,
    });

    render(<GamePicker onOpened={onOpened} />);
    await choose(user, "A shared game, as a zip");

    expect(sent).toEqual({ data: bytes, replace: false, keepBoth: false });
    await vi.waitFor(() => expect(onOpened).toHaveBeenCalledWith(OPENED_FRAME));
  });

  it("asks before replacing a project, and keeps both on request", async () => {
    const user = userEvent.setup();
    const onOpened = vi.fn();
    const sent: unknown[] = [];
    stub({
      ...games,
      "POST /api/author/restore": (body) => {
        sent.push(body);
        const asked = body as { keepBoth: boolean };
        return asked.keepBoth
          ? { done: true, id: "castle-quest-2" }
          : { done: false, conflict: "castle-quest", name: "Castle Quest" };
      },
      "POST /api/author/open": () => OPENED_FRAME,
    });

    render(<GamePicker onOpened={onOpened} />);
    await choose(user, "A backup, as a zip");
    expect(await screen.findByText(/is already here/)).toBeTruthy();
    expect(onOpened).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Keep both" }));
    await vi.waitFor(() => expect(onOpened).toHaveBeenCalled());
    expect(sent).toEqual([
      { data: bytes, replace: false, keepBoth: false },
      { data: bytes, replace: false, keepBoth: true },
    ]);
  });

  it("changes nothing when the author says never mind", async () => {
    const user = userEvent.setup();
    const sent: unknown[] = [];
    stub({
      ...games,
      "POST /api/author/restore": (body) => {
        sent.push(body);
        return { done: false, conflict: "castle-quest", name: "Castle Quest" };
      },
    });

    render(<GamePicker onOpened={vi.fn()} />);
    await choose(user, "A backup, as a zip");
    await user.click(await screen.findByRole("button", { name: "Never mind" }));

    expect(screen.queryByText(/is already here/)).toBeNull();
    expect(sent).toHaveLength(1);
  });

  it("says what went wrong with a zip that is not a project", async () => {
    const user = userEvent.setup();
    stub({
      ...games,
      "POST /api/author/restore": () => {
        throw new Refused(400, "not a MACE pack");
      },
    });

    render(<GamePicker onOpened={vi.fn()} />);
    await choose(user, "A backup, as a zip");
    expect(await screen.findByText("not a MACE pack")).toBeTruthy();
  });
});

describe("saying where the work is", () => {
  it("tells a tab author their work lives in this browser, and nobody else", async () => {
    stub({
      "GET /api/author/games": () => ({ games: [], open: null }),
      "GET /api/author/libraries": () => ({ libraries: [] }),
    });
    render(<GamePicker onOpened={vi.fn()} />);
    await screen.findByText(/Nothing here yet/);
    expect(screen.queryByText(/kept in this browser/)).toBeNull();

    cleanup();
    api.resetTransport();
    vi.stubGlobal("fetch", () => Promise.reject(new Error("offline")));
    vi.spyOn(tab, "localAuthoring").mockImplementation(() => ({
      request: async (_method, path) => ({
        status: 200,
        body: path === "/games" ? { games: [], open: null } : { libraries: [] },
      }),
    }));
    render(<GamePicker onOpened={vi.fn()} />);
    expect(
      await screen.findByText("Your work is kept in this browser. Back it up to keep it safe."),
    ).toBeTruthy();
    api.resetTransport();
  });
});
