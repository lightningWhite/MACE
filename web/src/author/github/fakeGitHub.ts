/**
 * An in-memory stand-in for the part of GitHub's REST API the client uses.
 *
 * Just enough of Contents and Git Data to be honest about the one rule that
 * matters: moving a branch with `force: false` only works for a fast-forward.
 * Used by the tests, and the same shapes back the mock server the screenshots
 * were taken against. Not shipped: nothing in the app imports it.
 */

import { blobSha } from "./sync";

interface Entry {
  path: string;
  type: "blob";
  sha: string;
  mode: string;
}

interface Commit {
  tree: string;
  parents: string[];
  message: string;
}

export interface Call {
  method: string;
  path: string;
  body: Record<string, unknown> | null;
}

class FakeRepo {
  blobs = new Map<string, string>();
  trees = new Map<string, Entry[]>();
  commits = new Map<string, Commit>();
  head: string | null = null;
  constructor(
    readonly owner: string,
    readonly name: string,
    readonly isPrivate: boolean,
  ) {}
}

let counter = 0;
function fakeSha(): string {
  counter += 1;
  return counter.toString(16).padStart(40, "0");
}

export class FakeGitHub {
  readonly calls: Call[] = [];
  readonly repos = new Map<string, FakeRepo>();
  /** When set, the next ref move finds the branch has moved on, as if someone else saved. */
  racing: (() => Promise<void>) | null = null;
  signedInAs = "ada";
  /** Answer 401 to everything. */
  tokenRevoked = false;

  constructor(readonly api = "https://api.github.com") {}

  /** A repo the app can see. */
  addRepo(name: string, isPrivate = true): FakeRepo {
    const repo = new FakeRepo(this.signedInAs, name, isPrivate);
    this.repos.set(name, repo);
    return repo;
  }

  /** Commit files to a repo directly: somebody else (or Claude Code) saving. */
  async push(
    name: string,
    files: Record<string, string | null>,
    message = "Somebody else saved",
  ): Promise<void> {
    const repo = this.repos.get(name);
    if (repo === undefined) throw new Error(`no repo ${name}`);
    const entries = new Map<string, Entry>();
    if (repo.head !== null) {
      for (const one of this.treeOf(repo, repo.head)) entries.set(one.path, one);
    }
    for (const [path, text] of Object.entries(files)) {
      if (text === null) {
        entries.delete(path);
        continue;
      }
      const data = btoa(text);
      const sha = await blobSha(data);
      repo.blobs.set(sha, data);
      entries.set(path, { path, type: "blob", sha, mode: "100644" });
    }
    const tree = fakeSha();
    repo.trees.set(tree, [...entries.values()]);
    const commit = fakeSha();
    repo.commits.set(commit, { tree, parents: repo.head === null ? [] : [repo.head], message });
    repo.head = commit;
  }

  /** The text of a file at a repo's head, or undefined. */
  read(name: string, path: string): string | undefined {
    const repo = this.repos.get(name);
    if (repo?.head == null) return undefined;
    const one = this.treeOf(repo, repo.head).find((entry) => entry.path === path);
    const data = one === undefined ? undefined : repo.blobs.get(one.sha);
    return data === undefined ? undefined : atob(data);
  }

  paths(name: string): string[] {
    const repo = this.repos.get(name);
    return repo?.head == null ? [] : this.treeOf(repo, repo.head).map((one) => one.path).sort();
  }

  commitCount(name: string): number {
    return this.repos.get(name)?.commits.size ?? 0;
  }

  private treeOf(repo: FakeRepo, commit: string): Entry[] {
    const made = repo.commits.get(commit);
    return made === undefined ? [] : (repo.trees.get(made.tree) ?? []);
  }

