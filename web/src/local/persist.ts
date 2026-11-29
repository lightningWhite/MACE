/**
 * Keeping the author's projects across a reload.
 *
 * The wizard in the tab writes to `/projects/` in Pyodide's filesystem, which
 * is memory. Emscripten's IDBFS mounted there copies it to IndexedDB, but only
 * when told to: `syncfs(false)` pushes memory to storage, `syncfs(true)` pulls
 * storage into memory. So the whole job is two calls, in the right order, and
 * never two at once (ADR-0013, point 3).
 *
 * This is glue and holds no rules. It takes the filesystem as a small
 * structural type so a test can hand it a fake; the worker hands it
 * `pyodide.FS`.
 */

/** The corner of Emscripten's `FS` this uses. */
export interface PersistentFS {
  mkdirTree(path: string): void;
  mount(type: unknown, options: object, path: string): unknown;
  filesystems: { IDBFS?: unknown };
  syncfs(populate: boolean, done: (error: Error | null) => void): void;
}

export class Projects {
  /** True when what is written here outlives the tab. */
  readonly persistent: boolean;

  private fs: PersistentFS;
  private running: Promise<void> = Promise.resolve();
  private waiting: Promise<void> | null = null;

  private constructor(fs: PersistentFS, persistent: boolean) {
    this.fs = fs;
    this.persistent = persistent;
  }

  /**
   * Mount `path` on IndexedDB and load what is stored there.
   *
   * Falls back to plain memory, which is what the wizard had before this,
   * when there is no IndexedDB (a private window in some browsers, Node) or
   * the mount or the load fails. A tab that cannot remember is still a tab
   * that can author.
   *
   * @param fs - Emscripten's filesystem.
   * @param path - Where projects live.
   * @param hasStorage - whether IndexedDB exists in this context.
   */
  static async open(
    fs: PersistentFS,
    path: string,
    hasStorage: boolean = typeof indexedDB !== "undefined",
  ): Promise<Projects> {
    fs.mkdirTree(path);
    const idbfs = fs.filesystems.IDBFS;
    if (!hasStorage || idbfs === undefined) return new Projects(fs, false);
    try {
      fs.mount(idbfs, {}, path);
      const projects = new Projects(fs, true);
      await projects.sync(true);
      return projects;
    } catch {
      return new Projects(fs, false);
    }
  }

  private sync(populate: boolean): Promise<void> {
    return new Promise((resolve, reject) => {
      this.fs.syncfs(populate, (error) => (error === null ? resolve() : reject(error)));
    });
  }

  /**
   * Write memory out to storage.
   *
   * Syncs never overlap: one that arrives while another runs waits for it,
   * and any number that arrive while it waits share the one that follows,
   * since that one will see all of their writes. Resolves once the write that
   * covers this call has finished; a failed write rejects, but does not stop
   * the next one from trying.
   */
  flush(): Promise<void> {
    if (!this.persistent) return Promise.resolve();
    if (this.waiting !== null) return this.waiting;
    const turn = this.running.then(
      () => {
        this.waiting = null;
        return this.sync(false);
      },
      () => {
        this.waiting = null;
        return this.sync(false);
      },
    );
    this.waiting = turn;
    this.running = turn.catch(() => undefined);
    return turn;
  }
}
