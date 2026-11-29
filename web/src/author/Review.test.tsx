/**
 * Working with Claude, rendered: review, import, the brief, and what changed
 * under the wizard.
 *
 * The screens these tests feed it are recordings of the real routes
 * (`tests/test_web_author_wire.py`), so what is checked is that the client
 * draws what the wizard sends, and sends back the calls the wizard expects.
 */

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CopyBrief } from "./CopyBrief";
import { Review } from "./Review";
import { Studio } from "./Studio";
import { isReview, type Collision, type Frame, type ReviewScreen } from "./protocol";
import { desk as recordedDesk, fakeStudio, reviewed } from "../test/authorWire";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const listed = reviewed.listed.screen as unknown as ReviewScreen;

/** A fake wizard whose task list has changes waiting, or has news from disk. */
function stubWith(patch: Partial<Frame["desk"]>) {
  const studio = fakeStudio();
  const fetcher: typeof fetch = async (input, init) => {
    const path = String(input);
    if (path.endsWith("/api/author") && (init?.method ?? "GET") === "GET") {
      return new Response(
        JSON.stringify({
          ...recordedDesk,
          desk: { ...recordedDesk.desk, ...patch },
        }),
        { status: 200 },
      );
    }
    return studio.fetcher(input, init);
  };
  vi.stubGlobal("fetch", fetcher);
  return studio;
}

function lastBody(studio: ReturnType<typeof fakeStudio>, suffix: string) {
  return studio.calls.filter((call) => call.path.endsWith(suffix)).at(-1)?.body;
}

// ── The Review screen ───────────────────────────────────────────────────────

function drawn(overrides: Partial<Parameters<typeof Review>[0]> = {}) {
  const calls = {
    accept: vi.fn(),
    acceptAll: vi.fn(),
    reject: vi.fn(),
    edit: vi.fn(),
    chart: vi.fn(),
  };
  render(
    <Review
      screen={listed}
      busy={false}
      onAccept={calls.accept}
      onAcceptAll={calls.acceptAll}
      onReject={calls.reject}
      onEdit={calls.edit}
      onChart={calls.chart}
      {...overrides}
    />,
  );
  return calls;
}

