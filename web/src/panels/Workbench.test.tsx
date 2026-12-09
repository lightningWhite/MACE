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
const yellow = (name: string) => thing(name).className.includes("bench-thing-use");
const blue = (name: string) => thing(name).className.includes("bench-thing-on");
const role = (name: "Use" | "On") =>
  screen.getByRole("radio", { name: new RegExp(`^(. )?${name}$`) });
const tryIt = () => screen.getByRole("button", { name: "Try it" });
const off = (button: HTMLElement) => button.getAttribute("aria-disabled") === "true";

// The spear-test recording at its opening, at guided help. Groups, as the
// engine numbered them: the sharp stones are used in recipe 0; the stick is
// worked on in 0 and 1, the pebble in 2 and 3, and the vine in all four.

it("lists the pack with quantities on one screen, with the Use role in hand", () => {
  draw(benchOf(craftOpening));
  expect(screen.getByText("In your pack")).toBeTruthy();
  expect(screen.queryByText(/Step 1 of 2/)).toBeNull();
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(role("On").getAttribute("aria-checked")).toBe("false");
  expect(screen.getByRole("button", { name: /Flint Shard\s*×3/ })).toBeTruthy();
  expect(screen.getByText(/Tap what to use:/)).toBeTruthy();
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
  expect(off(tryIt())).toBe(true);
});

it("switches the role with the toggle", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(role("Use").getAttribute("aria-checked")).toBe("false");
  expect(screen.getByText(/Tap what to use it on/)).toBeTruthy();
});

it("marks in the role in hand, with a pattern, a mark and a word for each role", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));

  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Obsidian Blade")).toBe(false);
  expect(blue("Stick")).toBe(true);
  expect(thing("Obsidian Blade").textContent).toContain("●");
  expect(thing("Obsidian Blade").textContent).toMatch(/\buse\b/);
  expect(thing("Stick").textContent).toContain("◆");
  expect(thing("Stick").textContent).toMatch(/\bon\b/);
});

it("lets go of a thing tapped twice in the same role", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Stick"));
  await user.click(thing("Stick"));
  expect(yellow("Stick")).toBe(false);
  expect(off(tryIt())).toBe(true);
});

it("moves a thing held singly to the other role when it is tapped there", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const stick = bench.pack.find((one) => one.name === "Pebble");
  expect(stick?.qty).toBe(1);
  draw(bench);
  await user.click(thing("Pebble"));
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  expect(yellow("Pebble")).toBe(false);
  expect(blue("Pebble")).toBe(true);
  expect(screen.getByText(/Use: nothing/)).toBeTruthy();
});

it("lets a thing held in quantity carry both marks, and each is let go on its own", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  // Flint Shard x3.
  await user.click(thing("Flint Shard"));
  await user.click(role("On"));
  await user.click(thing("Flint Shard"));
  expect(yellow("Flint Shard")).toBe(true);
  expect(blue("Flint Shard")).toBe(true);
  expect(thing("Flint Shard").textContent).toContain("●");
  expect(thing("Flint Shard").textContent).toContain("◆");
  expect(screen.getByText(/Use: Flint Shard/)).toBeTruthy();
  expect(screen.getByText(/On: Flint Shard/)).toBeTruthy();

  await user.click(thing("Flint Shard"));
  expect(blue("Flint Shard")).toBe(false);
  expect(yellow("Flint Shard")).toBe(true);
});

it("turns what goes with a use pick green with a mark of its own", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);

  await user.click(thing("Obsidian Blade"));
  // Used with it in a recipe, or what it would be used on.
  expect(lit("Flint Shard")).toBe(true);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);
  // Colour is not the only cue: a tick, and words for a screen reader.
  expect(thing("Flint Shard").textContent).toContain("✓");
  expect(thing("Flint Shard").textContent).toContain("goes with what you picked");
  expect(thing("Pebble").textContent).not.toContain("✓");
  // A pick beats a light.
  expect(lit("Obsidian Blade")).toBe(false);
});

it("lights, in the On role, what the things used can be used on", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  expect(yellow("Stick")).toBe(false);
  expect(lit("Stick")).toBe(true);
  expect(lit("Vine")).toBe(true);
  expect(lit("Pebble")).toBe(false);

  await user.click(thing("Stick"));
  expect(blue("Stick")).toBe(true);
  expect(lit("Stick")).toBe(false);
});

