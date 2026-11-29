/**
 * Projects and IndexedDB: order, serialising, and falling back to memory.
 * The real IDBFS is checked in a browser; these pin the logic around it.
 */

import { describe, expect, it } from "vitest";

import { type PersistentFS, Projects } from "./persist";

function fake(options: { idbfs?: boolean; failLoad?: boolean } = {}) {
  const log: string[] = [];
  let active = 0;
  let overlapped = false;
  const fs: PersistentFS = {
    mkdirTree: (path) => void log.push(`mkdir ${path}`),
    mount: (_type, _options, path) => void log.push(`mount ${path}`),
    filesystems: options.idbfs === false ? {} : { IDBFS: {} },
    syncfs: (populate, done) => {
      log.push(populate ? "load" : "save");
      active += 1;
      if (active > 1) overlapped = true;
      setTimeout(() => {
        active -= 1;
        done(populate && options.failLoad ? new Error("denied") : null);
      }, 5);
    },
  };
  return { fs, log, overlapped: () => overlapped };
}

describe("opening projects", () => {
  it("mounts, then loads before anything is seeded", async () => {
    const { fs, log } = fake();
    const projects = await Projects.open(fs, "/projects", true);
    expect(projects.persistent).toBe(true);
    expect(log).toEqual(["mkdir /projects", "mount /projects", "load"]);
  });

  it("stays in memory with no IndexedDB", async () => {
    const { fs, log } = fake();
    const projects = await Projects.open(fs, "/projects", false);
    expect(projects.persistent).toBe(false);
    expect(log).toEqual(["mkdir /projects"]);
    await projects.flush();
    expect(log).toEqual(["mkdir /projects"]);
  });

  it("stays in memory when the runtime has no IDBFS", async () => {
    const { fs } = fake({ idbfs: false });
    expect((await Projects.open(fs, "/projects", true)).persistent).toBe(false);
  });

  it("stays in memory when loading fails", async () => {
    const { fs } = fake({ failLoad: true });
    expect((await Projects.open(fs, "/projects", true)).persistent).toBe(false);
  });
});

describe("flushing", () => {
  it("never runs two syncs at once, and shares one between waiters", async () => {
    const { fs, log, overlapped } = fake();
    const projects = await Projects.open(fs, "/projects", true);
    log.length = 0;
    const first = projects.flush();
    await new Promise((resolve) => setTimeout(resolve, 1)); // it is mid-sync now
    await Promise.all([first, projects.flush(), projects.flush()]);
    // The two that arrived during the first share the one after it.
    expect(log).toEqual(["save", "save"]);
    expect(overlapped()).toBe(false);
  });

  it("a flush after the last has finished syncs again", async () => {
    const { fs, log } = fake();
    const projects = await Projects.open(fs, "/projects", true);
    log.length = 0;
    await projects.flush();
    await projects.flush();
    expect(log).toEqual(["save", "save"]);
  });
});
