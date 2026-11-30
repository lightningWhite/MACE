/**
 * Keeping the save, because the server does not.
 *
 * [ADR-0009](../../docs/decisions/0009-the-save-is-the-durability.md): the
 * service holds sessions in one process's memory and the client's save file
 * is the only durability. That is a decision with a consequence, and this is
 * the consequence — a client that treated the session id as the playthrough
 * would lose the game on a restart.
 *
 * So the save is fetched after every action and written here. It is a few
 * hundred bytes of JSON: packs and versions, the seed, who the player is, and
 * everything they did. Every game has a slot of its own.
 */

import type { SaveRecord } from "./protocol";
import type { Line } from "./transcript";

/** The one slot every bundled game used to share. Migrated on first read. */
const LEGACY = "mace.save";
/** Where a bundled game's save lives: one slot per game id. */
const GAME = "mace.game.save:";
const MEMORY = "mace.game.memory:";
const GLANCE = "mace.game.glance:";

/**
 * Where a save lives. Each game MACE ships has a slot of its own, keyed by
 * its id, so a player can be halfway through one, show someone another, and
 * come back. A game played from somebody's repo is keyed by where it came
 * from (`GameLink.key`), so it can never be offered as "carry on" for a
 * different game, nor overwrite one.
 */
function keys(
  pack: string,
  source?: string,
): { save: string; memory: string; glance: string } {
  if (source !== undefined) {
    const base = `${LEGACY}:${source}`;
    return { save: base, memory: `${base}:memory`, glance: `${base}:glance` };
  }
  return { save: GAME + pack, memory: MEMORY + pack, glance: GLANCE + pack };
}

/**
 * Where a game had got to, kept beside its save so the games list can say
 * so without replaying anything.
 */
export interface Glance {
  day: number;
  place: string;
  finished: boolean;
}

/** A bundled game's kept playthrough, as the games list reads it. */
export interface SavedGame {
  save: SaveRecord;
  glance: Glance | null;
}

/**
 * Move the old single save into its game's slot.
 *
 * Before per-game slots every bundled game shared `mace.save` (and
 * `mace.save:memory`). The first read after the change files that save under
 * the game it belongs to, so nobody loses a playthrough. Idempotent, and
 * never overwrites a slot that already has a save.
 */
export function migrate(): void {
  try {
    const stored = window.localStorage.getItem(LEGACY);
    if (stored === null) return;
    const save = JSON.parse(stored) as SaveRecord;
    if (typeof save?.pack === "string") {
      const to = keys(save.pack);
      if (window.localStorage.getItem(to.save) === null) {
        window.localStorage.setItem(to.save, stored);
        const memory = window.localStorage.getItem(`${LEGACY}:memory`);
        if (memory !== null) window.localStorage.setItem(to.memory, memory);
      }
    }
    window.localStorage.removeItem(`${LEGACY}:memory`);
    window.localStorage.removeItem(LEGACY);
  } catch {
    // Unreadable storage, or a save that is not one: leave it be.
  }
}

/**
 * Put the playthrough somewhere it survives a reload.
 *
 * @param save - the save.
 * @param source - a linked game's slot; see `keys`.
 * @param glance - where the game had got to, for the games list.
 */
export function keep(save: SaveRecord, source?: string, glance?: Glance): void {
  try {
    const where = keys(save.pack, source);
    window.localStorage.setItem(where.save, JSON.stringify(save));
    if (glance !== undefined) {
      window.localStorage.setItem(where.glance, JSON.stringify(glance));
    }
  } catch {
    // A private window, or storage that is full. Losing the save is a worse
    // game, not a broken one, and there is nothing useful to say about it
    // in the middle of a playthrough.
  }
}

/** The playthrough of one game this browser kept, if it kept one. */
export function kept(pack: string, source?: string): SaveRecord | null {
  migrate();
  try {
    const stored = window.localStorage.getItem(keys(pack, source).save);
    if (stored === null) return null;
    const save = JSON.parse(stored) as SaveRecord;
    return typeof save.pack === "string" ? save : null;
  } catch {
    return null;
  }
}