it("lights nothing under On with nothing picked, then follows the owner's scenario", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  expect(lit("Pebble")).toBe(false);
  expect(lit("Stick")).toBe(false);
  expect(lit("Flint Shard")).toBe(false);

  // Pebble and vine are worked on together (recipes 2 and 3), so the stick,
  // which is not, stays dark once the pebble is picked.
  await user.click(thing("Pebble"));
  expect(lit("Vine")).toBe(true);
  expect(lit("Stick")).toBe(false);
});

it("lights nothing at strict help, where the engine sends no groups", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const strip = (things: Bench["pack"]) =>
    things.map(({ asUsing: _u, asTarget: _t, ...rest }) => rest);
  draw({ ...bench, help: "strict", pack: strip(bench.pack), around: strip(bench.around) });
  await user.click(thing("Obsidian Blade"));
  expect(yellow("Obsidian Blade")).toBe(true);
  await user.click(role("On"));
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);
  await user.click(thing("Stick"));
  expect(blue("Stick")).toBe(true);
  expect(document.querySelectorAll(".bench-thing-lit")).toHaveLength(0);
});

it("sums up the picks under the list, with Try directly beneath", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  expect(screen.getByText("Use: Obsidian Blade").parentElement?.textContent).toContain(
    "On: nothing",
  );
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(thing("Vine"));
  const summary = screen.getByText("Use: Obsidian Blade").parentElement as HTMLElement;
  expect(summary.textContent).toBe("● Use: Obsidian Blade · ◆ On: Stick, Vine");
  const list = screen.getByText("In your pack");
  expect(list.compareDocumentPosition(summary) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(summary.compareDocumentPosition(tryIt()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(off(tryIt())).toBe(false);
});

it("sends Craft with what was used and what it was used on", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(thing("Vine"));
  await user.click(tryIt());

  expect(onCraft).toHaveBeenCalledTimes(1);
  const [using, targets, choice] = onCraft.mock.calls[0] as [string[], string[], unknown];
  expect(using).toEqual(["spear-test:obsidian-blade"]);
  expect([...targets].sort()).toEqual(["spear-test:stick", "spear-test:vine"]);
  expect(choice).toBeUndefined();
});

it("can try with only things to work on, and sends nothing to use", async () => {
  const user = userEvent.setup();
  const { onCraft } = draw(benchOf(craftOpening));
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
  expect(onCraft.mock.calls[0]?.slice(0, 2)).toEqual([
    [],
    ["spear-test:pebble", "spear-test:vine"].sort(),
  ]);
  expect(screen.getByText(/Use: nothing/)).toBeTruthy();
});

it("Clear drops every pick and goes back to Use", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(screen.getByRole("button", { name: "Clear" }));
  expect(document.querySelectorAll(".bench-thing-picked")).toHaveLength(0);
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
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
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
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
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(tryIt());
  rerender(<Workbench bench={bench} busy={false} latest={[]} choose={options} {...spies} />);
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).not.toBeNull();
  await user.click(thing("Vine"));
  expect(screen.queryByRole("group", { name: "Which did you mean?" })).toBeNull();
});

it("keeps the picks when the engine asks which was meant", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(role("On"));
  await user.click(thing("Pebble"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[]}
      choose={[{ index: 0 }, { index: 1 }]}
      {...spies}
    />,
  );
  expect(blue("Pebble")).toBe(true);
  expect(screen.getByText("On: Pebble")).toBeTruthy();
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
  expect(off(tryIt())).toBe(true);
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

it("draws the result under Try, with the list and summary above it, and scrolls it into view", async () => {
  const user = userEvent.setup();
  const scroll = vi.fn();
  window.HTMLElement.prototype.scrollIntoView = scroll;
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);

  await user.click(thing("Stick"));
  await user.click(role("On"));
  await user.click(thing("Vine"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: "You're onto something." }]}
      {...spies}
    />,
  );

  const result = screen.getByRole("status");
  const list = screen.getByText("In your pack");
  const think = screen.getByRole("button", { name: /^Think/ });
  const follows = (a: Node, b: Node) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
  expect(follows(list, tryIt())).toBe(true);
  expect(follows(tryIt(), result)).toBe(true);
  // Think and Know-how sit below the result, out of the main flow.
  expect(follows(result, think)).toBe(true);
  expect(scroll).toHaveBeenCalledWith({ behavior: "smooth", block: "nearest" });
  expect(screen.getAllByRole("status")).toHaveLength(1);
});

