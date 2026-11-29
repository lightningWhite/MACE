/**
 * What it takes to win: the dependency chart, build layer.
 *
 * Nothing here reads a rule. The wizard walked the compiled game backwards
 * from its win conditions and sent nodes and edges; whether a key is missing
 * or deadlocked is a `status` it computed, the same reading the problem list
 * comes from, so the two cannot disagree. This file only lays that out.
 *
 * Layout follows the scene graph's house style, columns left to right, with
 * one difference of direction: the scene graph measures from a way in, but
 * this chart is traced from the goal, so a node's column is how many steps it
 * is from the goal and the goal sits at the far right. Start of the game on
 * the left, goal on the right, read in that order.
 *
 * The plan layer is a seam, not a feature yet. `beats` is optional; when the
 * story file exists it passes what the author planned, and a beat that none
 * of the built nodes realises is drawn dashed ("not built yet"). With no
 * beats the chart is the build layer alone, which is also what a game with no
 * story file gets.
 */

import { useEffect, useState } from "react";

import * as api from "./api";
import { StudioError } from "./api";
import type { Chart, ChartNode } from "./protocol";

/**
 * One planned beat, as the plan layer will hand it over.
 *
 * Provisional: the story model is being built elsewhere, and this is only
 * the part the chart needs to draw a beat and join it to the build.
 */
export interface PlanBeat {
  id: string;
  label: string;
  /** Ids of beats that come before this one. */
  after: string[];
  /** Ids of chart nodes that realise it. Empty means not built yet. */
  built: string[];
}

const COLUMN = 195;
const ROW = 54;
const GATE_W = 165;
const GATE_H = 38;
const KEY_W = 150;
const KEY_H = 32;
const PAD = 16;
const WRAP = 26;

/** A glyph per kind, always beside the word in the legend. */
const GLYPHS: Record<string, string> = {
  item: "✦",
  flag: "⚑",
  stage: "▤",
  complete: "✔",
  quest: "▤",
  place: "⌂",
  goal: "◆",
  gate: "",
};

const KINDS: Array<[string, string]> = [
  ["item", "item"],
  ["flag", "flag"],
  ["stage", "quest stage"],
  ["complete", "quest done"],
  ["place", "place"],
];

