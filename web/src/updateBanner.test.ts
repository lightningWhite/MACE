/**
 * The update banner, and when it does — and does not — turn up.
 *
 * A fresh install must stay silent: there is no old version to be stuck on.
 * Only a version arriving *behind* one already running is worth telling
 * anyone about.
 */

import { afterEach, beforeEach, expect, it, vi } from "vitest";

class FakeWorker extends EventTarget {
  state = "installing";
  postMessage = vi.fn();
}

class FakeContainer extends EventTarget {
  controller: unknown = null;
}

class FakeRegistration extends EventTarget {
  waiting: FakeWorker | null = null;
  installing: FakeWorker | null = null;
}

let container: FakeContainer;

beforeEach(() => {
  vi.resetModules();
  document.body.innerHTML = "";
  container = new FakeContainer();
  vi.stubGlobal("navigator", { serviceWorker: container });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

it("stays quiet on a first install with nothing controlling the page yet", async () => {
  const { watchForUpdates } = await import("./updateBanner");
  const registration = new FakeRegistration();
  registration.installing = new FakeWorker();
  watchForUpdates(registration as unknown as ServiceWorkerRegistration);

  registration.dispatchEvent(new Event("updatefound"));
  registration.installing.state = "installed";
  registration.installing.dispatchEvent(new Event("statechange"));

  expect(document.querySelector(".update-banner")).toBeNull();
});

it("announces a version that finished installing while the page already had one", async () => {
  const { watchForUpdates } = await import("./updateBanner");
  container.controller = {};
  const registration = new FakeRegistration();
  registration.installing = new FakeWorker();
  watchForUpdates(registration as unknown as ServiceWorkerRegistration);

  registration.dispatchEvent(new Event("updatefound"));
  registration.installing.state = "installed";
  registration.installing.dispatchEvent(new Event("statechange"));

  expect(document.querySelector(".update-banner")).not.toBeNull();
});

it("announces a version that was already waiting when this tab registered", async () => {
  const { watchForUpdates } = await import("./updateBanner");
  container.controller = {};
  const registration = new FakeRegistration();
  registration.waiting = new FakeWorker();
  watchForUpdates(registration as unknown as ServiceWorkerRegistration);

  expect(document.querySelector(".update-banner")).not.toBeNull();
});

it("tells the waiting worker to take over, and reloads once it does", async () => {
  const { watchForUpdates } = await import("./updateBanner");
  const reload = vi.fn();
  vi.stubGlobal("location", { reload });
  container.controller = {};
  const registration = new FakeRegistration();
  registration.waiting = new FakeWorker();
  watchForUpdates(registration as unknown as ServiceWorkerRegistration);

  document.querySelector<HTMLButtonElement>(".update-banner button")?.click();
  expect(registration.waiting.postMessage).toHaveBeenCalledWith("SKIP_WAITING");
  expect(reload).not.toHaveBeenCalled();

  container.dispatchEvent(new Event("controllerchange"));
  expect(reload).toHaveBeenCalledTimes(1);
});

it("can be put off: Not now takes the banner away and leaves the worker waiting", async () => {
  const { watchForUpdates } = await import("./updateBanner");
  container.controller = {};
  const registration = new FakeRegistration();
  registration.waiting = new FakeWorker();
  watchForUpdates(registration as unknown as ServiceWorkerRegistration);

  expect(document.querySelector(".update-banner")?.textContent).toContain("your game is saved");
  document.querySelector<HTMLButtonElement>(".update-later")?.click();
  expect(document.querySelector(".update-banner")).toBeNull();
  expect(registration.waiting.postMessage).not.toHaveBeenCalled();
});
