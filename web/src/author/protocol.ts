/**
 * The wire the authoring client is written against.
 *
 * Every shape here is projected by `mace.wizard.studio` and recorded into
 * `src/test/author.json` by `tests/test_web_author_wire.py`, so a change to
 * the wizard's screens fails a Python test before it reaches a browser. The
 * client never invents a question, a field type, or an option list.
 */

/** How far along one section of the task list is. */
export type State = "empty" | "started" | "done";

/** How much a problem matters. */
export type Severity = "error" | "warning" | "note";

/** One line of the task list. */
export interface Task {
  section: string;
  title: string;
  help: string;
  state: State;
  summary: string;
  /** The one problem worth showing on a crowded row. */
  note: string;
  errors: number;
  /** The flow that authors it, where one does. */
  flow: string | null;
  collections: string[];
}

/** The Story row: a task without the collections it covers — it covers none. */
export type StoryRow = Omit<Task, "flow" | "collections">;

/** The task list, as a header and a set of rows. */
export interface Desk {
  name: string;
  percent: number;
  problems: number;
  errors: number;
  tasks: Task[];
  /** The Story row, kept apart from `tasks`; null from an older wizard. */
  story?: StoryRow | null;
  /** How many changes made outside the wizard are waiting for review. */
  toReview?: number;
  /**
   * Present when something changed on disk under the open pack: the files
   * (said once), and every object changed both here and there that still
   * needs an answer (said until it has one).
   */
  reloaded?: Reloaded;
}

/** One object changed both in the wizard and outside it. */
export interface Collision {
  ref: string;
  mine: unknown;
  theirs: unknown;
  /** Each version as YAML, or `(deleted)`. */
  mineText: string;
  theirsText: string;
  /** What differs, when both versions exist. */
  fields: Array<{ field: string; mine: string; theirs: string }>;
}

/** What the wizard found changed on disk. */
export interface Reloaded {
  files: string[];
  collisions: Collision[];
}

/** One thing the validator found. */
export interface Problem {
  severity: Severity;
  message: string;
  pack: string;
  path: string | null;
  collection: string | null;
  object: string | null;
  field: string | null;
}

/** One thing an author can pick. */
export interface Option {
  value: string;
  label: string;
  /** Where it came from: `this pack`, or a library's id. */
  note: string;
  /**
   * What a dependent ask's answer must equal for this option to apply — the
   * quest a stage belongs to, say. Empty for an option offered regardless.
   */
  scope: string;
}

/**
 * A field type, with its options already resolved.
 *
 * The union is deliberately flat: `kind` is what the renderer switches on,
 * and every other key is optional because a field type only carries what it
 * needs. Adding one in `mace.wizard.fields` shows up here as a `kind` the
 * renderer does not know, which it draws as read-only rather than as nothing.
 */
export interface FieldSpec {
  kind: string;
  optional: boolean;
  /** Whether a builder drives this rather than a control. */
  interactive: boolean;
  hint: string;
  placeholder?: string;
  minItems?: number;
  minimum?: number | null;
  maximum?: number | null;
  integer?: boolean;
  options?: Option[];
  /** A collection to offer "+ make a new one" for. */
  allowCreate?: string | null;
  /** Whether typing something not on `options` is itself an answer. */
  freeText?: boolean;
  points?: number;
  stats?: string[];
  /**
   * Stat name to a one-line explanation, for the ones this project's own
   * `game.rules` and the engine itself read by name — `vitalPool`/
   * `effortPool` as this game actually named them, plus `strength`,
   * `speed`, and `charisma`, which are the same name in every game.
   */
  core?: Record<string, string>;
  /**
   * Every stat the player entity declares, for a relative-value picker to
   * offer as "the player's own stat" to reference — the full list, not just
   * `core`'s two pool roles.
   */
  playerStats?: string[];
  single?: boolean;
  of?: string;
  steps?: StepSpec[];
  /** `lines` only: whether a line may ask the player to press enter. */
  pausable?: boolean;
}

