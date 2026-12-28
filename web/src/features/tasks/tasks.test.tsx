import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { api, type Run, type RunStep } from "@/lib/api/client";

import { serverEvents } from "./events";
import { TaskDesk } from "./task-desk";
import { TaskView } from "./task-view";
import { describeStep, yearsOf } from "./words";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/features/citations/lazy-pdf-page", () => ({
  PdfPage: ({ page }: { page: number }) => <p>printed page {page}</p>,
}));

const read: RunStep = {
  number: 1,
  tool: "extract_notice",
  arguments: {},
  outcome: "done",
  summary: "",
};
const waiting: Run = {
  id: "r1",
  question: "Draft a reply",
  notice_id: "n1",
  status: "waiting",
  waiting_for: "draft_reply",
  steps: [read],
  answer: null,
  draft_reply: null,
  stopped: null,
  cost_usd: null,
  created_at: "2026-12-28T00:00:00Z",
  disclaimer: "",
};
const done: Run = {
  ...waiting,
  status: "done",
  waiting_for: null,
  steps: [read, { ...read, number: 2, tool: "draft_reply" }],
  draft_reply: { status: "draft", text: "DRAFT letter" },
  answer: {
    language: "en",
    tax_year: 2026,
    tax_year_assumed: true,
    claims: [{ text: "Pay by 22 June.", citations: [1, 2], support: "supported", condition: null }],
    sources: [
      {
        number: 1,
        kind: "notice",
        document_id: "d1",
        title: "Notice",
        hierarchy: {},
        text: "",
        page: 3,
        line_boxes: [],
      },
      {
        number: 2,
        kind: "worked_out",
        document_id: null,
        title: "Deadline",
        hierarchy: {},
        text: "21 days end on 22 June.",
        page: null,
        line_boxes: [],
      },
    ],
    later_amendments: [],
    court_rulings: [],
    refusal: null,
    clarifying_question: null,
  },
};

const event = (name: string, data: unknown) => `event: ${name}\ndata: ${JSON.stringify(data)}\n\n`;
const encode = (text: string) => new TextEncoder().encode(text);

/** An API whose event stream the test writes itself. */
function serve(run: Run) {
  let stream!: ReadableStreamDefaultController<Uint8Array>;
  const fetched = vi.fn<(request: Request) => Promise<Response>>(() =>
    Promise.resolve(
      new Response(new ReadableStream<Uint8Array>({ start: (c) => void (stream = c) })),
    ),
  );
  vi.stubGlobal("fetch", fetched);
  const stored = { run };
  vi.spyOn(api, "GET").mockImplementation(((path: string) =>
    Promise.resolve({
      response: new Response(),
      data: path.endsWith("{run_id}") ? stored.run : { items: [] },
    })) as unknown as typeof api.GET);
  return {
    fetched,
    stored,
    send: (name: string, data: unknown) => stream.enqueue(encode(event(name, data))),
    end: () => stream.close(),
  };
}
const show = (page: React.ReactNode) =>
  render(<QueryClientProvider client={new QueryClient()}>{page}</QueryClientProvider>);

beforeEach(() => vi.stubGlobal("matchMedia", () => ({ matches: true })));
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test("events are read correctly when they arrive in pieces", async () => {
  const bytes = encode(event("step", { word: "کاغذ" }) + event("run", {}) + "event: cut");
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const byte of bytes) controller.enqueue(new Uint8Array([byte]));
      controller.close();
    },
  });
  const seen = [];
  for await (const one of serverEvents(body)) seen.push(one);
  expect(seen).toEqual([
    { name: "step", data: '{"word":"کاغذ"}' },
    { name: "run", data: "{}" },
  ]);
});

