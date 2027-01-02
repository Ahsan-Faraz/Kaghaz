// What the film shows and when. Every moment is tied to the spoken words, not to the clock.

/** The captions, as they are spoken. */
const LINES = `
Pakistan's income tax law is 839 pages long.
And it's amended almost every year.
So how do you find the one correct answer?
This is Kaghaz.
It answers tax questions from the official law, and shows you the page.
It reads tax notices. It searches court judgments.
And it runs on your own computer.
Why does the year matter?
Say you sell a property for 4 crore rupees.
In tax year 2023, the advance tax was 8 lakh.
In 2026, 18 lakh.
In 2027, 11 lakh.
Same sale. Different year. Different tax.
So why not just ask ChatGPT, or Claude?
They're great tools, and they know far more topics.
Kaghaz does one job: Pakistani tax.
It keeps each year's law separately, so it can search the year you ask about.
It checks its answer against the source,
and opens the official page with the lines marked.
It tracks the deadline on your notice.
And the AI runs on your own computer,
so a client's papers don't have to go to an AI company.
So use them for general help.
Use Kaghaz when you need to see the proof.
Let's ask one, in Roman Urdu.
How long must sales tax records be kept?
Six years.
But don't just trust it.
Press the number, and the law opens, with the exact lines highlighted.
Now the same question for two years. Advance tax on selling property.
For 2024, 3%.
For 2027, 2.75%.
Each answer comes from the law of its own year.
It works in Urdu too. When does the tax year end?
The 30th of June.
And if I ask something tax law doesn't cover, like the ID card fee?
It refuses. No answer is better than a made-up one.
Sometimes it asks you first. Say your salary is 2 lakh a month.
Before giving a figure, it asks: does that include a medical allowance?
Because that can change the tax.
Then code does the calculation, not the AI.
And when a court strikes down a section, Kaghaz warns you.
Section 7E is still printed in the law book.
But in May 2026, the court struck it down.
Now, the letter nobody wants. A tax notice.
Upload the PDF. Kaghaz shows the deadline first.
Then the amount, what you must do, and which section of the law it uses.
This one is made up.
It can explain the notice in Urdu.
And it can draft a reply, with blanks for you to fill in.
It never sends anything.
For bigger jobs, there's an agent.
Say: explain this notice, and draft a reply.
You see every step it takes.
And before it drafts anything, it stops, and asks you.
You can also search court judgments.
Describe the case in your own words,
and read the court's own paragraph on the page.
Your firm can add its own case files too. Only your firm can find them.
These are private papers.
So security isn't an extra here. It's built in.
First, hiding. Before the AI reads a notice, Kaghaz looks for names,
ID cards, phone numbers and addresses, and replaces them with labels.
The originals are stored encrypted.
Second, walls. Here, another firm signs in,
and tries to open our notice by its exact link.
Nothing. The database itself blocks it.
Third, tricks. This letter looks normal.
But there's white text hidden on the page, telling the AI to ignore its instructions.
Kaghaz catches it, and holds the file. A person decides.
Fourth, limits. The agent can't send anything.
Code decides what it may do, and after 8 steps, it stops.
Fifth, control. Each person gets a role.
You can turn off an account, or cancel a key.
And every important action is written in a log that nobody can edit in the app.
No system is perfect.
In our test with 22 new made-up attacks, it stopped 17.
So there's more than one layer.
It still makes mistakes. Here, it refuses a question the law does answer.
So I report it.
Kaghaz suggests what went wrong, and a person makes the final decision.
Then the mistake can be saved as a test. So once it's fixed, it stays fixed.
How often is it right? The law answers 91 of our test questions.
It answered 77 of them, and 67 were fully right.
It should have refused 16 others, and it refused 14.
The AI model itself judged those answers,
and a tax professional hasn't reviewed them yet.
So always check the page.
And all of it is open source. The code, the tests, even the known problems.
Anyone can read it, run it, and improve it.
If you share a changed version, you share its code too.
No subscription, and no API key to buy.
You can also connect a program like Claude Desktop, with a key that can only read.
Just remember, what that program reads leaves your computer.
Kaghaz. Ask the law. Get the page.
The link is below.
It gives general information, not legal or tax advice.
`
  .trim()
  .split("\n");

