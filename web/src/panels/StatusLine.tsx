/**
 * The standing line: where and when the player is.
 *
 * docs/10 says it "is the simulation made visible, and it should never be
 * absent" — it is what tells the player the world is running whether they act
 * or not. So it renders from the last `world.status` event and stays put.
 */

import { useState } from "react";

import { statusLabel } from "../exposure";
import { needLabel, needsShown } from "../needs";
import type { ExposureStatus, Sheet, Underway, WorldStatus } from "../protocol";
import { formatTemperature, setUnitPreference, unitPreference } from "../units";
import { onTheRoad } from "../words";

/**
 * Stroke marks in the tab bar's style: a shield, a thermometer (neutral:
 * heat and sun are hazards too, not only cold) and a warning.
 */
const MARKS: Partial<Record<ExposureStatus, string>> = {
  sheltered: "M12 3 5 6v5c0 5 3 8.5 7 10 4-1.5 7-5 7-10V6l-7-3z",
  exposed: "M10 14.5V5a2 2 0 1 1 4 0v9.5a4 4 0 1 1-4 0zM12 9v7",
  hurting: "M12 4 2.5 20h19L12 4zM12 10v5M12 17.5v.5",
};

/** A fork and a droplet: the marks for hunger and thirst, distinct by shape as well as colour. */
const NEED_MARKS = {
  hunger: "M7 3v7a2 2 0 0 0 4 0V3M9 3v18M17 3c-2 2-3 5-3 8h3v10",
  thirst: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z",
} as const;

export function StatusLine({
  status,
  sheet = null,
  journey = null,
  onExposure,
  onNeed,
}: {
  status: WorldStatus | null;
  sheet?: Sheet | null;
  /** The road being walked: when the player is out on it, it is the place. */
  journey?: Underway | null;
  /** Called when the exposure mark is tapped; App opens the Character panel. */
  onExposure?: () => void;
  /** Called when a hunger or thirst mark is tapped; App opens the Pack. */
  onNeed?: () => void;
}) {
  const [unit, setUnit] = useState(unitPreference);

  if (status === null) {
    return <footer className="status" aria-live="polite" />;
  }

  const parts = [
    `Day ${status.day}`,
    status.dayPart,
    journey !== null && journey.onRoad ? onTheRoad(journey) : status.place,
    status.sky || (status.indoors ? "indoors" : "clear"),
  ];
  // The cause of a death should be on screen where the player is looking, not
  // two taps away: a small mark, with the words in its name. The status, the
  // words and the flags are the engine's; a tap opens the Character panel.
  const label = sheet === null ? null : statusLabel(sheet);
  const mark = sheet?.exposureStatus;
  const path = mark === undefined ? undefined : MARKS[mark];
  return (
    <footer className="status" aria-live="polite">
      <span className="status-text">{parts.join(" · ")}</span>
      {label !== null && mark !== undefined && path !== undefined && (
        <>
          <button
            type="button"
            className={`status-mark status-mark-${mark}`}
            data-status={mark}
            title={label}
            onClick={onExposure}
          >
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d={path} />
            </svg>
            <span className="visually-hidden">{label}</span>
          </button>
        </>
      )}
      {(sheet === null ? [] : needsShown(sheet)).map((one) => (
        <button
          key={one.need}
          type="button"
          className={`status-mark status-mark-need status-mark-${one.need} status-mark-band-${one.band}`}
          data-need={one.need}
          data-band={one.band}
          title={needLabel(one)}
          onClick={onNeed}
        >
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d={NEED_MARKS[one.need]} />
          </svg>
          <span className="visually-hidden">{needLabel(one)}</span>
        </button>
      ))}
      {status.temperature !== null && (
        <>
          <span className="status-dot" aria-hidden="true">
            ·
          </span>
          <button
            type="button"
            className="link-button status-temperature"
            onClick={() => {
              const next = unit === "fahrenheit" ? "celsius" : "fahrenheit";
              setUnit(next);
              setUnitPreference(next);
            }}
            title="Click to switch °F/°C"
          >
            {formatTemperature(status.temperature, status.temperatureUnit, unit)}
          </button>
        </>
      )}
    </footer>
  );
}
