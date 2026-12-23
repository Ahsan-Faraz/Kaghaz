import { expect, test } from "vitest";

import { ROWS, struckKey } from "./keys";

test("every key has one letter in each alphabet", () => {
  const keys = ROWS.flat();
  expect(keys.every((k) => k.en.length === 1 && k.ur.length === 1 && k.en !== k.ur)).toBe(true);
  expect(new Set(keys.map((k) => k.ur)).size).toBe(keys.length);
});

test.each([
  ["Q", "q"],
  ["ق", "q"],
  ["؟", "?"],
  ["7", null],
])("%s strikes key %s", (typed, key) => {
  expect(struckKey(typed!)).toBe(key);
});
