/**
 * How big the text is, as a choice the player makes on this device.
 *
 * The root font size is a percentage of whatever the browser's own base size
 * is, so the phone's text-size setting still counts; this scales on top of
 * it. Kept in localStorage, like the saves, and for the same reason it is
 * never allowed to throw: private browsing may refuse the write.
 */

export interface TextSize {
  id: string;
  label: string;
  /** The root's font size, as a percentage of the browser's base. */
  percent: number;
}

export const TEXT_SIZES: readonly TextSize[] = [
  { id: "smaller", label: "Smaller", percent: 87.5 },
  { id: "normal", label: "Normal", percent: 100 },
  { id: "larger", label: "Larger", percent: 112.5 },
  { id: "largest", label: "Largest", percent: 125 },
];

const KEY = "mace.textSize";
const NORMAL = "normal";

/** The size this device last chose, `normal` when none or unreadable. */
export function keptTextSize(): string {
  try {
    const stored = window.localStorage.getItem(KEY);
    if (stored !== null && TEXT_SIZES.some((size) => size.id === stored)) return stored;
  } catch {
    // Storage refused: the default is fine.
  }
  return NORMAL;
}

/** Scale the page to `id` now, and remember it on this device. */
export function applyTextSize(id: string, remember = true): void {
  const size = TEXT_SIZES.find((one) => one.id === id) ?? TEXT_SIZES[1]!;
  document.documentElement.style.fontSize = `${size.percent}%`;
  if (!remember) return;
  try {
    window.localStorage.setItem(KEY, size.id);
  } catch {
    // Not kept this time; the page is still scaled.
  }
}

/** Apply what was kept, before the first paint. */
export function applyKeptTextSize(): void {
  applyTextSize(keptTextSize(), false);
}
