/**
 * The wire, as TypeScript sees it.
 *
 * Every one of these shapes is produced by Python — `Event.record()`,
 * `View.record()`, `Save.record()` — and this file is the only place that
 * knows it. Nothing below it re-derives a fact the engine already stated, and
 * nothing above it reads a field this file has not declared.
 *
 * The engine is the authority on all of it. If a panel wants something that
 * is not here, the fix is a field on the projection in `mace/session/view.py`,
 * never a computation in a component.
 */

/** What the service says about one playable pack. */
export interface GameSummary {
  id: string;
  name: string;
  version: string;
  description: string | null;
  /** The pack's own tags; "short" and "long" say how big a game it is. */
  tags?: string[];
}

/** One background on offer at character creation, already phrased. */
export interface BackgroundOffer {
  id: string;
  name: string;
  description: string;
  /** What picking it does, in English. The engine phrases these, not us. */
  grants: string[];
}

/** One stat creation points may be spent on. */
export interface StatOffer {
  stat: string;
  base: number;
  minimum: number;
  maximum: number;
  /** How many points this stat can still take. */
  room: number;
}

/** The character-creation question, or the news that there isn't one. */
export interface CreationOffer {
  asksAnything: boolean;
  points: number;
  backgrounds: BackgroundOffer[];
  stats: StatOffer[];
}

/**
 * How fast the clock runs in `reflex` combat — a playback-speed dial, not a
 * duration: 1.0 is the fight as written, 2.0 plays it twice as fast (half
 * the window), 0.5 plays it at half speed (twice the window). Read that way,
 * a bigger number always means "faster," which is the one direction a
 * player's intuition needs to be reliable in. An accessibility setting, and
 * a session one — a recorded `elapsedMs` only means anything against the
 * window it was answered inside, so it cannot move mid-game.
 */
export const SPEED_DEFAULT = 1;
export const SPEED_MIN = 0.01;
export const SPEED_MAX = 10;

/**
 * How combat is played, overriding what the game itself defaults to.
 *
 * `null` sends nothing and lets `game.rules.combatMode` decide, the same as
 * leaving the CLI's own `--combat` unset. Mirrors `--combat`'s three choices
 * exactly, because a player should not have to learn a second vocabulary for
 * the same setting depending on which front-end they opened.
 */
export const COMBAT_MODES: Array<{
  value: string | null;
  label: string;
  help: string;
}> = [
  { value: null, label: "As the game sets it", help: "" },
  {
    value: "reflex",
    label: "Timed",
    help: "Answer inside a window — the clock below sets how wide it is.",
  },
  {
    value: "tactical",
    label: "Untimed",
    help: "The same fight, the same reads, with no clock at all.",
  },
  {
    value: "auto",
    label: "Watch it play out",
    help:
      "The game answers both sides from stats alone — nothing to press, " +
      "and nobody reading a tell or minding a clock. A weak baseline, not " +
      "an easy mode: it can and often does lose.",
  },
];

/**
 * How much the game helps a player stuck at the Workbench, as `crafting
 * help` is spelled everywhere else. `null` hands the choice back to the game.
 */
export const CRAFTING_HELP: Array<{
  value: string | null;
  label: string;
  help: string;
}> = [
  { value: null, label: "As the game sets it", help: "" },
  {
    value: "strict",
    label: "Strict",
    help: "Thinking only counts what you could make.",
  },
  {
    value: "guided",
    label: "Guided",
    help: "Thinking can name a thing at hand, then what to do with it.",
  },
  {
    value: "open",
    label: "Open",
    help: "As guided, and recipes you have everything for appear on the list.",
  },
];

/** What the player answered at creation. */
export interface Made {
  background: string | null;
  spend: Record<string, number>;
}

// ── Events: things that happened ─────────────────────────────────────────────

/** One option on a menu. */
export interface Option {
  prompt: string;
  available: boolean;
  /** Why it is unavailable, when the author wrote a reason. */
  hint: string | null;
  /**
   * Set when the option is about something carried: the engine keeps offering
   * these in the menu for a terminal, but the Pack is where this front-end
   * does them, so the story menu leaves them out.
   */
  item?: { kind: "use" | "equip" | "unequip"; id: string };
}

