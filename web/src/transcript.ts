/**
 * Turning events into something to read.
 *
 * The same job `Renderer` does in `mace/cli/play.py`, and deliberately the
 * same *shape* of job: a lookup from event kind to a line, with no rules in
 * it. Where the terminal writes a line, this appends one to a transcript that
 * scrolls, because a browser can keep what a terminal has scrolled away.
 *
 * Events the player has no use for are dropped rather than rendered as
 * debris. The engine emits some for tests and debuggers; a reader is not one
 * of those.
 */

import type {
  CombatResolved,
  CombatStateChanged,
  GameEvent,
  RestEnded,
  RestInterrupted,
  TimePassed,
} from "./protocol";
import { isKind } from "./protocol";
import { thought, warmth } from "./crafting";
import { needLine } from "./needs";

/** How a line reads, which is all a stylesheet needs to know about it. */
export type Tone =
  | "prose"
  | "location"
  | "description"
  | "journey"
  | "weather"
  | "time"
  | "aside"
  | "exchange"
  | "exchange-taken"
  | "exchange-dealt"
  | "warning"
  | "ending";

export interface Line {
  id: number;
  tone: Tone;
  text: string;
  /**
   * The author asked for a beat after this line: the client holds whatever
   * follows it in the same frame until the player taps Continue. Never kept
   * in storage, so a restored transcript is not paused again.
   */
  pause?: boolean;
}

/** A running number, so React has a key that never repeats. */
let counter = 0;

function line(tone: Tone, text: string): Line {
  counter += 1;
  return { id: counter, tone, text };
}

/**
 * Lines brought back from storage, given keys this page has not used.
 *
 * @param kept - tone and text, as `storage.keepMemory` wrote them.
 * @returns the same lines with fresh ids.
 */
export function relabel(kept: Array<Pick<Line, "tone" | "text">>): Line[] {
  return kept.map((one) => line(one.tone, one.text));
}

/** Item id to the name the engine gave it somewhere in the view. */
export type Names = Readonly<Record<string, string>>;

/**
 * What to call an item: the name the engine projected for it, else its local
 * id. Events carry ids only, and an item that has just gone from the pack is
 * in no view, so the client keeps the names it has been sent (`App.tsx`).
 */
function called(item: string, names: Names): string {
  return names[item] ?? local(item);
}

/** The local half of a qualified content id — `bread`, not `core:bread`. */
export function local(id: string): string {
  const at = id.indexOf(":");
  return at < 0 ? id : id.slice(at + 1);
}

