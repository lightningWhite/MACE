/**
 * The home page: a list of games with a status each, and a page per game.
 */

import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Service } from "../api";
import type { CreationOffer, GameSummary, SaveRecord } from "../protocol";
import type { SavedGame } from "../storage";
import { flavours, length, standing, tagline } from "./gameList";
import { Opening } from "./Opening";

afterEach(cleanup);

const GAMES: GameSummary[] = [
  {
    id: "peasants-quest",
    name: "A Peasant's Quest",
    version: "0.1.0",
    description: "Seven days to reach the castle. The road is not kind.",
    tags: ["fantasy", "short"],
  },
  {
    id: "the-lost-heir",
    name: "The Lost Heir",
    version: "0.1.0",
    description: "You wake on the bank with an arrow in your arm.",
    tags: ["fantasy", "long"],
  },
  { id: "dead-air", name: "Dead Air", version: "0.1.0", description: null },
];

const OFFER: CreationOffer = {
  asksAnything: false,
  points: 0,
  stats: [],
  backgrounds: [],
} as unknown as CreationOffer;

function service(): Service {
  return {
    where: "here",
    listGames: () => Promise.resolve({ games: GAMES }),
    creationFor: () => Promise.resolve(OFFER),
  } as unknown as Service;
}

function save(pack: string, moves = 3): SaveRecord {
  return {
    format: 1,
    pack,
    seed: "x",
    packs: {},
    actions: Array.from({ length: moves }, () => ({ kind: "choose", option: 0 })),
  };
}

function mount(saves: Record<string, SavedGame>, handlers = {}) {
  const props = {
    onBegin: vi.fn(),
    onResume: vi.fn(),
    onForget: vi.fn(),
    ...handlers,
  };
  render(
    <Opening service={service()} progress={null} saves={saves} failure={null} {...props} />,
  );
  return props;
}

describe("the games list", () => {
  it("lists every game with its tagline, length and a status badge", async () => {
    mount({
      "peasants-quest": {
        save: save("peasants-quest"),
        glance: { day: 3, place: "Fenmoor", finished: false },
      },
      "the-lost-heir": {
        save: save("the-lost-heir"),
        glance: { day: 9, place: "The Keep", finished: true },
      },
    });
    const peasant = await screen.findByRole("button", { name: /A Peasant's Quest/ });
    expect(within(peasant).getByText("In progress · Day 3, Fenmoor")).toBeTruthy();
    expect(within(peasant).getByText("Seven days to reach the castle.")).toBeTruthy();
    expect(within(peasant).getByText("Short game")).toBeTruthy();

    const heir = screen.getByRole("button", { name: /The Lost Heir/ });
    expect(within(heir).getByText("Finished")).toBeTruthy();
    expect(within(heir).getByText("Long game")).toBeTruthy();

    const dead = screen.getByRole("button", { name: /Dead Air/ });
    expect(within(dead).getByText("New")).toBeTruthy();
  });

  it("has no carry-on or start-again on the list itself", async () => {
    mount({ "peasants-quest": { save: save("peasants-quest"), glance: null } });
    await screen.findByRole("button", { name: /A Peasant's Quest/ });
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Begin" })).toBeNull();
  });
});

describe("a game's own page", () => {
  it("opens on a tap, with its description and Continue for a saved game", async () => {
    const props = mount({
      "peasants-quest": {
        save: save("peasants-quest"),
        glance: { day: 3, place: "Fenmoor", finished: false },
      },
    });
    fireEvent.click(await screen.findByRole("button", { name: /A Peasant's Quest/ }));
    expect(screen.getByText(/Seven days to reach the castle\. The road is not kind\./)).toBeTruthy();
    // The setup waits behind "New game" so a save is never one tap from lost.
    expect(screen.queryByRole("button", { name: "Begin" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(props.onResume).toHaveBeenCalledWith(expect.objectContaining({ pack: "peasants-quest" }));
  });

  it("starts a new game from behind a save", async () => {
    mount({ "peasants-quest": { save: save("peasants-quest"), glance: null } });
    fireEvent.click(await screen.findByRole("button", { name: /A Peasant's Quest/ }));
    fireEvent.click(screen.getByRole("button", { name: "New game" }));
    expect(await screen.findByRole("button", { name: "Begin" })).toBeTruthy();
  });

  it("shows the setup straight away for a game with no save", async () => {
    mount({});
    fireEvent.click(await screen.findByRole("button", { name: /Dead Air/ }));
    expect(await screen.findByRole("button", { name: "Begin" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
  });

  it("deletes only that game's save, after asking", async () => {
    const props = mount({
      "peasants-quest": { save: save("peasants-quest"), glance: null },
      "dead-air": { save: save("dead-air"), glance: null },
    });
    fireEvent.click(await screen.findByRole("button", { name: /A Peasant's Quest/ }));
    fireEvent.click(screen.getByRole("button", { name: "Delete save" }));
    expect(props.onForget).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete it" }));
    expect(props.onForget).toHaveBeenCalledWith("peasants-quest");
  });

  it("goes back to the list", async () => {
    mount({});
    fireEvent.click(await screen.findByRole("button", { name: /Dead Air/ }));
    fireEvent.click(screen.getByRole("button", { name: "‹ All games" }));
    expect(await screen.findByRole("button", { name: /The Lost Heir/ })).toBeTruthy();
  });

  it("offers no Continue for a finished game, only a fresh start", async () => {
    mount({
      "dead-air": { save: save("dead-air"), glance: { day: 5, place: "Relay", finished: true } },
    });
    fireEvent.click(await screen.findByRole("button", { name: /Dead Air/ }));
    expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
    expect(await screen.findByRole("button", { name: "Begin" })).toBeTruthy();
  });
});

describe("the list's wording", () => {
  it("says a save without a recorded place by its moves", () => {
    expect(standing({ save: save("x", 1), glance: null }).label).toBe("In progress · 1 move");
    expect(standing({ save: save("x", 0), glance: null }).label).toBe("In progress");
    expect(standing(undefined).label).toBe("New");
  });

  it("takes the first sentence as the tagline and reads length from tags", () => {
    const [first, , third] = GAMES as [GameSummary, GameSummary, GameSummary];
    expect(tagline(first)).toBe("Seven days to reach the castle.");
    expect(tagline(third)).toBe("");
    expect(length(first)).toBe("Short");
    expect(length(third)).toBeNull();
    expect(flavours(first)).toEqual(["fantasy"]);
  });
});
