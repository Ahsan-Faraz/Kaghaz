/** The signed-in session. The access token lives in memory only; the refresh token is an HttpOnly cookie. */

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type SessionState = "checking" | "in" | "out";

let token: string | null = null;
let state: SessionState = "checking";
let renewing: Promise<boolean> | null = null;
const listeners = new Set<() => void>();

export const accessToken = () => token;
export const sessionState = () => state;

export function onSessionChange(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function startSession(accessTokenValue: string) {
  token = accessTokenValue;
  change("in");
}

/** Exchange the cookie for a new token. One call at a time: a cookie works once, across all tabs. */
export function renewSession(): Promise<boolean> {
  renewing ??= navigator.locks.request("kaghaz-session", renew).finally(() => {
    renewing = null;
  });
  return renewing;
}

export async function endSession() {
  await post("logout").catch(() => null);
  token = null;
  change("out");
}

async function renew(): Promise<boolean> {
  const response = await post("refresh").catch(() => null);
  if (!response?.ok) {
    token = null;
    change("out");
    return false;
  }
  const body = (await response.json()) as { access_token: string };
  startSession(body.access_token);
  return true;
}

const post = (action: "refresh" | "logout") =>
  fetch(`${API_URL}/api/v1/auth/${action}`, { method: "POST", credentials: "include" });

function change(next: SessionState) {
  state = next;
  listeners.forEach((listener) => listener());
}