const plain = (word) => word.toLowerCase().replace(/[^a-z0-9]/g, "");

/** How alike two words are, from 0 to 1, by shared pairs of letters. */
function alike(a, b) {
  if (a === b) return 1;
  const pairs = (w) =>
    Array.from({ length: Math.max(0, w.length - 1) }, (_, i) => w.slice(i, i + 2));
  const [x, y] = [pairs(a), pairs(b)];
  const shared = x.filter((p) => y.includes(p)).length;
  return x.length + y.length ? (0.9 * 2 * shared) / (x.length + y.length) : 0;
}

/** Gives every caption word the time at which it was heard. */
function align(tokens, heard) {
  const gap = -0.4;
  const best = [Array.from({ length: heard.length + 1 }, (_, j) => j * gap)];
  for (let i = 1; i <= tokens.length; i++) {
    best.push([i * gap]);
    for (let j = 1; j <= heard.length; j++)
      best[i].push(
        Math.max(
          best[i - 1][j - 1] + alike(tokens[i - 1], heard[j - 1].word) * 2 - 0.9,
          best[i - 1][j] + gap,
          best[i][j - 1] + gap,
        ),
      );
  }
  const times = new Array(tokens.length).fill(null);
  let matched = 0;
  for (let i = tokens.length, j = heard.length; i > 0 && j > 0;) {
    const same = alike(tokens[i - 1], heard[j - 1].word);
    if (Math.abs(best[i][j] - (best[i - 1][j - 1] + same * 2 - 0.9)) < 1e-9) {
      times[i - 1] = heard[j - 1].from;
      if (same > 0.5) matched++;
      i--;
      j--;
    } else if (Math.abs(best[i][j] - (best[i - 1][j] + gap)) < 1e-9) i--;
    else j--;
  }
  for (let i = 0; i < times.length; i++) {
    if (times[i] !== null) continue;
    const next = times.findIndex((t, k) => k > i && t !== null);
    const before = times[i - 1] ?? 0;
    times[i] = next < 0 ? before + 0.3 : before + (times[next] - before) / (next - i + 1);
  }
  return { times, matched };
}

