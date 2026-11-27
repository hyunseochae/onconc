"use client";

import { resolveMediaUrl } from "@/lib/api";
import type { AnalysisReport } from "@/types/api";

interface AnalysisSummaryCardProps {
  report: AnalysisReport;
  trendKeywords?: string[];
}

export function AnalysisSummaryCard({
  report,
  trendKeywords = [],
}: AnalysisSummaryCardProps) {
  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>3. 분석 리포트 — 트렌드 &amp; 성공 요인</h2>
          <p className="muted">
            연관 트렌드, 시청자 반응 및 성공 요인, 초반 훅·편집 패턴을 종합 정리합니다.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <span className="badge badge-neutral">
            자막: {report.transcript_source}
          </span>
          <span className="badge badge-neutral">
            VLM: {report.vlm_calls_used}/2회
          </span>
        </div>
      </div>

      {/* 3-1. 트렌드 연관 분석 */}
      <div className="sub-box" style={{ marginBottom: 14 }}>
        <h3>트렌드 — 어떤 트렌드와 연관되어 있는가</h3>
        {trendKeywords.length > 0 && (
          <div className="chip-row" style={{ marginBottom: 10 }}>
            {trendKeywords.map((kw) => (
              <span key={kw} className="badge badge-neutral">
                #{kw}
              </span>
            ))}
          </div>
        )}
        <ul>
          {(report.trend_relations?.length
            ? report.trend_relations
            : [
                "초반 15초 내 핵심 결론을 선공개해 시청 이탈을 막는 최신 숏폼/미드폼 훅 트렌드와 연관되어 있습니다.",
              ]
          ).map((item, idx) => (
            <li key={`tr-${idx}`}>{item}</li>
          ))}
        </ul>
      </div>

      {/* 3-2. 성공 요인 & 시청자 반응 */}
      <div className="sub-grid" style={{ marginBottom: 14 }}>
        <div className="sub-box">
          <h3>성공 요인 &amp; 시청자 반응</h3>
          <ul>
            {report.success_factors.map((f, idx) => (
              <li key={`sf-${idx}`}>{f}</li>
            ))}
            {report.editing_patterns.map((p, idx) => (
              <li key={`ep-${idx}`}>편집 패턴: {p}</li>
            ))}
          </ul>

          <div className="highlight-reaction">
            <strong>시청자 반응: </strong>
            {report.audience_reaction_summary ||
              "수집된 인기 댓글 및 구성 기반으로 시청자 공감/긍정 반응 요인을 요약했습니다."}
          </div>
        </div>

        <div className="sub-box">
          <h3>초반 훅 분석 ({report.hook_analysis.hook_type})</h3>
          <p style={{ fontSize: 13, marginBottom: 8 }}>{report.hook_analysis.summary}</p>
          <ul>
            {report.hook_analysis.visual_elements.map((item, idx) => (
              <li key={idx}>시각 장치: {item}</li>
            ))}
            {report.hook_analysis.retention_drivers.map((item, idx) => (
              <li key={`ret-${idx}`}>이탈 방지: {item}</li>
            ))}
          </ul>
          <p className="muted" style={{ marginTop: 10 }}>
            요약: {report.transcript_summary}
          </p>
        </div>
      </div>

      {report.keyframes.length > 0 && (
        <div className="report-section-divider">
          <h3 style={{ fontSize: 15 }}>
            전체 구간 추출 키프레임 ({report.keyframes.length}장 ·{" "}
            {report.keyframes[0]?.timestamp_label} ~{" "}
            {report.keyframes[report.keyframes.length - 1]?.timestamp_label})
          </h3>
          <div className="keyframe-strip">
            {report.keyframes.map((kf) => {
              const src = resolveMediaUrl(kf.image_url);
              if (!src) return null;
              return (
                <figure key={kf.frame_id} className="keyframe-item">
                  <img src={src} alt={`${kf.frame_id} (${kf.timestamp_label})`} />
                  <figcaption className="keyframe-caption">
                    {kf.frame_id} · {kf.timestamp_label}
                  </figcaption>
                </figure>
              );
            })}
          </div>
        </div>
      )}
    </section>
  );
}
