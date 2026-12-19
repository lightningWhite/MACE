/**
 * Who you face, and the one button that starts the fight.
 *
 * A fight's lead-in is the scene's own narration, which stays in the story
 * column above this. What this adds is the part only the wire can say: each
 * foe's name, its description and what it carries, from the entity's own
 * content. It holds no rules; the fight does not begin, and no clock runs,
 * until the player taps.
 */

import type { CombatBegan, Combatant } from "../protocol";

/** The opponents of a fight, in the order the engine named them. */
export function foesOf(began: CombatBegan): Combatant[] {
  return began.combatants.filter((one) => one.side === "enemy");
}

/** The foes as a list: name, description, and what each wields. */
function FoeList({ foes }: { foes: Combatant[] }) {
  return (
    <ul className="foes" aria-label="Who you face">
      {foes.map((foe) => (
        <li key={foe.actor} className="foe">
          <strong className="foe-name">{foe.name}</strong>
          {foe.description && <span className="foe-description"> {foe.description}</span>}
          {foe.wielding && (
            <span className="foe-wielding dim">Armed with: {foe.wielding}</span>
          )}
        </li>
      ))}
    </ul>
  );
}

/**
 * Each foe's name, description and what it wields, as a short readable block.
 *
 * Given `open` and `onToggle`, the block folds behind a one-line summary
 * ("Who you face: Dune Stalker") that the player can open and close: a fight
 * shows it whole at the start and folded after the first exchange, so the
 * attack has the screen (the owner, 2026-12-19).
 *
 * @param began - the fight.
 * @param open - whether the details are showing; omit for a block that never folds.
 * @param onToggle - the player opened or closed it.
 */
export function Foes({
  began,
  open,
  onToggle,
}: {
  began: CombatBegan;
  open?: boolean;
  onToggle?: (open: boolean) => void;
}) {
  const foes = foesOf(began);
  if (foes.every((one) => !one.description && !one.wielding)) return null;
  if (open === undefined) return <FoeList foes={foes} />;
  const names = foes.map((one) => one.name).join(", ");
  return (
    <details
      className="foes-fold"
      open={open}
      onToggle={(event) => {
        const now = event.currentTarget.open;
        if (now !== open) onToggle?.(now);
      }}
    >
      <summary>
        Who you face: <span className="foes-fold-names">{names}</span>
      </summary>
      <FoeList foes={foes} />
    </details>
  );
}

/**
 * The beat between the lead-in and the fight.
 *
 * @param began - the fight about to start.
 * @param onFace - the player is ready; open the fight.
 */
export function Intro({ began, onFace }: { began: CombatBegan; onFace: () => void }) {
  const foes = foesOf(began);
  const names = foes.map((one) => one.name).join(", ");
  return (
    <section className="fight-intro" aria-label={`Facing ${names}`}>
      <Foes began={began} />
      <button type="button" className="primary" onClick={onFace} autoFocus>
        Face it
      </button>
    </section>
  );
}