export interface Narrated {
  kind: "narrate";
  text: string;
  pause: boolean;
  /** `location` (a place's own name), `description` (what it looks like),
   * `introduction` (the game's opening), or `say` — everything else. */
  role: "location" | "description" | "introduction" | "say";
}

export interface ChoicesOffered {
  kind: "choices";
  scene: string;
  options: Option[];
}

export interface WorldStatus {
  kind: "world.status";
  tick: number;
  day: number;
  dayPart: string;
  season: string;
  time: string;
  location: string | null;
  place: string;
  region: string | null;
  weather: string | null;
  sky: string;
  temperature: number | null;
  /** The scale `temperature` is written in — the climate's own choice. */
  temperatureUnit: "celsius" | "fahrenheit";
  light: number;
  indoors: boolean;
  /** 0 to 1. A number on purpose: how to say it is ours to decide. */
  exposure: number;
}

export interface TravelLeg {
  kind: "travel.leg";
  route: string;
  leg: number;
  of: number;
  waypoint: string | null;
  text: string | null;
  /** The clock at the end of the leg (`HH:MM`); absent in older recordings. */
  time?: string | null;
}

/** The clock moved. `minutes` is how much world time that was. */
export interface TimePassed {
  kind: "world.time";
  tick: number;
  day: number;
  dayPart: string;
  season: string;
  elapsed: number;
  minutes?: number;
}

export interface TravelInterrupted {
  kind: "travel.interrupted";
  route: string;
  at: string | null;
  destination: string;
  remaining: number;
  reason: string;
}

/** A rest until morning was cut short. `reason` is a code; words are the client's. */
export interface RestInterrupted {
  kind: "rest.interrupted";
  reason: string;
  tick: number;
  slept: number;
  detail: string | null;
}

/** A rest ran to the day part it was waiting for. */
export interface RestEnded {
  kind: "rest.ended";
  reason: string;
  tick: number;
  slept: number;
}

export interface WeatherChanged {
  kind: "weather.changed";
  region: string;
  condition: string;
  name: string;
  intensity: number;
  tags: string[];
  visibility: number;
  temperature: number | null;
  /** The scale `temperature` is written in — the climate's own choice. */
  temperatureUnit: "celsius" | "fahrenheit";
  text: string | null;
}

export interface Moved {
  kind: "moved";
  from: string | null;
  to: string;
  route: string | null;
  ticks: number;
}

export interface StatChanged {
  kind: "stat.changed";
  actor: string;
  stat: string;
  delta: number;
  value: number;
  reason: string | null;
}

/** Hunger or thirst crossed into another band. Words are the client's (`needs.ts`). */
export interface NeedChanged {
  kind: "need.changed";
  need: "hunger" | "thirst";
  band: number;
  from: number;
  reason?: string;
}

export interface SpeedChanged {
  kind: "settings.speed-changed";
  timePressure: number;
}

export interface CombatModeChanged {
  kind: "settings.combat-mode-changed";
  combatMode: string | null;
}

export interface CraftingHelpChanged {
  kind: "settings.crafting-help-changed";
  level: string | null;
}

/** `{item, qty}` (or `{place, qty}` for a fixture) as a craft event lists them. */
export interface Quantity {
  item?: string;
  place?: string;
  qty: number;
}

/** Something was made. A `narrate` event beside it says how. */
export interface CraftMade {
  kind: "craft.made";
  recipe: string;
  name: string;
  used: Quantity[];
  made: Quantity[];
  firstTime: boolean;
}

/** An attempt that did not work and cost its time. A `narrate` says what happened. */
export interface CraftFailed {
  kind: "craft.failed";
  /** The sorted ids of what was used and what it was used on. */
  using: string[];
  targets: string[];
  lost: Quantity[];
  recipe?: string;
  made?: Quantity[];
  /** Guided and open help: how near the guess was. Phrased by `warmth()` in `crafting.ts`. */
  warmth?: Warmth;
}

/** The engine's warmer-or-colder answer to a guess nothing was written for. */
export interface Warmth {
  kind: "closer" | "swapped" | "extra";
  /** For `closer`: what the first missing part is, in the recipe's own words. */
  part?: string;
}

/**
 * The player sat and thought. Data only: `thought()` in `crafting.ts` is the
 * one place that phrases it.
 */
