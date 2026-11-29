/**
 * The few GitHub REST calls Save, Pull, Open and Publish are made of.
 *
 * Contents and Git Data only, which is all the app is allowed. Every request is
 * `cache: 'no-store'`, for the reason Schema's design gives: a stale listing
 * makes a file uploaded seconds ago look deleted.
 */

import type { Hosts } from "./config";

/** GitHub said no. `status` is its HTTP status. */
export class GitHubError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "GitHubError";
  }
}

/** The token is no good any more: signed out, revoked, or expired. */
export class TokenError extends GitHubError {
  constructor() {
    super("GitHub no longer accepts this sign-in. Please sign in again.", 401);
    this.name = "TokenError";
  }
}

export interface TreeEntry {
  path: string;
  type: string;
  sha: string;
  mode: string;
}

/** A change to a tree: a blob to put at a path, or `null` to remove it. */
export interface TreeChange {
  path: string;
  sha: string | null;
}

export interface Repo {
  owner: string;
  name: string;
  branch: string;
  private: boolean;
  url: string;
}

type Json = Record<string, unknown>;

export class GitHub {
  constructor(
    private readonly token: string,
    private readonly hosts: Hosts,
    private readonly fetcher: typeof fetch = (...args) => fetch(...args),
  ) {}

  private async call(method: string, path: string, body?: unknown): Promise<Json> {
    let res: Response;
    try {
      res = await this.fetcher(`${this.hosts.api}${path}`, {
        method,
        cache: "no-store",
        headers: {
          Accept: "application/vnd.github+json",
          Authorization: `Bearer ${this.token}`,
          "X-GitHub-Api-Version": "2022-11-28",
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        },
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
      });
    } catch {
      throw new GitHubError("Couldn't reach GitHub. Check your connection and try again.", 0);
    }
    if (res.status === 401) throw new TokenError();
    const parsed = (await res.json().catch(() => ({}))) as Json;
    if (!res.ok) {
      const message = typeof parsed.message === "string" ? parsed.message : res.statusText;
      throw new GitHubError(message, res.status);
    }
    return parsed;
  }

  /** The signed-in person's login. */
  async login(): Promise<string> {
    return String((await this.call("GET", "/user")).login);
  }

  /** A repository the app can see, or null when it cannot (absent, or not installed on it). */
  async repo(owner: string, name: string): Promise<Repo | null> {
    try {
      const found = await this.call("GET", `/repos/${owner}/${name}`);
      return {
        owner,
        name,
        branch: String(found.default_branch ?? "main"),
        private: found.private === true,
        url: String(found.html_url ?? `${this.hosts.web}/${owner}/${name}`),
      };
    } catch (error) {
      if (error instanceof GitHubError && error.status === 404) return null;
      throw error;
    }
  }

  /** The commit a branch points at, or null when the repo has no commits yet. */
  async head(repo: Repo): Promise<string | null> {
    try {
      const ref = await this.call("GET", `/repos/${repo.owner}/${repo.name}/git/ref/heads/${repo.branch}`);
      return String((ref.object as Json).sha);
    } catch (error) {
      if (error instanceof GitHubError && (error.status === 404 || error.status === 409)) return null;
      throw error;
    }
  }

  /** An empty repository cannot take blobs, so give it a first commit. */
  async initialize(repo: Repo, readme: string): Promise<void> {
    await this.call("PUT", `/repos/${repo.owner}/${repo.name}/contents/README.md`, {
      message: "Start the repository",
      content: btoa(readme),
    });
  }

  /** Every file under a commit, with its git blob sha. */
  async files(repo: Repo, commit: string): Promise<{ tree: string; entries: TreeEntry[] }> {
    const base = `/repos/${repo.owner}/${repo.name}/git`;
    const made = await this.call("GET", `${base}/commits/${commit}`);
    const tree = String((made.tree as Json).sha);
    const listed = await this.call("GET", `${base}/trees/${tree}?recursive=1`);
    if (listed.truncated === true) {
      throw new GitHubError("That repository has too many files for MACE to list.", 413);
    }
    const entries = (listed.tree as TreeEntry[]).filter((one) => one.type === "blob");
    return { tree, entries };
  }

  /** A file's bytes, as base64 with no line breaks. */
  async blob(repo: Repo, sha: string): Promise<string> {
    const found = await this.call("GET", `/repos/${repo.owner}/${repo.name}/git/blobs/${sha}`);
    return String(found.content ?? "").replace(/\s+/g, "");
  }

  async createBlob(repo: Repo, base64: string): Promise<string> {
    const made = await this.call("POST", `/repos/${repo.owner}/${repo.name}/git/blobs`, {
      content: base64,
      encoding: "base64",
    });
    return String(made.sha);
  }

  async createTree(repo: Repo, base: string, changes: TreeChange[]): Promise<string> {
    const made = await this.call("POST", `/repos/${repo.owner}/${repo.name}/git/trees`, {
      base_tree: base,
      tree: changes.map((one) => ({ path: one.path, mode: "100644", type: "blob", sha: one.sha })),
    });
    return String(made.sha);
  }

  async createCommit(repo: Repo, message: string, tree: string, parent: string): Promise<string> {
    const made = await this.call("POST", `/repos/${repo.owner}/${repo.name}/git/commits`, {
      message,
      tree,
      parents: [parent],
    });
    return String(made.sha);
  }

  /**
   * Move the branch to a commit, only if that is a fast-forward. Throws
   * `Moved` if somebody else got there first, never overwrites them.
   */
  async moveBranch(repo: Repo, commit: string): Promise<void> {
    try {
      await this.call("PATCH", `/repos/${repo.owner}/${repo.name}/git/refs/heads/${repo.branch}`, {
        sha: commit,
        force: false,
      });
    } catch (error) {
      if (error instanceof GitHubError && (error.status === 422 || error.status === 409)) {
        throw new Moved();
      }
      throw error;
    }
  }
}

/** The branch moved while we were building a commit on top of the old one. */
export class Moved extends Error {
  constructor() {
    super("The branch moved while saving.");
    this.name = "Moved";
  }
}
