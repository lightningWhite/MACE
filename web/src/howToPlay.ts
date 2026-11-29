/**
 * How to fight, in words.
 *
 * Presentation, not rules: this is the player-facing summary of
 * docs/07-combat.md, and the terminal keeps its own copy of the same text in
 * `mace/cli/howto.py`. The counter matrix is a pack's content, so nothing here
 * names a move type as though it were universal.
 */

export interface HowToSection {
  heading: string;
  text: string;
}

export const HOW_TO_PLAY: HowToSection[] = [
  {
    heading: "Read the tell",
    text: "Every foe shows its move before it lands. Read it, then pick the answer that beats it; each answer says what it beats, and “What beats what” has the whole table. Foes have habits. Notice them.",
  },
  {
    heading: "Mind the clock",
    text: "In a timed fight the bar drains. Too early is hesitant, too late is no answer at all. The sweet spot sits late, so hold your nerve. Tactical mode has no clock.",
  },
  {
    heading: "Stamina and wind",
    text: "Every answer costs stamina. Run low and answers marked “too tired” will fail. Recover catches your breath, but you take the blow.",
  },
  {
    heading: "When the enemy tires",
    text: "Foes spend stamina too. “Tiring” means it is flagging; “winded” means it stops to breathe instead of swinging. That is your opening: press the attack for a free hit, or catch your breath. No clock runs on it.",
  },
  {
    heading: "Range",
    text: "Your weapon only reaches so far. Step in or back off with the − and + buttons (or the keys) while you answer.",
  },
  {
    heading: "Fleeing",
    text: "Running is never free: it costs stamina, the fastest foe gets a chance to stop you, and a failed break hands it a free blow.",
  },
];
