import { createContext } from "react";

/**
 * The `collection/id` of the object whose form is open, so a scene made from
 * a place or a person can be named after it. `null` outside an object.
 */
export const MadeFrom = createContext<string | null>(null);

/**
 * The id a new object would get from its name — the same rule as
 * `mace.wizard.flow.slug`, plus the prefix a scene made from a place or a
 * person takes. The server has the last word and rejects an id already in
 * use; this only previews it.
 */
export function suggestId(
  collection: string,
  name: string,
  context: string | null,
): string {
  const slug = (text: string): string =>
    Array.from(text)
      .map((one) => (/[\p{L}\p{N}]/u.test(one) ? one.toLowerCase() : "-"))
      .join("")
      .split("-")
      .filter((part) => part !== "")
      .join("-") || "untitled";
  const plain = slug(name);
  const around = context?.split("/").pop() ?? "";
  if (collection !== "scenes" || around === "" || plain === around) return plain;
  if (plain.startsWith(`${around}-`)) return plain;
  return slug(`${around}-${plain}`);
}
