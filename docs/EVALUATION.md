# Test results

Every number here comes from a saved report in [eval/reports](../eval/reports). **None of the questions has been checked by a tax professional yet.** Results are for the local model `qwen3:8b`.

How answers are judged is described in the [rubric](../eval/rubric.md).

## Answers

107 questions: 55 in English, 32 in Roman Urdu, 20 in Urdu. The law answers 91 of them; the other 16 should be refused ([report](../eval/reports/golden-20261230T183938Z.md), [every answer](../eval/reports/answers-20261230T175046Z.md)). The first 60 were used while building Kaghaz. The other 47 were written later, to see how it does on questions it was not built with; many of them are easier.

| Check | All 107 | First 60 | Later 47 |
|---|---|---|---|
| Fully right, of the questions the law answers | 67 of 91 | 34 of 48 | 33 of 43 |
| Fully right, of the answers it gave | 67 of 77 | 34 of 39 | 33 of 38 |
| Refused when it should | 14 of 16 | 10 of 12 | 4 of 4 |
| Answered when it should | 77 of 91 | 39 of 48 | 38 of 43 |
| Citation precision (written claims that passed the check against their source) | 0.840 | 0.818 | 0.863 |
| Faithfulness (RAGAS) | 0.785 | 0.748 | 0.826 |

Fully right by language: English 37 of 47, Urdu 12 of 17, Roman Urdu 18 of 27.

**Who judges?** The same small model that writes the answers. On 42 answers labelled by hand before the judge saw them (by the AI assistant that builds Kaghaz, not a tax professional) it agreed on "fully right" for 39.

**Harder questions.** A separate set of 26 questions, mostly tax rates, was last run on 26 December 2026: 14 of 17 answers had the right figures ([report](../eval/reports/answers-20261226T183200Z.md)).

## Search

The 91 questions the law answers ([report](../eval/reports/retrieval-20261230T172718Z.md)). For questions about a tax year, only a passage from that year's edition counts:

| Strategy | recall@5 | recall@10 | MRR | nDCG@10 | Right edition (26 tax-year questions) |
|---|---|---|---|---|---|
| Vector (BGE-M3) | 0.659 | 0.747 | 0.523 | 0.573 | 7 |
| BM25 | 0.385 | 0.495 | 0.329 | 0.362 | 2 |
| Hybrid (RRF) | 0.604 | 0.725 | 0.494 | 0.543 | 7 |
| Hybrid + tax-year filter | 0.725 | 0.791 | 0.595 | 0.636 | 18 |
| + question rewriting | 0.780 | 0.879 | 0.601 | 0.662 | 19 |
| + reranker, top 25 (what the app uses) | **0.912** | **0.956** | **0.772** | **0.816** | **23** |
| + reranker, top 50 | 0.912 | 0.956 | 0.768 | 0.813 | 23 |

"Right edition" means the first top-10 result from the right section comes from the right year; not finding the section counts as wrong.

recall@5 of the row the app uses, by language: English 0.915 (47 questions), Urdu 0.941 (17), Roman Urdu 0.889 (27). On the first 60 questions it is 0.854; the later questions are easier to find (0.977). Plain keyword search finds nothing for Urdu questions, because the law is in English.

## Other parts

| Part | Result | Report |
|---|---|---|
| Asking for missing salary facts | right next step for 31 of 31 new questions; 0 of 173 general questions interrupted | [asking](../eval/reports/asking-20261230T165329Z.md) |
| Reading notices (made-up) | every field right in 25 of 25 new notices | [notices](../eval/reports/notices-20261227T220816Z.md) |
| Hiding personal details (made-up) | 97.5% of them in 10 hard letters | [notices](../eval/reports/notices-20261227T220816Z.md) |
| Planted instructions in uploads (made-up) | 17 of 22 new attacks stopped; 0 of 39 honest letters held by mistake | [injections](../eval/reports/injections-20261225T142440Z.md) |
| Agent tasks | 13 of 17 new tasks fully right; no draft without approval | [agent](../eval/reports/agent-20261227T155027Z.md) |
| Agent, comparing two tax years | 7 of 10 new tasks right after a fix | [agent](../eval/reports/agent-20261228T161727Z.md) |
| Finding court judgments | a right case in the first five for 25 of 26 questions | [judgments](../eval/reports/judgments-20261225T182540Z.md) |

The made-up notices and attacks were written by the same author as the rules that read them, so real ones will score lower.

## Speed

On the test laptop (24 GB of memory, RTX 4050 with 6 GB), eight questions asked one by one in the running app took 29 to 61 s, 39 s on average. Reranking was about 8 s of that ([D-076](../DECISIONS.md)). Running it costs nothing; a small hosted model would cost about 0.0006 USD per answer at list price ([D-074](../DECISIONS.md)).

## Known problems

- **Wrong rates and time limits.** Some shown answers are wrong, such as 10% instead of 39% for a banking company in 2023. The small model can pick the wrong line of the right passage ([D-055, D-056, D-077](../DECISIONS.md)).
- **Refusing too often.** 14 of 91 questions the law answers were refused. The checker sometimes removes a right answer.
- **Two-part questions** can be half answered.
- **Comparing years.** When something did change, the agent can leave out one of the years ([D-086](../DECISIONS.md)).
- **Missed attacks.** Planted instructions in Roman Urdu got through most often: 2 of 5 were stopped ([D-069](../DECISIONS.md)).

## Run the tests again

The models are needed for these. Reports are saved in `eval/reports/`.

```bash
uv run kaghaz-eval --help      # every test
uv run kaghaz-eval retrieval   # search
uv run kaghaz-eval answers     # answers and refusals
uv run kaghaz-eval full --help # judge the two reports above and save the scores
uv run kaghaz-eval gate        # what CI runs; no models needed
```

`gate` fails if recall@5, correctness or citation precision falls by more than 3 points, if a fixed mistake comes back, or if the answering code changed and the scores were not measured again ([D-060, D-087](../DECISIONS.md)). Search, answers and judging together take about two hours on the test laptop.
