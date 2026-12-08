/**
 * The crafting Workbench.
 *
 * Draws `view.workbench` and answers with `craft`, `make` and `think`
 * actions. It matches no recipe, picks no part, and decides nothing about
 * readiness: which part Make would use and what else could fill it, whether a
 * card is ready and what it is missing all arrive from the engine's
 * projection. The only state kept here is what the player has tapped and not
 * yet sent: two steps, "use these" and "on those" (ADR-0022). What lights up
 * between the taps is set arithmetic on the opaque groups the engine sends
 * (`litForUsing`, `litForTargets` in `crafting.ts`).
 *
 * Built for a thumb first: every control is a button at least 2.75rem tall,
 * every reason is printed rather than hidden behind a hover, and the two
 * halves (what to try, what is known) are tabs rather than side by side.
 */

import { useEffect, useRef, useState } from "react";

import { litForTargets, litForUsing, way } from "../crafting";
import type { BenchThing, Card, CardPart, ChooseOption, Workbench as Bench } from "../protocol";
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

/**
 * What an attempt's result looks like, wherever it is shown. The same block
 * is drawn below the controls, inside the card that was made, or (when the player
 * has moved off both) at the top, and is scrolled into view when it arrives.
 */
function Result({ lines }: { lines: Line[] }) {
  const here = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const element = here.current;
    if (element !== null && typeof element.scrollIntoView === "function") {
      element.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }, [lines]);
  return (
    <div ref={here} className="bench-latest transcript" role="status" aria-live="polite">
      {lines.map((entry) => (
        <p key={entry.id} className={`line line-${entry.tone}`}>
          {entry.text}
        </p>
      ))}
    </div>
  );
}

/** The two taps of an attempt: what to use, then what to use it on. */
type Step = 1 | 2;

/** The same things picked, whatever order they were tapped in. */
function sameThings(a: string[], b: string[]): boolean {
  return a.length === b.length && [...a].sort().join("\n") === [...b].sort().join("\n");
}

