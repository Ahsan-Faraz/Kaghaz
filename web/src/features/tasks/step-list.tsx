import type { RunStep } from "@/lib/api/client";

import { describeStep } from "./words";

/** What the agent has done so far, in order. */
export function StepList({ steps }: { steps: RunStep[] }) {
  if (steps.length === 0) return null;
  return (
    <section aria-label="Steps" className="mt-6">
      <ol className="border-carbon grid list-inside list-decimal gap-2 border-s-4 ps-4">
        {steps.map((step, i) => {
          const { did, problem } = describeStep(step);
          return (
            <li key={i} className="[overflow-wrap:anywhere]">
              {did}
              {problem && <span className="text-soft block text-sm">{problem}</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
