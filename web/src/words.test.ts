import { expect, it } from "vitest";

import type { Underway } from "./protocol";
import { onTheRoad } from "./words";

const road: Underway = {
  route: "game:sand-road",
  from: "game:haverford",
  to: "game:qal-serith",
  walked: 1,
  ticks: 22,
  blockedAt: null,
  name: "The Long Sand",
  fromName: "Haverford",
  toName: "Qal-Serith",
  onRoad: true,
  stage: "setting-out",
};

it("says where a player is who has been stopped on the road", () => {
  expect(onTheRoad(road)).toBe("On the Long Sand, a little way out of Haverford");
  expect(onTheRoad({ ...road, stage: "midway" })).toBe("On the Long Sand, halfway to Qal-Serith");
  expect(onTheRoad({ ...road, stage: "nearly" })).toBe("On the Long Sand, nearly at Qal-Serith");
});

it("does not capitalise a road's article mid-sentence, and copes with no name", () => {
  expect(onTheRoad({ ...road, name: "Kings Road" })).toContain("On Kings Road,");
  expect(onTheRoad({ ...road, name: null })).toBe("On the road, a little way out of Haverford");
});
