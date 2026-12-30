// Takes the pictures of the README from the running app: node scripts/screenshots.mjs <notice.pdf>
// Use a made-up notice only. Fails if the app answers differently. Uses installed Chrome.
import { randomBytes } from "node:crypto";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium, expect } from "@playwright/test";

const [notice] = process.argv.slice(2);
if (!notice) throw new Error("give a made-up notice as a PDF");
const out = fileURLToPath(new URL("../../docs/images/", import.meta.url));
mkdirSync(out, { recursive: true });
const patient = { timeout: 240_000 }; // the local model is slow

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({
  baseURL: "http://localhost:3000",
  viewport: { width: 1360, height: 850 },
});
const save = async (name) => {
  await page.waitForTimeout(1500); // fonts, the printed page and the marker
  await page.screenshot({ path: `${out}${name}.png` });
  console.log(`saved ${name}`);
};

try {
  await page.goto("/");
  await page.waitForTimeout(6000); // the typewriter finishes its line
  await save("landing");

  // A throwaway account in the local database; its password is not kept.
  await page.goto("/sign-in");
  await page.getByRole("button", { name: "I don't have an account yet" }).click();
  await page.getByLabel("Your name or business").fill("Made-up Traders");
  await page.getByLabel("Email").fill(`pictures-${randomBytes(4).toString("hex")}@example.com`);
  await page
    .getByLabel("Password, at least 12 characters")
    .fill(randomBytes(18).toString("base64url"));
  await page.getByRole("button", { name: "Open account" }).click();
  await expect(page.getByRole("heading", { name: "What do you want to know?" })).toBeVisible();

  await page.getByRole("link", { name: "Notices" }).click();
  await page.getByLabel("The notice, as a PDF").setInputFiles(notice);
  await page.getByLabel("Name for your list (optional)").fill("Made-up recovery notice");
  await page.getByRole("button", { name: "Add notice" }).click();
  await page.getByRole("link", { name: "Made-up recovery notice" }).click(patient);
  await expect(page.getByRole("region", { name: "Deadline" })).toBeVisible(patient);
  await save("notice");

  await page.goto("/ask");
  const question = "What was the advance tax rate on buying property in tax year 2024?";
  await page.getByLabel(/Your question/).fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  const answer = page.getByRole("article").filter({ hasText: question });
  await expect(answer).toContainText("3%", patient);
  await answer
    .getByRole("button", { name: /Show source/ })
    .first()
    .click();
  const source = page.getByRole("region", { name: /^Source/ });
  await expect(source.locator("canvas")).toBeVisible();
  // The passage starts with a heading at the bottom of a page; the rate is on the next one.
  await source.getByRole("button", { name: "Next cited page" }).click();
  await expect(source.locator("canvas")).toBeVisible();
  await expect(source.locator("span.bg-marker").first()).toBeVisible();
  await answer.evaluate((card) => card.scrollIntoView({ block: "start" }));
  await page.mouse.wheel(0, -40);
  await save("answer");
} catch (error) {
  await page.screenshot({ path: `${process.env.TEMP}/kaghaz-picture-failed.png` });
  throw error;
} finally {
  await browser.close();
}
