/**
 * The character panel: who you are and what is left of you.
 *
 * Which stats are pools and which are abilities is the game's decision, not
 * this component's — `role` comes from the projection, which reads it from
 * the game's rules. A client that hard-coded "hitpoints goes beside a heart"
 * would be a client that only works for fantasy games.
 */

import { exposureCause, exposurePhrase, percent, statusWord } from "../exposure";
import { needWord, relief } from "../needs";
import type { Gauge, Sheet, Worn } from "../protocol";

/**
 * A pool as a whole number that is zero only when it is. The engine ends the
 * game at zero exactly, and a player at 0.4 hitpoints is alive: rounding that
 * to "0" told the playtester they had died when they had not.
 */
export function shown(value: number): number {
  return value > 0 ? Math.max(1, Math.round(value)) : 0;
}

function Pool({ gauge }: { gauge: Gauge }) {
  const cap = gauge.maximum ?? gauge.value;
  const filled = cap > 0 ? Math.max(0, Math.min(1, gauge.value / cap)) : 0;
  return (
    <div className="pool">
      <div className="pool-label">
        <span>{gauge.stat}</span>
        <span className="pool-count">
          {shown(gauge.value)}
          <span className="dim">/{Math.round(cap)}</span>
        </span>
      </div>
      <div
        className={`bar bar-${gauge.role}`}
        role="meter"
        aria-label={gauge.stat}
        aria-valuenow={shown(gauge.value)}
        aria-valuemin={0}
        aria-valuemax={Math.round(cap)}
      >
        <div className="bar-fill" style={{ inlineSize: `${filled * 100}%` }} />
      </div>
    </div>
  );
}

/**
 * Exposure with its cause and what protects against it: all words and shares
 * from the projection, none of the rules.
 */
function AgainstTheWeather({ sheet }: { sheet: Sheet }) {
  const hazards = sheet.hazards ?? [];
  const sources = sheet.shelteredBy ?? [];
  const says = sheet.hazardSay ?? {};
  if (
    sheet.protection === undefined ||
    (!sheet.exposureBand && hazards.length === 0 && sources.length === 0 && statusWord(sheet) === null)
  ) {
    return null;
  }
  const biting = hazards.some((hazard) => hazard.biting);
  return (
    <div className={biting ? "weather weather-biting" : "weather"} aria-label="Against the weather">
      {statusWord(sheet) !== null && (
        <p className={`weather-status weather-status-${sheet.exposureStatus}`}>
          <strong>{statusWord(sheet)}</strong> <span className="dim">· {exposureCause(sheet)}</span>
        </p>
      )}
      <p className="exposure">Exposure: {exposurePhrase(sheet)}</p>
      {hazards.length > 0 && (
        <ul className="hazards">
          {hazards.map((hazard) => (
            <li key={hazard.tag} className={hazard.biting ? "biting" : "kept-off"}>
              {hazard.say} {hazard.biting ? "bites" : "is held off"}
              <span className="dim"> (kept off {percent(hazard.keptOff)})</span>
            </li>
          ))}
        </ul>
      )}
      {sources.length > 0 ? (
        <p className="keeping-off">
          <span className="dim">Keeping it off: </span>
          {sources
            .map(
              (one) =>
                `${one.name} (${Object.entries(one.protects)
                  .map(([tag, share]) => `${says[tag] ?? tag} ${percent(share)}`)
                  .join(", ")})`,
            )
            .join(" · ")}
        </p>
      ) : (
        biting && <p className="keeping-off">Nothing here keeps it off.</p>
      )}
    </div>
  );
}

/** Hunger and thirst, for a game that has them: each with its word and what relieves it. */
function Needs({ sheet }: { sheet: Sheet }) {
  const needs = sheet.needs ?? [];
  if (needs.length === 0) return null;
  return (
    <ul className="needs" aria-label="Needs">
      {needs.map((one) => (
        <li key={one.need} className={`need need-band-${one.band}`} data-need={one.need}>
          <span className="need-name">{one.need === "hunger" ? "Hunger" : "Thirst"}: </span>
          <strong>{one.band === 0 ? "fine" : needWord(one.need, one.band)}</strong>
          {one.band >= 1 && <span className="dim"> · {relief(one)}</span>}
        </li>
      ))}
    </ul>
  );
}

/** What is on or in hand, by name. What each does is the pack's business. */
function WornList({ worn }: { worn: Worn[] }) {
  if (worn.length === 0) return null;
  return (
    <section className="worn" aria-label="Worn and wielded">
      <h3 className="pack-group-heading">Worn and wielded</h3>
      <ul className="stacks">
        {worn.map((one) => (
          <li key={one.item}>{one.name}</li>
        ))}
      </ul>
    </section>
  );
}

export function Character({ sheet, worn = [] }: { sheet: Sheet; worn?: Worn[] }) {
  const pools = sheet.stats.filter((gauge) => gauge.role !== "ability");
  const abilities = sheet.stats.filter((gauge) => gauge.role === "ability");

  return (
    <section className="panel" aria-labelledby="character-heading">
      <h2 id="character-heading">{sheet.name}</h2>
      {pools.map((gauge) => (
        <Pool key={gauge.stat} gauge={gauge} />
      ))}
      <dl className="abilities">
        {abilities.map((gauge) => (
          <div key={gauge.stat} className="ability">
            <dt>{gauge.stat}</dt>
            <dd>
              {Math.round(gauge.value)}
              {gauge.maximum !== null && <span className="dim">/{Math.round(gauge.maximum)}</span>}
            </dd>
          </div>
        ))}
      </dl>
      <WornList worn={worn} />
      <Needs sheet={sheet} />
      <AgainstTheWeather sheet={sheet} />
    </section>
  );
}