/** Pick one thing in each role, try, and let the answer come back. */
async function tryThenAnswer(
  answer: { made?: boolean; choose?: ChooseOption[] | null; text: string },
) {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Obsidian Blade"));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(tryIt());
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 1, tone: "aside", text: answer.text }]}
      choose={answer.choose ?? null}
      answered={answer.made === undefined ? null : { id: 1, made: answer.made }}
      {...spies}
    />,
  );
  return { user, spies };
}

it("clears both roles, and goes back to Use, when something was made", async () => {
  await tryThenAnswer({ made: true, text: "You make a Crude Spear." });
  expect(document.querySelectorAll(".bench-thing-picked")).toHaveLength(0);
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
  expect(off(tryIt())).toBe(true);
  // The result stays, beside what produced it.
  expect(screen.getByRole("status").textContent).toContain("You make a Crude Spear.");
});

it("keeps the picks after a failure, so one thing can be changed and tried again", async () => {
  const { user, spies } = await tryThenAnswer({ text: "You're onto something." });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
  expect(screen.getByText("Use: Obsidian Blade").parentElement?.textContent).toBe(
    "● Use: Obsidian Blade · ◆ On: Stick",
  );
  await user.click(thing("Vine"));
  await user.click(tryIt());
  expect(spies.onCraft).toHaveBeenCalledTimes(2);
});

it("keeps the picks after a refusal", async () => {
  await tryThenAnswer({ text: "You'll need more kindling than that (3)." });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
});

it("keeps the picks when the engine asks which was meant, and answers with them", async () => {
  const { user, spies } = await tryThenAnswer({
    choose: [{ index: 0, verb: "Lash" }, { index: 1, verb: "Bind" }],
    text: "",
  });
  expect(yellow("Obsidian Blade")).toBe(true);
  expect(blue("Stick")).toBe(true);
  await user.click(screen.getByRole("button", { name: "Bind" }));
  expect(spies.onCraft).toHaveBeenLastCalledWith(
    ["spear-test:obsidian-blade"],
    ["spear-test:stick"],
    1,
  );
});

it("keeps the picks when a Try is refused and a later Make is the only frame to arrive", async () => {
  const user = userEvent.setup();
  const bench = benchOf(afterCraft(5));
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Obsidian Blade"));
  await user.click(tryIt());
  // The transport refused it: no answer ever arrives for the Try.
  await user.click(screen.getByRole("button", { name: /^Know-how/ }));
  await user.click(screen.getByRole("button", { name: "Make" }));
  // The Make's frame made something, but it answers no Try (App does not bump
  // `answered` for it), so only the result changes.
  rerender(
    <Workbench
      bench={bench}
      busy={false}
      latest={[{ id: 2, tone: "aside", text: "You make a Crude Spear." }]}
      {...spies}
    />,
  );
  await user.click(screen.getByRole("button", { name: "‹ Back to the bench" }));
  expect(yellow("Obsidian Blade")).toBe(true);
});

it("acts on an answer once, not again when the bench is closed and opened", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const answered = { id: 1, made: true };
  const { rerender } = render(
    <Workbench bench={bench} busy={false} latest={[]} answered={answered} {...spies} />,
  );
  await user.click(thing("Stick"));
  rerender(<Workbench bench={bench} busy={false} latest={[]} answered={answered} {...spies} />);
  expect(yellow("Stick")).toBe(true);
});

it("does not bring back a pick that went from the bench and returned", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Pebble"));
  const without = { ...bench, pack: bench.pack.filter((one) => one.name !== "Pebble") };
  rerender(<Workbench bench={without} busy={false} latest={[]} {...spies} />);
  rerender(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  expect(yellow("Pebble")).toBe(false);
  expect(screen.getByText("Nothing picked yet.")).toBeTruthy();
});

