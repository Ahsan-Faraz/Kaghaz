import type { RunStep, RunSummary, Tool } from "@/lib/api/client";
import { longDate } from "@/lib/text";

const LAWS: Record<string, string> = {
  income_tax: "the Income Tax Ordinance",
  sales_tax: "the Sales Tax Act",
  federal_excise: "the Federal Excise Act",
  customs: "the Customs Act",
};

export const STATUS: Record<RunSummary["status"], string> = {
  running: "Working on it",
  waiting: "Needs your OK",
  interrupted: "Stopped halfway",
  done: "Done",
};

const year = (value: unknown) => (value ? ` for tax year ${value}` : "");
const section = ({ section, law }: Record<string, unknown>) =>
  `section ${section} of ${LAWS[String(law)] ?? "the law"}`;

const DID: Record<Tool, (a: Record<string, unknown>) => string> = {
  search_law: (a) => `Searched the law${year(a.tax_year)}: “${a.query}”`,
  get_section: (a) => `Read ${section(a)}${year(a.tax_year)}`,
  compare_versions: (a) => `Compared ${section(a)} in tax years ${a.year_a} and ${a.year_b}`,
  extract_notice: () => "Read the notice",
  calculate_deadline: (a) => `Counted ${a.days} days from ${longDate(String(a.issue_date))}`,
  draft_reply: () => "Drafted a reply",
};

const NOT_DONE: Record<Exclude<RunStep["outcome"], "done">, string> = {
  failed: "This didn't lead to anything.",
  refused: "Not done: your account isn't allowed to do this.",
  declined: "Not done: you said no.",
};

/** The part of a step that is kept when an answer is reported. */
export type Taken = Pick<RunStep, "tool" | "arguments" | "outcome">;

/** What a step did, and why it came to nothing if it did. */
export const describeStep = ({ tool, arguments: given, outcome }: Taken) => ({
  did: tool === "draft_reply" && outcome !== "done" ? "Draft a reply" : DID[tool](given),
  problem: outcome === "done" ? null : NOT_DONE[outcome],
});

const wasDone = (steps: Taken[], tool: Tool) =>
  steps.find((step) => step.tool === tool && step.outcome === "done");

/** Once a notice has been read, the law is that of its date, not of the tax year it is about. */
export const usesNoticeDate = (steps: Taken[]) => Boolean(wasDone(steps, "extract_notice"));

/** The tax year of an answer, or both years when the task compared two. */
export function yearsOf(year: number, steps: Taken[]): string {
  const compared = wasDone(steps, "compare_versions");
  if (!compared) return `${usesNoticeDate(steps) ? "Law of tax year" : "Tax year"} ${year}`;
  return `Tax years ${compared.arguments.year_a} and ${compared.arguments.year_b}`;
}
