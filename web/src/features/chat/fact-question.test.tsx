import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import type { FactNeeded } from "@/lib/api/client";

import { FactQuestion } from "./fact-question";

const needs: FactNeeded = {
  fact: "medical_cover",
  question: "Does your employer repay your medical bills?",
  why: "It changes the answer.",
  choices: [
    { label: "Yes", value: true },
    { label: "No", value: false },
  ],
  facts: { topic: "salary_tax", salary_amount: "200000", salary_period: "month" },
};

test("a button sends the known facts back with the reply", () => {
  const onReply = vi.fn();
  render(<FactQuestion needs={needs} busy={false} onReply={onReply} />);
  expect(screen.getByText(needs.question)).toHaveFocus();
  fireEvent.click(screen.getByRole("button", { name: "No" }));
  expect(onReply).toHaveBeenCalledWith({ ...needs.facts, medical_cover: false });
});

test("an amount is sent without separators, and only if it is a number", () => {
  const onReply = vi.fn();
  render(
    <FactQuestion
      needs={{ ...needs, fact: "basic_salary", choices: [] }}
      busy={false}
      onReply={onReply}
    />,
  );
  const field = screen.getByRole("textbox", { name: needs.question });
  fireEvent.change(field, { target: { value: "a lot" } });
  expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
  fireEvent.change(field, { target: { value: "120,000" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(onReply).toHaveBeenCalledWith({ ...needs.facts, basic_salary: "120000" });
});
