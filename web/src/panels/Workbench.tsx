/**
 * The crafting Workbench.
 *
 * Draws `view.workbench` and answers with `craft`, `make` and `think`
 * actions. It matches no recipe, picks no part, and decides nothing about
 * readiness: which verbs are allowed and why not, which part Make would use
 * and what else could fill it, whether a card is ready and what it is missing
 * all arrive from the engine's projection. The only state kept here is what
 * the player has tapped and not yet sent.
 *
 * Built for a thumb first: every control is a button at least 2.75rem tall,
 * every reason is printed rather than hidden behind a hover, and the two
 * halves (what to try, what is known) are tabs rather than side by side.
 */

import { useEffect, useState } from "react";

import type { BenchThing, Card, CardPart, Workbench as Bench } from "../protocol";
import { duration, type Line } from "../transcript";

/** The picks for a card's parts: part index to item id. */
type Picks = Record<string, string>;

/**
 * The picks a card can still honour: a remembered choice whose item is no
 * longer among that part's options (it was spent, or the card changed) would
 * only be refused by the engine, so it is not sent.
 */
function standing(card: Card, picks: Picks): Picks {
  const live: Picks = {};
  for (const part of card.parts) {
    const picked = picks[String(part.index)];
    if (picked === undefined) continue;
    const here = picked === part.using || part.alternatives.some((one) => one.item === picked);
    if (here) live[String(part.index)] = picked;
  }
  return live;
}

