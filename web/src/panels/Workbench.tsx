/**
 * The crafting Workbench.
 *
 * Draws `view.workbench` and answers with `craft`, `make` and `think`
 * actions. It matches no recipe, picks no part, and decides nothing about
 * readiness: which part Make would use and what else could fill it, whether a
 * card is ready and what it is missing all arrive from the engine's
 * projection. The only state kept here is what the player has tapped and not
 * yet sent: one list, and which of two boxes, Use or On, a tap fills
 * (ADR-0022, docs/15 § Trying something). What lights up for the box being
 * filled is set arithmetic on the opaque groups the engine sends
 * (`litForUsing`, `litForTargets`, `onlyTargetsLeft` in `crafting.ts`).
 *
 * Built for a thumb first: every control is a button at least 2.75rem tall,
 * every reason is printed rather than hidden behind a hover, and what to try
 * and what is known are a view each, not side by side. The picks read back as
 * a sentence in a tray pinned under the list, and every thing is the same
 * size whatever is picked, so the list never jumps (docs/plans/crafting.md 4f).
 */

import { useCallback, useEffect, useId, useRef, useState } from "react";

import { litForTargets, litForUsing, onlyTargetsLeft, way } from "../crafting";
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

/** "the dry grass": a thing as a sentence names it. */
function the(name: string): string {
  return `the ${name.toLowerCase()}`;
}

