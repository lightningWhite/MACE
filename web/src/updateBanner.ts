/**
 * "A new version is ready" — the one thing the offline shell asks the player
 * about rather than doing on its own.
 *
 * `sw.js` never calls `skipWaiting()` itself: a new version installs and
 * waits, still serving the old cache to every open tab, until this tells it
 * to take over. Plain DOM rather than a React component because it has
 * nothing to do with which screen `App` is showing — it can turn up whether
 * the player is at the picker or mid-playthrough, and reloading is the same
 * action either way. It never touches `localStorage`, where the save lives,
 * so clicking it costs a reload and nothing else. "Not now" only takes the
 * banner away for this visit: the new version still waits, and takes over
 * by itself once every MACE tab or the installed app has been closed.
 */

let shown = false;

function banner(onUpdate: () => void): HTMLElement {
  const bar = document.createElement("div");
  bar.className = "update-banner";
  bar.setAttribute("role", "status");

  const text = document.createElement("span");
  text.className = "update-text";
  text.textContent =
    "A new version is ready. Reloading keeps your place: your game is saved. Or carry on, and it updates next time MACE is closed and opened again.";
  bar.append(text);

  const button = document.createElement("button");
  button.type = "button";
  button.textContent = "Reload";
  button.addEventListener("click", onUpdate);
  bar.append(button);

  const later = document.createElement("button");
  later.type = "button";
  later.className = "update-later";
  later.textContent = "Not now";
  later.addEventListener("click", () => bar.remove());
  bar.append(later);

  document.body.append(bar);
  return bar;
}

/** Reload once the new worker actually takes over, not the instant it is asked to — a reload before that would just reload under the old one. */
function reloadOnceControlled(): void {
  let reloaded = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (reloaded) return;
    reloaded = true;
    window.location.reload();
  });
}

function announce(worker: ServiceWorker): void {
  if (shown) return;
  shown = true;
  reloadOnceControlled();
  banner(() => worker.postMessage("SKIP_WAITING"));
}

/** Start watching a registration for a version beyond the one already running. */
export function watchForUpdates(registration: ServiceWorkerRegistration): void {
  // An update that finished installing while this tab was closed, or before
  // this page's own registration call resolved.
  if (registration.waiting && navigator.serviceWorker.controller) {
    announce(registration.waiting);
  }

  registration.addEventListener("updatefound", () => {
    const installing = registration.installing;
    if (installing === null) return;
    installing.addEventListener("statechange", () => {
      // `installed` with no controller yet is the very first install on a
      // fresh visit — nothing to reload away from, so nothing to announce.
      if (installing.state === "installed" && navigator.serviceWorker.controller) {
        announce(installing);
      }
    });
  });
}
