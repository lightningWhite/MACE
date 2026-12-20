/**
 * How to play, in words.
 *
 * Presentation, not rules: a player-facing summary of the design docs
 * (docs/05 for weather, exposure, rest, hunger and thirst; docs/07 for the
 * fight; docs/10 for the screens; docs/15 for the Workbench). It is grouped in
 * chapters that open and close, so a phone shows one at a time.
 *
 * It describes what every game *may* have, and says so where a game decides
 * (hunger, the Workbench, resting until morning): the words never promise a
 * rule a pack has turned off. The counter matrix is a pack's content, so
 * nothing here names a move type as though it were universal.
 *
 * The terminal keeps its own copy of the fight chapter in `mace/cli/howto.py`;
 * the other chapters are about this client's screens and have no terminal twin.
 */

export interface HowToSection {
  heading: string;
  text: string;
}

export interface HowToChapter {
  /** A stable name, for opening the sheet at a chapter ("fight"). */
  id: string;
  heading: string;
  sections: HowToSection[];
}

/** The fight, in a few words: the chapter a fight's Help button opens at. */
export const HOW_TO_PLAY: HowToSection[] = [
  {
    heading: "Read the tell",
    text: "Every foe shows its move before it lands. Read it, then pick the answer that beats it; each answer says what it beats, and “What beats what” has the whole table. Foes have habits. Notice them.",
  },
  {
    heading: "Mind the clock",
    text: "In a timed fight the bar drains. Too early is hesitant, too late is no answer at all. The sweet spot sits late, so hold your nerve. Untimed fights have no clock.",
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

export const HOW_TO_PLAY_CHAPTERS: HowToChapter[] = [
  {
    id: "start",
    heading: "Getting started",
    sections: [
      {
        heading: "The story",
        text: "Read, then tap what you want to do. The choices under the story are what you can do here and the ways out of here. Time passes as you act: a walk, a search or a night's sleep all take time, and the world goes on while they do.",
      },
      {
        heading: "The bar at the top",
        text: "The day, the time of day, where you are, the sky and the temperature (tap the temperature to switch °F and °C). Under it, your hitpoints and stamina. Hitpoints at nothing is the end; stamina is what effort costs, and rest gets it back.",
      },
      {
        heading: "Saving",
        text: "Your game is kept on this device as you play, one for each game. Come back to the game list and it says where you are; pick it up from there.",
      },
    ],
  },
  {
    id: "pages",
    heading: "The pages",
    sections: [
      {
        heading: "Along the bottom",
        text: "Story is where you play. The rest open over it, and “Back to the story” (or Story) closes them. Map: where you know of, and how to get there. Character: how you are, what is affecting you and what you have on. Pack: what you carry, and what you can do with it. Journal: what you are trying to do. Bench: making things, in games that have it. Settings: how the game plays.",
      },
      {
        heading: "The journal",
        text: "Every task you have taken on, by name, with a few lines on what to do next: where to go, what to look for, what you might need. When a task moves on, the story says “Journal:” and the entry changes to the next step; finished and failed tasks stay in the list, marked. Stuck? Read the journal first. It is the game's own hint, and it is often more exact than it looks: a place, a time of day, a thing to find.",
      },
      {
        heading: "Settings",
        text: "Text size. How fights play: Timed (answer before the clock runs out), Untimed (the same fight with no clock), or Watch it play out (the game fights for you, and can lose). Speed widens or narrows a timed fight's window. In games with a Workbench, how much help it gives.",
      },
    ],
  },
  {
    id: "map",
    heading: "Finding your way",
    sections: [
      {
        heading: "The map",
        text: "Places you know of, and the roads between them. The solid dot is where you are. A place one road away can be tapped to set out for it, the same as its choice on the Story page. The map stays open, with where you arrived above it, so you can take the next road; it goes back to the story only when something on the way needs you. Longer roads take longer. Places fill in as you learn them, and new ones appear as you hear of them.",
      },
      {
        heading: "Moving the map",
        text: "Drag to look around; pinch, or use + and −, to zoom; “Reset view” puts it back. Each region is shaded with the sky you last saw there, and higher ground is drawn darker.",
      },
      {
        heading: "On the road",
        text: "A journey can be interrupted by something on the way. When it is, you are out on the road, not back where you started: Go on, or Turn back.",
      },
    ],
  },
  {
    id: "weather",
    heading: "Weather and the day",
    sections: [
      {
        heading: "The sky moves",
        text: "Weather comes and goes over hours, region by region, and the bar at the top always says what it is doing where you are. Rain, wind and night bring the cold; storms slow you on the road, and the worst can close it until they pass.",
      },
      {
        heading: "Day and night",
        text: "Dawn, day, dusk and night come round every day, and the seasons shift them. Night is darker and colder, and some things only happen at one time of day. Watch the clock, and plan to be somewhere safe when the light goes.",
      },
      {
        heading: "Shelter",
        text: "Indoors, under a roof, or beside a fire, the weather does far less to you. Waiting out a storm costs time, and pushing on through it costs something else. Neither is always right.",
      },
    ],
  },
  {
    id: "harm",
    heading: "What can hurt you",
    sections: [
      {
        heading: "Exposure",
        text: "Out in the open, cold, wet and wind wear you down; it builds slowly, then starts to cost hitpoints. The mark at the top shows it: a shield when you are sheltered, a thermometer when you are exposed, a warning when it is hurting you. Tap it to see what is doing it and what is keeping it off. A fire, a roof and clothing all help.",
      },
      {
        heading: "Hunger and thirst",
        text: "In games that have them, they rise as time passes. Hungry or parched, your stamina will not fill past half. Starving or dying of thirst, it is gone, and you lose hitpoints: quickly at first, then more slowly once you are low, which gives you a last chance to find food or water. It can kill. A fork or a drop at the top marks it; tap it to open your Pack, which says what you have to eat or drink.",
      },
      {
        heading: "Resting",
        text: "In games that offer “Rest until morning”, it comes up at dusk and at night. A whole night's sleep brings back hitpoints and stamina, but only if nothing wakes you: the fire burning low, the weather turning, something coming, hunger or thirst. Eat, drink and keep the fire going before you sleep.",
      },
      {
        heading: "Fights",
        text: "Foes hurt too. See “Fighting” below.",
      },
    ],
  },
  {
    id: "pack",
    heading: "Your pack",
    sections: [
      {
        heading: "Using things",
        text: "Everything you carry is in the Pack, with a button for what it can do: Eat, Drink, Read, Check the watch, whatever it is. Things to wear say Wear, weapons say Wield, and what you have on is listed under “Worn and wielded” with Take off. Clothing keeps the weather off; a better weapon changes a fight. The Pack stays open after you use something and says what happened, so you can eat or drink again without leaving it.",
      },
      {
        heading: "Character",
        text: "How you are: your hitpoints and stamina, how exposed you are and why, hunger and thirst if the game has them, and what you are wearing and wielding.",
      },
    ],
  },
  {
    id: "bench",
    heading: "Building things",
    sections: [
      {
        heading: "The Bench",
        text: "In games that have it, things are made by trying. Pick what to use (it turns amber), then tap the On box and pick what to use it on (hatched blue), and Try it. The line above Try reads your attempt as a sentence. Nobody hands you a recipe: “use the knife and the flint on the tinder” is the kind of thing you work out.",
      },
      {
        heading: "When it doesn't work",
        text: "A near miss says what is off: something missing, something extra, the wrong way round. Read it; it is the hint. Some things only work at the right moment: a fire wants dry weather or a roof. A faint ✦ marks things that might go with what you have picked. A nudge, not a promise.",
      },
      {
        heading: "Think, and Know-how",
        text: "Think costs a few minutes and tells you how many things you could still make from what is at hand; think again and it points at one, leaning toward what your journal needs. Know-how lists what you have learned to make, and can make it again in one tap. The ? on the Bench shows how it works.",
      },
    ],
  },
  {
    id: "fight",
    heading: "Fighting",
    sections: [
      {
        heading: "Who you face",
        text: "A fight opens with what you are up against and what it carries; tap “Face it” when you are ready. From the second exchange that folds to one line, and a tap opens it again.",
      },
      ...HOW_TO_PLAY,
    ],
  },
];