/** "a", "a and b", "a, b and c". */
function join(parts: string[]): string {
  return parts.length < 2
    ? parts.join("")
    : `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

/** Whether the explainer has been shown on this device. A browser with no storage shows it each time. */
const HELP_KEY = "mace:bench-help";

function helpSeen(): boolean {
  try {
    return window.localStorage.getItem(HELP_KEY) === "1";
  } catch {
    return false;
  }
}

function helpShown(): void {
  try {
    window.localStorage.setItem(HELP_KEY, "1");
  } catch {
    // No storage: it is shown again next time, which is harmless.
  }
}

/** Whether the tray is shrunk on this device: "shrunk", or nothing stored for open. */
const TRAY_KEY = "mace:bench-tray";

function traySaved(): boolean {
  try {
    return window.localStorage.getItem(TRAY_KEY) === "shrunk";
  } catch {
    return false;
  }
}

function traySave(shrunk: boolean): void {
  try {
    if (shrunk) window.localStorage.setItem(TRAY_KEY, "shrunk");
    else window.localStorage.removeItem(TRAY_KEY);
  } catch {
    // No storage: the tray opens again next time, which is harmless.
  }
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
  // Why the bench moved to On by itself, until the next tap.
  const [note, setNote] = useState("");
  // The explainer opens by itself the first time the bench is opened here.
  const [help, setHelp] = useState(() => !helpSeen());
  // The tray shrunk to the sentence and Try, remembered on this device.
  const [shrunk, setShrunk] = useState(traySaved);
  const bodyId = useId();
  function shrink(next: boolean): void {
    setShrunk(next);
    traySave(next);
  }
  const helpButton = useRef<HTMLButtonElement | null>(null);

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
  const chipsOf = (items: string[]) =>
    items.flatMap((item) => {
      const name = things.find((one) => one.item === item)?.name;
      return name === undefined ? [] : [{ item, name }];
    });

  // Stable, so the sheet adds its Escape listener once and not on every render.
  const shutHelp = useCallback((): void => {
    helpShown();
    setHelp(false);
    helpButton.current?.focus();
  }, []);

  // What lights up: the documented rule for the role being chosen, on the
  // engine's opaque groups.
  const lit =
    role === "use"
      ? litForUsing(things, usingNow, targetsNow)
      : litForTargets(things, usingNow, targetsNow);
  // The key explains the ✦, which a picked thing never shows.
  const hinting = [...lit].some((item) => !usingNow.includes(item) && !targetsNow.includes(item));

  /**
   * A tap. In the box the thing is already in, it is let go. In the other
   * box it moves over, unless there is enough of it to be both (a thing
   * held in twos or more carries both marks: flint struck on flint).
   *
   * The one time the bench changes box by itself: a tap that adds to Use while
   * On is empty, when `onlyTargetsLeft` says nothing else could go with the
   * Use picks and something could be worked on. The note says why.
   */
  function toggle(thing: BenchThing): void {
    setNote("");
    const mine = role === "use" ? usingNow : targetsNow;
    const theirs = role === "use" ? targetsNow : usingNow;
    const adding = role === "use" && !mine.includes(thing.item);
    // Judged on what the bench will hold after this tap.
    const nextMine = mine.includes(thing.item)
      ? mine.filter((one) => one !== thing.item)
      : [...mine, thing.item];
    const nextTheirs =
      !mine.includes(thing.item) && thing.qty < 2
        ? theirs.filter((one) => one !== thing.item)
        : theirs;
    const nextUsing = role === "use" ? nextMine : nextTheirs;
    const nextTargets = role === "use" ? nextTheirs : nextMine;
    const over =
      adding && nextTargets.length === 0 && onlyTargetsLeft(things, nextUsing, nextTargets);
    if (over) {
      // The note is in the part that hides, so it must be seen.
      setShrunk(false);
      const names = named(nextUsing).map(the);
      setNote(
        `Nothing else goes with ${join(names)}. Now tap what to use ${
          names.length === 1 ? "it" : "them"
        } on.`,
      );
    }
    setKept((current) => {
      const mine = role === "use" ? "using" : "targets";
      const theirs = role === "use" ? "targets" : "using";
      const next = over ? { role: "on" as Role } : {};
      if (current[mine].includes(thing.item)) {
        return { ...current, [mine]: current[mine].filter((one) => one !== thing.item) };
      }
      return {
        ...current,
        ...next,
        [mine]: [...current[mine], thing.item],
        [theirs]:
          thing.qty < 2 ? current[theirs].filter((one) => one !== thing.item) : current[theirs],
      };
    });
  }

  /** A chip tapped: that thing comes out of its box. */
  function letGo(which: "using" | "targets", item: string): void {
    setNote("");
    setKept((current) => ({ ...current, [which]: current[which].filter((one) => one !== item) }));
  }

  function setRole(next: Role): void {
    setNote("");
    setKept((current) => ({ ...current, role: next }));
  }

  function clear(): void {
    setNote("");
    setKept(() => NO_PICKS);
    setSent(null);
  }

  function craft(choice?: number): void {
    setNote("");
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
  const lead = usingNow.length > 0 ? usingNow : targetsNow;

  return (
    <section className="panel bench" aria-labelledby="bench-heading">
      <div className="bench-top">
        <h2 id="bench-heading">Workbench</h2>
        <button
          type="button"
          ref={helpButton}
          className="bench-help-button"
          aria-label="How the workbench works"
          onClick={() => setHelp(true)}
        >
          ?
        </button>
        {tab === "try" ? (
          <button type="button" className="bench-know" onClick={() => setTab("know")}>
            Know-how{bench.knowHow.length > 0 ? ` (${bench.knowHow.length})` : ""}
          </button>
        ) : (
          <button type="button" className="bench-know" onClick={() => setTab("try")}>
            ‹ Back to the bench
          </button>
        )}
      </div>

      {help && <HelpSheet onClose={shutHelp} />}

      {tab === "try" ? (
        <>
          <div className="bench-list">
            {latest.length > 0 && !hostsResult && <Result lines={latest} />}

            {hinting && lead.length > 0 && (
              <p className="bench-key">
                <span aria-hidden="true">✦ </span>might go with {join(named(lead).map(the))}
              </p>
            )}

            <Things
              heading="In your pack"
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
              things={bench.around}
              using={usingNow}
              targets={targetsNow}
              lit={lit}
              fresh={fresh}
              busy={busy}
              onToggle={toggle}
            />
            {things.length === 0 && <p className="empty">You have nothing to work with.</p>}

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
            </div>
          </div>

          <div className="bench-tray" role="group" aria-label="What you are trying">
            <button
              type="button"
              className="bench-tray-handle"
              aria-expanded={!shrunk}
              aria-controls={bodyId}
              onClick={() => shrink(!shrunk)}
            >
              <span aria-hidden="true">{shrunk ? "▴" : "▾"}</span>
              <span className="bench-tray-handle-label">{shrunk ? "Show all" : "Shrink"}</span>
            </button>

            {/* The question is outside the part that hides: a player must always see it. */}
            {at === "try" && asking !== null && (
              <div className="bench-tray-which">
                <Which options={asking} busy={busy} onChoose={(index) => craft(index)} />
              </div>
            )}

            {shrunk && at === "try" && latest.length > 0 && (
              <div role="status" aria-live="polite">
                <button
                  type="button"
                  className="bench-tray-glance"
                  onClick={() => shrink(false)}
                >
                  {latest[0]?.text}
                </button>
              </div>
            )}

            <div id={bodyId} className="bench-tray-body" hidden={shrunk}>
              {!shrunk && at === "try" && latest.length > 0 && (
                <div className="bench-tray-said">
                  <Result lines={latest} />
                </div>
              )}

              <div
                className="bench-boxes"
                role="radiogroup"
                aria-label="Fill which box"
                onKeyDown={(event) => {
                  // Only the radios own the arrows; a chip keeps its own focus.
                  const target = event.target as HTMLElement;
                  if (target.getAttribute("role") !== "radio") return;
                  if (!["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) return;
                  event.preventDefault();
                  const next = role === "use" ? "on" : "use";
                  setRole(next);
                  const radios = event.currentTarget.querySelectorAll<HTMLElement>("[role=radio]");
                  radios[next === "use" ? 0 : 1]?.focus();
                }}
              >
                <Box
                  which="use"
                  active={role === "use"}
                  picked={chipsOf(usingNow)}
                  ask={usingNow.length > 0 ? "Tap more to use with it" : "Tap things to use"}
                  onFill={() => setRole("use")}
                  onLetGo={(item) => letGo("using", item)}
                  busy={busy}
                />
                <span className="bench-arrow" aria-hidden="true">
                  →
                </span>
                <Box
                  which="on"
                  active={role === "on"}
                  picked={chipsOf(targetsNow)}
                  ask={
                    targetsNow.length > 0
                      ? "Tap more to work on"
                      : usingNow.length > 0
                        ? "Now tap what to use them on"
                        : "Tap what to use them on"
                  }
                  onFill={() => setRole("on")}
                  onLetGo={(item) => letGo("targets", item)}
                  busy={busy}
                />
              </div>

              <p className="bench-note" aria-live="polite">
                {note}
              </p>
            </div>

            <p className="bench-sentence" aria-live="polite">
              {empty ? (
                <span className="dim">Nothing picked yet.</span>
              ) : (
                <>
                  Use {usingNow.length > 0 ? join(named(usingNow).map(the)) : "nothing"} on{" "}
                  {targetsNow.length > 0 ? `${join(named(targetsNow).map(the))}.` : "…"}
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
          </div>
        </>
      ) : (
        <>
          {latest.length > 0 && !hostsResult && <Result lines={latest} />}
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

/**
 * One of the two boxes, Use or On: a radio saying which one a tap fills, with
 * what is in it as chips. A chip is a button of its own, so it sits beside the
 * radio and not inside it; the radio stretches over the box so the whole box
 * is the target.
 */
function Box({
  which,
  active,
  picked,
  ask,
  busy,
  onFill,
  onLetGo,
}: {
  which: Role;
  active: boolean;
  picked: { item: string; name: string }[];
  /** What to do next, said while this box is the one being filled. */
  ask: string;
  busy: boolean;
  onFill: () => void;
  onLetGo: (item: string) => void;
}) {
  const label = which === "use" ? "Use" : "On";
  const said = `bench-box-say-${which}`;
  return (
    <div
      className={`bench-box bench-box-${which}${active ? " bench-box-active" : ""}`}
    >
      <button
        type="button"
        role="radio"
        aria-checked={active}
        aria-describedby={said}
        tabIndex={active ? 0 : -1}
        className="bench-box-radio"
        onClick={onFill}
      >
        <span aria-hidden="true">{which === "use" ? "●" : "◆"} </span>
        {label}
      </button>
      {picked.length > 0 && (
        <span className="bench-chips">
          {picked.map((one) => (
            <button
              key={one.item}
              type="button"
              className="bench-chip"
              disabled={busy}
              aria-label={`Take ${one.name} out of ${label}`}
              onClick={() => onLetGo(one.item)}
            >
              {one.name}
            </button>
          ))}
        </span>
      )}
      <span id={said} className="bench-box-say">
        {active ? ask : picked.length > 0 ? "" : "Tap here, then pick"}
      </span>
    </div>
  );
}

/** The three steps, and what the ✦ means. Closes with its button, Escape or the scrim. */
function HelpSheet({ onClose }: { onClose: () => void }) {
  const done = useRef<HTMLButtonElement | null>(null);
  // Once, when the sheet opens: a re-render must not pull focus back.
  useEffect(() => {
    done.current?.focus();
  }, []);
  // The latest close, so the listener below is added once and not per render.
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const pressed = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        close.current();
      }
    };
    // Capture, so Escape closes the sheet before anything beneath it sees it.
    window.addEventListener("keydown", pressed, true);
    return () => window.removeEventListener("keydown", pressed, true);
  }, []);
  return (
    <div
      className="bench-help-scrim"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="bench-help"
        role="dialog"
        aria-modal="true"
        aria-labelledby="bench-help-title"
      >
        <h3 id="bench-help-title">How the workbench works</h3>
        <div className="bench-help-step">
          <div className="bench-help-mini" aria-hidden="true">
            <span className="bench-help-use">● Knife</span>
            <span className="bench-help-use">● Flint</span>
          </div>
          <p>
            <b>1. Pick what to use.</b> The Use box is ready first. Tap one thing, or a few that
            work together.
          </p>
        </div>
        <div className="bench-help-step">
          <div className="bench-help-mini" aria-hidden="true">
            <span className="bench-help-on">◆ Dry grass</span>
          </div>
          <p>
            <b>2. Pick what to use it on.</b> Tap the On box, then the thing you want to work on.
          </p>
        </div>
        <div className="bench-help-step">
          <div className="bench-help-mini" aria-hidden="true">
            <span className="bench-help-try">Try it</span>
          </div>
          <p>
            <b>3. Try it.</b> It reads as a sentence before you do. The game tells you if
            you&rsquo;re close.
          </p>
        </div>
        <div className="bench-help-step">
          <div className="bench-help-mini" aria-hidden="true">
            <span>✦ Stick</span>
          </div>
          <p>
            A faint <b>✦</b> marks things that might go with what you&rsquo;ve picked. It&rsquo;s a
            nudge, not a promise.
          </p>
        </div>
        <button type="button" ref={done} className="bench-go bench-go-ready" onClick={onClose}>
          Got it
        </button>
      </div>
    </div>
  );
}

function Things({
  heading,
  things,
  using,
  targets,
  lit,
  fresh,
  busy,
  onToggle,
}: {
  heading: string;
  things: BenchThing[];
  /** Picked to use: amber, ●. */
  using: string[];
  /** Picked to work on: hatched blue, ◆. */
  targets: string[];
  /** What goes with the picks so far by the documented rule: a faint ✦. */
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
          // A pick, in either box, beats a hint.
          const hint = !use && !on && lit.has(thing.item);
          // The same footprint whatever happens to it: only colour and the
          // right-edge slot change.
          const classes = [
            "bench-thing",
            use ? "bench-thing-use" : "",
            on ? "bench-thing-on" : "",
            use || on ? "bench-thing-picked" : "",
            hint ? "bench-thing-lit" : "",
          ]
            .filter((one) => one !== "")
            .join(" ");
          const slot = use && on ? "●◆" : use ? "●" : on ? "◆" : hint ? "✦" : "";
          return (
            <li key={thing.item}>
              <button
                type="button"
                className={classes}
                aria-pressed={use || on}
                disabled={busy}
                onClick={() => onToggle(thing)}
              >
                <span className="bench-thing-name">
                  {thing.name}
                  {thing.qty > 1 && <span className="dim"> ×{thing.qty}</span>}
                  {thing.equipped && <span className="dim"> (worn)</span>}
                </span>
                {fresh.includes(thing.item) && <span className="bench-new"> new</span>}
                <span className="bench-slot" aria-hidden="true">
                  {slot}
                </span>
                {/* Colour is never the only cue. */}
                {(use || on || hint) && (
                  <span className="visually-hidden">
                    {use && on
                      ? ". Picked to use and to use on"
                      : use
                        ? ". Picked to use"
                        : on
                          ? ". Picked to use on"
                          : ". Might go with your picks"}
                  </span>
                )}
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
