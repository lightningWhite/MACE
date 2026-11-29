/**
 * Auto-save, against a fake GitHub, a fake wizard and fake timers.
 *
 * What is checked: a burst of saves is one push after a quiet period; a
 * refusal stops it and nothing is overwritten; offline it queues and resumes;
 * the setting turns it off; outside changes under review hold it back; and the
 * status line says each of these in words.
 */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Frame } from "../protocol";
import { resetReturn } from "./auth";
import { QUIET_MS, ago, readAutoSaveSetting, statusText } from "./autosave";
import { GitHub, type Repo } from "./client";
import { githubHosts } from "./config";
import { FakeGitHub } from "./fakeGitHub";
import { GitHubPanel, type Author } from "./GitHubPanel";
import { save, textToBase64, writeSynced } from "./sync";

const CONFIG = {
  clientId: "Iv1.abc",
  appSlug: "mace-authoring",
  workerUrl: "https://worker.example",
  galleryRepo: "lightningWhite/MACE",
};

const TINY: Record<string, string> = {
  "pack.yml": "id: tiny\n",
  "locations.yml": "locations: []\n",
};

const wire = (files: Record<string, string>) =>
  Object.entries(files).map(([path, text]) => ({ path, data: textToBase64(text) }));

let fake: FakeGitHub;
let disk: Record<string, string>;
let author: Author & { projectFiles: ReturnType<typeof vi.fn>; sendFiles: ReturnType<typeof vi.fn> };

function wizard() {
  const frame = { desk: { toReview: 0 }, pack: { id: "tiny" } } as unknown as Frame;
  const made = {
    projectFiles: vi.fn(async (_save?: boolean) => ({ id: "tiny", files: wire(disk) })),
    sendFiles: vi.fn(async (files: { path: string; data: string }[], deleted: string[] = []) => {
      for (const one of files) disk[one.path] = atob(one.data);
      for (const path of deleted) delete disk[path];
      return frame;
    }),
    publishedFiles: vi.fn(),
  };
  return made as unknown as typeof author;
}

/** The game already on the backup, and this device knowing it. */
async function connected() {
  fake.addRepo("mace-projects");
  const gh = new GitHub("tok", githubHosts({ hostname: "x", search: "" }, null), fake.fetch);
  const repo = (await gh.repo("ada", "mace-projects")) as Repo;
  const done = await save(gh, repo, "tiny", wire(disk), null);
  writeSynced(repo, "tiny", done.synced);
}

const realTimeout = setTimeout;

/** Move the clock on, and let the real (crypto) work behind each fetch finish. */
async function flush(ms = 50) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
    for (let i = 0; i < 4; i += 1) await new Promise<void>((done) => realTimeout(done, 5));
    await vi.advanceTimersByTimeAsync(0);
  });
}

type Extra = { saves?: number; blocked?: boolean };

function draw(extra: Extra = {}) {
  const props = { onFrame: vi.fn(), onOpened: vi.fn(), go: vi.fn(), open: vi.fn() };
  const shown = (more: Extra) => (
    <GitHubPanel pack="tiny" config={CONFIG} author={author} fetcher={fake.fetch} {...props} {...more} />
  );
  const drawn = render(shown(extra));
  return { ...props, again: (more: Extra) => drawn.rerender(shown(more)) };
}

function onLine(value: boolean) {
  Object.defineProperty(window.navigator, "onLine", { value, configurable: true });
}

const commits = () => fake.commitCount("mace-projects");

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"] });
  localStorage.clear();
  sessionStorage.clear();
  resetReturn();
  history.replaceState(null, "", "/");
  localStorage.setItem("mace.github.token", JSON.stringify({ token: "tok" }));
  fake = new FakeGitHub();
  disk = { ...TINY };
  author = wizard();
  await connected();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  onLine(true);
  vi.unstubAllGlobals();
});

