/**
 * The Story screen, rendered.
 *
 * The story it draws is the one the real wizard sent for a Peasant's Quest
 * with a goal, one planned beat (not built), one built beat and a stub
 * (`src/test/author.json`, made by `tests/test_web_author_wire.py`).
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Studio } from "./Studio";
import { fakeStudio } from "../test/authorWire";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function intoStory(user: ReturnType<typeof userEvent.setup>) {
  const studio = fakeStudio();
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