export interface CraftThought {
  kind: "craft.thought";
  count: number;
  part?: string;
  name?: string;
  /** Which side of the recipe `part` is on: used, or worked on. */
  role?: "using" | "target";
  hint?: string;
  /** `generic`: the recipe and its verb said nothing, so `thought()` words it from `role`. */
  hintFrom?: "recipe" | "verb" | "generic";
  /** The name of the recipe a quest stage aims at, when `part` leads toward it. */
  toward?: string;
  /** Nothing toward a quest's aim can be made yet: the label of the first part not at hand. */
  lacking?: string;
}

/** One way to read an attempt that fits more than one recipe. Never an id or a name. */
export interface ChooseOption {
  index: number;
  /** The recipe's verb: a word, and what it is for. */
  verb?: string;
  prompt?: string;
  /** 1-based, only on options that share a verb and prompt (or have neither). */
  n?: number;
}

/**
 * More than one recipe fits what was used on what. Nothing happened and no
 * time passed: the same `craft` sent again with the `choice` is the answer.
 */
export interface CraftChoose {
  kind: "craft.choose";
  options: ChooseOption[];
}

/** An attempt turned down before anything happened: no time, no loss. */
export interface CraftRefused {
  kind: "craft.refused";
  reason: string;
  recipe?: string;
}

export interface RecipeLearned {
  kind: "recipe.learned";
  recipe: string;
  name: string;
}

export interface EntityPlaced {
  kind: "entity.placed";
  entity: string;
  instance: string;
  at: string | null;
}

export interface EntityRemoved {
  kind: "entity.removed";
  entity: string;
  instance: string;
  at: string | null;
  why: "removed" | "replaced" | "consumed";
}

export interface EntityExpired {
  kind: "entity.expired";
  entity: string;
  definition: string;
  becomes?: string;
  at?: string;
}

export interface ItemWornOut {
  kind: "item.wornOut";
  item: string;
}

export interface InventoryChanged {
  kind: "inventory.changed";
  actor: string;
  item: string;
  delta: number;
  quantity: number;
}

/** A deal at a stall. The `inventory.changed` events beside it are its parts. */
export interface TradeDone {
  kind: "trade.done";
  merchant: string;
  market: string;
  good: string;
  item: string;
  qty: number;
  sell: boolean;
  coin: number;
}

export interface QuestUpdated {
  kind: "quest.updated";
  quest: string;
  status: string;
  stage: string | null;
  journal: string | null;
}

export interface NewsHeard {
  kind: "world.news";
  event: string;
  daysOld: number;
  region: string | null;
}

// ── Combat ───────────────────────────────────────────────────────────────────

export interface Combatant {
  actor: string;
  name: string;
  side: "player" | "enemy";
  profile: string | null;
  /**
   * The pool `game.rules.vitalPool` names, as it stood when the fight began.
   * `stat.changed` events update it exchange by exchange — this is only the
   * opening value, kept so a client that never learns the running total
   * still has something to draw.
   */
  vital: Gauge;
  /**
   * What the player's own familiarity with this opponent's profile has
   * earned them — empty for a stranger, a qualitative line or two once
   * they've faced this profile before, exact stat numbers once it's fully
   * known. Never populated for the player's own entry.
   */
  reads: string[];
  /** The foe's own description from its content, or null when it has none. */
  description: string | null;
  /** The display name of the weapon it fights with, or null when bare-handed. */
  wielding: string | null;
}

/** One row of the counter matrix: what beats a move of this type. */
export interface Counter {
  type: string;
  beatenBy: string[];
}

export interface CombatBegan {
  kind: "combat.begin";
  combat: string;
  mode: "reflex" | "tactical" | "auto";
  combatants: Combatant[];
  canFlee: boolean;
  /** The training wheels. Shown until the player turns them off. */
  matrix: Counter[];
}

export interface CombatTell {
  kind: "combat.tell";
  combat: string;
  attacker: string;
  defender: string;
  move: string;
  /** The move's type, or empty when the tell was not legible. */
  type: string;
  text: string;
  /** How long the window is open. The bar drains over this. */
  windowMs: number;
  /** Whether the tell gave the move away. */
  clear: boolean;
  /** Feet between attacker and defender right now. */
  distance: number;
  /**
   * Not a windup: the attacker is winded and has stopped to catch its breath,
   * and this is the player's opening. `text` says so, `move` and `type` are
   * empty, `windowMs` is 0 (no clock runs, in any mode) and the answers on
   * offer are `press` and `recover`.
   */
  opening: boolean;
}

