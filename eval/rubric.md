# Answer-correctness judge rubric

Scored 0-2 per expected answer point; judge temperature 0; judge validated against 30 hand labels before use.
Prompt version is stored in every eval run.

**Status: no judge yet.** It needs 30 answers labelled by hand first. Until then `run_eval answers` reports checks that need no judge:

| Check | Meaning | What it cannot see |
|---|---|---|
| Refused / answered when it should | Compared with `should_refuse` | Whether the answer is right |
| Key figures right | Every number of the expected answer is in the shown answer | Wrong wording around a right number |
| Cites the expected passage | A shown claim cites a passage listed in the golden case | Other passages that also prove it |
| Fully supported (own verifier) | The pipeline's own checking step agreed | Mistakes the same model makes twice |

Points for the judge: 2 = the point is stated correctly with its conditions; 1 = right but incomplete; 0 = missing or wrong. A wrong rate, amount or date is always 0.
