/**
 * The engine in this tab, dressed as a service.
 *
 * The same interface the network one implements, so `App` cannot tell them
 * apart — which is what ADR-0005 buys: one implementation, three deployments,
 * and no client-side drift between them.
 *
 * There is no socket here because there is nothing to connect to. A "send"
 * is a `postMessage` to a worker and the frame comes back on the next tick,
 * which is faster than any network and is why combat's window is fair here
 * without anything special being done about it.
 */

import type { Handlers, Link, OpenRequest, Service } from "../api";
import type { CreationOffer, Frame, GameSummary, SaveRecord } from "../protocol";
import type { Ask, Authored, Body, Reply } from "./worker";

/** What the engine is doing while it starts. Empty once it has. */
export type Progress = string | null;

/**
 * What only the engine in this tab can do: take in a game that was fetched
 * from somewhere else. The hosted service has no such door and should not.
 */
export interface Hosting {
  /**
   * Hand the engine a game's zip and make it the only game on offer.
   *
   * @param dir - where it unpacks in the worker's filesystem.
   * @param bytes - the zip.
   * @returns the game, as `listGames` describes it.
   * @throws if the engine refuses it. The message is the engine's own plain
   *   words, one problem per line.
   */
  addGame(dir: string, bytes: Uint8Array): Promise<GameSummary>;
  /**
   * The same, for a published game that arrived as loose files.
   *
   * @param dir - where it unpacks in the worker's filesystem.
   * @param files - each file's path inside the game, and its bytes.
   */
  addGameFiles(dir: string, files: { path: string; bytes: Uint8Array }[]): Promise<GameSummary>;
}

/** The wizard's routes, answered by the engine in this tab. */
export interface Authoring {
  request(method: string, path: string, body?: string): Promise<Authored>;
  /**
   * The game client's side of the same worker, for playing a playtest the
   * wizard opened. One worker holds both, so the playtest the wizard compiled
   * is the very session this plays.
   */
  readonly game?: Service;
}

class Local implements Service, Authoring, Hosting {
  readonly where = "here" as const;
  readonly game: Service = this;

  private worker: Worker | null = null;
  private waiting = new Map<
    number,
    { resolve: (body: unknown) => void; reject: (error: Error) => void }
  >();
  private next = 0;
  private booted: Promise<void> | null = null;
  // Set once a linked game is in: the picker then offers that game alone,
  // which is what following somebody's link means.
  private only: string | null = null;
  // Once the wizard has used this worker it holds the author's projects, and a
  // game screen closing must not take them down with it.
  private authored = false;

  constructor(private readonly onProgress: (progress: Progress) => void) {}

  private start(): Worker {
    if (this.worker !== null) return this.worker;

    const worker = new Worker(new URL("./worker.ts", import.meta.url), {
      type: "module",
    });
    worker.onmessage = (message: MessageEvent<Reply>) => {
      const reply = message.data;
      if ("progress" in reply) {
        this.onProgress(reply.progress);
        return;
      }
      const waiting = this.waiting.get(reply.id);
      if (waiting === undefined) return;
      this.waiting.delete(reply.id);
      if (reply.ok) waiting.resolve(reply.body);
      else waiting.reject(new Error(reply.error));
    };
    this.worker = worker;
    return worker;
  }

  private send<T>(ask: Body): Promise<T> {
    const worker = this.start();
    const id = (this.next += 1);
    return new Promise<T>((resolve, reject) => {
      this.waiting.set(id, {
        resolve: (body) => resolve(body as T),
        reject,
      });
      worker.postMessage({ ...ask, id } as Ask);
    });
  }

  /** Start Python, once, and keep everyone else waiting on the same promise. */
  private ready(): Promise<void> {
    this.booted ??= this.send<string>({ type: "boot" }).then(() => {
      this.onProgress(null);
    });
    return this.booted;
  }

  async listGames(): Promise<{ games: GameSummary[] }> {
    await this.ready();
    const { games } = await this.send<{ games: GameSummary[] }>({ type: "games" });
    const only = this.only;
    return { games: only === null ? games : games.filter((game) => game.id === only) };
  }

  async addGame(dir: string, bytes: Uint8Array): Promise<GameSummary> {
    await this.ready();
    const game = await this.send<GameSummary>({ type: "remote", dir, bytes });
    this.only = game.id;
    return game;
  }

  async addGameFiles(
    dir: string,
    files: { path: string; bytes: Uint8Array }[],
  ): Promise<GameSummary> {
    await this.ready();
    const game = await this.send<GameSummary>({ type: "remote-files", dir, files });
    this.only = game.id;
    return game;
  }

  async creationFor(pack: string, background?: string): Promise<CreationOffer> {
    await this.ready();
    return this.send(
      background === undefined
        ? { type: "creation", pack }
        : { type: "creation", pack, background },
    );
  }

  async openSession(request: OpenRequest): Promise<Frame> {
    await this.ready();
    return this.send({ type: "open", request: { ...request } });
  }

  async resumeSession(save: SaveRecord): Promise<Frame> {
    await this.ready();
    return this.send({ type: "open", request: { save } });
  }

  async fetchSave(): Promise<SaveRecord> {
    await this.ready();
    return this.send({ type: "save" });
  }

  async look(): Promise<Frame> {
    await this.ready();
    return this.send({ type: "look" });
  }

  async request(method: string, path: string, body?: string): Promise<Authored> {
    this.authored = true;
    await this.ready();
    return this.send({
      type: "author",
      method,
      path,
      ...(body === undefined ? {} : { body }),
    });
  }

  connect(_session: string, handlers: Handlers): Link {
    handlers.onTransport("local");
    return {
      send: async (action) => {
        try {
          handlers.onFrame(await this.send<Frame>({ type: "act", action }));
        } catch (error) {
          handlers.onRefusal(
            error instanceof Error ? error.message : String(error),
          );
        }
      },
      close: () => {
        if (this.authored) return;
        this.worker?.terminate();
        this.worker = null;
        this.booted = null;
      },
    };
  }
}

/**
 * A service backed by the engine running in this tab.
 *
 * @param onProgress - called with what the engine is doing while it starts,
 *   and with null once it has. The first load is multi-megabyte, and a line
 *   saying which part is the difference between "slow" and "broken".
 */
export function local(
  onProgress: (progress: Progress) => void,
): Service & Hosting {
  return new Local(onProgress);
}

/**
 * The wizard, running in this tab: `mace.wizard.routes` in a worker, over
 * projects held in memory. What `web/src/author/api.ts` uses when nothing is
 * serving `/api/author`.
 *
 * @param onProgress - as for `local`.
 */
export function localAuthoring(onProgress: (progress: Progress) => void): Authoring {
  return new Local(onProgress);
}
