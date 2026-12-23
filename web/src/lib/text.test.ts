import { expect, test } from "vitest";

import { textLanguage } from "./text";

test("Urdu script is shown right to left, Roman Urdu is not", () => {
  expect(textLanguage("ٹیکس سال 2027")).toEqual({ lang: "ur", dir: "rtl" });
  expect(textLanguage("plot par kitna tax hai?")).toEqual({ dir: "ltr" });
});