/** One question inside a repeat, which has no answer of its own. */
export interface StepSpec {
  id: string;
  title: string;
  help: string;
  binds: string;
  optional: boolean;
  field: FieldSpec;
}

/** One condition or effect already on a step, and the English of it. */
export interface Piece {
  authored: Record<string, unknown>;
  said: string;
}

/** One entry of a repeat: what it holds, and a line summarising it. */
export interface Entry {
  values: Record<string, unknown>;
  summary: string;
  /**
   * Said in English, per condition/effect sub-field — keyed the same way
   * `EntryForm` keys its own local state, so reopening an entry to edit it
   * can seed `PiecesEditor` without losing whichever condition or effect
   * is already there.
   */
  pieces: Record<string, Piece[]>;
}

/** A number expressed as a multiple of the player's own stat. */
export interface RelativeStat {
  stat: string;
  factor: number;
}

/**
 * One stat of a statblock.
 *
 * `base`/`max` carry a literal number; `relativeBase`/`relativeMax` carry a
 * reference instead. The two are mutually exclusive per field — a number and
 * its relative counterpart are never both set — but kept as separate optional
 * fields rather than a union, so a form can hold an empty draft of either
 * shape while the author is still choosing between them.
 */
export interface Allocated {
  stat: string;
  base: number | null;
  max: number | null;
  relativeBase?: RelativeStat | null;
  relativeMax?: RelativeStat | null;
}

/** One question, its answer, and everything a form needs to draw it. */
export interface Step extends StepSpec {
  value: unknown;
  /** What the answer is, in English. */
  described: string;
  answered: boolean;
  /**
   * Whether this step makes sense to show right now — false when it names a
   * sibling step (`entity.kind`, `move.kind`, ...) whose current answer
   * rules it out, resolved server-side against that answer. A hidden step
   * still exists as data; the client just should not render it.
   */
  visible: boolean;
  /**
   * The pieces of an answer that holds several of something, so a list can be
   * shown and taken apart. `null` for a field that holds one answer.
   */
  entries: Piece[] | Entry[] | Allocated[] | null;
}

/** A section's contents, and what may be made in it. */
export interface SectionScreen {
  section: string;
  title: string;
  help: string;
  /** Whether it is one object rather than a list — game setup. */
  manifest: boolean;
  creates: string[];
  objects: Array<{
    collection: string;
    id: string;
    label: string;
    unfinished: boolean;
    /** The file it is written in, relative to the pack. */
    file?: string;
    /** The story beat it realizes, if the story sketch links one. */
    beat?: string | null;
  }>;
  problems: Problem[];
}

/** One object's steps. */
export interface ObjectScreen {
  collection: string;
  id: string | null;
  title: string;
  noun: string;
  label: string;
  steps: Step[];
}

/** What `POST /save` puts on the screen. */
export interface SavedScreen {
  saved: string[];
}

/** One version of an object, for reading: YAML, and English where there is any. */
export interface Side {
  text: string;
  reads: Array<{ text: string; when: string }>;
  facts: Array<{ label: string; value: string }>;
}

/** One object that differs from what the author last approved. */
export interface Change {
  ref: string;
  kind: "added" | "changed" | "removed";
  name: string;
  /** `place`, `character`, `item`, `scene`, ... */
  noun: string;
  /** `new place`, `changed item`, `removed scene`. */
  label: string;
  why: string;
  home: string;
  beats: string[];
  /** Whether the object has an ordinary editor to open. */
  editable: boolean;
  diff: Array<{ field: string; was: string; now: string }>;
  was: Side | null;
  now: Side | null;
}

/** `GET /review`: what is waiting, grouped by the beat it serves. */
export interface ReviewScreen {
  count: number;
  /** Every reference waiting, for the chart to mark. */
  changed: string[];
  groups: Array<{ beat: string | null; title: string; changes: Change[] }>;
  accepted?: string[];
  rejected?: string[];
}

/** What importing a bundle did. */
export interface Imported {
  title: string;
  summary: string;
  added: string[];
  replaced: string[];
  story: string[];
  problems: string[];
}