  /** `fetch`, answering as GitHub would. */
  readonly fetch: typeof fetch = async (input, init) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const path = url.pathname.replace(new URL(this.api).pathname.replace(/\/$/, ""), "");
    const body =
      typeof init?.body === "string" ? (JSON.parse(init.body) as Record<string, unknown>) : null;
    this.calls.push({ method, path: path + url.search, body });
    const reply = (status: number, payload: unknown) =>
      new Response(JSON.stringify(payload), { status });
    if (this.tokenRevoked) return reply(401, { message: "Bad credentials" });

    if (path === "/user") return reply(200, { login: this.signedInAs });
    const match = /^\/repos\/([^/]+)\/([^/]+)(\/.*)?$/.exec(path);
    if (match === null) return reply(404, { message: "Not Found" });
    const repo = this.repos.get(match[2] ?? "");
    if (repo === undefined || repo.owner !== match[1]) return reply(404, { message: "Not Found" });
    const rest = match[3] ?? "";

    if (rest === "") {
      return reply(200, {
        default_branch: "main",
        private: repo.isPrivate,
        html_url: `https://github.com/${repo.owner}/${repo.name}`,
      });
    }
    if (rest === "/contents/README.md" && method === "PUT") {
      await this.push(repo.name, { "README.md": atob(String(body?.content)) }, "Start the repository");
      return reply(201, {});
    }
    if (rest === "/git/ref/heads/main") {
      return repo.head === null
        ? reply(409, { message: "Git Repository is empty." })
        : reply(200, { object: { sha: repo.head } });
    }
    if (repo.head === null && rest.startsWith("/git/")) {
      return reply(409, { message: "Git Repository is empty." });
    }
    const commit = /^\/git\/commits\/(.+)$/.exec(rest);
    if (commit !== null && method === "GET") {
      const found = repo.commits.get(commit[1] ?? "");
      return found === undefined ? reply(404, {}) : reply(200, { tree: { sha: found.tree } });
    }
    const tree = /^\/git\/trees\/([^?]+)$/.exec(rest);
    if (tree !== null && method === "GET") {
      const found = repo.trees.get(tree[1] ?? "");
      return found === undefined ? reply(404, {}) : reply(200, { tree: found, truncated: false });
    }
    const blob = /^\/git\/blobs\/(.+)$/.exec(rest);
    if (blob !== null && method === "GET") {
      const data = repo.blobs.get(blob[1] ?? "");
      return data === undefined ? reply(404, {}) : reply(200, { content: data.replace(/(.{60})/g, "$1\n"), encoding: "base64" });
    }
    if (rest === "/git/blobs" && method === "POST") {
      const data = String(body?.content);
      const sha = await blobSha(data);
      repo.blobs.set(sha, data);
      return reply(201, { sha });
    }
    if (rest === "/git/trees" && method === "POST") {
      const entries = new Map<string, Entry>();
      for (const one of repo.trees.get(String(body?.base_tree)) ?? []) entries.set(one.path, one);
      for (const one of (body?.tree ?? []) as { path: string; sha: string | null }[]) {
        if (one.sha === null) entries.delete(one.path);
        else entries.set(one.path, { path: one.path, type: "blob", sha: one.sha, mode: "100644" });
      }
      const sha = fakeSha();
      repo.trees.set(sha, [...entries.values()]);
      return reply(201, { sha });
    }
    if (rest === "/git/commits" && method === "POST") {
      const sha = fakeSha();
      repo.commits.set(sha, {
        tree: String(body?.tree),
        parents: body?.parents as string[],
        message: String(body?.message),
      });
      return reply(201, { sha });
    }
    if (rest === "/git/refs/heads/main" && method === "PATCH") {
      if (this.racing !== null) {
        const race = this.racing;
        this.racing = null;
        await race();
      }
      const wanted = repo.commits.get(String(body?.sha));
      if (wanted === undefined) return reply(422, { message: "Object does not exist" });
      if (body?.force !== true && !wanted.parents.includes(repo.head ?? "")) {
        return reply(422, { message: "Update is not a fast forward" });
      }
      repo.head = String(body?.sha);
      return reply(200, { object: { sha: repo.head } });
    }
    return reply(404, { message: "Not Found" });
  };
}
