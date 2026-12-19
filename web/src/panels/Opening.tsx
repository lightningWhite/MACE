/**
 * Before the first tick: which game, and who you are in it.
 *
 * The question is not built here. `GET /api/games/{pack}/creation` returns a
 * projection with the backgrounds already phrased in English — "strength +8",
 * "2 × bread" — because only the engine knows what a background grants, and a
 * client that spelled it out itself would be reading content and would drift
 * from the terminal's wording. This renders that projection and hands back a
 * `{background, spend}`.
 *
 * The offer is asked for again whenever the background changes, so the points
 * are spent against the numbers the player will actually start with. A poacher
 * deciding where his last five points go should be looking at his stealth.
 */

import { type ReactNode, useEffect, useState } from "react";

import type { Service } from "../api";
import type { Progress } from "../local/engine";
import { useOffline } from "../offline";
import { InstallTip } from "./InstallTip";
import { HowToPlay } from "./HowToPlay";
import type { CreationOffer, GameSummary, Made, SaveRecord } from "../protocol";
import { COMBAT_MODES, SPEED_DEFAULT, SPEED_MAX, SPEED_MIN } from "../protocol";
import { frontEndHref } from "../frontEnds";
import { Browse } from "./Browse";
import { flavours, length, standing, tagline } from "./gameList";
import type { SavedGame } from "../storage";

