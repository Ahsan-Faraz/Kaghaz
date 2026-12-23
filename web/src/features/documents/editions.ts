import type { LawDocument } from "@/lib/api/client";

export type Law = { name: string; editions: LawDocument[] };

/** "Income Tax Ordinance, 2001 (amended up to 30.06.2026)" without the bracket. */
export const lawName = (title: string) =>
  title.replace(/\s*\((?:amended|updated) up to[^)]*\)\s*$/i, "");

/** The tax year an edition starts to apply in: a tax year runs from July and is named after its end. */
export function firstTaxYear(document: LawDocument): number | null {
  if (!document.effective_from) return null;
  const [year, month] = document.effective_from.split("-").map(Number) as [number, number];
  return month >= 7 ? year + 1 : year;
}

/** One entry per law, newest edition first. */
export function groupByLaw(documents: LawDocument[]): Law[] {
  const laws = new Map<string, LawDocument[]>();
  for (const document of documents) {
    const name = lawName(document.title);
    laws.set(name, [...(laws.get(name) ?? []), document]);
  }
  return [...laws]
    .map(([name, editions]) => ({
      name,
      editions: editions.toSorted((a, b) =>
        (b.effective_from ?? "").localeCompare(a.effective_from ?? ""),
      ),
    }))
    .toSorted((a, b) => b.editions.length - a.editions.length || a.name.localeCompare(b.name));
}
