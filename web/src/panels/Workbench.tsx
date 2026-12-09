/**
 * The crafting Workbench.
 *
 * Draws `view.workbench` and answers with `craft`, `make` and `think`
 * actions. It matches no recipe, picks no part, and decides nothing about
 * readiness: which part Make would use and what else could fill it, whether a
 * card is ready and what it is missing all arrive from the engine's
 * projection. The only state kept here is what the player has tapped and not
 * yet sent: one list, and a toggle saying whether a tap marks a thing "to use"
 * or "to work on" (ADR-0022, docs/15 § Trying something). What lights up
 * for the role in hand is set arithmetic on the opaque groups the engine sends
 * (`litForUsing`, `litForTargets` in `crafting.ts`).
 *
 * Built for a thumb first: every control is a button at least 2.75rem tall,
 * every reason is printed rather than hidden behind a hover, and what to try and what is known
 * are a view each, not side by side.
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

/** Which role a tap puts a thing in: to use, or to work on. */
export type Role = "use" | "on";

/**
 * What the player has tapped and not yet sent. Kept by the caller when it
 * wants the picks to outlive the Workbench being closed and opened again.
 */
export interface BenchPicks {
  using: string[];
  targets: string[];
  role: Role;
}

export const NO_PICKS: BenchPicks = { using: [], targets: [], role: "use" };

/**
 * The picks the bench can still honour: a thing that has gone from the bench
 * is not picked (and does not come back picked if it returns), and a thing
 * held singly can be in one role only, so it keeps Use.
 */
function tidy(picks: BenchPicks, things: BenchThing[]): BenchPicks {
  const held = new Map(things.map((one) => [one.item, one]));
  const using = picks.using.filter((item) => held.has(item));
  const targets = picks.targets.filter(
    (item) => held.has(item) && ((held.get(item)?.qty ?? 0) >= 2 || !using.includes(item)),
  );
  if (using.length === picks.using.length && targets.length === picks.targets.length) return picks;
  return { ...picks, using, targets };
}

/** The same things picked, whatever order they were tapped in. */
function sameThings(a: string[], b: string[]): boolean {
  return a.length === b.length && [...a].sort().join("\n") === [...b].sort().join("\n");
}

/** "knife, flint", or "nothing". */
function said(names: string[]): string {
  return names.length === 0 ? "nothing" : names.join(", ");
}

