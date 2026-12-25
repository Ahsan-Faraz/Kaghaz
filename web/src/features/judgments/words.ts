import type { CaseTopic, Court, Judgment, LawCode } from "@/lib/api/client";

export const COURTS: Record<Court, string> = {
  federal_constitutional_court: "Federal Constitutional Court",
  supreme_court: "Supreme Court",
  islamabad_high_court: "Islamabad High Court",
  lahore_high_court: "Lahore High Court",
  sindh_high_court: "Sindh High Court",
  peshawar_high_court: "Peshawar High Court",
  balochistan_high_court: "Balochistan High Court",
  appellate_tribunal: "Appellate Tribunal Inland Revenue",
};

export const TOPICS: Record<CaseTopic, string> = {
  appeals: "Appeals and remedies",
  assessment: "Assessment and show cause",
  audit: "Audit",
  constitutionality: "Is the law valid?",
  deductions: "Deductions and expenses",
  deemed_income: "Deemed income on property (7E)",
  exemptions: "Exemptions",
  further_and_extra_tax: "Further and extra tax",
  input_tax: "Input tax and refunds",
  international: "Foreign income and treaties",
  jurisdiction: "Powers of the tax officer",
  minimum_tax: "Minimum tax",
  penalties: "Penalties",
  recovery: "Recovery and bank accounts",
  rectification: "Rectification of mistakes",
  registration: "Registration and POS",
  super_tax: "Super tax",
  unexplained_income: "Unexplained income",
  withholding: "Withholding tax",
};

const LAWS: Record<LawCode, string> = {
  income_tax: "Income Tax",
  sales_tax: "Sales Tax",
  federal_excise: "Federal Excise",
  customs: "Customs",
};

/** The sections a case names most often: "122 and 177 (Income Tax), 11 (Sales Tax)". */
export function mainSections(sections: Judgment["sections"], most = 5): string {
  const byLaw = new Map<string, string[]>();
  for (const { law, number } of [...sections].sort((a, b) => b.count - a.count).slice(0, most)) {
    const name = law ? LAWS[law] : "";
    byLaw.set(name, [...(byLaw.get(name) ?? []), number]);
  }
  return [...byLaw]
    .map(([law, numbers]) => numbers.join(", ") + (law ? ` (${law})` : ""))
    .join("; ");
}

export const longDate = (day: string) =>
  new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" }).format(new Date(day));
