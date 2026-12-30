import { expect, test } from "@playwright/test";

import { NOTICE_PDF, signIn } from "./setup";

test("an uploaded notice shows its deadline and amount", async ({ page }) => {
  await signIn(page);
  await page.getByRole("link", { name: "Notices" }).click();
  await page.getByLabel("The notice, as a PDF").setInputFiles(NOTICE_PDF);
  await page.getByLabel("Name for your list (optional)").fill("Made-up recovery notice");
  await page.getByRole("button", { name: "Add notice" }).click();

  await page.getByRole("link", { name: "Made-up recovery notice" }).click({ timeout: 30_000 });

  await expect(page.getByRole("heading", { name: "Recovery of tax" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Deadline" })).toContainText(/20 June 2026/);
  await expect(page.getByText("Rs 250,000", { exact: true })).toBeVisible();
  // The model only saw [NAME_1]; the owner reads the real name.
  await expect(page.getByText("Testa Personova must pay")).toBeVisible();
});
