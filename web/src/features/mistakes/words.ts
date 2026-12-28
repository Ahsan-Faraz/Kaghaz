import type { FailedStage, Report } from "@/lib/api/client";

export const STAGES: Record<FailedStage, string> = {
  source_data: "The stored law or notice is missing or misread",
  tax_year: "It used the wrong tax year",
  search: "The search missed the right passage",
  writing: "It had the right passage but wrote it wrong",
};

export const STATUS: Record<Report["status"], string> = {
  new: "To review",
  confirmed: "Mistake",
  promoted: "Test saved",
  rejected: "Was right",
};
