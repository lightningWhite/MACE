import { whereAuthoring } from "./api";

/**
 * Where the work is, said plainly, when it is in the tab.
 *
 * Browser storage is a cache, not a home (ADR-0013): a browser can clear it.
 * Under `mace author --web` the files are on the author's own disk and there
 * is nothing to warn about, so this renders nothing there.
 */
export function Kept() {
  if (whereAuthoring() !== "local") return null;
  return (
    <p className="dim" role="note">
      Your work is kept in this browser. Back it up to keep it safe.
    </p>
  );
}
