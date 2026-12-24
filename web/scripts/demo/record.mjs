// Records the real website, one scene at a time: node scripts/demo/record.mjs <out folder> [scene ...]
// Every scene checks what it shows and fails if the app answers differently. Uses installed Chrome.
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium, expect } from "@playwright/test";

const [out, ...only] = process.argv.slice(2);
if (!out) throw new Error("give an output folder");
const SITE = "http://localhost:3000";
const session = join(out, "session.json"); // cookies of a throwaway local account
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** What a scene can do; `say` sets the caption, `cut` hides a wait from the video. */
function tools(page, log) {
  const now = () => Date.now() / 1000;
  const t = {
    page,
    pause: (s) => sleep(s * 1000),
    say: (text) => log.captions.push({ at: now(), text }),
    async cut(wait) {
      await sleep(3000);
      const from = now();
      await wait();
      const to = now() - 0.4;
      if (to > from) log.cuts.push([from, to]);
    },
    async point(target) {
      await target.scrollIntoViewIfNeeded();
      const box = await target.boundingBox();
      const to = [box.x + Math.min(box.width / 2, 260), box.y + box.height / 2];
      const from = t.at ?? [900, 600];
      for (let i = 1; i <= 28; i++) {
        const e = 1 - (1 - i / 28) ** 3;
        await page.mouse.move(from[0] + (to[0] - from[0]) * e, from[1] + (to[1] - from[1]) * e);
        await sleep(14);
      }
      t.at = to;
      await sleep(250);
    },
    async click(target) {
      await t.point(target);
      await page.mouse.down();
      await sleep(90);
      await page.mouse.up();
    },
    async type(target, text) {
      await t.click(target);
      for (const letter of text) {
        await page.keyboard.insertText(letter);
        await sleep(32);
      }
    },
    async scroll(pixels, seconds) {
      const steps = Math.round(seconds * 40);
      for (let i = 0; i < steps; i++) {
        await page.mouse.wheel(0, pixels / steps);
        await sleep(25);
      }
    },
    button: (name) => page.getByRole("button", { name, exact: true }).first(),
    link: (name) => page.getByRole("link", { name, exact: true }).first(),
    /** Asks a question on the Ask page and waits for the text its answer must contain. */
    async ask(question, answer) {
      const before = await page.locator("article").count();
      await t.type(page.locator("#question"), question);
      await sleep(500);
      await t.click(t.button("Ask"));
      await t.cut(() =>
        expect(page.locator("article")).toHaveCount(before + 1, { timeout: 240_000 }),
      );
      await expect(page.locator("article").first()).toContainText(answer);
    },
    async source(number) {
      await t.click(
        number
          ? page.getByRole("button", { name: `Show source ${number}`, exact: true }).first()
          : page
              .locator("article")
              .first()
              .getByRole("button", { name: /Show source/ })
              .first(),
      );
      const drawn = () =>
        page.evaluate(() => {
          const c = document.querySelector("canvas");
          if (!c || c.width < 400) return false;
          const d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data;
          for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 0 && d[i] < 90) return true;
          return false;
        });
      await expect.poll(drawn, { timeout: 30_000 }).toBe(true);
    },
  };
  return t;
}

