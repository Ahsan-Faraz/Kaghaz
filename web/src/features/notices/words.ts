import type { Language, NoticeContent, NoticeSummary, NoticeType } from "@/lib/api/client";

export const TYPES: Record<NoticeType, string> = {
  return_not_filed: "Return not filed",
  amendment_show_cause: "Show cause: change to your assessment",
  information_request: "Request for information",
  audit: "Audit",
  recovery: "Recovery of tax",
  penalty: "Penalty",
  withholding_default: "Tax not withheld",
  sales_tax_assessment: "Sales tax assessment",
  other: "Tax notice",
};

export const LAWS: Record<NoticeContent["fields"]["law"], string> = {
  income_tax: "Income Tax Ordinance, 2001",
  sales_tax: "Sales Tax Act, 1990",
  federal_excise: "Federal Excise Act, 2005",
  customs: "Customs Act, 1969",
  other: "Another law",
};

export const RISKS: Record<NonNullable<NoticeSummary["risk_level"]>, string> = {
  low: "Low risk",
  medium: "Medium risk",
  high: "High risk",
};

export const LANGUAGES: Record<Language, string> = {
  en: "English",
  ur: "Urdu",
  roman_ur: "Roman Urdu",
};

/** Names of the fields that code couldn't find in the notice, as the page calls them. */
export const FIELDS: Record<string, string> = {
  issuing_office: "the office",
  section_invoked: "a section",
  tax_year: "the tax year",
  issue_date: "the date",
  deadline: "the deadline",
  days_allowed: "the number of days",
  amount_demanded_pkr: "the amount",
};

/** "12 days left", counted by the server in Pakistan's time. */
export function timeLeft(days: number): string {
  if (days === 0) return "Due today";
  const count = `${Math.abs(days)} ${Math.abs(days) === 1 ? "day" : "days"}`;
  return days > 0 ? `${count} left` : `Due ${count} ago`;
}

export const rupees = (amount: string) =>
  `Rs ${new Intl.NumberFormat("en-PK", { maximumFractionDigits: 2 }).format(Number(amount))}`;