/** A number the way a player reads one: 8, not 8.0; 2.5 when it matters. */
export function amount(value: number): string {
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

function signed(value: number): string {
  return `${value > 0 ? "+" : ""}${amount(value)}`;
}

/**
 * What each outcome of an exchange is called.
 *
 * The same words the terminal uses, from `mace/cli/play.py`, because two
 * front-ends that describe the same exchange differently are two games.
 */
export const RESULTS: Record<string, string> = {
  counter: "Clean counter",
  absorbed: "Taken on the guard",
  glancing: "Glancing",
  clean: "Caught square",
};

/** How the timing half of an exchange is described, by precision. */
const TIMING: Array<[number, string]> = [
  [0.9, "perfectly timed"],
  [0.6, "well timed"],
  [0.3, "a shade early"],
  [0.0, "mistimed"],
];

export function timing(precision: number): string {
  for (const [floor, said] of TIMING) if (precision >= floor) return said;
  return "mistimed";
}

/**
 * Which tone an exchange reads in, so a hit landing on the player and a hit
 * the player lands don't blur into the same line at reflex speed.
 *
 * A player's own hitpoints dropping is the more urgent of the two to catch,
 * so a trade that does both still reads as "you were hit."
 */
function exchangeTone(event: CombatResolved): Tone {
  if (event.damageTaken > 0) return "exchange-taken";
  if (event.damageDealt > 0) return "exchange-dealt";
  return "exchange";
}

/**
 * Say how one exchange went, and why.
 *
 * Attribution is what turns an outcome into learning: "Clean counter — you
 * read the overhead" tells a player what to do again, and "-8 hp" does not.
 */
export function exchange(event: CombatResolved): string {
  if (event.opening) return opened(event);
  const result = RESULTS[event.result] ?? event.result;
  const parts = event.staggered
    ? [`${result} — Too tired — ${tiredFor(event)}.`]
    : [
        `${result} — you ${event.read === "correct" ? "read" : "misread"} it, ${timing(event.precision)}.`,
      ];
  if (event.damageTaken) parts.push(`You take ${amount(event.damageTaken)}.`);
  if (event.damageDealt) {
    const hit = event.critical ? "Critical opening" : "Your opening lands";
    parts.push(`${hit} for ${amount(event.damageDealt)}.`);
  }
  if (event.feint && event.read !== "correct") parts.push("It was a feint.");
  return parts.join(" ");
}

/**
 * How a winded enemy's opening went, in the terminal's own words. Pressing is
 * a free hit; the other answer is a breath, and nothing comes.
 */
export function opened(event: CombatResolved): string {
  if (event.response !== "press") return "You catch your breath, and nothing comes.";
  const hit = event.critical ? "Critical opening" : "Your opening lands";
  return `You press the attack. ${hit} for ${amount(event.damageDealt)}.`;
}

/**
 * Why a staggered answer failed: it cost more than the player had, and so
 * counted for nothing whatever the read and timing. Only the engine knows it
 * was staggered; this is just the words for it.
 */
export function tiredFor(event: CombatResolved, had: number | null = null): string {
  const answer = local(event.response);
  const name = answer.charAt(0).toUpperCase() + answer.slice(1);
  const needs = `${name} needs ${amount(event.needed)} stamina`;
  return had === null ? needs : `${needs}; you had ${amount(had)}`;
}

/** Names with repeats collapsed to counts: "Goblin ×2, Troll". */
export function withCounts(names: string[]): string {
  const counts = new Map<string, number>();
  for (const name of names) counts.set(name, (counts.get(name) ?? 0) + 1);
  return [...counts].map(([name, n]) => (n > 1 ? `${name} ×${n}` : name)).join(", ");
}

/** What a foe breaking and running looks like: the author's line, or this. */
export function routLine(event: { name: string; text: string | null }): string {
  return event.text ?? `${event.name} breaks and runs.`;
}

/** How a fight ended, in the terminal's own words. */
export const FINISHED: Record<string, string> = {
  won: "You are still standing.",
  lost: "You are not.",
  fled: "You are away, and it is behind you.",
};

/** How many ticks one action must move the clock before the story says so. */
export const TIME_SKIP_TICKS = 2;

/**
 * How long a stretch of world time was, the way a person would say it.
 *
 * The same words as `_duration` in `mace/cli/play.py`.
 */
export function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} minutes`;
  const hours = Math.round(minutes / 60);
  if (hours <= 1) return "an hour";
  if (hours < 48) return `${hours} hours`;
  return `${Math.round(hours / 24)} days`;
}

/**
 * The quiet line that says time passed: "— 20 hours pass · Day 2, dawn —".
 * A journey says "on the road" instead, since the legs above it already did
 * the passing.
 */
export function timeMarker(stamp: TimePassed, road: boolean): string {
  const span = duration(stamp.minutes ?? 0);
  const how = road ? `${span} on the road` : `${span} pass`;
  return `— ${how} · Day ${stamp.day}, ${stamp.dayPart} —`;
}

/** Waking, in words: the engine's `rest.interrupted` codes. The same as `REST_WAKINGS` in `mace/cli/play.py`. */
const WAKINGS: Record<string, (detail: string | null) => string | null> = {
  hurt: () => "You wake hurting.",
  exposure: () => "You wake shivering: the weather is getting to you.",
  protection: (detail) =>
    detail === null
      ? "You wake shivering: what was keeping the weather off has given out."
      : `You wake shivering: the ${detail} has given out.`,
  weather: (detail) =>
    detail === null
      ? "You wake: the weather has turned."
      : `You wake as the ${detail} comes in.`,
  hunger: () => "You wake, starving.",
  thirst: () => "You wake, dying of thirst.",
  encounter: () => "Something wakes you.",
  scene: () => "You wake with a start.",
  ended: () => null,
};

/** What a rest that ran its course says, by the day part it reached. */
const RESTED: Record<string, string> = {
  dawn: "You sleep until first light.",
};

/**
 * What a rest until morning says: why it stopped, or that it did not.
 *
 * Codes to words in one place; the engine only ever says the code.
 */
export function restLine(event: RestInterrupted | RestEnded): Line | null {
  if (isKind(event, "rest.ended")) {
    return line("prose", RESTED[event.reason] ?? `You rest until ${event.reason}.`);
  }
  const words = (WAKINGS[event.reason] ?? (() => "You wake."))(event.detail);
  return words === null ? null : line("warning", words);
}

/**
 * Render one event, or decline to.
 *
 * Returns null for everything a player has no use for, which is most of the
 * stream: `choices` is a menu rather than prose, `world.status` is the
 * standing line, and the rest exist for the engine's own sake.
 */
function describe(event: GameEvent, names: Names, vital: string | null = null): Line | null {
  if (isKind(event, "narrate")) {
    // `introduction` reads like any other narration once the game is under
    // way — nothing else at that point could be confused with it — so it
    // gets no tone of its own; `location` and `description` are the pair a
    // reader actually needs to tell apart from what someone says.
    const said =
      event.role === "location"
        ? line("location", event.text)
        : event.role === "description"
          ? line("description", event.text)
          : line("prose", event.text);
    if (event.pause) said.pause = true;
    return said;
  }
  if (isKind(event, "travel.leg")) {
    if (event.text === null) return null;
    // A small clock reading, so legs that say the same thing still read as
    // the road going by.
    const cue = event.time ? ` · ${event.time}` : "";
    return line("journey", `${event.text}${cue}`);
  }
  if (isKind(event, "travel.interrupted")) {
    return line("journey", `The journey stops: ${event.reason}.`);
  }
  if (isKind(event, "rest.interrupted") || isKind(event, "rest.ended")) {
    return restLine(event);
  }
  if (isKind(event, "weather.changed")) {
    return event.text === null ? null : line("weather", event.text);
  }
  if (isKind(event, "stat.changed")) {
    const reason = event.reason === null ? "" : ` (${event.reason})`;
    // Losing the vital pool is the one stat change a player must not skim past:
    // it is how a slow death announces itself.
    const loss = event.stat === vital && event.delta < 0;
    return line(loss ? "warning" : "aside", `${signed(event.delta)} ${event.stat}${reason}`);
  }
  if (isKind(event, "need.changed")) {
    const rising = event.band > event.from;
    return line(rising && event.band >= 3 ? "warning" : "aside", needLine(event));
  }
  if (isKind(event, "settings.speed-changed")) {
    const speed = amount(event.timePressure);
    return event.timePressure === 1
      ? line("aside", "Speed set to 1 — the fight as written.")
      : line("aside", `Speed set to ${speed} — ${speed}x from here on.`);
  }
  if (isKind(event, "settings.combat-mode-changed")) {
    return line(
      "aside",
      `Combat mode set to ${event.combatMode ?? "as the game sets it"}, from the next fight on.`,
    );
  }
  if (isKind(event, "settings.crafting-help-changed")) {
    return line("aside", `Crafting help set to ${event.level ?? "as the game sets it"}.`);
  }
  // What the Workbench did is said by the `narrate` event beside each of
  // `craft.made` and `craft.failed`, and the pack changes by `inventory.changed`,
  // so those, and the fixtures' `entity.*` events, are not said twice. (The
  // terminal drops them too.)
  if (isKind(event, "craft.thought")) return line("aside", thought(event));
  if (isKind(event, "craft.failed")) {
    return event.warmth === undefined ? null : line("aside", warmth(event.warmth));
  }
  if (isKind(event, "recipe.learned")) {
    return line("aside", `You know how to make ${event.name} now.`);
  }
  if (isKind(event, "craft.refused")) return line("aside", event.reason);
  if (isKind(event, "item.wornOut")) {
    return line("aside", `The ${called(event.item, names).toLowerCase()} is worn out.`);
  }
  if (isKind(event, "inventory.changed")) {
    return line("aside", `${signed(event.delta)} ${called(event.item, names)}`);
  }
  if (isKind(event, "trade.done")) {
    const verb = event.sell ? "Sold" : "Bought";
    return line("aside", `${verb} ${event.qty} ${local(event.item)} for ${event.coin} coin.`);
  }
  if (isKind(event, "quest.updated")) {
    return event.journal === null
      ? line("aside", `Quest ${event.status}: ${local(event.quest)}`)
      : line("aside", `Journal: ${event.journal}`);
  }
  if (isKind(event, "world.news")) {
    const days = event.daysOld === 1 ? "a day" : `${event.daysOld} days`;
    return line("aside", `Word reaches you, ${days} old.`);
  }
  if (isKind(event, "combat.begin")) {
    const against = event.combatants
      .filter((one) => one.side === "enemy")
      .map((one) => one.name)
      .join(", ");
    return line("exchange", `Fighting: ${against}`);
  }
  if (isKind(event, "combat.resolve")) {
    return line(exchangeTone(event), exchange(event));
  }
  if (isKind(event, "combat.state")) {
    return line("exchange", stateLine(event));
  }
  if (isKind(event, "combat.routed")) {
    return line("exchange", routLine(event));
  }
  if (isKind(event, "combat.end")) {
    const said = FINISHED[event.outcome] ?? event.outcome;
    const fled = (event.fates ?? []).filter((one) => one.fate === "fled").map((one) => one.name);
    return line("exchange", fled.length > 0 ? `${said} ${withCounts(fled)} fled.` : said);
  }
  if (isKind(event, "engine.rule-failed")) {
    return line("warning", event.message);
  }
  if (isKind(event, "game.over")) {
    return line("ending", event.outcome === "won" ? "You won." : "You lost.");
  }
  return null;
}

/** What a combat state did, in a line: it began, turned a blow, or ended. */
function stateLine(event: CombatStateChanged): string {
  const who = local(event.actor);
  if (event.phase === "begin") {
    if (!event.exchanges) return `${who} is ${event.state}.`;
    const span = event.exchanges === 1 ? "1 exchange" : `${event.exchanges} exchanges`;
    return `${who} is ${event.state} for ${span}.`;
  }
  if (event.phase === "trigger") return `${who} is ${event.state}: the blow goes wide.`;
  return `${who} is no longer ${event.state}.`;
}

/**
 * Whether a fight is on, carried across frames the same way `play.py`'s
 * `Renderer.fighting` is: one flag, flipped by `combat.begin`/`combat.end`,
 * that the caller holds onto between calls.
 */
export interface Fighting {
  current: boolean;
}

/**
 * Whether a stat change is the effect of an item the player then spent: the
 * engine emits an item's stat changes and then the pack change that consumes
 * it, with nothing between, where a fight's own pool changes are followed by
 * `combat.resolve`.
 */
function spentAfter(events: GameEvent[], index: number): boolean {
  for (const event of events.slice(index)) {
    if (isKind(event, "stat.changed")) continue;
    return isKind(event, "inventory.changed") && event.delta < 0;
  }
  return false;
}

/**
 * Everything in a frame worth reading, in order.
 *
 * `stat.changed` and `world.status` are swallowed while a fight is on, the
 * same as the terminal's `Renderer`: `combat.resolve` already says what an
 * exchange cost and why, with the attacker named, so the bare pool number
 * underneath it is not a second fact, it's the same fact twice with the
 * attacker's name missing. `fighting` is mutated in place — a frame can both
 * start and end a fight, or resolve an exchange mid-fight, so the flag has to
 * flip event-by-event rather than once per frame.
 *
 * @param events - the frame's events.
 * A gain or loss in anybody else's pack is dropped when `player` is given:
 * a scene that hands the peddler two gold is telling the engine, and "+2 gold"
 * in the player's log reads as money they didn't get. A deal at a stall is
 * said once, as the deal, so the pack changes it is made of are dropped too.
 * Consecutive pack changes share one line ("-2 gold, +1 bread"), since a
 * scene that trades does it as two effects and means it as one.
 *
 * @param events - the frame's events.
 * @param fighting - whether a fight is already on, updated as events turn it
 *   on or off. Pass the same object across frames to carry the fight forward;
 *   omit it to always suppress nothing but a fight's own frames of prose.
 * @param player - the protagonist's instance id (`view.sheet.entity`).
 * @param names - item id to name.
 * @param vital - the vital pool's stat name; losing it is said loudly.
 * @returns lines to append to the transcript.
 */
export function transcribe(
  events: GameEvent[],
  fighting: Fighting = { current: false },
  player: string | null = null,
  names: Names = {},
  vital: string | null = null,
): Line[] {
  const written: Line[] = [];
  const traded = events.some((event) => event.kind === "trade.done");
  // The last line, when it was made of pack changes and may take another.
  let packLine: Line | null = null;
  // A long, uneventful stretch of road repeats the same leg flavor tick
  // after tick, which reads like the transcript glitched rather than like
  // distance passing. Collapsing it to one line and a count is the same
  // information without the noise — but only for journey lines: a repeated
  // line anywhere else (an NPC saying something twice, an identical combat
  // beat) is still two things that happened, not one thing said loudly.
  let repeatOf: string | null = null;
  let repeats = 1;
  const circled = weatherLoops(events);
  // A rest woken by a need says so itself ("You wake, starving."), so the
  // `need.changed` that woke it is not said first.
  const woken = new Set(
    events.flatMap((event) => (isKind(event, "rest.interrupted") ? [event.reason] : [])),
  );

  for (const [index, event] of events.entries()) {
    if (circled.has(index)) continue;
    if (isKind(event, "need.changed") && event.band === 3 && woken.has(event.need)) continue;
    if (isKind(event, "combat.begin")) fighting.current = true;
    else if (isKind(event, "combat.end")) fighting.current = false;

    if (
      fighting.current &&
      (event.kind === "stat.changed" || event.kind === "world.status") &&
      // Using an item mid-fight (eating bread) moves a pool that
      // `combat.resolve` does not account for, so that one is said.
      !(isKind(event, "stat.changed") && event.actor === player && spentAfter(events, index))
    ) {
      continue;
    }
    if (
      (isKind(event, "inventory.changed") || isKind(event, "stat.changed")) &&
      player !== null &&
      event.actor !== player
    ) {
      continue;
    }
    if (traded && event.kind === "inventory.changed") continue;

    const rendered = describe(event, names, vital);
    if (rendered === null) continue;

    if (isKind(event, "inventory.changed")) {
      if (packLine !== null && written[written.length - 1] === packLine) {
        packLine.text = `${packLine.text}, ${rendered.text}`;
        continue;
      }
      packLine = rendered;
    }

    const last = written[written.length - 1];
    if (
      rendered.tone === "journey" &&
      last !== undefined &&
      last.tone === "journey" &&
      rendered.text === repeatOf
    ) {
      repeats += 1;
      last.text = `${repeatOf} (×${repeats})`;
      continue;
    }

    written.push(rendered);
    repeatOf = rendered.tone === "journey" ? rendered.text : null;
    repeats = 1;
  }
  return foldTime(events, written);
}

/**
 * Find the weather lines that only go round in a circle.
 *
 * On a long road the sky can close over, break up and close over again in
 * one step, and said line by line that is the same sentences twice over. A
 * sky that comes back to a condition it already had in this step says
 * nothing of the way round: the latest line for that condition stands (its
 * words and intensity are current), and the loop before it is left unsaid. Where the sky ended up is still where the
 * last line says it did. The same rule as `_weather_loops` in
 * `mace/cli/play.py`.
 *
 * @returns the indices of the `weather.changed` events to leave unsaid.
 */
export function weatherLoops(events: GameEvent[]): Set<number> {
  const kept: Array<{ index: number; condition: string }> = [];
  const dropped = new Set<number>();
  events.forEach((event, index) => {
    if (!isKind(event, "weather.changed")) return;
    const seen = kept.findIndex((one) => one.condition === event.condition);
    if (seen >= 0) {
      for (const one of kept.splice(seen)) dropped.add(one.index);
    }
    kept.push({ index, condition: event.condition });
  });
  return dropped;
}

/**
 * Say that time passed, and fold the weather it ran through.
 *
 * A rest or a long scene runs the weather tick by tick, and printed line by
 * line ("the sky closes over... the rain sets in...") that reads as nonsense
 * with no sign that hours went by. So a skip becomes one quiet marker, then
 * only where the weather ended up. A journey keeps its weather, which is part
 * of the road, and just closes with the marker. One tick is the ordinary
 * rhythm of play and says nothing.
 *
 * Presentation only: the engine's events, and their order, are untouched.
 */
function foldTime(events: GameEvent[], written: Line[]): Line[] {
  const stamp = events.find(
    (event): event is TimePassed =>
      event.kind === "world.time" && Number(event.elapsed) >= TIME_SKIP_TICKS,
  );
  if (stamp === undefined) return written;
  const road = events.some((event) => event.kind === "travel.leg");
  const marker = line("time", timeMarker(stamp, road));
  if (road) return [...written, marker];
  const weather = written.filter((one) => one.tone === "weather");
  if (weather.length === 0) return [...written, marker];
  const last = weather[weather.length - 1];
  const first = written.indexOf(weather[0] as Line);
  const out: Line[] = [];
  written.forEach((one, at) => {
    if (at === first) out.push(marker);
    if (one.tone !== "weather" || one === last) out.push(one);
  });
  return out;
}

/** The last standing line in a frame, if it carried one. */
export function statusOf(events: GameEvent[]) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event !== undefined && isKind(event, "world.status")) return event;
  }
  return null;
}

/** The tell a frame ended on, if a fight is waiting on an answer. */
export function tellOf(events: GameEvent[]) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event !== undefined && isKind(event, "combat.tell")) return event;
  }
  return null;
}

/** The responses a frame ended on, if it offered any. */
export function responsesOf(events: GameEvent[]) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event !== undefined && isKind(event, "combat.responses")) return event;
  }
  return null;
}

/** The fight a frame started, if it started one. */
export function fightOf(events: GameEvent[]) {
  for (const event of events) {
    if (isKind(event, "combat.begin")) return event;
  }
  return null;
}

/**
 * The last exchange a frame resolved, if it resolved one.
 *
 * The fight panel shows it as the result beat between one tell and the next,
 * so the outcome of an answer lands where the player is already looking.
 */
export function resolvedOf(events: GameEvent[]) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event !== undefined && isKind(event, "combat.resolve")) return event;
  }
  return null;
}

/** Whether a frame ended a fight. */
export function fightEnded(events: GameEvent[]): boolean {
  return events.some((event) => event.kind === "combat.end");
}

/** The menu a frame ended on, if it offered one. */
export function menuOf(events: GameEvent[]) {
  for (let index = events.length - 1; index >= 0; index -= 1) {
    const event = events[index];
    if (event !== undefined && isKind(event, "choices")) return event.options;
  }
  return null;
}