interface Placed {
  node: ChartNode;
  col: number;
  row: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Cut a label into at most two lines, ending with an ellipsis if cut. */
function wrap(label: string): string[] {
  const words = label.split(" ");
  const lines: string[] = [];
  let line = "";
  for (const word of words) {
    if (line !== "" && line.length + 1 + word.length > WRAP) {
      lines.push(line);
      line = word;
    } else {
      line = line === "" ? word : `${line} ${word}`;
    }
  }
  if (line !== "") lines.push(line);
  if (lines.length > 2) {
    const kept = lines.slice(0, 2);
    kept[1] = `${(kept[1] ?? "").slice(0, WRAP - 1)}…`;
    return kept;
  }
  return lines;
}

/**
 * Column by steps from the goal, rows by order of appearance.
 *
 * A breadth-first walk backwards over the edges is safe on a loop, which a
 * deadlock is, where "the longest path" would never end.
 */
export function layout(chart: Chart): Placed[] {
  const needs = new Map<string, string[]>();
  for (const edge of chart.edges) {
    needs.set(edge.to, [...(needs.get(edge.to) ?? []), edge.from]);
  }
  const goal = chart.nodes.find((one) => one.kind === "goal");
  const away = new Map<string, number>();
  if (goal !== undefined) {
    away.set(goal.id, 0);
    let frontier = [goal.id];
    while (frontier.length > 0) {
      const next: string[] = [];
      for (const id of frontier) {
        for (const from of needs.get(id) ?? []) {
          if (away.has(from)) continue;
          away.set(from, (away.get(id) ?? 0) + 1);
          next.push(from);
        }
      }
      frontier = next;
    }
  }
  const farthest = Math.max(0, ...away.values());
  const rows = new Map<number, number>();
  return chart.nodes.map((node) => {
    const col = farthest - (away.get(node.id) ?? farthest);
    const row = rows.get(col) ?? 0;
    rows.set(col, row + 1);
    const key = node.kind !== "gate" && node.kind !== "goal";
    const w = key ? KEY_W : GATE_W;
    const h = key ? KEY_H : GATE_H;
    return {
      node,
      col,
      row,
      w,
      h,
      x: PAD + col * COLUMN,
      y: PAD + row * ROW + (ROW - h) / 2,
    };
  });
}

function broken(status: string): boolean {
  return status === "missing" || status === "deadlock" || status === "blocked";
}

/** The word that says what a drawn status means, for people who cannot see red. */
const SAYS: Record<string, string> = {
  missing: "✗ nothing gives this",
  deadlock: "✗ deadlock",
  blocked: "✗ cannot be reached",
  again: "shown elsewhere",
};

export function ChartView({
  chart,
  beats = [],
  onOpen,
}: {
  chart: Chart;
  beats?: PlanBeat[];
  onOpen: (collection: string, id: string) => void;
}) {
  const placed = layout(chart);
  const at = new Map(placed.map((one) => [one.node.id, one]));

  // The plan band sits above the build, one lane of rows, so a beat and the
  // nodes that realise it read as two layers of one picture.
  const lane = new Map<string, { x: number; y: number }>();
  const beatCol = new Map<string, number>();
  const beatRow = new Map<number, number>();
  const byId = new Map(beats.map((one) => [one.id, one]));
  const colOf = (beat: PlanBeat, seen: Set<string> = new Set()): number => {
    const cached = beatCol.get(beat.id);
    if (cached !== undefined) return cached;
    seen.add(beat.id);
    const realised = beat.built
      .map((id) => at.get(id)?.col)
      .filter((one): one is number => one !== undefined);
    const col =
      realised.length > 0
        ? Math.min(...realised)
        : Math.max(
            -1,
            ...beat.after.flatMap((id) => {
              const before = byId.get(id);
              return before === undefined || seen.has(id) ? [] : [colOf(before, seen)];
            }),
          ) + 1;
    beatCol.set(beat.id, col);
    return col;
  };
  for (const beat of beats) {
    const col = colOf(beat);
    const row = beatRow.get(col) ?? 0;
    beatRow.set(col, row + 1);
    lane.set(beat.id, { x: PAD + col * COLUMN, y: PAD + row * ROW });
  }
  const planRows = Math.max(0, ...beatRow.values());
  const shift = planRows === 0 ? 0 : planRows * ROW + 12;

  const columns = Math.max(0, ...placed.map((one) => one.col), ...beatCol.values());
  const width = PAD * 2 + columns * COLUMN + GATE_W;
  const buildRows = Math.max(1, ...placed.map((one) => one.row + 1));
  const height = PAD * 2 + shift + buildRows * ROW;

  const missing = chart.nodes.filter((one) => one.status === "missing").length;
  const stuck = chart.nodes.filter((one) => one.status === "deadlock").length;
  const summary =
    `${chart.nodes.length} steps from the start to winning. ` +
    (missing + stuck === 0
      ? "Nothing is missing."
      : `${missing} missing, ${stuck} deadlocked.`);

  const link = (a: Placed, b: Placed, dashed: boolean) => {
    const x1 = a.x + a.w;
    const y1 = a.y + a.h / 2 + shift;
    const x2 = b.x;
    const y2 = b.y + b.h / 2 + shift;
    const bend = Math.max(24, Math.abs(x2 - x1) / 2);
    return (
      <path
        key={`${a.node.id}->${b.node.id}`}
        className={"chart-edge" + (dashed ? " chart-edge-alt" : "")}
        d={`M${x1},${y1} C${x1 + bend},${y1} ${x2 - bend},${y2} ${x2},${y2}`}
      />
    );
  };

  return (
    <div className="story-chart">
      <p className="dim">{summary}</p>

      {chart.dropped.length === 0 ? null : (
        <p className="studio-failure">
          Not on the chart, because they will not build: {chart.dropped.join(", ")}.
        </p>
      )}

      <div className="chart-scroll">
        <svg
          className="chart"
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={summary}
        >
          {chart.edges.flatMap((edge) => {
            const from = at.get(edge.from);
            const to = at.get(edge.to);
            return from === undefined || to === undefined
              ? []
              : [link(from, to, edge.alt === "True")];
          })}

          {beats.flatMap((beat) =>
            beat.built.flatMap((id) => {
              const one = lane.get(beat.id);
              const target = at.get(id);
              if (one === undefined || target === undefined) return [];
              return [
                <line
                  key={`${beat.id}~${id}`}
                  className="chart-edge chart-edge-alt"
                  x1={one.x + GATE_W / 2}
                  y1={one.y + GATE_H}
                  x2={target.x + target.w / 2}
                  y2={target.y + shift}
                />,
              ];
            }),
          )}

          {beats.map((beat) => {
            const one = lane.get(beat.id);
            if (one === undefined) return null;
            const unbuilt = beat.built.length === 0;
            return (
              <g
                key={`beat-${beat.id}`}
                className={"chart-beat" + (unbuilt ? " chart-unbuilt" : "")}
              >
                <title>{unbuilt ? `${beat.label} (not built yet)` : beat.label}</title>
                <rect x={one.x} y={one.y} width={GATE_W} height={GATE_H} rx={4} />
                <text x={one.x + 8} y={one.y + 16}>
                  {wrap(beat.label)[0]}
                </text>
                {unbuilt ? (
                  <text x={one.x + 8} y={one.y + 29} className="chart-note">
                    not built yet
                  </text>
                ) : null}
              </g>
            );
          })}

          {placed.map((one) => {
            const { node } = one;
            const opens = node.where;
            const lines = wrap(node.label);
            const classes = [
              "chart-node",
              `chart-${node.kind === "gate" ? "gate" : node.kind === "goal" ? "goal" : "key"}`,
              broken(node.status) ? "chart-broken" : "",
              node.status === "again" ? "chart-again" : "",
              opens === null ? "" : "chart-open",
            ];
            const glyph = GLYPHS[node.kind] ?? "";
            const says = SAYS[node.status];
            const body = (
              <>
                <title>
                  {[node.label, says, ...node.notes].filter(Boolean).join(" — ")}
                </title>
                {node.kind === "goal" ? (
                  <polygon
                    points={`${one.x},${one.y + one.h / 2} ${one.x + 18},${one.y} ${
                      one.x + one.w
                    },${one.y} ${one.x + one.w},${one.y + one.h} ${one.x + 18},${
                      one.y + one.h
                    }`}
                  />
                ) : (
                  <rect
                    x={one.x}
                    y={one.y}
                    width={one.w}
                    height={one.h}
                    rx={node.kind === "gate" ? 4 : one.h / 2}
                  />
                )}
                {lines.map((line, index) => (
                  <text
                    key={line}
                    x={one.x + 12}
                    y={
                      one.y +
                      (lines.length === 1
                        ? one.h / 2 + 3
                        : (one.h === KEY_H ? 13 : 15) + index * 11)
                    }
                  >
                    {index === 0 && glyph !== "" ? `${glyph} ` : ""}
                    {line}
                  </text>
                ))}
                {says === undefined ? null : (
                  <text x={one.x + 4} y={one.y + one.h + 9} className="chart-flag">
                    {says}
                  </text>
                )}
                {node.notes.slice(0, 1).map((note) => (
                  <text
                    key={note}
                    x={one.x + 4}
                    y={one.y + one.h + (says === undefined ? 9 : 18)}
                    className="chart-note"
                  >
                    {note.length > 44 ? `${note.slice(0, 43)}…` : note}
                  </text>
                ))}
              </>
            );
            return opens === null ? (
              <g
                key={node.id}
                className={classes.join(" ")}
                transform={`translate(0 ${shift})`}
                data-node={node.id}
              >
                {body}
              </g>
            ) : (
              <g
                key={node.id}
                className={classes.join(" ")}
                transform={`translate(0 ${shift})`}
                data-node={node.id}
                role="button"
                tabIndex={0}
                aria-label={`Open ${node.label}`}
                onClick={() => onOpen(opens.collection, opens.id)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onOpen(opens.collection, opens.id);
                  }
                }}
              >
                {body}
              </g>
            );
          })}
        </svg>
      </div>