export interface CombatResponse {
  response: string;
  label: string;
  /** Stamina the answer spends; 0 for items, equipment and `recover`. */
  cost: number;
  /** Stamina `recover` gives back; 0 for everything else. */
  regain: number;
  /** `stamina >= cost`. An unaffordable answer is pressable but staggers. */
  affordable: boolean;
}

/** A reach in feet — a weapon's or a move's — the band and the sweet spot. */
export interface Reach {
  min: number;
  max: number;
  sweetMin: number;
  sweetMax: number;
}

export interface ResponsesOffered {
  kind: "combat.responses";
  combat: string;
  options: CombatResponse[];
  stamina: number;
  /** The pool's ceiling, so the meter can read as a fraction. */
  staminaMax: number;
  momentum: number;
  streak: number;
  /** What `strike` reads right now — bare hands or whatever's equipped. */
  weaponRange: Reach;
  /** How each opponent still standing is holding up. Display only. */
  foes: Foe[];
  /** These options answer a winded enemy's opening, not a windup. */
  opening: boolean;
}

/** One opponent's wind, as `combat.responses` reports it. */
export interface Foe {
  actor: string;
  /** Effort pool as a share of its ceiling, 0 to 1 (1 when it has none). */
  stamina: number;
  /** Below the point where its windups slow down and its profile says so. */
  tired: boolean;
  /** Cannot afford its cheapest attack: its next beat is spent breathing. */
  winded: boolean;
}

export interface CombatResolved {
  kind: "combat.resolve";
  combat: string;
  exchange: number;
  attacker: string;
  defender: string;
  move: string;
  response: string;
  read: "correct" | "wrong" | string;
  /**
   * The chosen answer cost more stamina than the defender had, so it failed
   * whatever the read and timing. `read` is still "wrong" — this says why.
   */
  staggered: boolean;
  /** The chosen answer's stamina cost; 0 for `recover` and `caught`. */
  needed: number;
  result: string;
  /** 0 to 1. How close to the sweet spot the answer landed. */
  precision: number;
  damageTaken: number;
  damageDealt: number;
  critical: boolean;
  momentum: number;
  stamina: number;
  feint: boolean;
  /** Feet between attacker and defender after this exchange's `moveBy`. */
  distance: number;
  /** Feet the defender actually closed (positive) or opened (negative). */
  moveBy: number;
  /**
   * This resolved a winded enemy's opening rather than a windup: `response`
   * is `press` (result `counter`, a free hit) or `recover` (result `rest`),
   * and `move` is empty.
   */
  opening: boolean;
}

export interface Spoil {
  item: string;
  qty: number;
}

/** What became of an enemy: `fell`, `fled` (routed) or `standing`. */
export interface Fate {
  actor: string;
  name: string;
  fate: "fell" | "fled" | "standing" | string;
}

export interface CombatEnded {
  kind: "combat.end";
  combat: string;
  outcome: "won" | "lost" | "fled" | string;
  exchanges: number;
  spoils: Spoil[];
  fates: Fate[];
}

/** A foe broke and left the fight alive. `text` is the author's `routText`. */
export interface CombatRouted {
  kind: "combat.routed";
  combat: string;
  actor: string;
  name: string;
  text: string | null;
}

/** A fight-scoped state began, did something, or ended on a combatant. */
export interface CombatStateChanged {
  kind: "combat.state";
  combat: string;
  actor: string;
  /** `obscured`, `warded` or `hastened`. */
  state: string;
  /**
   * `begin` when it lands, `trigger` when it did something this exchange (a
   * blow turned aside), `end` when it lapses or the fight does.
   */
  phase: "begin" | "trigger" | "end" | string;
  /** On `begin`, how many exchanges it lasts; 0 otherwise. */
  exchanges: number;
}

export interface GameOver {
  kind: "game.over";
  outcome: string;
  reason: string | null;
}

export interface RuleFailed {
  kind: "engine.rule-failed";
  message: string;
  where: string | null;
}

/** Anything this client does not render. Kept, never guessed at. */
export interface OtherEvent {
  kind: string;
  [field: string]: unknown;
}

