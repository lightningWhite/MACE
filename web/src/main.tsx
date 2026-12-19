import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { Crashed } from "./Crashed";
import { LinkProblem, Linking } from "./Linked";
import { asked } from "./remote";
import { Studio } from "./author/Studio";
import { arrival } from "./frontEnds";
import { returningFromGitHub } from "./author/github/auth";
import { githubConfig } from "./author/github/config";
import { watchForUpdates } from "./updateBanner";
import { applyKeptTextSize } from "./textSize";
import "./styles.css";

applyKeptTextSize();

const root = document.getElementById("root");
if (root === null) throw new Error("no #root to mount on");

// One build, two front-ends, and a fragment rather than a router: `#author`
// is the wizard and everything else is the game. A fragment because the other
// two ways cost something — a path needs the server to serve index.html for a
// URL it has no file for, which a static host on GitHub Pages will not do,
// and a router is a dependency for one decision. The wizard is
// answered by `mace author --web` when that is running and by the engine in
// this tab otherwise (`author/api.ts` picks), so it is reachable on the static
// build too, over projects held in memory.
// GitHub's redirect back from signing in or installing drops the fragment, so
// a return that this browser started (and only when GitHub is configured at
// all) is the wizard's.
if (githubConfig() !== null && returningFromGitHub()) {
  window.history.replaceState(null, "", `${window.location.search}#author`);
}
// A link from one front-end to the other (`frontEnds.ts`) arrives as
// `?author` or `?play`, a query only so the browser would load the page. Put
// the address back the way the rest of this file reads it.
const switched = arrival(window.location.search);
if (switched !== null) {
  window.history.replaceState(null, "", `${window.location.pathname}${switched.hash}`);
}
const fragment = window.location.hash.replace(/^#\/?/, "");

// `#play/<id>` is a playthrough somebody else opened — in practice the
// wizard, handing over a playtest. It is still the game client and still an
// ordinary session; the only thing the fragment changes is that the client
// attaches to one instead of offering to start one.
const handed = /^play\/(.+)$/.exec(fragment)?.[1];

// `?game=github:…` is a game somebody linked to. A query rather than the
// fragment because it is the page's address that is being shared, and it is
// read once, here, before anything is mounted.
const linked = fragment === "author" ? null : asked(window.location.search);

createRoot(root).render(
  <StrictMode>
    <Crashed>
      {fragment === "author" ? (
        <Studio />
      ) : linked !== null ? (
        "error" in linked ? (
          <LinkProblem error={linked.error} />
        ) : (
          <Linking link={linked.link} />
        )
      ) : handed === undefined ? (
        <App />
      ) : (
        <App playtest={decodeURIComponent(handed)} />
      )}
    </Crashed>
  </StrictMode>,
);

// The offline shell. Registered after the app is mounted and never awaited:
// a service worker that failed to register is a page without offline support,
// not a page that should refuse to load. Dev builds skip it, because a
// worker caching Vite's module graph makes every reload a lie.
if ("serviceWorker" in navigator && import.meta.env.PROD) {
  window.addEventListener("load", () => {
    void navigator.serviceWorker
      .register(`${import.meta.env.BASE_URL}sw.js`)
      .then((registration) => watchForUpdates(registration))
      .catch(() => undefined);
  });
}
