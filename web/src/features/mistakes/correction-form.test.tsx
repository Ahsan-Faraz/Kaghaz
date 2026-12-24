import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import type { ReportDetail } from "@/lib/api/client";

import { CorrectionForm } from "./correction-form";
import { confirmMistake, findCause } from "./queries";
import { ReportAnswer } from "./report-answer";

vi.mock("./queries", () => ({
  findCause: vi.fn(),
  confirmMistake: vi.fn(),
  rejectReport: vi.fn(),
  sendReport: vi.fn().mockRejectedValue(new Error("You've already reported this answer.")),
}));

const report = { id: "r1", tax_year: 2027 } as ReportDetail;
const show = (what: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}>{what}</QueryClientProvider>);
const type = (label: RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

afterEach(cleanup);
beforeEach(() => {
  vi.mocked(findCause)
    .mockReset()
    .mockResolvedValue({ cause: "search", reason: "Not found.", found_in: [] });
  vi.mocked(confirmMistake).mockReset().mockResolvedValue(undefined);
});

test("asks for the right answer and its proof before looking for the cause", async () => {
  show(<CorrectionForm report={report} />);
  fireEvent.click(screen.getByRole("button", { name: "Find what failed" }));
  expect(await screen.findByText("Enter the right answer.")).toBeInTheDocument();
  expect(screen.getByText(/at least 8 characters/)).toBeInTheDocument();
  expect(findCause).not.toHaveBeenCalled();
});

test("the reviewer can overrule the suggestion, and must confirm there is no personal data", async () => {
  show(<CorrectionForm report={report} />);
  type(/right answer/, "2.75%");
  type(/words in the law/, "shall be 2.75% of");
  fireEvent.click(screen.getByRole("button", { name: "Find what failed" }));

  expect(await screen.findByText("Not found.")).toBeInTheDocument();
  expect(screen.getByLabelText(/search missed/)).toBeChecked();
  const confirm = screen.getByRole("button", { name: "Confirm mistake" });
  expect(confirm).toBeDisabled();

  fireEvent.click(screen.getByLabelText(/wrote it wrong/));
  fireEvent.click(screen.getByLabelText(/no names or other personal details/));
  fireEvent.click(confirm);
  await waitFor(() =>
    expect(confirmMistake).toHaveBeenCalledWith(
      "r1",
      {
        should_refuse: false,
        correct_answer: "2.75%",
        law_quote: "shall be 2.75% of",
        tax_year: 2027,
      },
      "writing",
    ),
  );
});

test("changing the correction withdraws the old suggestion", async () => {
  show(<CorrectionForm report={report} />);
  fireEvent.click(screen.getByLabelText(/should have given no answer/));
  fireEvent.click(screen.getByRole("button", { name: "Find what failed" }));
  expect(await screen.findByText("Not found.")).toBeInTheDocument();
  type(/right tax year/, "2026");
  expect(screen.queryByText("Not found.")).not.toBeInTheDocument();
});

test("a failed report says why and keeps the form open", async () => {
  show(<ReportAnswer answerId="a1" />);
  fireEvent.click(screen.getByRole("button", { name: "Wrong answer?" }));
  fireEvent.click(screen.getByRole("button", { name: "Report answer" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("already reported");
  expect(screen.getByRole("button", { name: "Report answer" })).toBeEnabled();
});
