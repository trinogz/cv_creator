export function inTauri(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function rpc<T>(
  method: string,
  params: Record<string, unknown> = {},
): Promise<T> {
  try {
    if (inTauri()) {
      const { invoke } = await import("@tauri-apps/api/core");
      return await invoke<T>("rpc", { method, params });
    }
    const response = await fetch("/rpc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: Date.now(), method, params }),
    });
    const body = (await response.json()) as {
      ok?: boolean;
      result?: T;
      error?: { message?: string };
    };
    if (!body.ok) {
      throw new Error(body.error?.message || "Request failed.");
    }
    return body.result as T;
  } catch (error) {
    throw normalizeError(error);
  }
}

function normalizeError(error: unknown): Error {
  if (error instanceof TypeError) {
    return new Error("Could not reach the local database service.");
  }
  if (error instanceof Error) return error;
  if (typeof error === "string") return new Error(error);
  return new Error("Request failed.");
}
