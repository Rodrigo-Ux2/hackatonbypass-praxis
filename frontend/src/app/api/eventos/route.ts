import { API_URL } from "@/lib/api";

/** El navegador usa el mismo origen, también al entrar desde otro dispositivo. */
export async function GET(request: Request) {
  try {
    const respuesta = await fetch(`${API_URL}/eventos`, {
      headers: { accept: "text/event-stream" },
      signal: request.signal,
      cache: "no-store",
    });
    if (!respuesta.ok) {
      await respuesta.body?.cancel();
      return new Response(null, { status: 503 });
    }
    return new Response(respuesta.body, {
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
