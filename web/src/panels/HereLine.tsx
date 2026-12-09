/**
 * What stands here: one compact line under the story.
 *
 * The engine decides what is listed and what to say about it
 * (`view.here`, docs/15 § "What stands here"); this only lays it out as
 * "Here: Campfire · Lean-To (you're under it)".
 */

import type { Fixture } from "../protocol";
import { STAND_WORDS, counted } from "../words";

/** The line's text, or null when nothing stands here. */
export function hereText(fixtures: Fixture[]): string | null {
  if (fixtures.length === 0) return null;
  const named = fixtures.map((one) => {
    const text = counted(one.name, one.count);
    return one.note === null ? text : `${text} (${STAND_WORDS[one.note]})`;
  });
  return `Here: ${named.join(" · ")}`;
}

export function HereLine({ fixtures }: { fixtures: Fixture[] }) {
  const text = hereText(fixtures);
  if (text === null) return null;
  return <p className="here-line">{text}</p>;
}
