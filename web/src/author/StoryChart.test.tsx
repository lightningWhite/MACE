/**
 * The dependency chart, rendered.
 *
 * The recorded chart came out of the real wizard, so the first tests check
 * that the client draws what the wizard sends. The made-up ones only exercise
 * what the recording does not contain (a missing key, a deadlock, a beat), and
 * they carry the same fields the wire does.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { ChartView, StoryChart, layout, planBeats } from "./StoryChart";
import { Studio } from "./Studio";
import type { Chart } from "./protocol";
import { chart as recorded, fakeStudio } from "../test/authorWire";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const made: Chart = {
  pack: "tiny",
  hasGoal: true,
  nodes: [
    { id: "goal", label: "win the game", kind: "goal", status: "ok", notes: [], where: null },
    {
      id: "item:tiny:locket",
      label: "Locket",
      kind: "item",
      status: "missing",
      notes: [],
      where: { collection: "entities", id: "locket" },
    },
    {
      id: "flag:tiny:abbess/met",
      label: "the `met` flag",
      kind: "flag",
      status: "ok",
      notes: ["depends on `world.day > 7` is true"],
      where: null,
    },
  ],
  edges: [
    { from: "item:tiny:locket", to: "goal", alt: "False" },
    { from: "flag:tiny:abbess/met", to: "goal", alt: "True" },
  ],
  problems: [],
  unreadable: [],
  dropped: [],
};

describe("the story chart", () => {
  it("puts the goal at the far right, as far from the start as it gets", () => {
    const placed = layout(recorded);
    const goal = placed.find((one) => one.node.kind === "goal");
    expect(goal).toBeTruthy();
    expect(Math.max(...placed.map((one) => one.col))).toBe(goal?.col);
    expect(goal?.col).toBeGreaterThan(0);
  });

  it("survives a loop without hanging", () => {
    const loop: Chart = {
      ...made,
      edges: [
        ...made.edges,
        { from: "goal", to: "item:tiny:locket", alt: "False" },
      ],
    };
    expect(layout(loop)).toHaveLength(3);
  });

  it("draws the goal and says how it stands", () => {
    render(<ChartView chart={recorded} onOpen={() => undefined} />);
    expect(screen.getByText("win the game")).toBeTruthy();
    expect(screen.getByRole("img", { name: /Nothing is missing/ })).toBeTruthy();
  });

  it("draws a missing key red, and says so in words", () => {
    const { container } = render(<ChartView chart={made} onOpen={() => undefined} />);
    const locket = container.querySelector('[data-node="item:tiny:locket"]');
    expect(locket?.classList.contains("chart-broken")).toBe(true);
    expect(screen.getByText("✗ nothing gives this")).toBeTruthy();
    expect(screen.getByRole("img", { name: /1 missing, 0 deadlocked/ })).toBeTruthy();
  });

  it("dashes an alternative, and says what it could not see through", () => {
    const { container } = render(<ChartView chart={made} onOpen={() => undefined} />);
    expect(container.querySelectorAll(".chart-edge-alt")).toHaveLength(1);
    expect(screen.getByText("depends on `world.day > 7` is true")).toBeTruthy();
  });

  it("opens the object a node stands for, and only that", async () => {
    const user = userEvent.setup();
    const open = vi.fn();
    render(<ChartView chart={made} onOpen={open} />);
    await user.click(screen.getByRole("button", { name: "Open Locket" }));
    expect(open).toHaveBeenCalledWith("entities", "locket");
    expect(screen.queryByRole("button", { name: /met/ })).toBeNull();
  });

  it("draws a planned beat nothing realises dashed, and says it is not built", () => {
    const { container } = render(
      <ChartView
        chart={made}
        onOpen={() => undefined}
        beats={[
          { id: "a", label: "Find the locket", after: [], built: ["item:tiny:locket"] },
          { id: "b", label: "Earn Tam's trust", after: ["a"], built: [] },
        ]}
      />,
    );
    expect(container.querySelectorAll(".chart-unbuilt")).toHaveLength(1);
    expect(screen.getByText("planned, not built yet")).toBeTruthy();
    expect(screen.getByText(/dashed box: planned, not built yet/)).toBeTruthy();
  });

  it("draws the wizard's plan layer: an unbuilt beat dashed, a linked one solid", () => {
    // `recorded.plan` is what the real wizard sent for a story with two
    // beats, one linked to a scene the chart does not draw.
    const beats = planBeats(recorded);
    expect(beats.map((one) => one.id)).toEqual(["cross-the-river", "talk-to-gorm"]);
    const { container } = render(
      <ChartView chart={recorded} beats={beats} onOpen={() => undefined} />,
    );
    const unbuilt = container.querySelectorAll(".chart-unbuilt");
    expect(unbuilt).toHaveLength(1);
    expect(unbuilt[0]?.getAttribute("data-beat")).toBe("cross-the-river");
    expect(
      container.querySelector('[data-beat="talk-to-gorm"]')?.classList.contains("chart-unbuilt"),
    ).toBe(false);
    expect(screen.getByText("planned, not built yet")).toBeTruthy();
  });

  it("puts a beat in the column of the nodes that build it", () => {
    const { container } = render(
      <ChartView
        chart={made}
        onOpen={() => undefined}
        beats={[
          { id: "a", label: "Find the locket", after: [], built: ["item:tiny:locket"] },
        ]}
      />,
    );
    const beat = container.querySelector('[data-beat="a"] rect');
    const node = container.querySelector('[data-node="item:tiny:locket"] rect');
    expect(beat?.getAttribute("x")).toBe(node?.getAttribute("x"));
  });

  it("draws chart text at a readable size", () => {
    const sheet = readFileSync(resolve(__dirname, "../styles.css"), "utf8");
    const rule = /\.chart text \{\s*font-size: (\d+(?:\.\d+)?)px/.exec(sheet);
    expect(Number(rule?.[1])).toBeGreaterThanOrEqual(13);
  });

  it("says there is no way to win when the game has no win conditions", async () => {
    const studio = fakeStudio();
    const fetcher: typeof fetch = async (input, init) =>
      String(input).endsWith("/chart")
        ? new Response(
            JSON.stringify({ ...made, hasGoal: false, nodes: [], edges: [] }),
            { status: 200 },
          )
        : studio.fetcher(input, init);
    vi.stubGlobal("fetch", fetcher);
    render(<StoryChart onOpen={() => undefined} />);
    expect(await screen.findByText(/no way to win yet/)).toBeTruthy();
  });

  it("is reached from the task list and opens a step in the editor", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio();
    vi.stubGlobal("fetch", studio.fetcher);
    render(<Studio />);
    await user.click(
      await screen.findByRole("button", { name: "What it takes to win" }),
    );
    const open = (await screen.findAllByRole("button", { name: /^Open / }))[0];
    expect(open).toBeTruthy();
    if (open !== undefined) await user.click(open);
    await screen.findByRole("button", { name: /back/ });
    expect(studio.calls.some((call) => call.path.endsWith("/chart"))).toBe(true);
    expect(
      studio.calls.some((call) => call.path.includes("/objects/")),
    ).toBe(true);
  });

  it("outlines the steps whose object is waiting for review", () => {
    const { container } = render(
      <ChartView chart={made} changed={["entities/locket"]} onOpen={() => undefined} />,
    );
    const outlined = container.querySelectorAll(".chart-changed");
    expect(outlined).toHaveLength(1);
    expect(outlined[0]?.getAttribute("data-node")).toBe("item:tiny:locket");
    expect(screen.getByText(/waiting for review/)).toBeTruthy();
  });

  it("lists a changed object the chart does not draw, and opens it", async () => {
    const opened: string[] = [];
    const { container } = render(
      <ChartView
        chart={made}
        changed={["entities/locket", "locations/cellar"]}
        onOpen={(collection, id) => opened.push(`${collection}/${id}`)}
      />,
    );
    expect(container.querySelectorAll(".chart-changed")).toHaveLength(1);
    const note = screen.getByLabelText("Also changed");
    expect(note.textContent).toContain("locations/cellar");
    expect(note.textContent).not.toContain("entities/locket");
    await userEvent.click(within(note).getByRole("button", { name: "locations/cellar" }));
    expect(opened).toEqual(["locations/cellar"]);
  });

  it("outlines nothing, and says nothing, when nothing is waiting", () => {
    const { container } = render(<ChartView chart={made} onOpen={() => undefined} />);
    expect(container.querySelectorAll(".chart-changed")).toHaveLength(0);
    expect(screen.queryByText(/waiting for review/)).toBeNull();
  });
});
