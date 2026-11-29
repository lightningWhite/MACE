/**
 * Drawing rivers and forests in the map editor.
 *
 * What is checked is the gesture and what it posts: pick a kind, tap points,
 * Done writes one `mapFeatures` object through the ordinary wizard; select and
 * rub out; rename. jsdom has no SVG geometry, so the screen-to-map transform
 * is stubbed as the identity.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { MapEditor } from "./MapEditor";
import type { Atlas } from "./protocol";

const ATLAS: Atlas = {
  places: [
    { id: "home", name: "Home", x: 0, y: 0, exits: [], region: null, submapOf: null },
  ],
  roads: [],
  regions: [],
  features: [
    {
      id: "the-wend",
      name: "The Wend",
      kind: "river",
      shape: "line",
      points: [
        { x: 0, y: 0 },
        { x: 50, y: 10 },
      ],
    },
  ],
};

interface Call {
  path: string;
  method: string;
  body: unknown;
}

function stub(): Call[] {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input);
    const body = init?.body === undefined ? null : JSON.parse(String(init.body));
    calls.push({ path, method: init?.method ?? "GET", body });
    const reply = (payload: unknown) =>
      new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    return path.endsWith("/map") ? reply(ATLAS) : reply({});
  });
  return calls;
}

beforeEach(() => {
  const proto = SVGSVGElement.prototype as unknown as Record<string, unknown>;
  proto.getScreenCTM = () => ({ a: 1, inverse: () => ({}) });
  proto.createSVGPoint = () => ({
    x: 0,
    y: 0,
    matrixTransform() {
      return { x: this.x, y: this.y };
    },
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function open() {
  render(<MapEditor onOpen={() => {}} onChanged={() => {}} busy={false} />);
}

/** Tap the map's background at a point: down and up in the same place. */
function tap(svg: Element, x: number, y: number) {
  fireEvent.pointerDown(svg, { clientX: x, clientY: y, pointerId: 1 });
  fireEvent.pointerUp(svg, { clientX: x, clientY: y, pointerId: 1 });
}

it("draws a river from tapped points and posts it in one call", async () => {
  const user = userEvent.setup();
  const calls = stub();
  open();
  await screen.findByText("Home");

  await user.click(screen.getByRole("button", { name: "Draw" }));
  const done = screen.getByRole("button", { name: "Done" }) as HTMLButtonElement;
  expect(done.disabled).toBe(true);

  const svg = screen.getByRole("img");
  tap(svg, 10, 20);
  expect(done.disabled).toBe(true);
  tap(svg, 30, 40);
  expect(done.disabled).toBe(false);

  await user.click(done);
  const made = calls.find((call) => call.path.includes("/objects/mapFeatures"));
  expect(made?.body).toEqual({
    name: "River",
    section: null,
    answers: {
      "mapFeature.kind": "river",
      "mapFeature.points": [
        { x: 10, y: 20 },
        { x: 30, y: 40 },
      ],
    },
  });
});

it("asks for three points before an area can be finished", async () => {
  const user = userEvent.setup();
  stub();
  open();
  await screen.findByText("Home");

  const kind = screen.getByLabelText("What kind of feature to draw");
  await user.clear(kind);
  await user.type(kind, "forest");
  await user.click(screen.getByRole("button", { name: "Draw" }));

  const svg = screen.getByRole("img");
  tap(svg, 0, 0);
  tap(svg, 10, 0);
  const done = screen.getByRole("button", { name: "Done" }) as HTMLButtonElement;
  expect(done.disabled).toBe(true);
  tap(svg, 10, 10);
  expect(done.disabled).toBe(false);
});

it("treats a drag as a pan, not a point, and Cancel drops the sketch", async () => {
  const user = userEvent.setup();
  const calls = stub();
  open();
  await screen.findByText("Home");

  await user.click(screen.getByRole("button", { name: "Draw" }));
  const svg = screen.getByRole("img");
  fireEvent.pointerDown(svg, { clientX: 0, clientY: 0, pointerId: 1 });
  fireEvent.pointerUp(svg, { clientX: 80, clientY: 80, pointerId: 1 });
  expect(screen.getByText(/0 of 2 at least/)).toBeTruthy();

  tap(svg, 5, 5);
  await user.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.getByRole("button", { name: "Draw" })).toBeTruthy();
  expect(calls.some((call) => call.method === "POST")).toBe(false);
});

it("selects a drawn feature, renames it and rubs it out", async () => {
  const user = userEvent.setup();
  const calls = stub();
  const { container } = render(
    <MapEditor onOpen={() => {}} onChanged={() => {}} busy={false} />,
  );
  await screen.findByText("Home");

  const drawn = container.querySelector(".author-feature");
  expect(drawn).toBeTruthy();
  await user.click(drawn as Element);

  const name = screen.getByLabelText("Rename The Wend");
  await user.clear(name);
  await user.type(name, "The Wendle");
  await user.click(screen.getByRole("button", { name: "Rename" }));
  const renamed = calls.find((call) => call.path.endsWith("/answers"));
  expect(renamed?.body).toEqual({
    collection: "mapFeatures",
    step: "mapFeature.name",
    value: "The Wendle",
    object: "the-wend",
  });

  await user.click(screen.getByRole("button", { name: "Rub out The Wend" }));
  const gone = calls.find((call) => call.method === "DELETE");
  expect(gone?.path).toContain("/objects/mapFeatures/the-wend");
});
