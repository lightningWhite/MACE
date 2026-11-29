/**
 * The Story screen: what an author means to build, beside how far they are.
 *
 * The same screen the terminal draws (`mace.cli.story_screen`), over the same
 * data. Nothing here knows what a beat is *for*: the wizard sent the beats in
 * tree order with their depth, which are built, what a stub became, and what
 * planning backwards asks next; this file lays them out and sends back one
 * small edit per button press.
 *
 * Planning backwards is a conversation held by the wizard. The state it hands
 * out is sent back with each answer, so this component keeps no plan of its
 * own, only the last question to show.
 */

import { useState } from "react";

import type {
  GuideState,
  PlanPrompt,
  PlanState,
  StoryBeat,
  StoryScreen,
  StoryStub,
  Shapes,
} from "./protocol";
import {
  Guide,
  ShapePicker,
  SparkCard,
  StartPanel,
  type StarterMode,
  type Starters,
} from "./StoryStarters";

/** The kinds a stub can be, as the wizard words them. */
const KINDS = ["character", "item", "place", "quest", "flag"];

/** What a press of a button asks the wizard to do to the story. */
export type EditStory = (
  op: string,
  fields?: Record<string, unknown>,
) => Promise<boolean>;

/** One step of planning backwards; null when the wizard refused. */
export type PlanStep = (
  plan: PlanState | null,
  answer: string,
  beat: string | null,
) => Promise<{ plan: PlanState; prompt: PlanPrompt } | null>;

export function StoryEditor({
  story,
  busy,
  onEdit,
  onPlan,
  onPlaytestBeat,
  starters,
}: {
  story: StoryScreen;
  busy: boolean;
  onEdit: EditStory;
  onPlan: PlanStep;
  /** Open a playtest at a beat; resolves to why it would not, or null. */
  onPlaytestBeat?: ((beat: string) => Promise<string | null>) | undefined;
  starters: Starters;
}) {
  const [mode, setMode] = useState<StarterMode>(null);
  const [guideState, setGuideState] = useState<GuideState | null>(null);
  const [shapes, setShapes] = useState<Shapes | null>(null);
  const empty =
    story.pitch === "" &&
    story.goal === "" &&
    story.notes === "" &&
    story.beats.length === 0 &&
    story.stubs.length === 0;

  const pick = (next: Exclude<StarterMode, null>) => {
    setMode(next);
    if (next !== "guide" && shapes === null) {
      void starters.onShapes().then((got) => got !== null && setShapes(got));
    }
  };

  const [planning, setPlanning] = useState<{
    plan: PlanState;
    prompt: PlanPrompt;
  } | null>(null);

  const begin = async (beat: string | null) => {
    const first = await onPlan(null, "", beat);
    if (first !== null) setPlanning(first);
  };

  return (
    <section className="studio-section story-screen">
      <h2>Story</h2>
      <p className="dim">
        What you mean to build, and how far you are. {story.summary}.
      </p>

      {story.error === null ? null : (
        <p className="studio-failure" role="alert">
          The story file could not be read ({story.error}). It is left exactly
          as it is, so nothing here can be changed until it is mended.
        </p>
      )}

      {story.error !== null ? null : mode === null ? (
        <StartPanel empty={empty} busy={busy} onPick={pick} />
      ) : mode === "guide" ? (
        <Guide
          busy={busy}
          resume={guideState}
          onGuide={starters.onGuide}
          onState={setGuideState}
          onClose={() => setMode(null)}
        />
      ) : mode === "shapes" ? (
        <ShapePicker
          busy={busy}
          seed={story.beats.length + story.stubs.length}
          list={shapes}
          onApply={async (shape, flavour, seed) => {
            const done = await starters.onApplyShape(shape, flavour, seed);
            if (done) setMode(null);
            return done;
          }}
          onClose={() => setMode(null)}
        />
      ) : (
        <SparkCard
          busy={busy}
          list={shapes}
          onSpark={starters.onSpark}
          onClose={() => setMode(null)}
        />
      )}

      <Words
        label="Pitch"
        help="The game in a few sentences."
        placeholder="A peasant sets out along the river road…"
        value={story.pitch}
        rows={4}
        busy={busy || story.error !== null}
        onSave={(text) => onEdit("say", { pitch: text })}
      />
      <Words
        label="Goal"
        help="What winning is, in words."
        placeholder="Reach the castle and be heard by the king."
        value={story.goal}
        rows={2}
        busy={busy || story.error !== null}
        onSave={(text) => onEdit("say", { goal: text })}
      />

      <Words
        label="Notes"
        help="What the world does about it, and what losing costs."
        placeholder="The river is rising. If the fair ends with the debt unpaid…"
        value={story.notes}
        rows={3}
        busy={busy || story.error !== null}
        onSave={(text) => onEdit("say", { notes: text })}
      />

      {planning === null ? (
        <p>
          <button
            type="button"
            disabled={busy || story.error !== null}
            onClick={() => void begin(null)}
          >
            Plan backwards from the goal
          </button>{" "}
          <span className="dim">
            Start at the end and keep asking what the player needs first.
          </span>
        </p>
      ) : (
        <Planning
          state={planning}
          busy={busy}
          onAnswer={async (answer) => {
            const next = await onPlan(planning.plan, answer, null);
            if (next !== null) setPlanning(next);
          }}
          onClose={() => setPlanning(null)}
        />
      )}

      <Beats
        story={story}
        busy={busy}
        onEdit={onEdit}
        onPlanBefore={begin}
        onPlaytestBeat={onPlaytestBeat}
      />
      <Stubs story={story} busy={busy} onEdit={onEdit} />

      {story.problems.length === 0 ? null : (
        <ul className="problems" aria-label="What is unfinished">
          {story.problems.map((one, index) => (
            <li key={`${one.object}-${index}`} className={`problem-${one.severity}`}>
              <span className="problem-severity">{one.severity}</span>
              <span className="problem-message">{one.message}</span>
            </li>
          ))}
        </ul>
      )}

      <label className="story-done">
        <input
          type="checkbox"
          checked={story.done}
          disabled={busy}
          onChange={(event) => void onEdit("done", { value: event.target.checked })}
        />{" "}
        Call the story finished
      </label>
    </section>
  );
}

