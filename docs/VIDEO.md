# Video script

The words of the recorded film (2:20). The website clips are real recordings of the running app; long waits are cut and marked.

The numbers near the end are from the test of 23 December 2026 on 28 questions ([report](../eval/reports/answers-20261223T214912Z.md)). A larger test of 107 questions came later: see [EVALUATION.md](EVALUATION.md). Use those numbers if the film is recorded again.

## 0:00 The problem

Pakistan's income tax law is 839 pages long. And it's amended almost every year. So how do you find the one correct answer?

## 0:10 What Kaghaz is

This is Kaghaz. You ask a tax question in English, Urdu or Roman Urdu. It answers from the official law, and shows you the page.

## 0:20 Why the year matters

Say you sell a property for 4 crore rupees. In tax year 2023, the advance tax was 8 lakh. In 2026, 18 lakh. In 2027, 11 lakh. Same sale. Different year. Different tax.

## 0:37 A question in Roman Urdu

Let's try it. How long must sales tax records be kept? I'll ask in Roman Urdu. Six years. But don't just trust it. Press the number, and the law opens, with the exact lines highlighted.

## 0:51 The same question, two years

Now, the same question for two different years. For 2024, the advance tax on selling property is 3%. For 2027, it's 2.75%. Each answer comes from the law of its own year.

## 1:05 Urdu, and a refusal

It works in Urdu too. When does the tax year end? The 30th of June. And if I ask something tax law doesn't cover, like the ID card fee? It refuses. For tax, no answer is better than a made-up one.

## 1:21 A mistake, and what happens to it

It isn't perfect. Here, it says 10% tax is deducted from a sportsperson's contract payment. The law says 15%. So I report it. Kaghaz suggests what went wrong, and a person makes the final decision. Then the mistake can be saved as a test. So once it's fixed, it stays fixed.

## 1:42 How it works

Here's how it works. Your question. A search through the law. A filter for the right year. An answer. And a second check against the source.

## 1:51 Results

I measured it, too. On 28 newer test questions, 24 had an answer in the law. It found the right passage for all 24. It answered 20 of them, and 17 had the right figures. A tax professional hasn't reviewed these questions yet.

## 2:08 Where to get it

Kaghaz is free, open source, and runs on your own computer. The link is below. It gives general information, not tax advice.

## Record it again

Kaghaz must be running. In `web`, `node scripts/demo/record.mjs <folder>` records the clips; it stops if an answer differs from the script. `scripts/demo/film.mjs` puts them together with the voiceover. The pictures in the README come from `node scripts/screenshots.mjs <made-up notice.pdf>`.
