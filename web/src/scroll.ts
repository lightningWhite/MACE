/**
 * Keeping new story in view.
 *
 * When a batch of story arrives, the player wants to read it from its first
 * line, so the pane is scrolled until the start of that batch sits at the top
 * of the pane, with the choices it led to underneath. Never the bottom: a long
 * passage scrolled to its end hides everything but its last line.
 */

import { type RefObject, useEffect, useLayoutEffect } from "react";

/** The breathing room left above the first new line, in pixels. */
export const GAP = 12;

/**
 * Scroll `box` so that the top of `at` is at the top of `box`.
 *
 * Measured from where the two actually are on screen rather than from
 * `offsetTop`, which is relative to whichever ancestor happens to be
 * positioned and so goes wrong the moment the layout changes around it.
 *
 * @param box - the scrolling pane.
 * @param at - the element whose top should lead.
 * @param gap - space to leave above it.
 */
export function scrollToStart(box: HTMLElement, at: HTMLElement, gap: number = GAP): void {
  const delta = at.getBoundingClientRect().top - box.getBoundingClientRect().top;
  box.scrollTop = Math.max(0, box.scrollTop + delta - gap);
}

/**
 * Put the start of the newest content at the top of the pane, every time
 * `batch` changes.
 *
 * It runs once the DOM is committed and again on the next frame: a fight panel
 * leaving, a menu replacing another, or fonts settling can all change the
 * height above the new lines after the first measurement.
 *
 * @param box - the scrolling pane.
 * @param at - the element holding the newest content.
 * @param batch - anything that changes identity when a new batch arrives.
 * @param also - extra values that should trigger it, such as a fight ending.
 */
export function useStartInView(
  box: RefObject<HTMLElement | null>,
  at: RefObject<HTMLElement | null>,
  batch: unknown,
  also: unknown[] = [],
): void {
  useLayoutEffect(() => {
    const pane = box.current;
    const start = at.current;
    if (pane !== null && start !== null) scrollToStart(pane, start);
  }, [batch, ...also]);

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const pane = box.current;
      const start = at.current;
      if (pane !== null && start !== null) scrollToStart(pane, start);
    });
    return () => cancelAnimationFrame(frame);
  }, [batch, ...also]);
}
