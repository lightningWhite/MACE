/**
 * Zips crossing the browser's edge: down to the author's disk and back up.
 *
 * The wizard speaks base64 because a tab has no path to hand over and the wire
 * is JSON. These two helpers are the only places a file touches the page.
 */

/** Save base64 bytes to the author's disk as `name`. */
export function download(name: string, base64: string): void {
  const raw = atob(base64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  // Revoked later, not now: some browsers start the save after the click returns.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

/** The chosen file's bytes, as base64 for the wire. */
export async function upload(file: File): Promise<string> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  const step = 0x8000;
  for (let i = 0; i < bytes.length; i += step) {
    binary += String.fromCharCode(...bytes.subarray(i, i + step));
  }
  return btoa(binary);
}
