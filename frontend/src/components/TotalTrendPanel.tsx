"use client";

import type { TotalTrendResponse, TrendTopicItem } from "@/types/api";

interface TotalTrendPanelProps {
  data: TotalTrendResponse;
  selectedTrendKeyword: string | null;
  recommending: boolean;
  onApplyTrend: (item: TrendTopicItem) => void;
  onSearchYoutubeWithTrend: (item: TrendTopicItem) => void;
}

const EVIDENCE_LABEL: Record<string, string> = {
  youtube_recent: "YT 최근 30일",
  youtube_popular: "YT 인기차트",
  google_news: "뉴스 14일",
  google_trends: "구글 트렌드",
};

export function TotalTrendPanel({
  data,
  selectedTrendKeyword,
  recommending,
  onApplyTrend,
  onSearchYoutubeWithTrend,
}: TotalTrendPanelProps) {
  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>Total Trend Agent — 지금 뜨는 트렌드 추천</h2>
          {data.overall_trend_brief && <p className="muted">{data.overall_trend_brief}</p>}
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="badge badge-neutral">{data.category}</span>
          {data.is_mock && <span className="badge badge-caution">Mock 트렌드</span>}
        </div>
      </div>

      {data.message && (
        <div className="error-banner" style={{ marginBottom: 14 }}>
          {data.message}
        </div>
      )}

      {data.trends.length > 0 && <div className="sub-grid">
        {data.trends.map((item) => {
          const isSelected = selectedTrendKeyword === item.keyword;
          return (
            <article
              key={item.trend_id}
              className="sub-box"
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 8,
                borderColor: isSelected ? "var(--primary)" : undefined,
                boxShadow: isSelected ? "0 0 0 2px rgba(99, 102, 241, 0.25)" : undefined,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <strong style={{ fontSize: 15 }}>{item.keyword}</strong>
                <span className="badge badge-safe" title="수집된 최근 신호 기반 추정 화제성">
                  추정 화제성 {item.heat_score}
                </span>
              </div>

              {item.search_query && (
                <div className="muted" style={{ fontSize: 12 }}>
                  <strong style={{ color: "#a5b4fc" }}>YouTube 검색어:</strong> {item.search_query}
                </div>
              )}

              <p style={{ fontSize: 13, color: "#dbe4ff" }}>{item.summary}</p>
              <p className="muted">
                <strong style={{ color: "#cbd5e1" }}>추천 기획 각도:</strong> {item.suggested_angle}
              </p>

              {item.evidences && item.evidences.length > 0 && (
                <div
                  style={{
                    background: "#0d1322",
                    border: "1px solid var(--border)",
                    borderRadius: 8,
                    padding: "8px 10px",
                    display: "flex",
                    flexDirection: "column",
                    gap: 5,
                  }}
                >
                  <div style={{ fontSize: 11, fontWeight: 700, color: "#93c5fd" }}>
                    실시간 수집 근거 ({item.evidences.length}건)
                  </div>
                  {item.evidences.map((ev, eIdx) => (
                    <div key={eIdx} style={{ fontSize: 12, lineHeight: 1.4 }}>
                      <span className="badge badge-neutral" style={{ marginRight: 6 }}>
                        {EVIDENCE_LABEL[ev.source_type] || ev.source_type}
                      </span>
                      {ev.url ? (
                        <a href={ev.url} target="_blank" rel="noreferrer">
                          {ev.title}
                        </a>
                      ) : (
                        <span>{ev.title}</span>
                      )}
                      {ev.metric && <span className="muted"> · {ev.metric}</span>}
                    </div>
                  ))}
                </div>
              )}

              {item.source_signals.length > 0 && (
                <div className="chip-row" style={{ marginBottom: 4 }}>
                  {item.source_signals.map((sig) => (
                    <span key={sig} className="badge badge-neutral">
                      {sig}
                    </span>
                  ))}
                </div>
              )}

              <div style={{ display: "flex", gap: 8, marginTop: "auto" }}>
                <button
                  type="button"
                  className="btn btn-secondary"
                  style={{ flex: 1 }}
                  onClick={() => onApplyTrend(item)}
                >
                  {isSelected ? "주제에 적용됨 ✓" : "내 주제에 적용"}
                </button>
                <button
                  type="button"
                  className="btn btn-primary"
                  style={{ flex: 1 }}
                  disabled={recommending}
                  onClick={() => onSearchYoutubeWithTrend(item)}
                >
                  유튜브 영상 찾기
                </button>
              </div>
            </article>
          );
        })}
      </div>}
    </section>
  );
}
