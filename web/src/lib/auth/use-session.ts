"use client";

import { useEffect, useSyncExternalStore } from "react";

import { onSessionChange, renewSession, sessionState } from "./session";

/** Whether someone is signed in; asks the API once when it isn't known yet. */
export function useSession() {
  const state = useSyncExternalStore(onSessionChange, sessionState, () => "checking" as const);
  useEffect(() => {
    if (sessionState() === "checking") void renewSession();
  }, []);
  return state;
}
