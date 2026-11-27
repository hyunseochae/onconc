"use client";

import type { TotalTrendResponse, TrendTopicItem } from "@/types/api";

interface TotalTrendPanelProps {
  data: TotalTrendResponse;
  selectedTrendKeyword: string | null;
  recommending: boolean;
  onApplyTrend: (item: TrendTopicItem) => void;
  onSearchYoutubeWithTrend: (item: TrendTopicItem) => void;
}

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
          <p className="muted">{data.overall_trend_brief}</p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="badge badge-neutral">{data.category}</span>
          {data.is_mock && <span className="badge badge-caution">Mock 트렌드</span>}
        </div>
      </div>

      <div className="sub-grid">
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
                <span className="badge badge-safe">화제성 {item.heat_score}</span>
              </div>

              <p style={{ fontSize: 13, color: "#dbe4ff" }}>{item.summary}</p>
              <p className="muted">
                <strong style={{ color: "#cbd5e1" }}>추천 기획 각도:</strong> {item.suggested_angle}
              </p>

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
      </div>
    </section>
  );
}
