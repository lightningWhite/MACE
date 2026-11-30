/**
 * What just happened, shown where the player is already looking.
 *
 * Between one tell and the next the fight panel holds for a moment and says
 * how the last answer went: the read, the damage both ways, and — on the
 * clock — where the answer landed against the instant the engine rewards.
 * Before this, the outcome was written to the transcript in another part of
 * the screen at the same moment the next tell took the panel, so a player
 * learned nothing from an exchange they had just lived through.
 *
 * The beat is fair by construction. No window is open during it: the next
 * one opens when the next tell is actually shown (see `Combat.tsx`, the same
 * move the fresh-fight gate makes), so lingering here buys nothing and
 * skipping it costs nothing.
 */

import { useEffect, useRef, useState } from "react";

import type { CombatResolved, CombatTell, Counter } from "../protocol";
import { amount, opened, RESULTS, tiredFor, timing } from "../transcript";
import { IDEAL, OPENS } from "./TimingBar";

/** How long the beat holds after a good read, and after a bad one — a miss
 * has more to take in (what it was, and what beats it). */
export const BEAT_MS = { read: 1400, misread: 2600 } as const;

/**
 * The exchange in a sentence, minus what the headline already said.
 *
 * Same words as the transcript's line for it (`exchange` in transcript.ts),
 * rearranged so the card reads headline → why → numbers rather than saying
 * "Clean counter" twice.
 */
function said(event: CombatResolved, label: string, had: number | null): string {
  if (event.opening) return opened(event);
  if (event.staggered) {
    // The read and the timing did not matter, and the player should hear it.
    const parts = [
      `${tiredFor(event, had)}. The answer failed whatever your timing. Recover to catch your breath.`,
    ];
    if (event.damageTaken) parts.push(`You take ${amount(event.damageTaken)}.`);
    if (event.feint) parts.push("It was a feint.");
    return parts.join(" ");
  }
  const parts =
    event.read === "correct"
      ? [`You read it, ${timing(event.precision)}.`]
      : [`You chose ${label}. ${RESULTS[event.result] ?? event.result}, ${timing(event.precision)}.`];
  if (event.damageTaken) parts.push(`You take ${amount(event.damageTaken)}.`);
  if (event.damageDealt) {
    const hit = event.critical ? "Critical opening" : "Your opening lands";
    parts.push(`${hit} for ${amount(event.damageDealt)}.`);
  }
  if (event.feint && event.read !== "correct") parts.push("It was a feint.");
  return parts.join(" ");
}

/** Where an answer landed, in words, from the fraction of the window used. */
export function landed(at: number): string {
  if (at >= 1) return "too late — the window had run out";
  if (at < OPENS) return "far too early";
  const off = at - IDEAL;
  if (Math.abs(off) <= 0.04) return "right on perfect";
  return off < 0 ? "just early of perfect" : "just late of perfect";
}