/** What `POST /import-changes` puts on the screen. */
export interface ImportedScreen {
  imported: Imported;
}

export type Screen =
  | ReviewScreen
  | ImportedScreen
  | StoryScreen
  | SectionScreen
  | ObjectScreen
  | Step
  | SavedScreen
  | null;

/** One shape for every reply. */
export interface Frame {
  pack: { id: string; name: string; kind: string; version: string };
  /** Files changed since the last save. */
  dirty: string[];
  /** Files the wizard could not read, which it leaves exactly as they are. */
  unreadable: string[];
  desk: Desk;
  screen: Screen;
}

/** One place on the author's map, as they have drawn it. */
export interface Drawn {
  id: string;
  name: string;
  /** `null` where the author has not put it anywhere yet. */
  x: number | null;
  y: number | null;
  /** Local ids of the places you can walk to from here. */
  exits: string[];
  /** The region it belongs to, id as authored — `null` for none. */
  region: string | null;
  /**
   * Another place this one is inside of, id as authored — `null` for none.
   * A place with this set gets no pin of its own on the world canvas; it
   * belongs on its named hub's own small canvas instead.
   */
  submapOf: string | null;
}

/** One road on the author's map. */
export interface Road {
  id: string;
  name: unknown;
  from: unknown;
  to: unknown;
  ticks: unknown;
  bidirectional: boolean;
}

/**
 * The world map as the author has drawn it.
 *
 * Not the player's atlas: no fog of war, no weather, and no opinion about
 * where anybody has been. It is the shape of the pack.
 */
/** One region on the author's map — a name, nothing more; membership lives on
 * each place's own `region`. */
export interface MapRegion {
  id: string;
  name: string;
}

/** One river, forest or the like on the author's map. */
export interface DrawnFeature {
  id: string;
  name: string | null;
  kind: string;
  /** Resolved by the wizard from the kind when the author left it out. */
  shape: "line" | "area";
  points: Array<{ x: number; y: number }>;
}

export interface Atlas {
  places: Drawn[];
  roads: Road[];
  regions: MapRegion[];
  features: DrawnFeature[];
}

/** One line of an object's description, and when the player reads it. */
export interface Told {
  text: string;
  /** The condition, in English. "always" for the fallback. */
  when: string;
}

/** One short answer about an object, and whether the author wrote it. */
export interface Fact {
  label: string;
  value: string;
  /** False when it came from whatever this object `extends`. */
  own: boolean;
}

/** One object as the engine will see it, inheritance resolved. */
export interface Preview {
  collection: string;
  id: string;
  name: string;
  /** False when the models will not accept it yet; `why` says what is wrong. */
  built: boolean;
  inherits: string | null;
  why: string[];
  lines: Told[];
  facts: Fact[];
  stats: Array<{
    stat: string;
    base: number;
    max: number | null;
    customizable: boolean;
  }>;
  carries: Array<{ item: string; name: string; qty: number }>;
}

/** One node of the scene graph. */
export interface Node {
  id: string;
  prompt: string | null;
  /** Local ids of the scenes this one can lead to. */
  leadsTo: string[];
  /** Whether something outside the scene graph points at it. */
  entrance: boolean;
  /** Whether there is any way in at all. */
  reachable: boolean;
  /** Whether it hands control back rather than leading anywhere. */
  ends: boolean;
}

/** Every scene, what leads to it, and what it leads to. */
export interface Graph {
  entrances: string[];
  scenes: Node[];
  /** Files the wizard could not read. */
  unreadable: string[];
  /** Scenes that will not compile, so they are not on the graph at all. */
  dropped: string[];
}

/** One thing on the dependency chart: a key, a gate, or the goal. */
export interface ChartNode {
  id: string;
  label: string;
  /** `goal`, `gate`, or a key's kind: item, flag, place, stage, complete, quest. */
  kind: string;
  /** `ok`, `missing`, `deadlock`, `blocked`, or `again` (drawn elsewhere). */
  status: string;
  /** Conditions the reading could not see through ("depends on …"). */
  notes: string[];
  /** The authored object a click opens, when it is one of this pack's own. */
  where: { collection: string; id: string } | null;
}

