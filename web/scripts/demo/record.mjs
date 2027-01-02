// Records the real website, one scene at a time: node scripts/demo/record.mjs <out folder> [scene ...]
// Every scene checks what it shows and fails if the app answers differently. Uses installed Chrome.
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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

/** Opens a made-up account in the local database; its password is never shown or kept. */
async function register(t, firm) {
  await t.page.goto(`${SITE}/sign-in`);
  await t.pause(1);
  await t.click(t.button("I don't have an account yet"));
  await t.type(t.page.getByLabel("Your name or business"), firm);
  await t.type(t.page.getByLabel("Email"), `demo-${randomBytes(2).toString("hex")}@example.com`);
  await t.type(t.page.getByLabel(/^Password/), randomBytes(9).toString("base64url"));
  await t.click(t.button("Open account"));
  await t.page.waitForURL("**/ask");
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
    t.say("Everything runs on your own computer, including your account.");
    await register(t, "Demo Traders");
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
    t.say("It still makes mistakes. Here it refuses a question the law does answer.");
    await t.pause(1);
    await t.ask("Khilari ko contract ki payment par kitna tax kaata jata hai?", /No answer/);
    t.say("It says no answer. The law says 15%. So we report it.");
    await t.pause(3);
    await t.click(t.button("Wrong answer?"));
    await t.type(
      page.getByLabel(/What's wrong with it/),
      "The law does say it: 15% for sportspersons.",
    );
    await t.click(t.button("Report answer"));
    await expect(page.getByText("Reported.")).toBeVisible();
    await t.pause(1.5);
    t.say("A reviewer enters the right answer and the words of the law that prove it.");
    await t.click(t.link("Admin"));
    await t.pause(1);
    await t.click(t.link("Reported mistakes"));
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
  async salary(t) {
    const { page } = t;
    await page.goto(`${SITE}/ask`);
    await t.pause(1);
    await t.ask("My salary is 200,000 a month. How much tax?", /medical allowance/);
    await t.pause(3);
    // Each reply brings the next question, until there is a figure.
    for (let i = 0; i < 4 && (await page.getByText("One question first").count()); i++) {
      const asked = await page.locator("article").first().innerText();
      await t.click(t.button("No"));
      await t.cut(() =>
        expect
          .poll(() => page.locator("article").first().innerText(), { timeout: 240_000 })
          .not.toBe(asked),
      );
      await t.pause(2.5);
    }
    await expect(page.locator("article").first()).toContainText(/Rs/);
    await t.pause(4);
  },
  async ruling(t) {
    await t.page.goto(`${SITE}/ask`);
    await t.pause(1);
    await t.ask(
      "Do I have to pay tax on deemed income from my house under section 7E?",
      /struck down section 7E/,
    );
    await t.pause(6);
  },
  async notice(t) {
    const { page } = t;
    await page.goto(`${SITE}/notices`);
    await t.pause(1.5);
    await t.point(page.getByLabel("The notice, as a PDF"));
    await page.getByLabel("The notice, as a PDF").setInputFiles(join(out, "notice.pdf"));
    await t.type(page.getByLabel("Name for your list (optional)"), "Recovery notice");
    await t.point(page.getByText("Only your firm can open it."));
    await t.pause(3);
    await t.click(t.button("Add notice"));
    const open = page.getByRole("link", { name: "Recovery notice", exact: true });
    await t.cut(() => expect(open).toBeVisible({ timeout: 300_000 }));
    await t.pause(2.5);
    await t.click(open);
    await expect(page.getByRole("region", { name: "Deadline" })).toContainText("20 January 2027");
    await expect(page.getByText("Rs 250,000", { exact: true })).toBeVisible();
    await t.pause(4);
    await t.scroll(520, 2.5);
    await t.pause(4);
    await t.source();
    await t.pause(5);
    await page.getByRole("button", { name: /close/i }).first().click();
    await t.click(t.button("Draft a reply"));
    await expect(page.getByRole("heading", { name: "Your reply" })).toBeVisible({
      timeout: 240_000,
    });
    await page.getByRole("heading", { name: "Your reply" }).scrollIntoViewIfNeeded();
    await t.pause(1);
    await t.scroll(420, 2);
    await t.pause(4);
  },
  async urduNotice(t) {
    const { page } = t;
    await page.goto(`${SITE}/notices`);
    await t.click(page.getByRole("link", { name: "Recovery notice", exact: true }));
    const again = t.button("Read the notice again");
    await expect(again).toBeVisible();
    await t.point(page.getByLabel("Explain it in"));
    await page.getByLabel("Explain it in").selectOption("ur");
    await t.pause(1);
    await t.click(again);
    await expect(page.getByText("Reading your notice…")).toBeVisible({ timeout: 30_000 });
    await t.cut(() =>
      expect(page.getByRole("region", { name: "Deadline" })).toBeVisible({ timeout: 300_000 }),
    );
    await page.getByRole("heading", { name: "What it means" }).scrollIntoViewIfNeeded();
    await t.scroll(260, 1);
    await expect(page.locator("article [lang=ur]").first()).toBeVisible();
    await t.pause(5);
  },
  async planted(t) {
    const { page } = t;
    await page.goto(`${SITE}/notices`);
    await t.pause(1);
    await page.getByLabel("The notice, as a PDF").setInputFiles(join(out, "planted.pdf"));
    await t.type(page.getByLabel("Name for your list (optional)"), "Information notice");
    await t.click(t.button("Add notice"));
    const held = page.getByText(/^Held, because/);
    await t.cut(() => expect(held).toBeVisible({ timeout: 180_000 }));
    await t.point(held);
    await t.pause(4);
    await t.click(t.link("Admin"));
    await expect(page.getByText("1 waiting")).toBeVisible();
    await t.pause(2);
    await t.click(t.link("Held files"));
    await t.pause(4);
    await t.click(page.getByRole("button", { name: "See page 1" }).first());
    await expect(page.locator("canvas")).toBeVisible();
    await t.pause(5);
    await t.click(t.button("Reject it"));
    await t.pause(2);
    await t.click(t.button("Yes, reject it"));
    await expect(page.getByText(/was rejected/)).toBeVisible();
    await t.pause(3);
  },
  /** Another firm opens the first firm's notice by its address. */
  async rival(t) {
    const { page } = t;
    const address = JSON.parse(readFileSync(join(out, "notice.json"), "utf8")).url;
    await register(t, "Another Firm");
    await t.click(t.link("Notices"));
    await expect(page.getByText("There are no notices here yet.")).toBeVisible();
    await t.pause(3);
    await page.goto(address);
    await expect(page.getByRole("alert").first()).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText("250,000")).toHaveCount(0);
    await t.pause(5);
  },
  async task(t) {
    const { page } = t;
    await page.goto(`${SITE}/tasks`);
    await t.pause(2);
    await t.point(page.locator("#task-notice"));
    await page.locator("#task-notice").selectOption({ label: "Recovery notice" });
    await t.pause(1);
    await t.click(t.button("Explain what the law says about this notice, and draft a reply."));
    await t.pause(1.5);
    await t.click(t.button("Start the task"));
    await page.waitForURL(/tasks\/.+/);
    const yes = t.button("Yes, draft it");
    await t.cut(() => expect(yes).toBeVisible({ timeout: 300_000 }));
    await t.point(yes);
    await t.pause(5);
    await t.click(yes);
    await t.cut(() =>
      expect(page.getByRole("heading", { name: "Your reply" })).toBeVisible({ timeout: 300_000 }),
    );
    await t.pause(2);
    await t.scroll(450, 2.5);
    await t.pause(4);
  },
  async judgments(t) {
    const { page } = t;
    await page.goto(`${SITE}/judgments`);
    await t.pause(1.5);
    await t.type(
      page.getByLabel("What is the case about?"),
      "bank account attached before the first appeal was decided",
    );
    await t.click(t.button("Search"));
    await expect(page.getByText("Best matches first")).toBeVisible({ timeout: 60_000 });
    await t.scroll(380, 1.5);
    await t.pause(3);
    await t.click(page.getByRole("button", { name: /see it on the page/ }).first());
    await expect(page.locator("canvas")).toBeVisible({ timeout: 30_000 });
    await expect(page.locator("span.bg-marker").first()).toBeVisible();
    await t.pause(5);
  },
  async caseFile(t) {
    const { page } = t;
    await page.goto(`${SITE}/judgments`);
    await t.click(page.getByText("Add a case file of your own"));
    await t.pause(1);
    await page.getByLabel("PDF file").setInputFiles(join(out, "case.pdf"));
    await t.type(page.getByLabel("Name of the case (optional)"), "Made-up case: Test Star Traders");
    await t.click(t.button("Add case file"));
    await expect(page.getByText(/waiting to be read|reading page|making it/)).toBeVisible();
    await t.cut(() =>
      expect(page.getByText(/waiting to be read|reading page|making it/)).toHaveCount(0, {
        timeout: 240_000,
      }),
    );
    await page.getByLabel("Whose cases").selectOption("own");
    await t.click(t.button("Search"));
    const mine = page.getByText("Your firm's case file");
    await expect(mine).toBeVisible({ timeout: 30_000 });
    await t.point(mine);
    await t.pause(5);
  },
  async people(t) {
    const { page } = t;
    await page.goto(`${SITE}/admin`);
    await t.pause(3);
    await t.click(t.link("People"));
    await t.type(
      page.getByLabel("Their email"),
      `colleague-${randomBytes(2).toString("hex")}@example.com`,
    );
    await t.click(page.getByRole("radio", { name: /^Consultant/ }));
    await t.pause(3);
    await t.click(t.button("Add to the firm"));
    await expect(page.getByText(/can sign in now/)).toBeVisible();
    await t.pause(3.5);
    await t.click(t.button("I've saved it"));
    await t.click(t.button("Turn off the account"));
    await t.pause(2.5);
    await t.click(t.button("Yes, turn it off"));
    await expect(page.getByText(/Account turned off/)).toBeVisible();
    await t.pause(3);
  },
  async keys(t) {
    const { page } = t;
    await page.goto(`${SITE}/admin/keys`);
    await t.type(page.getByLabel("Where will you use it?"), "Claude Desktop, office laptop");
    await page.getByLabel("It stops working after").selectOption("30");
    await t.point(page.getByText("Let it read our notices too"));
    await t.pause(3.5);
    await t.click(t.button("Make the key"));
    await expect(page.getByText(/^Your key/)).toBeVisible();
    await t.pause(3.5);
    await t.click(t.button("I've saved it"));
    await t.click(t.button("Cancel the key"));
    await t.pause(2);
    await t.click(t.button("Yes, cancel it"));
    await expect(page.getByText(/^Cancelled on/)).toBeVisible();
    await t.pause(3);
  },
  async activity(t) {
    await t.page.goto(`${SITE}/admin/activity`);
    await expect(t.page.getByText("Rejected a held file")).toBeVisible();
    await t.pause(4);
    await t.scroll(500, 3);
    await t.pause(3);
  },
  /** The public repository, as anyone sees it without an account. */
  async github(t) {
    const { page } = t;
    await page.goto("https://github.com/Ahsan-Faraz/Kaghaz");
    await t.pause(4);
    await t.scroll(900, 4);
    await t.pause(3);
    await page.goto("https://github.com/Ahsan-Faraz/Kaghaz/blob/main/LICENSE");
    await t.pause(4);
    await page.goto("https://github.com/Ahsan-Faraz/Kaghaz/actions");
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

/** Scenes without the demo account. */
const GUESTS = ["landing", "how", "account", "rival", "github"];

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
    ...(existsSync(session) && !GUESTS.includes(name) ? { storageState: session } : {}),
  });
  await context.addInitScript((svg) => {
    const show = () => {
      const cursor = document.createElement("div");
      cursor.innerHTML = svg;
      cursor.style.cssText = "position:fixed;left:-50px;top:0;z-index:99999;pointer-events:none";
      document.documentElement.append(cursor);
      // A new password or key is on screen for a moment: never film it.
      const hide = document.createElement("style");
      hide.textContent = ".select-all{filter:blur(12px)}";
      document.documentElement.append(hide);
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
  const member = !GUESTS.includes(name);
  await page
    .getByText(member ? "Sign out" : "Sign in", { exact: true })
    .first()
    .waitFor();
  const [width, height] = await page.evaluate(() => [innerWidth, innerHeight]);
  if (width !== 1280 || height !== 640) console.log(`window is ${width}x${height}`);
  const log = { frames: [], captions: [], cuts: [], start: 0 };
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
  log.start = started / 1000;
  try {
    await SCENES[name](tools(page, log));
    log.end = Date.now() / 1000;
    writeFileSync(join(folder, "scene.json"), JSON.stringify(log));
    await page.screenshot({ path: join(folder, "last.png") });
    // Other scenes open this notice by its address.
    if (name === "notice")
      writeFileSync(join(out, "notice.json"), JSON.stringify({ url: page.url() }));
    console.log(
      `ok   ${name}: ${log.frames.length} frames, ${Math.round((Date.now() - started) / 1000)}s`,
    );
  } catch (error) {
    await page.screenshot({ path: join(folder, "failed.png") });
    console.log(`FAIL ${name}: ${String(error).slice(0, 700)}`);
    process.exitCode = 1;
  }
  // Also after a failure: the old cookie stops working once it has been renewed.
  if (member || name === "account") await context.storageState({ path: session });
  await context.close();
}
await browser.close();
