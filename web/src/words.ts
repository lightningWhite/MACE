/**
 * Words for what the engine sends as codes and counts.
 *
 * The engine decides what stands here and how the player stands to it; the
 * client only says it.
 */

import type { Stand } from "./protocol";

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
