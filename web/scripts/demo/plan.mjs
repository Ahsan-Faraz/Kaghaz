// What the film shows and when, in seconds of the voiceover (demo/voiceover.mp3).

/** Website clips: `path` pairs a film time with a scene time; a jump hides a wait. */
export const SECTIONS = [
  { from: -0.6, art: "pile" },
  { from: 10.3, scene: "landing", path: [[10.3, 0.3], [20.1, 16.5]] }, // prettier-ignore
  { from: 20.1, art: "bars" },
  {
    from: 36.7,
    scene: "roman",
    path: [[36.7, 0.3], [42.7, 8.8], [42.7, 54.9], [45.9, 57.2], [46.8, 59], [46.8, 60.3], [48, 61.4]], // prettier-ignore
    zoom: { from: 43, to: 44.6, back: 45.5, x: 960, y: 760, by: 1.22 },
    badge: [40.9, 42.7],
  },
  { from: 47.9, art: "lawPage" },
  {
    from: 50.7,
    scene: "years",
    path: [[50.7, 3], [54.1, 9.2], [54.1, 55.9], [58.3, 59.6], [58.3, 63], [59.9, 68.2], [59.9, 112.9], [65.3, 118.5]], // prettier-ignore
    badge: [52.3, 54.1],
  },
  {
    from: 65.3,
    scene: "urdu",
    path: [[65.3, 0.3], [69.4, "cut"], [69.4, "answer"], [71.5, "answer+2"]], // prettier-ignore
    zoom: { from: 69.5, to: 70.5, x: 960, y: 760, by: 1.25 },
    badge: [67.8, 69.4],
  },
  {
    from: 71.5,
    scene: "refuse",
    path: [[71.5, 0.3], [76.1, 9.1], [76.1, 52.9], [81.3, 58]], // prettier-ignore
    zoom: { from: 76.4, to: 78, x: 960, y: 760, by: 1.25 },
    badge: [74.4, 76.1],
  },
  {
    from: 81.3,
    scene: "mistake",
    path: [[81.3, 66.9], [84.6, 70]], // prettier-ignore
    zoom: { from: 81.6, to: 83, x: 960, y: 860, by: 1.25 },
  },
  { from: 84.5, art: "wrongRate" },
  {
    from: 90.1,
    scene: "mistake",
    path: [[90.1, 71.5], [91.6, 76.6], [91.6, 84.3], [92.9, 87.8], [95.8, 91.8], [97.6, 95.8], [101.6, 100.4]], // prettier-ignore
  },
  { from: 101.6, art: "steps" },
  {
    from: 111.4,
    scene: "scores",
    path: [[111.4, 0.3], [113, 2.8], [116.5, 6.2], [124.8, 10], [124.8, 1], [128.2, 1.1]], // prettier-ignore
    marks: "scores",
  },
  { from: 128.2, art: "end" },
];
export const END = 140;
export const START = -0.6;

export const WORDS = [
  [0.1, "Pakistan's income tax law is 839 pages long."],
  [4.78, "And it's amended almost every year."],
  [7.37, "So how do you find the one correct answer?"],
  [10.71, "This is Kaghaz."],
  [12.34, "You ask a tax question in English, Urdu or Roman Urdu."],
  [16.43, "It answers from the official law, and shows you the page."],
  [20.55, "Say you sell a property for 4 crore rupees."],
  [23.47, "In tax year 2023, the advance tax was 8 lakh."],
  [27.68, "In 2026, 18 lakh."],
  [30.23, "In 2027, 11 lakh."],
  [32.94, "Same sale. Different year."],
  [35.21, "Different tax."],
  [37.12, "Let's try it."],
  [38.16, "How long must sales tax records be kept?"],
  [40.86, "I'll ask in Roman Urdu."],
  [43.14, "Six years."],
  [44.43, "But don't just trust it."],
  [46.03, "Press the number, and the law opens, with the exact lines highlighted."],
  [51.02, "Now, the same question for two different years."],
  [54.09, "For 2024, the advance tax on selling property is 3%."],
  [58.91, "For 2027, it's 2.75%."],
  [62.17, "Each answer comes from the law of its own year."],
  [65.71, "It works in Urdu too."],
  [67.48, "When does the tax year end?"],
  [69.8, "The 30th of June."],
  [71.95, "And if I ask something tax law doesn't cover, like the ID card fee?"],
  [76.44, "It refuses."],
  [77.76, "For tax, no answer is better than a made-up one."],
  [81.71, "It isn't perfect."],
  [83.1, "Here, it says 10% tax is deducted from a sportsperson's contract payment."],
  [88.03, "The law says 15%."],
  [90.24, "So I report it."],
  [91.68, "Kaghaz suggests what went wrong, and a person makes the final decision."],
  [96.02, "Then the mistake can be saved as a test."],
  [98.83, "So once it's fixed, it stays fixed."],
  [102.01, "Here's how it works."],
  [103.33, "Your question. A search through the law. A filter for the right year."],
  [108.06, "An answer."],
  [109.06, "And a second check against the source."],
  [111.88, "I measured it, too."],
  [113.18, "On 28 newer test questions, 24 had an answer in the law."],
  [117.96, "It found the right passage for all 24."],
  [121, "It answered 20 of them, and 17 had the right figures."],
  [125.03, "A tax professional hasn't reviewed these questions yet."],
  [128.59, "Kaghaz is free, open source, and runs on your own computer."],
  [132.81, "The link is below."],
  [133.98, "It gives general information, not tax advice."],
];