const SCENES = {
  async landing(t) {
    await t.page.goto(SITE);
    t.say("Kaghaz answers questions about Pakistan's tax law, and shows the page.");
    await t.pause(6.5);
    t.say("Ask in English, Urdu or Roman Urdu.");
    await t.click(t.button("English"));
    await t.pause(5);
    await t.click(t.button("اردو"));
    await t.pause(3.5);
    t.say("If the law doesn't cover it, Kaghaz should refuse, not guess.");
    await t.click(t.button("Not covered"));
    await t.pause(5);
  },
  async how(t) {
    await t.page.goto(`${SITE}/how-it-works`);
    t.say("Tax rates change every year. Kaghaz uses the law of the year you ask about.");
    await t.pause(1.5);
    await t.scroll(330, 1.5);
    await t.pause(4);
  },
  async account(t) {
    await t.page.goto(`${SITE}/sign-in`);
    t.say("Everything runs on your own computer, including your account.");
    await t.pause(1);
    await t.click(t.button("I don't have an account yet"));
    await t.type(t.page.getByLabel("Your name or business"), "Demo Traders");
    await t.type(t.page.getByLabel("Email"), `demo-${randomBytes(2).toString("hex")}@example.com`);
    await t.type(t.page.getByLabel(/^Password/), randomBytes(9).toString("base64url"));
    await t.click(t.button("Open account"));
    await t.page.waitForURL("**/ask");
    await t.pause(2);
  },
  async roman(t) {
    await t.page.goto(`${SITE}/ask`);
    t.say("A question in Roman Urdu: how long must sales tax records be kept?");
    await t.pause(1);
    await t.ask("Sales tax ka record kitne saal tak rakhna zaroori hai?", /6 saal/);
    t.say("Six years. Press the red number to see where that comes from.");
    await t.pause(3);
    await t.source();
    t.say("The official law opens with the exact lines highlighted.");
    await t.pause(6);
  },
  async years(t) {
    await t.page.goto(`${SITE}/ask`);
    t.say("Now the same question for two different tax years.");
    await t.pause(1);
    await t.ask("What is the advance tax on selling property in tax year 2024?", /3\s?%|three per/);
    t.say("Tax year 2024: 3%.");
    await t.pause(3.5);
    t.say("Tax year 2024: 3%. And in 2027?");
    await t.ask("What is the advance tax on selling property in tax year 2027?", /2\.75\s?%/);
    t.say("Tax year 2027: 2.75%. Each answer comes from the law of its own year.");
    await t.scroll(260, 1);
    await t.pause(5);
  },
  async urdu(t) {
    await t.page.goto(`${SITE}/ask`);
    t.say("The same works in Urdu: when does the tax year end?");
    await t.pause(1);
    await t.ask("ٹیکس سال کب ختم ہوتا ہے؟", /30 جون/);
    t.say("30 June, answered in Urdu.");
    await t.pause(2);
    await t.source();
    await t.pause(4);
  },
  async refuse(t) {
    await t.page.goto(`${SITE}/ask`);
    t.say("What about something tax law doesn't cover, such as the ID card fee?");
    await t.pause(1);
    await t.ask("NADRA se shanakhti card banwane ki fees kitni hai?", /No answer/);
    t.say("No answer. Kaghaz refuses instead of making one up.");
    await t.pause(5);
  },
  async mistake(t) {
    const { page } = t;
    await page.goto(`${SITE}/ask`);
    t.say("It still makes mistakes. Here it gives the wrong rate for a sportsperson.");
    await t.pause(1);
    await t.ask("Khilari ko contract ki payment par kitna tax kaata jata hai?", /10\s?%/);
    t.say("It says 10%. The law says 15%. So we report it.");
    await t.pause(3);
    await t.click(t.button("Wrong answer?"));
    await t.type(page.getByLabel(/What's wrong with it/), "The rate for sportspersons is 15%.");
    await t.click(t.button("Report answer"));
    await expect(page.getByText("Reported.")).toBeVisible();
    await t.pause(1.5);
    t.say("A reviewer enters the right answer and the words of the law that prove it.");
    await t.click(t.link("Mistakes"));
    await t.pause(1);
    await t.click(page.getByRole("link", { name: /Khilari/ }).first());
    await t.type(page.getByLabel("The right answer"), "15% of the gross amount");
    await t.type(
      page.getByLabel(/The words in the law/),
      "15% of the gross amount payable in case of sportspersons",
    );
    await t.click(t.button("Find what failed"));
    await expect(page.getByText("Kaghaz thinks:")).toBeVisible({ timeout: 30_000 });
    t.say("Kaghaz works out what went wrong. A person makes the final decision.");
    await t.point(page.getByText("What failed? You decide."));
    await t.pause(4.5);
    await t.click(page.getByRole("checkbox"));
    await t.click(t.button("Confirm mistake"));
    await expect(page.getByText("Confirmed mistake")).toBeVisible();
    t.say("Now it can be saved as a test, so once it's fixed it stays fixed.");
    await t.point(t.button("Save test case"));
    await t.pause(4);
  },
  async library(t) {
    const { page } = t;
    await page.goto(`${SITE}/library`);
    t.say("The law library: 15 official documents, with older editions kept.");
    await expect(page.getByText(/editions\. Newest/).first()).toBeVisible();
    await t.pause(3);
    await t.click(page.getByRole("link", { name: "Income Tax Ordinance, 2001, tax year 2024" }));
    await t.cut(() =>
      expect
        .poll(() => page.evaluate(() => (document.querySelector("canvas")?.width ?? 0) > 400), {
          timeout: 30_000,
        })
        .toBe(true),
    );
    await t.pause(3.5);
  },
  async scores(t) {
    await t.page.goto(`${SITE}/scores`);
    t.say("Every score comes from a measured test, including the failures.");
    await t.pause(3);
    await t.scroll(420, 2.5);
    await t.pause(4);
  },
};

const CURSOR = `<svg xmlns="http://www.w3.org/2000/svg" width="26" height="30" viewBox="0 0 26 30"><path d="M2 2v22l6-5 4 9 5-2-4-9h8z" fill="#161a3d" stroke="#fff" stroke-width="2"/></svg>`;

mkdirSync(out, { recursive: true });
// The camera records real pixels only when the whole browser is scaled, not one emulated page.
const browser = await chromium.launch({
  channel: "chrome",
  args: ["--force-device-scale-factor=1.5", "--window-size=1298,736", "--hide-scrollbars"],
});
for (const name of only.length ? only : Object.keys(SCENES)) {
  const folder = join(out, name);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder);
  const context = await browser.newContext({
    viewport: null,
    ...(existsSync(session) && !["landing", "how", "account"].includes(name)
      ? { storageState: session }
      : {}),
  });
  await context.addInitScript((svg) => {
    const show = () => {
      const cursor = document.createElement("div");
      cursor.innerHTML = svg;
      cursor.style.cssText = "position:fixed;left:-50px;top:0;z-index:99999;pointer-events:none";
      document.documentElement.append(cursor);
      // Scrollbars are hidden, so no space is kept for them.
      document.documentElement.style.scrollbarGutter = "auto";
      addEventListener("mousemove", (e) => {
        cursor.style.left = `${e.clientX - 2}px`;
        cursor.style.top = `${e.clientY - 2}px`;
      });
      addEventListener("mousedown", () => (cursor.style.transform = "scale(.8)"));
      addEventListener("mouseup", () => (cursor.style.transform = ""));
    };
    if (document.documentElement) show();
    else addEventListener("DOMContentLoaded", show);
  }, CURSOR);
  const page = await context.newPage();
  // Warm up before the camera runs. Leaving earlier would lose the renewed login.
  await page.goto(`${SITE}/scores`);
  const member = !["landing", "how", "account"].includes(name);
  await page
    .getByText(member ? "Sign out" : "Sign in", { exact: true })
    .first()
    .waitFor();
  const [width, height] = await page.evaluate(() => [innerWidth, innerHeight]);
  if (width !== 1280 || height !== 640) console.log(`window is ${width}x${height}`);
  const log = { frames: [], captions: [], cuts: [] };
  const camera = await context.newCDPSession(page);
  camera.on("Page.screencastFrame", async ({ data, metadata, sessionId }) => {
    const file = `${String(log.frames.length).padStart(5, "0")}.jpg`;
    log.frames.push({ at: metadata.timestamp, file });
    writeFileSync(join(folder, file), Buffer.from(data, "base64"));
    await camera.send("Page.screencastFrameAck", { sessionId }).catch(() => {});
  });
  await camera.send("Page.startScreencast", {
    format: "jpeg",
    quality: 92,
    maxWidth: 1920,
    maxHeight: 960,
  });
  const started = Date.now();
  try {
    await SCENES[name](tools(page, log));
    log.end = Date.now() / 1000;
    writeFileSync(join(folder, "scene.json"), JSON.stringify(log));
    await page.screenshot({ path: join(folder, "last.png") });
    if (!["landing", "how"].includes(name)) await context.storageState({ path: session });
    console.log(
      `ok   ${name}: ${log.frames.length} frames, ${Math.round((Date.now() - started) / 1000)}s`,
    );
  } catch (error) {
    await page.screenshot({ path: join(folder, "failed.png") });
    console.log(`FAIL ${name}: ${String(error).slice(0, 700)}`);
    process.exitCode = 1;
  }
  await context.close();
}
await browser.close();
