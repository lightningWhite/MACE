/**
 * The submission link, kept in step with the form it fills in.
 *
 * The field ids are read out of the issue template itself, so renaming one
 * there without updating `submit.ts` fails here rather than in front of an
 * author with an empty form.
 */

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { DEFAULT_GALLERY_REPO, githubConfig } from "./config";
import { SUBMISSION_FIELDS, SUBMISSION_TEMPLATE, isCommitSha, submissionUrl } from "./submit";

const TEMPLATE = readFileSync(
  resolve(__dirname, "../../../../.github/ISSUE_TEMPLATE", SUBMISSION_TEMPLATE),
  "utf8",
);
const SHA = "0123456789abcdef0123456789abcdef01234567";

describe("the link", () => {
  it("names only fields the form has", () => {
    const ids = [...TEMPLATE.matchAll(/^\s+id:\s*(\S+)\s*$/gm)].map((m) => m[1]);
    for (const id of Object.values(SUBMISSION_FIELDS)) expect(ids).toContain(id);
  });

  it("opens the form in the MACE repository, filled in", () => {
    const url = new URL(
      submissionUrl("https://github.com", "lightningWhite/MACE", {
        title: "Tiny",
        repo: "ada/mace-games",
        path: "tiny",
        commit: SHA,
      }),
    );
    expect(url.origin + url.pathname).toBe("https://github.com/lightningWhite/MACE/issues/new");
    expect(url.searchParams.get("template")).toBe("gallery-submission.yml");
    expect(url.searchParams.get("title")).toBe("Gallery submission: Tiny");
    expect(url.searchParams.get("game_title")).toBe("Tiny");
    expect(url.searchParams.get("repo")).toBe("ada/mace-games");
    expect(url.searchParams.get("path")).toBe("tiny");
    expect(url.searchParams.get("commit")).toBe(SHA);
  });

  it("encodes what an author might call a game, and does not let it add parameters", () => {
    const raw = submissionUrl("https://github.com", "o/r", {
      title: "Ada & Bob's \"Quest\" #1 — 100%?",
      repo: "ada/mace-games",
      path: "a b",
      commit: SHA,
    });
    expect(raw).not.toContain(" ");
    expect(raw).not.toContain("+");
    const url = new URL(raw);
    expect(url.searchParams.get("game_title")).toBe("Ada & Bob's \"Quest\" #1 — 100%?");
    expect(url.searchParams.get("path")).toBe("a b");
    expect([...url.searchParams.keys()].sort()).toEqual(
      ["commit", "game_title", "path", "repo", "template", "title"],
    );
  });

  it("uses the stand-in's address when GitHub is a local stand-in", () => {
    expect(submissionUrl("http://localhost:9", "o/r", { title: "T", repo: "a/b", path: "t", commit: SHA })).toMatch(
      /^http:\/\/localhost:9\/o\/r\/issues\/new\?/,
    );
  });

  it("knows a full commit hash from a branch name or an abbreviation", () => {
    expect(isCommitSha(SHA)).toBe(true);
    expect(isCommitSha("main")).toBe(false);
    expect(isCommitSha(SHA.slice(0, 7))).toBe(false);
  });
});

describe("which MACE repository", () => {
  const base = { VITE_GITHUB_APP_CLIENT_ID: "x", VITE_GITHUB_APP_SLUG: "y", VITE_AUTH_WORKER_URL: "https://w" };

  it("is lightningWhite/MACE unless a build says otherwise", () => {
    expect(githubConfig(base)?.galleryRepo).toBe(DEFAULT_GALLERY_REPO);
    expect(DEFAULT_GALLERY_REPO).toBe("lightningWhite/MACE");
  });

  it("can be a fork's, and ignores a value that is not owner/name", () => {
    expect(githubConfig({ ...base, VITE_GALLERY_REPO: "someone/MACE-fork" })?.galleryRepo).toBe("someone/MACE-fork");
    expect(githubConfig({ ...base, VITE_GALLERY_REPO: "https://evil.example/x" })?.galleryRepo).toBe(DEFAULT_GALLERY_REPO);
  });
});
