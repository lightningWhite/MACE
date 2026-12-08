/**
 * The Workbench, drawn from frames the engine really sent.
 *
 * `test/crafting.json` is recorded from a playthrough of the `spear-test`
 * fixture pack by `tests/test_web_craft_wire.py`. None of these tests match a
 * recipe or choose a part — they check that what the projection says is what
 * is drawn, and that a tap becomes the action the engine decodes.
 */

import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import type { ChooseOption, Workbench as Bench } from "../protocol";
import { afterCraft, craftOpening } from "../test/wire";
import type { Line } from "../transcript";
import { Workbench } from "./Workbench";

afterEach(cleanup);

function benchOf(frame: { view: { workbench?: Bench } }): Bench {
  const bench = frame.view.workbench;
  if (bench === undefined) throw new Error("the recording has no workbench");
  return bench;
}

function draw(
  bench: Bench,
  extra: { busy?: boolean; latest?: Line[]; choose?: ChooseOption[] | null } = {},
) {
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  render(
    <Workbench
      bench={bench}
      busy={extra.busy ?? false}
      latest={extra.latest ?? []}
      choose={extra.choose ?? null}
      {...spies}
    />,
  );
  return spies;
}

/** The button for a thing on the bench, by the start of its name. */
const thing = (name: string) => screen.getByRole("button", { name: new RegExp(`^(. )?${name}`) });
const lit = (name: string) => thing(name).className.includes("bench-thing-lit");
const yellow = (name: string) => thing(name).className.includes("bench-thing-picked");

// The spear-test recording at its opening, at guided help. Groups, as the
// engine numbered them: the sharp stones are used in recipe 0; the stick is
// worked on in 0 and 1, the pebble in 2 and 3, and the vine in all four.

it("lists the pack with quantities, on the first of two steps", () => {
  draw(benchOf(craftOpening));
  expect(screen.getByText("In your pack")).toBeTruthy();
  expect(screen.getByRole("heading", { name: /Step 1 of 2/ })).toBeTruthy();
  expect(screen.getByRole("button", { name: /Flint Shard\s*×3/ })).toBeTruthy();
  expect(screen.getByText(/Tap what to use/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Next: use on…" })).toHaveProperty("disabled", true);
});

it("turns a tapped thing yellow, and what goes with it green with a mark of its own", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);

  await user.click(thing("Obsidian Blade"));
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(thing("Obsidian Blade").getAttribute("aria-pressed")).toBe("true");
  // Used with it in a recipe, or what it would be used on.
  expect(lit("Flint Shard")).toBe(true);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);
  // Colour is not the only cue: a tick, and words for a screen reader.
  expect(thing("Flint Shard").textContent).toContain("✓");
  expect(thing("Flint Shard").textContent).toContain("goes with what you picked");
  expect(thing("Obsidian Blade").textContent).toContain("●");
  expect(thing("Pebble").textContent).not.toContain("✓");
});

it("lights nothing at strict help, where the engine sends no groups", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  draw({
    ...bench,
    help: "strict",
    pack: bench.pack.map(({ asUsing: _u, asTarget: _t, ...rest }) => rest),
  });
  await user.click(thing("Obsidian Blade"));
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);
});

it("takes the picks to a second step with the used things as chips, and lights what they are used on", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(screen.getByRole("button", { name: "Next: use on…" }));

  expect(screen.getByRole("heading", { name: /Step 2 of 2/ })).toBeTruthy();
  const chips = screen.getByLabelText("You are using");
  expect(within(chips).getByText("Obsidian Blade")).toBeTruthy();
  // Nothing is picked yet on this step, and the things to work on are green.
  expect(yellow("Stick")).toBe(false);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);

  await user.click(thing("Stick"));
  expect(yellow("Stick")).toBe(true);
  expect(lit("Stick")).toBe(false);
});

it("sends Craft with what was used and what it was used on", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(screen.getByRole("button", { name: "Next: use on…" }));
  await user.click(thing("Stick"));
  await user.click(thing("Vine"));
  await user.click(screen.getByRole("button", { name: "Try it" }));

  expect(onCraft).toHaveBeenCalledTimes(1);
  const [using, targets, choice] = onCraft.mock.calls[0] as [string[], string[], unknown];
  expect(using).toEqual(["spear-test:obsidian-blade"]);
  expect([...targets].sort()).toEqual(["spear-test:stick", "spear-test:vine"]);
  expect(choice).toBeUndefined();
});

it("lets the player use nothing, and says so, but not try nothing at all", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(screen.getByRole("button", { name: "Skip: use nothing" }));

  expect(within(screen.getByLabelText("You are using")).getByText("nothing")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try it" })).toHaveProperty("disabled", true);
  // Skipping the first step lights anything that could be worked on, and not the knife.
  expect(lit("Pebble")).toBe(true);
  expect(lit("Stick")).toBe(true);
  expect(lit("Flint Shard")).toBe(false);

  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(screen.getByRole("button", { name: "Try it" }));
  expect(onCraft.mock.calls[0]?.slice(0, 2)).toEqual([
    [],
    ["spear-test:pebble", "spear-test:vine"].sort(),
  ]);
});

