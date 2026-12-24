// Draws the film inside Chrome. Loaded by film.mjs, which calls film.setup, film.still, film.encode.
const W = 1920;
const H = 960; // the picture; the spoken words are in a bar below it
const FULL = 1080;
const INK = "#161a3d";
const BLUE = "#252c86";
const SKY = "#c6d2ea";
const PAPER = "#fcfbf7";
const MARKER = "#ffe27a";
const RED = "#c0261b";

const canvas = new OffscreenCanvas(W, FULL);
const c = canvas.getContext("2d");
const known = new Map();
let show, type, display, urdu, dots;

const clamp = (x) => Math.min(1, Math.max(0, x));
const part = (t, from, to) => clamp((t - from) / (to - from));
const out = (x) => 1 - (1 - x) ** 3;
const smooth = (x) => x * x * (3 - 2 * x);
/** Lands with a small overshoot, like a paper slapped on a table. */
const land = (x) => (x >= 1 ? 1 : 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2);
const mix = (a, b, x) => a + (b - a) * x;
/** The same "random" number every time, so frames can be drawn in any order. */
const dice = (n) => {
  const x = Math.sin(n * 127.1 + 11.7) * 43758.5453;
  return x - Math.floor(x);
};
/** Cut-outs move at 12 pictures a second, like stop motion. */
const stepped = (t) => Math.floor(t * 12) / 12;
const wobble = (t, seed) => (dice(Math.floor(t * 4) + seed * 31) - 0.5) * 0.008;

async function picture(name) {
  if (known.has(name)) {
    const image = known.get(name);
    known.delete(name);
    known.set(name, image); // most recently used last
    return image;
  }
  const art = name.startsWith("art/");
  if (!art) {
    const frames = [...known.keys()].filter((k) => !k.startsWith("art/"));
    if (frames.length > 5) {
      known.get(frames[0]).close();
      known.delete(frames[0]);
    }
  }
  const image = await createImageBitmap(await (await fetch(`/__film/${name}`)).blob());
  known.set(name, image);
  return image;
}

function words(text, x, y, size, options = {}) {
  const { font = type, color = INK, align = "center", weight = 400, wide = 1800 } = options;
  c.font = `${weight} ${size}px ${font}`;
  c.fillStyle = color;
  c.textAlign = align;
  c.textBaseline = "middle";
  c.fillText(text, x, y, wide);
}

function at(x, y, turn, scale, draw) {
  c.save();
  c.translate(x, y);
  c.rotate(turn);
  c.scale(scale, scale);
  draw();
  c.restore();
}

/** A piece of paper with a hand-cut edge, centred on the origin. */
function cut(w, h, seed, color = PAPER) {
  const rough = 5;
  c.beginPath();
  const side = (x0, y0, x1, y1, k) => {
    const n = Math.max(2, Math.round(Math.hypot(x1 - x0, y1 - y0) / 90));
    for (let i = 0; i < n; i++) {
      const off = (dice(seed * 97 + k * 13 + i) - 0.5) * rough;
      const flat = Math.abs(y1 - y0) < 1;
      c.lineTo(mix(x0, x1, i / n) + (flat ? 0 : off), mix(y0, y1, i / n) + (flat ? off : 0));
    }
  };
  side(-w / 2, -h / 2, w / 2, -h / 2, 1);
  side(w / 2, -h / 2, w / 2, h / 2, 2);
  side(w / 2, h / 2, -w / 2, h / 2, 3);
  side(-w / 2, h / 2, -w / 2, -h / 2, 4);
  c.closePath();
  c.save();
  c.shadowColor = "rgba(15,18,50,.35)";
  c.shadowBlur = 22;
  c.shadowOffsetX = 5;
  c.shadowOffsetY = 12;
  c.fillStyle = color;
  c.fill();
  c.restore();
}

/** A strip of paper with one line of text on it. */
function strip(text, x, y, size, t, from, options = {}) {
  const p = part(t, from, from + 0.3);
  if (p <= 0) return;
  const {
    color = PAPER,
    ink = INK,
    font = display,
    turn = -0.02,
    seed = 1,
    weight = 400,
  } = options;
  c.font = `${weight} ${size}px ${font}`;
  const wide = c.measureText(text).width + size * 1.1;
  c.save();
  c.globalAlpha = clamp(p * 4);
  at(x, y, turn + wobble(t, seed), mix(1.35, 1, land(p)), () => {
    cut(wide, size * 1.65, seed, color);
    words(text, 0, size * 0.05, size, { font, color: ink, weight });
  });
  c.restore();
}

