// Same-origin SSE pass-through route (버퍼링·CORS·IPv6 ::1 지연 없이 백엔드 SSE를 즉시 스트리밍)
export const dynamic = "force-dynamic";

const BACKEND_BASE = (
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8000"
)
  .replace("localhost", "127.0.0.1")
  .replace(/\/$/, "");

export async function POST(request: Request) {
  const body = await request.text();

  const upstream = await fetch(`${BACKEND_BASE}/api/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body,
    cache: "no-store",
  });

  if (!upstream.ok || !upstream.body) {
    const errText = await upstream.text().catch(() => "Backend SSE error");
    return new Response(errText, { status: upstream.status || 502 });
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream; charset=utf-8",
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    },
  });
}
