import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";

import { api, type ApiKey, type AuditEntry, type Person } from "@/lib/api/client";

import { Activity } from "./activity";
import { Keys } from "./keys";
import { People } from "./people";
import { makePassword } from "./queries";
import { describeEntry, keyState } from "./words";

const boss: Person = {
  id: "u1",
  tenant_id: "t",
  email: "boss@example.com",
  role: "admin",
  is_active: true,
  created_at: "2026-12-01T10:00:00Z",
};
const helper: Person = { ...boss, id: "u2", email: "helper@example.com", role: "viewer" };
const key: ApiKey = {
  id: "k1",
  name: "Office laptop",
  reads_notices: false,
  created_at: "2026-12-01T10:00:00Z",
  expires_at: "2099-01-01T00:00:00Z",
  last_used_at: null,
  revoked_at: null,
};
const entry: AuditEntry = {
  id: "a1",
  user_id: "u1",
  user_email: boss.email,
  action: "user.role_changed",
  target: "user:u2:consultant",
  created_at: "2026-12-27T20:30:00Z",
};

const answer = (data: unknown, status = 200) =>
  ({ response: new Response(null, { status }), data }) as never;
const page = (items: unknown[], next_cursor: string | null = null) => ({ items, next_cursor });

function serve(audit = [page([entry])]) {
  return vi.spyOn(api, "GET").mockImplementation(((path: string) => {
    if (path.endsWith("/me")) return Promise.resolve(answer(boss));
    if (path.endsWith("/users")) return Promise.resolve(answer(page([helper, boss])));
    if (path.endsWith("/api-keys")) return Promise.resolve(answer(page([key])));
    return Promise.resolve(answer(audit.shift()));
  }) as unknown as typeof api.GET);
}
const show = (ui: React.ReactNode) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
  return client;
};

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

test("a new person gets a password made here, shown once and then forgotten", async () => {
  serve();
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue(answer({ ...helper, email: "n@e.com" }, 201));
  const client = show(<People />);
  fireEvent.change(await screen.findByLabelText("Their email"), { target: { value: "n@e.com" } });
  fireEvent.click(screen.getByRole("radio", { name: /Consultant/ }));
  fireEvent.click(screen.getByRole("button", { name: "Add to the firm" }));
  expect(await screen.findByText("n@e.com can sign in now")).toHaveFocus();
  const { body } = post.mock.calls[0]![1] as unknown as { body: { password: string } };
  expect(body).toMatchObject({ email: "n@e.com", role: "consultant" });
  expect(screen.getByText(body.password)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "I've saved it" }));
  await vi.waitFor(() => expect(screen.queryByText(body.password)).not.toBeInTheDocument());
  await vi.waitFor(() => expect(client.getMutationCache().getAll()).toHaveLength(0));
});

test("made-up passwords are long, different and easy to read out", () => {
  const made = Array.from({ length: 50 }, makePassword);
  expect(new Set(made).size).toBe(50);
  for (const one of made) expect(one).toMatch(/^([a-hjkmnp-z2-9]{4}-){3}[a-hjkmnp-z2-9]{4}$/);
});

test("your own account can't be changed; someone else's only after a second yes", async () => {
  serve();
  const patch = vi.spyOn(api, "PATCH").mockResolvedValue(answer({ ...helper, is_active: false }));
  show(<People />);
  const [theirs, mine] = within(await screen.findByRole("list", { name: "People" })).getAllByRole(
    "listitem",
  );
  await within(mine!).findByText(/This is you/);
  expect(within(mine!).queryByRole("button")).not.toBeInTheDocument();
  fireEvent.click(within(theirs!).getByRole("button", { name: "Turn off the account" }));
  expect(patch).not.toHaveBeenCalled();
  fireEvent.click(within(theirs!).getByRole("button", { name: "Yes, turn it off" }));
  await vi.waitFor(() =>
    expect(patch).toHaveBeenCalledWith("/api/v1/users/{user_id}", {
      params: { path: { user_id: "u2" } },
      body: { is_active: false },
    }),
  );
});

test("a role is changed on its own, and a refusal is explained", async () => {
  serve();
  const patch = vi.spyOn(api, "PATCH").mockResolvedValue(answer(undefined, 403));
  show(<People />);
  fireEvent.change(await screen.findByLabelText("Role"), { target: { value: "admin" } });
  fireEvent.click(screen.getByRole("button", { name: "Save the role" }));
  expect(screen.getByText(/Make helper@example.com an admin\?/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Yes, change it" }));
  expect(await screen.findByText(/Only an active admin/)).toBeInTheDocument();
  expect(patch.mock.calls[0]![1]).toMatchObject({ body: { role: "admin" } });
});

test("a key reads only the law unless notices are allowed", async () => {
  serve();
  const post = vi
    .spyOn(api, "POST")
    .mockResolvedValue(answer({ ...key, name: "Claude", key: "test-key-value" }, 201));
  show(<Keys />);
  fireEvent.change(await screen.findByLabelText("Where will you use it?"), {
    target: { value: "Claude" },
  });
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: "Make the key" }));
  expect(await screen.findByText("test-key-value")).toBeInTheDocument();
  expect(post.mock.calls[0]![1]).toEqual({
    body: { name: "Claude", reads_notices: false, expires_in_days: 90 },
  });
});

test("a key is cancelled only after a second yes", async () => {
  serve();
  const remove = vi.spyOn(api, "DELETE").mockResolvedValue(answer(undefined, 200));
  show(<Keys />);
  fireEvent.click(await screen.findByRole("button", { name: "Cancel the key" }));
  expect(remove).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Yes, cancel it" }));
  await vi.waitFor(() => expect(remove).toHaveBeenCalledOnce());
});

test("the log names people, uses Pakistan's day, and goes on to older entries", async () => {
  const older = { ...entry, id: "a0", action: "auth.logout", target: null } as const;
  const get = serve([page([entry], "a1"), page([older])]);
  show(<Activity />);
  expect(
    await screen.findByText("Changed the role of helper@example.com to consultant"),
  ).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "28 December 2026" })).toBeInTheDocument();
  expect(screen.getByText("01:30")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Show older entries" }));
  expect(await screen.findByText("Signed out")).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith("/api/v1/audit", {
    params: { query: { limit: 50, cursor: "a1" } },
  });
  expect(screen.queryByRole("button", { name: "Show older entries" })).not.toBeInTheDocument();
});

test("keys and entries are described correctly", () => {
  expect(keyState(key)).toBe("works");
  expect(keyState({ ...key, expires_at: "2020-01-01T00:00:00Z" })).toBe("expired");
  expect(keyState({ ...key, revoked_at: "2026-12-02T00:00:00Z" })).toBe("cancelled");
  const names = new Map([["k1", "“Office laptop”"]]);
  expect(describeEntry({ action: "api_key.revoked", target: "api_key:k1" }, names)).toBe(
    "Cancelled the key “Office laptop”",
  );
  expect(
    describeEntry({ action: "agent.tool_used", target: "agent_run:r1:draft_reply" }, names),
  ).toBe("Task: drafted a reply");
});