export function Workbench({
  bench,
  busy,
  latest,
  choose = null,
  answered = null,
  picks: lifted,
  onPicks,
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
  /**
   * The answer to the last Try, when one has arrived: a new `id` for each frame
   * that answers a `craft` action, and whether it made something
   * (`craft.made`). Only such a frame, and only when it made something, clears
   * the picks; a refused action, a Make or a Think never does.
   */
  answered?: { id: number; made: boolean } | null;
  /** The picks, when the caller keeps them (see `onPicks`). */
  picks?: BenchPicks;
  /** Replaces the picks; given with `picks`. A function so taps never race. */
  onPicks?: (update: (current: BenchPicks) => BenchPicks) => void;
  onCraft: (using: string[], targets: string[], choice?: number) => void;
  onMake: (recipe: string, using: Picks) => void;
  onThink: () => void;
}) {
  const [tab, setTab] = useState<"try" | "know">("try");
  const own = useState<BenchPicks>(NO_PICKS);
  const [kept, setKept] =
    lifted !== undefined && onPicks !== undefined ? [lifted, onPicks] : own;
  const role = kept.role;
  // The attempt last sent, which a `craft.choose` is an answer to.
  const [sent, setSent] = useState<{ using: string[]; targets: string[] } | null>(null);
  const [picks, setPicks] = useState<Record<string, Picks>>({});
  // Where the player last acted, so the result is drawn there: "try" for the
  // controls and Think, a recipe id for a Make from its card.
  const [at, setAt] = useState<string | null>(null);
  // Things that were not on the bench the last time it changed.
  const [fresh, setFresh] = useState<string[]>([]);
  const seen = useRef<Set<string> | null>(null);
  // The answer last acted on, so a remount does not act on it again.
  const answeredId = useRef<number | null>(answered?.id ?? null);

  const things = [...bench.pack, ...bench.around];
  useEffect(() => {
    const now = new Set(things.map((one) => one.item));
    const before = seen.current;
    seen.current = now;
    if (before !== null) setFresh([...now].filter((item) => !before.has(item)));
  }, [bench]);

  // Whatever has gone from the bench since it was tapped is not picked.
  const tidied = tidy(kept, things);
  const usingNow = tidied.using;
  const targetsNow = tidied.targets;
  useEffect(() => {
    setKept((current) => tidy(current, things));
  }, [bench]);
  const named = (items: string[]) =>
    items
      .map((item) => things.find((one) => one.item === item)?.name)
      .filter((one) => one !== undefined);

  // What lights up: the documented rule for the role being chosen, on the
  // engine's opaque groups.
  const lit =
    role === "use"
      ? litForUsing(things, usingNow, targetsNow)
      : litForTargets(things, usingNow, targetsNow);

  /**
   * A tap. In the role the thing is already in, it is let go. In the other
   * role it moves over, unless there is enough of it to be both (a thing
   * held in twos or more carries both marks: flint struck on flint).
   */
  function toggle(thing: BenchThing): void {
    setKept((current) => {
      const mine = role === "use" ? "using" : "targets";
      const theirs = role === "use" ? "targets" : "using";
      if (current[mine].includes(thing.item)) {
        return { ...current, [mine]: current[mine].filter((one) => one !== thing.item) };
      }
      return {
        ...current,
        [mine]: [...current[mine], thing.item],
        [theirs]:
          thing.qty < 2 ? current[theirs].filter((one) => one !== thing.item) : current[theirs],
      };
    });
  }

  function setRole(next: Role): void {
    setKept((current) => ({ ...current, role: next }));
  }

  function clear(): void {
    setKept(() => NO_PICKS);
    setSent(null);
  }

  function craft(choice?: number): void {
    setAt("try");
    if (choice === undefined) setSent({ using: usingNow, targets: targetsNow });
    const attempt =
      choice === undefined || sent === null ? { using: usingNow, targets: targetsNow } : sent;
    onCraft(attempt.using, attempt.targets, choice);
  }

  // The answer to a try arrived: if it made something the bench is clear for
  // the next idea. Anything else (a miss, a refusal, a question) leaves the
  // picks, so one thing can be changed and tried again.
  useEffect(() => {
    if (answered === null || answered.id === answeredId.current) return;
    answeredId.current = answered.id;
    if (answered.made) clear();
  }, [answered]);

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

  const empty = usingNow.length + targetsNow.length === 0;

  return (
    <section className="panel bench" aria-labelledby="bench-heading">
      <h2 id="bench-heading">Workbench</h2>

      {latest.length > 0 && !hostsResult && <Result lines={latest} />}

      {tab === "try" ? (
        <>
          <div
            className="bench-roles bench-roles-sticky"
            role="radiogroup"
            aria-label="Role"
            onKeyDown={(event) => {
              if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
              event.preventDefault();
              const next = role === "use" ? "on" : "use";
              setRole(next);
              const radios = event.currentTarget.querySelectorAll<HTMLElement>("[role=radio]");
              radios[next === "use" ? 0 : 1]?.focus();
            }}
          >
            <button
              type="button"
              role="radio"
              aria-checked={role === "use"}
              tabIndex={role === "use" ? 0 : -1}
              className="bench-role bench-role-use"
              onClick={() => setRole("use")}
            >
              <span aria-hidden="true">● </span>Use
            </button>
            <button
              type="button"
              role="radio"
              aria-checked={role === "on"}
              tabIndex={role === "on" ? 0 : -1}
              className="bench-role bench-role-on"
              onClick={() => setRole("on")}
            >
              <span aria-hidden="true">◆ </span>On
            </button>
          </div>
          <p className="bench-hint dim">
            {role === "use"
              ? "Tap what to use: the knife, the flint…"
              : "Tap what to use it on: the husk, the tinder…"}
          </p>

          <Things
            heading="In your pack"
            role={role}
            things={bench.pack}
            using={usingNow}
            targets={targetsNow}
            lit={lit}
            fresh={fresh}
            busy={busy}
            onToggle={toggle}
          />
          <Things
            heading="Around you"
            role={role}
            things={bench.around}
            using={usingNow}
            targets={targetsNow}
            lit={lit}
            fresh={fresh}
            busy={busy}
            onToggle={toggle}
          />
          {things.length === 0 && <p className="empty">You have nothing to work with.</p>}

          <p className="bench-summary" aria-live="polite">
            {empty ? (
              <span className="dim">Nothing picked yet.</span>
            ) : (
              <>
                <span className="bench-summary-use">
                  <span aria-hidden="true">● </span>Use: {said(named(usingNow))}
                </span>
                <span className="dim"> · </span>
                <span className="bench-summary-on">
                  <span aria-hidden="true">◆ </span>On: {said(named(targetsNow))}
                </span>
              </>
            )}
          </p>
          <div className="bench-actions">
            {/* aria-disabled, not disabled: the button keeps focus when the
                answer clears the picks, so a keyboard player is not dropped. */}
            <button
              type="button"
              className={busy || empty ? "bench-go bench-go-idle" : "bench-go bench-go-ready"}
              aria-disabled={busy || empty}
              onClick={() => {
                if (!busy && !empty) craft();
              }}
            >
              Try it
            </button>
            <button
              type="button"
              className="bench-clear"
              aria-disabled={busy || empty}
              onClick={() => {
                if (!busy && !empty) clear();
              }}
            >
              Clear
            </button>
          </div>

          {at === "try" && (
            <>
              {asking !== null && (
                <Which options={asking} busy={busy} onChoose={(index) => craft(index)} />
              )}
              {latest.length > 0 && <Result lines={latest} />}
            </>
          )}

          <div className="bench-more">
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
            <button type="button" className="bench-know" onClick={() => setTab("know")}>
              Know-how{bench.knowHow.length > 0 ? ` (${bench.knowHow.length})` : ""}
            </button>
          </div>
        </>
      ) : (
        <>
          <button type="button" className="bench-know" onClick={() => setTab("try")}>
            ‹ Back to the bench
          </button>
          {bench.knowHow.length === 0 ? (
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
        </>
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
  role,
  things,
  using,
  targets,
  lit,
  fresh,
  busy,
  onToggle,
}: {
  heading: string;
  /** The role in hand: what a tap on an unpicked thing would make it. */
  role: Role;
  things: BenchThing[];
  /** Picked to use: yellow, solid border, ●. */
  using: string[];
  /** Picked to work on: blue, hatched, ◆. */
  targets: string[];
  /** What goes with the picks so far by the documented rule: green. */
  lit: Set<string>;
  fresh: string[];
  /** Picking waits while the engine is working. */
  busy: boolean;
  onToggle: (thing: BenchThing) => void;
}) {
  if (things.length === 0) return null;
  return (
    <>
      <h3>{heading}</h3>
      <ul className="bench-things">
        {things.map((thing) => {
          const use = using.includes(thing.item);
          const on = targets.includes(thing.item);
          // A pick, in either role, beats a light.
          const together = !use && !on && lit.has(thing.item);
          const classes = [
            "bench-thing",
            use ? "bench-thing-use" : "",
            on ? "bench-thing-on" : "",
            use || on ? "bench-thing-picked" : "",
            together ? "bench-thing-lit" : "",
            // What a tap will do, on a thing nothing has been done to yet.
            !use && !on ? `bench-thing-ghost-${role}` : "",
          ]
            .filter((one) => one !== "")
            .join(" ");
          return (
            <li key={thing.item}>
              <button
                type="button"
                className={classes}
                disabled={busy}
                onClick={() => onToggle(thing)}
              >
                {/* Colour is never the only cue: a mark and a word say it too.
                    The ghost is the role a tap would give; the role in hand is
                    already the radio group, so it is hidden from readers. */}
                {!use && !on && (
                  <span className="bench-mark bench-ghost" aria-hidden="true">
                    {role === "use" ? "○" : "◇"}
                  </span>
                )}
                {use && <span className="bench-mark" aria-hidden="true">●</span>}
                {on && <span className="bench-mark" aria-hidden="true">◆</span>}
                {together && <span className="bench-mark" aria-hidden="true">✓</span>}
                <span>{thing.name}</span>
                {thing.qty > 1 && <span className="dim"> ×{thing.qty}</span>}
                {thing.equipped && <span className="dim"> (worn)</span>}
                {use && <span className="bench-role-tag"> use</span>}
                {on && <span className="bench-role-tag"> on</span>}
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
