import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { api, type Notice } from "@/lib/api/client";

import { NoticeView } from "./notice-view";
import { rupees, timeLeft } from "./words";

vi.mock("@/features/citations/lazy-pdf-page", () => ({
  PdfPage: ({ page }: { page: number }) => <p>printed page {page}</p>,
}));

const notice: Notice = {
  id: "n1",
  document_id: "d1",
  status: "ready",
  language: "en",
  risk_level: "high",
  error_code: null,
  created_at: "2026-06-06T00:00:00Z",
  notice_type: "recovery",
  deadline: "2026-06-20",
  days_left: -2,
  court_rulings: [],
  content: {
    fields: {
      notice_type: "recovery",
      law: "income_tax",
      issuing_office: "Regional Tax Office, Lahore",
      section_invoked: ["138(1)"],
      tax_year: 2024,
      issue_date: "2026-06-05",
      deadline: "2026-06-20",
      deadline_counted: true,
      amount_demanded_pkr: "7075450",
      required_actions: ["Pay the outstanding tax."],
      documents_requested: [],
      not_confirmed: ["tax_year"],
    },
    explanation: [{ text: "Your property may be sold.", citations: [2], condition: null }],
    sources: [
      {
        number: 2,
        is_notice: false,
        document_id: "law",
        title: "Income Tax Ordinance, 2001",
        section: "138",
        page: 320,
        line_boxes: [],
      },
    ],
    law_tax_year: 2026,
    truncated: false,
  },
};
const show = (role: string, data: Notice) => {
  vi.spyOn(api, "GET").mockImplementation(((path: string) =>
    Promise.resolve({
      response: new Response(),
      data: path.endsWith("/me") ? { role } : data,
    })) as unknown as typeof api.GET);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NoticeView id="n1" />
    </QueryClientProvider>,
  );
};

beforeEach(() => vi.stubGlobal("matchMedia", () => ({ matches: true })));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("shows the deadline, the amount, what is unsure, and the law on its page", async () => {
  show("viewer", notice);
  expect(await screen.findByText("Due 2 days ago")).toBeInTheDocument();
  expect(screen.getByText(/Counted from the date of the notice/)).toBeInTheDocument();
  expect(screen.getByText("Rs 7,075,450")).toBeInTheDocument();
  expect(screen.getByText(/wasn't sure about the tax year/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show source 2" }));
  expect(screen.getByText("printed page 320")).toBeInTheDocument();
});

test("a struck-down section is warned about", async () => {
  const ruling = {
    text: "The court struck down section 7E.",
    decided_on: "2026-05-07",
    source_url: "https://example.com/order.pdf",
    page: 5,
    document_id: null,
  };
  show("viewer", { ...notice, court_rulings: [ruling] });
  expect(await screen.findByRole("region", { name: "Court ruling" })).toHaveTextContent(
    "struck down section 7E",
  );
});

test("a viewer can read but not draft a reply or start a new reading", async () => {
  show("viewer", notice);
  await screen.findByText("Due 2 days ago");
  expect(screen.queryByRole("button", { name: "Draft a reply" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Read the notice again" })).not.toBeInTheDocument();
});

test("a draft is only made when asked for, and can be edited", async () => {
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue({ response: new Response(), data: { text: "DRAFT letter" } } as never);
  show("consultant", notice);
  const button = await screen.findByRole("button", { name: "Draft a reply" });
  expect(post).not.toHaveBeenCalled();
  fireEvent.click(button);
  const letter = await screen.findByRole("textbox");
  expect(letter).toHaveValue("DRAFT letter");
  fireEvent.change(letter, { target: { value: "My letter" } });
  expect(letter).toHaveValue("My letter");
});

test("a failed reading says why and can be repeated in another language", async () => {
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue({ response: new Response(), data: notice } as never);
  show("consultant", {
    ...notice,
    status: "failed",
    error_code: "model_unavailable",
    content: null,
  });
  expect(await screen.findByText(/Start Ollama/)).toBeInTheDocument();
  fireEvent.change(await screen.findByLabelText("Explain it in"), { target: { value: "ur" } });
  fireEvent.click(screen.getByRole("button", { name: "Read the notice again" }));
  await vi.waitFor(() =>
    expect(post).toHaveBeenCalledWith("/api/v1/notices", {
      body: { document_id: "d1", language: "ur" },
    }),
  );
});

test("a held notice can't be read again from here", async () => {
  show("admin", { ...notice, status: "failed", error_code: "held_for_review", content: null });
  expect(await screen.findByText(/admin must look at it/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Read the notice again" })).not.toBeInTheDocument();
});

test("days and amounts are written the way people say them", () => {
  expect([12, 1, 0, -1].map(timeLeft)).toEqual([
    "12 days left",
    "1 day left",
    "Due today",
    "Due 1 day ago",
  ]);
  expect(rupees("1234.50")).toBe("Rs 1,234.5");
});
