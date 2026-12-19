/**
 * The tip to install MACE on a phone's home screen.
 */

import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { InstallTip } from "./InstallTip";

const ANDROID =
  "Mozilla/5.0 (Linux; Android 14; SM-S911B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36";
const IPHONE =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";

/** Pretend to be a device: which media queries match, and its user agent. */
function device(matching: string[], ua = ANDROID): void {
  vi.stubGlobal(
    "matchMedia",
    (query: string) => ({ matches: matching.includes(query), media: query }) as MediaQueryList,
  );
  vi.spyOn(navigator, "userAgent", "get").mockReturnValue(ua);
}

beforeEach(() => window.localStorage.clear());

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("InstallTip", () => {
  it("is not shown on a desktop", () => {
    device(["(pointer: fine)"]);
    const { container } = render(<InstallTip />);
    expect(container.innerHTML).toBe("");
  });

  it("is not shown when already running from the home screen", () => {
    device(["(pointer: coarse)", "(display-mode: standalone)"]);
    const { container } = render(<InstallTip />);
    expect(container.innerHTML).toBe("");
  });

  it("tells an Android phone where Chrome keeps it", () => {
    device(["(pointer: coarse)"]);
    render(<InstallTip />);
    expect(screen.getByText(/Playing on a phone\?/)).toBeTruthy();
    expect(screen.getByText(/Install app/)).toBeTruthy();
  });

  it("tells an iPhone where Safari keeps it", () => {
    device(["(pointer: coarse)"], IPHONE);
    render(<InstallTip />);
    expect(screen.getByText(/Add to Home Screen/)).toBeTruthy();
    expect(screen.queryByText(/Install app/)).toBeNull();
  });

  it("offers an Install button when the browser hands over its prompt", async () => {
    device(["(pointer: coarse)"]);
    render(<InstallTip />);
    const prompt = vi.fn(() => Promise.resolve());
    const event = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), {
      prompt,
      userChoice: Promise.resolve({ outcome: "accepted" as const }),
    });
    act(() => {
      window.dispatchEvent(event);
    });
    expect(event.defaultPrevented).toBe(true);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "Install" }));
    });
    expect(prompt).toHaveBeenCalled();
    expect(screen.queryByText(/Playing on a phone\?/)).toBeNull();
  });

  it("stays away once the player says Not now", () => {
    device(["(pointer: coarse)"]);
    render(<InstallTip />);
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    expect(screen.queryByText(/Playing on a phone\?/)).toBeNull();
    cleanup();
    const { container } = render(<InstallTip />);
    expect(container.innerHTML).toBe("");
  });
});