it("keeps only Use on a thing in both roles once there is just one of it", async () => {
  const user = userEvent.setup();
  const bench = benchOf(craftOpening);
  const spies = { onCraft: vi.fn(), onMake: vi.fn(), onThink: vi.fn() };
  const { rerender } = render(<Workbench bench={bench} busy={false} latest={[]} {...spies} />);
  await user.click(thing("Flint Shard"));
  await user.click(role("On"));
  await user.click(thing("Flint Shard"));
  expect(yellow("Flint Shard") && blue("Flint Shard")).toBe(true);
  const one = {
    ...bench,
    pack: bench.pack.map((it) => (it.name === "Flint Shard" ? { ...it, qty: 1 } : it)),
  };
  rerender(<Workbench bench={one} busy={false} latest={[]} {...spies} />);
  expect(yellow("Flint Shard")).toBe(true);
  expect(blue("Flint Shard")).toBe(false);
});

it("stops picking while busy, but not the hint of what is lit", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(thing("Stick")).toHaveProperty("disabled", true);
  await user.click(thing("Stick"));
  expect(yellow("Stick")).toBe(false);
  expect(off(screen.getByRole("button", { name: "Clear" }))).toBe(true);
});

it("keeps Try focusable when it cannot be used, so the answer does not drop focus", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening), { busy: true });
  expect(tryIt()).toHaveProperty("disabled", false);
  expect(off(tryIt())).toBe(true);
  tryIt().focus();
  await user.click(tryIt());
  expect(document.activeElement).toBe(tryIt());
});

it("lights a target's tools in the Use role when the target is picked first", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(role("On"));
  await user.click(thing("Stick"));
  await user.click(role("Use"));
  // The stick is worked on in recipes 0 and 1: the sharp stones are used in 0.
  expect(lit("Obsidian Blade")).toBe(true);
  expect(lit("Flint Shard")).toBe(true);
  expect(lit("Pebble")).toBe(false);
  // A pick, in either role, is never lit.
  expect(lit("Stick")).toBe(false);
});

it("gives the toggle radio semantics and moves it with the arrow keys", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(screen.getByRole("radiogroup", { name: "Role" })).toBeTruthy();
  role("Use").focus();
  await user.keyboard("{ArrowRight}");
  expect(role("On").getAttribute("aria-checked")).toBe("true");
  expect(document.activeElement).toBe(role("On"));
  await user.keyboard("{ArrowLeft}");
  expect(role("Use").getAttribute("aria-checked")).toBe("true");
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
  expect(off(tryIt())).toBe(true);
});

it("ghosts the role in hand on unpicked things, and lights nothing with nothing picked", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(thing("Stick").className).toContain("bench-thing-ghost-use");
  expect(thing("Stick").textContent).toContain("○");
  await user.click(role("On"));
  expect(thing("Stick").className).toContain("bench-thing-ghost-on");
  expect(thing("Stick").className).not.toContain("bench-thing-ghost-use");
  expect(thing("Stick").textContent).toContain("◇");
  expect(lit("Stick")).toBe(false);
  expect(document.querySelectorAll(".bench-thing-lit").length).toBe(0);
  // The ghost is decoration: the radio group is what a reader hears.
  expect(thing("Stick").querySelector(".bench-ghost")?.getAttribute("aria-hidden")).toBe("true");
});

it("drops the ghost from a picked thing and keeps it on a lit one", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  await user.click(thing("Obsidian Blade"));
  expect(thing("Obsidian Blade").className).not.toContain("bench-thing-ghost");
  expect(thing("Obsidian Blade").textContent).not.toContain("○");
  const lights = [...document.querySelectorAll<HTMLElement>(".bench-thing-lit")];
  expect(lights.length).toBeGreaterThan(0);
  for (const one of lights) {
    expect(one.className).toContain("bench-thing-ghost-use");
    expect(one.textContent).toContain("○");
    expect(one.textContent).toContain("✓");
  }
});

// jsdom has no layout, so this pins the hook the sticky CSS hangs on, not
// the stickiness itself; the phone screenshots in the 4e review checked that.
it("keeps the toggle in view while the list scrolls", () => {
  draw(benchOf(craftOpening));
  expect(role("Use").parentElement?.className).toContain("bench-roles-sticky");
});

it("gives Try its own ready class, muted only when idle", async () => {
  const user = userEvent.setup();
  draw(benchOf(craftOpening));
  expect(tryIt().className).toContain("bench-go-idle");
  expect(tryIt().className).not.toContain("bench-go-ready");
  await user.click(thing("Stick"));
  expect(tryIt().className).toContain("bench-go-ready");
  expect(off(tryIt())).toBe(false);
});
