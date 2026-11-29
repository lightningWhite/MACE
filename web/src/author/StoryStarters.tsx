/**
 * Ways out of the blank page: the Creator's Guide, story shapes and sparks.
 *
 * The same three the terminal offers (`mace.cli.story_screen`), over the same
 * data (`mace.wizard.guide`). Nothing here knows what a question is for or
 * what a shape contains: the wizard sends the prompt, the cards and the line,
 * this file lays them out, and the guide's state goes back with each answer so
 * no conversation is held on this side.
 */

import { useEffect, useState } from "react";

import type {
  GuidePrompt,
  GuideState,
  ShapeCard,
  Shapes,
  Spark,
} from "./protocol";

/** One step of the guide; null when the wizard refused. */
export type GuideCall = (
  state: GuideState | null,
  answer: string,
  move: "next" | "skip" | "back" | "resume",
) => Promise<{ guide: GuideState; prompt: GuidePrompt } | null>;

/** What the starters may ask of the wizard. */
export interface Starters {
  onGuide: GuideCall;
  onShapes: () => Promise<Shapes | null>;
  onApplyShape: (
    shape: string,
    flavour: string | null,
    seed: number,
  ) => Promise<boolean>;
  onSpark: (flavour: string | null, seed: number) => Promise<Spark | null>;
}

export type StarterMode = "guide" | "shapes" | "spark" | null;

/**
 * The three ways in: a friendly panel for a story nobody has started, a
 * quiet row beside one that is under way.
 */
export function StartPanel({
  empty,
  busy,
  onPick,
}: {
  empty: boolean;
  busy: boolean;
  onPick: (mode: Exclude<StarterMode, null>) => void;
}) {
  const buttons = (
    <div className="starter-buttons">
      <button type="button" disabled={busy} onClick={() => onPick("guide")}>
        Start with the guide
      </button>
      <button type="button" disabled={busy} onClick={() => onPick("shapes")}>
        Pick a story shape
      </button>
      <button type="button" disabled={busy} onClick={() => onPick("spark")}>
        Give me a spark
      </button>
    </div>
  );
  if (!empty) {
    return (
      <div className="story-starters quiet-row">
        <span className="dim">Stuck?</span> {buttons}
      </div>
    );
  }
  return (
    <div className="story-starters start-panel" role="group" aria-label="Where to begin">
      <h3>A blank page is the hardest part</h3>
      <p>
        Pick whichever sounds easiest. The guide asks eight short questions and
        writes your answers into a pitch. A shape gives you a spine of beats to
        rename. A spark is just one line to push against. None of it is final:
        every word can be changed afterwards.
      </p>
      {buttons}
    </div>
  );
}

