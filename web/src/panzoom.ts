/**
 * Pan and zoom for an SVG laid out in its own fixed coordinate space.
 *
 * The map editor, the scene graph, and the play map all fit their content to
 * a `viewBox` computed from the data, then never touch it again — which is
 * fine for a handful of places, and useless once a pack (or a playthrough's
 * discovered world) has enough of them that reading a label means leaning
 * into the screen. This layers wheel-to-zoom and drag-the-background-to-pan
 * on top of that fitted box without any caller changing how it computes one.
 *
 * Reading the pointer's position back out of the SVG goes through
 * `getScreenCTM()` rather than dividing by the element's bounding rect: the
 * default `preserveAspectRatio` letterboxes instead of stretching, so a
 * `viewBox` whose aspect ratio does not match the rendered box's leaves bars
 * that a naive ratio calculation would count as if they were content — every
 * click and drag would land off by however wide the bars are.
 */

import { useEffect, useRef, useState } from "react";

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** How far the content may be zoomed in or out, in SVG user units. */
const MIN_SPAN = 40;
const MAX_SPAN = 20000;

/** What one press of a zoom button scales the view by. */
export const ZOOM_STEP = 1.5;

/** Convert a client-space point into the SVG's own coordinate space. */
export function svgPoint(
  svg: SVGSVGElement,
  clientX: number,
  clientY: number,
): { x: number; y: number } | null {
  const ctm = svg.getScreenCTM();
  if (ctm === null) return null;
  const point = svg.createSVGPoint();
  point.x = clientX;
  point.y = clientY;
  const local = point.matrixTransform(ctm.inverse());
  return { x: local.x, y: local.y };
}

/**
 * Scale a view by `factor` (above 1 shows more, so zooms out) about `local`,
 * a point in SVG units that stays where it is on screen, within the limits.
 */
export function zoomView(from: Box, factor: number, local: { x: number; y: number }): Box {
  const w = Math.min(Math.max(from.w * factor, MIN_SPAN), MAX_SPAN);
  const applied = w / from.w;
  return {
    w,
    h: from.h * applied,
    x: local.x - (local.x - from.x) * applied,
    y: local.y - (local.y - from.y) * applied,
  };
}

/** The view that zooming by `factor` about its own centre gives. */
export function zoomAboutCentre(from: Box, factor: number): Box {
  return zoomView(from, factor, { x: from.x + from.w / 2, y: from.y + from.h / 2 });
}

/**
 * Where a two-finger gesture has taken the view.
 *
 * @param start - the view when the second finger went down.
 * @param anchor - the point in SVG units under the fingers' midpoint then.
 * @param spread - distance between the fingers now over distance then; above
 *   1 the fingers have moved apart, which zooms in.
 * @param moved - how far the midpoint has travelled on screen, in pixels.
 * @param scale - screen pixels per SVG unit when the gesture began.
 */
export function pinchView(
  start: Box,
  anchor: { x: number; y: number },
  spread: number,
  moved: { x: number; y: number },
  scale: number,
): Box {
  const zoomed = zoomView(start, 1 / spread, anchor);
  // Pixels become units at the zoomed scale, which is `scale` over how much
  // the box shrank or grew.
  const perPixel = zoomed.w / start.w / scale;
  return { ...zoomed, x: zoomed.x - moved.x * perPixel, y: zoomed.y - moved.y * perPixel };
}

interface PinchState {
  start: Box;
  anchor: { x: number; y: number };
  distance: number;
  mid: { x: number; y: number };
  scale: number;
}

interface PanState {
  pointerId: number;
  startClientX: number;
  startClientY: number;
  startView: Box;
  /** Screen pixels per user unit, frozen for the drag so a pan stays linear
   * even though the view it is computed from is what's being dragged. */
  scale: number;
}

/**
 * Wheel-to-zoom and drag-to-pan for one SVG, on top of a fitted base box.
 *
 * @param surface - the SVG the gesture applies to.
 * @param base - the box that fits the content, recomputed by the caller on
 *   every render; used until the reader zooms or pans, and to zoom or pan
 *   from when they do.
 * @returns `viewBox`, the string to render; `background`, pointer handlers to
 *   spread onto the SVG (they no-op for a pointer that started on a child
 *   element, so a caller's own click and drag handlers on places or nodes
 *   keep working untouched); `reset`, to return to `base`; and `zoomed`,
 *   whether the reader has moved away from it.
 */
