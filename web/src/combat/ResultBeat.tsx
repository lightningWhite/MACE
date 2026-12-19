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
 * The beat waits for the player: it stays until they press Continue (or
 * Enter, or Space), in every mode, so a result is never lost to a timer.
 * It is fair by construction. No window is open during it: the next one
 * opens when the next tell is actually shown (see `Combat.tsx`, the same
 * move the fresh-fight gate makes), so reading here costs nothing.
 */

import { useEffect, useRef } from "react";

import type { CombatResolved, CombatTell, Counter } from "../protocol";
import { amount, opened, RESULTS, tiredFor, timing } from "../transcript";
import { IDEAL, OPENS } from "./TimingBar";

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
  onDone: () => void;
}) {
  // An opening is never a misread: nothing was asked of the player's read.
  const good = resolved.read === "correct" || resolved.opening;
  const done = useRef(false);

  const proceed = () => {
    if (done.current) return;
    done.current = true;
    onDone();
  };

  // Enter or Space continues, wherever focus is — the button is focused on
  // arrival, but a click elsewhere on the page must not strand the player.
  // `proceed` is once-only, so a key that also clicks the focused button
  // cannot pass two beats. Answer keys do nothing here: the player has not
  // seen the next tell yet, so a keypress now cannot be an answer to it.
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key !== " " && event.key !== "Enter") return;
      // Prevented even when held down, so a key held from the answer cannot
      // click the newly focused Continue by its native activation.
      event.preventDefault();
      if (event.repeat) return;
      proceed();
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

      <button type="button" className="primary beat-continue" onClick={proceed} autoFocus>
        Continue
      </button>
      <p className="beat-note">
        No clock is running. Your window opens when the next attack appears.
      </p>
    </div>
  );
}
