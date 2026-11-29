// Same-origin pass-through route for /api/recommend.
// next.config rewrites 프록시는 기본 30초 타임아웃이 있어, 2-트랙 YouTube 검색 + 멀티모달 랭킹 요청은 전용 Route Handler로 전달합니다.
export const dynamic = "force-dynamic";
export const maxDuration = 180;

const BACKEND_BASE = (
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8000"
)
  .replace("localhost", "127.0.0.1")
  .replace(/\/$/, "");

export async function POST(request: Request) {
  const body = await request.text();

  try {
    const upstream = await fetch(`${BACKEND_BASE}/api/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body,
      cache: "no-store",
      signal: AbortSignal.timeout(150_000),
    });

    const text = await upstream.text();
    return new Response(text, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") || "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : "추천 API 서버 연결 시간 초과";
    return new Response(JSON.stringify({ detail: message }), {
      status: 504,
      headers: { "Content-Type": "application/json" },
    });
  }
}
