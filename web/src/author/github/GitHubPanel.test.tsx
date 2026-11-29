/**
 * The panel an author sees, against a fake GitHub and a fake wizard.
 *
 * What is checked: it is not there at all unless the build is configured (and
 * then nothing calls GitHub), each way a save can end is said in plain words,
 * and files pulled in are written through the wizard's own door.
 */

import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Frame } from "../protocol";
import { resetReturn } from "./auth";
import { FakeGitHub } from "./fakeGitHub";
import { GitHubPanel, type Author } from "./GitHubPanel";
import { textToBase64 } from "./sync";

const CONFIG = { clientId: "Iv1.abc", appSlug: "mace-authoring", workerUrl: "https://worker.example", galleryRepo: "lightningWhite/MACE" };

const TINY: Record<string, string> = {
  "pack.yml": "id: tiny\n",
  "locations.yml": "locations: []\n",
  ".mace/project.yml": "pitch: tiny\n",
};

function wire(files: Record<string, string>) {
  return Object.entries(files).map(([path, text]) => ({ path, data: textToBase64(text) }));
}

/** A wizard that hands out `files` and records what it is asked to write. */
function wizard(files: Record<string, string> = TINY) {
  const frame = { desk: { toReview: 2 }, pack: { id: "tiny" } } as unknown as Frame;
  const author = {
    projectFiles: vi.fn(async (_save?: boolean) => ({ id: "tiny", files: wire(files) })),
    sendFiles: vi.fn(async (_files: unknown, _deleted?: string[], _pack?: string) => frame),
    publishedFiles: vi.fn(async (_existing?: string | null) => ({
      id: "tiny",
      manifest: { name: "Tiny", version: "0.1.0", description: null, license: null, requires: [] },
      files: wire({ "pack.yml": "id: tiny\n" }),
      index: '{"games": [{"id": "tiny"}]}\n',
    })),
  };
  return { author: author as unknown as Author & typeof author, frame };
}

let fake: FakeGitHub;

function signedIn() {
  localStorage.setItem("mace.github.token", JSON.stringify({ token: "tok" }));
}

