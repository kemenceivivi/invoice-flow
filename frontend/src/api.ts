export type HealthStatus = "ok" | "error";

export interface HealthResponse {
  status: HealthStatus;
  database: HealthStatus;
}

// The backend answers with a JSON body on both 200 and 503, so the status code is not checked here.
// Network errors and non-JSON responses (e.g. backend not running) reject the promise.
export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch("/api/health");
  return (await response.json()) as HealthResponse;
}