/** A marker pen stroke that grows from left to right. */
function marker(x, y, w, h, p, color = MARKER, blend = "multiply") {
  if (p <= 0) return;
  c.save();
  c.globalCompositeOperation = blend;
  c.fillStyle = color;
  c.beginPath();
  c.moveTo(x - 6, y + 2);
  c.lineTo(x + w * p, y - 2);
  c.lineTo(x + w * p + 7, y + h * 0.5);
  c.lineTo(x + w * p - 1, y + h + 2);
  c.lineTo(x - 3, y + h - 1);
  c.fill();
  c.restore();
}

/** A pen line through points, drawn up to the share `p` of its length. */
function pen(points, p, width, color) {
  if (p <= 0) return;
  const lengths = points
    .slice(1)
    .map((q, i) => Math.hypot(q[0] - points[i][0], q[1] - points[i][1]));
  let left = lengths.reduce((a, b) => a + b, 0) * p;
  c.beginPath();
  c.moveTo(...points[0]);
  for (const [i, length] of lengths.entries()) {
    const share = Math.min(1, left / length);
    c.lineTo(
      mix(points[i][0], points[i + 1][0], share),
      mix(points[i][1], points[i + 1][1], share),
    );
    left -= length;
    if (left <= 0) break;
  }
  c.lineWidth = width;
  c.lineCap = "round";
  c.lineJoin = "round";
  c.strokeStyle = color;
  c.stroke();
}

function ring(x, y, rx, ry, p, color = RED) {
  const points = [];
  for (let i = 0; i <= 60; i++) {
    const angle = -2.2 + (i / 60) * 6.9;
    const loose = 1 + 0.05 * Math.sin(angle * 1.3);
    points.push([x + Math.cos(angle) * rx * loose, y + Math.sin(angle) * ry * loose]);
  }
  pen(points, p, 6, color);
}

function table(color, dark = false) {
  c.fillStyle = color;
  c.fillRect(0, 0, W, H);
  c.save();
  c.globalAlpha = dark ? 0.1 : 0.12;
  c.fillStyle = dots;
  c.fillRect(0, 0, W, H);
  c.restore();
}

