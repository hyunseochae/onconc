// POST /api/recommend 및 POST /api/analyze(SSE 스트림) 호출 유틸

import type {
  AnalysisReport,
  AnalysisStatusEvent,
  AnalyzeRequest,
  RecommendRequest,
  RecommendResponse,
  RiskReport,
  TitleIdeasRequest,
  TitleIdeasResponse,
  TotalTrendRequest,
  TotalTrendResponse,
} from "@/types/api";

// /api/analyze는 전용 스트리밍 Route Handler(src/app/api/analyze/route.ts)로 버퍼링 없이 전송하고,
// 나머지 /api, /media는 next.config.ts rewrites를 통해 백엔드로 프록시합니다.
const API_BASE = "";

export function resolveMediaUrl(url?: string | null): string | null {
  if (!url) return null;
  if (url.startsWith("http://") || url.startsWith("https://")) {
    return url;
  }
  return `${API_BASE}${url.startsWith("/") ? url : `/${url}`}`;
}

export async function fetchTotalTrends(
  payload: TotalTrendRequest
): Promise<TotalTrendResponse> {
  const response = await fetch(`${API_BASE}/api/trends`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `전체 트렌드 탐색 API 호출 실패 (${response.status})`);
  }

  return (await response.json()) as TotalTrendResponse;
}

export async function fetchRecommendations(
  payload: RecommendRequest
): Promise<RecommendResponse> {
  const response = await fetch(`${API_BASE}/api/recommend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `추천 API 호출 실패 (${response.status})`);
  }

  return (await response.json()) as RecommendResponse;
}

export async function fetchTitleIdeas(payload: TitleIdeasRequest): Promise<TitleIdeasResponse> {
  const response = await fetch(`${API_BASE}/api/title-ideas`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `제목 생성에 실패했습니다 (${response.status})`);
  }
  return (await response.json()) as TitleIdeasResponse;
}

export interface AnalyzeStreamCallbacks {
  onStatus?: (event: AnalysisStatusEvent) => void;
  onAnalysis?: (report: AnalysisReport) => void;
  onRisk?: (risk: RiskReport) => void;
  onComplete?: () => void;
  onError?: (message: string) => void;
}

export async function streamAnalysis(
  payload: AnalyzeRequest,
  callbacks: AnalyzeStreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/analyze`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    },
    body: JSON.stringify(payload),
    signal,
  });

  if (!response.ok || !response.body) {
    const detail = await response.text().catch(() => "");
    throw new Error(detail || `분석 스트림 시작 실패 (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (rawBlock: string) => {
    const lines = rawBlock.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice("event:".length).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice("data:".length).trim());
      }
    }

    if (dataLines.length === 0) return;
    const rawData = dataLines.join("\n");

    try {
      const parsed = JSON.parse(rawData);
      switch (eventName) {
        case "status":
          callbacks.onStatus?.(parsed as AnalysisStatusEvent);
          break;
        case "analysis_result":
          callbacks.onAnalysis?.(parsed as AnalysisReport);
          break;
        case "risk_result":
          callbacks.onRisk?.(parsed as RiskReport);
          break;
        case "complete":
          callbacks.onComplete?.();
          break;
        case "error":
          callbacks.onError?.(parsed?.message || "분석 중 오류가 발생했습니다.");
          break;
      }
    } catch {
      // 손상된 이벤트 청크는 무시
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const block = buffer.slice(0, boundary).trim();
      buffer = buffer.slice(boundary + 2);
      if (block) {
        dispatchBlock(block);
      }
      boundary = buffer.indexOf("\n\n");
    }
  }

  if (buffer.trim()) {
    dispatchBlock(buffer.trim());
  }
}
