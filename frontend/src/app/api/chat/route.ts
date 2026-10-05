import { API_URL } from "@/lib/api";

export async function POST(request: Request) {
  try {
    const response = await fetch(`${API_URL}/chat`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: await request.text(), signal: request.signal, cache: "no-store",
    });
    return new Response(response.body, {
      status: response.status,
      headers: {
        "content-type": response.headers.get("content-type") ?? "application/json",
        "cache-control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return Response.json({ message: "No se pudo conectar con la API de Centinela." }, { status: 503 });
  }
}
