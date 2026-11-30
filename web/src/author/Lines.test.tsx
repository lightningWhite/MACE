/**
 * Narration lines that carry a condition, and rows that carry more than the
 * form shows.
 *
 * A `lines` field is a list of `{text, when, pause}` rows drawn by the same
 * entry form a repeat uses, so a conditions sub-field inside an entry has to
 * work: it is what makes "only at night" authorable without YAML.
 */

import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Field } from "./Field";
import type { Step } from "./protocol";
import { suggestId } from "./madeFrom";

const plain = { optional: false, interactive: false, hint: "" };

const LINES: Step = {
  id: "location.description",
  title: "What does it look like?",
  help: "",
  binds: "locations[{id}].description",
  optional: false,
  field: {
    kind: "lines",
    optional: false,
    interactive: true,
    hint: "",
    of: "line",
    pausable: false,
    steps: [
      {
        id: "line.text",
        title: "What does it say?",
        help: "",
        binds: "lines.text",
        optional: false,
        field: { ...plain, kind: "text" },
      },
      {
        id: "line.when",
        title: "Only when…?",
        help: "",
        binds: "lines.when",
        optional: true,
        field: { ...plain, kind: "conditions", interactive: true },
      },
    ],
  },
  value: [
    "Plain.",
    { text: "At night.", when: [{ dayPart: ["night"] }], pause: true },
  ],
  described: "Plain. (+1 more)",
  answered: true,
  visible: true,
  entries: [
    { values: { text: "Plain." }, summary: "Plain.", pieces: {} },
    {
      values: { text: "At night.", when: [{ dayPart: ["night"] }], pause: true },
      summary: "At night. [only when…] [then waits]",
      pieces: { when: [{ authored: { dayPart: ["night"] }, said: "it is night" }] },
    },
  ],
};

afterEach(cleanup);

describe("a lines field", () => {
  it("lists each line, and says which ones are conditional", () => {
    render(<Field step={LINES} onAnswer={vi.fn()} busy={false} />);
    expect(screen.getByText("Plain.")).toBeTruthy();
    expect(screen.getByText(/only when/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add a line" })).toBeTruthy();
  });

  it("shows the condition already on a line when it is reopened", async () => {
    const user = userEvent.setup();
    render(<Field step={LINES} onAnswer={vi.fn()} busy={false} />);
    await user.click(screen.getByRole("button", { name: "Edit line 2" }));
    expect(screen.getByText("it is night")).toBeTruthy();
  });

  it("keeps a key the form has no step for when a line is saved", async () => {
    const user = userEvent.setup();
    const onAnswer = vi.fn();
    render(<Field step={LINES} onAnswer={onAnswer} busy={false} />);
    await user.click(screen.getByRole("button", { name: "Edit line 2" }));
    await user.click(screen.getByRole("button", { name: "Save it" }));
    const sent = onAnswer.mock.calls[0]?.[0] as Array<Record<string, unknown>>;
    expect(sent[1]).toMatchObject({ text: "At night.", pause: true });
  });
});

describe("naming a new scene after where it was made", () => {
  it("puts the place's id in front", () => {
    expect(suggestId("scenes", "Arrival", "locations/great-hall")).toBe(
      "great-hall-arrival",
    );
  });

  it("does not repeat a prefix the name already has", () => {
    expect(suggestId("scenes", "Great Hall arrival", "locations/great-hall")).toBe(
      "great-hall-arrival",
    );
  });

  it("leaves other collections alone", () => {
    expect(suggestId("entities", "Gorm", "locations/great-hall")).toBe("gorm");
  });
});

describe("a long list of objects", () => {
  const many = Array.from({ length: 60 }, (_, at) => ({
    collection: "scenes",
    id: `scene-${at}`,
    label: `Scene ${at}`,
    unfinished: false,
    file: at < 30 ? "ch1.yml" : "ch2.yml",
    beat: at === 45 ? "Cross the river" : null,
  }));

  it("starts grouped by file and narrows by search across groups", async () => {
    const { ObjectList } = await import("./Studio");
    const user = userEvent.setup();
    render(
      <ObjectList
        objects={many}
        mixed={false}
        busy={false}
        onOpen={vi.fn()}
        onDelete={vi.fn()}
      />,
    );
    expect(screen.getByText("ch1.yml")).toBeTruthy();
    expect(screen.getByText("ch2.yml")).toBeTruthy();

    await user.type(screen.getByLabelText("Search this list"), "river");
    expect(screen.getByRole("button", { name: "Open Scene 45" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Open Scene 3" })).toBeNull();
    expect(screen.getByText("1 of 60")).toBeTruthy();
  });
});