export function useSvgPanZoom(surface: React.RefObject<SVGSVGElement | null>, base: Box) {
  const baseRef = useRef(base);
  baseRef.current = base;
  const [view, setView] = useState<Box | null>(null);
  const panRef = useRef<PanState | null>(null);
  const pinchRef = useRef<PinchState | null>(null);
  /** Every finger or pointer down on the surface, in client pixels. */
  const touches = useRef(new Map<number, { x: number; y: number }>());
  const viewRef = useRef<Box>(base);

  useEffect(() => {
    const svg = surface.current;
    if (svg === null) return;
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const local = svgPoint(svg, event.clientX, event.clientY);
      if (local === null) return;
      const factor = Math.exp(event.deltaY * 0.0015);
      commit(zoomView(viewRef.current, factor, local));
    };
    // Not React's `onWheel`: React attaches it passively, so `preventDefault`
    // would be ignored and the page would scroll along with the zoom.
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [surface]);

  const current = view ?? base;
  viewRef.current = current;

  /** Every change to the view goes through here, so `viewRef` is always the
   * last one computed, even before React has rendered it. */
  const commit = (box: Box | null) => {
    if (box !== null) viewRef.current = box;
    setView(box);
  };

  const twoTouches = () =>
    [...touches.current.values()].slice(0, 2) as [
      { x: number; y: number },
      { x: number; y: number },
    ];

  /** Begin (or begin again) a pinch from the first two fingers down, from
   * the view as it is now. Called whenever the set of fingers changes. */
  const seedPinch = (svg: SVGSVGElement) => {
    const ctm = svg.getScreenCTM?.() ?? null;
    const [one, two] = twoTouches();
    const mid = { x: (one.x + two.x) / 2, y: (one.y + two.y) / 2 };
    const anchor = ctm === null ? null : svgPoint(svg, mid.x, mid.y);
    panRef.current = null;
    if (ctm === null || anchor === null) {
      pinchRef.current = null;
      return;
    }
    pinchRef.current = {
      start: viewRef.current,
      anchor,
      distance: Math.hypot(one.x - two.x, one.y - two.y),
      mid,
      scale: ctm.a,
    };
  };

  /** A finger is down on its own: drag from where it is, from the view as it is. */
  const seedPan = (svg: SVGSVGElement) => {
    pinchRef.current = null;
    const rest = [...touches.current.entries()][0];
    const ctm = svg.getScreenCTM?.() ?? null;
    if (rest === undefined || ctm === null) return;
    panRef.current = {
      pointerId: rest[0],
      startClientX: rest[1].x,
      startClientY: rest[1].y,
      startView: viewRef.current,
      scale: ctm.a,
    };
  };

  const endTouch = (event: React.PointerEvent<SVGSVGElement>) => {
    if (!touches.current.delete(event.pointerId)) return;
    const svg = surface.current;
    if (panRef.current?.pointerId === event.pointerId) panRef.current = null;
    if (svg === null || pinchRef.current === null) return;
    if (touches.current.size >= 2) seedPinch(svg);
    else seedPan(svg);
  };

  return {
    viewBox: `${current.x} ${current.y} ${current.w} ${current.h}`,
    zoomed: view !== null,
    reset: () => commit(null),
    /** Zoom about the middle of what is showing; above 1 zooms out. */
    zoomBy: (factor: number) => commit(zoomAboutCentre(viewRef.current, factor)),
    background: {
      onPointerDown: (event: React.PointerEvent<SVGSVGElement>) => {
        const svg = surface.current;
        if (svg === null) return;
        // A primary pointer is a first finger or the mouse: nothing else can
        // be down, so anything still remembered is a lost pointer's leftover.
        if (event.isPrimary === true) {
          touches.current.clear();
          pinchRef.current = null;
          panRef.current = null;
        }
        touches.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
        if (touches.current.size >= 2) {
          // Two fingers, wherever they landed: a pinch, not a drag.
          event.currentTarget.setPointerCapture?.(event.pointerId);
          seedPinch(svg);
          return;
        }
        if (event.target !== event.currentTarget) return;
        const ctm = svg.getScreenCTM?.() ?? null;
        if (ctm === null) return;
        event.currentTarget.setPointerCapture?.(event.pointerId);
        panRef.current = {
          pointerId: event.pointerId,
          startClientX: event.clientX,
          startClientY: event.clientY,
          startView: viewRef.current,
          scale: ctm.a,
        };
      },
      onPointerMove: (event: React.PointerEvent<SVGSVGElement>) => {
        if (touches.current.has(event.pointerId)) {
          touches.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
        }
        const pinch = pinchRef.current;
        if (pinch !== null) {
          if (touches.current.size < 2) return;
          const [one, two] = twoTouches();
          const distance = Math.hypot(one.x - two.x, one.y - two.y);
          if (pinch.distance === 0 || distance === 0 || pinch.scale === 0) return;
          const mid = { x: (one.x + two.x) / 2, y: (one.y + two.y) / 2 };
          commit(
            pinchView(
              pinch.start,
              pinch.anchor,
              distance / pinch.distance,
              { x: mid.x - pinch.mid.x, y: mid.y - pinch.mid.y },
              pinch.scale,
            ),
          );
          return;
        }
        const pan = panRef.current;
        if (pan === null || pan.pointerId !== event.pointerId || pan.scale === 0) {
          return;
        }
        const dx = (event.clientX - pan.startClientX) / pan.scale;
        const dy = (event.clientY - pan.startClientY) / pan.scale;
        commit({ ...pan.startView, x: pan.startView.x - dx, y: pan.startView.y - dy });
      },
      onPointerUp: endTouch,
      onPointerCancel: endTouch,
      onLostPointerCapture: endTouch,
    },
  };
}
