import { useSyncExternalStore } from "react";

import { currentWorking, watchWorking, type Working as State } from "./api";

/** What the tab's engine is doing while it wakes, or null once it has. */
export function useWorking(): State | null {
  return useSyncExternalStore(watchWorking, currentWorking);
}

/**
 * A calm line while the engine in this tab starts.
 *
 * The first visit to `#author` on the static site downloads and starts Python
 * before anything can answer, which is seconds of nothing without this. It
 * renders nothing under `mace author --web`, and nothing once the first
 * answer has come back.
 */
export function Working() {
  const working = useWorking();
  if (working === null) return null;
  return (
    <p className="progress" role="status">
      {working.headline}
      {working.detail === "" ? null : (
        <span className="dim"> {working.detail}</span>
      )}
    </p>
  );
}
