import type { SignalsResponse } from "@/types/shortage";

export const AGENT_API_URL = "http://127.0.0.1:8123";

// `since` is an ISO date; the agent picks its default window when it is absent.
export async function fetchSignals(since?: string): Promise<SignalsResponse> {
  const query = since ? `?since=${encodeURIComponent(since)}` : "";
  const res = await fetch(`${AGENT_API_URL}/api/shortages/signals${query}`, {
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`The data service answered ${res.status}`);
  }
  return (await res.json()) as SignalsResponse;
}
