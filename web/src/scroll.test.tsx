/**
 * New story is scrolled to its first line, never its last.
 */

import { act, cleanup, render } from "@testing-library/react";
import { useRef, useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { GAP, scrollToStart, useStartInView } from "./scroll";

afterEach(cleanup);

/** jsdom has no layout, so a pane and its content are given positions. */
function place(el: HTMLElement, top: number): void {
  el.getBoundingClientRect = () => ({ top, bottom: top + 10 }) as DOMRect;
}

describe("scrollToStart", () => {
  it("puts the top of the new content at the top of the pane", () => {
    const box = document.createElement("div");
    const at = document.createElement("div");
    place(box, 100);
    place(at, 900);
    box.scrollTop = 50;
    scrollToStart(box, at);
    // 50 already scrolled, 800 further down, less the gap left above it.
    expect(box.scrollTop).toBe(50 + 800 - GAP);
  });

  it("scrolls back up when the new content is above the fold", () => {
    const box = document.createElement("div");
    const at = document.createElement("div");
    place(box, 100);
    place(at, 40);
    box.scrollTop = 500;
    scrollToStart(box, at);
    expect(box.scrollTop).toBe(500 - 60 - GAP);
  });

  it("never scrolls past the top", () => {
    const box = document.createElement("div");
    const at = document.createElement("div");
    place(box, 100);
    place(at, 100);
    scrollToStart(box, at);
    expect(box.scrollTop).toBe(0);
  });
});

function Pane({ onReady }: { onReady: (next: (n: number) => void, box: HTMLElement, at: HTMLElement) => void }) {
  const box = useRef<HTMLDivElement | null>(null);
  const at = useRef<HTMLDivElement | null>(null);
  const [batch, setBatch] = useState([0]);
  const [fighting, setFighting] = useState(true);
  useStartInView(box, at, batch, [fighting]);
  return (
    <div
      ref={(el) => {
        box.current = el;
        if (el !== null && at.current !== null) {
          onReady((n) => setBatch([n]), el, at.current);
          (el as HTMLElement & { endFight?: () => void }).endFight = () => setFighting(false);
        }
      }}
    >
      <div ref={at} />
    </div>
  );
}

describe("useStartInView", () => {
  it("scrolls to the start of each new batch, including after a fight", async () => {
    let send: (n: number) => void = () => undefined;
    let pane: HTMLElement | null = null;
    let start: HTMLElement | null = null;
    render(
      <Pane
        onReady={(next, box, at) => {
          send = next;
          pane = box;
          start = at;
        }}
      />,
    );
    expect(pane).not.toBeNull();
    place(pane!, 0);
    place(start!, 300);

    act(() => send(1));
    expect(pane!.scrollTop).toBe(300 - GAP);

    // A later batch lands further down: the pane follows its start, not its end.
    place(start!, 700);
    act(() => send(2));
    expect(pane!.scrollTop).toBe(300 - GAP + 700 - GAP);

    // The fight panel leaving moves the content; the end of the fight re-aims.
    place(start!, 100);
    act(() => (pane as HTMLElement & { endFight: () => void }).endFight());
    expect(pane!.scrollTop).toBe(300 - GAP + 700 - GAP + 100 - GAP);
  });

  it("measures again on the next frame, after the layout has settled", async () => {
    let send: (n: number) => void = () => undefined;
    let pane: HTMLElement | null = null;
    let start: HTMLElement | null = null;
    render(
      <Pane
        onReady={(next, box, at) => {
          send = next;
          pane = box;
          start = at;
        }}
      />,
    );
    place(pane!, 0);
    place(start!, 200);
    act(() => send(1));
    // Something above the new lines grows after the first measurement.
    place(start!, 260);
    await new Promise((resolve) => requestAnimationFrame(() => resolve(null)));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(pane!.scrollTop).toBeGreaterThanOrEqual(200 - GAP);
  });
});
