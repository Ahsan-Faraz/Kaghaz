import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import type { Answer } from "@/lib/api/client";

import { AnswerSheet } from "./answer-sheet";

const answer: Answer = {
  answer_id: "00000000-0000-7000-8000-000000000000",
  language: "en",
  tax_year: 2027,
  tax_year_assumed: true,
  claims: [
    {
      text: "The levy is <b>9%</b>.",
      citations: [2],
      support: "partial",
      condition: "only for shops",
    },
  ],
  sources: [],
  later_amendments: [],
  court_rulings: [],
  refusal: null,
  clarifying_question: null,
  needs: null,
  disclaimer: "",
};

afterEach(cleanup);

const still = { busy: false, onReply: vi.fn() };

test("shows the claim as plain text with its limit, and opens the source", () => {
  const onOpen = vi.fn();
  render(<AnswerSheet question="levy?" answer={answer} open={null} onOpen={onOpen} {...still} />);
  expect(screen.getByText(/The levy is <b>9%<\/b>\./)).toBeInTheDocument(); // never rendered as HTML
  expect(screen.getByText(/only for shops/)).toBeInTheDocument();
  expect(screen.getByText(/didn't name a tax year/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show source 2" }));
  expect(onOpen).toHaveBeenCalledWith(2);
});

test("a refusal says why and asks back", () => {
  const refused: Answer = {
    ...answer,
    claims: [],
    refusal: "no_law_for_year",
    clarifying_question: "Which year?",
  };
  render(
    <AnswerSheet
      question="levy in 1950?"
      answer={refused}
      open={null}
      onOpen={vi.fn()}
      {...still}
    />,
  );
  expect(screen.getByText("No answer")).toBeInTheDocument();
  expect(screen.getByText(/no edition for that tax year/)).toBeInTheDocument();
  expect(screen.getByText("Which year?")).toBeInTheDocument();
});

test("a court ruling is shown before the answer and links to the order", () => {
  const ruling = {
    text: "The court struck down section 7E.",
    decided_on: "2026-05-07",
    source_url: "https://download1.fbr.gov.pk/order.pdf",
    page: 5,
    document_id: "abc",
  };
  const sheet = (document_id: string | null) => (
    <AnswerSheet
      question="7E?"
      answer={{ ...answer, court_rulings: [{ ...ruling, document_id }] }}
      open={null}
      onOpen={vi.fn()}
      {...still}
    />
  );
  const { rerender } = render(sheet("abc"));
  const warning = screen.getByText(ruling.text);
  const claim = screen.getByText(/The levy is/);
  expect(warning.compareDocumentPosition(claim)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  expect(screen.getByRole("link")).toHaveAttribute("href", "/library/abc?page=5");
  rerender(sheet(null)); // judgments are not part of the download
  expect(screen.getByRole("link")).toHaveAttribute("href", ruling.source_url);
});
