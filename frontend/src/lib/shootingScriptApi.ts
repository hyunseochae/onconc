// POST /api/shooting-script/pdf 호출 → PDF 다운로드 (기존 lib/api.ts와 분리)
import type { ShootingScriptRequest } from "@/types/shootingScript";

export async function downloadShootingScriptPdf(payload: ShootingScriptRequest, signal?: AbortSignal): Promise<void> {
  const response = await fetch("/api/shooting-script/pdf", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    let message = detail;
    try {
      message = JSON.parse(detail).detail ?? detail;
    } catch {
      /* plain text */
    }
    throw new Error(message || `촬영 대본 PDF 생성에 실패했습니다 (${response.status})`);
  }

  const blob = await response.blob();
  const safeTopic = (payload.user_topic || payload.category).replace(/[\\/:*?"<>|]/g, "").slice(0, 40);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `촬영대본_${safeTopic}_${payload.target_length_sec}초.pdf`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