export function ResultBeat({
  resolved,
  answered,
  label,
  had = null,
  pressedAt,
  matrix,
  holdMs,
  onDone,
}: {
  resolved: CombatResolved;
  /** The tell that was answered, if the panel saw it. */
  answered: CombatTell | null;
  /** The answer's label as the player saw it on its button. */
  label: string;
  /** What the player had to spend when they answered, if the panel saw it. */
  had?: number | null;
  /** Fraction of the window used when the answer went in; null off the clock. */
  pressedAt: number | null;
  matrix: Counter[];
  holdMs: number;
  onDone: () => void;
}) {
  // An opening is never a misread: nothing was asked of the player's read.
  const good = resolved.read === "correct" || resolved.opening;
  const [started] = useState(() => performance.now());
  const [left, setLeft] = useState(holdMs);
  const done = useRef(false);

  useEffect(() => {
    let frame = 0;
    const tick = () => {
      const remaining = holdMs - (performance.now() - started);
      setLeft(Math.max(0, remaining));
      if (remaining <= 0) {
        if (!done.current) {
          done.current = true;
          onDone();
        }
        return;
      }
      frame = window.requestAnimationFrame(tick);
    };
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [holdMs, started, onDone]);

  const skip = () => {
    if (done.current) return;
    done.current = true;
    onDone();
  };

  // Space or Enter skips, as a tap does. Answer keys do nothing here: the
  // player has not seen the next tell yet, so a keypress now cannot be an
  // answer to it.
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => {
      if (event.key === " " || event.key === "Enter") {
        event.preventDefault();
        skip();
      }
    };
    window.addEventListener("keydown", pressed);
    return () => window.removeEventListener("keydown", pressed);
  });

  // What the move was is only said when the tell itself said it. A vague
  // tell stays vague afterwards too: the terminal reveals nothing more, and
  // a browser that did would be the easier game.
  const type = answered !== null && answered.type !== "" ? answered.type : null;
  const counters =
    type === null ? null : (matrix.find((row) => row.type === type)?.beatenBy ?? null);
  const headline = resolved.opening
    ? resolved.response === "press"
      ? "Pressed the attack"
      : "Caught your breath"
    : good
      ? (RESULTS[resolved.result] ?? resolved.result)
      : resolved.staggered
      ? "Too tired"
      : "Misread";

  return (
    <div className={good ? "beat beat-good" : "beat beat-bad"} role="status" aria-live="assertive">
      <div className="beat-card">
        <p className="beat-headline">{headline}</p>
        <p className="beat-said">{said(resolved, label, had)}</p>
        <dl className="beat-numbers">
          <div>
            <dt>dealt</dt>
            <dd className={resolved.damageDealt > 0 ? "beat-dealt" : undefined}>
              {amount(resolved.damageDealt)}
            </dd>
          </div>
          <div>
            <dt>taken</dt>
            <dd className={resolved.damageTaken > 0 ? "beat-taken" : undefined}>
              {amount(resolved.damageTaken)}
            </dd>
          </div>
          {!resolved.opening && (
            <div>
              <dt>timing</dt>
              <dd>{Math.round(resolved.precision * 100)}%</dd>
            </div>
          )}
        </dl>
      </div>

      {pressedAt !== null && !resolved.staggered && (
        <div className="beat-timing">
          <div className="timing" aria-hidden="true">
            <div
              className="timing-sweet"
              style={{
                insetInlineStart: `${OPENS * 100}%`,
                inlineSize: `${(1 - OPENS) * 100}%`,
                background: `linear-gradient(to right,
                  color-mix(in srgb, var(--warm) 6%, transparent) 0%,
                  color-mix(in srgb, var(--warm) 55%, transparent) 66%,
                  color-mix(in srgb, var(--warm) 25%, transparent) 100%)`,
              }}
            />
            <div className="timing-ideal" style={{ insetInlineStart: `${IDEAL * 100}%` }} />
            <div
              className="timing-pressed"
              style={{ insetInlineStart: `${Math.min(1, pressedAt) * 100}%` }}
            />
          </div>
          <p className="beat-landed">You answered {landed(pressedAt)}.</p>
        </div>
      )}

      {!good && !resolved.staggered && type !== null && counters !== null && (
        <p className="beat-lesson">
          That was {/^[aeiou]/i.test(type) ? "an" : "a"} <strong>{type}</strong> —{" "}
          {counters.length > 0 ? (
            <>
              beaten by{" "}
              {counters.map((one, index) => (
                <span key={one}>
                  {index > 0 && " or "}
                  <strong className="beat-answer">{one}</strong>
                </span>
              ))}
            </>
          ) : (
            "nothing you have beats it"
          )}
          .
        </p>
      )}

      <button type="button" className="beat-skip" onClick={skip}>
        <span className="beat-skip-row">
          <span>Breather — next move in {Math.ceil(left / 1000)}s</span>
          <span className="beat-skip-go">tap to go now</span>
        </span>
        <span className="beat-progress" aria-hidden="true">
          <span style={{ inlineSize: `${(1 - left / holdMs) * 100}%` }} />
        </span>
        <span className="beat-note">
          No clock is running. Your window opens when the next attack appears.
        </span>
      </button>
    </div>
  );
}
