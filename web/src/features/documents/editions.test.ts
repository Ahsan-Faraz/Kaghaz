import { expect, test } from "vitest";

import type { LawDocument } from "@/lib/api/client";

import { firstTaxYear, groupByLaw } from "./editions";

const law = (title: string, effective_from: string | null) =>
  ({ id: title, title, effective_from }) as LawDocument;

test("a tax year is named after the calendar year it ends in", () => {
  expect(firstTaxYear(law("A", "2026-07-01"))).toBe(2027);
  expect(firstTaxYear(law("A", "2026-06-30"))).toBe(2026);
  expect(firstTaxYear(law("A", null))).toBeNull();
});

test("editions of one law share a card, newest first", () => {
  const cards = groupByLaw([
    law("Synthetic Act, 1990 (updated up to 30.06.2023)", "2023-07-01"),
    law("Other Act, 2005", "2026-07-01"),
    law("Synthetic Act, 1990 (updated up to 30.06.2026)", "2026-07-01"),
  ]);
  expect(cards.map((c) => [c.name, c.editions.map(firstTaxYear)])).toEqual([
    ["Synthetic Act, 1990", [2027, 2024]],
    ["Other Act, 2005", [2027]],
  ]);
});
