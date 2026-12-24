// Copies measured results and sample answers from eval/reports into the website.
// Usage: node scripts/sync-eval-data.mjs answers-<60 cases> answers-<28 cases>
import { readFileSync, writeFileSync } from "node:fs";

const [golden, newer] = process.argv.slice(2);
if (!golden || !newer) throw new Error("give the two report names, without .json");
const read = (name) =>
  JSON.parse(readFileSync(new URL(`../../eval/reports/${name}.json`, import.meta.url), "utf8"));

const share = (cases, field) => {
  const counted = cases.filter((c) => c.score[field] !== null);
  return { right: counted.filter((c) => c.score[field]).length, of: counted.length };
};

function scores(name) {
  const { cases, config } = read(name);
  const covered = cases.filter((c) => c.score.evidence_found !== null);
  const outside = cases.filter((c) => c.score.evidence_found === null);
  return {
    report: name,
    model: config.llm,
    questions: cases.length,
    found: share(covered, "evidence_found"),
    answered: share(covered, "refusal_right"),
    figures: share(covered, "figures_right"),
    cited: share(covered, "cites_expected"),
    refused: share(outside, "refusal_right"),
  };
}

const SAMPLES = [
  ["ru-property-sale-rate", "Roman Urdu"],
  ["ty-en-banking-2023", "English"],
  ["ur-tax-year", "اردو"],
  ["ru-refuse-nadra", "Not covered"],
];
const { cases } = read(golden);
const samples = SAMPLES.map(([id, label]) => {
  const c = cases.find((x) => x.id === id);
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
save("evals/scores.json", { golden: scores(golden), newer: scores(newer) });
save("landing/samples.json", samples);
