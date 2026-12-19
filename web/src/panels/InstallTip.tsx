/**
 * A tip on the opening page: put MACE on the home screen.
 *
 * Played in a phone's browser, the page shares the screen with the address
 * bar and, on some Android phones, a blank band that Chrome keeps above its
 * own navigation buttons. Installed, it opens full screen with neither (the
 * owner, 2026-12-19). So a phone that isn't already running it installed is
 * told how, once, until the player says "Not now".
 *
 * Android Chrome hands the page a `beforeinstallprompt` event, and then the
 * tip is a single Install button. Safari on an iPhone has no such event, and
 * the tip says where Safari keeps "Add to Home Screen" instead.
 */

import { useEffect, useState } from "react";

const DISMISSED = "mace.installTip.dismissed";

/** The part of Chrome's `BeforeInstallPromptEvent` this uses. */
interface InstallPrompt extends Event {
  prompt(): Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
}

/** Running from the home screen already: nothing to suggest. */
function installed(): boolean {
  const standalone =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(display-mode: standalone)").matches;
  const iosStandalone = (navigator as Navigator & { standalone?: boolean }).standalone === true;
  return standalone || iosStandalone;
}

/** A phone or tablet: a touch screen is the main pointer. */
function handheld(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
}

/** An iPhone or iPad, including an iPad that says it is a Mac. */
function apple(): boolean {
  const ua = navigator.userAgent;
  return /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
}

function dismissed(): boolean {
  try {
    return window.localStorage.getItem(DISMISSED) === "yes";
  } catch {
    return false;
  }
}

function dismiss(): void {
  try {
    window.localStorage.setItem(DISMISSED, "yes");
  } catch {
    // Private browsing: the tip comes back next time, which is harmless.
  }
}

/**
 * The tip, or nothing.
 *
 * Returns
 * -------
 * JSX.Element or null
 *     Nothing on a desktop, when already installed, or once dismissed.
 */
export function InstallTip() {
  const [shown, setShown] = useState(() => handheld() && !installed() && !dismissed());
  const [prompt, setPrompt] = useState<InstallPrompt | null>(null);

  useEffect(() => {
    function offered(event: Event): void {
      // Keep Chrome's own mini-bar from showing; the tip asks instead.
      event.preventDefault();
      setPrompt(event as InstallPrompt);
    }
    function done(): void {
      setShown(false);
    }
    window.addEventListener("beforeinstallprompt", offered);
    window.addEventListener("appinstalled", done);
    return () => {
      window.removeEventListener("beforeinstallprompt", offered);
      window.removeEventListener("appinstalled", done);
    };
  }, []);

  if (!shown) return null;

  function close(): void {
    dismiss();
    setShown(false);
  }

  async function install(): Promise<void> {
    if (prompt === null) return;
    await prompt.prompt();
    const choice = await prompt.userChoice;
    setPrompt(null);
    if (choice.outcome === "accepted") setShown(false);
  }

  return (
    <aside className="install-tip" aria-label="Play full screen">
      <p>
        <strong>Playing on a phone?</strong> Add MACE to your home screen. It opens full
        screen, with no browser bars in the way, so you see more of the story.
      </p>
      {prompt !== null ? null : apple() ? (
        <p className="dim">
          In Safari, tap the Share button (the square with an arrow), then{" "}
          <strong>Add to Home Screen</strong>.
        </p>
      ) : (
        <p className="dim">
          In Chrome, tap the menu (⋮) at the top right, then <strong>Add to Home screen</strong>{" "}
          or <strong>Install app</strong>.
        </p>
      )}
      <p className="install-tip-actions">
        {prompt !== null && (
          <button type="button" className="primary" onClick={() => void install()}>
            Install
          </button>
        )}
        <button type="button" className="link-button" onClick={close}>
          Not now
        </button>
      </p>
    </aside>
  );
}