/** Where one game had got to, if it was recorded. */
export function glanceOf(pack: string, source?: string): Glance | null {
  try {
    const stored = window.localStorage.getItem(keys(pack, source).glance);
    if (stored === null) return null;
    const glance = JSON.parse(stored) as Glance;
    return typeof glance?.day === "number" && typeof glance.place === "string"
      ? { day: glance.day, place: glance.place, finished: glance.finished === true }
      : null;
  } catch {
    return null;
  }
}

/**
 * Every bundled game this browser holds a save for, by game id.
 *
 * @returns the saves, keyed by pack id.
 */
export function allKept(): Record<string, SavedGame> {
  migrate();
  const found: Record<string, SavedGame> = {};
  try {
    for (let at = 0; at < window.localStorage.length; at += 1) {
      const key = window.localStorage.key(at);
      if (key === null || !key.startsWith(GAME)) continue;
      const pack = key.slice(GAME.length);
      const save = kept(pack);
      if (save !== null) found[pack] = { save, glance: glanceOf(pack) };
    }
  } catch {
    // Storage that cannot be listed has nothing to list.
  }
  return found;
}

/** The most transcript lines kept beside a save. */
export const MEMORY_LINES = 500;

/** What is stored beside a save: the story so far, as the player read it. */
interface Memory {
  /** How many actions the save had when these lines were kept. */
  actions: number;
  lines: Array<Pick<Line, "tone" | "text">>;
}

/**
 * Keep the story so far beside the save.
 *
 * A resume replays the action log in silence and hands back only the last
 * step, so the transcript the player built up (the "Memory" drawer) has no
 * other way back. It is presentation, not state: the client's own record of
 * what it showed, kept on the device like the save itself, and per game like
 * the save.
 *
 * @param lines - everything before the current step, oldest first.
 * @param actions - the save's action count, so a resume only takes lines
 *   that end where the save does.
 * @param pack - the game's id.
 * @param source - a linked game's slot; see `keys`.
 */
export function keepMemory(
  lines: Line[],
  actions: number,
  pack: string,
  source?: string,
): void {
  const memory: Memory = {
    actions,
    lines: lines.slice(-MEMORY_LINES).map(({ tone, text }) => ({ tone, text })),
  };
  try {
    window.localStorage.setItem(keys(pack, source).memory, JSON.stringify(memory));
  } catch {
    // As for the save: a worse game without it, not a broken one.
  }
}

/**
 * The story so far for a save, if what was kept ends where the save does.
 *
 * @param pack - the game's id.
 * @param actions - the save's action count.
 * @param source - a linked game's slot.
 * @returns the lines, oldest first, or null.
 */
export function keptMemory(
  pack: string,
  actions: number,
  source?: string,
): Array<Pick<Line, "tone" | "text">> | null {
  migrate();
  try {
    const stored = window.localStorage.getItem(keys(pack, source).memory);
    if (stored === null) return null;
    const memory = JSON.parse(stored) as Memory;
    if (memory.actions !== actions || !Array.isArray(memory.lines)) return null;
    return memory.lines.filter(
      (one) => typeof one?.text === "string" && typeof one?.tone === "string",
    );
  } catch {
    return null;
  }
}

/** Forget one game's save: a new game, or one the service would no longer replay. */
export function forget(pack: string, source?: string): void {
  try {
    const where = keys(pack, source);
    window.localStorage.removeItem(where.memory);
    window.localStorage.removeItem(where.glance);
    window.localStorage.removeItem(where.save);
  } catch {
    // Nothing to do about it, and nothing depends on it having worked.
  }
}

/** Hand the player the save as a file they own. */
export function download(save: SaveRecord): void {
  const blob = new Blob([JSON.stringify(save, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${save.pack}.mace.json`;
  link.click();
  URL.revokeObjectURL(url);
}