/** The film's plan for a voice whose words were heard at `words` ([from, to, word]). */
export function plan(words, seconds) {
  const heard = words
    .flatMap(([from, , text]) => text.split(/[\s-]+/).map((w) => ({ from, word: plain(w) })))
    .filter((w) => w.word);
  const tokens = [];
  const starts = LINES.map((line) => {
    const first = tokens.length;
    tokens.push(
      ...line
        .split(/[\s-]+/)
        .map(plain)
        .filter(Boolean),
    );
    return first;
  });
  const { times, matched } = align(tokens, heard);

  /** When `phrase` is spoken, looking only after the caption that starts with `after`. */
  const at = (phrase, after) => {
    const wanted = phrase.split(/[\s-]+/).map(plain);
    const line = after ? LINES.findIndex((l) => l.startsWith(after)) : 0;
    if (line < 0) throw new Error(`no caption starts with: ${after}`);
    for (let i = starts[line]; i <= tokens.length - wanted.length; i++)
      if (wanted.every((w, k) => tokens[i + k] === w)) return times[i];
    throw new Error(`not in the captions: ${phrase}`);
  };

  const cues = {
    long: at("long"),
    amended: at("amended"),
    how: at("So how do"),
    correct: at("correct"),
    matter: at("Why does"),
    sell: at("Say you sell"),
    y23: at("In tax year 2023"),
    l8: at("8 lakh"),
    y26: at("In 2026"),
    l18: at("18 lakh"),
    y27: at("In 2027"),
    l11: at("11 lakh"),
    same: at("Same sale"),
    diffYear: at("Different year"),
    diffTax: at("Different tax"),
    why: at("So why not"),
    chatgpt: at("ChatGPT"),
    claude: at("Claude"),
    great: at("They're great"),
    topics: at("topics"),
    one: at("Kaghaz does one"),
    keeps: at("It keeps each"),
    checks: at("It checks its"),
    opens: at("and opens the"),
    tracks: at("It tracks"),
    runs: at("And the AI runs"),
    general: at("So use them"),
    proof: at("Use Kaghaz when"),
    printed: at("still printed"),
    may: at("May 2026"),
    struck: at("the court struck"),
    builtIn: at("built in"),
    names: at("names", "First, hiding"),
    cards: at("ID cards"),
    phones: at("phone numbers"),
    addresses: at("addresses"),
    labels: at("replaces"),
    encrypted: at("originals"),
    normal: at("looks normal"),
    hiddenText: at("white text"),
    ignore: at("ignore its"),
    cantSend: at("The agent can't"),
    codeDecides: at("Code decides"),
    eight: at("8 steps"),
    stops: at("stops", "Code decides"),
    attacks: at("22 new"),
    stopped: at("stopped 17"),
    layer: at("more than one layer"),
    ninetyOne: at("91 of"),
    seventySeven: at("77 of"),
    sixtySeven: at("67 were"),
    sixteen: at("16 others"),
    fourteen: at("14", "It should have"),
    apiKey: at("no API key"),
    askLaw: at("Ask the law"),
    getPage: at("Get the page"),
    link: at("The link is"),
    advice: at("It gives general"),
  };
  const red = { color: "#c0261b", ink: "#fcfbf7" };
  const note = { color: "#ffe27a" };
  const bottom = (from, more = {}) => ({ from, x: 900, y: 960, by: 1.4, ...more });

  // `path` pairs a film time with a scene time; two scene times at one film time hide a wait.
  const t = {
    ask: at("Let's ask one"),
    six: at("Six years"),
    press: at("Press the number"),
    lines: at("with the exact lines"),
    years: at("Now the same question"),
    y24: at("For 2024"),
    y27: at("For 2027"),
    each: at("Each answer"),
    urdu: at("It works in Urdu"),
    june: at("The 30th"),
    nadra: at("And if I ask"),
    refuses: at("It refuses"),
    salary: at("Sometimes it asks"),
    asks: at("it asks does"),
    because: at("Because that"),
    code: at("Then code does"),
    court: at("And when a court"),
    sevenE: at("Section 7E"),
    letter: at("Now the letter"),
    upload: at("Upload the PDF"),
    deadline: at("deadline first"),
    amount: at("Then the amount"),
    must: at("what you must do"),
    which: at("which section"),
    madeUp: at("This one is"),
    explain: at("It can explain"),
    draft: at("And it can draft"),
    never: at("It never sends"),
    agent: at("For bigger jobs"),
    say: at("Say explain"),
    step: at("You see every"),
    before: at("And before it"),
    search: at("You can also search"),
    read: at("and read the"),
    firm: at("Your firm can add"),
    only: at("Only your firm"),
    private: at("These are private"),
    first: at("First hiding"),
    second: at("Second walls"),
    tries: at("and tries to"),
    nothing: at("Nothing The"),
    database: at("The database"),
    third: at("Third tricks"),
    catches: at("Kaghaz catches"),
    person: at("A person decides"),
    fourth: at("Fourth"),
    fifth: at("Fifth"),
    turnOff: at("You can turn off"),
    cancel: at("or cancel"),
    log: at("And every important"),
    perfect: at("No system"),
    mistakes: at("It still makes"),
    refusesIt: at("it refuses a"),
    doesAnswer: at("the law does answer"),
    report: at("So I report"),
    suggests: at("Kaghaz suggests"),
    final: at("and a person makes"),
    saved: at("Then the mistake"),
    often: at("How often"),
    judged: at("The AI model itself"),
    reviewed: at("and a tax professional"),
    always: at("So always check"),
    open: at("And all of it"),
    anyone: at("Anyone can read"),
    share: at("If you share"),
    free: at("No subscription"),
    connect: at("You can also connect"),
    remember: at("Just remember"),
    end: at("Kaghaz Ask"),
    thisIs: at("This is Kaghaz"),
    notices: at("It reads tax"),
    judgments: at("It searches"),
    own: at("And it runs on"),
  };
  const early = 0.12; // a scene is there just before its first word
  const clip = (from, scene, path, more = {}) => ({ from: from - early, scene, path: [[from - early, path[0][1]], ...path.slice(1)], ...more }); // prettier-ignore
  const art = (from, name) => ({ from: from - early, art: name });
  const sections = [
    { from: -0.6, art: "pile" },
    clip(t.thisIs, "landing", [
      [0, 0.5],
      [t.notices, 8],
    ]),
    clip(t.notices, "notice", [
      [0, 74.3],
      [t.judgments, 76.5],
    ]),
    clip(t.judgments, "judgments", [
      [0, 16.2],
      [t.own, 18],
    ]),
    clip(
      t.own,
      "landing",
      [
        [0, 17],
        [cues.matter, 21],
      ],
      {
        notes: [["On your own computer", 620, 880, t.own + 0.4, { size: 72, ...note }]],
      },
    ),
    art(cues.matter, "bars"),
    art(cues.why, "why"),
    clip(
      t.ask,
      "roman",
      [
        [0, 1.4],
        [t.six - 0.9, 7.6],
        [t.six - 0.25, 8.4],
        [t.six - 0.25, 29.3],
        [t.press, 31.6],
        [t.press + 1, 32.9],
        [t.lines, 36.5],
      ],
      {
        // prettier-ignore
        zooms: [bottom(t.six - 0.1, { back: t.press + 0.7 })],
        waits: [[t.six - 1.4, t.six - 0.25]],
      },
    ),
    art(t.lines, "lawPage"),
    clip(
      t.years,
      "years",
      [
        [0, 2.4],
        [t.y24 - 0.6, 7.6],
        [t.y24 - 0.2, 8.5],
        [t.y24 - 0.2, 46.2],
        [t.y27 - 0.1, 48.2],
        [t.y27 - 0.1, 78],
        [t.urdu, 82],
      ],
      {
        // prettier-ignore
        zooms: [
        bottom(t.y24, { back: t.y27 - 0.6 }),
        { from: t.y27 + 0.1, x: 800, y: 560, by: 1.3 },
      ],
        waits: [[t.y24 - 1.2, t.y24 - 0.2]],
        notes: [
          ["Tax year 2024: 3%", 1480, 180, t.y24 + 1, { until: t.y27 - 0.1, size: 62, ...note }],
          ["Tax year 2027: 2.75%", 1440, 180, t.y27 + 1.2, { size: 62, ...note }],
        ],
      },
    ),
    clip(
      t.urdu,
      "urdu",
      [
        [0, 0.4],
        [t.june - 0.8, 5.6],
        [t.june - 0.2, 6.6],
        [t.june - 0.2, 44],
        [t.nadra, 46],
      ],
      {
        // prettier-ignore
        zooms: [{ from: t.june, x: 1300, y: 960, by: 1.5 }],
        waits: [[t.june - 1.3, t.june - 0.2]],
      },
    ),
    clip(
      t.nadra,
      "refuse",
      [
        [0, 1.4],
        [t.refuses - 0.7, 7.3],
        [t.refuses - 0.2, 8.6],
        [t.refuses - 0.2, 26.3],
        [t.salary, 30],
      ],
      {
        // prettier-ignore
        zooms: [bottom(t.refuses)],
        waits: [[t.refuses - 1.2, t.refuses - 0.2]],
      },
    ),
    clip(
      t.salary,
      "salary",
      [
        [0, 1.6],
        [t.asks - 1, 6.5],
        [t.asks - 0.2, 8],
        [t.asks - 0.2, 11.6],
        [t.because, 13.6],
        [t.code - 0.3, 14.4],
        [t.code - 0.2, 15.9],
        [t.court, 21],
      ],
      {
        // prettier-ignore
        zooms: [bottom(t.asks, { back: t.because })],
        notes: [["Worked out by code", 1500, 180, t.code + 0.6, { size: 62, ...note }]],
      },
    ),
    clip(
      t.court,
      "ruling",
      [
        [0, 43.6],
        [t.sevenE, 48],
      ],
      {
        zooms: [bottom(t.court + 0.3)],
      },
    ),
    art(t.sevenE, "struck"),
    art(t.letter, "letter"),
    clip(
      t.upload,
      "notice",
      [
        [0, 2.2],
        [t.deadline - 1.6, 9.3],
        [t.deadline - 1.1, 11],
        [t.deadline - 1.1, 73.9],
        [t.amount, 76],
        [t.which - 0.2, 76.5],
        [t.which - 0.2, 82.4],
        [t.explain, 84],
      ],
      {
        // prettier-ignore
        waits: [[t.deadline - 1.9, t.deadline - 1.1]],
        rings: [
          [630, 455, 330, 70, t.deadline, t.amount],
          [400, 890, 160, 50, t.amount + 0.4, t.which - 0.2],
          [940, 735, 620, 72, t.must + 0.1, t.which - 0.2],
          [430, 228, 170, 52, t.which + 0.3, 1e9],
        ],
        notes: [["A made-up notice", 1480, 850, t.madeUp, { size: 62, ...note }]],
      },
    ),
    clip(
      t.explain,
      "urduNotice",
      [
        [0, 2.6],
        [t.explain + 0.6, 4.6],
        [t.explain + 0.6, 45.6],
        [t.draft, 48],
      ],
      {
        // prettier-ignore
        zooms: [{ from: t.explain + 0.4, to: t.explain + 1, x: 1250, y: 380, by: 1.4 }],
      },
    ),
    clip(
      t.draft,
      "notice",
      [
        [0, 93],
        [t.draft + 1, 95],
        [t.never, 98.3],
        [t.agent, 100.3],
      ],
      {
        notes: [["Never sent by Kaghaz", 1440, 870, t.never, { size: 66, ...red }]],
      },
    ),
    clip(
      t.agent,
      "task",
      [
        [0, 1.8],
        [t.say, 4.6],
        [t.step - 0.4, 8.6],
        [t.step - 0.1, 8.8],
        [t.step - 0.1, 45.2],
        [t.search, 50],
      ],
      {
        // prettier-ignore
        zooms: [
        { from: t.step + 0.1, x: 860, y: 560, by: 1.25, back: t.before },
        { from: t.before + 0.2, x: 860, y: 900, by: 1.3 },
      ],
        waits: [[t.step - 1, t.step - 0.1]],
        rings: [[650, 764, 370, 42, t.before + 1.6]],
      },
    ),
    clip(
      t.search,
      "judgments",
      [
        [0, 1.8],
        [t.read - 1.1, 7.4],
        [t.read - 0.2, 10.2],
        [t.read - 0.2, 16],
        [t.firm, 20],
      ],
      {
        // prettier-ignore
        zooms: [{ from: t.read + 0.3, x: 1640, y: 900, by: 1.45 }],
      },
    ),
    clip(
      t.firm,
      "caseFile",
      [
        [0, 2.2],
        [t.only - 0.3, 6.6],
        [t.only - 0.2, 19.9],
        [t.private, 24],
      ],
      {
        // prettier-ignore
        zooms: [{ from: t.only, x: 600, y: 900, by: 1.25 }],
      },
    ),
    art(t.private, "locked"),
    art(t.first, "hide"),
    clip(
      t.second,
      "rival",
      [
        [0, 2.2],
        [t.tries - 0.5, 8.6],
        [t.tries - 0.1, 10],
        [t.nothing - 0.3, 12.9],
        [t.nothing - 0.2, 13.8],
        [t.database, 16],
      ],
      {
        // prettier-ignore
        zooms: [{ from: t.nothing, x: 330, y: 200, by: 1.7 }],
        notes: [["2  Walls", 250, 870, t.second, { size: 74, ...red, until: t.nothing }]],
      },
    ),
    art(t.database, "wall"),
    art(t.third, "trick"),
    clip(
      t.catches,
      "planted",
      [
        [0, 17.8],
        [t.person - 0.2, 20.5],
        [t.person - 0.2, 28],
        [t.fourth, 30],
      ],
      {
        // prettier-ignore
        rings: [[950, 712, 620, 80, t.catches + 0.6, t.person - 0.25]],
        notes: [["Held", 1690, 300, t.catches + 1, { size: 92, ...red, turn: 0.08, until: t.person - 0.25 }]], // prettier-ignore
      },
    ),
    art(t.fourth, "limits"),
    clip(
      t.fifth,
      "people",
      [
        [0, 7.5],
        [t.turnOff - 0.1, 10.8],
        [t.turnOff, 17.4],
        [t.cancel - 0.1, 22.8],
      ],
      {
        // prettier-ignore
        notes: [["5  Control", 1560, 850, t.fifth, { size: 74, ...red, until: t.turnOff }]],
      },
    ),
    clip(t.cancel, "keys", [
      [0, 15.2],
      [t.cancel + 0.5, 15.8],
      [t.log, 18.2],
    ]),
    clip(t.log, "activity", [
      [0, 2.8],
      [t.log + 1.2, 4.2],
      [t.perfect, 9],
    ]),
    art(t.perfect, "attacks"),
    clip(
      t.mistakes,
      "mistake",
      [
        [0, 3],
        [t.refusesIt - 0.3, 6],
        [t.refusesIt - 0.2, 42.7],
        [t.doesAnswer, 44.4],
      ],
      {
        // prettier-ignore
        zooms: [bottom(t.refusesIt)],
      },
    ),
    art(t.doesAnswer, "missed"),
    clip(
      t.report,
      "mistake",
      [
        [0, 48.2],
        [t.suggests, 51.3],
        [t.suggests, 67],
        [t.final, 69],
        [t.saved - 0.1, 72.4],
        [t.saved, 74.6],
        [t.often, 78],
      ],
      {
        // prettier-ignore
        notes: [["Saved as a test", 1480, 850, t.saved + 0.8, { size: 66, ...note }]],
      },
    ),
    art(t.often, "score"),
    clip(
      t.judged,
      "scores",
      [
        [0, 0.3],
        [t.always, 1.2],
      ],
      {
        zooms: [{ from: t.judged, x: 300, y: 230, by: 1.35 }],
        lines: [
          [836, 338, 1049, 336, t.judged + 0.4],
          [97, 380, 960, 378, t.judged + 0.8],
          [97, 422, 704, 420, t.reviewed + 0.4],
        ],
      },
    ),
    clip(
      t.always,
      "roman",
      [
        [0, 38],
        [t.open, 40],
      ],
      {
        zooms: [{ from: t.always, x: 1500, y: 560, by: 1.35 }],
      },
    ),
    clip(
      t.open,
      "github",
      [
        [0, 15.5],
        [t.open + 1.6, 22],
        [t.anyone, 26.5],
        [t.share - 0.1, 31],
        [t.share, 43],
        [t.free, 46],
      ],
      {
        // prettier-ignore
        notes: [
        ["Open source", 1460, 850, t.open + 0.9, { size: 84, ...red, until: t.share - 0.1 }],
        ["AGPL-3.0 licence", 1460, 850, t.share + 0.3, { size: 66, ...note }],
      ],
      },
    ),
    art(t.free, "free"),
    clip(
      t.connect,
      "keys",
      [
        [0, 1],
        [t.remember, 7],
        [t.end, 9],
      ],
      {
        notes: [
          ["Read only", 1500, 400, at("only read"), { size: 72, ...note, until: t.remember }],
          ["This leaves your computer", 1350, 850, t.remember + 1, { size: 60, ...red }],
        ],
      },
    ),
    art(t.end, "end"),
  ];
  return {
    sections,
    cues,
    words: LINES.map((line, i) => [times[starts[i]], line]),
    end: seconds + 1.5,
    matched: [matched, tokens.length],
  };
}

export const START = -0.6;
