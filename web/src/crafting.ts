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

import type { BenchThing, ChooseOption, CraftThought, GameEvent, Warmth } from "./protocol";
import { isKind } from "./protocol";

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
  } else if (event.hintFrom === "generic") {
    // Neither the recipe nor its verb said anything: the part's side does.
    const name = (event.name ?? "").toLowerCase();
    said +=
      event.role === "using"
        ? ` You could use the ${name} on something.`
        : ` You could use something on the ${name}.`;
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
  if (warmth.kind === "swapped") return "These belong together, but the other way round.";
  return "Something here is getting in the way.";
}

/**
 * Events that mean the world took over while the player worked: a scene or
 * an encounter asking something of them, or the game ending. The terminal
 * leaves the bench on the same ones. A fight is the other way out, and is
 * seen as `combat.begin`.
 */
const INTERRUPTIONS = new Set(["scene.entered", "encounter", "game.over", "combat.begin"]);

const WAYS = ["one way", "another way", "a third way", "a fourth way"];

/**
 * Name one side of a `craft.choose`, telling like options apart. Reads as
 * `_way()` in `mace/cli/workbench.py` does.
 *
 * @param option - one of the options.
 * @returns "Lash", "Lash (one way)", "Another way", or "One way" with no verb.
 */
export function way(option: ChooseOption): string {
  const said = option.n === undefined ? null : (WAYS[option.n - 1] ?? `way ${option.n}`);
  if (option.verb === undefined) {
    return said === null ? "Another way" : said.slice(0, 1).toUpperCase() + said.slice(1);
  }
  return said === null ? option.verb : `${option.verb} (${said})`;
}

/**
 * The question a frame asks, when the attempt fit more than one recipe: the
 * engine's `craft.choose` options in content order. Nothing has happened yet;
 * the answer is the same attempt sent again with the option's `index`.
 *
 * @param events - a frame's events.
 * @returns the options, or null when the frame asks nothing.
 */
export function asked(events: GameEvent[]): ChooseOption[] | null {
  for (const event of events) {
    if (isKind(event, "craft.choose")) return event.options;
  }
  return null;
}

/** Whether a frame's events put something in front of the player that is not the bench. */
export function interrupts(events: ReadonlyArray<{ kind: string }>): boolean {
  return events.some((event) => INTERRUPTIONS.has(event.kind));
}

// ── What goes with the pick ──────────────────────────────────────────────────
//
// Mirrors `mace/session/highlight.py` line for line (docs/15-crafting.md
// § Which things go together). The engine sends every bench thing's groups as
// opaque integers; what lights is set arithmetic on them, and learns nothing
// about the recipes. `src/test/highlight.json` pins the same scenario as
// `tests/test_craft_roles.py`, so the two cannot drift apart unnoticed.

type Groups = ReadonlySet<number>;

function groupsOf(thing: BenchThing | undefined, role: "asUsing" | "asTarget"): Set<number> {
  return new Set(thing?.[role] ?? []);
}

function intersect(a: Groups, b: Groups): Set<number> {
  return new Set([...a].filter((one) => b.has(one)));
}

function shares(a: Groups, b: Groups): boolean {
  return [...a].some((one) => b.has(one));
}

/**
 * The groups every picked thing shares in one role.
 *
 * @returns null when nothing was picked, which stands for every group.
 */
function common(
  things: Map<string, BenchThing>,
  picked: string[],
  role: "asUsing" | "asTarget",
): Set<number> | null {
  let found: Set<number> | null = null;
  for (const item of picked) {
    const held = groupsOf(things.get(item), role);
    found = found === null ? held : intersect(found, held);
  }
  return found;
}

function byItem(bench: BenchThing[]): Map<string, BenchThing> {
  return new Map(bench.map((one) => [one.item, one]));
}

/**
 * What lights up while the player chooses what to *use*. Nothing with nothing
 * picked. Let S be what the things picked to use all share in `asUsing`,
 * narrowed by what the things picked to work on all share in `asTarget` (each
 * only when something is picked in that role). A thing not picked lights when
 * its `asUsing` or its `asTarget` shares a group with S: the flint, used with
 * the knife, and the husk, what they are used on; or, with the husk picked
 * first, the knife and the flint.
 *
 * @param bench - every bench thing, the pack then what is around.
 * @param using - the item ids picked to use so far.
 * @param targets - the item ids already picked to work on (none by default).
 * @returns the item ids to light.
 */
export function litForUsing(
  bench: BenchThing[],
  using: string[],
  targets: string[] = [],
): Set<string> {
  const picked = [...new Set(using)];
  const worked = [...new Set(targets)];
  const things = byItem(bench);
  const fromUsing = common(things, picked, "asUsing");
  const fromOn = common(things, worked, "asTarget");
  const lit = new Set<string>();
  if (fromUsing === null && fromOn === null) return lit;
  const shared =
    fromUsing === null ? fromOn : fromOn === null ? fromUsing : intersect(fromUsing, fromOn);
  if (shared === null) return lit;
  for (const [item, one] of things) {
    if (picked.includes(item) || worked.includes(item)) continue;
    const mine = new Set([...groupsOf(one, "asUsing"), ...groupsOf(one, "asTarget")]);
    if (shares(mine, shared)) lit.add(item);
  }
  return lit;
}

/**
 * What lights up while the player chooses what to work *on*. A thing not
 * already picked lights when its `asTarget` shares a group with what the
 * things picked to use all share in `asUsing`, and with what the things already
 * picked to work on all share in `asTarget`. A condition with nothing picked
 * behind it is dropped; with nothing picked in either role, nothing lights.
 *
 * @param bench - every bench thing.
 * @param using - the item ids picked to use.
 * @param targets - the item ids picked to work on so far.
 * @returns the item ids to light.
 */
export function litForTargets(bench: BenchThing[], using: string[], targets: string[]): Set<string> {
  const used = [...new Set(using)];
  const worked = [...new Set(targets)];
  const things = byItem(bench);
  const fromUsing = common(things, used, "asUsing");
  const fromOn = common(things, worked, "asTarget");
  const lit = new Set<string>();
  if (fromUsing === null && fromOn === null) return lit;
  for (const [item, one] of things) {
    if (worked.includes(item)) continue;
    let groups = groupsOf(one, "asTarget");
    if (fromUsing !== null) groups = intersect(groups, fromUsing);
    if (fromOn !== null) groups = intersect(groups, fromOn);
    if (groups.size > 0) lit.add(item);
  }
  return lit;
}

/**
 * Whether the only things left to pick are things to work on: something is
 * picked to use, nothing to work on, no thing outside the Use picks has an
 * `asUsing` group in S (what the Use picks all share in `asUsing`), and some
 * thing has an `asTarget` group in S. The partner test skips the Use picks;
 * the target test looks at every thing, as the Python twin does.
 *
 * @param bench - every bench thing.
 * @param using - the item ids picked to use.
 * @param targets - the item ids picked to work on.
 * @returns true when the front-end should move on to choosing what to work on.
 */
export function onlyTargetsLeft(bench: BenchThing[], using: string[], targets: string[]): boolean {
  const used = [...new Set(using)];
  if (used.length === 0 || targets.length > 0) return false;
  const things = byItem(bench);
  const shared = common(things, used, "asUsing");
  if (shared === null) return false;
  for (const [item, one] of things) {
    if (!used.includes(item) && shares(groupsOf(one, "asUsing"), shared)) return false;
  }
  return [...things.values()].some((one) => shares(groupsOf(one, "asTarget"), shared));
}
