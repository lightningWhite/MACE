/**
 * The fight, looked back on.
 *
 * Shown once a fight ends and held until the player moves on, because the
 * last exchange of a fight never gets a result beat of its own — there is no
 * next tell for it to stand in front of, so this states it — and because a
 * fight is where the player learns the game: which tells they read, which
 * they kept missing, and what would have beaten those.
 *
 * Nothing here is new information. It is the fight's own `combat.resolve`
 * events, tallied — and, as in the beat, a move is only named where its tell
 * named it. A tell the player could not read is counted, never explained.
 */

import type { CombatBegan, CombatEnded, CombatResolved, CombatTell } from "../protocol";
import { Foes } from "./Intro";
import { amount, FINISHED, local, RESULTS, withCounts } from "../transcript";

/** One exchange, and the tell it answered (null if the panel never saw it). */
export interface Exchange {
  resolved: CombatResolved;
  tell: CombatTell | null;
}

/** A finished fight, as the panel keeps it until the player moves on. */
export interface Fought {
  began: CombatBegan;
  ended: CombatEnded;
  exchanges: Exchange[];
}

const HEADLINES: Record<string, string> = {
  won: "Victory",
  lost: "Defeat",
  fled: "Escaped",
};

/** One row of "what it threw at you": a move type and how it went. */
export interface MoveTally {
  type: string;
  right: number;
  total: number;
  /** Wrong answers given to it, most frequent first. */
  wrong: Array<{ response: string; times: number }>;
}

/**
 * Tally the player's reads by the move type the tell named.
 *
 * Exchanges whose tell named no type are tallied separately, as `unclear`:
 * counted, so the reads add up, but never attributed to a move.
 */
export function tally(exchanges: Exchange[]): {
  moves: MoveTally[];
  unclear: { right: number; total: number };
} {
  const byType = new Map<string, MoveTally & { misses: Map<string, number> }>();
  const unclear = { right: 0, total: 0 };
  for (const { resolved, tell } of exchanges) {
    const right = resolved.read === "correct";
    const type = tell !== null && tell.type !== "" ? tell.type : null;
    if (type === null) {
      unclear.total += 1;
      if (right) unclear.right += 1;
      continue;
    }
    const row = byType.get(type) ?? { type, right: 0, total: 0, wrong: [], misses: new Map() };
    row.total += 1;
    if (right) row.right += 1;
    else if (!resolved.staggered) {
      // A staggered answer may well have been the right one; it is counted
      // as missed but never blamed on the choice.
      row.misses.set(resolved.response, (row.misses.get(resolved.response) ?? 0) + 1);
    }
    byType.set(type, row);
  }
  const moves = [...byType.values()].map(({ misses, ...row }) => ({
    ...row,
    wrong: [...misses.entries()]
      .map(([response, times]) => ({ response, times }))
      .sort((a, b) => b.times - a.times),
  }));
  // The ones to learn from first.
  moves.sort((a, b) => a.right / a.total - b.right / b.total || b.total - a.total);
  return { moves, unclear };
}

function times(count: number): string {
  return count === 1 ? "once" : count === 2 ? "twice" : `${count} times`;
}