export function Workbench({
  bench,
  busy,
  latest,
  choose = null,
  onCraft,
  onMake,
  onThink,
}: {
  bench: Bench;
  busy: boolean;
  /** What just happened, so the result is on this screen and not under it. */
  latest: Line[];
  /**
   * The options of a `craft.choose` the engine has just asked, or null. The
   * answer is the same attempt sent again with the option's `index`.
   */
  choose?: ChooseOption[] | null;
  onCraft: (using: string[], targets: string[], choice?: number) => void;
  onMake: (recipe: string, using: Picks) => void;
  onThink: () => void;
}) {
  const [tab, setTab] = useState<"try" | "know">("try");
  const [step, setStep] = useState<Step>(1);
  const [using, setUsing] = useState<string[]>([]);
  const [targets, setTargets] = useState<string[]>([]);
  // The attempt last sent, which a `craft.choose` is an answer to.
  const [sent, setSent] = useState<{ using: string[]; targets: string[] } | null>(null);
  const [picks, setPicks] = useState<Record<string, Picks>>({});
  // Where the player last acted, so the result is drawn there: "try" for the
  // controls and Think, a recipe id for a Make from its card.
  const [at, setAt] = useState<string | null>(null);
  // Things that were not on the bench the last time it changed.
  const [fresh, setFresh] = useState<string[]>([]);
  const seen = useRef<Set<string> | null>(null);

  const things = [...bench.pack, ...bench.around];
  useEffect(() => {
    const now = new Set(things.map((one) => one.item));
    const before = seen.current;
    seen.current = now;
    if (before !== null) setFresh([...now].filter((item) => !before.has(item)));
  }, [bench]);

  // Whatever has gone from the bench since it was tapped is not picked.
  const here = new Set(things.map((one) => one.item));
  const usingNow = using.filter((item) => here.has(item));
  const targetsNow = targets.filter((item) => here.has(item));
  const named = (items: string[]) =>
    items.map((item) => things.find((one) => one.item === item)).filter((one) => one !== undefined);

  // What lights up: the documented rule, on the engine's opaque groups.
  const lit =
    step === 1 ? litForUsing(things, usingNow) : litForTargets(things, usingNow, targetsNow);
  const picked = step === 1 ? usingNow : targetsNow;

  function toggle(item: string): void {
    const set = step === 1 ? setUsing : setTargets;
    set((current) =>
      current.includes(item) ? current.filter((one) => one !== item) : [...current, item],
    );
  }

  function clear(): void {
    setUsing([]);
    setTargets([]);
    setSent(null);
    setStep(1);
  }

  function craft(choice?: number): void {
    setAt("try");
    if (choice === undefined) setSent({ using: usingNow, targets: targetsNow });
    const attempt = choice === undefined || sent === null ? { using: usingNow, targets: targetsNow } : sent;
    onCraft(attempt.using, attempt.targets, choice);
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
    setAt(recipe);
    onMake(recipe, standing(card, picks[recipe] ?? {}));
    setPicks(({ [recipe]: _sent, ...rest }) => rest);
  }

  // Whether the result is drawn where the player tapped, and not up here.
  const hostsResult =
    (tab === "try" && at === "try") ||
    (tab === "know" && bench.knowHow.some((card) => card.recipe === at));

  // The question stands only while the picks are still the ones it was asked of.
  const asking =
    choose !== null &&
    sent !== null &&
    sameThings(sent.using, usingNow) &&
    sameThings(sent.targets, targetsNow)
      ? choose
      : null;

  return (
    <section className="panel bench" aria-labelledby="bench-heading">
      <h2 id="bench-heading">Workbench</h2>

      {latest.length > 0 && !hostsResult && <Result lines={latest} />}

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
          <h3 className="bench-step" aria-live="polite">
            {step === 1 ? "Step 1 of 2 — Use…" : "Step 2 of 2 — …on"}
          </h3>

          {step === 2 && (
            <p className="bench-chips" aria-label="You are using">
              <span className="dim">Using</span>
              {usingNow.length === 0 ? (
                <span className="bench-chip bench-chip-none">nothing</span>
              ) : (
                named(usingNow).map((one) => (
                  <span key={one.item} className="bench-chip">
                    {one.name}
                  </span>
                ))
              )}
            </p>
          )}

          <div className="bench-actions">
            {step === 1 ? (
              <>
                <button
                  type="button"
                  className="bench-go"
                  disabled={busy || usingNow.length === 0}
                  onClick={() => setStep(2)}
                >
                  Next: use on…
                </button>
                <button
                  type="button"
                  className="bench-skip"
                  disabled={busy}
                  onClick={() => {
                    setUsing([]);
                    setStep(2);
                  }}
                >
                  Skip: use nothing
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="bench-go"
                  disabled={busy || usingNow.length + targetsNow.length === 0}
                  onClick={() => craft()}
                >
                  Try it
                </button>
                <button
                  type="button"
                  className="bench-back"
                  disabled={busy}
                  onClick={() => setStep(1)}
                >
                  Back
                </button>
              </>
            )}
            <button
              type="button"
              className="bench-clear"
              disabled={usingNow.length + targetsNow.length === 0 && step === 1}
              onClick={clear}
            >
              Clear
            </button>
            <button
              type="button"
              className="bench-think"
              disabled={busy}
              onClick={() => {
                setAt("try");
                onThink();
              }}
            >
              Think
              {bench.thinkMinutes > 0 && (
                <span className="dim"> — {duration(bench.thinkMinutes)}</span>
              )}
            </button>
          </div>

          {at === "try" && (
            <>
              {asking !== null && (
                <Which
                  options={asking}
                  busy={busy}
                  onChoose={(index) => craft(index)}
                />
              )}
              {latest.length > 0 && <Result lines={latest} />}
            </>
          )}

          <p className="bench-selection" aria-live="polite">
            {picked.length === 0 ? (
              <span className="dim">
                {step === 1
                  ? "Tap what to use: the knife, the flint…"
                  : "Tap what to use it on: the husk, the tinder…"}
              </span>
            ) : (
              <span>{step === 1 ? "Using" : "On"}: {named(picked).map((one) => one.name).join(", ")}</span>
            )}
          </p>

          <Things
            heading="In your pack"
            things={bench.pack}
            picked={picked}
            lit={lit}
            using={step === 2 ? usingNow : []}
            fresh={fresh}
            onToggle={toggle}
          />
          <Things
            heading="Around you"
            things={bench.around}
            picked={picked}
            lit={lit}
            using={step === 2 ? usingNow : []}
            fresh={fresh}
            onToggle={toggle}
          />
          {things.length === 0 && <p className="empty">You have nothing to work with.</p>}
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
                result={at === card.recipe && latest.length > 0 ? latest : null}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** The engine asked which of several recipes was meant, in the verbs' words. */
function Which({
  options,
  busy,
  onChoose,
}: {
  options: ChooseOption[];
  busy: boolean;
  onChoose: (index: number) => void;
}) {
  return (
    <div className="bench-which" role="group" aria-label="Which did you mean?">
      <p className="bench-which-ask">That could mean more than one thing. Which did you mean?</p>
      <ul className="bench-options">
        {options.map((option) => (
          <li key={option.index}>
            <button
              type="button"
              className="bench-option"
              disabled={busy}
              onClick={() => onChoose(option.index)}
            >
              <span className="bench-verb-name">{way(option)}</span>
              {option.prompt !== undefined && (
                <span className="bench-verb-prompt">{option.prompt}</span>
              )}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Things({
  heading,
  things,
  picked,
  lit,
  using,
  fresh,
  onToggle,
}: {
  heading: string;
  things: BenchThing[];
  /** Picked in the step being done: yellow. */
  picked: string[];
  /** What goes with the picks so far by the documented rule: green. */
  lit: Set<string>;
  /** Picked to use, shown on the second step so it is not forgotten. */
  using: string[];
  fresh: string[];
  onToggle: (item: string) => void;
}) {
  if (things.length === 0) return null;
  return (
    <>
      <h3>{heading}</h3>
      <ul className="bench-things">
        {things.map((thing) => {
          const chosen = picked.includes(thing.item);
          // A pick beats a light.
          const together = !chosen && lit.has(thing.item);
          const classes = [
            "bench-thing",
            chosen ? "bench-thing-picked" : "",
            together ? "bench-thing-lit" : "",
          ]
            .filter((one) => one !== "")
            .join(" ");
          return (
            <li key={thing.item}>
              <button
                type="button"
                className={classes}
                aria-pressed={chosen}
                onClick={() => onToggle(thing.item)}
              >
                {/* Colour is never the only cue: a mark says it too. */}
                {chosen && <span className="bench-mark" aria-hidden="true">●</span>}
                {together && <span className="bench-mark" aria-hidden="true">✓</span>}
                <span>{thing.name}</span>
                {thing.qty > 1 && <span className="dim"> ×{thing.qty}</span>}
                {thing.equipped && <span className="dim"> (worn)</span>}
                {using.includes(thing.item) && <span className="dim"> (using)</span>}
                {fresh.includes(thing.item) && <span className="bench-new"> new</span>}
                {together && <span className="visually-hidden"> (goes with what you picked)</span>}
              </button>
            </li>
          );
        })}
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
  result,
}: {
  card: Card;
  picks: Picks;
  busy: boolean;
  onPick: (index: number, item: string) => void;
  onMake: () => void;
  /** What happened when this card was made, drawn under its Make button. */
  result: Line[] | null;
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
      <ul className="card-roles">
        {(
          [
            ["using", "Use:"],
            ["target", "On:"],
          ] as const
        ).map(([role, said]) => {
          const parts = card.parts.filter((part) => part.role === role);
          if (parts.length === 0) return null;
          return (
            <li key={role} className="card-role">
              <span className="card-role-name">{said}</span>
              <ul className="card-parts">
                {parts.map((part) => (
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
            </li>
          );
        })}
      </ul>
      <p className={card.ready ? "card-state card-ok" : "card-state card-no"}>
        {card.ready ? `✓ all here — takes ${duration(card.minutes)}` : `✗ ${why ?? "not yet"}`}
      </p>
      <button type="button" className="bench-make" disabled={busy || !card.ready} onClick={onMake}>
        Make
      </button>
      {result !== null && <Result lines={result} />}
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
      {!part.consumed && <span className="dim"> (kept)</span>}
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
