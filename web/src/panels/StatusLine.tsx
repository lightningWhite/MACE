/**
 * The standing line: where and when the player is.
 *
 * docs/10 says it "is the simulation made visible, and it should never be
 * absent" — it is what tells the player the world is running whether they act
 * or not. So it renders from the last `world.status` event and stays put.
 */

import { useState } from "react";

import { exposurePhrase } from "../exposure";
import type { Sheet, WorldStatus } from "../protocol";
import { formatTemperature, setUnitPreference, unitPreference } from "../units";

export function StatusLine({
  status,
  sheet = null,
}: {
  status: WorldStatus | null;
  sheet?: Sheet | null;
}) {
  const [unit, setUnit] = useState(unitPreference);

  if (status === null) {
    return <footer className="status" aria-live="polite" />;
  }

  const parts = [
    `Day ${status.day}`,
    status.dayPart,
    status.place,
    status.sky || (status.indoors ? "indoors" : "clear"),
  ];
  // The cause of a death should be on screen where the player is looking, not
  // two taps away in the Character panel. Words and flags are the engine's.
  const biting = (sheet?.hazards ?? []).filter((hazard) => hazard.biting);
  const exposed = sheet?.protection !== undefined && ((sheet.exposureBand ?? 0) > 0 || biting.length > 0);
  return (
    <footer className="status" aria-live="polite">
      {parts.join(" · ")}
      {exposed && sheet !== null && (
        <>
          {" · "}
          <span
            className={biting.length > 0 ? "status-exposure status-biting" : "status-exposure"}
            data-biting={biting.length > 0}
          >
            {biting.length > 0 ? "⚠ " : ""}
            {biting.length > 0 ? `${biting.map((hazard) => hazard.say).join(", ")}: ` : "exposure: "}
            {exposurePhrase(sheet)}
          </span>
        </>
      )}
      {status.temperature !== null && (
        <>
          {" · "}
          <button
            type="button"
            className="link-button"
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
