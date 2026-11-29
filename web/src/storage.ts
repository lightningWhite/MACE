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
 * everything they did.
 */

import type { SaveRecord } from "./protocol";
import type { Line } from "./transcript";

const KEY = "mace.save";

/**
 * Where a save lives. The games MACE ships share one slot, as they always
 * have; a game played from somebody's repo gets a slot of its own, keyed by
 * where it came from (`GameLink.key`), so it can never be offered as "carry
 * on" for a different game, nor overwrite one.
 */
function slot(source?: string): string {
  return source === undefined ? KEY : `${KEY}:${source}`;
}

/** Put the playthrough somewhere it survives a reload. */
export function keep(save: SaveRecord, source?: string): void {
  try {
    window.localStorage.setItem(slot(source), JSON.stringify(save));
  } catch {
    // A private window, or storage that is full. Losing the save is a worse
    // game, not a broken one, and there is nothing useful to say about it
    // in the middle of a playthrough.
  }
}

/** The playthrough this browser was last in, if it kept one. */
export function kept(source?: string): SaveRecord | null {
  try {
    const stored = window.localStorage.getItem(slot(source));
    if (stored === null) return null;
    const save = JSON.parse(stored) as SaveRecord;
    return typeof save.pack === "string" ? save : null;
  } catch {
    return null;
  }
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
 * what it showed, kept on the device like the save itself.
 *
 * @param lines - everything before the current step, oldest first.
 * @param actions - the save's action count, so a resume only takes lines
 *   that end where the save does.
 * @param source - the save's slot; see `keep`.
 */
export function keepMemory(lines: Line[], actions: number, source?: string): void {
  const memory: Memory = {
    actions,
    lines: lines.slice(-MEMORY_LINES).map(({ tone, text }) => ({ tone, text })),
  };
  try {
    window.localStorage.setItem(`${slot(source)}:memory`, JSON.stringify(memory));
  } catch {
    // As for the save: a worse game without it, not a broken one.
  }
}

/**
 * The story so far for a save, if what was kept ends where the save does.
 *
 * @param actions - the save's action count.
 * @param source - the save's slot.
 * @returns the lines, oldest first, or null.
 */
export function keptMemory(
  actions: number,
  source?: string,
): Array<Pick<Line, "tone" | "text">> | null {
  try {
    const stored = window.localStorage.getItem(`${slot(source)}:memory`);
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

/** Forget it — a new game, or one the service would no longer replay. */
export function forget(source?: string): void {
  try {
    window.localStorage.removeItem(`${slot(source)}:memory`);
    window.localStorage.removeItem(slot(source));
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
