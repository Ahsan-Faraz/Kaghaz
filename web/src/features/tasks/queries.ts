import { queryOptions, type QueryClient } from "@tanstack/react-query";

import {
  api,
  API_URL,
  RequestFailed,
  signedFetch,
  type Run,
  type RunStep,
  type Tool,
} from "@/lib/api/client";

import { serverEvents } from "./events";

const MESSAGES = {
  404: "This task or notice doesn't exist, or it isn't yours.",
  409: "This has changed in the meantime. Reload the page to see where it is now.",
  422: "That task is too short or too long. Use 3 to 1,000 characters.",
  429: "That's a lot of tasks at once. Wait ten minutes, then try again.",
};
const PROBLEMS: Record<string, string> = {
  upstream_unavailable: "The AI model isn't running. Start Ollama, then continue.",
};
const LOST = "The connection was lost, so the work stopped. You can continue it.";

/** Runs this tab is following. They go on while you look at other pages, and stop if the tab closes. */
const live = new Map<string, AbortController>();

export const isLive = (id: string) => live.has(id);
export const stopTask = (id: string) => live.get(id)?.abort();

export const tasksQuery = queryOptions({
  queryKey: ["tasks"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/agent/runs", {
      params: { query: { limit: 20 } },
    });
    if (!data) throw new RequestFailed(response.status, MESSAGES);
    return data.items;
  },
});

export const taskQuery = (id: string) =>
  queryOptions({
    queryKey: ["tasks", id],
    queryFn: async (): Promise<Run> => {
      const { data, response } = await api.GET("/api/v1/agent/runs/{run_id}", {
        params: { path: { run_id: id } },
      });
      if (!data) throw new RequestFailed(response.status, MESSAGES);
      return data as Run; // openapi-fetch widens the four box coordinates to number[]
    },
    // While this tab follows the run, its events are newer than anything a request returns.
    staleTime: () => (isLive(id) ? Infinity : 0),
    refetchInterval: ({ state: { data } }) =>
      data?.status === "running" && !isLive(id) ? 4000 : false,
  });

/** Why this tab stopped following a run, if something went wrong. */
export const problemQuery = (id: string) =>
  queryOptions({
    queryKey: ["tasks", id, "problem"],
    queryFn: (): string | null => null,
    staleTime: Infinity,
  });

/** Notices that have been read, with the name of their file. */
export const readNoticesQuery = queryOptions({
  queryKey: ["notices", "read"],
  queryFn: async () => {
    const [files, notices] = await Promise.all([
      api.GET("/api/v1/documents", {
        params: { query: { scope: "tenant", kind: "notice", limit: 100 } },
      }),
      api.GET("/api/v1/notices", { params: { query: { limit: 100 } } }),
    ]);
    if (!files.data) throw new RequestFailed(files.response.status);
    if (!notices.data) throw new RequestFailed(notices.response.status);
    const names = new Map(files.data.items.map((file) => [file.id, file.title]));
    return notices.data.items
      .filter((notice) => notice.status === "ready")
      .map((notice) => ({ id: notice.id, title: names.get(notice.document_id) ?? "Notice" }));
  },
});

/** Starts a run and follows it in the background. Returns its id as soon as it exists. */
export function startTask(
  cache: QueryClient,
  question: string,
  noticeId: string | null,
): Promise<string> {
  return follow(cache, "", { question, notice_id: noticeId }, (id) => ({
    id,
    question,
    notice_id: noticeId,
    status: "running",
    waiting_for: null,
    steps: [],
    answer: null,
    draft_reply: null,
    stopped: null,
    cost_usd: null,
    created_at: new Date().toISOString(),
    disclaimer: "",
  }));
}

/** Answers the question a run waits with. It goes on either way. */
export const decideTask = (cache: QueryClient, run: Run, tool: Tool, approved: boolean) =>
  follow(cache, `/${run.id}/approval`, { tool, approved }, () => working(run));

/** Goes on after the last finished step. */
export const continueTask = (cache: QueryClient, run: Run) =>
  follow(cache, `/${run.id}/continuation`, undefined, () => working(run));

const working = (run: Run): Run => ({ ...run, status: "running", waiting_for: null });

async function follow(
  cache: QueryClient,
  path: string,
  body: object | undefined,
  begin: (id: string) => Run,
): Promise<string> {
  const stop = new AbortController();
  const response = await signedFetch(
    new Request(`${API_URL}/api/v1/agent/runs${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : null,
      signal: stop.signal,
    }),
  ).catch(() => {
    throw new Error("Kaghaz can't be reached. Check that the app is running, then try again.");
  });
  if (!response.ok || !response.body) throw new RequestFailed(response.status, MESSAGES);
  const events = serverEvents(response.body);
  const first = await events.next();
  if (first.done || first.value.name !== "started") throw new Error(LOST);
  const { id } = JSON.parse(first.value.data) as { id: string };
  live.set(id, stop);
  await cache.cancelQueries({ queryKey: taskQuery(id).queryKey });
  cache.setQueryData(problemQuery(id).queryKey, null);
  cache.setQueryData(taskQuery(id).queryKey, begin(id));
  void listen(cache, id, events);
  return id;
}

/** Puts every step on the page as it arrives, and the finished run at the end. */
async function listen(
  cache: QueryClient,
  id: string,
  events: ReturnType<typeof serverEvents>,
): Promise<void> {
  const { queryKey } = taskQuery(id);
  let problem: string | null = LOST;
  try {
    for await (const { name, data } of events) {
      if (name === "step") {
        const step = JSON.parse(data) as RunStep;
        cache.setQueryData(queryKey, (run) => run && { ...run, steps: [...run.steps, step] });
      } else if (name === "run") {
        const finished = JSON.parse(data) as Run;
        cache.setQueryData(queryKey, (run) => run && finished); // signing out empties the cache
        problem = null;
      } else if (name === "error") {
        const { code } = JSON.parse(data) as { code: string };
        problem = PROBLEMS[code] ?? "Something went wrong on our side. You can continue the task.";
      }
    }
  } catch {
    if (live.get(id)?.signal.aborted) problem = null; // the person pressed Stop
  } finally {
    const finished = problem === null && cache.getQueryData(queryKey)?.status !== "running";
    live.delete(id);
    cache.setQueryData(problemQuery(id).queryKey, problem);
    if (!finished) void cache.invalidateQueries({ queryKey, exact: true });
    void cache.invalidateQueries({ queryKey: tasksQuery.queryKey, exact: true });
  }
}
