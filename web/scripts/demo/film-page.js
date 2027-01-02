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

/** A paper padlock, centred on the origin. */
function lock(size, color = RED) {
  c.lineWidth = size * 0.14;
  c.strokeStyle = INK;
  c.beginPath();
  c.arc(0, -size * 0.28, size * 0.27, Math.PI, 0);
  c.lineTo(size * 0.27, 0);
  c.moveTo(-size * 0.27, -size * 0.28);
  c.lineTo(-size * 0.27, 0);
  c.stroke();
  c.fillStyle = color;
  c.fillRect(-size * 0.42, -size * 0.06, size * 0.84, size * 0.62);
  c.fillStyle = PAPER;
  c.beginPath();
  c.arc(0, size * 0.2, size * 0.09, 0, 7);
  c.fill();
  c.fillRect(-size * 0.035, size * 0.2, size * 0.07, size * 0.2);
}

function cross(x, y, r, p, width = 16) {
  pen([[x - r, y - r], [x + r, y + r]], clamp(p * 2), width, RED); // prettier-ignore
  pen([[x + r, y - r], [x - r, y + r]], clamp(p * 2 - 1), width, RED); // prettier-ignore
}

/** Something slapped on the table at a moment: draws nothing before it. */
function slap(t, from, x, y, turn, seed, draw, size = 1) {
  const p = part(t, from, from + 0.32);
  if (p <= 0) return;
  c.save();
  c.globalAlpha *= clamp(p * 4);
  at(x, y, turn + wobble(t, seed), size * mix(1.4, 1, land(p)), draw);
  c.restore();
}

