// Minimal client for the BabyLanguage JSON API (Bearer auth).

// Server address. On a phone it must be reachable from the device: set
// EXPO_PUBLIC_API_URL (e.g. http://192.168.1.20:8000) in mobile/.env.
// 10.0.2.2 is the host machine as seen from the Android emulator.
export const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? "http://10.0.2.2:8000").replace(
  /\/$/,
  "",
);

let token: string | null = null;

export function setToken(value: string | null) {
  token = value;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

type Options = { method?: string; body?: unknown; form?: FormData };

export async function api<T>(path: string, { method, body, form }: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`${API_URL}/api${path}`, {
      method: method ?? (body !== undefined || form ? "POST" : "GET"),
      headers,
      body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
    });
  } catch {
    throw new ApiError(0, "Serveur injoignable");
  }
  if (!response.ok) {
    let message = "Erreur";
    try {
      const detail = (await response.json()).detail;
      // FastAPI validation errors are a list of {msg}.
      message = typeof detail === "string" ? detail : (detail?.[0]?.msg ?? message);
    } catch {
      /* non-JSON body */
    }
    throw new ApiError(response.status, message);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}
