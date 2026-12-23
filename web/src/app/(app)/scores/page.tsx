import type { Metadata } from "next";

import { ScoreSheet } from "@/features/evals/score-sheet";

export const metadata: Metadata = { title: "Test results" };

export default function ScoresPage() {
  return <ScoreSheet />;
}
