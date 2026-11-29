/**
 * The Story screen, rendered.
 *
 * The story it draws is the one the real wizard sent for a Peasant's Quest
 * with a goal, one planned beat (not built), one built beat and a stub
 * (`src/test/author.json`, made by `tests/test_web_author_wire.py`).
 */

import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Studio } from "./Studio";
import { fakeStudio, guide } from "../test/authorWire";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function intoStory(
  user: ReturnType<typeof userEvent.setup>,
  options: { blank?: boolean } = {},
) {
  const studio = fakeStudio(options);
  vi.stubGlobal("fetch", studio.fetcher);
  render(<Studio />);
  await user.click(await screen.findByRole("button", { name: /^Story/ }));
  await screen.findByRole("heading", { name: "Story" });
  return studio;
}

describe("the story row", () => {
  it("leads the task list", async () => {
    const studio = fakeStudio();
    vi.stubGlobal("fetch", studio.fetcher);
    render(<Studio />);
    const rows = await screen.findAllByRole("listitem");
    expect(within(rows[0] as HTMLElement).getByText("Story")).toBeTruthy();
  });
});

describe("the story screen", () => {
  it("shows the pitch, the goal, the beats with their state, and the stubs", async () => {
    const user = userEvent.setup();
    await intoStory(user);
    expect(
      (screen.getByLabelText(/Pitch/) as HTMLTextAreaElement).value,
    ).toBe("A peasant on a road.");
    expect((screen.getByLabelText(/Goal/) as HTMLTextAreaElement).value).toBe(
      "Reach the king",
    );
    const beats = screen.getAllByRole("listitem").filter((one) =>
      one.classList.contains("story-beat"),
    );
    expect(beats).toHaveLength(2);
    expect(within(beats[0] as HTMLElement).getByText("not built yet")).toBeTruthy();
    expect(within(beats[1] as HTMLElement).getByText("built")).toBeTruthy();
    expect(within(beats[1] as HTMLElement).getByText(/scenes\/talk-to-gorm/)).toBeTruthy();
    expect(screen.getByText("Ferryman")).toBeTruthy();
    expect(screen.getByText("not made yet")).toBeTruthy();
  });

  it("adds a beat, saves it through the wizard, and arms the unsaved note", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user);
    await user.type(screen.getByLabelText("What happens?"), "Meet the ferryman");
    await user.click(screen.getByRole("button", { name: "Put it in the plan" }));
    expect(await screen.findByText("Meet the ferryman")).toBeTruthy();
    const sent = studio.calls.find(
      (call) => call.path.endsWith("/story") && call.method === "POST",
    );
    expect(sent?.body).toEqual({
      op: "addBeat",
      fields: { title: "Meet the ferryman" },
    });
    expect(screen.getByText(/unsaved: story.yml/)).toBeTruthy();
  });

  it("plans backwards a round at a time, with the state sent back each time", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user);
    await user.click(
      screen.getByRole("button", { name: "Plan backwards from the goal" }),
    );
    expect(
      await screen.findByText(/What does the player need before they can do/),
    ).toBeTruthy();

    await user.type(screen.getByLabelText("What comes first?"), "Cross the river");
    await user.click(screen.getByRole("button", { name: "Add a beat" }));
    expect(await screen.findByText(/Anything to make for this/)).toBeTruthy();

    await user.selectOptions(screen.getByLabelText("What kind of thing?"), "character");
    await user.type(screen.getByLabelText("What is it called?"), "the ferryman");
    await user.click(screen.getByRole("button", { name: "Add a stub" }));

    const plans = studio.calls.filter((call) => call.path.endsWith("/story/plan"));
    expect(plans.map((call) => call.body)).toEqual([
      { plan: null, answer: "", beat: null },
      {
        plan: { stage: "need", target: null },
        answer: "Cross the river",
        beat: null,
      },
      {
        plan: { stage: "make", target: "cross-the-river" },
        answer: "character the ferryman",
        beat: null,
      },
    ]);
  });

  it("stops planning when told to", async () => {
    const user = userEvent.setup();
    await intoStory(user);
    await user.click(
      screen.getByRole("button", { name: "Plan backwards from the goal" }),
    );
    await user.click(await screen.findByRole("button", { name: "Stop" }));
    expect(await screen.findByText("That is the plan so far.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByText("That is the plan so far.")).toBeNull();
  });

  it("plans a stub by hand", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user);
    await user.selectOptions(screen.getByLabelText("Kind of stub"), "item");
    await user.type(screen.getByLabelText("Name of the stub"), "Rope");
    await user.click(screen.getByRole("button", { name: "Plan it" }));
    const sent = studio.calls.find(
      (call) =>
        call.path.endsWith("/story") &&
        (call.body as { op?: string } | null)?.op === "addStub",
    );
    expect(sent?.body).toEqual({
      op: "addStub",
      fields: { kind: "item", name: "Rope" },
    });
  });

  it("links a beat to content from what the pack has", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user);
    await user.click(
      screen.getByRole("button", { name: "Link Cross the river to content" }),
    );
    await user.selectOptions(
      screen.getByLabelText("What makes it real?"),
      "scenes/buy-bread",
    );
    await user.click(screen.getByRole("button", { name: "Link it" }));
    const sent = studio.calls.filter(
      (call) =>
        call.path.endsWith("/story") &&
        (call.body as { op?: string } | null)?.op === "link",
    );
    expect(sent[0]?.body).toEqual({
      op: "link",
      fields: { id: "cross-the-river", reference: "scenes/buy-bread" },
    });
  });

  it("asks twice before removing a beat", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user);
    await user.click(screen.getByRole("button", { name: "Remove Cross the river" }));
    expect(
      studio.calls.some((call) => (call.body as { op?: string } | null)?.op === "removeBeat"),
    ).toBe(false);
    await user.click(screen.getByRole("button", { name: "Really remove Cross the river" }));
    expect(
      studio.calls.some((call) => (call.body as { op?: string } | null)?.op === "removeBeat"),
    ).toBe(true);
  });
});

