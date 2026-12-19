/**
 * The fight.
 *
 * It takes over the narrative pane, as docs/10 asks: the tell in words and
 * prominently, because this is a text game and the tell is prose; the window
 * draining beside it; the answers as buttons; and the two resources being
 * managed always visible.
 *
 * The one rule this file has to hold is fairness across front-ends. The
 * terminal spends the window on a wrong key as readily as on a right one —
 * "a terminal that quietly gave the time back would be a kinder window than
 * the browser's, which is the one thing a second front-end must never be" —
 * so the browser does the same. A window that runs out unanswered sends
 * `recover` with the time that actually went by, which is a deliberate choice
 * to take the hit, and is what the terminal sends too.
 *
 * Pause is a deliberate `recover`, the same blow-taking choice an expired
 * window makes, and then the fight holds on a screen of its own until the
 * player resumes: the next tell is not shown and no clock runs. Costing the
 * blow is what keeps pausing from being a way to win a reflex fight in one
 * front-end that another could not match (docs/10-clients-and-interface.md).
 *
 * In `tactical` mode there is no clock at all: no bar, no elapsed time, and
 * the engine gives the answer its untimed precision. Everything else is
 * identical, which is the whole accessibility argument for the mode.
 *
 * An enemy that runs out of breath stops swinging, and the player is given
 * the beat (`tell.opening`): a banner and two buttons, press the attack or
 * catch your breath, with no clock in any mode. It is a decision, not a
 * reflex, so there is no bar, no footwork and no pause.
 */

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

import type {
  Action,
  CombatBegan,
  CombatResolved,
  CombatRouted,
  CombatTell,
  Counter,
  Foe,
  Gauge,
  ResponsesOffered,
} from "../protocol";
import { amount, routLine } from "../transcript";
import { HowToPlay } from "../panels/HowToPlay";
import { Foes } from "./Intro";
import { keysFor } from "./keys";
import { RangeBar } from "./RangeBar";
import { ResultBeat } from "./ResultBeat";
import { TimingBar } from "./TimingBar";

/** Feet per press — clamped server-side by the mover's own speed regardless
 * of what's requested, so this only needs to be a reasonable step. */
export const MOVE_STEP = 1;

export interface Fight {
  began: CombatBegan;
  tell: CombatTell;
  responses: ResponsesOffered;
  /** `performance.now()` when this tell arrived. */
  openedAt: number;
  /**
   * `game.rules.vitalPool`, running, for everyone in the fight — keyed by
   * actor. Seeded from `began.combatants` and kept current by `stat.changed`
   * events the caller folds in as they arrive.
   */
  vitals: Record<string, Gauge>;
  /**
   * The exchange the frame carrying this tell resolved — the outcome of the
   * player's last answer — and the tell that answer was to. Absent on a
   * fight's first tell. The panel shows them as the result beat.
   */
  last?: CombatResolved | null;
  lastTell?: CombatTell | null;
  /** What the player had to spend when they gave that answer. */
  lastHad?: number | null;
  /** Foes that have broken and left the fight, by actor. */
  fled?: string[];
  /** The routs this frame announced, for the line shown in the fight. */
  routs?: CombatRouted[];
}

/** Below this share of the pool, the begin gate says so (before a fight). */
export const WINDED_SHARE = 0.3;

/**
 * How spent the player is, for the meter and the Recover button.
 *
 * `winded` is as soon as any answer is out of reach — the moment a button
 * reads "too tired", the meter says so too. `exhausted` is when none can be
 * afforded at all. Read off the engine's own costs, so it never disagrees with
 * which buttons are marked.
 */
export function tiredness(offered: ResponsesOffered): "fresh" | "winded" | "exhausted" {
  const costs = offered.options.map((one) => one.cost).filter((cost) => cost > 0);
  if (offered.stamina <= 0 || (costs.length > 0 && offered.stamina < Math.min(...costs))) {
    return "exhausted";
  }
  return costs.length > 0 && offered.stamina < Math.max(...costs) ? "winded" : "fresh";
}