describe("saving by itself", () => {
  it("is one push after a quiet period, however many saves came before it", async () => {
    const view = draw({ saves: 0 });
    await flush();
    const before = commits();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(10_000);
    disk["locations.yml"] = "locations: [a, b]\n";
    view.again({ saves: 2 });
    await flush(QUIET_MS - 1_000); // 29s after the first, 19s after the second
    expect(commits()).toBe(before);
    await flush(2_000);
    expect(commits()).toBe(before + 1);
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: [a, b]\n");
    // It pushes what is saved, not what is being typed.
    expect(author.projectFiles).toHaveBeenLastCalledWith(false);
    expect(fake.calls.find((c) => c.method === "PATCH")?.body?.force).toBe(false);
  });

  it("goes again for a save that arrives while a push is running", async () => {
    const view = draw({ saves: 0 });
    await flush();
    const before = commits();
    let release: () => void = () => undefined;
    const real = author.projectFiles.getMockImplementation() as () => Promise<unknown>;
    author.projectFiles.mockImplementationOnce(
      () => {
        const taken = real(); // the files as they were when the push began
        return new Promise((resolve) => (release = () => resolve(taken)));
      },
    );
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    expect(screen.getByText("Saving to GitHub…")).toBeTruthy();
    disk["locations.yml"] = "locations: [a, b]\n";
    view.again({ saves: 2 });
    await act(async () => release());
    await flush();
    await flush(QUIET_MS + 100);
    expect(commits()).toBe(before + 2);
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: [a, b]\n");
  });

  it("says what it is doing, and how long ago it saved", async () => {
    const view = draw({ saves: 0 });
    await flush();
    expect(screen.getByText(/Auto-save is on/)).toBeTruthy();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(100);
    expect(screen.getByText(/will go to GitHub in a moment/)).toBeTruthy();
    await flush(QUIET_MS);
    expect(screen.getByText("Saved to GitHub just now")).toBeTruthy();
    await flush(2 * 60_000);
    expect(screen.getByText("Saved to GitHub 2 min ago")).toBeTruthy();
  });

  it("leaves a game that was never put on GitHub alone, and says how to start", async () => {
    localStorage.removeItem("mace.github.synced/ada/mace-projects/tiny");
    const view = draw({ saves: 0 });
    await flush();
    const before = commits();
    view.again({ saves: 1 });
    await flush(QUIET_MS * 2);
    expect(commits()).toBe(before);
    expect(screen.getByText(/Press Save to GitHub once/)).toBeTruthy();
  });
});

describe("the panel's own steadiness", () => {
  it("looks at GitHub once however often its parent redraws (the build's config is one object)", async () => {
    vi.stubEnv("VITE_GITHUB_APP_CLIENT_ID", "x");
    vi.stubEnv("VITE_GITHUB_APP_SLUG", "y");
    vi.stubEnv("VITE_AUTH_WORKER_URL", "https://w");
    const shown = (saves: number) => <GitHubPanel pack="tiny" author={author} fetcher={fake.fetch} onFrame={vi.fn()} onOpened={vi.fn()} saves={saves} />;
    const drawn = render(shown(0));
    await flush();
    for (let n = 1; n <= 3; n += 1) {
      drawn.rerender(shown(n));
      await flush(100);
    }
    expect(fake.calls.filter((c) => c.path === "/user")).toHaveLength(1);
    vi.unstubAllEnvs();
  });
});

describe("the first manual save", () => {
  it("starts auto-save, and the line says it just saved", async () => {
    localStorage.removeItem("mace.github.synced/ada/mace-projects/tiny");
    fake.repos.get("mace-projects")!.head = null; // as if nothing was ever saved
    const view = draw({ saves: 0 });
    await flush();
    fireEvent.click(screen.getByRole("button", { name: "Save to GitHub" }));
    await flush();
    expect(screen.getByText("Saved to GitHub just now")).toBeTruthy();
    const before = commits();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    expect(commits()).toBe(before + 1);
  });
});

