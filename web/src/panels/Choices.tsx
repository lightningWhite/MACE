/**
 * What the player may do next.
 *
 * An unavailable option is shown and disabled rather than hidden: the author
 * wrote a hint for it — "You don't have ten gold" — and hiding the option
 * would hide the hint, which is the part that tells the player what to go and
 * do about it.
 *
 * Options about something carried (`item`) are left out: the Pack does those.
 * The ones left keep the engine's own index, so nothing is renumbered.
 *
 * Options are sent by index. A live client has the menu it is looking at, and
 * the index is what a `choices` event's ordering means. Prompts are for
 * things written down to outlive their content, which a click is not.
 */

import type { Option } from "../protocol";

export function Choices({
  options,
  onChoose,
  busy,
}: {
  options: Option[];
  onChoose: (index: number) => void;
  busy: boolean;
}) {
  const shown = options.flatMap((option, index) =>
    option.item === undefined ? [{ option, index }] : [],
  );
  if (shown.length === 0) {
    return (
      <p className="empty">
        {options.length === 0
          ? "There is nothing to do here."
          : "Nothing to do here but what's in your Pack."}
      </p>
    );
  }

  return (
    <ul className="choices">
      {shown.map(({ option, index }) => (
        <li key={`${index}-${option.prompt}`}>
          <button
            type="button"
            className="choice"
            disabled={!option.available || busy}
            onClick={() => onChoose(index)}
          >
            <span className="choice-prompt">{option.prompt}</span>
            {!option.available && option.hint !== null && (
              <span className="choice-hint">{option.hint}</span>
            )}
          </button>
        </li>
      ))}
    </ul>
  );
}
