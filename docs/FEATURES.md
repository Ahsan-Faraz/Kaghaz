# How the bigger features work

## Court judgments

The **Judgments** page searches past tax cases by words, section, topic or court, and marks the matching paragraph on the printed page. A firm can add its own case files, which only that firm can find. Kaghaz shows the court's own words and never summarises a case.

When a court has struck down a section that the law book still prints, the answer starts with a warning and a link to the court's order. This list is kept by hand and has one entry so far: section 7E of the Income Tax Ordinance. The editions up to July 2025 print it as law; the June 2026 edition removes it and keeps the old words in a footnote.

On 26 questions over 38 judgments a right case was among the first five for 25, **not checked by a lawyer** ([report](../eval/reports/judgments-20261225T182540Z.md)). For a firm's own files the court, case number, date and topics are read automatically and must be checked: the date was right in only 26 of 38.

The published judgments are not part of the download, so a new installation starts without them. Their links are in [data/SOURCES.md](../data/SOURCES.md); put the files in `data/raw/judgments/` and run `docker compose exec worker kaghaz-corpus judgments --manifest /corpus/judgments.toml`.

## The agent

Give it a task on the **Tasks** page, or call `POST /api/v1/agent/runs` with a question, and a `notice_id` if it is about one of your notices. The agent picks its own steps: search the law, read a section, compare two tax years, read the notice, count a deadline, draft a reply. Each step is streamed as it happens.

Code, not the prompt, keeps it in bounds: your role decides which tools it has, it waits for your approval before it drafts a reply, it cannot send anything, and it stops after 8 steps or at a cost limit. A run that breaks off can be continued.

On 17 new tasks it got 13 fully right, **not reviewed by a tax professional** ([report](../eval/reports/agent-20261227T155027Z.md)). A draft was made only with approval in all 33 tasks, new and practice. A task takes about 2 steps and 33 s on the test laptop. Comparing two tax years was improved later: 7 of 10 further tasks right, 5 before ([report](../eval/reports/agent-20261228T161727Z.md)). **Known problem:** when something did change, the answer can leave out one of the years or name the wrong definition ([D-086](../DECISIONS.md)).

## Every mistake becomes a test

1. Someone chooses "Wrong answer?" under an answer or a finished task. ID, phone and account numbers are hidden, then the question, the answer, the law it used and a task's steps are saved. A mistake about one of your notices is reviewed too, but makes no test, because the notice is private.
2. An admin opens **Mistakes**, enters the right answer and the words of the law that prove it. Kaghaz suggests what failed: the stored law, the tax year, the search or the writing. The admin decides.
3. **Save test case** gives a file. Add it to the permanent test set and run the set (this needs the models):

   ```
   uv run kaghaz-eval add-regression path/to/report.json
   uv run kaghaz-eval regressions
   ```

4. CI runs `kaghaz-eval gate` on every change. It fails if a fixed mistake comes back, or if the answering code changed and the set was not run again. It also fails if recall@5, correctness or citation precision on the 107 questions falls by more than 3 points, or if they were not run again after a change (D-087).

These cases are never counted in the scores above (DECISIONS.md D-058 to D-060).
