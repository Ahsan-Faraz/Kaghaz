import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { api, type LawDocument, type NoticeSummary } from "@/lib/api/client";

import { NoticeDesk } from "./notice-desk";
import { addNotice } from "./queries";

// jsdom can't send a file, so the upload itself is tried in a real browser.
vi.mock("./queries", async (original) => ({
  ...(await original<typeof import("./queries")>()),
  addNotice: vi.fn(),
}));

const file = {
  id: "d1",
  title: "June notice",
  status: "ready",
  kind: "notice",
  page_count: 2,
  pages_processed: 0,
  created_at: new Date().toISOString(),
} as LawDocument;
const notice: NoticeSummary = {
  id: "n1",
  document_id: "d1",
  status: "ready",
  language: "en",
  risk_level: "high",
  error_code: null,
  created_at: file.created_at,
  notice_type: "recovery",
  deadline: "2026-06-20",
  days_left: 3,
};
const show = (role: string, files: LawDocument[], notices: NoticeSummary[]) => {
  vi.spyOn(api, "GET").mockImplementation(((path: string) =>
    Promise.resolve({
      response: new Response(),
      data: path.endsWith("/me")
        ? { role }
        : { items: path.endsWith("/documents") ? files : notices, next_cursor: null },
    })) as unknown as typeof api.GET);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <NoticeDesk />
    </QueryClientProvider>,
  );
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("a read notice shows its deadline and links to its page", async () => {
  show("viewer", [file], [notice]);
  expect(await screen.findByRole("link", { name: "June notice" })).toHaveAttribute(
    "href",
    "/notices/n1",
  );
  expect(screen.getByText("3 days left")).toBeInTheDocument();
  expect(screen.getByText("Recovery of tax, High risk")).toBeInTheDocument();
});

test.each([
  [{ status: "quarantined" }, /Held, because it seems to contain instructions/],
  [{ status: "failed" }, /couldn't be read/],
  [{ status: "failed", error_code: "rejected_by_admin" }, /Rejected by your admin/],
  [{ status: "queued" }, /Waiting to be read/],
  [{ status: "queued", created_at: "2026-01-01T00:00:00Z" }, /reads files may be off/],
  [{ status: "processing", pages_processed: 1 }, /Reading page 1 of 2/],
  [{ status: "ready" }, /Working out what it says/],
] as const)("an upload in state %o is explained", async (state, said) => {
  show("viewer", [{ ...file, ...state } as LawDocument], []);
  expect(await screen.findByText(said)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "June notice" })).not.toBeInTheDocument();
});

test("a viewer can't add a notice", async () => {
  show("viewer", [], []);
  expect(await screen.findByText("There are no notices here yet.")).toBeInTheDocument();
  expect(screen.queryByRole("form", { name: "Add a notice" })).not.toBeInTheDocument();
});

test("the same file twice is said, not hidden", async () => {
  vi.mocked(addNotice).mockResolvedValue(false);
  show("consultant", [], []);
  const form = await screen.findByRole("form", { name: "Add a notice" });
  const pdf = new File(["%PDF"], "n.pdf", { type: "application/pdf" });
  fireEvent.change(screen.getByLabelText(/as a PDF/), { target: { files: [pdf] } });
  fireEvent.submit(form);
  expect(await screen.findByText("This file is already in your list.")).toBeInTheDocument();
});
