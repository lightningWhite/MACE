/**
 * Save to GitHub by itself, a little after the author saves in the wizard.
 *
 * The wizard's Save still writes to this browser, and nothing else changes:
 * each Save just bumps a counter, and this hook turns the counter into one
 * push after a quiet period. Quick successive saves coalesce into one push.
 * It pushes what is *saved* (the project as on disk), never what is still
 * being typed.
 *
 * The rules that keep it from doing harm:
 *
 * - It never overwrites. A push that finds GitHub has moved on is the same
 *   refusal as the Save to GitHub button, and auto-save then stops (it is
 *   "waiting") until the author has brought the other changes in.
 * - It does not push while changes made outside the wizard are waiting for
 *   review, or while an object changed both here and there is unanswered.
 * - Offline, it queues, and goes when the browser says it is back.
 * - A failure (not the refusal) leaves the push queued for the next save or
 *   the next time the browser comes back online; it never retries in a loop.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { TokenError } from "./client";
import { Stale } from "./sync";

/** The quiet period after the last save before pushing. */
export const QUIET_MS = 20_000;
/** How long after coming back online before the queued push goes. */
export const BACK_ONLINE_MS = 2_000;

const SETTING = "mace.github.autosave";

/** The per-device setting. On unless the author turned it off. */
export function readAutoSaveSetting(): boolean {
  try {
    return localStorage.getItem(SETTING) !== "off";
  } catch {
    return true;
  }
}

export function writeAutoSaveSetting(on: boolean): void {
  try {
    localStorage.setItem(SETTING, on ? "on" : "off");
  } catch {
    // Not remembered: it is on again next visit.
  }
}

export type AutoSaveStatus =
  | { kind: "idle" }
  | { kind: "pending" }
  | { kind: "saving" }
  | { kind: "saved"; at: number }
  | { kind: "waiting" }
  | { kind: "offline" }
  | { kind: "blocked" }
  | { kind: "failed" };

interface Options {
  /** Signed in, a game open and already on GitHub, and the setting on. */
  active: boolean;
  /** Bumped by the studio on every successful wizard Save. */
  saves: number;
  /** Changes from outside, or a clash, are waiting for the author. */
  blocked: boolean;
  /** Put the saved project on GitHub; throws what `save` throws. */
  push: () => Promise<void>;
  /** Whether GitHub has moved on from what this device last saw. */
  check: () => Promise<boolean>;
  /** The token stopped working. */
  onToken: () => void;
  /** Identifies the open game, so a different one is checked afresh. */
  game: string | null;
}

export interface AutoSave {
  status: AutoSaveStatus;
  /** Stop auto-saving: GitHub has newer changes. */
  hold: () => void;
  /** GitHub's changes are in (or the author chose); resume. */
  release: () => void;
  /** A save to GitHub just worked by hand. */
  saved: () => void;
}

function online(): boolean {
  return typeof navigator === "undefined" || navigator.onLine !== false;
}