/** What it takes to win, as nodes and edges. Edges run from giver to needer. */
export interface Chart {
  pack: string;
  /** False when the game has no win conditions to chart back from. */
  hasGoal: boolean;
  nodes: ChartNode[];
  /** `alt` is the string "True" when the source is one of several `any` ways. */
  edges: Array<{ from: string; to: string; alt: string }>;
  problems: Array<{
    kind: string;
    severity: string;
    message: string;
    collection: string | null;
    id: string | null;
    field: string | null;
  }>;
  unreadable: string[];
  /** `collection/id` of objects that will not compile, so are not charted. */
  dropped: string[];
  /** The author's plan laid over the build; absent from an older wizard. */
  plan?: {
    beats: Array<{
      id: string;
      title: string;
      after: string[];
      realizedBy: string[];
      realized: boolean;
      /** Chart node ids that make it real. */
      nodes: string[];
    }>;
  };
}

/**
 * What a playtest from one beat would set up, as the wizard worked it out
 * from the content the beats point at. Not playable means nothing the beat or
 * the beats before it point at is something the game can set up; `message`
 * says so plainly and is what to show.
 */
export interface BeatRehearsal {
  playable: boolean;
  message: string;
  /** What will already be done, in the author's words. */
  lines: string[];
  /** The place the beat itself points at, where the playtest opens. */
  startAt: string | null;
  /** Earlier beats that contribute nothing. */
  unlinked: string[];
}

/** One beat of the story, in tree order. */
export interface StoryBeat {
  id: string;
  title: string;
  notes: string;
  after: string[];
  /** `collection/id` of the content that makes it real. */
  realizedBy: string[];
  built: boolean;
  /** How far down the tree it sits, by what it follows. */
  depth: number;
  /** What "Playtest from here" would do. */
  rehearsal: BeatRehearsal;
}

/** Something the story needs that nobody has made yet. */
export interface StoryStub {
  id: string;
  kind: string;
  name: string;
  notes: string;
  /** `collection/id` once it is real. */
  becomes: string | null;
}

/** The Story screen. */
export interface StoryScreen {
  pitch: string;
  goal: string;
  /** What the world does about it, what losing costs: the guide writes here. */
  notes: string;
  done: boolean;
  summary: string;
  /** Why `story.yml` could not be read, when it could not. */
  error: string | null;
  beats: StoryBeat[];
  stubs: StoryStub[];
  problems: Problem[];
  /** What a beat can be linked to. */
  linkable: Array<{
    collection: string;
    options: Array<{ value: string; label: string }>;
  }>;
}

/** Where planning backwards is; handed back unchanged with the next answer. */
export interface PlanState {
  stage: "need" | "make" | "done";
  target: string | null;
}

/** What planning backwards asks next. */
export interface PlanPrompt {
  kind: "need" | "make" | "done";
  text: string;
  note: string;
}

/** The Story screen as `POST /story/plan` answers it. */
export type PlanScreen = StoryScreen & { plan: PlanState; prompt: PlanPrompt };

/** Where the Creator's Guide is; handed back unchanged with the next answer. */
export interface GuideState {
  step: number;
  said: Record<string, string>;
  plan: PlanState | null;
}

/** One question of the Creator's Guide, or its last page. */
export interface GuidePrompt {
  kind: "ask" | "done";
  /** Which question, 1-based. */
  step: number;
  total: number;
  id: string;
  title: string;
  text: string;
  help: string;
  example: string;
  /** What the answer becomes in the story file, in words. */
  feedsText: string;
  note: string;
}

/** The Story screen as `POST /story/guide` answers it. */
export type GuideScreen = StoryScreen & {
  guide: GuideState;
  prompt: GuidePrompt;
};

/** One story shape, as a card: roles stand where names will go. */
export interface ShapeCard {
  id: string;
  name: string;
  blurb: string;
  beats: Array<{ title: string; after: string[] }>;
  stubs: Array<{ kind: string; role: string }>;
}

