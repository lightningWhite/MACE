/**
 * Warn before the tab closes with edits that were never saved.
 *
 * The studio's `dirty` list is the wizard's own word for unsaved: files it
 * holds changes for that are not on disk yet. In the tab those changes live in
 * the worker, so closing the tab loses them; under `mace author --web` the
 * server keeps them, but the author is as likely to be surprised, so both
 * transports warn the way the terminal does.
 */

import { useEffect } from "react";

/** Ask the browser to confirm leaving the page. */
export function warnBeforeLeaving(event: BeforeUnloadEvent): void {
  // Browsers show their own words; setting either of these is what asks.
  event.preventDefault();
  event.returnValue = "";
}

/**
 * While `dirty` is true, closing or reloading the tab asks first.
 *
 * @param dirty - whether the open pack has unsaved changes.
 */
export function useUnsavedWarning(dirty: boolean): void {
  useEffect(() => {
    if (!dirty) return undefined;
    window.addEventListener("beforeunload", warnBeforeLeaving);
    return () => window.removeEventListener("beforeunload", warnBeforeLeaving);
  }, [dirty]);
}