/** A paragraph the author writes, saved on request so a half-typed thought is
 * never sent anywhere. */
function Words({
  label,
  help,
  placeholder,
  value,
  rows,
  busy,
  onSave,
}: {
  label: string;
  help: string;
  placeholder: string;
  value: string;
  rows: number;
  busy: boolean;
  onSave: (text: string) => Promise<boolean>;
}) {
  const [draft, setDraft] = useState(value);
  const [seen, setSeen] = useState(value);
  // The wizard has the last word on what is saved: when a new value arrives
  // (an edit elsewhere, a restored project) the draft follows it.
  if (seen !== value) {
    setSeen(value);
    setDraft(value);
  }
  const changed = draft.trim() !== value.trim();
  return (
    <div className="story-words">
      <label>
        <span className="story-label">{label}</span> <span className="dim">{help}</span>
        <textarea
          className="field-input"
          value={draft}
          rows={rows}
          placeholder={placeholder}
          disabled={busy}
          onChange={(event) => setDraft(event.target.value)}
        />
      </label>
      <button
        type="button"
        disabled={busy || !changed}
        onClick={() => void onSave(draft)}
      >
        Keep {label.toLowerCase()}
      </button>
    </div>
  );
}

function Planning({
  state,
  busy,
  onAnswer,
  onClose,
}: {
  state: { plan: PlanState; prompt: PlanPrompt };
  busy: boolean;
  onAnswer: (answer: string) => Promise<void>;
  onClose: () => void;
}) {
  const [text, setText] = useState("");
  const [kind, setKind] = useState(KINDS[0] ?? "character");
  const { prompt } = state;

  const send = (answer: string) => {
    void onAnswer(answer).then(() => setText(""));
  };

  return (
    <div className="story-plan" role="group" aria-label="Planning backwards">
      {prompt.note === "" ? null : (
        <p className="story-plan-note" role="status">
          ✓ {prompt.note}
        </p>
      )}
      <p className="story-plan-question">{prompt.text}</p>

      {prompt.kind === "done" ? (
        <button type="button" onClick={onClose}>
          Close
        </button>
      ) : (
        <form
          className="make"
          onSubmit={(event) => {
            event.preventDefault();
            if (text.trim() === "") return;
            send(prompt.kind === "make" ? `${kind} ${text.trim()}` : text.trim());
          }}
        >
          {prompt.kind === "make" ? (
            <select
              className="field-input"
              value={kind}
              aria-label="What kind of thing?"
              onChange={(event) => setKind(event.target.value)}
            >
              {KINDS.map((one) => (
                <option key={one} value={one}>
                  {one}
                </option>
              ))}
            </select>
          ) : null}
          <input
            className="field-input"
            value={text}
            autoFocus
            aria-label={prompt.kind === "make" ? "What is it called?" : "What comes first?"}
            placeholder={
              prompt.kind === "make" ? "Its name — the ferryman" : "Something the player does first"
            }
            disabled={busy}
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" disabled={busy || text.trim() === ""}>
            {prompt.kind === "make" ? "Add a stub" : "Add a beat"}
          </button>
          <button
            type="button"
            className="quiet"
            disabled={busy}
            onClick={() => send("")}
          >
            {prompt.kind === "make" ? "Nothing to make" : "Stop"}
          </button>
        </form>
      )}
    </div>
  );
}