test("nothing is drafted before the person agrees, then steps and the letter appear", async () => {
  const server = serve(waiting);
  show(<TaskView id="r1" />);
  const yes = await screen.findByRole("button", { name: "Yes, draft it" });
  expect(server.fetched).not.toHaveBeenCalled();
  fireEvent.click(yes);
  await vi.waitFor(() => expect(server.fetched).toHaveBeenCalledOnce());
  const request = server.fetched.mock.calls[0]![0];
  expect(request.url).toMatch(/\/agent\/runs\/r1\/approval$/);
  expect(await request.json()).toEqual({ tool: "draft_reply", approved: true });

  server.send("started", { id: "r1" });
  expect(await screen.findByText(/Working on the next step/)).toBeInTheDocument();
  expect(yes).not.toBeInTheDocument();
  server.send("step", done.steps[1]);
  expect(await screen.findByText("Drafted a reply")).toBeInTheDocument();
  server.stored.run = done;
  server.send("run", done);
  server.end();
  expect(await screen.findByRole("textbox")).toHaveValue("DRAFT letter");
});

test("saying no is sent as a no", async () => {
  const server = serve(waiting);
  show(<TaskView id="r1" />);
  fireEvent.click(await screen.findByRole("button", { name: "No, leave it out" }));
  await vi.waitFor(() => expect(server.fetched).toHaveBeenCalledOnce());
  expect(await server.fetched.mock.calls[0]![0].json()).toMatchObject({ approved: false });
});

test("a source is its printed page, or the sum Kaghaz did", async () => {
  serve(done);
  show(<TaskView id="r1" />);
  fireEvent.click(await screen.findByRole("button", { name: "Show source 1" }));
  expect(screen.getByText("printed page 3")).toBeInTheDocument();
  expect(screen.queryByText(/didn't name a tax year/)).not.toBeInTheDocument(); // it follows the notice
  fireEvent.click(screen.getByRole("button", { name: "Show source 2" }));
  expect(screen.getByText("21 days end on 22 June.")).toBeInTheDocument();
  expect(screen.queryByText(/^printed page/)).not.toBeInTheDocument();
});

test("a task that broke off says why and can be continued", async () => {
  const interrupted: Run = { ...waiting, status: "interrupted", waiting_for: null };
  const server = serve(interrupted);
  show(<TaskView id="r1" />);
  fireEvent.click(await screen.findByRole("button", { name: "Continue the task" }));
  await vi.waitFor(() => expect(server.fetched).toHaveBeenCalledOnce());
  expect(server.fetched.mock.calls[0]![0].url).toMatch(/\/continuation$/);
  server.send("started", { id: "r1" });
  await screen.findByText(/Working on the next step/);
  server.send("error", { code: "upstream_unavailable", detail: "" });
  server.end();
  expect(await screen.findByText(/Start Ollama/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Continue the task" })).toBeInTheDocument();
});

test("a new task opens its own page as soon as it has started", async () => {
  const server = serve(waiting);
  show(<TaskDesk />);
  const start = screen.getByRole("button", { name: "Start the task" });
  expect(start).toBeDisabled();
  fireEvent.change(screen.getByRole("textbox"), { target: { value: " What changed? " } });
  fireEvent.click(start);
  await vi.waitFor(() => expect(server.fetched).toHaveBeenCalledOnce());
  expect(await server.fetched.mock.calls[0]![0].json()).toEqual({
    question: "What changed?",
    notice_id: null,
  });
  server.send("started", { id: "r2" });
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/tasks/r2"));
  server.end();
});

test("steps are told in plain words, with why one came to nothing", () => {
  const compare = { law: "income_tax", section: "153", year_a: 2024, year_b: 2026 };
  expect(describeStep({ ...read, tool: "compare_versions", arguments: compare }).did).toBe(
    "Compared section 153 of the Income Tax Ordinance in tax years 2024 and 2026",
  );
  expect(yearsOf(2024, [{ ...read, tool: "compare_versions", arguments: compare }])).toBe(
    "Tax years 2024 and 2026",
  );
  expect(yearsOf(2024, [])).toBe("Tax year 2024");
  expect(yearsOf(2027, [read])).toBe("Law of tax year 2027");
  const count = { issue_date: "2026-12-10", days: 30 };
  expect(describeStep({ ...read, tool: "calculate_deadline", arguments: count }).did).toBe(
    "Counted 30 days from 10 December 2026",
  );
  expect(describeStep({ ...read, tool: "draft_reply", outcome: "declined" })).toEqual({
    did: "Draft a reply",
    problem: "Not done: you said no.",
  });
});