const ART = {
  async pile(t) {
    const s = stepped(t);
    table(SKY);
    const pages = [];
    for (let i = 0; i < 6; i++) pages.push(await picture(`art/pile${i}.png`));
    const close = smooth(part(t, 7.2, 8));
    c.save();
    c.globalAlpha = 1 - close * 0.55;
    for (let i = 0; i < 30; i++) {
      const p = part(s, -0.5 + i * 0.135, -0.15 + i * 0.135);
      if (p <= 0) continue;
      const x = 1370 + (dice(i) - 0.5) * 190;
      const y = mix(-500, 500 + (dice(i + 50) - 0.5) * 90 - i * 2, out(p));
      at(x, y, (dice(i + 90) - 0.5) * 0.42, 1, () => {
        cut(520, 670, i + 3);
        c.drawImage(pages[i % 6], -250, -325, 500, 643);
      });
    }
    c.restore();
    const editions = ["30.06.2022", "30.06.2023", "30.06.2024", "31.07.2025", "30.06.2026"];
    editions.forEach((day, i) =>
      strip(
        `Amended up to ${day}`,
        1370 + (i % 2 ? 36 : -36),
        215 + i * 135,
        42,
        s,
        4.8 + i * 0.32,
        {
          color: i === 4 ? MARKER : PAPER,
          font: type,
          weight: 700,
          turn: (dice(i + 7) - 0.5) * 0.1,
          seed: i + 40,
        },
      ),
    );
    if (t < 7.3) {
      const count = Math.round(839 * out(part(t, 0.4, 3.5)));
      words("Income Tax Ordinance, 2001", 500, 130, 42, { weight: 700 });
      words(String(count), 500, 480, 390, { font: display });
      marker(330, 705, 340, 90, out(part(t, 3.5, 4.1)), MARKER, "source-over");
      words("pages", 500, 745, 96, { font: display });
    }
    const ask = part(s, 7.35, 7.75);
    if (ask > 0)
      at(500, 480, -0.05 + wobble(s, 3), mix(1.5, 1, land(ask)), () => {
        cut(560, 700, 77, RED);
        words("?", 0, 20, 560, { font: display, color: PAPER });
      });
    strip("Which one is right?", 1330, 480, 88, s, 8.2, { seed: 60, turn: 0.03 });
  },

  bars(t) {
    const s = stepped(t);
    table(BLUE, true);
    const house = part(s, 20.5, 20.9);
    const aside = smooth(part(t, 22.9, 23.5));
    if (house > 0)
      at(
        mix(960, 270, aside),
        mix(500, 215, aside),
        -0.02 + wobble(s, 5),
        mix(1.4, 1, land(house)) * mix(1.35, 0.52, aside),
        () => {
          cut(560, 560, 5);
          c.fillStyle = RED;
          c.beginPath();
          c.moveTo(-210, -60);
          c.lineTo(0, -220);
          c.lineTo(210, -60);
          c.fill();
          c.fillStyle = INK;
          c.fillRect(-160, -60, 320, 190);
          c.fillStyle = MARKER;
          c.fillRect(-115, -20, 75, 70);
          c.fillRect(40, -20, 75, 70);
          c.fillStyle = PAPER;
          c.fillRect(-32, 30, 64, 100);
          words("Rs. 4 crore", 0, 205, 78, { font: display });
        },
      );
    const years = [
      [2023, 8, "2%", 23.6, 26.4],
      [2024, 12, "3%", 27.25, 0],
      [2025, 12, "3%", 27.4, 0],
      [2026, 18, "4.5%", 27.7, 28.9],
      [2027, 11, "2.75%", 30.3, 31.4],
    ];
    years.forEach(([year, lakh, rate, from, stamp], i) => {
      const p = part(s, from, from + 0.7);
      if (p <= 0) return;
      const x = 560 + i * 285;
      const tall = 180 + lakh * 24;
      c.save();
      c.globalAlpha = stamp ? 1 : 0.6;
      at(x, H + 30 + (1 - out(p)) * tall, wobble(s, i + 20) * 0.6, 1, () => {
        c.translate(0, -tall / 2 - 30);
        cut(236, tall + 60, i + 11);
        words(rate, 0, -tall / 2 + 150, 40, { weight: 700, color: "#4a5078" });
        words(String(year), 0, tall / 2 - 45, 62, { font: display });
        if (!stamp) words(`${lakh} lakh`, 0, -tall / 2 + 75, 54, { font: display });
      });
      c.restore();
      if (stamp)
        strip(`${lakh} lakh`, x, H - tall + 40, 66, s, stamp, {
          color: MARKER,
          seed: i + 70,
          turn: -0.05,
        });
    });
    words("Advance tax for the seller, section 236C", 1150, 60, 32, {
      color: PAPER,
      weight: 700,
    });
    strip("Same sale", 660, 170, 50, s, 32.94, { seed: 81 });
    strip("Different year", 1075, 170, 50, s, 33.9, { seed: 82, turn: 0.02 });
    strip("Different tax", 1535, 170, 50, s, 35.21, { seed: 83, color: RED, ink: PAPER });
  },

  async lawPage(t) {
    table(BLUE, true);
    const page = await picture("art/record.png");
    const { scale, lines } = show.art.record;
    const close = smooth(part(t, 48.1, 49));
    const zoom = mix(0.4, 1.02, close);
    const x = mix(960 - 1200 * 0.4, 960 - 306 * scale * 1.02, close);
    const y = mix(60, 470 - 212 * scale * 1.02, close);
    c.save();
    c.translate(x, y);
    c.scale(zoom, zoom);
    c.shadowColor = "rgba(0,0,0,.4)";
    c.shadowBlur = 40;
    c.fillStyle = "#fff";
    c.fillRect(0, 0, page.width, page.height);
    c.shadowColor = "transparent";
    c.drawImage(page, 0, 0);
    lines.forEach(([x0, y0, x1, y1], i) => {
      const p = part(t, 48.7 + i * 0.16, 48.95 + i * 0.16);
      marker(x0 * scale, y0 * scale + 4, (x1 - x0) * scale, (y1 - y0) * scale - 6, p);
    });
    c.restore();
  },

  async wrongRate(t) {
    const s = stepped(t);
    table(SKY);
    const left = part(s, 84.5, 84.85);
    at(500, 470, -0.03 + wobble(s, 2), mix(1.3, 1, land(left)), () => {
      cut(700, 640, 21);
      words("Kaghaz said", 0, -225, 50, { weight: 700 });
      words("10%", 0, 40, 250, { font: display });
      const cross = part(t, 87.7, 88.1);
      pen([[-290, 150], [290, -110]], clamp(cross * 2), 24, RED); // prettier-ignore
      pen([[-280, -100], [285, 160]], clamp(cross * 2 - 1), 24, RED); // prettier-ignore
    });
    const right = part(s, 87.5, 87.9);
    if (right <= 0) return;
    const page = await picture("art/sport.png");
    const { scale, end } = show.art.sport;
    const [, y0, x1, y1] = end[0];
    at(mix(2500, 1390, out(right)), 470, 0.02 + wobble(s, 8), 1, () => {
      cut(880, 640, 33);
      words("The law says", 0, -225, 50, { weight: 700 });
      const [left0, wide] = [138 * scale, 290 * scale]; // the row, from its number to its end
      const shown = 820 / wide;
      const top = (y0 - 6) * scale;
      const tall = 21 * scale;
      c.drawImage(page, left0, top, wide, tall, -410, 145, 820, tall * shown);
      const row = [-370, 145 + (y0 * scale - top) * shown];
      const long = -410 + (x1 * scale - left0) * shown - row[0];
      marker(...row, long, (y1 - y0) * scale * shown, part(t, 88.1, 88.6));
      const big = part(s, 88.75, 89.05);
      if (big > 0)
        at(0, -20, 0, mix(1.6, 1, land(big)), () =>
          words("15%", 0, 0, 205, { font: display, color: RED }),
        );
    });
  },

  steps(t) {
    const s = stepped(t);
    table(SKY);
    const cards = [
      ["Your", "question", 103.3, 200, 560],
      ["Search", "the law", 104.2, 580, 380],
      ["The right", "year", 106, 960, 560],
      ["An", "answer", 108.06, 1340, 380],
      ["Check the", "source", 109.2, 1720, 560],
    ];
    cards.slice(1).forEach(([, , from, x, y], i) => {
      const [, , , px, py] = cards[i];
      const points = [];
      for (let k = 0; k <= 20; k++)
        points.push([mix(px, x, k / 20), mix(py, y, smooth(k / 20)) + Math.sin(k * 0.8) * 3]);
      pen(points, part(t, from - 0.35, from + 0.05), 9, RED);
    });
    words("How it works", 960, 120, 84, { font: display });
    cards.forEach(([one, two, from, x, y], i) => {
      const p = part(s, from, from + 0.3);
      if (p <= 0) return;
      at(x, y, (i % 2 ? 0.03 : -0.03) + wobble(s, i), mix(1.4, 1, land(p)), () => {
        cut(320, 390, i + 51, i === 4 ? MARKER : PAPER);
        c.save();
        c.translate(0, -75);
        ICONS[i]();
        c.restore();
        words(one, 0, 70, 48, { font: display });
        words(two, 0, 128, 48, { font: display });
      });
    });
  },

  end(t) {
    const s = stepped(t);
    table(SKY);
    words("Kaghaz", 835, 200, 170, { font: display });
    words("کاغذ", 1330, 185, 125, { font: urdu, color: RED });
    strip("Free", 380, 440, 60, s, 129.3, { seed: 91 });
    strip("Open source", 785, 440, 60, s, 129.9, { seed: 92, turn: 0.02 });
    strip("On your computer", 1440, 440, 60, s, 131.2, { seed: 93, turn: -0.015 });
    strip("github.com/Ahsan-Faraz/Kaghaz", 960, 650, 62, s, 132.85, {
      seed: 94,
      color: BLUE,
      ink: PAPER,
      font: type,
      weight: 700,
      turn: 0.008,
    });
    c.save();
    c.globalAlpha = part(t, 134, 134.4);
    words(
      "General information only. Not legal or tax advice. Verify with a qualified tax advisor.",
      960,
      845,
      32,
      { weight: 700 },
    );
    c.restore();
  },
};