/** A pool as a fraction of its cap, clamped for drawing. */
function share(gauge: Gauge): number {
  const cap = gauge.maximum ?? gauge.value;
  return cap > 0 ? Math.max(0, Math.min(1, gauge.value / cap)) : 0;
}

/**
 * One side of the fight, as a card: whose it is, the vital pool as a number
 * *and* a bar, and whatever else belongs to that side — stamina for the
 * player, what they have learned about it for a foe.
 *
 * The number is the point. A bar alone answers "roughly how hurt", and a
 * player deciding whether one more wrong read will drop them needs "how many
 * hitpoints", at the top of the screen, without hunting for it.
 */
function Side({
  who,
  label,
  gauge,
  tone,
  hit = 0,
  wind,
  fled = false,
  children,
}: {
  who: string;
  /** The meter's accessible name. */
  label: string;
  gauge: Gauge;
  tone: "self" | "foe";
  /** Damage this side just took, shown as a chip during the result beat. */
  hit?: number;
  /** How this side's wind is holding up, for a foe: shown beside its name. */
  wind?: Foe | undefined;
  /** This foe has broken and left the fight. */
  fled?: boolean;
  children?: ReactNode;
}) {
  const cap = gauge.maximum ?? gauge.value;
  return (
    <li
      className={`side side-${tone}${hit > 0 ? " side-hit" : ""}${fled ? " side-fled" : ""}`}
    >
      {hit > 0 && (
        <span className="side-chip" aria-label={`${who} took ${Math.round(hit * 10) / 10}`}>
          −{Math.round(hit * 10) / 10}
        </span>
      )}
      <div className="side-head">
        <span className="side-who">
          {who}
          {fled && <span className="side-wind side-wind-fled">fled</span>}
          {!fled && wind?.winded === true && <span className="side-wind side-wind-out">winded</span>}
          {!fled && wind?.winded !== true && wind?.tired === true && (
            <span className="side-wind side-wind-tired">tiring</span>
          )}
        </span>
        <span className="side-count">
          {Math.round(gauge.value)}
          <span className="dim"> / {Math.round(cap)}</span>
        </span>
      </div>
      <div
        className={`bar bar-${tone === "self" ? "vital" : "foe"}`}
        role="meter"
        aria-label={label}
        aria-valuenow={Math.round(gauge.value)}
        aria-valuemin={0}
        aria-valuemax={Math.round(cap)}
      >
        <div className="bar-fill" style={{ inlineSize: `${share(gauge) * 100}%` }} />
      </div>
      {children}
    </li>
  );
}

/**
 * Stamina, small, under the player's own pool: it is spent every exchange,
 * so it belongs beside the pool it protects. Its cap is the character
 * sheet's, because only the projection knows what the effort pool tops out
 * at.
 */
function Stamina({
  value,
  of,
  tired,
}: {
  value: number;
  of: number | null;
  tired: "fresh" | "winded" | "exhausted";
}) {
  const filled = of !== null && of > 0 ? Math.max(0, Math.min(1, value / of)) : 0;
  return (
    <div className={tired === "fresh" ? "side-effort" : `side-effort effort-${tired}`}>
      <span>{tired === "fresh" ? "stamina" : tired}</span>
      {of !== null && (
        <div
          className="bar bar-effort"
          role="meter"
          aria-label="stamina"
          aria-valuenow={Math.round(value)}
          aria-valuemin={0}
          aria-valuemax={Math.round(of)}
        >
          <div className="bar-fill" style={{ inlineSize: `${filled * 100}%` }} />
        </div>
      )}
      <span>{Math.round(value)}</span>
    </div>
  );
}

/**
 * The move types each answer beats, read off the counter matrix backwards.
 *
 * `combat.begin`'s matrix is keyed by the foe's move type ("overhead is
 * beaten by dodge"); a player choosing a button wants it keyed the other way
 * ("dodge beats overhead"). Same facts, so it can never disagree with the
 * table, and it only names moves this foe actually has.
 */