export function Aftermath({ fought, onContinue }: { fought: Fought; onContinue: () => void }) {
  const { began, ended, exchanges } = fought;
  const reads = exchanges.filter((one) => one.resolved.read === "correct");
  const timed = began.mode === "reflex" && reads.length > 0;
  const precision = timed
    ? reads.reduce((sum, one) => sum + one.resolved.precision, 0) / reads.length
    : 0;
  const dealt = exchanges.reduce((sum, one) => sum + one.resolved.damageDealt, 0);
  const taken = exchanges.reduce((sum, one) => sum + one.resolved.damageTaken, 0);
  const { moves, unclear } = tally(exchanges);
  const self = began.combatants.find((one) => one.side === "player");
  // Only the player's own answers: an ally's exchange is not theirs to fix.
  const tired = exchanges.filter(
    (one) => one.resolved.staggered && one.resolved.defender === self?.actor,
  ).length;
  const last = exchanges.at(-1)?.resolved ?? null;
  const counters = new Map(began.matrix.map((row) => [row.type, row.beatenBy]));
  const foes = began.combatants
    .filter((one) => one.side === "enemy")
    .map((one) => one.name)
    .join(", ");

  const fates = ended.fates ?? [];
  const fell = fates.filter((one) => one.fate === "fell").map((one) => one.name);
  const fled = fates.filter((one) => one.fate === "fled").map((one) => one.name);

  return (
    <section className="aftermath" aria-labelledby="aftermath-heading">
      <p className="aftermath-eyebrow">
        {foes} · {ended.exchanges} {ended.exchanges === 1 ? "exchange" : "exchanges"}
      </p>
      <h2 id="aftermath-heading" className="aftermath-headline">
        {HEADLINES[ended.outcome] ?? ended.outcome}
      </h2>
      <p className="aftermath-said">{FINISHED[ended.outcome] ?? ""}</p>
      {/* An auto fight is over inside one frame, so this is the only place
          the player is told who they faced. */}
      {began.mode === "auto" && <Foes began={began} />}

      {(fell.length > 0 || fled.length > 0) && (
        <p className="aftermath-fates">
          {fell.length > 0 && <>Fell: {withCounts(fell)}. </>}
          {fled.length > 0 && <>Fled: {withCounts(fled)}.</>}
        </p>
      )}

      {last !== null && (
        <p className="aftermath-last">
          Last exchange:{" "}
          {last.read === "correct"
            ? (RESULTS[last.result] ?? last.result)
            : last.staggered
              ? "too tired"
              : "misread"}
          {last.damageDealt > 0 && <>, you dealt {amount(last.damageDealt)}</>}
          {last.damageTaken > 0 && <>, you took {amount(last.damageTaken)}</>}.
        </p>
      )}

      <dl className="aftermath-numbers">
        <div>
          <dt>tells read right</dt>
          <dd>
            {reads.length} <span className="dim">of {exchanges.length}</span>
          </dd>
        </div>
        {timed && (
          <div>
            <dt>average timing</dt>
            <dd className="aftermath-warm">{Math.round(precision * 100)}%</dd>
          </div>
        )}
        <div>
          <dt>damage dealt</dt>
          <dd>{amount(Math.round(dealt * 10) / 10)}</dd>
        </div>
        <div>
          <dt>damage taken</dt>
          <dd className={taken > 0 ? "aftermath-bad" : undefined}>
            {amount(Math.round(taken * 10) / 10)}
          </dd>
        </div>
      </dl>

      {(moves.length > 0 || unclear.total > 0) && (
        <div className="aftermath-moves">
          <h3>What it threw at you</h3>
          <ul>
            {moves.map((move) => {
              const missed = move.right < move.total;
              const beatenBy = counters.get(move.type) ?? [];
              return (
                <li key={move.type} className={missed ? "move move-missed" : "move"}>
                  <span className="move-head">
                    <span className="move-type">{move.type}</span>
                    <span className="move-score">
                      {move.right} / {move.total}
                    </span>
                  </span>
                  {missed ? (
                    <span className="move-advice">
                      {move.wrong
                        .map((one) => `You chose ${one.response} ${times(one.times)}.`)
                        .join(" ")}{" "}
                      {beatenBy.length > 0 ? (
                        <>
                          <strong>{beatenBy.join(" or ")}</strong> beats{" "}
                          {/^[aeiou]/i.test(move.type) ? "an" : "a"} {move.type}.
                        </>
                      ) : (
                        <>Nothing you have beats it.</>
                      )}
                    </span>
                  ) : (
                    <span className="move-advice">Read every time.</span>
                  )}
                </li>
              );
            })}
            {unclear.total > 0 && (
              <li className="move">
                <span className="move-head">
                  <span className="move-type move-type-plain">Tells too vague to name</span>
                  <span className="move-score">
                    {unclear.right} / {unclear.total}
                  </span>
                </span>
                <span className="move-advice">
                  Counted, not named: the tell never said what was coming.
                </span>
              </li>
            )}
          </ul>
        </div>
      )}

      {tired > 0 && (
        <p className="aftermath-tired">
          {tired} {tired === 1 ? "answer" : "answers"} failed because you were out of stamina.
          Recover when the bar turns amber, eat before a fight, and rest before setting out.
          Swinging tires an enemy too: when it is winded, press the attack.
        </p>
      )}

      {ended.spoils.length > 0 && (
        <p className="aftermath-spoils">
          <span className="dim">Spoils</span>{" "}
          {ended.spoils.map((one) => `${one.qty} ${local(one.item)}`).join(", ")}
        </p>
      )}

      <button type="button" className="primary aftermath-go" onClick={onContinue} autoFocus>
        Continue
      </button>
    </section>
  );
}