const ICONS = [
  () => words("?", 0, 5, 150, { font: display, color: RED }),
  () => {
    c.strokeStyle = INK;
    c.lineWidth = 13;
    c.beginPath();
    c.arc(-12, -12, 42, 0, 7);
    c.stroke();
    pen([[20, 20], [55, 55]], 1, 18, INK); // prettier-ignore
  },
  () => {
    c.fillStyle = RED;
    c.fillRect(-58, -52, 116, 32);
    c.strokeStyle = INK;
    c.lineWidth = 8;
    c.strokeRect(-58, -52, 116, 104);
    words("2027", 0, 20, 38, { weight: 700 });
  },
  () => {
    for (const [i, w] of [110, 90, 60].entries()) {
      c.fillStyle = INK;
      c.fillRect(-58, -44 + i * 34, w, 12);
    }
    c.fillStyle = RED;
    c.beginPath();
    c.arc(38, 32, 21, 0, 7);
    c.fill();
    words("1", 38, 33, 26, { weight: 700, color: PAPER });
  },
  () => pen([[-48, 2], [-12, 42], [54, -44]], 1, 20, RED), // prettier-ignore
];

/** Pen marks over a website clip, in the clip's own pixels. */
const MARKS = {
  scores(t) {
    const early = t < 124.8;
    if (early) {
      const row = show.marks;
      ring(row.x, row.found, 85, 34, part(t, 119.4, 119.9));
      ring(row.x, row.answered, 85, 34, part(t, 121.2, 121.7));
      ring(row.x, row.right, 85, 34, part(t, 122.9, 123.4));
    } else {
      const [first, second] = show.marks.reviewed;
      pen(first, part(t, 125.1, 125.5), 6, RED);
      pen(second, part(t, 125.5, 126.6), 6, RED);
    }
  },
};

