/**
 * The map editor's fingers: dragging a place, panning, pinching.
 *
 * jsdom has no SVG geometry, so the screen-to-map transform is stubbed as the
 * identity, as in `MapFeatures.test.tsx`.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { MapEditor } from "./MapEditor";
import type { Atlas } from "./protocol";

const ATLAS: Atlas = {
  places: [{ id: "home", name: "Home", x: 0, y: 0, exits: [], region: null, submapOf: null }],
  roads: [],
  regions: [],
  features: [],
};

let posts = 0;

beforeEach(() => {
  posts = 0;
  vi.stubGlobal("fetch", async (input: RequestInfo | URL, init?: RequestInit) => {
    if ((init?.method ?? "GET") === "POST") posts += 1;
    return new Response(JSON.stringify(String(input).endsWith("/map") ? ATLAS : {}), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  });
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

async function open() {
  const view = render(<MapEditor onOpen={() => {}} onChanged={() => {}} busy={false} />);
  await screen.findByText("Home");
  const svg = screen.getByRole("img");
  const circle = view.container.querySelector(".author-place circle") as Element;
  const box = () => svg.getAttribute("viewBox")!.split(" ").map(Number) as number[];
  return { svg, circle, box };
}

it("forgets a finger that dropped a place, so the next one pans instead of pinching", async () => {
  const { svg, circle, box } = await open();
  const [x0, , w0] = box();
  fireEvent.pointerDown(circle, { pointerId: 1, clientX: 0, clientY: 0 });
  fireEvent.pointerMove(svg, { pointerId: 1, clientX: 20, clientY: 0 });
  fireEvent.pointerUp(svg, { pointerId: 1, clientX: 20, clientY: 0 });
  // A different, later touch on the empty map.
  fireEvent.pointerDown(svg, { pointerId: 2, clientX: 50, clientY: 50 });
  fireEvent.pointerMove(svg, { pointerId: 2, clientX: 80, clientY: 50 });
  const [x1, , w1] = box();
  expect(w1).toBe(w0);
  expect(x1).toBeCloseTo(x0! - 30);
});

it("lets a second finger cancel a place drag instead of dragging it between them", async () => {
  const { svg, circle, box } = await open();
  const [, , w0] = box();
  fireEvent.pointerDown(circle, { pointerId: 1, clientX: 0, clientY: 0 });
  fireEvent.pointerMove(svg, { pointerId: 1, clientX: 20, clientY: 0 });
  expect(circle.getAttribute("cx")).toBe("20");

  fireEvent.pointerDown(svg, { pointerId: 2, clientX: 100, clientY: 100 });
  expect(circle.getAttribute("cx")).toBe("0");
  fireEvent.pointerMove(svg, { pointerId: 1, clientX: 40, clientY: 0 });
  expect(circle.getAttribute("cx")).toBe("0");
  // The two fingers are a pinch now: moving them apart changes the zoom.
  fireEvent.pointerMove(svg, { pointerId: 2, clientX: 200, clientY: 100 });
  expect(box()[2]).not.toBe(w0);
  fireEvent.pointerUp(svg, { pointerId: 2 });
  fireEvent.pointerUp(svg, { pointerId: 1 });
  expect(posts).toBe(0);
});
