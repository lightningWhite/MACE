/**
 * The how-to-play sheet: a modal guide to the game, in chapters.
 *
 * Reachable from the main menu, where it opens at "Getting started", and
 * from the fight, where it opens at "Fighting". Each chapter opens and closes
 * on a tap, so a phone shows one at a time. It holds no rules; the words live
 * in `../howToPlay.ts`. It closes with its button or Escape.
 */

import { useEffect, useRef } from "react";

import { HOW_TO_PLAY_CHAPTERS } from "../howToPlay";

/**
 * @param onClose - the player is done reading.
 * @param chapter - the chapter open at first, by id; "start" by default.
 */
export function HowToPlay({ onClose, chapter = "start" }: { onClose: () => void; chapter?: string }) {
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

  const sheet = useRef<HTMLDivElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    // Focus Close for the keyboard without scrolling to it (it is at the
    // foot of a long sheet), and show the chapter that opened instead.
    close.current?.focus({ preventScroll: true });
    const open = sheet.current?.querySelector<HTMLElement>("details[open]");
    if (sheet.current !== null) sheet.current.scrollTop = 0;
    if (open && open !== sheet.current?.querySelector("details")) {
      open.scrollIntoView?.({ block: "start" });
    }
  }, []);

  return (
    <div className="howto-scrim">
      <div ref={sheet} className="howto" role="dialog" aria-modal="true" aria-labelledby="howto-title">
        <h2 id="howto-title">How to play</h2>
        {HOW_TO_PLAY_CHAPTERS.map((one) => (
          <details key={one.id} className="howto-chapter" open={one.id === chapter}>
            <summary>{one.heading}</summary>
            <dl>
              {one.sections.map((section) => (
                <div key={section.heading}>
                  <dt>{section.heading}</dt>
                  <dd>{section.text}</dd>
                </div>
              ))}
            </dl>
          </details>
        ))}
        <button ref={close} type="button" className="primary" onClick={onClose}>
          Close
        </button>
      </div>
    </div>
  );
}