export type GameEvent =
  | Narrated
  | ChoicesOffered
  | WorldStatus
  | TravelLeg
  | TimePassed
  | TravelInterrupted
  | RestInterrupted
  | RestEnded
  | WeatherChanged
  | Moved
  | StatChanged
  | NeedChanged
  | SpeedChanged
  | CombatModeChanged
  | CraftingHelpChanged
  | CraftMade
  | CraftChoose
  | CraftFailed
  | CraftThought
  | CraftRefused
  | RecipeLearned
  | EntityPlaced
  | EntityRemoved
  | EntityExpired
  | ItemWornOut
  | InventoryChanged
  | TradeDone
  | QuestUpdated
  | NewsHeard
  | CombatBegan
  | CombatTell
  | ResponsesOffered
  | CombatResolved
  | CombatEnded
  | CombatRouted
  | CombatStateChanged
  | GameOver
  | RuleFailed
  | OtherEvent;

/**
 * Narrow an event by its kind.
 *
 * TypeScript cannot do it from a union with an open member in it, so this is
 * the one cast in the client, made once and in the open.
 */
export function isKind<K extends GameEvent["kind"]>(
  event: GameEvent,
  kind: K,
): event is Extract<GameEvent, { kind: K }> {
  return event.kind === kind;
}

// ── The view-model: things that stand ────────────────────────────────────────

export interface Gauge {
  stat: string;
  value: number;
  maximum: number | null;
  role: "vital" | "effort" | "ability";
}

export interface Carried {
  item: string;
  name: string;
  qty: number;
  value: number | null;
  /** The word for using it ("Eat", "Drink", "Use"), or null: no `use`. */
  use: string | null;
  /** The equipment slot it goes in, or null: it cannot be worn or wielded. */
  wear: string | null;
  /** "Wear" or "Wield" when it can be put on right now, else null. */
  equip: string | null;
}

/** Something the player has on or in hand. */
export interface Worn {
  item: string;
  name: string;
  slot: string;
  /** A weapon held rather than clothing worn. */
  wielded: boolean;
}

export interface Entry {
  quest: string;
  name: string;
  summary: string | null;
  status: "active" | "complete" | "failed";
  stage: string | null;
  journal: string | null;
  startedAtTick: number | null;
}

export type Standing = "here" | "visited" | "known";

export interface Place {
  location: string;
  name: string;
  standing: Standing;
  region: string | null;
  weather: string | null;
  sky: string | null;
  indoors: boolean;
  /**
   * The option on offer that goes here, if one is.
   *
   * What makes the map something you can travel by rather than a picture of
   * one. Only the engine knows that "Take the north road" is the option that
   * walks to Hagan's Castle; a client that matched prompts to places by their
   * wording would be guessing at content.
   */
  choice: number | null;
  /**
   * Good id to the last unit price the player was quoted here.
   *
   * Only prices they have personally seen. An overlay drawn from what the
   * engine knows would be a map that told the player where to go.
   */
  prices: Record<string, number>;
  x: number | null;
  y: number | null;
  /**
   * The place's region's height above the map's baseline, or null where it
   * has no region. Unlike prices, never a spoiler — drawn unconditionally.
   */
  elevation: number | null;
  /**
   * What the player made and set down here that still stands (a campfire, a
   * lean-to), grouped with a count. Empty almost everywhere, and for a place
   * the player has only heard of.
   */
  madeHere: MadeHere[];
}

export interface MadeHere {
  name: string;
  count: number;
}

/** How the player stands to a fixture: a code the client words. */
export type Stand = "under" | "beside";

/** One thing standing where the player is, with the engine's word about it. */
export interface Fixture {
  name: string;
  /** How the player stands to it, or null. The client words it. */
  note: Stand | null;
  /** How many of it stand here. */
  count: number;
}

export interface Road {
  route: string;
  name: string | null;
  from: string;
  to: string;
  bidirectional: boolean;
  ticks: number;
  closed: boolean;
  reason: string | null;
}

export interface Underway {
  route: string;
  from: string;
  to: string;
  walked: number;
  ticks: number;
  blockedAt: string | null;
  /** The road's own name ("The Long Sand"), when it has one. */
  name: string | null;
  fromName: string;
  toName: string;
  /**
   * Out on the open road, as opposed to standing at a waypoint on it. Only
   * then is "where you are" the road rather than a place.
   */
  onRoad: boolean;
  /** How far along, in thirds. A code: the client says the words. */
  stage: "setting-out" | "midway" | "nearly";
}

