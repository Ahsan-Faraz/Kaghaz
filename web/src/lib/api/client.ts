import createClient from "openapi-fetch";

import { accessToken, renewSession } from "@/lib/auth/session";

// Generated from the API's OpenAPI description: `pnpm api:types`. Never written by hand.
import type { components, paths } from "./schema";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Answer = components["schemas"]["AnswerRead"];
export type FactNeeded = components["schemas"]["FactNeeded"];
export type Facts = components["schemas"]["SalaryFacts-Input"];
export type Source = components["schemas"]["SourceRead"];
export type Report = components["schemas"]["ReportRead"];
export type ReportDetail = components["schemas"]["ReportDetail"];
export type Correction = components["schemas"]["Correction"];
export type FailedStage = components["schemas"]["FailedStage"];
export type Judgment = components["schemas"]["CaseRead"];
export type JudgmentPassage = components["schemas"]["CasePassageRead"];
export type JudgmentFacts = components["schemas"]["CaseFactsUpdate"];
export type Court = components["schemas"]["Court"];
export type CaseTopic = components["schemas"]["CaseTopic"];
export type LawCode = components["schemas"]["LawCode"];
export type LawDocument = components["schemas"]["DocumentRead"];
export type Ruling = components["schemas"]["RulingRead"];
export type Notice = components["schemas"]["NoticeRead"];
export type NoticeSummary = components["schemas"]["NoticeSummary"];
export type NoticeContent = components["schemas"]["NoticeContent"];
export type NoticeType = components["schemas"]["NoticeType"];
export type Run = components["schemas"]["RunRead"];
export type RunSummary = components["schemas"]["RunSummary"];
export type RunStep = components["schemas"]["StepRead"];
export type RunSource = components["schemas"]["RunSourceRead"];
export type Tool = components["schemas"]["Tool"];
export type Person = components["schemas"]["UserRead"];
export type Role = components["schemas"]["Role"];
export type ApiKey = components["schemas"]["ApiKeyRead"];
export type NewApiKey = components["schemas"]["ApiKeyCreate"];
export type AuditEntry = components["schemas"]["AuditEntryRead"];
export type AuditAction = components["schemas"]["AuditAction"];
export type HeldFile = components["schemas"]["HeldDocument"];
export type Language = NoticeSummary["language"];

/** `fetch` with the access token. An expired token is renewed once. */
export async function signedFetch(input: Request): Promise<Response> {
  const retry = input.clone();
  const send = (request: Request, token: string | null) => {
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    return fetch(request);
  };
  const response = await send(input, accessToken());
  if (response.status !== 401) return response;
  return (await renewSession()) ? send(retry, accessToken()) : response;
}

export const api = createClient<paths>({ baseUrl: API_URL, fetch: signedFetch });

/** A failed request, with a message a person can act on. */
export class RequestFailed extends Error {
  constructor(
    readonly status: number,
    messages: Record<number, string> = {},
  ) {
    super(
      messages[status] ??
        MESSAGES[status] ??
        "Something went wrong on our side. Try again in a minute.",
    );
  }
}

const MESSAGES: Record<number, string> = {
  401: "Your session has ended. Sign in again.",
  404: "This document doesn't exist, or it isn't yours.",
  422: "That question is too short or too long. Use 3 to 1,000 characters.",
  429: "That's a lot of questions at once. Wait a minute, then ask again.",
  503: "The answering model isn't running. Start it, then ask again.",
};
