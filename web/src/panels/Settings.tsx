/**
 * Speed and combat mode, adjustable without starting over.
 *
 * `speed` and `combatMode` come from `frame.view` rather than being folded
 * from events locally: both are projections precisely so a client that just
 * reconnected, or resumed a save that changed either mid-log, starts from
 * the truth instead of whatever it last remembered (`mace.session.view`'s
 * `View.time_pressure`/`combat_mode`).
 *
 * Both changes take effect from here on, never retroactively, so both are
 * refused by the engine mid-fight — `locked` mirrors that here so a player
 * sees a disabled control and a reason rather than a rule-failed line back.
 * An out-of-range speed is not validated client-side: the engine already
 * does, and reports it the same way it reports every other refused action,
 * so there is no second copy of that bound to keep in step with
 * `mace.engine.step.SPEED_MIN`/`SPEED_MAX`.
 */

import { useEffect, useState } from "react";

import { COMBAT_MODES, CRAFTING_HELP } from "../protocol";
import { applyTextSize, keptTextSize, TEXT_SIZES } from "../textSize";

export function Settings({
  speed,
  combatMode,
  locked,
  onChangeSpeed,
  onChangeCombatMode,
  craftingHelp,
  onChangeCraftingHelp,
}: {
  speed: number;
  combatMode: string | null;
  locked: boolean;
  onChangeSpeed: (speed: number) => void;
  onChangeCombatMode: (mode: string | null) => void;
  /**
   * The player's own choice of crafting help, `null` for the game's. Left
   * undefined for a game without crafting, which has no such setting to show.
   */
  craftingHelp?: string | null;
  onChangeCraftingHelp?: (level: string | null) => void;
}) {
  const [speedText, setSpeedText] = useState(String(speed));
  const [textSize, setTextSize] = useState(keptTextSize);

  // The view's own number, whenever it moves — a resumed save or a fresh
  // reconnect lands here, same as the panel's other fields. Never fires
  // mid-edit on its own: `speed` only changes once a `ChangeSpeed` this
  // player sent has actually landed.
  useEffect(() => setSpeedText(String(speed)), [speed]);

  function commit(): void {
    const value = Number(speedText);
    if (!Number.isFinite(value)) {
      setSpeedText(String(speed));
      return;
    }
    if (value !== speed) onChangeSpeed(value);
  }

  const pending = Number(speedText) !== speed;

  return (
    <section className="panel" aria-labelledby="settings-heading">
      <h2 id="settings-heading">Settings</h2>
      {locked ? (
        <p className="dim aside">Changes here wait for the fight to end.</p>
      ) : (
        <p className="dim aside">
          Both take effect from here on, not retroactively — a speed change
          reshapes the next window it applies to, and a combat mode change
          waits for the next fight to start.
        </p>
      )}
      <label className="speed-field">
        Speed
        <input
          type="number"
          inputMode="decimal"
          step={0.05}
          value={speedText}
          disabled={locked}
          onChange={(event) => setSpeedText(event.target.value)}
          onBlur={commit}
          onKeyDown={(event) => {
            if (event.key === "Enter") commit();
          }}
        />
        <button type="button" disabled={locked || !pending} onClick={commit}>
          Set
        </button>
      </label>
      <ul className="pressures">
        {COMBAT_MODES.map((option) => (
          <li key={option.label}>
            <button
              type="button"
              className={option.value === combatMode ? "game chosen" : "game"}
              aria-pressed={option.value === combatMode}
              disabled={locked}
              onClick={() => onChangeCombatMode(option.value)}
            >
              <span className="game-name">{option.label}</span>
            </button>
          </li>
        ))}
      </ul>
      <h3>Text size</h3>
      <p className="dim aside">
        On top of your phone's own text size. Kept on this device.
      </p>
      <ul className="pressures">
        {TEXT_SIZES.map((option) => (
          <li key={option.id}>
            <button
              type="button"
              className={option.id === textSize ? "game chosen" : "game"}
              aria-pressed={option.id === textSize}
              onClick={() => {
                setTextSize(option.id);
                applyTextSize(option.id);
              }}
            >
              <span className="game-name">{option.label}</span>
            </button>
          </li>
        ))}
      </ul>
      {craftingHelp !== undefined && onChangeCraftingHelp !== undefined && (
        <>
          <h3>Crafting help</h3>
          <ul className="pressures">
            {CRAFTING_HELP.map((option) => (
              <li key={option.label}>
                <button
                  type="button"
                  className={option.value === craftingHelp ? "game chosen" : "game"}
                  aria-pressed={option.value === craftingHelp}
                  disabled={locked}
                  onClick={() => onChangeCraftingHelp(option.value)}
                >
                  <span className="game-name">{option.label}</span>
                  {option.help !== "" && <span className="game-blurb">{option.help}</span>}
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
