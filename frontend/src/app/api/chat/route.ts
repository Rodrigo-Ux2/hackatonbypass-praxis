import { API_URL } from "@/lib/api";

export async function POST(request: Request) {
  try {
    const respuesta = await fetch(`${API_URL}/chat`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: await request.text(), signal: request.signal, cache: "no-store",
    });
    return new Response(respuesta.body, {
      status: respuesta.status,
      headers: {
        "content-type": respuesta.headers.get("content-type") ?? "application/json",
        "cache-control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    return Response.json({ mensaje: "No se pudo conectar con la API de Centinela." }, { status: 503 });
  }
}