describe("when GitHub has moved", () => {
  it("stops, pushes nothing, says so, and resumes once their changes are in", async () => {
    const view = draw({ saves: 0 });
    await flush();
    await fake.push("mace-projects", { "tiny/notes.yml": "notes: hi\n" });
    const theirs = commits();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    expect(commits()).toBe(theirs);
    expect(screen.getByText("Waiting for you: GitHub has newer changes")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Bring in their changes" })).toBeTruthy();

    // Further saves do not try again.
    const patches = fake.calls.filter((c) => c.method === "PATCH").length;
    view.again({ saves: 2 });
    await flush(QUIET_MS * 2);
    expect(fake.calls.filter((c) => c.method === "PATCH").length).toBe(patches);
    expect(fake.read("mace-projects", "tiny/notes.yml")).toBe("notes: hi\n");

    // Bringing them in is the author's act, and it lifts the hold.
    fireEvent.click(screen.getByRole("button", { name: "Bring in their changes" }));
    await flush();
    expect(author.sendFiles).toHaveBeenCalled();
    expect(disk["notes.yml"]).toBe("notes: hi\n");
    await flush(QUIET_MS + 100);
    expect(fake.read("mace-projects", "tiny/locations.yml")).toBe("locations: [a]\n");
    expect(fake.read("mace-projects", "tiny/notes.yml")).toBe("notes: hi\n");
  });

  it("notices on opening, with one cheap look, and never pulls by itself", async () => {
    await fake.push("mace-projects", { "tiny/notes.yml": "notes: hi\n" });
    draw({ saves: 0 });
    await flush();
    expect(screen.getByText("Waiting for you: GitHub has newer changes")).toBeTruthy();
    expect(author.sendFiles).not.toHaveBeenCalled();
    expect(disk["notes.yml"]).toBeUndefined();
  });

  it("does not call it moved when only another game was saved", async () => {
    await fake.push("mace-projects", { "other/pack.yml": "id: other\n" });
    draw({ saves: 0 });
    await flush();
    expect(screen.queryByText(/newer changes/)).toBeNull();
    expect(screen.getByText(/Auto-save is on/)).toBeTruthy();
  });

  it("reads only the branch when nothing moved", async () => {
    draw({ saves: 0 });
    await flush();
    const looked = fake.calls.length;
    await flush(5_000);
    expect(fake.calls).toHaveLength(looked);
    expect(fake.calls.filter((c) => c.path.includes("/git/trees") && c.method === "GET")).toHaveLength(1); // the setup save's own
  });
});

describe("offline", () => {
  it("queues the push and sends it when the browser is back", async () => {
    const view = draw({ saves: 0 });
    await flush();
    const before = commits();
    onLine(false);
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    expect(commits()).toBe(before);
    expect(screen.getByText("Offline — will save to GitHub when you're back")).toBeTruthy();

    onLine(true);
    await act(async () => {
      window.dispatchEvent(new Event("online"));
    });
    await flush(3_000);
    expect(commits()).toBe(before + 1);
    expect(screen.getByText("Saved to GitHub just now")).toBeTruthy();
  });

  it("checks whether GitHub moved when it comes back, and then does not push", async () => {
    const view = draw({ saves: 0 });
    await flush();
    onLine(false);
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    await fake.push("mace-projects", { "tiny/notes.yml": "notes: hi\n" });
    const theirs = commits();
    onLine(true);
    await act(async () => {
      window.dispatchEvent(new Event("online"));
    });
    await flush(5_000);
    expect(commits()).toBe(theirs);
    expect(screen.getByText("Waiting for you: GitHub has newer changes")).toBeTruthy();
  });
});

describe("the setting", () => {
  it("is on by default and remembered per device when turned off", async () => {
    expect(readAutoSaveSetting()).toBe(true);
    const view = draw({ saves: 0 });
    await flush();
    const box = screen.getByRole("checkbox", { name: /Save to GitHub automatically/ }) as HTMLInputElement;
    expect(box.checked).toBe(true);
    fireEvent.click(box);
    expect(localStorage.getItem("mace.github.autosave")).toBe("off");
    expect(readAutoSaveSetting()).toBe(false);

    const before = commits();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS * 2);
    expect(commits()).toBe(before);
    expect(screen.queryByText(/Saved to GitHub/)).toBeNull();
  });

  it("stays off on the next visit", async () => {
    localStorage.setItem("mace.github.autosave", "off");
    draw({ saves: 0 });
    await flush();
    expect((screen.getByRole("checkbox", { name: /automatically/ }) as HTMLInputElement).checked).toBe(false);
  });
});

describe("changes from outside", () => {
  it("holds the push until they have been reviewed", async () => {
    const view = draw({ saves: 0, blocked: true });
    await flush();
    const before = commits();
    disk["locations.yml"] = "locations: [a]\n";
    view.again({ saves: 1, blocked: true });
    await flush(QUIET_MS * 2);
    expect(commits()).toBe(before);
    expect(screen.getByText(/Waiting for you: changes from outside need your review/)).toBeTruthy();
    view.again({ saves: 1, blocked: false });
    await flush(QUIET_MS + 100);
    expect(commits()).toBe(before + 1);
  });
});

describe("the words", () => {
  it("says how long ago in plain units", () => {
    expect(ago(0, 30_000)).toBe("just now");
    expect(ago(0, 120_000)).toBe("2 min ago");
    expect(ago(0, 3 * 3_600_000)).toBe("3 h ago");
    expect(statusText({ kind: "saving" }, 0)).toBe("Saving to GitHub…");
    expect(statusText({ kind: "failed" }, 0)).toMatch(/try again with your next save/);
  });
});

describe("the panel's loose ends", () => {
  it("drops an old manual-save note once auto-save has pushed something newer", async () => {
    disk["locations.yml"] = "locations: [a]\n";
    const view = draw({ saves: 0 });
    await flush();
    fireEvent.click(screen.getByRole("button", { name: "Save to GitHub" }));
    await flush();
    expect(screen.getByText(/Saved to your backup on GitHub/)).toBeTruthy();
    disk["locations.yml"] = "locations: [a, b]\n";
    view.again({ saves: 1 });
    await flush(QUIET_MS + 100);
    expect(screen.queryByText(/Saved to your backup on GitHub/)).toBeNull();
  });

  it("offers the automatic-save setting only with a game open, not in the picker", async () => {
    const props = { onFrame: vi.fn(), onOpened: vi.fn(), go: vi.fn(), open: vi.fn() };
    render(<GitHubPanel pack={null} config={CONFIG} author={author} fetcher={fake.fetch} {...props} />);
    await flush();
    expect(screen.getByRole("button", { name: "Open from GitHub" })).toBeTruthy();
    expect(screen.queryByLabelText(/Save to GitHub automatically/)).toBeNull();
    cleanup();
    draw({ saves: 0 });
    await flush();
    expect(screen.getByLabelText(/Save to GitHub automatically/)).toBeTruthy();
  });
});
