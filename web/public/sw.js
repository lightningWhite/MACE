/**
 * The offline shell.
 *
 * Hand-written rather than generated, because what it has to do is small and
 * a build-time precache manifest would be a dependency and a moving part to
 * keep a page loading. It caches what the page asks for as the page asks for
 * it: the first online visit fills the cache, and a later visit with no
 * network gets the shell back out of it.
 *
 * The API is deliberately never cached. A stale frame is a stale world — it
 * would show a player a menu that the session has already moved past, and
 * they would click it and be told no. Better to fail honestly and let the
 * client say it is offline.
 *
 * Everything else same-origin *is* cached, and in a static build that
 * includes the Pyodide runtime and the engine bundle. So the second visit to
 * a static deployment plays with no network at all: there is no server to be
 * offline from, which is what ADR-0005 was for.
 *
 * `CACHE`'s name changes on every build (see `scripts/stamp-sw.mjs`), so a
 * new deployment is never left serving what an old one cached — the two
 * mistakes that would be worse than each other. A player's save lives in
 * `localStorage`, not in here, so none of this ever touches it either way.
 */

// Stamped by `scripts/stamp-sw.mjs` after every build, from the commit being
// deployed — so a cache name changing is not something anyone has to
// remember to do by hand. `public/sw.js` itself (this file, as checked in)
// keeps the placeholder; only the built `dist/sw.js` ever carries a real one.
const CACHE = "mace-shell-__MACE_BUILD__";

/**
 * Where the app lives.
 *
 * The worker's own scope, not `/`: a project site on GitHub Pages is served
 * from `/<repo>/`, and a service worker that precached `/` there would cache
 * somebody else's page.
 */
const BASE = new URL("./", self.registration.scope);

/**
 * Fetch something to keep, past the browser's own HTTP cache.
 *
 * GitHub Pages serves everything with `max-age=600`. The client's scripts
 * are content-hashed, so a new build always asks for new names, but
 * `mace-bundle.zip`, the runtime and the page itself keep theirs. A plain
 * `fetch` in the first ten minutes after a deploy would get last build's
 * bundle from the HTTP cache, and this worker would then keep that stale
 * copy for the whole life of the new build: a new client with old worlds.
 * `no-cache` revalidates with the server (an ETag check, so an unchanged
 * file costs a 304 and no download).
 */
function fresh(request) {
  // A navigation request cannot be re-issued with options (the browser
  // throws), so the page itself is fetched again by its address.
  const target = request.mode === "navigate" ? request.url : request;
  return fetch(target, { cache: "no-cache" });
}

self.addEventListener("install", (event) => {
  // The document itself, so a cold offline start has something to open.
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) =>
        cache.addAll([BASE.pathname, new URL("manifest.webmanifest", BASE).pathname]),
      )
      .catch(() => undefined),
  );
  // No `skipWaiting()` here on purpose: a mid-fight tab should not have the
  // ground shift under it. This version sits in `waiting` — still serving
  // the old cache to every open tab — until the page asks it to take over
  // (see the `message` listener below), which `main.tsx` only does once the
  // player has clicked to update.
});

self.addEventListener("message", (event) => {
  if (event.data === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((names) =>
        Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith(new URL("api/", BASE).pathname)) return;

  // A navigation offline gets the shell back, so the app opens and can say
  // what is wrong rather than showing the browser's error page.
  if (request.mode === "navigate") {
    event.respondWith(
      fresh(request)
        .then((response) => {
          const copy = response.clone();
          void caches
            .open(CACHE)
            .then((cache) => cache.put(BASE.pathname, copy))
            .catch(() => undefined);
          return response;
        })
        .catch(() =>
          caches.match(BASE.pathname).then((hit) => hit ?? Response.error()),
        ),
    );
    return;
  }

  // Everything else the build serves: from the cache when it is there, and
  // filled in behind the player the first time they are online.
  event.respondWith(
    caches.match(request).then(
      (hit) =>
        hit ??
        fresh(request).then((response) => {
          if (response.ok) {
            const copy = response.clone();
            // Not awaited, and allowed to fail: the runtime is fourteen
            // megabytes and a device that will not store it should still be
            // able to play, just not offline.
            void caches
              .open(CACHE)
              .then((cache) => cache.put(request, copy))
              .catch(() => undefined);
          }
          return response;
        }),
    ),
  );
});
