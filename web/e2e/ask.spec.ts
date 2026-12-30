import { expect, test } from "@playwright/test";

import { ask, signIn } from "./setup";

test("a new person opens an account, asks a question and signs out", async ({ page }) => {
  await page.goto("/ask");
  await page.getByRole("link", { name: "Sign in or open an account" }).click();
  await page.getByRole("button", { name: "I don't have an account yet" }).click();
  await page.getByLabel("Your name or business").fill("Made-up Shop");
  await page.getByLabel("Email").fill(`new-${Date.now()}@example.com`);
  await page.getByLabel("Password, at least 12 characters").fill("made-up-browser-test");
  await page.getByRole("button", { name: "Open account" }).click();

  const answer = await ask(page, "What is the levy rate in tax year 2026?");
  await expect(answer).toContainText("The levy rate is nine percent.");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: /^Sign in to/ })).toBeVisible();
});

test("a wrong password is refused in plain words", async ({ page }) => {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill("nobody@example.com");
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();

  await expect(page.getByText("That email and password don't match.")).toBeVisible();
});

test("a citation opens the printed page with the cited line marked", async ({ page }) => {
  await signIn(page);
  const answer = await ask(page, "What is the levy rate in tax year 2026?");
  await expect(answer.getByText("Tax year 2026", { exact: true })).toBeVisible();
  await expect(answer).toContainText("This rule was changed by Finance Act, 2026");

  await answer.getByRole("button", { name: /1/ }).first().click();

  const source = page.getByRole("region", { name: "Source 1" });
  await expect(source).toContainText("Synthetic Levy Act, 1990 (up to 2025), page 1");
  await expect(source.locator("canvas")).toBeVisible();
  const mark = source.locator("span.bg-marker");
  await expect(mark).toHaveCount(1);
  expect((await mark.boundingBox())!.width).toBeGreaterThan(50);

  await source.getByRole("link", { name: "Read the whole document" }).click();
  await expect(page).toHaveURL(/\/library\/.+page=1/);
  await expect(page.locator("canvas").first()).toBeVisible();
});

test("the same question without a year uses the newest law and says so", async ({ page }) => {
  await signIn(page);
  const answer = await ask(page, "What is the levy rate?");

  await expect(answer).toContainText("The levy rate is four percent.");
  await expect(answer).toContainText("You didn't name a tax year");
});

test("a question the law does not cover is refused", async ({ page }) => {
  await signIn(page);
  const answer = await ask(page, "How long are records kept in tax year 2026?");

  await expect(answer.getByText("No answer")).toBeVisible();
  await expect(answer).toContainText("The passages found don't answer this question.");
});

test("a salary question asks for the missing fact before it gives a figure", async ({ page }) => {
  await signIn(page);
  const answer = await ask(page, "My salary is 200,000 a month. How much tax?");
  await expect(answer).toContainText("Does this salary include a medical allowance?");
  await expect(answer).not.toContainText("156,000");

  await answer.getByRole("button", { name: "No", exact: true }).click();

  await expect(answer).toContainText("is Rs. 156,000");
});

test("a wrong answer is reported and waits for the admin", async ({ page }) => {
  await signIn(page);
  const answer = await ask(page, "Which levy rate applies in tax year 2026?");
  await answer.getByRole("button", { name: "Wrong answer?" }).click();
  await answer.getByRole("button", { name: "Report answer" }).click();
  await expect(answer).toContainText("Reported.");

  await page.getByRole("link", { name: "Admin" }).click();
  await page.getByRole("link", { name: "Reported mistakes" }).click();

  await expect(page.getByText("Which levy rate applies in tax year 2026?")).toBeVisible();
});
