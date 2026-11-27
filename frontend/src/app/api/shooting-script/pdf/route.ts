// Same-origin PDF pass-through route.
// next.config rewrites 프록시는 기본 30초 타임아웃이 있어, LLM 생성 시간이 긴 PDF 요청은 전용 Route Handler로 전달합니다.
export const dynamic = "force-dynamic";
export const maxDuration = 300;

const BACKEND_BASE = (
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://127.0.0.1:8000"
)
  .replace("localhost", "127.0.0.1")
  .replace(/\/$/, "");

export async function POST(request: Request) {
  const body = await request.text();

  const upstream = await fetch(`${BACKEND_BASE}/api/shooting-script/pdf`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
    cache: "no-store",
    signal: AbortSignal.timeout(280_000),
  });

  if (!upstream.ok) {
    const errText = await upstream.text().catch(() => "촬영 대본 PDF 생성 실패");
    return new Response(errText, { status: upstream.status || 502 });
  }

  return new Response(await upstream.arrayBuffer(), {
    status: 200,
    headers: {
      "Content-Type": "application/pdf",
      "Content-Disposition": upstream.headers.get("Content-Disposition") || 'attachment; filename="shooting_script.pdf"',
      "Cache-Control": "no-store",
    },
  });
}