describe("the ways out of the blank page", () => {
  it("offers three ways in to a story nobody has started", async () => {
    const user = userEvent.setup();
    await intoStory(user, { blank: true });
    const panel = screen.getByRole("group", { name: "Where to begin" });
    expect(within(panel).getByRole("button", { name: "Start with the guide" })).toBeTruthy();
    expect(within(panel).getByRole("button", { name: "Pick a story shape" })).toBeTruthy();
    expect(within(panel).getByRole("button", { name: "Give me a spark" })).toBeTruthy();
  });

  it("keeps only a quiet row beside a story that is under way", async () => {
    const user = userEvent.setup();
    await intoStory(user);
    expect(screen.queryByRole("group", { name: "Where to begin" })).toBeNull();
    expect(screen.getByRole("button", { name: "Start with the guide" })).toBeTruthy();
  });

  it("walks the guide a question at a time, sending its state back", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user, { blank: true });
    await user.click(screen.getByRole("button", { name: "Start with the guide" }));

    const first = guide.started.screen as unknown as {
      prompt: { text: string; example: string; total: number };
    };
    expect(await screen.findByText(first.prompt.text)).toBeTruthy();
    expect(screen.getByText(/Step 1 of 8/)).toBeTruthy();
    expect(screen.getByText(first.prompt.example, { selector: "p" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Back" }) as HTMLButtonElement).disabled).toBe(true);

    await user.type(screen.getByLabelText("Your answer"), "A tinker on a long road");
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText(/Step 2 of 8/)).toBeTruthy();

    const asked = studio.calls.filter((call) => call.path.endsWith("/story/guide"));
    expect(asked[0]?.body).toMatchObject({ state: null });
    expect(asked[1]?.body).toMatchObject({
      answer: "A tinker on a long road",
      move: "next",
      state: { step: 0 },
    });

    await user.click(screen.getByRole("button", { name: "Skip" }));
    expect(
      studio.calls.filter((call) => call.path.endsWith("/story/guide")).at(-1)?.body,
    ).toMatchObject({ move: "skip" });
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByText(/Step 1 of 8/)).toBeTruthy();
  });

  it("puts the guide away and picks it up again where it was", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user, { blank: true });
    await user.click(screen.getByRole("button", { name: "Start with the guide" }));
    await screen.findByText(/Step 1 of 8/);
    await user.type(screen.getByLabelText("Your answer"), "x");
    await user.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByText(/Step 2 of 8/);
    await user.click(screen.getByRole("button", { name: "Put the guide away" }));
    await user.click(screen.getByRole("button", { name: "Start with the guide" }));
    expect(await screen.findByText(/Step 2 of 8/)).toBeTruthy();
    expect(
      studio.calls.filter((call) => call.path.endsWith("/story/guide")).at(-1)?.body,
    ).toMatchObject({ move: "resume" });
  });

  it("shows shapes as cards with their beats, and applies one", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user, { blank: true });
    await user.click(screen.getByRole("button", { name: "Pick a story shape" }));
    const first = guide.shapes.shapes[0];
    expect(await screen.findByRole("heading", { name: first?.name ?? "" })).toBeTruthy();
    expect(guide.shapes.shapes).toHaveLength(5);
    expect(screen.getAllByRole("button", { name: /^Use / })).toHaveLength(5);
    expect(screen.getByText(first?.beats[0]?.title ?? "")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: `Use ${first?.name}` }));
    await waitFor(() =>
      expect(screen.queryByRole("group", { name: "Story shapes" })).toBeNull(),
    );
    const sent = studio.calls.find((call) => call.path.endsWith("/story/shape"));
    expect(sent?.body).toMatchObject({
      shape: first?.id,
      flavour: guide.shapes.flavours[0]?.id,
    });
    expect(screen.getByText(/unsaved: story.yml/)).toBeTruthy();
  });

  it("gives a spark, and another with the next seed", async () => {
    const user = userEvent.setup();
    const studio = await intoStory(user, { blank: true });
    await user.click(screen.getByRole("button", { name: "Give me a spark" }));
    expect(await screen.findByText(/^Line number 0\.$/)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Another" }));
    const second = guide.sparked.spark;
    expect(
      await screen.findByText(`${second.charAt(0).toUpperCase()}${second.slice(1)}.`),
    ).toBeTruthy();
    const seeds = studio.calls
      .filter((call) => call.path.endsWith("/story/spark"))
      .map((call) => (call.body as { seed: number }).seed);
    expect(seeds).toEqual([0, 1]);
  });
});
