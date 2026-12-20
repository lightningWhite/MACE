/**
 * What the player is carrying and wearing, with the things to do about it.
 *
 * Names, prices and the groups all come from the projection. Only the engine
 * knows that `fantasy.core:bread` is called Bread, that it is eaten, that a
 * knife is wielded rather than worn, or that it cannot be put on at all; a
 * client that worked any of that out from the id would be reading content. A
 * stack gets a button for each thing the engine says it offers: its `use` verb
 * ("Eat"), and "Wear" or "Wield" (`equip`). What is worn or wielded is listed
 * first, with "Take off". Each button sends the engine's own `use`, `equip` or
 * `unequip` action; the story menu leaves these options out, because this is
 * where they are done.
 */

import { useEffect, useRef } from "react";

import type { Action, Carried, Worn } from "../protocol";
import type { Line } from "../transcript";

export interface PackGroup {
  id: "use" | "wear" | "other";
  heading: string;
  stacks: Carried[];
}

/** The pack split by flags alone, empty groups left out. */
export function packGroups(carried: Carried[]): PackGroup[] {
  const groups: PackGroup[] = [
    {
      id: "use",
      heading: "To eat and use",
      stacks: carried.filter((stack) => stack.use !== null),
    },
    {
      id: "wear",
      heading: "To wear or wield",
      stacks: carried.filter((stack) => stack.use === null && stack.wear !== null),
    },
    {
      id: "other",
      heading: "Other things",
      stacks: carried.filter((stack) => stack.use === null && stack.wear === null),
    },
  ];
  return groups.filter((group) => group.stacks.length > 0);
}

export function Pack({
  carried,
  worn = [],
  busy = false,
  latest = [],
  onAct,
}: {
  carried: Carried[];
  worn?: Worn[];
  busy?: boolean;
  /** What the player's last Pack action did, shown here so they can stay. */
  latest?: Line[];
  onAct?: (action: Action) => void;
}) {
  const groups = packGroups(carried);
  const here = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const element = here.current;
    if (element !== null && typeof element.scrollIntoView === "function") {
      element.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [latest]);
  return (
    <section className="panel" aria-labelledby="pack-heading">
      <h2 id="pack-heading">Pack</h2>
      {latest.length > 0 && (
        <div ref={here} className="pack-latest transcript" role="status" aria-live="polite">
          {latest.map((entry) => (
            <p key={entry.id} className={`line line-${entry.tone}`}>
              {entry.text}
            </p>
          ))}
        </div>
      )}
      {groups.length === 0 && worn.length === 0 && (
        <p className="empty">Nothing but your hands.</p>
      )}
      {worn.length > 0 && (
        <section className="pack-group" data-group="worn" aria-labelledby="pack-group-worn">
          <h3 id="pack-group-worn" className="pack-group-heading">
            Worn and wielded
          </h3>
          <ul className="stacks">
            {worn.map((one) => (
              <li key={one.item}>
                <span>{one.name}</span>
                <span className="dim"> {one.wielded ? "wielded" : "worn"}</span>
                {onAct !== undefined && (
                  <button
                    type="button"
                    className="pack-use"
                    aria-label={`Take off ${one.name}`}
                    disabled={busy}
                    onClick={() => onAct({ kind: "unequip", item: one.item })}
                  >
                    Take off
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}
      {groups.map((group) => (
        <section
          key={group.id}
          className="pack-group"
          data-group={group.id}
          aria-labelledby={`pack-group-${group.id}`}
        >
          <h3 id={`pack-group-${group.id}`} className="pack-group-heading">
            {group.heading}
          </h3>
          <ul className="stacks">
            {group.stacks.map((stack) => (
              <li key={stack.item}>
                <span>{stack.name}</span>
                {stack.qty > 1 && <span className="dim"> ×{stack.qty}</span>}
                {stack.use !== null && onAct !== undefined && (
                  <button
                    type="button"
                    className="pack-use"
                    aria-label={`${stack.use} ${stack.name}`}
                    disabled={busy}
                    onClick={() => onAct({ kind: "use", item: stack.item })}
                  >
                    {stack.use}
                  </button>
                )}
                {stack.equip !== null && onAct !== undefined && (
                  <button
                    type="button"
                    className="pack-use"
                    aria-label={`${stack.equip} ${stack.name}`}
                    disabled={busy}
                    onClick={() => onAct({ kind: "equip", item: stack.item })}
                  >
                    {stack.equip}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </section>
  );
}