describe("the review screen", () => {
  it("groups by beat, with the untied last, and a mark and a why per row", () => {
    drawn();
    expect(
      screen.getByRole("heading", { name: /3 changes since you last looked/ }),
    ).toBeTruthy();
    const headings = screen.getAllByRole("heading", { level: 3 });
    expect(headings.map((one) => one.textContent)).toEqual([
      "Beat: Find the locket",
      "Not tied to a beat",
    ]);
    const chapel = screen.getByRole("button", {
      name: "The Drowned Chapel, new place",
    });
    expect(chapel.textContent).toContain("+");
    expect(chapel.textContent).toContain("“Where the locket is found.”");
    const fenmoor = screen.getByRole("button", { name: "Fenmoor, changed place" });
    expect(fenmoor.textContent).toContain("~");
  });

  it("says so when nobody gave a reason", () => {
    const first = listed.groups[0];
    if (first === undefined) throw new Error("the recording has no groups");
    const bare: ReviewScreen = {
      ...listed,
      groups: [
        {
          ...first,
          changes: first.changes.map((one) => ({ ...one, why: "" })),
        },
      ],
    };
    drawn({ screen: bare });
    expect(
      screen.getByText("no reason given — edited outside the wizard"),
    ).toBeTruthy();
  });

  it("says there is nothing to review when there is not", () => {
    drawn({ screen: { count: 0, changed: [], groups: [] } });
    expect(screen.getByText(/Nothing to review/)).toBeTruthy();
  });

  it("expands a row to its before and after, in English where there is some", async () => {
    const user = userEvent.setup();
    drawn();
    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));
    expect(screen.getByText("Before")).toBeTruthy();
    expect(screen.getByText("After")).toBeTruthy();
    // The description reads as text, not as a YAML list.
    expect(screen.getAllByText(/Six houses, a well/).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Reeds, and a chapel under the water.").length).toBeGreaterThan(0);
    // And the field-level diff names what moved.
    expect(screen.getByText("description")).toBeTruthy();
  });

  it("keeps the YAML behind a disclosure when there is English to read", async () => {
    const user = userEvent.setup();
    const { container } = render(
      <Review
        screen={listed}
        busy={false}
        onAccept={vi.fn()}
        onAcceptAll={vi.fn()}
        onReject={vi.fn()}
        onEdit={vi.fn()}
        onChart={vi.fn()}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));

    const boxes = [...container.querySelectorAll("details.review-yaml-toggle")];
    expect(boxes.length).toBe(2);
    expect(boxes.every((box) => !(box as HTMLDetailsElement).open)).toBe(true);
    expect(screen.getAllByText("Show YAML").length).toBe(2);

    await user.click(screen.getAllByText("Show YAML")[1]!);
    expect((boxes[1] as HTMLDetailsElement).open).toBe(true);
    expect(boxes[1]?.querySelector("pre")?.textContent).toMatch(/name: Fenmoor/);
  });

  it("never draws a Python or flow-style repr in a field diff", () => {
    const shown = listed.groups.flatMap((group) =>
      group.changes.flatMap((change) => change.diff.flatMap((one) => [one.was, one.now])),
    );
    expect(shown.length).toBeGreaterThan(0);
    for (const text of shown) expect(text).not.toMatch(/[[\]{}']/);
  });

  it("draws a list as lines", async () => {
    const changed = listed.groups[0]!.changes[0]!;
    drawn({
      screen: {
        ...listed,
        groups: [
          {
            ...listed.groups[0]!,
            changes: [
              {
                ...changed,
                kind: "changed",
                diff: [{ field: "entities", was: "(not set)", now: "old-hallam\nmereth" }],
              },
            ],
          },
        ],
      },
    });
    await userEvent
      .setup()
      .click(screen.getByRole("button", { name: new RegExp(changed.name) }));
    // The line break is in the text; `.review-now` keeps it (`pre-line`).
    const now = document.querySelector(".review-diff .review-now");
    expect(now?.textContent).toBe("old-hallam\nmereth");
  });

  it("shows only the new side of an added object", async () => {
    const user = userEvent.setup();
    drawn();
    await user.click(
      screen.getByRole("button", { name: "The Drowned Chapel, new place" }),
    );
    expect(screen.getByText("New")).toBeTruthy();
    expect(screen.queryByText("Before")).toBeNull();
    expect(screen.getAllByText(/Water to the knees\./).length).toBeGreaterThan(0);
  });

  it("accepts one", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(
      screen.getByRole("button", { name: "The Drowned Chapel, new place" }),
    );
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(calls.accept).toHaveBeenCalledWith(["locations/drowned-chapel"]);
  });

  it("accepts all, from the top", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(screen.getByRole("button", { name: "Accept all" }));
    expect(calls.acceptAll).toHaveBeenCalled();
  });

  it("asks for an optional note before rejecting, inline", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));
    await user.click(screen.getByRole("button", { name: "Reject" }));
    expect(calls.reject).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText(/Why\? \(optional/), "too soggy");
    await user.click(screen.getByRole("button", { name: "Reject Fenmoor" }));
    expect(calls.reject).toHaveBeenCalledWith(["locations/fenmoor"], "too soggy");
  });

  it("rejects with no note at all if none is given", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await user.click(screen.getByRole("button", { name: "Reject Fenmoor" }));
    expect(calls.reject).toHaveBeenCalledWith(["locations/fenmoor"], "");
  });

  it("offers Edit only where an editor exists, and hands the change over", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    expect(calls.edit).toHaveBeenCalledWith(
      expect.objectContaining({ ref: "locations/fenmoor" }),
    );
  });

  it("hands every changed reference to the chart", async () => {
    const user = userEvent.setup();
    const calls = drawn();
    await user.click(screen.getByRole("button", { name: "See it on the chart" }));
    expect(calls.chart).toHaveBeenCalledWith(listed.changed);
  });
});

// ── Through the studio ──────────────────────────────────────────────────────