/** The guide, one question at a time. */
export function Guide({
  busy,
  resume,
  onGuide,
  onState,
  onClose,
}: {
  busy: boolean;
  /** Where an earlier visit left off, to pick up from. */
  resume: GuideState | null;
  onGuide: GuideCall;
  onState: (state: GuideState) => void;
  onClose: () => void;
}) {
  const [now, setNow] = useState<{
    guide: GuideState;
    prompt: GuidePrompt;
  } | null>(null);
  const [text, setText] = useState("");

  useEffect(() => {
    let live = true;
    void (resume === null
      ? onGuide(null, "", "next")
      : onGuide(resume, "", "resume")
    ).then((first) => {
      if (live && first !== null) {
        setNow(first);
        onState(first.guide);
      }
    });
    return () => {
      live = false;
    };
    // Once, on opening: the state is carried by `now` after that.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (now === null) return <p className="dim">Opening the guide…</p>;
  const { prompt } = now;

  const go = (answer: string, move: "next" | "skip" | "back") => {
    void onGuide(now.guide, answer, move).then((next) => {
      if (next === null) return;
      setNow(next);
      onState(next.guide);
      setText("");
    });
  };

  return (
    <div className="story-guide" role="group" aria-label="The Creator's Guide">
      {prompt.kind === "done" ? (
        <>
          <p className="story-guide-step">That is the guide</p>
          <p className="story-plan-question">{prompt.text}</p>
          <button type="button" onClick={onClose}>
            Close the guide
          </button>
          <button type="button" className="quiet" onClick={() => go("", "back")}>
            Back
          </button>
        </>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            go(text.trim(), "next");
          }}
        >
          <p className="story-guide-step">
            Step {prompt.step} of {prompt.total} · {prompt.title}
          </p>
          {prompt.note === "" ? null : (
            <p className="story-plan-note" role="status">
              ✓ {prompt.note}
            </p>
          )}
          <p className="story-plan-question">{prompt.text}</p>
          <p className="dim">{prompt.help}</p>
          <p className="story-guide-example">
            <span className="dim">For example:</span> {prompt.example}
          </p>
          <textarea
            className="field-input"
            value={text}
            rows={3}
            autoFocus
            aria-label="Your answer"
            placeholder={prompt.example}
            disabled={busy}
            onChange={(event) => setText(event.target.value)}
          />
          <p className="dim">{prompt.feedsText}</p>
          <div className="story-row-actions">
            <button
              type="button"
              className="quiet"
              disabled={busy || prompt.step === 1}
              onClick={() => go("", "back")}
            >
              Back
            </button>
            <button
              type="button"
              className="quiet"
              disabled={busy}
              onClick={() => go("", "skip")}
            >
              Skip
            </button>
            <button type="submit" disabled={busy || text.trim() === ""}>
              Next
            </button>
            <button type="button" className="quiet" onClick={onClose}>
              Put the guide away
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

/** Cards for the shapes: a name, a line, and the beats it would make. */
export function ShapePicker({
  busy,
  seed,
  list,
  onApply,
  onClose,
}: {
  busy: boolean;
  seed: number;
  list: Shapes | null;
  onApply: (shape: string, flavour: string, seed: number) => Promise<boolean>;
  onClose: () => void;
}) {
  const [flavour, setFlavour] = useState<string | null>(null);
  if (list === null) return <p className="dim">Looking for shapes…</p>;
  const chosen = flavour ?? list.flavours[0]?.id ?? "";
  return (
    <div className="story-shapes" role="group" aria-label="Story shapes">
      <label className="story-flavour">
        Names from{" "}
        <select
          className="field-input"
          value={chosen}
          onChange={(event) => setFlavour(event.target.value)}
        >
          {list.flavours.map((one) => (
            <option key={one.id} value={one.id}>
              {one.label}
            </option>
          ))}
        </select>
      </label>
      <ul className="shape-cards">
        {list.shapes.map((card) => (
          <ShapeCardView
            key={card.id}
            card={card}
            busy={busy}
            onApply={() => onApply(card.id, chosen, seed)}
          />
        ))}
      </ul>
      <button type="button" className="quiet" onClick={onClose}>
        Put the shapes away
      </button>
    </div>
  );
}

function ShapeCardView({
  card,
  busy,
  onApply,
}: {
  card: ShapeCard;
  busy: boolean;
  onApply: () => Promise<boolean>;
}) {
  return (
    <li className="shape-card">
      <h4>{card.name}</h4>
      <p>{card.blurb}</p>
      <ol className="shape-beats">
        {card.beats.map((beat) => (
          <li key={beat.title}>{beat.title}</li>
        ))}
      </ol>
      <button
        type="button"
        disabled={busy}
        aria-label={`Use ${card.name}`}
        onClick={() => void onApply()}
      >
        Use this shape
      </button>
    </li>
  );
}

/** One line to push against, and another when it does not catch. */
export function SparkCard({
  busy,
  list,
  onSpark,
  onClose,
}: {
  busy: boolean;
  list: Shapes | null;
  onSpark: (flavour: string | null, seed: number) => Promise<Spark | null>;
  onClose: () => void;
}) {
  const [flavour, setFlavour] = useState<string | null>(null);
  const [seed, setSeed] = useState(0);
  const [line, setLine] = useState<string | null>(null);
  const chosen = flavour ?? list?.flavours[0]?.id ?? null;

  useEffect(() => {
    if (chosen === null) return;
    let live = true;
    void onSpark(chosen, seed).then((got) => {
      if (live && got !== null) setLine(got.spark);
    });
    return () => {
      live = false;
    };
    // The line follows the palette and the seed; `onSpark` is a stable call.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chosen, seed]);

  return (
    <div className="story-spark" role="group" aria-label="A spark">
      <label className="story-flavour">
        From{" "}
        <select
          className="field-input"
          value={chosen ?? ""}
          onChange={(event) => {
            setFlavour(event.target.value);
            setSeed(0);
          }}
        >
          {(list?.flavours ?? []).map((one) => (
            <option key={one.id} value={one.id}>
              {one.label}
            </option>
          ))}
        </select>
      </label>
      <blockquote className="spark-line">
        {line === null ? "…" : `${line.charAt(0).toUpperCase()}${line.slice(1)}.`}
      </blockquote>
      <div className="story-row-actions">
        <button type="button" disabled={busy} onClick={() => setSeed(seed + 1)}>
          Another
        </button>
        <button type="button" className="quiet" onClick={onClose}>
          That is enough
        </button>
      </div>
    </div>
  );
}
