export async function onRequestGet({ env }) {
  const origin = env.MATCH_API_ORIGIN || "https://los-intocables.onrender.com";
  try {
    const response = await fetch(new URL("/api/matches/detailed", origin), {
      headers: { Accept: "application/json" },
      redirect: "error",
      signal: AbortSignal.timeout(25000)
    });
    if (!response.ok) throw new Error("Backend HTTP " + response.status);
    const data = await response.json();
    if (!Array.isArray(data.matches)) throw new Error("Invalid match response");
    return Response.json(data, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ detail: "No se pudo consultar la API de partidos" }, { status: 502, headers: { "Cache-Control": "no-store" } });
  }
}
