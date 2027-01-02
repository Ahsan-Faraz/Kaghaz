# Video script

The words of the recorded film (5:16), as spoken. The website clips are real recordings of the running app; long waits are cut and marked. The firms, the notices and the case file in it are made up.

The results in it come from the test of 107 questions and the test of 22 new attacks, both in [EVALUATION.md](EVALUATION.md). The questions were not reviewed by a tax professional, and the attacks are made up. The film says so.

"Still printed in the law book" is true of the editions up to July 2025, which the film shows. The edition of June 2026 removes section 7E and keeps its words in a footnote.

## 0:00 The problem

Pakistan's income tax law is 839 pages long. And it's amended almost every year. So how do you find the one correct answer?

## 0:10 What Kaghaz is

This is Kaghaz. It answers tax questions from the official law, and shows you the page. It reads tax notices. It searches court judgments. And it runs on your own computer.

## 0:21 Why the year matters

Why does the year matter? Say you sell a property for 4 crore rupees. In tax year 2023, the advance tax was 8 lakh. In 2026, 18 lakh. In 2027, 11 lakh. Same sale. Different year. Different tax.

## 0:38 Why not ask ChatGPT or Claude

So why not just ask ChatGPT, or Claude? They're great tools, and they know far more topics. Kaghaz does one job: Pakistani tax. It keeps each year's law separately, so it can search the year you ask about. It checks its answer against the source, and opens the official page with the lines marked. It tracks the deadline on your notice. And the AI runs on your own computer, so a client's papers don't have to go to an AI company. So use them for general help. Use Kaghaz when you need to see the proof.

## 1:10 A question in Roman Urdu

Let's ask one, in Roman Urdu. How long must sales tax records be kept? Six years. But don't just trust it. Press the number, and the law opens, with the exact lines highlighted.

## 1:21 The same question, two years

Now the same question for two years. Advance tax on selling property. For 2024, 3%. For 2027, 2.75%. Each answer comes from the law of its own year.

## 1:35 Urdu, and a refusal

It works in Urdu too. When does the tax year end? The 30th of June. And if I ask something tax law doesn't cover, like the ID card fee? It refuses. No answer is better than a made-up one.

## 1:47 It asks before it answers

Sometimes it asks you first. Say your salary is 2 lakh a month. Before giving a figure, it asks: does that include a medical allowance? Because that can change the tax. Then code does the calculation, not the AI.

## 2:01 A section the court struck down

And when a court strikes down a section, Kaghaz warns you. Section 7E is still printed in the law book. But in May 2026, the court struck it down.

## 2:11 A tax notice

Now, the letter nobody wants. A tax notice. Upload the PDF. Kaghaz shows the deadline first. Then the amount, what you must do, and which section of the law it uses. This one is made up. It can explain the notice in Urdu. And it can draft a reply, with blanks for you to fill in. It never sends anything.

## 2:31 The agent

For bigger jobs, there's an agent. Say: explain this notice, and draft a reply. You see every step it takes. And before it drafts anything, it stops, and asks you.

## 2:43 Court judgments

You can also search court judgments. Describe the case in your own words, and read the court's own paragraph on the page. Your firm can add its own case files too. Only your firm can find them.

## 2:55 Security

These are private papers. So security isn't an extra here. It's built in. First, hiding. Before the AI reads a notice, Kaghaz looks for names, ID cards, phone numbers and addresses, and replaces them with labels. The originals are stored encrypted. Second, walls. Here, another firm signs in, and tries to open our notice by its exact link. Nothing. The database itself blocks it. Third, tricks. This letter looks normal. But there's white text hidden on the page, telling the AI to ignore its instructions. Kaghaz catches it, and holds the file. A person decides. Fourth, limits. The agent can't send anything. Code decides what it may do, and after 8 steps, it stops. Fifth, control. Each person gets a role. You can turn off an account, or cancel a key. And every important action is written in a log that nobody can edit in the app.

## 3:56 What the security test showed

No system is perfect. In our test with 22 new made-up attacks, it stopped 17. So there's more than one layer.

## 4:04 A mistake, and what happens to it

It still makes mistakes. Here, it refuses a question the law does answer. So I report it. Kaghaz suggests what went wrong, and a person makes the final decision. Then the mistake can be saved as a test. So once it's fixed, it stays fixed.

## 4:20 How often it is right

How often is it right? The law answers 91 of our test questions. It answered 77 of them, and 67 were fully right. It should have refused 16 others, and it refused 14. The AI model itself judged those answers, and a tax professional hasn't reviewed them yet. So always check the page.

## 4:40 Open source

And all of it is open source. The code, the tests, even the known problems. Anyone can read it, run it, and improve it. If you share a changed version, you share its code too. No subscription, and no API key to buy.

## 4:56 Claude Desktop

You can also connect a program like Claude Desktop, with a key that can only read. Just remember, what that program reads leaves your computer.

## 5:05 The end

Kaghaz. Ask the law. Get the page. The link is below. It gives general information, not legal or tax advice.

## Record it again

Kaghaz must be running. From the project folder:

1. `uv run python web/scripts/demo/papers.py <folder>` writes the made-up notice, the letter with hidden text and the case file.
2. In `web`, `node scripts/demo/record.mjs <folder>` records the clips. It stops if an answer differs from the script.
3. `uv run python web/scripts/demo/art.py <folder>` makes the pictures of the law pages.
4. Save the voiceover's word times as `voice.json` in the folder: `{"seconds": 314.4, "words": [[from, to, "word"], …]}`. Any speech model that gives word times will do; this film used Whisper large-v3-turbo.
5. In `web`, `node scripts/demo/film.mjs <folder> <voiceover.mp3> <film.mp4>` puts it together. Every scene follows the spoken words (`plan.mjs`), so a new reading of the same script needs no new timings.

The pictures in the README come from `node scripts/screenshots.mjs <made-up notice.pdf>`.
