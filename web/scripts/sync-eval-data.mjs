// Copies measured results and sample answers from eval/reports into the website.
// Usage: node scripts/sync-eval-data.mjs golden-<time>
import { readFileSync, writeFileSync } from "node:fs";

const [judged] = process.argv.slice(2);
if (!judged) throw new Error("give the name of the judged report, without .json");
const text = (path) => readFileSync(new URL(`../../eval/${path}`, import.meta.url), "utf8");
const { cases: judgements, reports } = JSON.parse(text(`reports/${judged}.json`));
const { cases, config } = JSON.parse(text(`reports/${reports.answers}`));
const correctness = new Map(judgements.map((c) => [c.id, c.correctness]));
const golden = text("golden.jsonl").trim().split("\n").map(JSON.parse);
const newer = new Set(golden.filter((c) => c.tags.includes("batch-2")).map((c) => c.id));

const share = (all, right) => ({ right: all.filter(right).length, of: all.length });

function scores(chosen) {
  const covered = chosen.filter((c) => c.score.evidence_found !== null);
  const outside = chosen.filter((c) => c.score.evidence_found === null);
  const answered = covered.filter((c) => !c.score.refused);
  return {
    report: judged,
    model: config.llm,
    questions: chosen.length,
    found: share(covered, (c) => c.score.evidence_found),
    answered: share(covered, (c) => !c.score.refused),
    correct: share(answered, (c) => correctness.get(c.id) === 1),
    cited: share(answered, (c) => c.score.cites_expected),
    refused: share(outside, (c) => c.score.refusal_right),
  };
}

const SAMPLES = [
  ["ru-property-sale-rate", "Roman Urdu"],
  ["en-it-export-rate", "English"],
  ["ur-tax-year", "اردو"],
  ["ru-refuse-nadra", "Not covered"],
];
const samples = SAMPLES.map(([id, label]) => {
  const c = cases.find((x) => x.id === id);
  if (!c.score.refusal_right || (c.claims.length && correctness.get(id) !== 1))
    throw new Error(`${id} was not answered right in this run: choose another sample`);
  const claim = c.claims[0];
  const source = claim ? c.sources[claim.citations[0] - 1].replace(/ \d\.\d+$/, "") : null;
  return {
    id,
    label,
    question: c.question,
    answer: claim?.text ?? null,
    cite: claim?.citations[0] ?? null,
    source,
  };
});

const save = (path, data) =>
  writeFileSync(
    new URL(`../src/features/${path}`, import.meta.url),
    `${JSON.stringify(data, null, 2)}\n`,
  );
save("evals/scores.json", {
  golden: scores(cases.filter((c) => !newer.has(c.id))),
  newer: scores(cases.filter((c) => newer.has(c.id))),
});
save("landing/samples.json", samples);