/**
 * A river, a forest or the like: a line or an area drawn under the places.
 * Presentational only. `kind` is a free word, so an unfamiliar one is drawn
 * plainly rather than refused.
 */
export interface Feature {
  feature: string;
  name: string | null;
  kind: string;
  shape: "line" | "area";
  /** `[x, y]` pairs in the same coordinates as a place's `x` and `y`. */
  points: Array<[number, number]>;
}

export interface Atlas {
  here: string | null;
  places: Place[];
  roads: Road[];
  journey: Underway | null;
  features: Feature[];
}

export interface Sheet {
  entity: string;
  name: string;
  background: string | null;
  stats: Gauge[];
  exposure: number;
  /**
   * The exposure fields below are present together, and only when the game
   * has the `exposure` survival system. Absent means: show nothing.
   * Hazard tag to the combined share kept off (0 to 1), in the game's order.
   */
  protection?: Record<string, number>;
  /** Hazards present now. `say` is the game's own words for it. */
  hazards?: HazardNow[];
  /** What is keeping hazards off, in the engine's fixed order. */
  shelteredBy?: Shelter[];
  exposureTrend?: "rising" | "easing" | "steady";
  /** 0 to 4, decided by the engine; `exposure.ts` words it. */
  exposureBand?: number;
  /** How the player stands, decided by the engine beside the band. */
  exposureStatus?: ExposureStatus;
  /** Every hazard's words, so a source can name what it keeps off. */
  hazardSay?: Record<string, string>;
  /**
   * Hunger then thirst, for each the game turns on. Absent when neither is:
   * show nothing. `needs.ts` words the band.
   */
  needs?: NeedNow[];
}

/** One need the game has turned on. */
export interface NeedNow {
  need: "hunger" | "thirst";
  /** 0 to 100; the player never sees the number. */
  value: number;
  /** 0 to 3. From 2 it costs stats; from 3 it hurts. */
  band: number;
  /** What the game calls it in damage lines. */
  say: string;
  /** Names of carried items whose use relieves it, by item id. */
  relievedBy: string[];
}

/**
 * How the player stands. `none`: nothing here and no exposure, or the game is
 * over; `sheltered`: a source keeps off a hazard that is present; `recovering`:
 * easing with nothing sheltering them; `exposed`: getting worse; `hurting`:
 * past the threshold with something still biting (damage is being dealt).
 */
export type ExposureStatus = "none" | "sheltered" | "recovering" | "exposed" | "hurting";

export interface HazardNow {
  tag: string;
  say: string;
  /** 0 to 1. */
  keptOff: number;
  /** Whether any of it gets through. */
  biting: boolean;
}

export interface Shelter {
  kind: "indoors" | "location" | "fixture" | "worn";
  name: string;
  /** Hazard tag to the share this one keeps off. */
  protects: Record<string, number>;
}

/** One good on a merchant's counter, priced for right now. */
export interface Priced {
  good: string;
  item: string;
  name: string;
  /** What one costs the player, or null when it is not for sale. */
  buy: number | null;
  /** What the merchant pays for one, or null when it will not take it. */
  sell: number | null;
  available: number;
  carried: number;
}

/** What the merchant in front of the player is offering. */
export interface Stall {
  merchant: string;
  name: string;
  /** Empty for a caravan, which deals for nowhere. */
  market: string;
  /** Whether this is a caravan carrying its own prices. */
  mobile: boolean;
  currency: string;
  /** What the player has. */
  coin: number;
  /** What the merchant can pay out. `null` is bottomless — a whole town. */
  purse: number | null;
  /** How far an argument has moved the bill. Negative once they have soured. */
  swing: number;
  /** Whether this merchant will argue about a price at all. */
  haggles: boolean;
  /** Whether they have heard enough for now. */
  soured: boolean;
  goods: Priced[];
}

// ── The Workbench ────────────────────────────────────────────────────────────

