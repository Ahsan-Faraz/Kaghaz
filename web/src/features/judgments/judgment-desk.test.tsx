import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { api, type Judgment } from "@/lib/api/client";

import { JudgmentDesk } from "./judgment-desk";
import { mainSections } from "./words";

vi.mock("@/features/citations/lazy-pdf-page", () => ({
  PdfPage: ({ page }: { page: number }) => <p>printed page {page}</p>,
}));

const passage = {
  passage_id: "p1",
  paragraph: "7",
  text: "7. The attachment is set aside.",
  page_start: 4,
  page_end: 4,
  line_boxes: [],
};
const judgment: Judgment = {
  document_id: "d1",
  title: "Sample Mills v. Federation",
  court: "lahore_high_court",
  case_no: "W.P. 1/2021",
  decided_on: "2021-03-02",
  topics: ["recovery"],
  sections: [{ law: "income_tax", number: "140", count: 3 }],
  note: "Overturned later.",
  source_url: null,
  page_count: 9,
  first_page: 2,
  is_published: true,
  facts_checked: true,
  passages: [passage],
};
const answers = (role: string, items: Judgment[]) =>
  vi.spyOn(api, "GET").mockImplementation(((path: string) =>
    Promise.resolve({
      response: new Response(),
      data: path.endsWith("/me") ? { role } : { items, next_cursor: null },
    })) as unknown as typeof api.GET);
const show = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <JudgmentDesk />
    </QueryClientProvider>,
  );

beforeEach(() => vi.stubGlobal("matchMedia", () => ({ matches: true })));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("shows the facts, the warning, and the paragraph on its page", async () => {
  answers("viewer", [judgment]);
  show();
  expect(await screen.findByText("Overturned later.")).toBeInTheDocument();
  expect(screen.getByText("Lahore High Court, W.P. 1/2021, 2 March 2021")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Paragraph 7, page 4/ }));
  expect(screen.getByText("printed page 4")).toBeInTheDocument();
});

test("sends the words and the filters that were chosen", async () => {
  const get = answers("viewer", []);
  show();
  expect(await screen.findByText("There are no judgments here yet.")).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Section"), { target: { value: "122(9)" } });
  fireEvent.change(screen.getByLabelText("Topic"), { target: { value: "audit" } });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
  await waitFor(() =>
    expect(get).toHaveBeenCalledWith("/api/v1/judgments", {
      params: {
        query: expect.objectContaining({ section: "122(9)", topic: "audit" }),
      },
    }),
  );
  expect(await screen.findByText(/No judgment matches/)).toBeInTheDocument();
});

test("a question is sent in the body, never in the address", async () => {
  answers("viewer", []);
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue({ response: new Response(), data: [judgment] } as never);
  show();
  fireEvent.change(screen.getByLabelText("What is the case about?"), {
    target: { value: "attached bank account" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Search" }));
  expect(await screen.findByText("Best matches first")).toBeInTheDocument();
  expect(post).toHaveBeenCalledWith("/api/v1/judgments/search", {
    body: expect.objectContaining({ question: "attached bank account" }),
  });
});

test("only people who may add files see the upload and the correction form", async () => {
  answers("viewer", [{ ...judgment, is_published: false, facts_checked: false }]);
  show();
  expect(await screen.findByText("Your firm's case file")).toBeInTheDocument();
  expect(screen.queryByText("Add a case file of your own")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Correct these details" })).not.toBeInTheDocument();
  cleanup();
  answers("consultant", [{ ...judgment, is_published: false, facts_checked: false }]);
  show();
  expect(await screen.findByText("Add a case file of your own")).toBeInTheDocument();
  fireEvent.click(await screen.findByRole("button", { name: "Correct these details" }));
  expect(screen.getByLabelText("Case number")).toHaveValue("W.P. 1/2021");
});

test("sections are grouped by their law, most named first", () => {
  expect(
    mainSections([
      { law: "income_tax", number: "177", count: 2 },
      { law: "sales_tax", number: "11", count: 1 },
      { law: "income_tax", number: "122", count: 9 },
    ]),
  ).toBe("122, 177 (Income Tax); 11 (Sales Tax)");
});