      <ul className="chart-legend dim" aria-label="Legend">
        <li>
          <span className="chart-swatch chart-swatch-goal" aria-hidden="true">
            ◆
          </span>{" "}
          the way to win
        </li>
        {KINDS.map(([kind, name]) => (
          <li key={kind}>
            <span aria-hidden="true">{GLYPHS[kind]}</span> {name}
          </li>
        ))}
        <li>
          <span className="chart-swatch chart-swatch-gate" aria-hidden="true" /> a
          scene, choice, stage or exit that gives it
        </li>
        <li>
          <span className="chart-swatch chart-swatch-bad" aria-hidden="true" /> red:
          nothing gives it, or it is deadlocked
        </li>
        <li>
          <span className="chart-swatch chart-swatch-alt" aria-hidden="true" />{" "}
          dashed line: any one of these will do
        </li>
        {beats.length === 0 ? null : (
          <li>
            <span className="chart-swatch chart-swatch-plan" aria-hidden="true" />{" "}
            dashed box: planned, not built yet
          </li>
        )}
        <li>Click a step to open it.</li>
      </ul>
    </div>
  );
}

export function StoryChart({
  onOpen,
  beats,
}: {
  onOpen: (collection: string, id: string) => void;
  beats?: PlanBeat[];
}) {
  const [chart, setChart] = useState<Chart | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  useEffect(() => {
    void api
      .chart()
      .then(setChart)
      .catch((error: unknown) => {
        setFailure(error instanceof StudioError ? error.message : "no chart");
      });
  }, []);

  if (failure !== null) return <p className="studio-failure">{failure}</p>;
  if (chart === null) return <p className="dim">Working out what it takes…</p>;
  return (
    <section className="studio-section">
      <h2>What it takes to win</h2>
      {chart.unreadable.length === 0 ? null : (
        <p className="studio-failure">{chart.unreadable.join("; ")}</p>
      )}
      {chart.hasGoal ? (
        <ChartView chart={chart} onOpen={onOpen} {...(beats === undefined ? {} : { beats })} />
      ) : (
        <p className="empty">
          This game has no way to win yet — set win conditions in Game setup.
        </p>
      )}
    </section>
  );
}
