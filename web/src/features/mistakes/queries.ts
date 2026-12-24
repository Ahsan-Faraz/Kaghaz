import { queryOptions } from "@tanstack/react-query";

import {
  api,
  RequestFailed,
  type Correction,
  type FailedStage,
  type ReportDetail,
} from "@/lib/api/client";

const MESSAGES = {
  403: "Only the account's admin can review mistakes.",
  404: "This report doesn't exist, or it isn't yours.",
  409: "This report has already been reviewed. Reload the page to see the decision.",
  422: "The stored law for that tax year doesn't have these words. Copy them exactly as printed, or check the year.",
};

export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/users/me");
    if (!data) throw new RequestFailed(response.status);
    return data;
  },
});

export const reportsQuery = queryOptions({
  queryKey: ["reports"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/feedback", {
      params: { query: { limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status, MESSAGES);
    return data.items;
  },
});

const at = (id: string) => ({ params: { path: { report_id: id } } });

export const reportQuery = (id: string) =>
  queryOptions({
    queryKey: ["reports", id],
    queryFn: async (): Promise<ReportDetail> => {
      const { data, response } = await api.GET("/api/v1/feedback/{report_id}", at(id));
      if (!data) throw new RequestFailed(response.status, MESSAGES);
      return data;
    },
  });

export async function sendReport(answerId: string, comment: string) {
  const { data, response } = await api
    .POST("/api/v1/feedback", { body: { answer_id: answerId, comment: comment.trim() || null } })
    .catch(() => {
      throw new Error("Kaghaz can't be reached. Check that the app is running, then try again.");
    });
  if (!data)
    throw new RequestFailed(response.status, {
      404: "This answer is more than a day old. Ask again, then report it.",
      409: "You've already reported this answer.",
      429: "That's a lot of reports at once. Wait a while, then try again.",
    });
}

export async function findCause(id: string, body: Correction) {
  const { data, response } = await api.POST("/api/v1/feedback/{report_id}/cause", {
    ...at(id),
    body,
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
  return data;
}

export async function confirmMistake(id: string, correction: Correction, cause: FailedStage) {
  const { data, response } = await api.POST("/api/v1/feedback/{report_id}/confirm", {
    ...at(id),
    body: { ...correction, cause, no_personal_data: true },
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
}

export async function rejectReport(id: string) {
  const { data, response } = await api.POST("/api/v1/feedback/{report_id}/reject", at(id));
  if (!data) throw new RequestFailed(response.status, MESSAGES);
}

export async function fetchTestCase(id: string) {
  const { data, response } = await api.POST("/api/v1/feedback/{report_id}/test-case", at(id));
  if (!data) throw new RequestFailed(response.status, MESSAGES);
  return data.case;
}