function sceneTime(path, t) {
  let i = 0;
  while (i < path.length - 2 && t >= path[i + 1][0]) i++;
  const [[t0, s0], [t1, s1]] = [path[i], path[i + 1]];
  return t1 === t0 ? s1 : mix(s0, s1, part(t, t0, t1));
}

async function section(one, t) {
  c.save();
  c.beginPath();
  c.rect(0, 0, W, H);
  c.clip();
  if (one.art) await ART[one.art](t);
  else {
    const at = sceneTime(one.path, t);
    let frame = one.frames[0];
    for (const f of one.frames) if (f.at <= at) frame = f;
    const image = await picture(`${one.scene}/${frame.file}`);
    c.save();
    if (one.zoom) {
      const { from, to, x, y, by } = one.zoom;
      const back = one.zoom.back ?? one.zoom.to + 1000;
      const z = mix(1, by, smooth(part(t, from, to)) * (1 - smooth(part(t, back, back + 0.7))));
      c.translate(x, y);
      c.scale(z, z);
      c.translate(-x, -y);
    }
    c.drawImage(image, 0, 0, W, H);
    if (one.marks) MARKS[one.marks](t);
    c.restore();
    if (one.badge && t >= one.badge[0] && t < one.badge[1]) {
      c.fillStyle = MARKER;
      c.fillRect(1530, 890, 390, 70);
      words("Wait shortened", 1725, 926, 32, { weight: 700 });
    }
  }
  c.restore();
}

async function draw(t) {
  const n = show.sections.findLastIndex((one) => one.from <= t);
  const now = show.sections[n];
  const fade = part(t, now.from, now.from + 0.22);
  if (fade < 1 && n > 0) {
    await section(show.sections[n - 1], now.from - 0.001);
    const before = canvas.transferToImageBitmap();
    await section(now, t);
    const after = canvas.transferToImageBitmap();
    c.drawImage(before, 0, 0);
    c.globalAlpha = fade;
    c.drawImage(after, 0, 0);
    c.globalAlpha = 1;
    before.close();
    after.close();
  } else await section(now, t);
  c.fillStyle = INK;
  c.fillRect(0, H, W, FULL - H);
  const said = show.words.findLast(([from]) => from - 0.1 <= t);
  if (said) words(said[1], 960, 1022, 36, { weight: 700, color: PAPER });
}

