/**
 * The Workbench's words.
 *
 * The engine sends data and the front-end phrases it: this is the one place
 * a `craft.thought` becomes a sentence, written to read exactly as
 * `thought()` in `mace/cli/play.py` does, because two front-ends that say the
 * same thing differently are two games. Nothing here decides anything — what
 * can be made, which part Make uses, whether a verb is allowed all arrive
 * from the `workbench` projection.
 */

import type { CraftThought, Warmth } from "./protocol";

/** Small counts, said as a person would. Larger ones are written as digits. */
const NUMBER_WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight"];

/**
 * Phrase what the player worked out when they sat and thought.
 *
 * @param event - a `craft.thought` event: a count, then from the second think
 *   a thing at hand, then from the third what to do with it.
 * @returns what the player reads.
 */
export function thought(event: CraftThought): string {
  const count = event.count;
  let said: string;
  if (count === 0) {
    said = "You turn over what you have. Nothing comes to mind.";
  } else {
    const words = NUMBER_WORDS[count] ?? String(count);
    const things = count === 1 ? "thing" : "things";
    const verb = count === 1 ? "is" : "are";
    said = `You turn over what you have. There ${verb} ${words} ${things} here you haven't thought of yet.`;
  }
  if (event.part !== undefined) {
    said += ` The ${(event.name ?? "").toLowerCase()} keeps catching your eye.`;
  }
  if (event.hint !== undefined) {
    // The verb's prompt is a command ("Bind them together"); a recipe's own
    // hint is already a sentence.
    const hint =
      event.hintFrom === "verb"
        ? `You could ${event.hint.slice(0, 1).toLowerCase()}${event.hint.slice(1)}.`
        : event.hint;
    said += ` ${hint}`;
  }
  if (event.lacking !== undefined) {
    said += ` You'd need ${event.lacking}.`;
  }
  if (event.toward !== undefined) {
    said += ` It might be a step toward the ${event.toward.toLowerCase()}.`;
  }
  return said;
}

/**
 * Phrase the engine's warmer-or-colder answer to a guess. Reads as `warmth()`
 * in `mace/cli/play.py` does.
 *
 * @param warmth - the `warmth` of a `craft.failed` event.
 * @returns what the player reads.
 */
export function warmth(warmth: Warmth): string {
  if (warmth.kind === "closer") {
    const wants =
      warmth.part !== undefined ? `It still wants ${warmth.part}.` : "It wants something more.";
    return `You're onto something. ${wants}`;
  }
  if (warmth.kind === "wrong-verb") return "These belong together, but not like that.";
  return "Something here is getting in the way.";
}

/**
 * Events that mean the world took over while the player worked: a scene or
 * an encounter asking something of them, or the game ending. The terminal
 * leaves the bench on the same ones. A fight is the other way out, and is
 * seen as `combat.begin`.
 */
const INTERRUPTIONS = new Set(["scene.entered", "encounter", "game.over", "combat.begin"]);

/** Whether a frame's events put something in front of the player that is not the bench. */
export function interrupts(events: ReadonlyArray<{ kind: string }>): boolean {
  return events.some((event) => INTERRUPTIONS.has(event.kind));
}
