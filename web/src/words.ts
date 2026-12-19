/**
 * Words for what the engine sends as codes and counts.
 *
 * The engine decides what stands here and how the player stands to it; the
 * client only says it.
 */

import type { Stand, Underway } from "./protocol";

/** What a fixture's `stand` code says. */
export const STAND_WORDS: Record<Stand, string> = {
  under: "you're under it",
  beside: "you're beside it",
};

/** `Campfire`, or `Campfire ×2`. */
export function counted(name: string, count: number): string {
  return count < 2 ? name : `${name} ×${count}`;
}

/** "A, B and C". */
export function listed(names: string[]): string {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/**
 * Where a player is who has been stopped out on the open road: "On the Long
 * Sand, a little way out of Haverford", "..., halfway to Qal-Serith" or
 * "..., nearly at Qal-Serith". The same words as `on_the_road` in
 * `mace/cli/words.py`.
 */
export function onTheRoad(journey: Underway): string {
  const name = journey.name;
  const road =
    name === null
      ? "the road"
      : name.toLowerCase().startsWith("the ")
        ? `the ${name.slice(4)}`
        : name;
  const how =
    journey.stage === "nearly"
      ? `nearly at ${journey.toName}`
      : journey.stage === "midway"
        ? `halfway to ${journey.toName}`
        : `a little way out of ${journey.fromName}`;
  return `On ${road}, ${how}`;
}
