/**
 * Links between the game and the wizard.
 */

import { describe, expect, it } from "vitest";

import { arrival, frontEndHref } from "./frontEnds";

describe("frontEndHref", () => {
  it("carries a query so following it loads the page", () => {
    expect(frontEndHref("author")).toBe("./?author");
    expect(frontEndHref("play")).toBe("./?play");
  });
});

describe("arrival", () => {
  it("reads where the link was going", () => {
    expect(arrival("?author")).toEqual({ to: "author", hash: "#author" });
    expect(arrival("?play")).toEqual({ to: "play", hash: "" });
  });

  it("leaves every other address alone", () => {
    expect(arrival("")).toBeNull();
    expect(arrival("?game=github:ada/mace-games/x")).toBeNull();
    expect(arrival("?author&game=github:ada/mace-games/x")).toBeNull();
  });
});