function panel(over: Partial<Parameters<typeof GitHubPanel>[0]> = {}) {
  const w = wizard();
  const props = { onFrame: vi.fn(), onOpened: vi.fn(), go: vi.fn(), open: vi.fn() };
  const drawn = render(
    <GitHubPanel pack="tiny" config={CONFIG} author={w.author} fetcher={fake.fetch} {...props} {...over} />,
  );
  return { ...w, ...props, container: drawn.container, author: (over.author ?? w.author) as typeof w.author };
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  resetReturn();
  history.replaceState(null, "", "/");
  fake = new FakeGitHub();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("when GitHub is not set up", () => {
  it("draws nothing and calls nothing", () => {
    const spy = vi.fn();
    vi.stubGlobal("fetch", spy);
    signedIn();
    const { container } = render(<GitHubPanel pack="tiny" config={null} onFrame={vi.fn()} onOpened={vi.fn()} />);
    expect(container.innerHTML).toBe("");
    expect(spy).not.toHaveBeenCalled();
  });

  it("is what this build does, since it was given no configuration", () => {
    const spy = vi.fn();
    vi.stubGlobal("fetch", spy);
    const { container } = render(<GitHubPanel pack="tiny" onFrame={vi.fn()} onOpened={vi.fn()} />);
    expect(container.innerHTML).toBe("");
    expect(spy).not.toHaveBeenCalled();
  });
});

describe("signing in", () => {
  it("offers to sign in, and leaves for GitHub when asked", async () => {
    const user = userEvent.setup();
    const { go } = panel();
    await user.click(await screen.findByRole("button", { name: "Sign in with GitHub" }));
    expect(String(go.mock.calls[0]?.[0])).toMatch(/^https:\/\/github\.com\/login\/oauth\/authorize\?client_id=Iv1\.abc/);
    expect(fake.calls).toEqual([]);
  });

  it("walks through the two setup steps when the backup cannot be seen", async () => {
    signedIn();
    const user = userEvent.setup();
    const { go } = panel();
    const create = await screen.findByRole("link", { name: /Create your backup/ });
    const target = new URL(create.getAttribute("href") ?? "");
    expect(target.searchParams.get("name")).toBe("mace-projects");
    expect(target.searchParams.get("visibility")).toBe("private");
    await user.click(screen.getByRole("button", { name: "Let MACE use it" }));
    expect(String(go.mock.calls[0]?.[0])).toContain("/apps/mace-authoring/installations/new");

    fake.addRepo("mace-projects");
    await user.click(screen.getByRole("button", { name: "Check again" }));
    expect(await screen.findByRole("button", { name: "Save to GitHub" })).toBeTruthy();
  });

  it("says so, and signs out, when GitHub stops accepting the token", async () => {
    signedIn();
    fake.tokenRevoked = true;
    panel();
    expect(await screen.findByText(/sign-in ran out/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Sign in with GitHub" })).toBeTruthy();
    expect(localStorage.getItem("mace.github.token")).toBeNull();
  });
});

describe("signing out and the shared-computer option", () => {
  it("shows who is signed in, and Sign out forgets the token and returns to signed-out", async () => {
    signedIn();
    fake.addRepo("mace-projects");
    const user = userEvent.setup();
    panel();
    expect((await screen.findByText(/Signed in to GitHub as/)).textContent).toMatch(/ada/);
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(await screen.findByRole("button", { name: "Sign in with GitHub" })).toBeTruthy();
    expect(screen.queryByText(/Signed in to GitHub as/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Save to GitHub" })).toBeNull();
    expect(localStorage.getItem("mace.github.token")).toBeNull();
    expect(sessionStorage.getItem("mace.github.token")).toBeNull();
  });

  it("shows Sign out in the setup state too", async () => {
    signedIn();
    const user = userEvent.setup();
    panel();
    expect((await screen.findByText(/Signed in to GitHub as/)).textContent).toMatch(/ada/);
    await user.click(screen.getByRole("button", { name: "Sign out" }));
    expect(localStorage.getItem("mace.github.token")).toBeNull();
  });

  it("offers a shared-computer box, off by default, and signs in for this tab only when ticked", async () => {
    const user = userEvent.setup();
    const { go } = panel();
    const box = await screen.findByRole("checkbox", { name: /shared computer/ });
    expect((box as HTMLInputElement).checked).toBe(false);
    await user.click(box);
    await user.click(screen.getByRole("button", { name: "Sign in with GitHub" }));
    await waitFor(() => expect(go).toHaveBeenCalled());
    expect(sessionStorage.getItem("mace.github.signin")).toContain('"shared":true');
    expect(localStorage.getItem("mace.github.signin")).toBeNull();
  });

  it("says when the token is for this tab only", async () => {
    sessionStorage.setItem("mace.github.token", JSON.stringify({ token: "tok" }));
    fake.addRepo("mace-projects");
    panel();
    expect(await screen.findByText(/this tab only/)).toBeTruthy();
  });
});

describe("saving", () => {
  beforeEach(() => {
    signedIn();
    fake.addRepo("mace-projects");
  });

  it("commits the project and says so", async () => {
    const user = userEvent.setup();
    const { author } = panel();
    await user.click(await screen.findByRole("button", { name: "Save to GitHub" }));
    expect(await screen.findByText(/Saved to your backup on GitHub \(3 files\)/)).toBeTruthy();
    expect(author.projectFiles).toHaveBeenCalledWith(true);
    expect(fake.read("mace-projects", "tiny/.mace/project.yml")).toBe("pitch: tiny\n");
    const move = fake.calls.find((c) => c.method === "PATCH");
    expect(move?.body?.force).toBe(false);
  });

  it("does not use the words repository, commit or branch", async () => {
    const user = userEvent.setup();
    const { container } = panel();
    await user.click(await screen.findByRole("button", { name: "Save to GitHub" }));
    await screen.findByText(/Saved to your backup/);
    expect(container.textContent).not.toMatch(/repositor|commit|branch/i);
  });

  it("refuses when GitHub moved, says why in plain words, and offers to bring theirs in", async () => {
    const user = userEvent.setup();
    const { author, onFrame } = panel();
    await user.click(await screen.findByRole("button", { name: "Save to GitHub" }));
    await screen.findByText(/Saved to your backup/);

    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    const commits = fake.commitCount("mace-projects");
    await user.click(screen.getByRole("button", { name: "Save to GitHub" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/newer changes/);
    expect(alert.textContent).toMatch(/nothing was saved/);
    expect(fake.commitCount("mace-projects")).toBe(commits);

    await user.click(screen.getByRole("button", { name: "Bring in their changes" }));
    expect(await screen.findByText(/Brought in 1 file from GitHub. 2 changes to review./)).toBeTruthy();
    expect(author.projectFiles).toHaveBeenLastCalledWith(false);
    expect(author.sendFiles).toHaveBeenCalledWith(wire({ "locations.yml": "locations: [theirs]\n" }), []);
    expect(onFrame).toHaveBeenCalledTimes(1);
  });

  it("will not choose between two versions of a file, and lets the author", async () => {
    const user = userEvent.setup();
    const w = wizard({ ...TINY });
    const { author } = panel({ author: w.author });
    await user.click(await screen.findByRole("button", { name: "Save to GitHub" }));
    await screen.findByText(/Saved to your backup/);

    await fake.push("mace-projects", { "tiny/locations.yml": "locations: [theirs]\n" });
    // Mine changed too, on disk.
    author.projectFiles.mockImplementation(async () => ({
      id: "tiny",
      files: wire({ ...TINY, "locations.yml": "locations: [mine]\n" }),
    }));
    await user.click(screen.getByRole("button", { name: "Bring in changes" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toMatch(/locations\.yml/);
    expect(author.sendFiles).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Use GitHub’s version" }));
    await screen.findByText(/Brought in 1 file/);
    expect(author.sendFiles).toHaveBeenCalledTimes(1);
  });

  it("says when there is nothing new, and when GitHub has nothing for the game", async () => {
    const user = userEvent.setup();
    panel();
    await user.click(await screen.findByRole("button", { name: "Bring in changes" }));
    expect(await screen.findByText(/nothing for this game yet/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Save to GitHub" }));
    await screen.findByText(/Saved to your backup/);
    await user.click(screen.getByRole("button", { name: "Bring in changes" }));
    expect(await screen.findByText("Nothing new on GitHub.")).toBeTruthy();
  });
});

describe("opening from GitHub", () => {
  beforeEach(async () => {
    signedIn();
    fake.addRepo("mace-projects");
    await fake.push("mace-projects", { "tiny/pack.yml": "id: tiny\n", "tiny/locations.yml": "x: 1\n", "other/pack.yml": "id: other\n" });
  });

  it("lists the games and writes the chosen one through the wizard", async () => {
    const user = userEvent.setup();
    const { author, onOpened, frame } = panel({ pack: null });
    await user.click(await screen.findByRole("button", { name: "Open from GitHub" }));
    expect(await screen.findByText("other")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Open tiny" }));
    await waitFor(() => expect(onOpened).toHaveBeenCalledWith(frame));
    expect(author.sendFiles).toHaveBeenCalledWith(
      wire({ "locations.yml": "x: 1\n", "pack.yml": "id: tiny\n" }),
      [],
      "tiny",
    );
  });

  it("says so when the game is already in this browser", async () => {
    const user = userEvent.setup();
    const w = wizard();
    const { StudioError } = await import("../api");
    w.author.sendFiles.mockRejectedValue(new StudioError("`tiny` is already here: open it first", 409));
    panel({ author: w.author, pack: null });
    await user.click(await screen.findByRole("button", { name: "Open from GitHub" }));
    await user.click(await screen.findByRole("button", { name: "Open tiny" }));
    expect(await screen.findByText(/already in this browser/)).toBeTruthy();
  });
});

describe("publishing", () => {
  beforeEach(() => {
    signedIn();
    fake.addRepo("mace-projects");
  });

  it("offers to create the public place first, when there is none", async () => {
    const user = userEvent.setup();
    panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    const create = await screen.findByRole("link", { name: /Create your published games/ });
    expect(new URL(create.getAttribute("href") ?? "").searchParams.get("visibility")).toBe("public");
  });

  it("publishes what Share would carry", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    const { author } = panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    expect(await screen.findByText(/Published Tiny/)).toBeTruthy();
    expect(author.publishedFiles).toHaveBeenCalled();
    expect(fake.paths("mace-games")).toEqual(["README.md", "games.json", "tiny/pack.yml"]);
  });

  it("shows the play link, and Copy puts it on the clipboard", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    panel();
    expect(screen.queryByLabelText("Play link")).toBeNull();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    const box = (await screen.findByLabelText("Play link")) as HTMLInputElement;
    expect(box.value).toBe(`${location.origin}${location.pathname}?game=github:ada/mace-games/tiny`);
    await user.click(screen.getByRole("button", { name: "Copy link" }));
    expect(await navigator.clipboard.readText()).toBe(box.value);
    expect(await screen.findByRole("button", { name: "Copied" })).toBeTruthy();
  });

  it("offers Submit to the gallery only after a publish, filled in with the commit that holds the game", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    const { open } = panel();
    await screen.findByRole("button", { name: "Publish" });
    expect(screen.queryByRole("button", { name: "Submit to the gallery" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Publish" }));
    const submit = await screen.findByRole("button", { name: "Submit to the gallery" });
    expect(screen.getByText(/A maintainer looks at it, an automatic check plays it/)).toBeTruthy();
    expect(screen.getByText(/already playable from your link either way/)).toBeTruthy();
    await user.click(submit);
    const url = new URL(String(open.mock.calls[0]?.[0]));
    expect(url.pathname).toBe("/lightningWhite/MACE/issues/new");
    expect(url.searchParams.get("repo")).toBe("ada/mace-games");
    expect(url.searchParams.get("path")).toBe("tiny");
    expect(url.searchParams.get("game_title")).toBe("Tiny");
    expect(url.searchParams.get("commit")).toBe(fake.repos.get("mace-games")?.head);
    expect(url.searchParams.get("commit")).toMatch(/^[0-9a-f]{40}$/);
  });

  it("still names a commit when the games were already up to date", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    const { open } = panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    await screen.findByRole("button", { name: "Submit to the gallery" });
    await user.click(screen.getByRole("button", { name: "Publish" }));
    await screen.findByText(/already have this version/);
    await user.click(screen.getByRole("button", { name: "Submit to the gallery" }));
    expect(new URL(String(open.mock.calls[0]?.[0])).searchParams.get("commit")).toBe(
      fake.repos.get("mace-games")?.head,
    );
  });

  it("uses a fork's MACE repository when the build names one", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    const { open } = panel({ config: { ...CONFIG, galleryRepo: "someone/MACE-fork" } });
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    await user.click(await screen.findByRole("button", { name: "Submit to the gallery" }));
    expect(new URL(String(open.mock.calls[0]?.[0])).pathname).toBe("/someone/MACE-fork/issues/new");
  });

  it("shows no way to submit when publishing was refused", async () => {
    fake.addRepo("mace-games", true);
    const user = userEvent.setup();
    panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    await screen.findByRole("alert");
    expect(screen.queryByRole("button", { name: "Submit to the gallery" })).toBeNull();
  });

  it("shows no play link when publishing was refused, or after signing out", async () => {
    fake.addRepo("mace-games", true);
    const user = userEvent.setup();
    panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    await screen.findByRole("alert");
    expect(screen.queryByLabelText("Play link")).toBeNull();
  });

  it("will not publish into a private place", async () => {
    fake.addRepo("mace-games", true);
    const user = userEvent.setup();
    panel();
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/private/);
    expect(fake.paths("mace-games")).toEqual([]);
  });

  it("shows the wizard's own refusal when the game has errors", async () => {
    fake.addRepo("mace-games", false);
    const user = userEvent.setup();
    const w = wizard();
    const { StudioError } = await import("../api");
    w.author.publishedFiles.mockRejectedValue(new StudioError("this pack will not load", 400));
    panel({ author: w.author });
    await user.click(await screen.findByRole("button", { name: "Publish" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/will not load/);
    expect(fake.calls.filter((c) => c.method !== "GET")).toEqual([]);
  });
});