const text64 = (data) => {
  let text = "";
  for (let i = 0; i < data.length; i += 8192)
    text += String.fromCharCode(...data.subarray(i, i + 8192));
  return btoa(text);
};
const copy = (chunk) => {
  const data = new Uint8Array(chunk.byteLength);
  chunk.copyTo(data);
  return { data: text64(data), key: chunk.type === "key", at: chunk.timestamp };
};

window.film = {
  async setup(given) {
    show = given;
    const css = getComputedStyle(document.documentElement);
    [type, display, urdu] = ["--font-sometype", "--font-cutive", "--font-gulzar"].map((n) =>
      css.getPropertyValue(n).trim(),
    );
    await Promise.all([
      document.fonts.load(`700 34px ${type}`),
      document.fonts.load(`400 34px ${type}`),
      document.fonts.load(`90px ${display}`),
      document.fonts.load(`90px ${urdu}`, "کاغذ"),
    ]);
    const tile = new OffscreenCanvas(14, 14);
    const d = tile.getContext("2d");
    d.fillStyle = "#161a3d";
    for (const [x, y] of [
      [3.5, 3.5],
      [10.5, 10.5],
    ]) {
      // prettier-ignore
      d.beginPath();
      d.arc(x, y, 1.9, 0, 7);
      d.fill();
    }
    dots = c.createPattern(tile, "repeat");
  },

  async still(t) {
    await draw(t);
    const blob = await canvas.convertToBlob({ type: "image/jpeg", quality: 0.9 });
    return text64(new Uint8Array(await blob.arrayBuffer()));
  },

  async encode(from, to, fps, start) {
    const chunks = [];
    let config = null;
    let failed = null;
    const encoder = new VideoEncoder({
      error: (e) => (failed = e),
      output: (chunk, meta) => {
        const given = meta?.decoderConfig?.description;
        if (given) config = text64(new Uint8Array(given));
        chunks.push(copy(chunk));
      },
    });
    encoder.configure({
      codec: "avc1.640028",
      width: W,
      height: FULL,
      framerate: fps,
      bitrate: 6_000_000,
      avc: { format: "avc" },
    });
    for (let n = from; n < to; n++) {
      await draw(start + n / fps);
      const image = new VideoFrame(canvas, { timestamp: Math.round((n * 1e6) / fps) });
      encoder.encode(image, { keyFrame: n === from || n % (fps * 2) === 0 });
      image.close();
      while (encoder.encodeQueueSize > 8) await new Promise((r) => setTimeout(r, 2));
      if (failed) throw failed;
    }
    await encoder.flush();
    encoder.close();
    return { config, chunks };
  },

  /** The voice as AAC, starting `delay` seconds into the film and as long as the film. */
  async sound(delay, seconds, rate) {
    const file = await (await fetch("/__film/voice.mp3")).arrayBuffer();
    const context = new OfflineAudioContext(1, Math.ceil(seconds * rate), rate);
    const voice = context.createBufferSource();
    voice.buffer = await context.decodeAudioData(file);
    voice.connect(context.destination);
    voice.start(delay);
    const samples = (await context.startRendering()).getChannelData(0);
    const chunks = [];
    let config = null;
    const encoder = new AudioEncoder({
      error: (e) => {
        throw e;
      },
      output: (chunk, meta) => {
        const given = meta?.decoderConfig?.description;
        if (given) config = text64(new Uint8Array(given));
        chunks.push(copy(chunk));
      },
    });
    const settings = { sampleRate: rate, numberOfChannels: 1 };
    encoder.configure({ codec: "mp4a.40.2", ...settings, bitrate: 160_000 });
    for (let i = 0; i < samples.length; i += rate) {
      const piece = samples.slice(i, i + rate);
      encoder.encode(
        new AudioData({
          format: "f32-planar",
          ...settings,
          numberOfFrames: piece.length,
          timestamp: Math.round((i * 1e6) / rate),
          data: piece,
        }),
      );
    }
    await encoder.flush();
    return { config, chunks };
  },
};
