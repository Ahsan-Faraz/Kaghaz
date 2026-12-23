import { afterEach, beforeEach, expect, test, vi } from "vitest";

import { accessToken, endSession, renewSession, sessionState } from "./session";

const reply = (status: number, body: unknown = {}) =>
  new Response(status === 204 ? null : JSON.stringify(body), { status });

beforeEach(() => {
  vi.stubGlobal("navigator", { locks: { request: (_: string, run: () => unknown) => run() } });
});
afterEach(() => vi.unstubAllGlobals());

test("two renewals at once use the one-time cookie only once", async () => {
  const fetch = vi.fn(async () => reply(200, { access_token: "synthetic" }));
  vi.stubGlobal("fetch", fetch);
  await expect(Promise.all([renewSession(), renewSession()])).resolves.toEqual([true, true]);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect([accessToken(), sessionState()]).toEqual(["synthetic", "in"]);
});

test("signing out forgets the token even when the API is away", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => Promise.reject(new Error("offline"))),
  );
  await endSession();
  expect([accessToken(), sessionState()]).toEqual([null, "out"]);
});