describe("in the studio", () => {
  it("offers a review row at the top of the task list only when there is something", async () => {
    stubWith({ toReview: 0 });
    render(<Studio />);
    await screen.findByText("A Peasant's Quest");
    expect(screen.queryByText(/since you last looked/)).toBeNull();
  });

  it("opens the review from the banner, and accepts and rejects through the wizard", async () => {
    const user = userEvent.setup();
    const studio = stubWith({ toReview: 3 });
    render(<Studio />);
    await user.click(
      await screen.findByRole("button", {
        name: /Review — 3 changes since you last looked/,
      }),
    );
    await screen.findByText("Beat: Find the locket");

    await user.click(
      screen.getByRole("button", { name: "The Drowned Chapel, new place" }),
    );
    await user.click(screen.getByRole("button", { name: "Accept" }));
    await waitFor(() =>
      expect(lastBody(studio, "/review/accept")).toEqual({
        refs: ["locations/drowned-chapel"],
      }),
    );

    await user.click(screen.getByRole("button", { name: "Fenmoor, changed place" }));
    await user.click(screen.getByRole("button", { name: "Reject" }));
    await user.type(screen.getByLabelText(/Why\? \(optional/), "too soggy");
    await user.click(screen.getByRole("button", { name: "Reject Fenmoor" }));
    await waitFor(() =>
      expect(lastBody(studio, "/review/reject")).toEqual({
        refs: ["locations/fenmoor"],
        note: "too soggy",
      }),
    );

    await user.click(screen.getByRole("button", { name: "Accept all" }));
    await screen.findByText(/Nothing to review/);
    expect(studio.calls.some((c) => c.path.endsWith("/review/accept-all"))).toBe(true);
  });

  it("opens the object's own editor from Edit, and comes back to the review", async () => {
    const user = userEvent.setup();
    const studio = stubWith({ toReview: 3 });
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: /^Review — / }));
    await user.click(await screen.findByRole("button", { name: "Fenmoor, changed place" }));
    await user.click(screen.getByRole("button", { name: "Edit" }));
    await screen.findByLabelText(/What is this place called/);
    expect(
      studio.calls.some((c) => c.path.endsWith("/objects/locations/fenmoor")),
    ).toBe(true);
    await user.click(screen.getByRole("button", { name: /back/ }));
    await screen.findByText("Beat: Find the locket");
  });

  it("opens the chart from the review with the changed steps marked", async () => {
    const user = userEvent.setup();
    const studio = stubWith({ toReview: 3 });
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: /^Review — / }));
    await user.click(await screen.findByRole("button", { name: "See it on the chart" }));
    await screen.findByText("What it takes to win");
    expect(studio.calls.some((c) => c.path.endsWith("/chart"))).toBe(true);
    // Back goes to the review, not the task list.
    await user.click(screen.getByRole("button", { name: /back/ }));
    await screen.findByText("Beat: Find the locket");
  });
});

// ── What changed outside ────────────────────────────────────────────────────

const collision: Collision = {
  ref: "locations/castle",
  mine: { name: "My Castle" },
  theirs: { name: "Their Castle" },
  mineText: "name: My Castle",
  theirsText: "name: Their Castle",
  fields: [{ field: "name", mine: "My Castle", theirs: "Their Castle" }],
};

describe("changed outside the wizard", () => {
  it("says so once, with how many changes wait, and can be dismissed", async () => {
    const user = userEvent.setup();
    stubWith({
      toReview: 3,
      reloaded: { files: ["locations.yml", "story.yml"], collisions: [] },
    });
    render(<Studio />);
    expect(
      await screen.findByText(/2 files changed outside the wizard — 3 changes to review/),
    ).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByText(/changed outside the wizard/)).toBeNull();
  });

  it("leads from the notice to the review", async () => {
    const user = userEvent.setup();
    stubWith({ toReview: 3, reloaded: { files: ["locations.yml"], collisions: [] } });
    render(<Studio />);
    await screen.findByText(/1 file changed outside the wizard/);
    const notice = screen.getByRole("status");
    await user.click(within(notice).getByRole("button", { name: "Review" }));
    await screen.findByText("Beat: Find the locket");
  });

  it("asks keep mine or theirs, inline, for each collision", async () => {
    const user = userEvent.setup();
    const studio = stubWith({
      toReview: 0,
      reloaded: { files: [], collisions: [collision] },
    });
    render(<Studio />);
    const prompt = await screen.findByRole("alert");
    expect(prompt.textContent).toContain("locations/castle");
    expect(prompt.textContent).toContain("name: My Castle");
    expect(prompt.textContent).toContain("name: Their Castle");
    await user.click(within(prompt).getByRole("button", { name: "Keep theirs" }));
    await waitFor(() =>
      expect(lastBody(studio, "/resolve")).toEqual({
        ref: "locations/castle",
        keep: "theirs",
      }),
    );
  });

  it("sends keep mine", async () => {
    const user = userEvent.setup();
    const studio = stubWith({
      reloaded: { files: [], collisions: [collision] },
    });
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: "Keep mine" }));
    await waitFor(() =>
      expect(lastBody(studio, "/resolve")).toEqual({
        ref: "locations/castle",
        keep: "mine",
      }),
    );
  });
});