export function Opening({
  service,
  progress,
  saves,
  onBegin,
  onResume,
  onForget,
  failure,
  banner = null,
}: {
  /** Where the game will run. Null until the client has worked out which. */
  service: Service | null;
  /** What the in-tab engine is doing while it starts, if that is the one. */
  progress: Progress;
  /** What this device has kept, by game id: one slot per game. */
  saves: Record<string, SavedGame>;
  onBegin: (
    pack: string,
    character: Made | null,
    timePressure: number,
    combatMode: string | null,
  ) => void;
  onResume: (save: SaveRecord) => void;
  onForget: (pack: string) => void;
  failure: string | null;
  /** Whose game this is, when it is not one MACE ships. */
  banner?: ReactNode;
}) {
  const [games, setGames] = useState<GameSummary[] | null>(null);
  const [pack, setPack] = useState<string | null>(null);
  const [offer, setOffer] = useState<CreationOffer | null>(null);
  const [background, setBackground] = useState<string | null>(null);
  const [spend, setSpend] = useState<Record<string, number>>({});
  // "As written" (1): fantasy.core's own windupMs values (and the schema
  // default new content gets) are tuned to read comfortably at this
  // setting, so there is no separate client-side softening to layer on top
  // of that any more. Kept as text while typing (`"1."`, `""` mid-edit
  // should not snap back to something else under the player's fingers);
  // `speed`/`speedValid` below are what everything else reads.
  const [speedText, setSpeedText] = useState(String(SPEED_DEFAULT));
  const speed = Number(speedText);
  const speedValid =
    speedText.trim() !== "" &&
    Number.isFinite(speed) &&
    speed >= SPEED_MIN &&
    speed <= SPEED_MAX;
  const [combatMode, setCombatMode] = useState<string | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [browsing, setBrowsing] = useState(false);
  const offline = useOffline();
  const [help, setHelp] = useState(false);
  // A game with a save asks before offering a fresh start: the setup is one
  // tap further in, so "Continue" is never a click away from being lost.
  const [fresh, setFresh] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    if (service === null) return;
    service
      .listGames()
      .then(({ games: found }) => {
        setGames(found);
        if (found.length === 1 && found[0] !== undefined) setPack(found[0].id);
      })
      .catch((error: Error) => setTrouble(error.message));
  }, [service]);

  useEffect(() => {
    if (pack === null || service === null) return;
    setSpend({});
    service
      .creationFor(pack, background ?? undefined)
      .then(setOffer)
      .catch((error: Error) => setTrouble(error.message));
  }, [service, pack, background]);

  const spent = Object.values(spend).reduce((total, points) => total + points, 0);
  const left = (offer?.points ?? 0) - spent;

  function move(stat: string, by: number, room: number): void {
    setSpend((current) => {
      const now = (current[stat] ?? 0) + by;
      if (now < 0 || now > room || (by > 0 && left <= 0)) return current;
      return { ...current, [stat]: now };
    });
  }

  function begin(): void {
    if (pack === null) return;
    const asked = offer?.asksAnything ?? false;
    onBegin(pack, asked ? { background, spend } : null, speed, combatMode);
  }

  const ready =
    pack !== null &&
    offer !== null &&
    speedValid &&
    (!offer.asksAnything || offer.backgrounds.length === 0 || background !== null);

  if (browsing && games !== null) {
    return (
      <Browse
        games={games}
        onBack={() => setBrowsing(false)}
        onPick={(id) => {
          setPack(id);
          setBackground(null);
          setBrowsing(false);
        }}
      />
    );
  }

  const game = games?.find((one) => one.id === pack) ?? null;
  const mine = pack === null ? undefined : saves[pack];
  const state = standing(mine);
  const resumable = mine !== undefined && state.kind !== "finished";
  const setupOpen = pack !== null && (fresh || !resumable);
  const canGoBack = games !== null && games.length > 1;

  function open(id: string): void {
    setPack(id);
    setBackground(null);
    setFresh(false);
    setConfirmDelete(false);
  }

  function back(): void {
    setPack(null);
    setOffer(null);
    setFresh(false);
    setConfirmDelete(false);
  }

  return (
    <main className="opening">
      <header className="opening-lead">
        <div className="opening-title">
          <h1>MACE</h1>
          <p className="dim tagline">Modular Adventure Creation Engine</p>
        </div>
        <nav className="opening-links" aria-label="More">
          <button type="button" className="link-button howto-link" onClick={() => setHelp(true)}>
            How to play
          </button>
          <a className="front-end-link" href={frontEndHref("author")}>
            Build a game
          </a>
        </nav>
      </header>
      {help && <HowToPlay onClose={() => setHelp(false)} />}

      {banner}

      {pack === null && <InstallTip />}

      {offline && (
        <p className="trouble" role="status">
          You are offline. MACE keeps its world on a server for now, so there
          is nothing to play until you are back — but your save is here, on
          this device, and nothing has been lost.
        </p>
      )}
      {trouble !== null && <p className="trouble">{trouble}</p>}
      {failure !== null && <p className="trouble">{failure}</p>}

      {progress !== null && (
        <p className="progress" role="status">
          {progress}
          <span className="dim">
            {" "}
            — this world runs in your browser, so it has to be downloaded once.
          </span>
        </p>
      )}

      {games === null && trouble === null && progress === null && (
        <p className="empty">Looking…</p>
      )}

      {pack === null && games !== null && (
        <section className="library" aria-label="Games">
          <h2>Your games</h2>
          <ul className="games shelf">
            {games.map((one) => {
              const there = standing(saves[one.id]);
              const size = length(one);
              return (
                <li key={one.id}>
                  <button type="button" className="game shelf-game" onClick={() => open(one.id)}>
                    <span className="shelf-top">
                      <span className="game-name">{one.name}</span>
                      <span className={`badge badge-${there.kind}`}>{there.label}</span>
                    </span>
                    {tagline(one) !== "" && <span className="game-blurb">{tagline(one)}</span>}
                    {size !== null && <span className="shelf-meta">{size} game</span>}
                  </button>
                </li>
              );
            })}
          </ul>
          <p className="dim aside">
            <button type="button" className="link-button" onClick={() => setBrowsing(true)}>
              Browse games
            </button>{" "}
            — the featured worlds, or whatever a friend has published.
          </p>
        </section>
      )}

      {pack !== null && game !== null && (
        <section className="game-page" aria-label={game.name}>
          {canGoBack && (
            <button type="button" className="link-button game-back" onClick={back}>
              ‹ All games
            </button>
          )}
          <h2 className="game-title">{game.name}</h2>
          <p className="shelf-badges">
            <span className={`badge badge-${state.kind}`}>{state.label}</span>
            {length(game) !== null && <span className="shelf-meta">{length(game)} game</span>}
          </p>
          {game.description !== null && <p className="game-about">{game.description}</p>}
          {flavours(game).length > 0 && (
            <p className="dim aside">{flavours(game).join(" · ")}</p>
          )}

          {mine !== undefined && (
            <div className="resume">
              {resumable ? (
                <p>
                  You are partway through this one
                  {mine.glance === null ? "" : ` — day ${mine.glance.day}`}
                  {mine.glance === null || mine.glance.place === ""
                    ? ""
                    : `, at ${mine.glance.place}`}
                  .
                </p>
              ) : (
                <p>You finished this one. Start again whenever you like.</p>
              )}
              <div className="row">
                {resumable && (
                  <button
                    type="button"
                    className="primary"
                    onClick={() => onResume(mine.save)}
                  >
                    Continue
                  </button>
                )}
                {resumable && !fresh && (
                  <button type="button" onClick={() => setFresh(true)}>
                    New game
                  </button>
                )}
                {!confirmDelete ? (
                  <button type="button" className="link-button" onClick={() => setConfirmDelete(true)}>
                    Delete save
                  </button>
                ) : (
                  <span className="row confirm-delete">
                    <span>Forget this playthrough?</span>
                    <button
                      type="button"
                      onClick={() => {
                        onForget(pack);
                        setConfirmDelete(false);
                        setFresh(false);
                      }}
                    >
                      Yes, delete it
                    </button>
                    <button type="button" className="link-button" onClick={() => setConfirmDelete(false)}>
                      Keep it
                    </button>
                  </span>
                )}
              </div>
            </div>
          )}
        </section>
      )}

      {setupOpen && (
      <div className="setup">
      {mine !== undefined && resumable && (
        <p className="dim aside">A new game replaces this one's save.</p>
      )}
      {offer?.asksAnything === true && (
        <>
          {offer.backgrounds.length > 0 && (
            <section>
              <h2>Who are you?</h2>
              <ul className="backgrounds">
                {offer.backgrounds.map((one) => (
                  <li key={one.id}>
                    <button
                      type="button"
                      className={one.id === background ? "game chosen" : "game"}
                      aria-pressed={one.id === background}
                      onClick={() => setBackground(one.id)}
                    >
                      <span className="game-name">{one.name}</span>
                      <span className="game-blurb">{one.description}</span>
                      <span className="grants">{one.grants.join(" · ")}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {offer.points > 0 && offer.stats.length > 0 && (
            <section>
              <h2>
                Spend your points <span className="dim">{left} left</span>
              </h2>
              <ul className="spend">
                {offer.stats.map((stat) => {
                  const put = spend[stat.stat] ?? 0;
                  return (
                    <li key={stat.stat}>
                      <span className="spend-name">{stat.stat}</span>
                      <span className="spend-value">
                        {Math.round(stat.base) + put}
                        {put > 0 && <span className="dim"> (+{put})</span>}
                      </span>
                      <span className="row">
                        <button
                          type="button"
                          aria-label={`less ${stat.stat}`}
                          disabled={put === 0}
                          onClick={() => move(stat.stat, -1, stat.room)}
                        >
                          −
                        </button>
                        <button
                          type="button"
                          aria-label={`more ${stat.stat}`}
                          disabled={left <= 0 || put >= stat.room}
                          onClick={() => move(stat.stat, +1, stat.room)}
                        >
                          +
                        </button>
                      </span>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
        </>
      )}

      <section>
        <h2>Combat</h2>
        <p className="dim aside">
          Left as the game sets it unless you say otherwise here.
        </p>
        <ul className="pressures">
          {COMBAT_MODES.map((option) => (
            <li key={option.label}>
              <button
                type="button"
                className={option.value === combatMode ? "game chosen" : "game"}
                aria-pressed={option.value === combatMode}
                onClick={() => setCombatMode(option.value)}
              >
                <span className="game-name">{option.label}</span>
                {option.help !== "" && <span className="game-blurb">{option.help}</span>}
              </button>
            </li>
          ))}
        </ul>
      </section>

      {combatMode !== "tactical" && combatMode !== "auto" && (
        <section>
          <h2>The clock</h2>
          <p className="dim aside">
            Fights telegraph, and you answer inside a window. Speed sets how
            fast that window runs — like a video player's speed control: 1 is
            the fight as written, 2 plays it twice as fast (half the window),
            0.5 plays it at half speed (twice the window). Changes nothing
            else about the fight, and nothing at all if combat above turns
            out untimed.
          </p>
          <label className="speed-field">
            Speed
            <input
              type="number"
              inputMode="decimal"
              min={SPEED_MIN}
              max={SPEED_MAX}
              step={0.05}
              value={speedText}
              onChange={(event) => setSpeedText(event.target.value)}
              aria-invalid={!speedValid}
            />
          </label>
          {!speedValid && (
            <p className="trouble">
              Speed has to be a number between {SPEED_MIN} and {SPEED_MAX}.
            </p>
          )}
        </section>
      )}

      <button type="button" className="primary begin" disabled={!ready} onClick={begin}>
        Begin
      </button>
      </div>
      )}

      {pack !== null && !canGoBack && (
        <p className="dim aside">
          <button type="button" className="link-button" onClick={() => setBrowsing(true)}>
            Browse games
          </button>{" "}
          — the featured worlds, or whatever a friend has published.
        </p>
      )}

      {service !== null && (
        <p className="dim aside">
          {service.where === "here"
            ? "The engine is running in this tab. Nothing you do here leaves it."
            : "Playing against a MACE server."}
        </p>
      )}

      {/* Nothing to author in a tab running purely offline — there is no
          server behind it for `/api/author` to be a route on. Point at how
          to get one instead of leaving the wizard undiscoverable here. */}
      {service !== null && service.where !== "here" ? (
        <p className="dim aside">
          <a
            href="#author"
            onClick={(event) => {
              event.preventDefault();
              window.location.hash = "author";
              window.location.reload();
            }}
          >
            Author this pack
          </a>
        </p>
      ) : (
        service !== null && (
          <p className="dim aside">
            To author a game using the MACE Wizard, see{" "}
            <a
              href="https://github.com/lightningWhite/MACE/blob/main/readme.md#development"
              target="_blank"
              rel="noopener noreferrer"
            >
              running it locally
            </a>
            .
          </p>
        )
      )}
    </main>
  );
}
