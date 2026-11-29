/**
 * The how-to-play sheet: a short, modal explanation of the fight.
 *
 * Reachable from the main menu and from the fight. It holds no rules; the
 * words live in `../howToPlay.ts`. It closes with its button or Escape.
 */

import { useEffect } from "react";

import { HOW_TO_PLAY } from "../howToPlay";

export function HowToPlay({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        onClose();
      }
    };
    // Capture, so Escape closes the sheet before anything beneath it sees it.
    window.addEventListener("keydown", pressed, true);
    return () => window.removeEventListener("keydown", pressed, true);
  }, [onClose]);

  return (
    <div className="howto-scrim">
      <div className="howto" role="dialog" aria-modal="true" aria-labelledby="howto-title">
        <h2 id="howto-title">How to play</h2>
        <dl>
          {HOW_TO_PLAY.map((one) => (
            <div key={one.heading}>
              <dt>{one.heading}</dt>
              <dd>{one.text}</dd>
            </div>
          ))}
        </dl>
        <button type="button" className="primary" onClick={onClose} autoFocus>
          Close
        </button>
      </div>
    </div>
  );
}
