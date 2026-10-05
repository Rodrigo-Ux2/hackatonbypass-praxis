import { API_URL } from "@/lib/api";

/** The browser uses the same origin, also when entering from another device. */
export async function GET(request: Request) {
  try {
    const response = await fetch(`${API_URL}/events`, {
      headers: { accept: "text/event-stream" },
      signal: request.signal,
      cache: "no-store",
    });
    if (!response.ok) {
      await response.body?.cancel();
      return new Response(null, { status: 503 });
    }
    return new Response(response.body, {
      headers: {
        "content-type": "text/event-stream",
        "cache-control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return new Response(null, { status: 503 });
  }
}
