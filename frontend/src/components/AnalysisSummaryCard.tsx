"use client";

import { resolveMediaUrl } from "@/lib/api";
import type { AnalysisReport } from "@/types/api";

interface AnalysisSummaryCardProps {
  report: AnalysisReport;
}

export function AnalysisSummaryCard({ report }: AnalysisSummaryCardProps) {
  return (
    <section className="card">
      <div className="card-title">
        <h2>5단계. 멀티모달 영상 분석 리포트</h2>
        <div style={{ display: "flex", gap: 8 }}>
          <span className="badge badge-neutral">
            자막 출처: {report.transcript_source}
          </span>
          <span className="badge badge-neutral">
            VLM 호출: {report.vlm_calls_used}/2회
          </span>
        </div>
      </div>

      <p style={{ fontSize: 14, marginBottom: 14 }}>{report.transcript_summary}</p>

      <div className="sub-grid" style={{ marginBottom: 16 }}>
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
        </div>

        <div className="sub-box">
          <h3>성공 요인 & 편집 패턴</h3>
          <ul>
            {report.editing_patterns.map((p, idx) => (
              <li key={`ep-${idx}`}>편집: {p}</li>
            ))}
            {report.success_factors.map((f, idx) => (
              <li key={`sf-${idx}`}>성공 요인: {f}</li>
            ))}
          </ul>
          {report.audience_reaction_summary && (
            <p className="muted" style={{ marginTop: 10 }}>
              시청자 반응: {report.audience_reaction_summary}
            </p>
          )}
        </div>
      </div>

      {report.sections.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <h3 style={{ fontSize: 15, marginBottom: 10 }}>구간별 전개 분석</h3>
          <div className="sub-grid">
            {report.sections.map((sec, idx) => (
              <div key={idx} className="sub-box">
                <div className="script-meta">
                  <strong>{sec.section_title}</strong>
                  <span className="badge badge-neutral">{sec.timecode}</span>
                </div>
                <p style={{ fontSize: 13, marginBottom: 6 }}>{sec.narrative_summary}</p>
                {sec.editing_style && (
                  <p className="muted">편집: {sec.editing_style}</p>
                )}
                {sec.visual_notes && (
                  <p className="muted">시각 소견: {sec.visual_notes}</p>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {report.keyframes.length > 0 && (
        <div>
          <h3 style={{ fontSize: 15 }}>추출된 주요 키프레임 ({report.keyframes.length}장)</h3>
          <div className="keyframe-strip">
            {report.keyframes.slice(0, 8).map((kf) => {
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
