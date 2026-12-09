/**
 * Exposure in words, from the projection.
 *
 * The engine decides the band (`mace.engine.environment.exposure_band`: band 3
 * starts exactly where hitpoints start to drain) and the trend; this only maps
 * them to words. The terminal has the same table in `mace/cli/character.py`.
 */

import type { Sheet } from "./protocol";

/** What each exposure band is called. Band 0 has no word of its own. */
export const BAND_WORDS = [
  "",
  "feeling it",
  "badly exposed",
  "being hurt by it",
  "in a bad way",
] as const;

/** A share as a whole percentage. */
export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

/**
 * How exposed the player is and which way it is going.
 *
 * @param sheet - the projection, with its exposure fields.
 * @returns for example "feeling it, and getting worse".
 */
export function exposurePhrase(sheet: Sheet): string {
  const band = sheet.exposureBand ?? 0;
  const trend = sheet.exposureTrend;
  if (band === 0) {
    return trend === "rising" ? "not feeling it yet, but it's getting worse" : "not feeling it";
  }
  const word: string = BAND_WORDS[Math.min(band, 4)] ?? "";
  if (trend === "rising") return `${word}, and getting worse`;
  if (trend === "easing") return `${word}, and recovering`;
  return word;
}