/** Drive auto-save; see the module comment for what it will and will not do. */
export function useAutoSave(options: Options): AutoSave {
  const [phase, setPhase] = useState<"idle" | "pending" | "saving" | "saved" | "waiting" | "offline" | "failed">(
    "idle",
  );
  const [savedAt, setSavedAt] = useState<number | null>(null);

  const latest = useRef(options);
  latest.current = options;
  const queued = useRef(false);
  const running = useRef(false);
  const held = useRef(false);
  /** A save came in while a push was running. */
  const again = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const lastSaves = useRef(options.saves);

  const clear = () => {
    if (timer.current !== null) clearTimeout(timer.current);
    timer.current = null;
  };

  const attempt = useRef<() => Promise<void>>(async () => undefined);
  const schedule = useCallback((ms: number) => {
    clear();
    timer.current = setTimeout(() => void attempt.current(), ms);
  }, []);

  attempt.current = async () => {
    timer.current = null;
    const now = latest.current;
    if (!queued.current || !now.active || held.current || now.blocked) return;
    if (!online()) {
      setPhase("offline");
      return;
    }
    if (running.current) return; // its `finally` looks again
    running.current = true;
    queued.current = false;
    setPhase("saving");
    try {
      await now.push();
      setSavedAt(Date.now());
      setPhase(again.current ? "pending" : "saved");
    } catch (error) {
      queued.current = true;
      if (error instanceof TokenError) {
        queued.current = false;
        setPhase("idle");
        now.onToken();
      } else if (error instanceof Stale) {
        held.current = true;
        setPhase("waiting");
      } else {
        setPhase(online() ? "failed" : "offline");
      }
    } finally {
      running.current = false;
      if (again.current) {
        // A save came in while this push ran: go again after another quiet period.
        again.current = false;
        queued.current = true;
        if (!held.current && latest.current.active) schedule(QUIET_MS);
      }
    }
  };

  // A wizard Save: queue a push, and wait for things to go quiet.
  useEffect(() => {
    if (options.saves === lastSaves.current) return;
    lastSaves.current = options.saves;
    if (!options.active) return;
    queued.current = true;
    if (running.current) {
      again.current = true;
      queued.current = false;
      return;
    }
    if (held.current) return;
    setPhase(online() ? "pending" : "offline");
    schedule(QUIET_MS);
  }, [options.saves, options.active, schedule]);

  // The author's changes to review were dealt with: whatever was waiting can go.
  useEffect(() => {
    if (!options.blocked && queued.current && options.active && !held.current) schedule(QUIET_MS);
  }, [options.blocked, options.active, schedule]);

  // A different game: start clean.
  useEffect(() => {
    held.current = false;
    queued.current = false;
    clear();
    setPhase("idle");
    setSavedAt(null);
  }, [options.game]);

  // Switched off (or signed out): drop what was waiting. When it comes on
  // because the author's first manual save put the game on GitHub, keep the
  // "saved" they were just told.
  useEffect(() => {
    if (options.active) return;
    held.current = false;
    queued.current = false;
    clear();
    setPhase("idle");
  }, [options.active]);

  // On open: has GitHub moved? A cheap look, never a pull.
  useEffect(() => {
    if (!options.active || !online()) return;
    let live = true;
    void (async () => {
      try {
        if (await latest.current.check()) {
          if (!live) return;
          held.current = true;
          setPhase("waiting");
        }
      } catch (error) {
        if (error instanceof TokenError && live) latest.current.onToken();
        // Anything else: a look that failed is not news.
      }
    })();
    return () => {
      live = false;
    };
  }, [options.game, options.active]);

  // Offline and back.
  useEffect(() => {
    const back = () => {
      if (!latest.current.active) return;
      void (async () => {
        try {
          if (!held.current && (await latest.current.check())) {
            held.current = true;
            setPhase("waiting");
            return;
          }
        } catch (error) {
          if (error instanceof TokenError) latest.current.onToken();
        }
        if (queued.current && !held.current) schedule(BACK_ONLINE_MS);
        else setPhase((was) => (was === "offline" ? (queued.current ? "pending" : "idle") : was));
      })();
    };
    const gone = () => {
      if (queued.current) setPhase("offline");
    };
    window.addEventListener("online", back);
    window.addEventListener("offline", gone);
    return () => {
      window.removeEventListener("online", back);
      window.removeEventListener("offline", gone);
    };
  }, [schedule]);

  useEffect(() => clear, []);

  const hold = useCallback(() => {
    held.current = true;
    clear();
    setPhase("waiting");
  }, []);
  const release = useCallback(() => {
    held.current = false;
    setPhase(queued.current ? "pending" : "idle");
    if (queued.current) schedule(QUIET_MS);
  }, [schedule]);
  const saved = useCallback(() => {
    held.current = false;
    queued.current = false;
    clear();
    setSavedAt(Date.now());
    setPhase("saved");
  }, []);

  let status: AutoSaveStatus;
  if (phase === "saved") status = { kind: "saved", at: savedAt ?? Date.now() };
  else if (options.blocked && queued.current && phase !== "waiting") status = { kind: "blocked" };
  else if (phase === "idle" && savedAt !== null) status = { kind: "saved", at: savedAt };
  else status = { kind: phase };
  return { status, hold, release, saved };
}

/** "just now", "2 min ago", "3 h ago". */
export function ago(then: number, now: number): string {
  const minutes = Math.floor(Math.max(0, now - then) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  return hours < 24 ? `${hours} h ago` : `${Math.floor(hours / 24)} d ago`;
}

/** What the status line says. */
export function statusText(status: AutoSaveStatus, now: number): string {
  switch (status.kind) {
    case "idle":
      return "Auto-save is on. Your next save here also goes to GitHub.";
    case "pending":
      return "Changes saved here will go to GitHub in a moment.";
    case "saving":
      return "Saving to GitHub…";
    case "saved":
      return `Saved to GitHub ${ago(status.at, now)}`;
    case "waiting":
      return "Waiting for you: GitHub has newer changes";
    case "offline":
      return "Offline — will save to GitHub when you're back";
    case "blocked":
      return "Waiting for you: changes from outside need your review first";
    case "failed":
      return "Could not reach GitHub — will try again with your next save";
  }
}
