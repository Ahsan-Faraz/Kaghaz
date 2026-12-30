import { expect, test } from "@playwright/test";

import { signIn } from "./setup";

const PAGES = [
  ["/", null],
  ["/how-it-works", null],
  ["/ask", "What do you want to know?"],
  ["/notices", "Your tax notices"],
  ["/tasks", null],
  ["/library", "Law library"],
  ["/judgments", null],
  ["/scores", "How often is it right?"],
  ["/mistakes", null],
  ["/admin", "Admin"],
  ["/admin/held-files", null],
  ["/admin/people", null],
  ["/admin/keys", null],
  ["/admin/activity", null],
] as const;

test("every page opens without an error and fits the screen", async ({ page }) => {
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(`${page.url()}: ${error.message}`));
  page.on("console", (message) => {
    if (message.type() === "error") problems.push(`${page.url()}: ${message.text()}`);
  });
  await signIn(page);
  problems.length = 0; // before signing in, "not signed in" is the right reply

  for (const [path, heading] of PAGES) {
    await page.goto(path);
    const title = heading ? { name: heading } : {};
    await expect(page.getByRole("heading", { level: 1, ...title })).toBeVisible();
    await expect(page.getByText("Checking your session")).toHaveCount(0);
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
    const sideways = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(sideways, `${path} scrolls sideways`).toBeLessThanOrEqual(0);
  }
  expect(problems).toEqual([]);
});

test("the disclaimer is on the question page", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("note")).toContainText("Not legal or tax advice");
});