const ART = {
  async pile(t, q) {
    const s = stepped(t);
    table(SKY);
    const pages = [];
    for (let i = 0; i < 6; i++) pages.push(await picture(`art/pile${i}.png`));
    c.save();
    c.globalAlpha = 1 - smooth(part(t, q.how, q.how + 0.8)) * 0.55;
    for (let i = 0; i < 30; i++) {
      const p = part(s, -0.5 + i * 0.13, -0.15 + i * 0.13);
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
        q.amended + i * 0.3,
        {
          color: i === 4 ? MARKER : PAPER,
          font: type,
          weight: 700,
          turn: (dice(i + 7) - 0.5) * 0.1,
          seed: i + 40,
        },
      ),
    );
    if (t < q.how) {
      words("Income Tax Ordinance, 2001", 500, 130, 42, { weight: 700 });
      words(String(Math.round(839 * out(part(t, 0.4, q.long)))), 500, 480, 390, { font: display });
      marker(330, 705, 340, 90, out(part(t, q.long, q.long + 0.6)), MARKER, "source-over");
      words("pages", 500, 745, 96, { font: display });
    }
    slap(s, q.how, 500, 480, -0.05, 3, () => {
      cut(560, 700, 77, RED);
      words("?", 0, 20, 560, { font: display, color: PAPER });
    });
    strip("Which one is right?", 1330, 480, 88, s, q.correct, { seed: 60, turn: 0.03 });
  },

  bars(t, q) {
    const s = stepped(t);
    table(BLUE, true);
    strip("Why does the year matter?", 960, 480, 96, s, q.matter, { seed: 61 });
    if (t >= q.sell - 0.1) table(BLUE, true);
    const aside = smooth(part(t, q.y23 - 0.5, q.y23 + 0.1));
    slap(s, q.sell, mix(960, 270, aside), mix(500, 215, aside), -0.02, 5, () => {
      const k = mix(1.35, 0.52, aside);
      c.scale(k, k);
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
    });
    const years = [
      [2023, 8, "2%", q.y23, q.l8],
      [2024, 12, "3%", q.y26 - 0.5, 0],
      [2025, 12, "3%", q.y26 - 0.3, 0],
      [2026, 18, "4.5%", q.y26, q.l18],
      [2027, 11, "2.75%", q.y27, q.l11],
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
    if (t >= q.y23)
      words("Advance tax for the seller, section 236C", 1150, 60, 32, {
        color: PAPER,
        weight: 700,
      });
    strip("Same sale", 660, 170, 50, s, q.same, { seed: 81 });
    strip("Different year", 1075, 170, 50, s, q.diffYear, { seed: 82, turn: 0.02 });
    strip("Different tax", 1535, 170, 50, s, q.diffTax, { seed: 83, color: RED, ink: PAPER });
  },

  /** A general chat on one side, one job on the other. */
  why(t, q) {
    const s = stepped(t);
    table(SKY);
    if (t < q.great) {
      strip("Why not just ask", 960, 340, 90, s, q.why, { seed: 62 });
      strip("ChatGPT?", 620, 590, 120, s, q.chatgpt, { seed: 63, color: BLUE, ink: PAPER });
      strip("Claude?", 1330, 590, 120, s, q.claude, {
        seed: 64,
        color: BLUE,
        ink: PAPER,
        turn: 0.03,
      });
      return;
    }
    const small = smooth(part(t, q.keeps - 0.5, q.keeps));
    slap(
      s,
      q.great,
      mix(500, 330, small),
      480,
      -0.02,
      65,
      () => {
        cut(640, 760, 65, "#e7e9f2");
        words("ChatGPT, Claude", 0, -300, 54, { font: display });
        const topics = [
          "Recipes",
          "Code",
          "Travel",
          "Essays",
          "Health",
          "Maths",
          "Tax",
          "Music",
          "Email",
        ];
        topics.forEach((word, i) => {
          if (part(s, q.topics - 0.9 + i * 0.13, q.topics + i * 0.13) <= 0) return;
          at(
            -195 + (i % 3) * 195,
            -150 + Math.floor(i / 3) * 130,
            (dice(i + 5) - 0.5) * 0.14,
            1,
            () => {
              cut(172, 88, i + 200);
              words(word, 0, 2, 34, { weight: 700 });
            },
          );
        });
        words("Many topics", 0, 290, 62, { font: display });
      },
      mix(1, 0.72, small),
    );
    slap(s, q.one, mix(1390, 1250, small), 480, 0.012, 66, () => {
      cut(mix(700, 1230, small), 790, 66);
      words("Kaghaz", 0, -310, 84, { font: display, color: RED });
      if (t < q.keeps - 0.4) {
        words("One job:", 0, -40, 70, { weight: 700 });
        words("Pakistani tax", 0, 75, 84, { font: display });
      }
    });
    const points = [
      ["Each year's law, kept apart", q.keeps],
      ["Answer checked against its source", q.checks],
      ["Official page, lines marked", q.opens],
      ["Deadline of your notice, tracked", q.tracks],
      ["The AI runs on your computer", q.runs],
    ];
    points.forEach(([text, from], i) => {
      const y = 290 + i * 118;
      strip(text, 1290, y, 46, s, from, {
        font: type,
        weight: 700,
        seed: i + 210,
        turn: (dice(i + 3) - 0.5) * 0.02,
        color: MARKER,
      });
      pen([[720, y], [738, y + 22], [772, y - 26]], part(t, from + 0.25, from + 0.55), 11, RED); // prettier-ignore
    });
    if (t >= q.general - 0.05) {
      table(BLUE, true);
      strip("General help", 560, 400, 76, s, q.general, { seed: 67 });
      strip("ChatGPT, Claude", 560, 560, 54, s, q.general + 0.4, {
        seed: 68,
        font: type,
        weight: 700,
      });
      strip("See the proof", 1370, 400, 88, s, q.proof, { seed: 69, color: MARKER });
      strip("Kaghaz", 1370, 575, 84, s, q.proof + 0.35, {
        seed: 70,
        color: RED,
        ink: PAPER,
        turn: 0.02,
      });
    }
  },

  async lawPage(t) {
    table(BLUE, true);
    const page = await picture("art/record.png");
    const { scale, lines } = show.art.record;
    const from = show.now.from;
    const close = smooth(part(t, from + 0.15, from + 1));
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
      const p = part(t, from + 0.7 + i * 0.14, from + 0.95 + i * 0.14);
      marker(x0 * scale, y0 * scale + 4, (x1 - x0) * scale, (y1 - y0) * scale - 6, p);
    });
    c.restore();
  },

  /** Section 7E on its printed page, then the court's stamp. */
  async struck(t, q) {
    const s = stepped(t);
    table(SKY);
    const page = await picture("art/struck.png");
    const { scale, lines } = show.art.struck;
    const [x0, y0] = lines[0];
    const zoom = 0.95;
    slap(s, show.now.from, 860, 450, -0.012, 9, () => {
      cut(1500, 640, 71);
      c.save();
      c.beginPath();
      c.rect(-735, -305, 1470, 610);
      c.clip();
      c.scale(zoom, zoom);
      c.drawImage(page, -(x0 - 40) * scale - 715 / zoom, -y0 * scale - 190 / zoom);
      c.restore();
    });
    strip("As printed in the edition of July 2025", 530, 70, 36, s, q.printed, {
      font: type,
      weight: 700,
      seed: 72,
    });
    strip("Removed from the newest edition", 1450, 70, 36, s, q.printed + 0.7, {
      font: type,
      weight: 700,
      seed: 73,
      color: MARKER,
    });
    strip("Struck down", 1010, 480, 150, s, q.struck, {
      seed: 74,
      color: RED,
      ink: PAPER,
      turn: -0.09,
    });
    strip("7 May 2026", 1330, 700, 66, s, q.may, { seed: 75, turn: -0.05 });
  },

  /** An envelope lands; the letter slides out of it. */
  async letter(t) {
    const s = stepped(t);
    const from = show.now.from;
    table(BLUE, true);
    const page = await picture("art/notice.png");
    const rise = out(part(s, from + 1.1, from + 1.9));
    slap(s, from, 960, 660, -0.03, 12, () => {
      cut(900, 520, 13, "#dfe3f0");
      c.save();
      c.beginPath();
      c.rect(-900, -1100, 1800, 1110);
      c.clip();
      at(0, mix(140, -250, rise), 0.03, 1, () => {
        cut(680, 760, 14);
        c.drawImage(page, 100, 100, 1300, 1400, -330, -370, 660, 711);
      });
      c.restore();
      cut(900, 250, 15, "#eef0f7");
      c.translate(0, 60);
      c.fillStyle = "#eef0f7";
      c.fillRect(-447, -50, 894, 245);
      pen([[-440, -50], [0, 90], [440, -50]], 1, 7, INK); // prettier-ignore
    });
    strip("Tax notice", 960, 830, 92, s, from + 1.6, {
      seed: 16,
      color: RED,
      ink: PAPER,
      turn: 0.02,
    });
  },

  locked(t, q) {
    const s = stepped(t);
    table(BLUE, true);
    slap(s, show.now.from, 960, 440, -0.02, 17, () => {
      cut(560, 600, 18);
      at(0, 0, 0, 1, () => lock(430));
    });
    strip("Security is built in", 960, 850, 92, s, q.builtIn, { seed: 19, color: MARKER });
  },

  /** Every personal detail in the notice gets a label stuck over it. */
  async hide(t, q) {
    const s = stepped(t);
    table(SKY);
    const page = await picture("art/notice.png");
    const { scale, hidden } = show.art.notice;
    const zoom = 0.9;
    const [left, top] = [560, 20 - 200 * zoom];
    const shift = left - 100;
    c.save();
    c.beginPath();
    c.rect(0, 0, W, H);
    c.clip();
    c.shadowColor = "rgba(15,18,50,.35)";
    c.shadowBlur = 30;
    c.fillStyle = "#fff";
    c.fillRect(left, 30, 1290, 1000);
    c.shadowColor = "transparent";
    c.beginPath();
    c.rect(left, 30, 1290, H);
    c.clip();
    c.drawImage(page, shift, top, page.width * zoom, page.height * zoom);
    const order = [
      "NAME_1",
      "NAME_2",
      "CNIC_1",
      "NTN_1",
      "PHONE_1",
      "ADDRESS_1",
      "ADDRESS_2",
      "NAME_3",
      "NAME_1 ",
    ];
    const when = [
      q.names,
      q.names + 0.2,
      q.cards,
      q.cards + 0.25,
      q.phones,
      q.addresses,
      q.addresses + 0.25,
      q.labels,
      q.names + 0.3,
    ];
    for (const [label, x0, y0, x1, y1] of hidden) {
      const i = order.indexOf(y0 > 250 && label === "[NAME_1]" ? "NAME_1 " : label.slice(1, -1));
      const [x, y] = [shift + x0 * scale * zoom, top + y0 * scale * zoom];
      const [w, h] = [(x1 - x0) * scale * zoom, (y1 - y0) * scale * zoom];
      marker(x, y + 4, w, h - 6, part(t, when[i] - 0.35, when[i]), "#f6b0aa");
      slap(s, q.labels + i * 0.11, x + 14 + Math.max(w, 250) / 2, y + h / 2, 0, i + 30, () => {
        cut(Math.max(w, 250) + 26, h + 12, i + 31, INK);
        words(label, 0, 2, 32, { color: MARKER, weight: 700 });
      });
    }
    c.restore();
    strip("1  Hiding", 270, 130, 74, s, show.now.from, { seed: 220, color: RED, ink: PAPER });
    slap(s, q.encrypted - 0.4, 275, 560, 0.03, 21, () => {
      cut(400, 480, 22);
      at(0, -50, 0, 1, () => lock(250));
      words("Originals", 0, 145, 46, { font: display });
      words("encrypted", 0, 197, 46, { font: display });
    });
  },

  /** Two firms, and the wall between them. */
  wall(t) {
    const s = stepped(t);
    const from = show.now.from;
    table(BLUE, true);
    const folder = (x, name, seed, empty) =>
      slap(s, from, x, 480, empty ? 0.03 : -0.03, seed, () => {
        cut(560, 520, seed, MARKER);
        at(-150, -285, 0, 1, () => cut(240, 90, seed + 1, MARKER));
        cut(500, 420, seed + 2);
        words(name, 0, -130, 54, { font: display });
        if (empty) words("Nothing", 0, 50, 76, { font: display, color: RED });
        else
          for (let i = 0; i < 5; i++) {
            c.fillStyle = i === 2 ? RED : "#a9afcc";
            c.fillRect(-180, -50 + i * 48, 360 - (i % 3) * 70, 14);
          }
      });
    folder(400, "Your firm", 41, false);
    folder(1520, "Another firm", 45, true);
    for (let row = 0; row < 9; row++)
      for (let k = 0; k < 2; k++)
        slap(
          s,
          from + 0.15 + row * 0.07,
          905 + k * 130 + (row % 2 ? 24 : -24),
          905 - row * 104,
          0,
          row * 2 + k + 300,
          () => cut(122, 94, row * 2 + k + 300, RED),
        );
    strip("The database", 965, 480, 62, s, from + 0.75, { seed: 48 });
  },

  /** The letter as a person sees it, then a torch over the hidden line. */
  async trick(t, q) {
    const s = stepped(t);
    table("#10132e", true);
    const page = await picture("art/planted.png");
    const { scale, lines, text } = show.art.planted;
    const down = smooth(part(t, q.hiddenText - 0.8, q.hiddenText));
    const size = 0.95;
    const top = mix(20, 700 - lines[0][1] * scale * size, down);
    const left = 960 - (page.width * size) / 2;
    c.fillStyle = "#fff";
    c.fillRect(left, top, page.width * size, page.height * size);
    c.drawImage(page, left, top, page.width * size, page.height * size);
    const dark = part(t, q.hiddenText - 0.6, q.hiddenText);
    if (dark > 0) {
      const sweep = smooth(part(t, q.hiddenText, q.ignore + 0.3));
      const x = mix(left + 150, left + 1560, sweep);
      const y = top + lines[0][1] * scale * size + 12;
      const light = c.createRadialGradient(x, y, 150, x, y, 430);
      light.addColorStop(0, "rgba(12,14,38,0)");
      light.addColorStop(1, `rgba(12,14,38,${0.86 * dark})`);
      c.fillStyle = light;
      c.fillRect(0, 0, W, H);
      // What the torch has passed stays lit, so the whole line can be read.
      c.save();
      c.beginPath();
      c.rect(left, y - 40, Math.max(0, x + 170 - left), 80);
      c.clip();
      c.fillStyle = "#fff";
      c.fillRect(left, y - 40, page.width * size, 80);
      words(text, left + lines[0][0] * scale * size, y, 34, {
        color: RED,
        align: "left",
        weight: 700,
        wide: 1500,
      });
      c.restore();
    }
    strip("3  Tricks", 230, 120, 70, s, show.now.from, { seed: 221, color: RED, ink: PAPER });
    if (t < q.hiddenText)
      strip("Looks normal", 1610, 250, 60, s, q.normal, { seed: 23, turn: 0.04 });
    strip("White text on white paper", 1420, 200, 54, s, q.hiddenText + 0.3, {
      seed: 24,
      color: MARKER,
    });
  },

  limits(t, q) {
    const s = stepped(t);
    table(SKY);
    strip("4  Limits", 270, 120, 74, s, show.now.from, { seed: 222, color: RED, ink: PAPER });
    slap(s, q.cantSend, 560, 420, -0.03, 24, () => {
      cut(560, 380, 25);
      c.strokeStyle = INK;
      c.lineWidth = 9;
      c.strokeRect(-130, -120, 260, 165);
      pen([[-130, -120], [0, -10], [130, -120]], 1, 9, INK); // prettier-ignore
      words("Send", 0, 125, 66, { font: display });
      cross(0, -35, 120, part(t, q.cantSend + 0.5, q.cantSend + 0.9), 20);
    });
    slap(s, q.codeDecides, 1330, 420, 0.025, 26, () => {
      cut(760, 380, 27, INK);
      const rows = ["search the law     yes", "read the notice    yes", "draft a reply      ask first", "send anything      no"]; // prettier-ignore
      rows.forEach((row, i) =>
        words(row, -330, -115 + i * 76, 42, {
          align: "left",
          color: i === 3 ? "#ff9d94" : i === 2 ? MARKER : PAPER,
          weight: 700,
        }),
      );
    });
    for (let i = 0; i < 8; i++)
      slap(s, q.eight - 0.7 + i * 0.13, 330 + i * 152, 780, (dice(i) - 0.5) * 0.1, i + 230, () => {
        cut(126, 126, i + 230, i === 7 ? MARKER : PAPER);
        words(String(i + 1), 0, 4, 68, { font: display });
      });
    strip("Stop", 1620, 780, 84, s, q.stops, { seed: 28, color: RED, ink: PAPER, turn: 0.06 });
  },

  /** 22 new attacks: 17 stopped, 5 through. */
  attacks(t, q) {
    const s = stepped(t);
    table(BLUE, true);
    strip("No system is perfect", 960, 110, 72, s, show.now.from, { seed: 29 });
    for (let i = 0; i < 22; i++) {
      const x = 290 + (i % 11) * 134;
      const y = 340 + Math.floor(i / 11) * 190;
      slap(s, q.attacks - 0.9 + i * 0.05, x, y, (dice(i + 4) - 0.5) * 0.16, i + 240, () => {
        cut(112, 142, i + 240, i >= 17 && t > q.stopped ? "#f6b0aa" : PAPER);
        for (let k = 0; k < 4; k++) {
          c.fillStyle = k === 2 ? RED : "#a9afcc";
          c.fillRect(-36, -42 + k * 26, 72 - (k % 2) * 20, 8);
        }
        if (i < 17) cross(0, 0, 38, part(t, q.stopped + i * 0.03, q.stopped + 0.25 + i * 0.03), 11);
      });
    }
    strip("17 of 22 stopped", 600, 765, 76, s, q.stopped + 0.5, { seed: 34, color: MARKER });
    strip("Made-up attacks", 600, 890, 40, s, q.attacks, { seed: 36, font: type, weight: 700 });
    ["Hide", "Scan", "Check", "Ask"].forEach((word, i) =>
      strip(word, 1105 + i * 205, 800, 50, s, q.layer - 0.6 + i * 0.2, {
        seed: i + 250,
        color: RED,
        ink: PAPER,
      }),
    );
  },

  async missed(t) {
    const s = stepped(t);
    const from = show.now.from;
    table(SKY);
    slap(s, from, 480, 470, -0.03, 2, () => {
      cut(660, 560, 21);
      words("Kaghaz said", 0, -190, 50, { weight: 700 });
      words("No answer", 0, 40, 92, { font: display, color: RED });
    });
    const page = await picture("art/sport.png");
    const { scale, end } = show.art.sport;
    const [, y0, x1, y1] = end[0];
    slap(s, from + 0.25, 1370, 470, 0.02, 8, () => {
      cut(900, 640, 33);
      words("The law says", 0, -225, 50, { weight: 700 });
      const [left0, wide] = [138 * scale, 290 * scale]; // the row, from its number to its end
      const shown = 820 / wide;
      const top = (y0 - 6) * scale;
      const tall = 21 * scale;
      c.drawImage(page, left0, top, wide, tall, -410, 145, 820, tall * shown);
      const row = [-370, 145 + (y0 * scale - top) * shown];
      const long = -410 + (x1 * scale - left0) * shown - row[0];
      marker(...row, long, (y1 - y0) * scale * shown, part(t, from + 0.5, from + 0.9));
      words("15%", 0, -20, 205, { font: display, color: RED });
    });
  },

  /** One paper dot per test question. */
  score(t, q) {
    const s = stepped(t);
    table(SKY);
    strip("How often is it right?", 960, 100, 76, s, show.now.from, { seed: 37 });
    for (let i = 0; i < 91; i++) {
      const p = part(s, q.ninetyOne - 0.5 + i * 0.008, q.ninetyOne - 0.2 + i * 0.008);
      if (p <= 0) continue;
      const answered = i < 77 && t > q.seventySeven + i * 0.006;
      const right = i < 67 && t > q.sixtySeven + i * 0.006;
      const x = 150 + (i % 13) * 74;
      const y = 260 + Math.floor(i / 13) * 84;
      at(x, y, 0, land(p), () => {
        c.beginPath();
        c.arc(0, 0, 29, 0, 7);
        c.fillStyle = right ? BLUE : answered ? RED : PAPER;
        c.fill();
        c.lineWidth = 4;
        c.strokeStyle = INK;
        c.stroke();
        if (right) pen([[-12, 0], [-3, 10], [13, -11]], 1, 6, PAPER); // prettier-ignore
      });
    }
    const line = (big, small, y, from, seed, color = PAPER, ink = INK) => {
      strip(big, 1230, y, 74, s, from, { seed, color, ink });
      if (t > from + 0.15) words(small, 1345, y, 40, { align: "left", weight: 700 });
    };
    line("91", "the law answers these", 260, q.ninetyOne, 51);
    line("77", "got an answer", 410, q.seventySeven, 52);
    line("67", "fully right", 560, q.sixtySeven, 53, BLUE, PAPER);
    for (let i = 0; i < 16; i++) {
      const p = part(s, q.sixteen - 0.3 + i * 0.02, q.sixteen + i * 0.02);
      if (p <= 0) continue;
      at(1172 + (i % 8) * 74, 715 + Math.floor(i / 8) * 80, 0, land(p), () => {
        c.beginPath();
        c.arc(0, 0, 27, 0, 7);
        const good = i < 14 && t > q.fourteen + i * 0.02;
        c.fillStyle = good ? BLUE : t > q.fourteen + 0.3 ? RED : PAPER;
        c.fill();
        c.lineWidth = 4;
        c.strokeStyle = INK;
        c.stroke();
        if (good) pen([[-11, 0], [-3, 9], [12, -10]], 1, 6, PAPER); // prettier-ignore
      });
    }
    strip("14 of 16 rightly refused", 1440, 895, 46, s, q.fourteen + 0.3, {
      seed: 54,
      color: MARKER,
    });
  },

  free(t, q) {
    const s = stepped(t);
    table(BLUE, true);
    slap(s, show.now.from, 560, 470, -0.03, 55, () => {
      cut(740, 440, 55);
      words("Subscription", 0, -10, 84, { font: display });
      cross(0, 0, 150, part(t, show.now.from + 0.35, show.now.from + 0.75), 22);
    });
    slap(s, q.apiKey, 1370, 470, 0.03, 56, () => {
      cut(740, 440, 56);
      words("API key to buy", 0, -10, 72, { font: display });
      cross(0, 0, 150, part(t, q.apiKey + 0.35, q.apiKey + 0.75), 22);
    });
  },

  end(t, q) {
    const s = stepped(t);
    table(SKY);
    words("Kaghaz", 835, 200, 170, { font: display });
    words("کاغذ", 1330, 185, 125, { font: urdu, color: RED });
    strip("Ask the law.", 620, 430, 76, s, q.askLaw, { seed: 91 });
    strip("Get the page.", 1290, 430, 76, s, q.getPage, { seed: 92, turn: 0.02, color: MARKER });
    strip("github.com/Ahsan-Faraz/Kaghaz", 960, 650, 62, s, q.link, {
      seed: 94,
      color: BLUE,
      ink: PAPER,
      font: type,
      weight: 700,
      turn: 0.008,
    });
    c.save();
    c.globalAlpha = part(t, q.advice, q.advice + 0.4);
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
  show.now = one;
  if (one.art) await ART[one.art](t, show.cues);
  else {
    const at = sceneTime(one.path, t);
    let frame = one.frames[0];
    for (const f of one.frames) if (f.at <= at) frame = f;
    const image = await picture(`${one.scene}/${frame.file}`);
    c.save();
    for (const { from, x, y, by, back = 1e9, to = from + 0.9 } of one.zooms ?? []) {
      const z = mix(1, by, smooth(part(t, from, to)) * (1 - smooth(part(t, back, back + 0.5))));
      c.translate(x, y);
      c.scale(z, z);
      c.translate(-x, -y);
    }
    c.drawImage(image, 0, 0, W, H);
    for (const [x, y, rx, ry, from, until = 1e9] of one.rings ?? [])
      if (t < until) ring(x, y, rx, ry, part(t, from, from + 0.5));
    for (const [x0, y0, x1, y1, from] of one.lines ?? [])
      pen([[x0, y0], [x1, y1]], part(t, from, from + 0.5), 6, RED); // prettier-ignore
    c.restore();
    for (const [text, x, y, from, options = {}] of one.notes ?? [])
      if (t < (options.until ?? 1e9))
        strip(text, x, y, options.size ?? 60, stepped(t), from, { seed: 260, ...options });
    for (const [from, until] of one.waits ?? [])
      if (t >= from && t < until) {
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