export function Workbench({
  bench,
  busy,
  latest,
  onCraft,
  onMake,
  onThink,
}: {
  bench: Bench;
  busy: boolean;
  /** What just happened, so the result is on this screen and not under it. */
  latest: Line[];
  onCraft: (things: string[], verb: string) => void;
  onMake: (recipe: string, using: Picks) => void;
  onThink: () => void;
}) {
  const [tab, setTab] = useState<"try" | "know">("try");
  const [selected, setSelected] = useState<string[]>([]);
  const [picks, setPicks] = useState<Record<string, Picks>>({});

  const things = [...bench.pack, ...bench.around];
  // Whatever has gone from the bench since it was tapped is not selected.
  const chosen = things.filter((one) => selected.includes(one.item));

  function toggle(item: string): void {
    setSelected((current) =>
      current.includes(item) ? current.filter((one) => one !== item) : [...current, item],
    );
  }

  function craft(verb: string): void {
    onCraft(
      chosen.map((one) => one.item),
      verb,
    );
    setSelected([]);
  }

  function pick(recipe: string, index: number, item: string): void {
    setPicks((current) => ({
      ...current,
      [recipe]: { ...current[recipe], [String(index)]: item },
    }));
  }

  // Drop choices that have gone stale as the frames change.
  useEffect(() => {
    setPicks((current) => {
      let changed = false;
      const next: Record<string, Picks> = {};
      for (const [recipe, chosen] of Object.entries(current)) {
        const card = bench.knowHow.find((one) => one.recipe === recipe);
        const live = card === undefined ? {} : standing(card, chosen);
        if (Object.keys(live).length !== Object.keys(chosen).length) changed = true;
        if (Object.keys(live).length > 0) next[recipe] = live;
      }
      return changed ? next : current;
    });
  }, [bench]);

  function make(card: Card): void {
    const recipe = card.recipe;
    onMake(recipe, standing(card, picks[recipe] ?? {}));
    setPicks(({ [recipe]: _sent, ...rest }) => rest);
  }

  return (
    <section className="panel bench" aria-labelledby="bench-heading">
      <h2 id="bench-heading">Workbench</h2>

      {latest.length > 0 && (
        <div className="bench-latest transcript" role="status" aria-live="polite">
          {latest.map((entry) => (
            <p key={entry.id} className={`line line-${entry.tone}`}>
              {entry.text}
            </p>
          ))}
        </div>
      )}

      <div className="bench-tabs" role="group" aria-label="Workbench">
        <button
          type="button"
          className="bench-tab"
          aria-pressed={tab === "try"}
          onClick={() => setTab("try")}
        >
          Try things
        </button>
        <button
          type="button"
          className="bench-tab"
          aria-pressed={tab === "know"}
          onClick={() => setTab("know")}
        >
          Know-how{bench.knowHow.length > 0 ? ` (${bench.knowHow.length})` : ""}
        </button>
      </div>

      {tab === "try" ? (
        <>
          <Things heading="In your pack" things={bench.pack} selected={selected} onToggle={toggle} />
          <Things heading="Around you" things={bench.around} selected={selected} onToggle={toggle} />
          {things.length === 0 && <p className="empty">You have nothing to work with.</p>}

          <div className="bench-selection" aria-live="polite">
            {chosen.length === 0 ? (
              <span className="dim">Tap what to work with, then say what to do with it.</span>
            ) : (
              <>
                <span>Working with {chosen.map((one) => one.name).join(", ")}</span>
                <button type="button" className="bench-clear" onClick={() => setSelected([])}>
                  Clear
                </button>
              </>
            )}
          </div>

          <h3>Do what?</h3>
          <ul className="bench-verbs">
            {bench.verbs.map((verb) => (
              <li key={verb.verb}>
                <button
                  type="button"
                  className="bench-verb"
                  disabled={busy || !verb.enabled || chosen.length === 0}
                  onClick={() => craft(verb.verb)}
                >
                  <span className="bench-verb-name">{verb.name}</span>
                  {verb.enabled && verb.prompt !== null && (
                    <span className="bench-verb-prompt">{verb.prompt}</span>
                  )}
                </button>
                {!verb.enabled && verb.reason !== null && (
                  <p className="bench-reason">{verb.reason}</p>
                )}
              </li>
            ))}
          </ul>

          <button type="button" className="bench-think" disabled={busy} onClick={onThink}>
            Think
            {bench.thinkMinutes > 0 && (
              <span className="dim"> — {duration(bench.thinkMinutes)}</span>
            )}
          </button>
        </>
      ) : bench.knowHow.length === 0 ? (
        <p className="empty">Nothing yet. Try putting things together.</p>
      ) : (
        <ul className="bench-cards">
          {bench.knowHow.map((card) => (
            <li key={card.recipe}>
              <KnowHow
                card={card}
                picks={picks[card.recipe] ?? {}}
                busy={busy}
                onPick={(index, item) => pick(card.recipe, index, item)}
                onMake={() => make(card)}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Things({
  heading,
  things,
  selected,
  onToggle,
}: {
  heading: string;
  things: BenchThing[];
  selected: string[];
  onToggle: (item: string) => void;
}) {
  if (things.length === 0) return null;
  return (
    <>
      <h3>{heading}</h3>
      <ul className="bench-things">
        {things.map((thing) => (
          <li key={thing.item}>
            <button
              type="button"
              className="bench-thing"
              aria-pressed={selected.includes(thing.item)}
              onClick={() => onToggle(thing.item)}
            >
              <span>{thing.name}</span>
              {thing.qty > 1 && <span className="dim"> ×{thing.qty}</span>}
              {thing.equipped && <span className="dim"> (worn)</span>}
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function KnowHow({
  card,
  picks,
  busy,
  onPick,
  onMake,
}: {
  card: Card;
  picks: Picks;
  busy: boolean;
  onPick: (index: number, item: string) => void;
  onMake: () => void;
}) {
  const [open, setOpen] = useState<number | null>(null);

  // Why Make is off, in the card's own words: the `cannot` line when there is
  // one, else what is missing.
  const why = card.ready
    ? null
    : (card.reason ?? (card.missing.length > 0 ? `missing: ${card.missing.join(", ")}` : null));

  return (
    <article className={card.ready ? "card card-ready" : "card"}>
      <header className="card-head">
        <h3>{card.name}</h3>
        {!card.made && <span className="card-new">not yet made</span>}
      </header>
      <ul className="card-parts">
        {card.parts.map((part) => (
          <Part
            key={part.index}
            part={part}
            picked={picks[String(part.index)]}
            open={open === part.index}
            onOpen={() => setOpen(open === part.index ? null : part.index)}
            onPick={(item) => {
              onPick(part.index, item);
              setOpen(null);
            }}
          />
        ))}
      </ul>
      <p className={card.ready ? "card-state card-ok" : "card-state card-no"}>
        {card.ready ? `✓ all here — takes ${duration(card.minutes)}` : `✗ ${why ?? "not yet"}`}
      </p>
      <button type="button" className="bench-make" disabled={busy || !card.ready} onClick={onMake}>
        Make
      </button>
    </article>
  );
}

function Part({
  part,
  picked,
  open,
  onOpen,
  onPick,
}: {
  part: CardPart;
  picked: string | undefined;
  open: boolean;
  onOpen: () => void;
  onPick: (item: string) => void;
}) {
  // What Make will use: the player's tap if there is one, else what the
  // engine says it would pick. The list of other ways to fill it is the
  // engine's too; this only looks names up.
  const options = [
    ...(part.using === null ? [] : [{ item: part.using, name: part.usingName ?? part.label }]),
    ...part.alternatives,
  ];
  const using = options.find((one) => one.item === picked) ?? options[0];
  const called = using?.name ?? part.label;
  const count = part.qty > 1 ? ` ×${part.qty}` : "";
  const swappable = part.alternatives.length > 0;

  return (
    <li className="card-part">
      {swappable ? (
        <button
          type="button"
          className="card-swap"
          aria-expanded={open}
          aria-label={`${called}${count} ⇄ tap to use something else`}
          onClick={onOpen}
        >
          {called}
          {count} ⇄
        </button>
      ) : (
        <span>
          {called}
          {count}
        </span>
      )}
      {part.tool && <span className="dim"> (kept)</span>}
      {open && (
        <ul className="card-options" aria-label={`Use what for ${part.label}`}>
          {options.map((option) => (
            <li key={option.item}>
              <button
                type="button"
                className="card-option"
                aria-pressed={option.item === using?.item}
                onClick={() => onPick(option.item)}
              >
                {option.name}
                {"qty" in option && option.qty > 1 && <span className="dim"> ×{option.qty}</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}
