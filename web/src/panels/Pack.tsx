/**
 * What the player is carrying, grouped by what can be done with it.
 *
 * Names, prices and the groups all come from the projection. Only the engine
 * knows that `fantasy.core:bread` is called Bread, that it is eaten, or that
 * it cannot be worn; a client that worked any of that out from the id would be
 * reading content. A stack with a `use` verb gets a button saying it ("Eat"),
 * which sends the engine's `use` action. Equipping is a menu option in the
 * story rather than an action, so things to wear are listed without a button.
 */

import type { Carried } from "../protocol";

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
  busy = false,
  onUse,
}: {
  carried: Carried[];
  busy?: boolean;
  onUse?: (item: string) => void;
}) {
  const groups = packGroups(carried);
  return (
    <section className="panel" aria-labelledby="pack-heading">
      <h2 id="pack-heading">Pack</h2>
      {groups.length === 0 ? (
        <p className="empty">Nothing but your hands.</p>
      ) : (
        groups.map((group) => (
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
                  {stack.use !== null && onUse !== undefined && (
                    <button
                      type="button"
                      className="pack-use"
                      aria-label={`${stack.use} ${stack.name}`}
                      disabled={busy}
                      onClick={() => onUse(stack.item)}
                    >
                      {stack.use}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </section>
  );
}
