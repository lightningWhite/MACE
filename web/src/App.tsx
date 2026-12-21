/**
 * The client.
 *
 * It holds three things and derives everything else: the transcript it has
 * accumulated, the last frame the service sent, and the connection it is
 * sending actions down. There is no model of the world here. Every panel
 * renders `frame.view`, which the engine projected, and the transcript
 * renders `frame.events`, which the engine emitted.
 *
 * The one thing this file decides is what to do when the service says no.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import {
  lookSession,
  remote,
  serviceIsUp,
  type Link,
  type Service,
  type Transport,
} from "./api";
import { local, type Progress } from "./local/engine";
import { Intro } from "./combat/Intro";
import { Aftermath, type Exchange, type Fought } from "./combat/Aftermath";
import { Combat, type Fight } from "./combat/Combat";
import { Character } from "./panels/Character";
import { Choices } from "./panels/Choices";
import { Journal } from "./panels/Journal";
import { HereLine } from "./panels/HereLine";
import { MapView } from "./map/Map";
import { Opening } from "./panels/Opening";
import { Pack } from "./panels/Pack";
import { Settings } from "./panels/Settings";
import { NO_PICKS, Workbench, type BenchPicks } from "./panels/Workbench";
import { asked, interrupts } from "./crafting";
import { StatusLine } from "./panels/StatusLine";
import type {
  Action,
  CombatBegan,
  CombatRouted,
  CombatTell,
  Frame,
  Gauge,
  Made,
  Option,
  SaveRecord,
  WorldStatus,
} from "./protocol";
import { isKind } from "./protocol";
import type { Linked } from "./Linked";
import { RemoteBanner } from "./panels/RemoteBanner";
import { allKept, forget, keep, keepMemory, kept, keptMemory, type SavedGame } from "./storage";
import { useStartInView } from "./scroll";
import { useSplitGrid } from "./useSplitGrid";
import {
  fightEnded,
  fightOf,
  menuOf,
  relabel,
  resolvedOf,
  responsesOf,
  statusOf,
  tellOf,
  transcribe,
  type Fighting,
  type Line,
} from "./transcript";

/** The panels beside the story, in tab order. */
type PanelId = "map" | "character" | "pack" | "journal" | "bench" | "settings";

const PANELS: Array<{ id: PanelId; label: string }> = [
  { id: "map", label: "Map" },
  { id: "character", label: "Character" },
  { id: "pack", label: "Pack" },
  { id: "journal", label: "Journal" },
  // Only for a game with crafting; see `panels` where the tabs are drawn.
  { id: "bench", label: "Bench" },
  { id: "settings", label: "Settings" },
];

/** Stroke icons for the phone's tab bar, drawn in the text's own color. */
const ICONS: Record<PanelId | "story", string> = {
  story: "M4 5h16M4 10h16M4 15h10M4 20h7",
  map: "M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2zM9 4v14M15 6v14",
  character: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c1.5-4 4.5-6 8-6s6.5 2 8 6",
  pack: "M6 8h12l-1 13H7L6 8zM9 8V6a3 3 0 0 1 6 0v2",
  journal: "M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3V4zM9 9h6M9 13h6",
  bench: "M3 10h18M5 10v10M19 10v10M7 10V6h10v4M10 6V4h4v2",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM4 12h2M18 12h2M12 4v2M12 18v2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4",
};

function TabIcon({ id }: { id: PanelId | "story" }) {
  return (
    <svg
      className="tab-icon"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={ICONS[id]} />
    </svg>
  );
}

/** A fight in progress, kept for the summary once it ends. */
interface Tally {
  began: CombatBegan | null;
  tell: CombatTell | null;
  exchanges: Exchange[];
}

/** Every combatant's opening pool, actor to gauge, as `combat.begin` states it. */
function seedVitals(began: CombatBegan): Record<string, Gauge> {
  const table: Record<string, Gauge> = {};
  for (const combatant of began.combatants) table[combatant.actor] = combatant.vital;
  return table;
}

/**
 * The client.
 *
 * @param playtest - A session the wizard already opened, handed over as
 *   `#play/<id>`. The client attaches to it instead of offering to start
 *   one; everything after that is an ordinary playthrough, because that is
 *   all a playtest is.
 */
/** The transcript, split at "now": everything before this tick, and this
 * tick's own lines. */
interface Thread {
  history: Line[];
  latest: Line[];
}

const EMPTY_THREAD: Thread = { history: [], latest: [] };

