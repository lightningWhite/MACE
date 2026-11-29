/**
 * Getting between the game and the wizard.
 *
 * One build holds both front-ends, chosen once at load by the fragment
 * (`#author` is the wizard; see `main.tsx`). Moving between them is a real
 * page load rather than a swap in place, for two reasons. The wizard and the
 * game share one engine worker, and each expects to be the one that started
 * it. And a page load is what lets the wizard's own unsaved-changes warning
 * (`author/unsaved.ts`) ask before anything is lost.
 *
 * A fragment change alone never reloads a page, so the links carry a query
 * (`?author`, `?play`) to make the browser load the page. `main.tsx` reads it
 * and tidies the address back to `#author` or the plain page, so the query
 * never lingers in a bookmark or a pinned app.
 */

/** Which front-end a link goes to. */
export type FrontEnd = "author" | "play";

/** Where a link to the wizard or to the game points, relative to this page. */
export function frontEndHref(to: FrontEnd): string {
  return `./?${to}`;
}

/**
 * Read a `?author` or `?play` arrival, and the address to show instead.
 *
 * @param search - `location.search`.
 * @returns the front-end asked for and the tidied fragment, or null for any
 *   other address (including a `?game=` link, which is left alone).
 */
export function arrival(search: string): { to: FrontEnd; hash: string } | null {
  const params = new URLSearchParams(search);
  if (params.has("game")) return null;
  if (params.has("author")) return { to: "author", hash: "#author" };
  if (params.has("play")) return { to: "play", hash: "" };
  return null;
}
