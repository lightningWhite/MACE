/**
 * The window, draining.
 *
 * The numbers are the engine's, not this component's. `precision_of` in
 * `mace/engine/combat/resolution.py` puts the sweet spot three quarters of
 * the way through the window and falls off linearly to nothing half a window
 * either side of it, so the bar marks three quarters and shades the band
 * where an answer is worth anything. A bar that marked a different spot from
 * the one the engine rewards would be worse than no bar.
 *
 * It reads the clock, and it says so out loud for anyone who cannot watch it:
 * an ARIA live region announces the window opening, and `prefers-reduced-
 * motion` turns the sweep into a numeric countdown, which docs/10 asks for by
 * name.
 */

import { useEffect, useRef, useState } from "react";

/** The sweet spot, as a fraction of the window. Mirrors `precision_of`. */
export const IDEAL = 0.75;

/** Where an answer starts being worth anything: half a window before ideal. */
export const OPENS = IDEAL - 0.5;

/**
 * Where the ideal instant falls *within the sweet band itself* (0 at the
 * band's own left edge, 100 at its right). `precision_of` scores the band on
 * a slope that peaks here and falls off to both sides — steeply to nothing at
 * the left edge, and only to half-strength by the right, since the band's
 * right edge is the window closing, not the far side of the slope. The
 * gradient below is shaped from this so the band's brightest point always
 * lines up with the thin ideal marker drawn on top of it.
 */
const SWEET_PEAK_PCT = ((IDEAL - OPENS) / (1 - OPENS)) * 100;

export function reducedMotion(): boolean {
  return (
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/**
 * How far to pull a label back over its own mark: centred, except near
 * either end, where centring would push half of it off the bar.
 */
function edgeShift(at: number): string {
  if (at < 0.06) return "0";
  if (at > 0.94) return "-100%";
  return "-50%";
}

export function TimingBar({
  windowMs,
  startedAt,
  onExpire,
}: {
  windowMs: number;
  /** When the window opened, on the same clock `elapsed` is measured against. */
  startedAt: number;
  onExpire: () => void;
}) {
  const [elapsed, setElapsed] = useState(0);
  const expired = useRef(false);
  const quiet = reducedMotion();

  useEffect(() => {
    expired.current = false;
    let frame = 0;

    const tick = () => {
      const gone = performance.now() - startedAt;
      setElapsed(gone);
      if (gone >= windowMs) {
        if (!expired.current) {
          expired.current = true;
          onExpire();
        }
        return;
      }
      frame = window.requestAnimationFrame(tick);
    };

    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [windowMs, startedAt, onExpire]);

  const through = Math.min(1, elapsed / windowMs);
  const left = Math.max(0, windowMs - elapsed);

  if (quiet) {
    return (
      <p className="countdown" role="timer" aria-live="assertive">
        {(left / 1000).toFixed(1)}s
      </p>
    );
  }

  return (
    <div className="timing-wrap">
      {/* Named, not just drawn. A white line and a gold line on a bar are a
          guess until something says which is which, and a player guessing
          mid-window has already lost the window. */}
      <div className="timing-labels" aria-hidden="true">
        <span
          className="timing-label timing-label-now"
          style={{ insetInlineStart: `${through * 100}%`, transform: `translateX(${edgeShift(through)})` }}
        >
          now
        </span>
        <span className="timing-label timing-label-ideal" style={{ insetInlineStart: `${IDEAL * 100}%` }}>
          perfect
        </span>
      </div>
      <div
        className="timing"
        role="timer"
        aria-label={`${Math.round(windowMs)} millisecond window`}
      >
        {/* The drain first, so it sits *under* the sweet band and the ideal
            mark rather than covering them — an opaque bar drawn on top of its
            own target would hide the one thing a player is watching it for
            until the drain had shrunk past that point, which for three
            quarters of every window is the whole bar. */}
        <div className="timing-drain" style={{ inlineSize: `${(1 - through) * 100}%` }} />
        <div
          className="timing-sweet"
          style={{
            insetInlineStart: `${OPENS * 100}%`,
            inlineSize: `${(1 - OPENS) * 100}%`,
            background: `linear-gradient(to right,
              color-mix(in srgb, var(--warm) 6%, transparent) 0%,
              color-mix(in srgb, var(--warm) 55%, transparent) ${SWEET_PEAK_PCT}%,
              color-mix(in srgb, var(--warm) 25%, transparent) 100%)`,
          }}
        />
        <div className="timing-ideal" style={{ insetInlineStart: `${IDEAL * 100}%` }} />
        <div className="timing-now" style={{ insetInlineStart: `${through * 100}%` }} />
      </div>
      <div className="timing-scale" aria-hidden="true">
        <span>too early</span>
        <span>shaded counts · brightest is best</span>
        <span>window closes</span>
      </div>
    </div>
  );
}
