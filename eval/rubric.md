# Answer-correctness judge rubric

Scored 0-2 per expected answer point, at temperature 0 (prompt: `src/kaghaz_eval/prompts/judge.v1.md`). The score of an answer is its share of the possible points.

| Score | Meaning |
|---|---|
| 2 | The point is stated correctly, with its conditions |
| 1 | Right but incomplete: one of two alternatives, a missing condition, a number without its unit |
| 0 | Missing or wrong. A wrong rate, amount, date or period is always 0 |

- **Code checks the numbers too:** if a figure of the expected point is not in the answer, the point gets at most 1, whatever the judge says.
- **The judge is the same 8B model that writes the answers**, so it can share its mistakes. Every full run first compares it with 42 answers scored by hand (`judge_labels.jsonl`) and prints how often they agree.
- **The hand labels** were made by the AI assistant that builds Kaghaz, before the judge saw the answers. No tax professional has checked them (`labelled_by`). They were picked to include many wrong answers, so they show how the judge does on hard cases, not how often Kaghaz is right.
- **Do not tune the prompt on these labels.** If the prompt changes, label new answers.

Checks that need no judge (`kaghaz-eval answers`):

| Check | Meaning | What it cannot see |
|---|---|---|
| Refused / answered when it should | Compared with `should_refuse` | Whether the answer is right |
| Key figures right | Every number of the expected answer is in the shown answer | Wrong wording around a right number |
| Cites the expected passage | A shown claim cites a passage listed in the golden case | Other passages that also prove it |
| Fully supported (own verifier) | The pipeline's own checking step agreed | Mistakes the same model makes twice |