function Beats({
  story,
  busy,
  onEdit,
  onPlanBefore,
  onPlaytestBeat,
}: {
  story: StoryScreen;
  busy: boolean;
  onEdit: EditStory;
  onPlanBefore: (beat: string) => Promise<void>;
  onPlaytestBeat?: ((beat: string) => Promise<string | null>) | undefined;
}) {
  const [trying, setTrying] = useState<string | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [linking, setLinking] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);

  return (
    <div className="story-beats">
      <h3>Beats</h3>
      {story.beats.length === 0 ? (
        <p className="empty">
          None yet. Add one below, or plan backwards from the goal.
        </p>
      ) : (
        <ul className="story-tree">
          {story.beats.map((beat) => (
            <li
              key={beat.id}
              className="story-beat"
              style={{ marginLeft: `${beat.depth * 1.25}rem` }}
              data-built={beat.built ? "yes" : "no"}
            >
              <div className="story-beat-line">
                <span className="story-mark" aria-hidden="true">
                  {beat.built ? "✓" : "○"}
                </span>
                <span className="story-beat-title">{beat.title}</span>
                <span className="dim">
                  {beat.built ? "built" : "not built yet"}
                </span>
              </div>
              {beat.realizedBy.length === 0 ? null : (
                <ul className="story-links">
                  {beat.realizedBy.map((ref) => (
                    <li key={ref}>
                      → {ref}{" "}
                      <button
                        type="button"
                        className="link-button"
                        disabled={busy}
                        aria-label={`Unlink ${ref} from ${beat.title}`}
                        onClick={() => void onEdit("unlink", { id: beat.id, reference: ref })}
                      >
                        unlink
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {beat.notes === "" ? null : <p className="dim story-notes">{beat.notes}</p>}

              <div className="story-row-actions">
                <button
                  type="button"
                  className="quiet"
                  disabled={busy}
                  aria-label={`Edit ${beat.title}`}
                  onClick={() => setEditing(editing === beat.id ? null : beat.id)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="quiet"
                  disabled={busy || story.linkable.length === 0}
                  aria-label={`Link ${beat.title} to content`}
                  onClick={() => setLinking(linking === beat.id ? null : beat.id)}
                >
                  Link to content
                </button>
                <button
                  type="button"
                  className="quiet"
                  disabled={busy}
                  aria-label={`Plan before ${beat.title}`}
                  onClick={() => void onPlanBefore(beat.id)}
                >
                  Plan before this
                </button>
                {onPlaytestBeat === undefined ? null : (
                  <button
                    type="button"
                    className="quiet"
                    disabled={busy}
                    aria-label={`Playtest from ${beat.title}`}
                    onClick={() => {
                      setRefused(null);
                      setTrying(trying === beat.id ? null : beat.id);
                    }}
                  >
                    Playtest from here
                  </button>
                )}
                {removing === beat.id ? (
                  <button
                    type="button"
                    disabled={busy}
                    aria-label={`Really remove ${beat.title}`}
                    onClick={() => {
                      setRemoving(null);
                      void onEdit("removeBeat", { id: beat.id });
                    }}
                  >
                    Really remove?
                  </button>
                ) : (
                  <button
                    type="button"
                    className="quiet"
                    disabled={busy}
                    aria-label={`Remove ${beat.title}`}
                    onClick={() => setRemoving(beat.id)}
                  >
                    Remove
                  </button>
                )}
              </div>

              {trying === beat.id && onPlaytestBeat !== undefined ? (
                <div className="story-rehearsal" role="group" aria-label={`Playtest from ${beat.title}`}>
                  <p>{beat.rehearsal.message}</p>
                  {beat.rehearsal.lines.length === 0 ? null : (
                    <ul className="story-links">
                      {beat.rehearsal.lines.map((line) => (
                        <li key={line}>{line}</li>
                      ))}
                    </ul>
                  )}
                  {refused === null ? null : (
                    <p className="studio-failure" role="alert">
                      {refused}
                    </p>
                  )}
                  {beat.rehearsal.playable ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => {
                        void onPlaytestBeat(beat.id).then((why) => {
                          if (why === null) setTrying(null);
                          else setRefused(why);
                        });
                      }}
                    >
                      Play it
                    </button>
                  ) : null}
                </div>
              ) : null}
              {editing === beat.id ? (
                <BeatForm
                  beat={beat}
                  others={story.beats.filter((one) => one.id !== beat.id)}
                  busy={busy}
                  onSave={async (fields) => {
                    if (await onEdit("editBeat", { id: beat.id, ...fields })) setEditing(null);
                  }}
                />
              ) : null}
              {linking === beat.id ? (
                <LinkForm
                  story={story}
                  busy={busy}
                  onLink={async (reference) => {
                    if (await onEdit("link", { id: beat.id, reference })) setLinking(null);
                  }}
                />
              ) : null}
            </li>
          ))}
        </ul>
      )}

      <form
        className="make"
        onSubmit={(event) => {
          event.preventDefault();
          if (title.trim() === "") return;
          void onEdit("addBeat", { title: title.trim() }).then((ok) => {
            if (ok) setTitle("");
          });
        }}
      >
        <input
          className="field-input"
          value={title}
          placeholder="What happens?"
          aria-label="What happens?"
          disabled={busy}
          onChange={(event) => setTitle(event.target.value)}
        />
        <button type="submit" disabled={busy || title.trim() === ""}>
          Put it in the plan
        </button>
      </form>
    </div>
  );
}

function BeatForm({
  beat,
  others,
  busy,
  onSave,
}: {
  beat: StoryBeat;
  others: StoryBeat[];
  busy: boolean;
  onSave: (fields: Record<string, unknown>) => Promise<void>;
}) {
  const [title, setTitle] = useState(beat.title);
  const [notes, setNotes] = useState(beat.notes);
  const [after, setAfter] = useState<string[]>(beat.after);
  return (
    <form
      className="story-edit"
      onSubmit={(event) => {
        event.preventDefault();
        if (title.trim() === "") return;
        void onSave({ title, notes, after });
      }}
    >
      <label>
        Title
        <input
          className="field-input"
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
      </label>
      <label>
        Notes
        <textarea
          className="field-input"
          rows={2}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
      </label>
      {others.length === 0 ? null : (
        <fieldset>
          <legend>Comes after</legend>
          {others.map((one) => (
            <label key={one.id} className="story-check">
              <input
                type="checkbox"
                checked={after.includes(one.id)}
                onChange={(event) =>
                  setAfter(
                    event.target.checked
                      ? [...after, one.id]
                      : after.filter((id) => id !== one.id),
                  )
                }
              />{" "}
              {one.title}
            </label>
          ))}
        </fieldset>
      )}
      <button type="submit" disabled={busy || title.trim() === ""}>
        Save beat
      </button>
    </form>
  );
}

function LinkForm({
  story,
  busy,
  onLink,
}: {
  story: StoryScreen;
  busy: boolean;
  onLink: (reference: string) => Promise<void>;
}) {
  const [picked, setPicked] = useState("");
  return (
    <form
      className="make"
      onSubmit={(event) => {
        event.preventDefault();
        if (picked !== "") void onLink(picked);
      }}
    >
      <select
        className="field-input"
        value={picked}
        aria-label="What makes it real?"
        onChange={(event) => setPicked(event.target.value)}
      >
        <option value="">Pick what makes it real…</option>
        {story.linkable.map((group) => (
          <optgroup key={group.collection} label={group.collection}>
            {group.options.map((one) => (
              <option key={one.value} value={one.value}>
                {one.label}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
      <button type="submit" disabled={busy || picked === ""}>
        Link it
      </button>
    </form>
  );
}

function Stubs({
  story,
  busy,
  onEdit,
}: {
  story: StoryScreen;
  busy: boolean;
  onEdit: EditStory;
}) {
  const [kind, setKind] = useState(KINDS[0] ?? "character");
  const [name, setName] = useState("");
  const [editing, setEditing] = useState<string | null>(null);

  return (
    <div className="story-stubs">
      <h3>Still to make</h3>
      {story.stubs.length === 0 ? (
        <p className="empty">Nothing planned.</p>
      ) : (
        <ul className="story-stub-list">
          {story.stubs.map((stub) => (
            <li key={stub.id} className="story-stub">
              <div className="story-beat-line">
                <span className="dim">{stub.kind}</span>
                <span className="story-beat-title">{stub.name}</span>
                <span className="dim">
                  {stub.becomes === null ? "not made yet" : `→ ${stub.becomes}`}
                </span>
              </div>
              {stub.notes === "" ? null : <p className="dim story-notes">{stub.notes}</p>}
              <div className="story-row-actions">
                {stub.becomes === null ? (
                  <button
                    type="button"
                    className="quiet"
                    disabled={busy}
                    aria-label={`Edit ${stub.name}`}
                    onClick={() => setEditing(editing === stub.id ? null : stub.id)}
                  >
                    Edit
                  </button>
                ) : null}
                <button
                  type="button"
                  className="quiet"
                  disabled={busy}
                  aria-label={`Drop ${stub.name}`}
                  onClick={() => void onEdit("removeStub", { id: stub.id })}
                >
                  Drop
                </button>
              </div>
              {editing === stub.id ? (
                <StubForm
                  stub={stub}
                  busy={busy}
                  onSave={async (fields) => {
                    if (await onEdit("editStub", { id: stub.id, ...fields })) setEditing(null);
                  }}
                />
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <p className="dim">
        A planned thing shows up in pickers as “not made yet”, and becomes real
        the first time you choose it.
      </p>
      <form
        className="make"
        onSubmit={(event) => {
          event.preventDefault();
          if (name.trim() === "") return;
          void onEdit("addStub", { kind, name: name.trim() }).then((ok) => {
            if (ok) setName("");
          });
        }}
      >
        <select
          className="field-input"
          value={kind}
          aria-label="Kind of stub"
          onChange={(event) => setKind(event.target.value)}
        >
          {KINDS.map((one) => (
            <option key={one} value={one}>
              {one}
            </option>
          ))}
        </select>
        <input
          className="field-input"
          value={name}
          placeholder="What is it called?"
          aria-label="Name of the stub"
          disabled={busy}
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" disabled={busy || name.trim() === ""}>
          Plan it
        </button>
      </form>
    </div>
  );
}

function StubForm({
  stub,
  busy,
  onSave,
}: {
  stub: StoryStub;
  busy: boolean;
  onSave: (fields: Record<string, unknown>) => Promise<void>;
}) {
  const [kind, setKind] = useState(stub.kind);
  const [name, setName] = useState(stub.name);
  const [notes, setNotes] = useState(stub.notes);
  return (
    <form
      className="story-edit"
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() === "") return;
        void onSave({ kind, name, notes });
      }}
    >
      <label>
        Kind
        <select
          className="field-input"
          value={kind}
          onChange={(event) => setKind(event.target.value)}
        >
          {KINDS.map((one) => (
            <option key={one} value={one}>
              {one}
            </option>
          ))}
        </select>
      </label>
      <label>
        Name
        <input
          className="field-input"
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <label>
        Notes
        <textarea
          className="field-input"
          rows={2}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
        />
      </label>
      <button type="submit" disabled={busy || name.trim() === ""}>
        Save stub
      </button>
    </form>
  );
}