/** `GET /story/shapes`: the cards, and the naming palettes. */
export interface Shapes {
  shapes: ShapeCard[];
  flavours: Array<{ id: string; label: string }>;
}

/** `POST /story/spark`. */
export interface Spark {
  spark: string;
  flavour: string | null;
  seed: number | string;
}

/** One way of building a condition or an effect. */
export interface Recipe {
  tag: string;
  label: string;
  group: string;
  help: string;
  /** Whether it is written bare — `{chance: 0.15}` rather than a mapping. */
  bare: boolean;
  asks: Array<{
    key: string;
    title: string;
    help: string;
    default: unknown;
    /** Another ask's key in this recipe, when this one's options should be
     * narrowed to whatever was answered there. Empty for a question that
     * stands on its own. */
    dependsOn: string;
    field: FieldSpec;
  }>;
}

export interface Vocabulary {
  conditions: Recipe[];
  effects: Recipe[];
}

/**
 * Where and how to open a playtest.
 *
 * Every field is a session-opening parameter, the way the seed is, so a
 * playtest is an ordinary replayable session rather than a special mode.
 */
export interface Setup {
  seed: string;
  startLocation: string | null;
  startTick: number | null;
  weather: string | null;
  items: Record<string, number>;
  background: string | null;
  spend: Record<string, number>;
  combatMode: string | null;
}

/** The playtest form: what was used last, and the pickers to change it. */
export interface Rehearsal {
  setup: Setup;
  locations: Option[];
  weather: Option[];
  items: Option[];
}

/**
 * What `POST /export` and `POST /backup` return: the file, and how big it is.
 * Written to disk it has a `path`; asked `inline` (the tab has no disk) it
 * carries its `name` and its bytes as base64 `data` instead.
 */
export interface Exported {
  path?: string;
  name?: string;
  bytes: number;
  data?: string;
}

/**
 * What `POST /import` and `POST /restore` return: the project is in, or the id
 * is taken and nothing was written until the author says whether to replace it
 * or keep both.
 */
export type Handed =
  | { done: true; id: string }
  | { done: false; conflict: string; name: string };

/** What to do when the id is already taken. */
export type Clash = "replace" | "keepBoth";

/** What `POST /build` returns: content, and the English of it. */
export interface Built {
  authored: Record<string, unknown>;
  said: string;
}

/** One authorable game pack, as `GET /api/author/games` lists it. */
export interface AuthorableGame {
  id: string;
  name: string;
  path: string;
}

/** Every game a `Desk` can open or switch to, and which one (if any) is. */
export interface AuthorableGames {
  games: AuthorableGame[];
  open: string | null;
  /**
   * Games MACE ships that the author has no copy of yet, to start from. Empty
   * under `mace dev`, where the shipped games are the author's already.
   * Optional so a client never breaks on an engine that predates it.
   */
  examples?: AuthorableGame[];
}

/** Every library pack a new game could depend on. */
export interface AuthorableLibraries {
  libraries: AuthorableGame[];
}

/** What `GET /api/author` says when nothing is open yet. */
export interface NothingOpen {
  open: false;
}

/** Whether a reply from `GET /api/author` is a real frame. */
export function isOpen(reply: Frame | NothingOpen): reply is Frame {
  return "pack" in reply;
}

export function isSection(screen: Screen): screen is SectionScreen {
  return screen !== null && "objects" in screen;
}

export function isStory(screen: Screen): screen is StoryScreen {
  return screen !== null && "beats" in screen && "stubs" in screen;
}

export function isObject(screen: Screen): screen is ObjectScreen {
  return screen !== null && "steps" in screen && "noun" in screen;
}

export function isStep(screen: Screen): screen is Step {
  return screen !== null && "described" in screen;
}

export function isSaved(screen: Screen): screen is SavedScreen {
  return screen !== null && "saved" in screen;
}

export function isReview(screen: Screen): screen is ReviewScreen {
  return screen !== null && "groups" in screen && "changed" in screen;
}

export function isImported(screen: Screen): screen is ImportedScreen {
  return screen !== null && "imported" in screen;
}
