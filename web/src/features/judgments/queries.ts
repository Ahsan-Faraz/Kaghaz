import { infiniteQueryOptions, queryOptions } from "@tanstack/react-query";

import {
  api,
  API_URL,
  RequestFailed,
  signedFetch,
  type CaseTopic,
  type Court,
  type Judgment,
  type JudgmentFacts,
  type LawDocument,
} from "@/lib/api/client";

type JudgmentPage = { items: Judgment[]; next_cursor: string | null };

export type Search = {
  q: string;
  court: Court | "";
  topic: CaseTopic | "";
  section: string;
  scope: "all" | "published" | "own";
};
export const EVERYTHING: Search = { q: "", court: "", topic: "", section: "", scope: "all" };

const MESSAGES = {
  403: "Your account can read judgments, but not add or change them.",
  404: "This judgment doesn't exist, or it isn't yours.",
  422: "Write a section number such as 122 or 7E, and keep the question under 300 characters.",
  429: "That's a lot of requests at once. Wait a few minutes, then try again.",
  503: "The search model isn't running, so only the filters work. Clear the question and try again.",
};

type Chosen = Pick<Search, "scope"> & {
  court: Court | null;
  topic: CaseTopic | null;
  section: string | null;
};

/** A question goes in the body, not in the address: addresses are written to server logs. */
async function askQuestion(question: string, chosen: Chosen): Promise<Judgment[]> {
  const { data, response } = await api.POST("/api/v1/judgments/search", {
    body: { question, limit: 20, ...chosen },
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
  return data as Judgment[]; // openapi-fetch widens the four box coordinates to number[]
}

export const judgmentsQuery = (search: Search) =>
  infiniteQueryOptions({
    queryKey: ["judgments", "found", search],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }): Promise<JudgmentPage> => {
      const chosen = {
        scope: search.scope,
        court: search.court || null,
        topic: search.topic || null,
        section: search.section || null,
      };
      if (search.q) return { items: await askQuestion(search.q, chosen), next_cursor: null };
      const { data, response } = await api.GET("/api/v1/judgments", {
        params: { query: { ...chosen, cursor: pageParam ?? null } },
      });
      if (!data) throw new RequestFailed(response.status, MESSAGES);
      return data as JudgmentPage; // openapi-fetch widens the four box coordinates to number[]
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });

/** Still being read: worth asking again. Held, failed and finished files don't change by themselves. */
export const isWaiting = (d: LawDocument) =>
  d.status === "queued" || d.status === "processing" || (d.status === "ready" && !d.is_searchable);

export const ownFilesQuery = queryOptions({
  queryKey: ["judgments", "files"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/documents", {
      params: { query: { scope: "tenant", kind: "judgment", limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status, MESSAGES);
    return data.items.filter((d) => !d.is_searchable);
  },
  refetchInterval: (query) => (query.state.data?.some(isWaiting) ? 4000 : false),
});

export async function addCaseFile(file: File, title: string) {
  const body = new FormData();
  body.set("file", file);
  if (title.trim()) body.set("title", title.trim());
  const response = await signedFetch(
    new Request(`${API_URL}/api/v1/judgments`, { method: "POST", body }),
  );
  if (!response.ok)
    throw new RequestFailed(response.status, {
      ...MESSAGES,
      409: "This file is already in Kaghaz as a notice.",
      413: "This file is too large. The limit is 25 MB.",
      422: "This file can't be read. Use a PDF without a password, with up to 300 pages.",
    });
}

export async function correctFacts(id: string, body: JudgmentFacts) {
  const { data, response } = await api.PATCH("/api/v1/judgments/{document_id}", {
    params: { path: { document_id: id } },
    body,
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
}
