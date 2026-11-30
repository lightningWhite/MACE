/**
 * What the games list says about a game, worked out from what the engine
 * listed and what this device has kept. No rules: only wording.
 */

import type { GameSummary } from "../protocol";
import type { SavedGame } from "../storage";

/** How a game stands for this player. */
export interface Standing {
  kind: "new" | "progress" | "finished";
  /** The badge text: "New", "In progress · Day 3, Fenmoor", "Finished". */
  label: string;
}

/**
 * The status badge for one game.
 *
 * @param saved - this device's kept playthrough of it, if any.
 * @returns what to call the state of the game.
 */
export function standing(saved: SavedGame | undefined): Standing {
  if (saved === undefined) return { kind: "new", label: "New" };
  const glance = saved.glance;
  if (glance?.finished === true) return { kind: "finished", label: "Finished" };
  if (glance === null || glance === undefined) {
    const moves = saved.save.actions.length;
    return {
      kind: "progress",
      label: moves === 0 ? "In progress" : `In progress · ${moves} ${moves === 1 ? "move" : "moves"}`,
    };
  }
  const where = glance.place === "" ? "" : `, ${glance.place}`;
  return { kind: "progress", label: `In progress · Day ${glance.day}${where}` };
}

/**
 * One line to say what a game is: the first sentence of its description.
 *
 * @param game - the listed game.
 * @returns the sentence, or an empty string when there is no description.
 */
export function tagline(game: GameSummary): string {
  const text = (game.description ?? "").replace(/\s+/g, " ").trim();
  if (text === "") return "";
  const end = text.search(/[.!?](\s|$)/);
  return end < 0 ? text : text.slice(0, end + 1);
}

/**
 * How big a game is, from its tags: authors mark a game `short` or `long`.
 *
 * @param game - the listed game.
 * @returns "Short", "Long", or null when the author did not say.
 */
export function length(game: GameSummary): string | null {
  const tags = game.tags ?? [];
  if (tags.includes("short")) return "Short";
  if (tags.includes("long") || tags.includes("epic")) return "Long";
  return null;
}

/** The tags that say what kind of story it is, leaving the length out. */
export function flavours(game: GameSummary): string[] {
  return (game.tags ?? []).filter((tag) => !["short", "long", "genre-check"].includes(tag));
}