export function App({
  playtest,
  via,
  onBack,
  linked,
}: {
  playtest?: string;
  /**
   * The engine holding that playtest, when it is the one in this tab (the
   * wizard and the game share a worker). Without it a playtest is on the
   * session service.
   */
  via?: Service;
  /** Leave the playtest for wherever it was started from. */
  onBack?: () => void;
  /** A game opened from a link, already loaded into the in-tab engine. */
  linked?: Linked;
} = {}) {
  // A linked game keeps its save in a slot of its own, keyed by where it came
  // from, so it can never be offered as "carry on" for a bundled game.
  const slot = linked?.link.key;
  const [frame, setFrame] = useState<Frame | null>(null);
  const [thread, setThread] = useState<Thread>(EMPTY_THREAD);
  const [memoryOpen, setMemoryOpen] = useState(false);
  const [status, setStatus] = useState<WorldStatus | null>(null);
  const [menu, setMenu] = useState<Option[]>([]);
  const [transport, setTransport] = useState<Transport>("connecting");
  const [refusal, setRefusal] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Whether the last thing done was done at the Workbench, so the bench shows
  // its result and not the last step's story from somewhere else.
  const [atBench, setAtBench] = useState(false);
  // The last action came from the Pack or the map: its result is shown
  // there, and a phone's sheet stays up, so a player can eat three oysters or
  // walk three roads without leaving it. A ref as well, for `absorb`.
  const [atSheet, setAtSheetState] = useState<"pack" | "map" | null>(null);
  const atSheetRef = useRef<"pack" | "map" | null>(null);
  const setAtSheet = (where: "pack" | "map" | null) => {
    atSheetRef.current = where;
    setAtSheetState(where);
  };
  // What was tapped at the Workbench and not yet sent. Kept here so it
  // survives looking at another panel, and dropped with the game.
  const [benchPicks, setBenchPicks] = useState<BenchPicks>(NO_PICKS);
  // A Craft is in flight; its answer is the next frame (not a refusal).
  const pendingCraft = useRef(false);
  const [answered, setAnswered] = useState<{ id: number; made: boolean } | null>(null);
  const [fight, setFight] = useState<Fight | null>(null);
  // The top bar's slot for the fight's pools; `Combat` draws into it.
  const [barSlot, setBarSlot] = useState<HTMLElement | null>(null);
  const [fought, setFought] = useState<Fought | null>(null);
  // The fight a frame started but the player has not yet agreed to: its
  // lead-in is on the page, and the fight (and any clock) waits for a tap.
  const [intro, setIntro] = useState<CombatBegan | null>(null);
  // How many of the latest frame's `pause` lines the player has passed.
  const [passed, setPassed] = useState(0);
  // Which panel the side shows (desktop) or the sheet holds (phone), and
  // whether that sheet is up. On a desktop the side is always there, so
  // `sheet` only matters on a phone — see `.sheet-open` in styles.css.
  const [panel, setPanel] = useState<PanelId>("map");
  const [sheet, setSheet] = useState(false);
  // One save per game. A linked game has a single slot of its own.
  const [saves, setSaves] = useState<Record<string, SavedGame>>(() => {
    if (linked === undefined) return allKept();
    const only = kept(linked.game.id, slot);
    return only === null ? {} : { [linked.game.id]: { save: only, glance: null } };
  });
  const [service, setService] = useState<Service | null>(null);
  const [progress, setProgress] = useState<Progress>(null);

  const connection = useRef<Link | null>(null);
  const scroller = useRef<HTMLDivElement | null>(null);
  const story = useRef<HTMLElement | null>(null);
  const latest = useRef<HTMLDivElement | null>(null);
  // The first line a Continue just revealed, when it revealed any.
  const revealed = useRef<HTMLParagraphElement | null>(null);
  const pane = useRef<HTMLDivElement | null>(null);
  const shell = useRef<HTMLDivElement | null>(null);
  const acted = useRef(false);
  // Every item name the engine has projected so far, for events (which carry
  // ids) about things that may no longer be in any view.
  const itemNames = useRef<Record<string, string>>({});
  const fighting = useRef<Fighting>({ current: false });
  // The fight as it goes, for the summary once it ends: what opened it, the
  // tell standing, and every exchange with the tell it answered.
  const tally = useRef<Tally>({ began: null, tell: null, exchanges: [] });
  const split = useSplitGrid(shell);
  // A fight a frame started waits behind its lead-in until it is faced.
  const waiting = fight !== null && fight.began === intro;
  const live = waiting ? null : fight;

  /**
   * Take in a frame: append what happened, replace what stands.
   *
   * A frame with no menu in it leaves the last one alone. Combat frames say
   * nothing about choices, and blanking the menu on every one of them would
   * make the world's options flicker in and out of a fight.
   */
  const absorb = useCallback((next: Frame) => {
    setFrame(next);
    // Only the frame that answers a Try can say "something was made" to the
    // Workbench; anything else (a Make, a Think) is not its picks' business.
    if (pendingCraft.current) {
      pendingCraft.current = false;
      const made = next.events.some((event) => isKind(event, "craft.made"));
      setAnswered((current) => ({ id: (current?.id ?? 0) + 1, made }));
    }
    for (const one of next.view.carried) itemNames.current[one.item] = one.name;
    for (const one of [...(next.view.workbench?.pack ?? []), ...(next.view.workbench?.around ?? [])]) {
      itemNames.current[one.item] = one.name;
    }
    // Last tick's "latest" is now history — it happened before this one —
    // and this tick's own lines take its place as what is always on show.
    setPassed(0);
    setIntro(fightOf(next.events));
    const latest = transcribe(
      next.events,
      fighting.current,
      next.view.sheet.entity,
      itemNames.current,
      next.view.sheet.stats.find((gauge) => gauge.role === "vital")?.stat ?? null,
    );
    setThread((current) => ({
      history: [...current.history, ...current.latest],
      latest,
    }));
    // An action from the Pack or the map keeps the sheet up, unless what came
    // of it is something only the story can show: a lead-in that waits for
    // Continue, a fight, a journey stopped on the road, the end of the game.
    if (atSheetRef.current !== null) {
      const story =
        !next.playing ||
        next.view.atlas.journey !== null ||
        latest.some((line) => line.pause === true) ||
        next.events.some(
          (event) => isKind(event, "combat.begin") || isKind(event, "travel.interrupted"),
        );
      if (story) {
        setSheet(false);
        setAtSheet(null);
      }
    }
    const standing = statusOf(next.events);
    if (standing !== null) setStatus(standing);
    const options = menuOf(next.events);
    if (options !== null) setMenu(options);

    // Keep the fight's tally in event order, so each exchange is paired with
    // the tell it answered rather than the one that came after it.
    for (const event of next.events) {
      if (isKind(event, "combat.begin")) {
        tally.current = { began: event, tell: null, exchanges: [] };
        setFought(null);
      } else if (isKind(event, "combat.resolve")) {
        tally.current.exchanges.push({ resolved: event, tell: tally.current.tell });
      } else if (isKind(event, "combat.tell")) {
        tally.current.tell = event;
      } else if (isKind(event, "combat.end")) {
        const { began, exchanges } = tally.current;
        if (began !== null) setFought({ began, ended: event, exchanges: [...exchanges] });
        tally.current = { began: null, tell: null, exchanges: [] };
      }
    }

    // A fight is a tell and the answers to it. `combat.begin` arrives once and
    // carries the mode and the counter matrix, so it is carried forward across
    // exchanges; the tell and the responses come with every one.
    const tell = tellOf(next.events);
    const responses = responsesOf(next.events);
    if (tell !== null && responses !== null) {
      setFight((current) => {
        const opened = fightOf(next.events);
        const began: CombatBegan | null = opened ?? current?.began ?? null;
        if (began === null) return null;
        // A fresh `combat.begin` seeds every combatant's opening pool;
        // otherwise carry forward what the fight has taken so far and let
        // this frame's own `stat.changed` events update it.
        let vitals = opened !== null ? seedVitals(opened) : (current?.vitals ?? seedVitals(began));
        for (const event of next.events) {
          if (!isKind(event, "stat.changed")) continue;
          const known = vitals[event.actor];
          if (known !== undefined && event.stat === known.stat && event.value !== known.value) {
            vitals = {
              ...vitals,
              [event.actor]: { ...known, value: event.value },
            };
          }
        }
        // The exchange this frame resolved, and the tell it answered, are
        // what the fight panel's result beat shows before the next tell. A
        // fresh fight has neither: whatever the last fight ended on is not
        // this fight's news.
        const fresh = opened !== null;
        const routs = next.events.filter((event): event is CombatRouted =>
          isKind(event, "combat.routed"),
        );
        const fled = [
          ...(fresh ? [] : (current?.fled ?? [])),
          ...routs.map((one) => one.actor),
        ];
        const last = fresh ? null : resolvedOf(next.events);
        const lastTell = fresh ? null : (current?.tell ?? null);
        // What the player had to spend when they answered: the new tell's
        // `responses` already show the stamina *after* the exchange.
        const lastHad = fresh ? null : (current?.responses.stamina ?? null);
        // The window opens when the tell reaches the player, not when the
        // engine wrote it: the time on the wire is theirs, not the network's.
        // (The panel moves it later still, past the result beat.)
        return {
          began,
          tell,
          responses,
          vitals,
          openedAt: performance.now(),
          last,
          lastTell,
          lastHad,
          fled,
          routs,
        };
      });
    } else if (fightEnded(next.events)) {
      setFight(null);
    }

    // Time spent at the bench can start a scene, an encounter or a fight, or
    // end the game. Those are answered on the story column, so a phone's
    // sheet (the Workbench included) comes down to show them.
    if (interrupts(next.events) || !next.playing) setSheet(false);

    setRefusal(null);
    setBusy(false);
  }, []);

  // One build, two deployments. The hosted one has a session service; the
  // static one has no server at all and runs the same engine, compiled to
  // WebAssembly, in a worker in this tab. Asking rather than being told at
  // build time is also what lets an offline tab fall through to the engine it
  // already has. See ADR-0005.
  useEffect(() => {
    // A playtest lives in the process the wizard is running in — that is
    // where the half-finished pack is — so there is nothing to ask about.
    if (playtest !== undefined) {
      setService(via ?? remote);
      return;
    }
    // A linked game exists only in this tab's engine, so there is nothing to
    // ask about either.
    if (linked !== undefined) {
      setService(linked.service);
      return;
    }
    let live = true;
    void serviceIsUp().then((up) => {
      if (live) setService(up ? remote : local(setProgress));
    });
    return () => {
      live = false;
    };
  }, [playtest, via, linked]);

  /** Hold the connection open, and keep the save where a reload finds it. */
  const attach = useCallback(
    (opened: Frame, on: Service) => {
      pendingCraft.current = false;
      setBenchPicks(NO_PICKS);
      absorb(opened);
      connection.current = on.connect(opened.session, {
        onFrame: absorb,
        onRefusal: (message) => {
          pendingCraft.current = false;
          setRefusal(message);
          setBusy(false);
        },
        onTransport: setTransport,
      });
    },
    [absorb],
  );

  // Pick up the playthrough the wizard opened. Attaching rather than
  // beginning: the seed, the weather and the kit were all chosen on the
  // author's form, and asking again here would be asking twice.
  useEffect(() => {
    if (playtest === undefined) return;
    const on = via ?? remote;
    // Called on `on`, not pulled off it: the engine in this tab is a class.
    (on.look === undefined ? lookSession(playtest) : on.look(playtest))
      .then((opened) => attach(opened, on))
      .catch((error: Error) => setFailure(error.message));
  }, [playtest, via, attach]);

  // ADR-0009: nothing but the client is holding on to this playthrough — not
  // the service, and certainly not a tab that might be closed.
  useEffect(() => {
    const session = frame?.session;
    if (session === undefined || service === null) return;
    // Except a playtest, whose save would be a lie: the weather and the extra
    // kit are set on the opening state rather than smuggled into content, so
    // they are not in the action log and would not come back. Keeping one
    // would also put a half-finished pack in the player's "carry on".
    if (playtest !== undefined) return;
    // The story before this step, as of this frame: what "Memory" shows, and
    // what a resume could not otherwise bring back (see `carryOn`).
    const before = thread.history;
    service
      .fetchSave(session)
      .then((save) => {
        // Where the game had got to, so the games list can say so.
        const standing = statusOf(frame?.events ?? []) ?? status;
        const glance = {
          day: standing?.day ?? 1,
          place: standing?.place ?? "",
          finished: frame?.playing === false,
        };
        keep(save, slot, glance);
        keepMemory(before, save.actions.length, save.pack, slot);
        setSaves((current) => ({ ...current, [save.pack]: { save, glance } }));
      })
      .catch(() => undefined);
  }, [frame, service]);

  // Stay at the foot of memory as it grows, so the tick just folded into
  // history is the one already in view rather than one a reader has to
  // scroll to find. Setting `scrollTop` rather than calling `scrollIntoView`
  // because the smoothness is the stylesheet's business, and it already
  // knows to drop it for a reader who has asked for less motion.
  useEffect(() => {
    const box = scroller.current;
    if (box !== null) box.scrollTop = box.scrollHeight;
  }, [thread.history]);

  // Open memory at its foot, too: the box is made fresh each time it opens,
  // and a reader opening it wants what happened just before, not the
  // beginning of the game. At once, not smoothly: nothing is arriving.
  useEffect(() => {
    const box = scroller.current;
    if (!memoryOpen || box === null) return;
    if (typeof box.scrollTo === "function") {
      box.scrollTo({ top: box.scrollHeight, behavior: "instant" });
    } else {
      box.scrollTop = box.scrollHeight;
    }
  }, [memoryOpen]);

  // Bring what just happened to the top of the story column, with the
  // choices it led to right under it. Every time: a long column stays wherever
  // it was scrolled otherwise, and the new lines arrive below the fold. Also
  // when a fight ends or its summary is dismissed, since the panel that
  // leaves changes how tall everything above the new lines is.
  //
  // A Continue is a new batch too, though it adds to the tick already on show
  // rather than replacing it: the lines it lets through lead, not the lines
  // read before it. Left keyed on the tick alone, nothing re-aimed after a
  // Continue, and focus going to the first choice below the new lines pulled
  // the column to its foot, past them.
  const lastPause = thread.latest.flatMap((entry, at) => (entry.pause ? [at] : []))[passed - 1];
  const revealedAt = lastPause === undefined ? 0 : lastPause + 1;
  useStartInView(story, passed > 0 ? revealed : latest, thread.latest, [
    live === null,
    fought === null,
    passed,
  ]);

  // The page itself, not just a pane inside it — narrow screens give `.shell`
  // no scroll box of its own (see `styles.css`'s `@media (max-width: 52rem)`),
  // so the window carries whatever scroll position `Opening`'s character
  // creation form left it at. Left alone, a player who scrolled down to press
  // "Begin" lands mid-page instead of at the introduction they just started.
  // Keyed on the null→frame transition itself, so this fires once when a
  // session actually starts or is resumed, never again while it keeps running.
  const started = frame !== null;
  useEffect(() => {
    if (started) window.scrollTo(0, 0);
  }, [started]);

  // The button a player pressed is gone by the time the frame lands, so
  // without this focus falls back to the document and the next Tab starts
  // from the top of the page — a keyboard player would have to tab back into
  // the game after every single turn. Focus moves only when the player
  // acted, never on the opening frame, which would take it from whatever
  // they were reading.
  useEffect(() => {
    if (!acted.current) return;
    acted.current = false;
    pane.current
      ?.querySelector<HTMLButtonElement>("button:not(:disabled)")
      // Without scrolling to it: where the column rests is `useStartInView`'s
      // business, and a button at the foot of a long passage would otherwise
      // drag the column down past the start of what just happened.
      ?.focus({ preventScroll: true });
  }, [frame, passed, intro]);

  useEffect(() => () => connection.current?.close(), []);

  function begin(
    pack: string,
    character: Made | null,
    timePressure: number,
    combatMode: string | null,
  ): void {
    if (service === null) return;
    setFailure(null);
    service
      .openSession({
        pack,
        timePressure,
        ...(character === null ? {} : { character }),
        ...(combatMode === null ? {} : { combatMode }),
      })
      .then((opened) => attach(opened, service))
      .catch((error: Error) => setFailure(error.message));
  }

  function carryOn(save: SaveRecord): void {
    if (service === null) return;
    setFailure(null);
    service
      .resumeSession(save)
      .then((opened) => {
        // The replay already happened, in silence. Re-reading a whole
        // playthrough is not resuming it: what the player wants back is the
        // room they were standing in, which is the last step's events.
        attach(opened, service);
        // What the player is shown is a room they have read before.
        setPassed(Number.POSITIVE_INFINITY);
        // The silent replay brings back the room but not the story that led
        // to it, so the transcript kept beside the save goes in front.
        const memory = keptMemory(save.pack, save.actions.length, slot);
        if (memory !== null && memory.length > 0) {
          setThread((current) => ({
            history: [...relabel(memory), ...current.history],
            latest: current.latest,
          }));
        }
        if (opened.warnings?.length) {
          setRefusal(opened.warnings.join(" "));
        }
      })
      .catch((error: Error) => setFailure(error.message));
  }

  function startOver(pack: string): void {
    forget(pack, slot);
    setSaves((current) => {
      const { [pack]: _gone, ...rest } = current;
      return rest;
    });
  }

  function choose(option: number): void {
    pendingCraft.current = false;
    setAtBench(false);
    setAtSheet(null);
    setBusy(true);
    acted.current = true;
    void connection.current?.send({ kind: "choose", option });
  }

  function answer(action: Action): void {
    pendingCraft.current = false;
    setAtBench(false);
    setAtSheet(null);
    setBusy(true);
    acted.current = true;
    void connection.current?.send(action);
  }

  /**
   * An action from the Workbench: the same as `answer`, without taking focus
   * to the story's first choice, which on a phone is under the sheet the
   * player is working in.
   */
  function work(action: Action): void {
    pendingCraft.current = action.kind === "craft";
    setAtBench(true);
    setAtSheet(null);
    setBusy(true);
    void connection.current?.send(action);
  }

  /** A journey begun on the map: like `fromPack`, the player stays on it. */
  function fromMap(option: number): void {
    pendingCraft.current = false;
    setAtBench(false);
    setAtSheet("map");
    setBusy(true);
    void connection.current?.send({ kind: "choose", option });
  }

  /**
   * An action from the Pack: eat, wear, take off. Like `work`, it leaves the
   * player where they are and focus where it was; the result is drawn in the
   * Pack itself.
   */
  function fromPack(action: Action): void {
    pendingCraft.current = false;
    setAtBench(false);
    setAtSheet("pack");
    setBusy(true);
    void connection.current?.send(action);
  }

  function changeSpeed(speed: number): void {
    answer({ kind: "settings.speed", timePressure: speed });
  }

  function changeCombatMode(mode: string | null): void {
    answer({ kind: "settings.combat-mode", combatMode: mode });
  }

  function changeCraftingHelp(level: string | null): void {
    answer({ kind: "settings.crafting-help", level });
  }

  /**
   * Step back to the picker without losing the playthrough.
   *
   * The session itself is untouched — it is on the server, or in this tab's
   * own worker, either way outliving this — so leaving is nothing more than
   * this component forgetting it was looking at one. `saved` is still what
   * it was, so the picker offers "carry on" for exactly this game if there
   * is nowhere else to go, and starting a different one is the ordinary
   * `begin` a fresh player would use.
   */
  function leave(): void {
    connection.current?.close();
    connection.current = null;
    setFrame(null);
    setThread(EMPTY_THREAD);
    setMemoryOpen(false);
    setStatus(null);
    setMenu([]);
    setFight(null);
    setPanel("map");
    setAtBench(false);
    pendingCraft.current = false;
    setBenchPicks(NO_PICKS);
    setRefusal(null);
    setBusy(false);
    setTransport("connecting");
  }

  if (frame === null && playtest !== undefined) {
    // Nothing to offer and nothing to choose: this playthrough already
    // exists. Either it arrives, or the wizard that opened it is gone.
    return (
      <main className="opening">
        <p className="dim">{failure ?? "Opening the playtest…"}</p>
        {onBack === undefined ? null : (
          <button type="button" className="link-button" onClick={onBack}>
            ‹ Back to the wizard
          </button>
        )}
      </main>
    );
  }

  if (frame === null) {
    return (
      <Opening
        service={service}
        progress={progress}
        saves={saves}
        onBegin={begin}
        onResume={carryOn}
        onForget={startOver}
        failure={failure}
        banner={
          linked === undefined ? null : (
            <RemoteBanner link={linked.link} name={linked.game.name} />
          )
        }
      />
    );
  }

  const effort = frame.view.sheet.stats.find((gauge) => gauge.role === "effort") ?? null;
  const vital = frame.view.sheet.stats.find((gauge) => gauge.role === "vital") ?? null;
  // Once a fight's tell is up, the story lines above it — the troll stepping
  // out, the exchanges so far — would only push the tell and the answers
  // down the screen, and the fight panel's result beat already says what
  // happened. They are left out of the column (they stay in memory).
  // `pause` lines hold what follows them: the rest of the frame, the menu,
  // the fight. The line itself is read; the button is what's held back.
  const stops = thread.latest.flatMap((entry, at) => (entry.pause ? [at] : []));
  const stopAt = stops[passed];
  // Not mid-fight: a fight's own frames have no lead-in to hold.
  const blocked = frame.playing && live === null && stopAt !== undefined;
  const visible = blocked ? thread.latest.slice(0, stopAt + 1) : thread.latest;
  const shown = live === null ? visible : [];
  // Nothing else may skip a pause or an unfaced fight.
  const holding = blocked || waiting;
  const bench = frame.view.workbench;
  // The Bench tab exists only where the engine projected a Workbench.
  const panels = PANELS.filter((one) => one.id !== "bench" || bench !== undefined);
  const open = (id: PanelId) => {
    setPanel(id);
    setSheet(true);
  };

  return (
    <div
      className={["shell", sheet && "sheet-open", (live !== null || waiting) && "shell-fighting"]
        .filter(Boolean)
        .join(" ")}
      ref={shell}
      style={{ "--col-split": `${split.colPercent}%` } as React.CSSProperties}
    >
      {/* Where, when and how you are — always in view, on every screen. */}
      <div className={live !== null ? "topbar topbar-fight" : "topbar"}>
        {/* Mid-fight the tab bar is away, so this is the only way out; it is
            a compact link so the fight still fits the screen unscrolled. */}
        {onBack !== undefined && (
          <button
            type="button"
            className={
              live === null
                ? "link-button playtest-back"
                : "link-button playtest-back playtest-back-fight"
            }
            onClick={onBack}
          >
            ‹ Back to the wizard
          </button>
        )}
        {live === null && (
          <StatusLine
            status={status}
            sheet={frame.view.sheet}
            journey={frame.view.atlas.journey}
            onExposure={() => open("character")}
            onNeed={() => open("pack")}
          />
        )}
        {/* A connection that isn't right is worth knowing about on any tab;
            one that is right is in Settings, out of the way. */}
        {(transport === "polling" || transport === "connecting") && (
          <p className={`transport transport-${transport} topbar-transport`}>
            {transport === "polling" ? "reconnecting — playing over HTTP" : "connecting…"}
          </p>
        )}
        {/* In a fight the pools are the fight's own — both sides, with the
            damage chips — drawn here by `Combat` so they stay in view. */}
        {live !== null && <div className="fightbar" ref={setBarSlot} />}
        {live === null && <div className="topbar-pools" aria-hidden="true">
          {[vital, effort].map((gauge) =>
            gauge === null ? null : (
              <span key={gauge.stat} className={`topbar-pool topbar-pool-${gauge.role}`}>
                <span className="topbar-pool-name">{gauge.stat}</span>
                <span className="topbar-pool-bar">
                  <span
                    style={{
                      inlineSize: `${
                        gauge.maximum ? Math.max(0, Math.min(1, gauge.value / gauge.maximum)) * 100 : 0
                      }%`,
                    }}
                  />
                </span>
                <span className="topbar-pool-count">
                  {Math.round(gauge.value)}
                  {gauge.maximum !== null && <span className="dim">/{Math.round(gauge.maximum)}</span>}
                </span>
              </span>
            ),
          )}
        </div>}
      </div>

      {/* The story and what you may do about it, as one column: the choices
          sit right under the lines that led to them. */}
      <main className={live !== null ? "story story-fighting" : "story"} ref={story}>
        {live === null && (
          <section className={memoryOpen ? "memory memory-open" : "memory"}>
            <button
              type="button"
              className="memory-toggle"
              aria-expanded={memoryOpen}
              onClick={() => setMemoryOpen((open) => !open)}
            >
              Memory
            </button>
            {memoryOpen && (
              <div className="transcript" role="log" aria-live="polite" ref={scroller}>
                {thread.history.map((entry) => (
                  <p key={entry.id} className={`line line-${entry.tone}`}>
                    {entry.text}
                  </p>
                ))}
              </div>
            )}
          </section>
        )}

        {/* What just happened, always in view whether memory is open or
            closed — the collapsed state has to still be a game, not just a
            toggle. */}
        <div className="current-tick transcript" role="log" aria-live="polite" ref={latest}>
          {shown.map((entry, at) => (
            <p
              key={entry.id}
              className={`line line-${entry.tone}`}
              ref={at === revealedAt ? revealed : undefined}
            >
              {entry.text}
            </p>
          ))}
        </div>

        {live === null && frame.playing && (
          <HereLine fixtures={frame.view.here} />
        )}

        <div className="action" ref={pane} aria-busy={busy}>
          {refusal !== null && <p className="trouble">{refusal}</p>}

          {frame.playing && blocked ? (
            <button
              type="button"
              className="primary"
              onClick={() => {
                acted.current = true;
                setPassed((count) => count + 1);
              }}
              autoFocus
            >
              Continue
            </button>
          ) : frame.playing && waiting && fight !== null ? (
            <Intro began={fight.began} onFace={() => {
                acted.current = true;
                setIntro(null);
              }} />
          ) : frame.playing && live !== null ? (
            <Combat
              fight={live}
              onAnswer={answer}
              busy={busy}
              staminaOf={effort?.maximum ?? null}
              barSlot={barSlot}
            />
          ) : frame.playing && fought !== null ? (
            <Aftermath fought={fought} onContinue={() => setFought(null)} />
          ) : frame.playing ? (
            <Choices options={menu} onChoose={choose} busy={busy} />
          ) : (
            <div className="ending-panel">
              <p className="line line-ending">
                {frame.view.outcome === "won" ? "You won." : "You lost."}
              </p>
              {frame.view.endedBecause !== null && (
                <p className="dim">{frame.view.endedBecause}</p>
              )}
              <button type="button" className="primary" onClick={() => window.location.reload()}>
                Again
              </button>
            </div>
          )}
        </div>
      </main>

      {/* One set of tabs for both screens: across the top of the side panel
          on a desktop, a bottom bar on a phone — where "Story" also appears,
          to put the sheet away. One set, so nothing is drawn twice. */}
      <nav className="tabs" aria-label="Panels">
        <button
          type="button"
          className="tab tab-story"
          aria-pressed={!sheet}
          onClick={() => setSheet(false)}
        >
          <TabIcon id="story" />
          <span>Story</span>
        </button>
        <div role="tablist" aria-label="Panels" className="tab-list">
          {panels.map((one) => (
            <button
              key={one.id}
              type="button"
              role="tab"
              id={`tab-${one.id}`}
              className="tab"
              aria-selected={panel === one.id}
              aria-controls={`panel-${one.id}`}
              onClick={() => open(one.id)}
            >
              <TabIcon id={one.id} />
              <span>{one.label}</span>
            </button>
          ))}
        </div>
      </nav>

      <aside
        className="sidebar"
        role="tabpanel"
        id={`panel-${panel}`}
        aria-labelledby={`tab-${panel}`}
      >
        <button type="button" className="sidebar-close" onClick={() => setSheet(false)}>
          ‹ Back to the story
        </button>
        {panel === "map" && (
          <div className="sidebar-map">
            {atSheet === "map" && visible.length > 0 && (
              <div className="map-latest transcript" role="status" aria-live="polite">
                {visible.map((entry) => (
                  <p key={entry.id} className={`line line-${entry.tone}`}>
                    {entry.text}
                  </p>
                ))}
              </div>
            )}
            <MapView
              atlas={frame.view.atlas}
              carried={frame.view.carried}
              onTravel={fromMap}
              busy={busy || holding}
            />
            {frame.view.submap != null && (
              <MapView
                atlas={frame.view.submap}
                carried={frame.view.carried}
                onTravel={fromMap}
                busy={busy || holding}
                heading="Close by"
              />
            )}
          </div>
        )}
        {panel === "character" && (
          <Character sheet={frame.view.sheet} worn={frame.view.worn} />
        )}
        {panel === "pack" && (
          <Pack
            carried={frame.view.carried}
            worn={frame.view.worn}
            busy={busy || fight !== null || holding}
            latest={atSheet === "pack" ? visible : []}
            onAct={fromPack}
          />
        )}
        {panel === "journal" && <Journal journal={frame.view.journal} />}
        {panel === "bench" && bench !== undefined && (
          <Workbench
            bench={bench}
            busy={busy || holding}
            latest={atBench ? visible : []}
            choose={atBench ? asked(frame.events) : null}
            answered={answered}
            picks={benchPicks}
            onPicks={setBenchPicks}
            onCraft={(using, targets, choice) =>
              work({
                kind: "craft",
                using,
                targets,
                ...(choice === undefined ? {} : { choice }),
              })
            }
            onMake={(recipe, using) =>
              work({
                kind: "make",
                recipe,
                ...(Object.keys(using).length === 0 ? {} : { using }),
              })
            }
            onThink={() => work({ kind: "think" })}
          />
        )}
        {panel === "settings" && (
          <div className="sidebar-settings">
            <Settings
              speed={frame.view.timePressure}
              combatMode={frame.view.combatMode}
              locked={fight !== null || busy}
              onChangeSpeed={changeSpeed}
              onChangeCombatMode={changeCombatMode}
              {...(bench === undefined
                ? {}
                : { craftingHelp: bench.helpChosen, onChangeCraftingHelp: changeCraftingHelp })}
            />
            {linked !== undefined && (
              <RemoteBanner link={linked.link} name={linked.game.name} />
            )}
            {onBack !== undefined && (
              <button type="button" className="link-button leave-game" onClick={onBack}>
                ‹ Back to the wizard
              </button>
            )}
            {playtest === undefined && (
              <button type="button" className="link-button leave-game" onClick={leave}>
                ‹ Choose a different game
              </button>
            )}
            <p className={`transport transport-${transport}`}>
              {transport === "local"
                ? "running in this tab"
                : transport === "socket"
                  ? "connected"
                  : transport === "polling"
                    ? "reconnecting — playing over HTTP"
                    : "connecting…"}
            </p>
          </div>
        )}
      </aside>

      {/* The story column against the side panel — one divider, hidden on
          a phone, where the side is a sheet and there is nothing to divide. */}
      <div
        className="col-resizer"
        role="separator"
        aria-orientation="vertical"
        aria-label="Resize the story against the side panel"
        tabIndex={0}
        {...split.columnHandle}
      />
    </div>
  );
}