it("goes Back with the used things kept, and Clear starts again", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(screen.getByRole("button", { name: "Next: use on…" }));
  await user.click(thing("Stick"));
  await user.click(screen.getByRole("button", { name: "Back" }));

  expect(screen.getByRole("heading", { name: /Step 1 of 2/ })).toBeTruthy();
  expect(yellow("Obsidian Blade")).toBe(true);

  await user.click(screen.getByRole("button", { name: "Next: use on…" }));
  expect(yellow("Stick")).toBe(true);
  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(screen.getByRole("heading", { name: /Step 1 of 2/ })).toBeTruthy();
  expect(document.querySelectorAll(".bench-thing-picked")).toHaveLength(0);
});

it("toggles a thing off when it is tapped twice", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Stick"));
  await user.click(thing("Stick"));
  expect(screen.getByRole("button", { name: "Next: use on…" })).toHaveProperty("disabled", true);
});

it("asks which was meant when the engine does, and sends the same attempt with the choice", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const options = [
    { index: 0, verb: "Lash", prompt: "Bind them together" },
    { index: 1, verb: "Combine", n: 1 },
    { index: 2, verb: "Combine", n: 2 },
    { index: 3, n: 1 },
    { index: 4 },
  ];
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(screen.getByRole("button", { name: "Skip: use nothing" }));
  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(screen.getByRole("button", { name: "Try it" }));
  rerender(
    <Workbench bench={bench} busy={false} latest={[]} choose={options} {...spies} />,
  );

  const question = screen.getByRole("group", { name: "Which did you mean?" });
  expect(within(question).getByRole("button", { name: /Lash\s*Bind them together/ })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "Combine (another way)" })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "One way" })).toBeTruthy();
  expect(within(question).getByRole("button", { name: "Another way" })).toBeTruthy();
  await user.click(within(question).getByRole("button", { name: "Combine (one way)" }));

  expect(spies.onCraft).toHaveBeenLastCalledWith(
    [],
    ["spear-test:pebble", "spear-test:vine"],
    1,
  );
});

it("withdraws the question once the picks are not the ones it was asked of", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const options = [{ index: 0 }, { index: 1 }];
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(screen.getByRole("button", { name: "Skip: use nothing" }));
  await user.click(thing("Pebble"));
  await user.click(screen.getByRole("button", { name: "Try it" }));
  rerender(<Workbench bench={bench} busy={false} latest={[]} choose={options} {...spies} />);
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).not.toBeNull();
  await user.click(thing("Vine"));
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).toBeNull();
});

it("thinks, and says what it costs", async () => {
  const user = userEvent.setup();
  const { onThink } = draw(benchOf(craftOpening));

  const think = screen.getByRole("button", { name: /^Think/ });
  expect(think.textContent).toContain("10 minutes");
  await user.click(think);
  expect(onThink).toHaveBeenCalledTimes(1);
});

it("shows what just happened on the bench itself", () => {
  draw(benchOf(craftOpening), {
    latest: [{ id: 1, tone: "aside", text: "You turn over what you have." }],
  });
  expect(screen.getByRole("status").textContent).toContain("You turn over what you have.");
});

it("stops everything while the engine is busy", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(screen.getByRole("button", { name: /^Think/ })).toHaveProperty("disabled", true);
  await user.click(thing("Stick"));
  expect(screen.getByRole("button", { name: "Skip: use nothing" })).toHaveProperty(
    "disabled",
    true,
  );
});

it("says so when there is nothing known how to make yet", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(screen.getByRole("button", { name: "Know-how" }));
  expect(screen.getByText(/Nothing yet/)).toBeTruthy();
});

// Step 5 of the recording is the discovery of the crude spear, with one
// obsidian blade left and three flint shards: the sharp stone is swappable.
const DISCOVERED = 5;

it("shows a know-how card by role, with what Make would use and a swap marker", async () => {
  const user = userEvent.setup();
  draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getByRole("article");
  expect(within(card).getByText("Crude Spear")).toBeTruthy();
  const [using, on] = within(card).getAllByRole("listitem").filter((one) =>
    one.className.includes("card-role"),
  );
  expect(using?.textContent).toMatch(/^Use:\s*Obsidian Blade/);
  expect(on?.textContent).toMatch(/^On:\s*Stick\s*·?\s*Vine/);
  expect(within(card).getByRole("button", { name: /Obsidian Blade.*⇄/ })).toBeTruthy();
  expect(card.textContent).toContain("✓ all here — takes 45 minutes");
  expect(within(card).getByRole("button", { name: "Make" })).toHaveProperty("disabled", false);
});

