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

/** "a", "a and b", "a, b and c". */
function joined(words: string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/**
 * What is at work, in the game's own words.
 *
 * Exposed and hurting name only what bites; sheltered names every hazard that
 * is present, since a fire "keeps off" the cold whether or not it bites.
 *
 * @param sheet - the projection, with its exposure fields.
 * @returns for example "the night chill and the spray", else every hazard the
 * game names, else "the weather".
 */
export function exposureCause(sheet: Sheet): string {
  const hazards = sheet.hazards ?? [];
  const wanted =
    sheet.exposureStatus === "exposed" || sheet.exposureStatus === "hurting"
      ? hazards.filter((hazard) => hazard.biting)
      : hazards;
  const named = wanted.length > 0 ? wanted.map((hazard) => hazard.say) : Object.values(sheet.hazardSay ?? {});
  return named.length > 0 ? joined(named) : "the weather";
}

/**
 * The status word the Character panel leads with.
 *
 * @param sheet - the projection, with its exposure fields.
 * @returns "Sheltered", "Recovering", "Exposed" or "Being hurt", or null for
 * `none` and for a game without exposure.
 */
export function statusWord(sheet: Sheet): string | null {
  switch (sheet.exposureStatus) {
    case "sheltered":
      return "Sheltered";
    case "recovering":
      return "Recovering";
    case "exposed":
      return "Exposed";
    case "hurting":
      return "Being hurt";
    default:
      return null;
  }
}

/**
 * The status as a sentence, for the icon's name.
 *
 * @param sheet - the projection, with its exposure fields.
 * @returns for example "Exposed: the night chill, getting worse", or null for
 * `none`, for `recovering` (which has no icon) and for a game without exposure.
 */
export function statusLabel(sheet: Sheet): string | null {
  const cause = exposureCause(sheet);
  switch (sheet.exposureStatus) {
    case "sheltered":
      return `Sheltered from ${cause}`;
    case "exposed":
      return `Exposed: ${cause}, getting worse`;
    case "hurting":
      return `Being hurt by ${cause}`;
    default:
      return null;
  }
}
