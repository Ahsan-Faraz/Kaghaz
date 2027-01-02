// Makes the film from recorded scenes, paper cut-outs and the voiceover:
//   node scripts/demo/film.mjs <recording folder> <voice.mp3> <film.mp4>
//   node scripts/demo/film.mjs <recording folder> <voice.mp3> <stills folder> <second> [second ...]
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "@playwright/test";

import { mp4 } from "./mp4.mjs";
import { plan, START } from "./plan.mjs";

const [folder, voice, target, ...stills] = process.argv.slice(2);
if (!target) throw new Error("give the recording folder, the voice file and the film file");
const FPS = 30;
const RATE = 48_000;
// voice.json: {"seconds": 314.4, "words": [[from, to, "word"], ...]}, as a speech model heard them
const { seconds, words } = JSON.parse(readFileSync(join(folder, "voice.json"), "utf8"));
const film = plan(words, seconds);
const frames = Math.round((film.end - START) * FPS);
console.log(`${film.matched[0]} of ${film.matched[1]} caption words found in the voice`);

const sections = film.sections.map((one, i) => {
  const next = film.sections[i + 1]?.from ?? film.end;
  if (next <= one.from)
    throw new Error(`scene ${i} (${one.art ?? one.scene}) ends before it starts`);
  if (one.art) return one;
  one.path.forEach(([t, s], k) => {
    const before = one.path[k - 1];
    if (before && (t < before[0] || s < before[1]))
      throw new Error(`${one.scene}: the path goes back at ${t.toFixed(2)}`);
  });
  const log = JSON.parse(readFileSync(join(folder, one.scene, "scene.json"), "utf8"));
  const zero = log.frames[0].at;
  return { ...one, frames: log.frames.map((f) => ({ file: f.file, at: f.at - zero })) };
});
const show = {
  sections,
  cues: film.cues,
  words: film.words,
  art: JSON.parse(readFileSync(join(folder, "art/art.json"), "utf8")),
};

const browser = await chromium.launch({ channel: "chrome" });
async function open() {
  const page = await browser.newPage();
  page.on("pageerror", (e) => console.log("page:", e.message));
  await page.route("**/__film/**", (route) => {
    const name = new URL(route.request().url()).pathname.slice(8);
    return route.fulfill({ path: name === "voice.mp3" ? voice : join(folder, name) });
  });
  await page.goto("http://localhost:3000"); // for the website's own typefaces
  await page.evaluate(readFileSync(new URL("film-page.js", import.meta.url), "utf8"));
  await page.evaluate((s) => window.film.setup(s), show);
  return page;
}

if (stills.length) {
  mkdirSync(target, { recursive: true });
  const page = await open();
  for (const t of stills) {
    const data = await page.evaluate((x) => window.film.still(x), Number(t));
    writeFileSync(join(target, `${t}.jpg`), Buffer.from(data, "base64"));
  }
} else {
  const decode = (chunks) =>
    chunks.map((k) => ({ data: Buffer.from(k.data, "base64"), key: k.key, at: k.at }));
  const page = await open();
  const sound = await page.evaluate(
    ([d, s, r]) => window.film.sound(d, s, r),
    [-START, frames / FPS, RATE],
  );
  const samples = [];
  let config;
  const step = FPS * 4;
  for (let n = 0; n < frames; n += step) {
    const part = await page.evaluate(
      ([a, b, fps, start]) => window.film.encode(a, b, fps, start),
      [n, Math.min(frames, n + step), FPS, START],
    );
    config ??= part.config;
    if (part.config !== config) throw new Error("the encoder changed its settings");
    samples.push(...decode(part.chunks));
    if (n % (step * 5) === 0) console.log(`${n} of ${frames} frames`);
  }
  if (samples.length !== frames || samples.some((s, i) => i && s.at <= samples[i - 1].at))
    throw new Error("the encoder dropped or reordered frames");
  const file = mp4({
    video: { samples, config: Buffer.from(config, "base64"), width: 1920, height: 1080, fps: FPS },
    audio: {
      samples: decode(sound.chunks),
      config: Buffer.from(sound.config, "base64"),
      rate: RATE,
      channels: 1,
    },
  });
  writeFileSync(target, file);
  console.log(`${target}: ${(frames / FPS).toFixed(1)}s, ${(file.length / 1e6).toFixed(1)} MB`);
}
await browser.close();
