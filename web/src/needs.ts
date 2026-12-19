/**
 * Hunger and thirst in words, from the projection.
 *
 * The engine decides the band (`mace.engine.needs.band_of`: band 2 is where a
 * need starts costing stats, band 3 where it starts to hurt) and says which
 * items relieve it; this only maps them to words. The terminal has the same
 * table in `mace/cli/character.py`.
 */

import type { NeedChanged, NeedNow, Sheet } from "./protocol";

/** What each band of each need is called. Band 0 has no word. */
export const NEED_WORDS: Record<"hunger" | "thirst", readonly string[]> = {
  hunger: ["", "peckish", "hungry", "starving"],
  thirst: ["", "thirsty", "parched", "dying of thirst"],
};

/** The word for a need at a band ("hungry"), empty at band 0. */
export function needWord(need: "hunger" | "thirst", band: number): string {
  return NEED_WORDS[need][Math.min(Math.max(band, 0), 3)] ?? "";
}

/** "a", "a and b", "a, b and c". */
function joined(words: string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/** What relieves a need, as a short phrase: "you have Roast Crab" or "nothing to drink". */
export function relief(one: NeedNow): string {
  if (one.relievedBy.length > 0) return `you have ${joined(one.relievedBy)}`;
  return one.need === "thirst" ? "nothing to drink" : "nothing to eat";
}

/**
 * The needs worth a mark on the status line: those from band 2 on.
 *
 * @param sheet - the projection.
 * @returns each need at band 2 or worse, hunger first.
 */
export function needsShown(sheet: Sheet | null): NeedNow[] {
  return (sheet?.needs ?? []).filter((one) => one.band >= 2);
}

/** The mark's name: "Hungry: you have Roast Crab". */
export function needLabel(one: NeedNow): string {
  const word = needWord(one.need, one.band);
  return `${word.charAt(0).toUpperCase()}${word.slice(1)}: ${relief(one)}`;
}

/**
 * The line a change of band makes in the story.
 *
 * @returns for example "You are starving.", "You are only peckish now." or
 * "Your thirst is gone."
 */
export function needLine(event: NeedChanged): string {
  const word = needWord(event.need, event.band);
  if (event.band > event.from) return `You are ${word}.`;
  if (event.band === 0) return `Your ${event.need} is gone.`;
  return `You are only ${word} now.`;
}