/** One thing that can be put on the bench. `item` is what a `craft` names. */
export interface BenchThing {
  item: string;
  name: string;
  qty: number;
  equipped: boolean;
  /**
   * Opaque indices of the groups (a recipe, or a craft fallback that makes
   * something) it could be *used* in. Guided and open help only; left out at
   * strict, when nothing lights. Not recipe ids: a front-end only intersects
   * them (`litForUsing` in `crafting.ts`).
   */
  asUsing?: number[];
  /** The same for the groups it could be worked *on* in. */
  asTarget?: number[];
}

/** Another held item that could fill a card's part. */
export interface Alternative {
  item: string;
  name: string;
  qty: number;
}

/** One part of a know-how card. `index` is what `make`'s `using` names. */
export interface CardPart {
  index: number;
  /** Whether it is used, or worked on. */
  role: "using" | "target";
  label: string;
  qty: number;
  consumed: boolean;
  using: string | null;
  usingName: string | null;
  alternatives: Alternative[];
}

/** A recipe the player knows (or, in open help, has all the parts for). */
export interface Card {
  recipe: string;
  name: string;
  tags: string[];
  parts: CardPart[];
  ready: boolean;
  missing: string[];
  reason: string | null;
  minutes: number;
  /** False for a recipe listed in `open` help that has not been made yet. */
  made: boolean;
}

/** Everything the Workbench draws. Absent for a game without crafting. */
export interface Workbench {
  pack: BenchThing[];
  around: BenchThing[];
  knowHow: Card[];
  /** The level in effect, whoever chose it. */
  help: "strict" | "guided" | "open";
  thinkMinutes: number;
  /** The player's own choice, or null when the game's is in force. */
  helpChosen: string | null;
}

export interface View {
  pack: string;
  tick: number;
  outcome: "playing" | "won" | "lost";
  endedBecause: string | null;
  sheet: Sheet;
  carried: Carried[];
  /** What is on or in hand; not part of the pack. */
  worn: Worn[];
  journal: Entry[];
  atlas: Atlas;
  /**
   * The small map of wherever the player is standing, when that place has
   * one — a hub's interior places, or the hub itself seen from inside one
   * of them. Null everywhere else.
   */
  submap: Atlas | null;
  /** Prices, while the player is standing at a counter. */
  stall: Stall | null;
  /**
   * The reflex clock's speed and how combat is played, right now. A
   * projection rather than something only `SpeedChanged`/`CombatModeChanged`
   * carry, so a client that just connected or resumed a save that changed
   * either mid-log still starts from the truth instead of the opening
   * request's own numbers.
   */
  timePressure: number;
  combatMode: string | null;
  /** What stands where the player is and is worth saying so. */
  here: Fixture[];
  /** The Workbench; the key is absent for a game without crafting. */
  workbench?: Workbench;
}

// ── One frame for every reply ────────────────────────────────────────────────

export interface Frame {
  session: string;
  playing: boolean;
  events: GameEvent[];
  choices: string[];
  view: View;
  /** Only on the frame that opened a session from a save. */
  warnings?: string[];
}

/** What the socket sends instead of a frame when it refuses one. */
export interface Refusal {
  error: string;
}

export function isRefusal(message: Frame | Refusal): message is Refusal {
  return "error" in message;
}

/** An action, in the record form the engine decodes. */
export type Action =
  | { kind: "choose"; option: number }
  | { kind: "choose"; prompt: string }
  | {
      kind: "combat.input";
      response: string;
      elapsedMs?: number;
      moveBy?: number;
    }
  | { kind: "wait"; ticks: number }
  | { kind: "wait"; until: string }
  | { kind: "trade"; good: string; qty: number; sell: boolean }
  | { kind: "haggle" }
  | { kind: "look" }
  | { kind: "settings.speed"; timePressure: number }
  | { kind: "settings.combat-mode"; combatMode: string | null }
  | { kind: "settings.crafting-help"; level: string | null }
  | { kind: "think" }
  | { kind: "use"; item: string }
  | { kind: "equip"; item: string }
  | { kind: "unequip"; item: string }
  | { kind: "craft"; using: string[]; targets: string[]; choice?: number }
  | { kind: "make"; recipe: string; using?: Record<string, string> };

/** A save file: packs, seed, character, and everything the player did. */
export interface SaveRecord {
  format: number;
  pack: string;
  seed: string;
  packs: Record<string, string>;
  combatMode?: string;
  timePressure?: number;
  character?: Made;
  startAt?: string;
  startTick?: number;
  actions: Array<Record<string, unknown>>;
}
