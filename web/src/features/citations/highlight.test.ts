import { expect, test } from "vitest";

import { marksOnPage, place } from "./highlight";

test("marks only the lines of the page shown, as shares of its size", () => {
  const boxes = [
    { page: 2, bbox: [100, 200, 300, 220] as [number, number, number, number] },
    { page: 3, bbox: [0, 0, 1, 1] as [number, number, number, number] },
  ];
  expect(marksOnPage(boxes, 2, { width: 500, height: 1000 })).toEqual([
    { left: "20%", top: "20%", width: "40%", height: "2%" },
  ]);
});

test("names the most exact place", () => {
  expect(place("Some Act > Part IV > Section 9(1): Levy\ntext > more")).toBe("Section 9(1): Levy");
});