export function beatsOf(matrix: Counter[]): Map<string, string[]> {
  const beats = new Map<string, string[]>();
  for (const row of matrix) {
    for (const answer of row.beatenBy) {
      beats.set(answer, [...(beats.get(answer) ?? []), row.type]);
    }
  }
  return beats;
}

/**
 * Answers that are not a read of the tell — giving ground, eating, taking the
 * blow on purpose. They stay a keypress away, but out of the main grid, so
 * the buttons under the thumb are the ones the tell is asking about.
 */
function isAside(response: string): boolean {
  return (
    response === "flee" ||
    response === "recover" ||
    response.startsWith("use:") ||
    response.startsWith("equip:") ||
    response.startsWith("unequip:")
  );
}

export function Combat({
  fight,
  onAnswer,
  busy,
  staminaOf,
  barSlot,
}: {
  fight: Fight;
  onAnswer: (action: Action) => void;
  busy: boolean;
  /** The cap on the effort pool, from the character sheet. */
  staminaOf: number | null;
  /**
   * Where the two pools are drawn: the page's top bar, which the fight takes
   * over so the pools stay in view while the tell and the answers fill the
   * rest. `undefined` draws them inline, at the head of the panel; `null` is
   * a slot that has not mounted yet.
   */
  barSlot?: HTMLElement | null;
}) {
  // The "what beats what" table is a disclosure, closed to begin with: each
  // answer button already says what it beats, so the table is for the player
  // who wants the whole picture, and it is the tallest thing on the screen.
  const [matrixOpen, setMatrixOpen] = useState(false);
  // Who you face: whole on the first tell, folded after the first exchange,
  // and then however the player last left it, for this fight only.
  const [foesFold, setFoesFold] = useState<{ fight: CombatBegan; open: boolean } | null>(null);
  // Paused: the player took the blow to stop the clock (see `pause`) and the
  // fight holds, showing no tell, until they resume.
  const [paused, setPaused] = useState(false);
  // The how-to-play sheet. Opening it mid-fight goes through `pause` (see
  // `showHelp`), so reading it is never free time on a running clock.
  const [help, setHelp] = useState(false);
  // Whether the pause cost a blow, for what the hold screen says.
  const [pausedBlow, setPausedBlow] = useState(false);
  // A winded enemy's opening is a decision, not a reflex: no clock runs on it
  // in any mode, so nothing below that is about the clock applies.
  const opening = fight.tell.opening;
  const timed = fight.began.mode === "reflex" && !opening;

  // A timed fight opens with the clock already draining the instant its tell
  // reaches this component — plenty of warning in a slow-paced exchange, none
  // at all for the very first tell of a fight a reader hasn't seen yet. Gate
  // just that one moment behind a click: `fight.began` is the same object
  // reference for every exchange of one fight (see `App.tsx`'s `absorb`) and
  // a fresh one for the next fight, so comparing against it needs no reset.
  // Untimed (`tactical`) fights have no clock to protect the reader from, so
  // this never applies to them.
  const [startedFight, setStartedFight] = useState<CombatBegan | null>(null);
  // Only ever the opening tell: a tell with an exchange already behind it
  // belongs to a fight the player is plainly in the middle of.
  const gated = timed && fight.began !== startedFight && !fight.last;

  // The result beat: the outcome of the last answer, held in the panel until
  // the player presses Continue, before the next tell. Keyed by
  // `fight.openedAt` — fresh for every tell — so passing one beat never
  // passes the next. `pressedAt` is where in
  // its window the last answer went in, which only this side of the wire
  // knows: the engine reports precision, not whether it was early or late.
  const [beatPassed, setBeatPassed] = useState<number | null>(null);
  const [pressedAt, setPressedAt] = useState<number | null>(null);
  const beating = fight.last !== undefined && fight.last !== null && beatPassed !== fight.openedAt;
  const held = gated || beating || paused;

  // The window opens when the player clicks past the gate above, not when
  // the tell arrived — otherwise the time spent reading it before that click
  // would silently count against the very window it was meant to protect.
  // `null` once the gate has already been passed lets `openedAt` below fall
  // straight back to `fight.openedAt`, the same clock every later exchange
  // in this fight already uses.
  const [openedOverride, setOpenedOverride] = useState<number | null>(null);
  const openedAt = openedOverride ?? fight.openedAt;

  const beginFight = useCallback(() => {
    setStartedFight(fight.began);
    setOpenedOverride(performance.now());
  }, [fight.began]);

  // The beat ends: show the tell and open its window now, exactly as the
  // gate does, so time spent reading the result never counts against it.
  const passBeat = useCallback(() => {
    setBeatPassed(fight.openedAt);
    setOpenedOverride(performance.now());
  }, [fight.openedAt]);

  // Feet closed (positive) or opened (negative) this exchange so far. Reset
  // whenever a new tell arrives — footwork doesn't carry over between
  // exchanges any more than a keypress does. Real time keeps passing while
  // this accumulates: nudging it doesn't pause `TimingBar`, so moving and
  // answering really do share one countdown (docs/07-combat.md § Range).
  const [moveBy, setMoveBy] = useState(0);
  useEffect(() => {
    setMoveBy(0);
    setOpenedOverride(null);
  }, [fight.tell.combat, fight.openedAt]);

  const nudge = useCallback(
    (by: number) => {
      if (busy || held || opening) return;
      setMoveBy((current) => current + by);
    },
    [busy, held, opening],
  );

  const answer = useCallback(
    (response: string) => {
      if (busy || held) return;
      const elapsedMs = Math.round(performance.now() - openedAt);
      setPressedAt(timed ? elapsedMs / fight.tell.windowMs : null);
      onAnswer({
        kind: "combat.input",
        response,
        ...(timed ? { elapsedMs } : {}),
        ...(moveBy && !opening ? { moveBy } : {}),
      });
    },
    [busy, held, onAnswer, timed, opening, openedAt, moveBy, fight.tell.windowMs],
  );

  // The window ran out, or the player stopped the clock — both take the blow
  // on purpose. `recover` is the answer that does that, and the engine is
  // told exactly how much of the window went by: footwork already spent
  // still counts, the same as a keypress that arrived too late still gets
  // its elapsed time recorded.
  const takeBlow = useCallback(() => {
    setPressedAt(1);
    onAnswer({
      kind: "combat.input",
      response: "recover",
      elapsedMs: fight.tell.windowMs,
      ...(moveBy ? { moveBy } : {}),
    });
  }, [onAnswer, fight.tell.windowMs, moveBy]);

  const expire = useCallback(() => {
    if (busy) return;
    takeBlow();
  }, [busy, takeBlow]);

  // Pause. With a window draining, the blow is taken first — exactly as if it
  // had run out — and the hold begins; during the result beat or a breather
  // no clock is running, so nothing is sent and the hold just begins. Either
  // way the next tell stays hidden and its window unopened until `resume`.
  const pause = useCallback(() => {
    if (busy || gated || paused) return;
    const costly = timed && !beating;
    if (costly) takeBlow();
    setPausedBlow(costly);
    setPaused(true);
  }, [busy, gated, paused, timed, beating, takeBlow]);

  // Help. Where no clock is running (the gate before a fight, the result
  // beat, a breather, a tactical fight) it costs nothing but still holds the
  // fight, so the beat cannot lapse into the next window behind the sheet.
  // Where a window is draining it is the same deliberate blow Pause takes,
  // then the hold: help is never a free pause.
  const showHelp = useCallback(() => {
    if (busy) return;
    if (!gated && !paused) pause();
    setHelp(true);
  }, [busy, gated, paused, pause]);

  // Resume shows the next tell and opens its window now, the same move the
  // end of a result beat makes. Not while the blow is still in flight: until
  // the next tell arrives there is none to show.
  const resume = useCallback(() => {
    if (busy) return;
    setPaused(false);
    if (beating) passBeat();
  }, [busy, beating, passBeat]);

  // A new result beat starts at its headline, which is what happened.
  const middle = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (beating && middle.current !== null) middle.current.scrollTop = 0;
  }, [beating]);

  // A fight is played with the hands on the keys, and on the same keys the
  // terminal binds: a player should not have to learn them twice.
  const bound = keysFor(fight.responses.options);

  useEffect(() => {
    if (busy || held || help) return undefined;
    const keys = new Map(bound.map((one) => [one.key, one.response]));
    const pressed = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (event.key === "+" || event.key === "=") {
        event.preventDefault();
        nudge(-MOVE_STEP);
        return;
      }
      if (event.key === "-" || event.key === "_") {
        event.preventDefault();
        nudge(MOVE_STEP);
        return;
      }
      const response = keys.get(event.key.toLowerCase());
      if (response !== undefined) {
        event.preventDefault();
        answer(response);
      }
    };
    window.addEventListener("keydown", pressed);
    return () => window.removeEventListener("keydown", pressed);
  }, [bound, answer, busy, held, help, nudge]);

  const foes = fight.began.combatants.filter((one) => one.side === "enemy");
  const enemies = foes.map((one) => one.name).join(", ");
  const self = fight.began.combatants.find((one) => one.side === "player") ?? null;
  const vital = self ? (fight.vitals[self.actor] ?? self.vital) : null;
  const beats = beatsOf(fight.began.matrix);
  // An opening's options cost nothing, so there is nothing to read the
  // player's wind from; the number beside the meter says it.
  const tired = opening ? "fresh" : tiredness(fight.responses);
  const winder = fight.began.combatants.find((one) => one.actor === fight.tell.attacker);
  const regain = fight.responses.options.find((one) => one.response === "recover")?.regain ?? 0;
  // Both answers to an opening are the main event, not asides.
  const reads = bound.filter((one) => opening || !isAside(one.response));
  const asides = bound.filter((one) => !opening && isAside(one.response));
  const distance = Math.max(0, fight.tell.distance - moveBy);
  const reach = fight.responses.weaponRange;
  const inReach = distance >= reach.min && distance <= reach.max;
  const momentum = fight.responses.momentum;
  const last = beating ? (fight.last ?? null) : null;
  const hitOn = (actor: string) =>
    last === null
      ? 0
      : (last.defender === actor ? last.damageTaken : 0) +
        (last.attacker === actor ? last.damageDealt : 0);

  const button = (one: (typeof bound)[number], aside: boolean) => {
    const beaten = beats.get(one.response) ?? [];
    const option = fight.responses.options.find((found) => found.response === one.response);
    const cost = option?.cost ?? 0;
    // Still pressable: spending the exchange on an answer you cannot afford
    // is the player's call. It is marked so the call is an informed one.
    const spent = option !== undefined && !option.affordable;
    const breather = one.response === "recover";
    const catching = breather && tired !== "fresh";
    const note = opening
      ? one.response === "press"
        ? "a free hit"
        : "no blow lands"
      : spent
        ? `too tired — needs ${amount(cost)}`
        : beaten.length > 0
          ? `beats ${beaten.join(", ")}`
          : "";
    // The cost rides in its own span so a phone can tuck it beside the
    // answer's name instead of letting it wrap the "beats" line to a third row.
    const price = !opening && !spent && cost > 0 ? `${amount(cost)} stamina` : "";
    const classes = ["answer", aside ? "answer-aside" : "", spent ? "answer-tired" : ""];
    if (catching) classes.push("answer-urgent");
    return (
      <li key={one.response}>
        <button
          type="button"
          className={classes.filter((part) => part !== "").join(" ")}
          disabled={busy || held}
          onClick={() => answer(one.response)}
          title={
            catching
              ? `Recover — catch your breath (+${amount(regain)} stamina, you take the blow)`
              : undefined
          }
        >
          <span className="answer-key" aria-hidden="true">
            {one.key}
          </span>
          <span className="answer-label">
            {one.label}
            {breather && regain > 0 && <span className="answer-gain"> +{amount(regain)}</span>}
          </span>
          {!aside && (note !== "" || price !== "") && (
            <span className="answer-beats">
              {note !== "" && <span className="answer-what">{note}</span>}
              {note !== "" && price !== "" && <span className="answer-sep"> · </span>}
              {price !== "" && <span className="answer-cost">{price}</span>}
            </span>
          )}
        </button>
      </li>
    );
  };

  const sides = (
    <ul className="sides">
      {self && vital && (
        <Side who="You" label={vital.stat} gauge={vital} tone="self" hit={hitOn(self.actor)}>
          <Stamina value={fight.responses.stamina} of={staminaOf} tired={tired} />
        </Side>
      )}
      {foes.map((one) => {
        const gauge = fight.vitals[one.actor] ?? one.vital;
        return (
          <Side
            key={one.actor}
            who={one.name}
            label={`${one.name} ${gauge.stat}`}
            gauge={gauge}
            tone="foe"
            hit={hitOn(one.actor)}
            wind={fight.responses.foes.find((foe) => foe.actor === one.actor)}
            fled={fight.fled?.includes(one.actor) === true}
          >
            {one.reads.length > 0 && <p className="side-read">{one.reads.join(" ")}</p>}
          </Side>
        );
      })}
    </ul>
  );

  return (
    <section className={beating ? "fight fight-beating" : "fight"} aria-labelledby="fight-heading">
      <h2 id="fight-heading" className="visually-hidden">
        Fighting {enemies}
      </h2>

      {barSlot === undefined ? sides : barSlot === null ? null : createPortal(sides, barSlot)}

      {/* The middle takes whatever height the pinned dock below leaves, and
          scrolls inside itself if a long tell needs more. */}
      <div className="fight-middle" ref={middle}>
        <p className="fight-chips">
          {fight.responses.streak > 1 && (
            <span className="chip chip-warm">{fight.responses.streak} read in a row</span>
          )}
          <span className={momentum > 1 ? "chip chip-warm" : "chip"}>
            momentum ×{momentum.toFixed(2).replace(/0$/, "")}
          </span>
        </p>

        {tired !== "fresh" && !paused && (
          <p className="fight-winded" role="status">
            {tired === "exhausted"
              ? "Exhausted — every answer will fail."
              : "Winded — answers marked too tired will fail."}{" "}
            <strong>Recover</strong> — catch your breath (+{amount(regain)} stamina, you take the
            blow).
          </p>
        )}

        {(fight.routs ?? []).length > 0 && !paused && (
          <p className="fight-routed" role="status">
            {(fight.routs ?? []).map((one) => routLine(one)).join(" ")}
          </p>
        )}

        {last !== null && !paused && (
          <ResultBeat
            key={fight.openedAt}
            resolved={last}
            answered={fight.lastTell ?? null}
            label={bound.find((one) => one.response === last.response)?.label ?? last.response}
            had={fight.lastHad ?? null}
            pressedAt={timed ? pressedAt : null}
            matrix={fight.began.matrix}
            onDone={passBeat}
          />
        )}

        {last === null && !paused && opening && (
          <div className="tell-stage tell-opening">
            <p className="opening-banner" role="status">
              {winder?.name ?? "It"} is winded — your opening!
            </p>
            <p className="tell" aria-live="assertive">
              {fight.tell.text}
            </p>
            <p className="dim">
              No clock is running. Press the attack for a free hit, or catch your breath
              (+{amount(regain)} stamina) while it does the same.
            </p>
          </div>
        )}

        {last === null && !paused && !opening && (
          <Foes
            began={fight.began}
            open={foesFold?.fight === fight.began ? foesFold.open : (fight.last ?? null) === null}
            onToggle={(open) => setFoesFold({ fight: fight.began, open })}
          />
        )}

        {last === null && !paused && !opening && (
          <div className="tell-stage">
            {fight.tell.type !== "" && <p className="tell-type">({fight.tell.type})</p>}
            <p className="tell" aria-live="assertive">
              {fight.tell.text}
            </p>
          </div>
        )}

        {paused && (
          <div className="fight-paused" role="status">
            <p>
              {pausedBlow
                ? "Paused — you took the blow to stop the clock. Resume when ready."
                : "Paused. Resume when ready."}
            </p>
            <button type="button" className="primary" onClick={resume} disabled={busy} autoFocus>
              Resume
            </button>
          </div>
        )}

        {gated && (
          <div className="fight-gate">
            <p className="dim">
              Read the tell, find your answer below, then begin. The clock
              starts on your mark.
            </p>
            {fight.responses.staminaMax > 0 &&
              fight.responses.stamina < WINDED_SHARE * fight.responses.staminaMax && (
                <p className="fight-gate-warning">
                  You&apos;re winded ({amount(fight.responses.stamina)}/
                  {amount(fight.responses.staminaMax)}). Consider recovering early.
                </p>
              )}
            <button type="button" className="primary" onClick={beginFight} autoFocus>
              Begin the fight
            </button>
          </div>
        )}

        {/* Reference, not answers: the matrix and the how-to-play sheet share
            one quiet row above the dock, so the dock keeps its slots for
            things that are part of the exchange. */}
        <div className="fight-tools">
          {fight.began.matrix.length > 0 && (
            <div className="matrix">
              <button
                type="button"
                className="matrix-toggle"
                aria-expanded={matrixOpen}
                onClick={() => setMatrixOpen((on) => !on)}
              >
                {matrixOpen ? "Hide what beats what" : "What beats what"}
              </button>
              {matrixOpen && (
                <dl className="counters">
                  {fight.began.matrix.map((row) => (
                    <div key={row.type} className="counter">
                      <dt>{row.type}</dt>
                      <dd>{row.beatenBy.join(" or ") || "nothing you have"}</dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          )}
          <button
            type="button"
            className="link-button fight-help"
            disabled={busy || help}
            onClick={showHelp}
            title={
              timed && !held
                ? "How to play — stops the clock, at the cost of taking the blow"
                : "How to play"
            }
          >
            Help
          </button>
        </div>
      </div>

      {/* Pinned to the foot of the screen: the window, the footwork and the
          answers never move, whatever the middle is showing. Shown even while
          held — disabled, not hidden — so a reader can find the keys and the
          layout with their hands before the window they'd be spending to do
          that starts (see the note beside `gated` above). `nudge` and
          `answer` already no-op while held regardless; `disabled` here is
          what tells a reader that, rather than leaving a button that looks
          live but silently isn't. */}
      <div className="fight-dock">
        {!held && timed && (
          <TimingBar
            key={`${fight.tell.combat}-${fight.openedAt}`}
            windowMs={fight.tell.windowMs}
            startedAt={openedAt}
            onExpire={expire}
          />
        )}

        {!opening && (
          <div className="range-row">
            <button
              type="button"
              className="range-step"
              disabled={busy || held}
              onClick={() => nudge(MOVE_STEP)}
              aria-label="close the distance"
            >
              −
            </button>
            <div className="range-middle">
              <RangeBar range={reach} distance={distance} />
              <span className="range-says">
                distance {Math.round(distance * 10) / 10}ft ·{" "}
                {inReach ? "in your reach" : "out of your reach"}
              </span>
            </div>
            <button
              type="button"
              className="range-step"
              disabled={busy || held}
              onClick={() => nudge(-MOVE_STEP)}
              aria-label="open the distance"
            >
              +
            </button>
          </div>
        )}

        <ul className="answers">{reads.map((one) => button(one, false))}</ul>
        <ul className="answers answers-aside">
          {asides.map((one) => button(one, true))}
          {timed && (
            <li>
              <button
                type="button"
                className="answer answer-aside answer-pause"
                disabled={busy || gated || paused}
                onClick={pause}
                title="Stops the clock, at the cost of taking the blow"
              >
                <span className="answer-label">Pause</span>
              </button>
            </li>
          )}
        </ul>
      </div>
      {help && <HowToPlay chapter="fight" onClose={() => setHelp(false)} />}
    </section>
  );
}