it("sends Make with the part the player chose", async () => {
  const user = userEvent.setup();
  const { onMake } = draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  await user.click(screen.getByRole("button", { name: /Obsidian Blade.*⇄/ }));
  await user.click(screen.getByRole("button", { name: /Flint Shard/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(onMake).toHaveBeenCalledWith("spear-test:crude-spear", {
    "1": "spear-test:flint-shard",
  });
});

it("sends Make with no picks when the player took what the engine chose", async () => {
  const user = userEvent.setup();
  const { onMake } = draw(benchOf(afterCraft(DISCOVERED)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(onMake).toHaveBeenCalledWith("spear-test:crude-spear", {});
});

it("disables Make and says what is missing", async () => {
  const user = userEvent.setup();
  // The last step: no vine left. (Bolas is on the list too.)
  const { onMake } = draw(benchOf(afterCraft(13)));
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  const card = screen.getAllByRole("article")[0];
  if (card === undefined) throw new Error("no card drawn");
  expect(within(card).getByRole("button", { name: "Make" })).toHaveProperty("disabled", true);
  expect(card.textContent).toContain("✗ missing: something to bind with");
  expect(onMake).not.toHaveBeenCalled();
});

it("prints a card's own reason before what is missing, and marks an unmade recipe", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(13));
  const [card] = bench.knowHow;
  if (card === undefined) throw new Error("no card recorded");
  draw({
    ...bench,
    knowHow: [{ ...card, reason: "Too wet out here to light anything.", made: false }],
  });
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));

  expect(screen.getByText("not yet made")).toBeTruthy();
  expect(screen.getByText(/Too wet out here to light anything/)).toBeTruthy();
});

it("does not send a remembered choice that is no longer on offer", async () => {
  const user = userEvent.setup();
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(
    <Workbench bench={benchOf(afterCraft(DISCOVERED))} busy={false} latest={[]} {...spies} />,
  );
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: /Obsidian Blade.*⇄/ }));
  await user.click(screen.getByRole("button", { name: /Flint Shard/ }));

  // The next frame: the obsidian is spent and nothing else can fill the part.
  const later = benchOf(afterCraft(6));
  const [card] = later.knowHow;
  if (card === undefined) throw new Error("no card recorded");
  const parts = card.parts.map((part) =>
    part.index === 1
      ? {
          ...part,
          using: "spear-test:pebble",
          usingName: "Pebble",
          alternatives: [],
        }
      : part,
  );
  rerender(
    <Workbench
      bench={{ ...later, knowHow: [{ ...card, parts }] }}
      busy={false}
      latest={[]}
      {...spies}
    />,
  );
  await user.click(screen.getByRole("button", { name: "Make" }));

  expect(spies.onMake).toHaveBeenCalledWith("spear-test:crude-spear", {});
});

it("draws the result by the controls just tapped, and scrolls it into view", async () => {
  const user = userEvent.setup();
  const scroll = vi.fn();
  window.HTMLElement.prototype.scrollIntoView = scroll;
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);

  await user.click(thing("Stick"));
  await user.click(screen.getByRole("button", { name: "Next: use on…" }));
  await user.click(thing("Vine"));
  await user.click(screen.getByRole("button", { name: "Try it" }));
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: "You're onto something." }]}
      {...spies}
    />,
  );

  const result = screen.getByRole("status");
  const tryIt = screen.getByRole("button", { name: "Try it" });
  const list = screen.getByText("In your pack");
  // Right under the buttons, above the lists, not at the top of the panel.
  expect(tryIt.compareDocumentPosition(result) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(result.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(scroll).toHaveBeenCalledWith({ behavior: "smooth", block: "nearest" });
  expect(screen.getAllByRole("status")).toHaveLength(1);
});

it("draws a Make's result inside the card that was made", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(DISCOVERED));
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 2, tone: "aside", text: "You make a Crude Spear." }]}
      {...spies}
    />,
  );
  expect(within(screen.getByRole("article")).getByRole("status").textContent).toContain(
    "You make a Crude Spear.",
  );
});

it("marks a thing that has just arrived on the bench as new", () => {
  const bench = benchOf(craftOpening);
  const [first, ...rest] = bench.pack;
  if (first === undefined) throw new Error("empty pack");
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(
    <Workbench bench={{ ...bench, pack: rest }} busy={false} latest={[]} {...spies} />,
  );
  expect(document.querySelectorAll(".bench-new")).toHaveLength(0);
  rerender(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  const fresh = document.querySelectorAll(".bench-new");
  expect(fresh).toHaveLength(1);
  expect(fresh[0]?.closest("button")?.textContent).toContain(first.name);
});

it("forgets a pick that has gone from the bench", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Pebble"));
  rerender(
    <Workbench
      bench={{ ...bench, pack: bench.pack.filter((one) => one.name !== "Pebble") }}
      busy={false}
      latest={[]}
      {...spies}
    />,
  );
  expect(screen.getByRole("button", { name: "Next: use on…" })).toHaveProperty("disabled", true);
});
