/**
 * The stylesheet still parses the way it reads.
 *
 * Native CSS nesting means one unclosed rule does not break the file. It
 * quietly nests everything after it, which is how the Browse page once
 * shipped unstyled after a merge. Comments and strings are stripped first so
 * a brace inside either is not counted.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// Read from disk: vitest hands a CSS import (even `?raw`) back as an empty
// string, which would make this test check nothing. Tests run from `web/`
// (`npm --prefix web test`), or from the repo root.
const path = [join(process.cwd(), "src", "styles.css"), join(process.cwd(), "web", "src", "styles.css")].find(
  (one) => existsSync(one),
);
if (path === undefined) throw new Error("cannot find src/styles.css");
const source = readFileSync(path, "utf8");

const css = source
  .replace(/\/\*[\s\S]*?\*\//g, "")
  .replace(/"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'/g, '""');

describe("styles.css", () => {
  it("closes every rule it opens", () => {
    expect(css.length).toBeGreaterThan(1000);
    let depth = 0;
    for (const char of css) {
      if (char === "{") depth += 1;
      if (char === "}") depth -= 1;
      expect(depth).toBeGreaterThanOrEqual(0);
    }
    expect(depth).toBe(0);
  });

  it("never lets the fight's middle shrink to nothing", () => {
    // With large text the dock can fill a small screen; a middle squeezed to
    // zero hides the tell and the result's Continue.
    const rule = /(?:^|\})\s*\.fight-middle\s*\{([^}]*)\}/.exec(css);
    expect(rule).not.toBeNull();
    const floor = /min-block-size:\s*([\d.]+)rem/.exec(rule![1]!);
    expect(floor).not.toBeNull();
    expect(Number(floor![1])).toBeGreaterThanOrEqual(6);
  });
});
