import { basename } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, test, type Page } from "@playwright/test";

export const WEB_URL = "http://localhost:3100";
export const API_URL = "http://localhost:8100";
/** Written by the test server when it starts. */
export const NOTICE_PDF = fileURLToPath(new URL("./.generated/notice.pdf", import.meta.url));

// Made-up accounts on a throwaway database that is deleted after the run. One per test file,
// because Kaghaz limits how often an account can sign in.
const PASSWORD = "made-up-browser-test";
const email = (file: string) => `${basename(file, ".spec.ts")}@example.com`;

/** Opens the accounts once, before any test. */
export default async function openAccounts() {
  for (const file of ["ask", "notices", "pages"]) {
    const response = await fetch(`${API_URL}/api/v1/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant_name: "Made-up Traders",
        email: email(file),
        password: PASSWORD,
      }),
    });
    if (!response.ok) throw new Error(`account for ${file}: ${response.status}`);
  }
}

/** Signs in through the form with the account of the test file. */
export async function signIn(page: Page) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(email(test.info().file));
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "What do you want to know?" })).toBeVisible();
}

export async function ask(page: Page, question: string) {
  await page.getByLabel(/Your question/).fill(question);
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  return page.getByRole("article").filter({ hasText: question });
}