// ── Import ──────────────────────────────────────────────────────────────────

const BUNDLE = "changes:\n  title: The chapel\n  objects: {}\n";

describe("import changes", () => {
  it("pastes a bundle, imports it, and leads on to the review", async () => {
    const user = userEvent.setup();
    const studio = stubWith({});
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: "Import changes" }));
    const box = screen.getByLabelText(/Paste Claude’s answer here/);
    const button = screen.getByRole("button", { name: "Import" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    await user.click(box);
    await user.paste(BUNDLE);
    await user.click(button);
    expect(await screen.findByText(/Imported: The drowned chapel/)).toBeTruthy();
    expect(screen.getByText(/2 new, 1 replaced|3 new, 0 replaced|1 new, 2 replaced/)).toBeTruthy();
    expect(lastBody(studio, "/import-changes")).toEqual({ text: BUNDLE });
    await user.click(screen.getByRole("button", { name: /change.* to review/ }));
    await screen.findByText("Beat: Find the locket");
  });

  it("shows what is wrong with a bundle that will not parse, and keeps the text", async () => {
    const user = userEvent.setup();
    stubWith({});
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: "Import changes" }));
    const box = screen.getByLabelText(/Paste Claude’s answer here/);
    await user.click(box);
    await user.paste("nonsense: true");
    await user.click(screen.getByRole("button", { name: "Import" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("that is not a bundle of changes");
    expect(alert.textContent).toContain("Nothing was written");
    expect((box as HTMLTextAreaElement).value).toBe("nonsense: true");
  });

  it("is reachable from the Story screen too", async () => {
    const user = userEvent.setup();
    stubWith({});
    render(<Studio />);
    await user.click(await screen.findByRole("button", { name: /^Story/ }));
    await user.click(await screen.findByRole("button", { name: "Import changes" }));
    await screen.findByLabelText(/Paste Claude’s answer here/);
  });
});

// ── The brief ───────────────────────────────────────────────────────────────

describe("copy brief for Claude", () => {
  function stubBrief() {
    const studio = fakeStudio();
    vi.stubGlobal("fetch", studio.fetcher);
    return studio;
  }

  it("fetches the brief and puts it on the clipboard", async () => {
    const user = userEvent.setup();
    stubBrief();
    const writeText = vi.fn(async () => undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<CopyBrief />);
    await user.click(screen.getByRole("button", { name: "Copy brief for Claude" }));
    await screen.findByText(/Copied/);
    expect(writeText).toHaveBeenCalledWith("# MACE brief for `x`");
    expect(screen.getByText(/Draft the first act/)).toBeTruthy();
    expect(screen.getByText(/Import changes/)).toBeTruthy();
  });

  it("falls back to a selected text box when the clipboard is refused", async () => {
    const user = userEvent.setup();
    stubBrief();
    const writeText = vi.fn(async () => {
      throw new Error("not allowed");
    });
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    render(<CopyBrief />);
    await user.click(screen.getByRole("button", { name: "Copy brief for Claude" }));
    const box = (await screen.findByLabelText(
      /not allowed to use the clipboard/,
    )) as HTMLTextAreaElement;
    expect(box.value).toBe("# MACE brief for `x`");
    expect(box.readOnly).toBe(true);
    expect(screen.queryByText(/Copied/)).toBeNull();
  });

  it("falls back too when there is no clipboard at all", async () => {
    const user = userEvent.setup();
    stubBrief();
    vi.stubGlobal("navigator", { ...navigator, clipboard: undefined });
    render(<CopyBrief />);
    await user.click(screen.getByRole("button", { name: "Copy brief for Claude" }));
    await screen.findByLabelText(/not allowed to use the clipboard/);
  });

  it("is on the task list", async () => {
    stubWith({});
    render(<Studio />);
    expect(
      await screen.findByRole("button", { name: "Copy brief for Claude" }),
    ).toBeTruthy();
  });
});

describe("the recording", () => {
  it("is a review screen", () => {
    expect(isReview(reviewed.listed.screen)).toBe(true);
  });
});
