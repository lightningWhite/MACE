/**
 * Zooming and panning: the arithmetic, and the buttons that use it.
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { MapView } from "./map/Map";
import { pinchView, zoomAboutCentre, zoomView } from "./panzoom";
import { opening } from "./test/wire";

afterEach(cleanup);

const BOX = { x: 0, y: 0, w: 400, h: 200 };

describe("zoomView", () => {
  it("keeps the point under the cursor where it was", () => {
    const view = zoomView(BOX, 0.5, { x: 100, y: 50 });
    expect(view).toEqual({ x: 50, y: 25, w: 200, h: 100 });
  });

  it("stops at the zoom limits", () => {
    expect(zoomView(BOX, 1e-6, { x: 0, y: 0 }).w).toBe(40);
    expect(zoomView(BOX, 1e6, { x: 0, y: 0 }).w).toBe(20000);
  });
});

describe("pinchView", () => {
  it("zooms in as the fingers spread, about where they started", () => {
    const view = pinchView(BOX, { x: 200, y: 100 }, 2, { x: 0, y: 0 }, 1);
    expect(view).toEqual({ x: 100, y: 50, w: 200, h: 100 });
  });

  it("zooms out as they close", () => {
    const view = pinchView(BOX, { x: 200, y: 100 }, 0.5, { x: 0, y: 0 }, 1);
    expect(view.w).toBe(800);
  });

  it("pans with the midpoint, in units at the new scale", () => {
    // Same size, hands moved 10px right: the content follows, so the view
    // slides left by 10 units at one pixel per unit.
    const view = pinchView(BOX, { x: 200, y: 100 }, 1, { x: 10, y: -4 }, 1);
    expect(view).toEqual({ x: -10, y: 4, w: 400, h: 200 });
    // Zoomed to twice the size on screen, 10px is only 5 units.
    const closer = pinchView(BOX, { x: 200, y: 100 }, 2, { x: 10, y: 0 }, 1);
    expect(closer.x).toBe(100 - 5);
  });

  it("clamps to the limits", () => {
    expect(pinchView(BOX, { x: 0, y: 0 }, 1e6, { x: 0, y: 0 }, 1).w).toBe(40);
  });
});

it("zooms about the centre", () => {
  expect(zoomAboutCentre(BOX, 0.5)).toEqual({ x: 100, y: 50, w: 200, h: 100 });
});

describe("the map's zoom buttons", () => {
  const viewBox = () => screen.getByRole("img").getAttribute("viewBox") as string;
  const draw = () =>
    render(<MapView atlas={opening.view.atlas} onTravel={() => undefined} busy={false} />);

  it("zoom in and out, and reset offers the way back", async () => {
    const user = userEvent.setup();
    draw();
    const before = viewBox();
    expect(screen.queryByRole("button", { name: "reset view" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Zoom in" }));
    const [, , w1] = viewBox().split(" ").map(Number);
    const [, , w0] = before.split(" ").map(Number);
    expect(w1).toBeCloseTo(w0! / 1.5);
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    await user.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(Number(viewBox().split(" ")[2])).toBeCloseTo(w0! * 1.5);
    await user.click(screen.getByRole("button", { name: "reset view" }));
    expect(viewBox()).toBe(before);
  });
});

describe("two fingers on the map", () => {
  function stubbed() {
    render(<MapView atlas={opening.view.atlas} onTravel={() => undefined} busy={false} />);
    const svg = screen.getByRole("img") as unknown as SVGSVGElement;
    // jsdom has no layout: one pixel per unit, origin at the corner.
    const ctm = { a: 1, e: 0, f: 0, inverse: () => ctm };
    Object.assign(svg, {
      getScreenCTM: () => ctm,
      createSVGPoint: () => {
        const point = { x: 0, y: 0, matrixTransform: () => ({ x: point.x, y: point.y }) };
        return point;
      },
    });
    const box = () => svg.getAttribute("viewBox")!.split(" ").map(Number) as number[];
    return { svg, box };
  }

  it("zooms in as they spread and lets go cleanly", () => {
    const { svg, box } = stubbed();
    const before = box()[2]!;
    fireEvent.pointerDown(svg, { pointerId: 1, clientX: 100, clientY: 100 });
    fireEvent.pointerDown(svg, { pointerId: 2, clientX: 120, clientY: 100 });
    fireEvent.pointerMove(svg, { pointerId: 2, clientX: 140, clientY: 100 });
    // 20px apart became 40: twice as close.
    expect(box()[2]).toBeCloseTo(before / 2);
    fireEvent.pointerUp(svg, { pointerId: 2 });
    fireEvent.pointerUp(svg, { pointerId: 1 });
    fireEvent.pointerMove(svg, { pointerId: 1, clientX: 0, clientY: 0 });
    expect(box()[2]).toBeCloseTo(before / 2);
  });

  it("carries on as a one-finger pan from the pinched view when one finger lifts", () => {
    const { svg, box } = stubbed();
    const before = box()[2]!;
    fireEvent.pointerDown(svg, { pointerId: 1, clientX: 100, clientY: 100 });
    fireEvent.pointerDown(svg, { pointerId: 2, clientX: 120, clientY: 100 });
    fireEvent.pointerMove(svg, { pointerId: 2, clientX: 140, clientY: 100 });
    const pinched = box();
    fireEvent.pointerUp(svg, { pointerId: 2 });
    // The remaining finger drags the pinched view, without a jump back.
    fireEvent.pointerMove(svg, { pointerId: 1, clientX: 110, clientY: 100 });
    const panned = box();
    expect(panned[2]).toBeCloseTo(before / 2);
    expect(panned[0]).toBeCloseTo(pinched[0]! - 10);
  });

  it("re-seeds the pinch when a third finger comes and goes", () => {
    const { svg, box } = stubbed();
    fireEvent.pointerDown(svg, { pointerId: 1, clientX: 100, clientY: 100 });
    fireEvent.pointerDown(svg, { pointerId: 2, clientX: 120, clientY: 100 });
    fireEvent.pointerMove(svg, { pointerId: 2, clientX: 140, clientY: 100 });
    const pinched = box()[2]!;
    fireEvent.pointerDown(svg, { pointerId: 3, clientX: 300, clientY: 300 });
    fireEvent.pointerUp(svg, { pointerId: 3 });
    // Back to two fingers, still 40 apart: no jump in zoom.
    fireEvent.pointerMove(svg, { pointerId: 2, clientX: 140, clientY: 100 });
    expect(box()[2]).toBeCloseTo(pinched);
  });

  it("treats a primary pointer as a fresh start, forgetting any stale one", () => {
    const { svg, box } = stubbed();
    const before = box()[2]!;
    fireEvent.pointerDown(svg, { pointerId: 9, clientX: 5, clientY: 5 });
    // 9 is never released (a lost capture); the next real touch is primary.
    fireEvent.pointerDown(svg, { pointerId: 1, clientX: 100, clientY: 100, isPrimary: true });
    fireEvent.pointerMove(svg, { pointerId: 1, clientX: 130, clientY: 100 });
    expect(box()[2]).toBe(before);
  });
});
