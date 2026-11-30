"use client";

import { resolveMediaUrl } from "@/lib/api";
import type { RiskReport } from "@/types/api";

interface RiskReportPanelProps {
  report: RiskReport;
}

const LEVEL_LABEL: Record<RiskReport["risk_level"], string> = {
  safe: "안전 (Safe)",
  caution: "주의 (Caution)",
  warning: "경고 (Warning)",
  danger: "위험 (Danger)",
};

const SEVERITY_BADGE: Record<string, string> = {
  low: "badge-safe",
  medium: "badge-caution",
  high: "badge-warning",
  critical: "badge-danger",
};

const SOURCE_LABEL: Record<string, string> = {
  original_video: "원본 영상",
  generated_script: "생성 대본",
  both: "원본 + 대본 공통",
};

export function RiskReportPanel({ report }: RiskReportPanelProps) {
  return (
    <section className="card result-panel">
      <div className="card-title">
        <div><h2>4. 리스크 진단 리포트</h2><p className="muted">선택한 원본 영상에서 확인된 위험 신호와 근거를 정리합니다.</p></div>
        <span className={`badge badge-${report.risk_level}`}>
          {LEVEL_LABEL[report.risk_level]}
        </span>
      </div>

      <div className="risk-score-banner">
        <div>
          <div className="muted">종합 리스크 점수 (0~100)</div>
          <div className="risk-score-number">{report.overall_risk_score}점</div>
        </div>
        <p style={{ flex: 1, fontSize: 14 }}>{report.summary}</p>
      </div>

      <h3 style={{ fontSize: 15, marginBottom: 10 }}>
        감지된 리스크 항목 ({report.risk_items.length}건)
      </h3>
      {report.risk_items.map((item) => {
        const evidenceUrl = resolveMediaUrl(item.evidence_frame_url);
        return (
          <article key={item.risk_id} className="risk-card">
            <div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 6 }}>
                <span className={`badge ${SEVERITY_BADGE[item.severity] || "badge-neutral"}`}>
                  {item.severity.toUpperCase()}
                </span>
                <span className="badge badge-neutral">{item.category}</span>
                <span className="badge badge-neutral">{SOURCE_LABEL[item.source] || item.source}</span>
                {item.timecode && <span className="badge badge-neutral">{item.timecode}</span>}
              </div>

              <div style={{ fontWeight: 700, marginBottom: 4 }}>
                [{item.risk_id}] {item.title}
              </div>
              <p style={{ fontSize: 13, marginBottom: 6 }}>{item.description}</p>

              {item.script_excerpt && (
                <p className="muted" style={{ marginBottom: 4 }}>
                  문제 발췌: &ldquo;{item.script_excerpt}&rdquo;
                </p>
              )}
              {item.policy_or_law_ref && (
                <p className="muted">관련 기준: {item.policy_or_law_ref}</p>
              )}
            </div>

            {evidenceUrl && (
              <img
                src={evidenceUrl}
                alt={`${item.risk_id} 근거 키프레임`}
                className="risk-evidence-img"
              />
            )}
          </article>
        );
      })}

      <div className="sub-grid" style={{ marginTop: 16 }}>
        <div className="sub-box">
          <h3>예상 비판 / 악플 시뮬레이션</h3>
          {report.simulated_comments.map((c, idx) => (
            <div key={idx} className="comment-bubble">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <strong style={{ fontSize: 13 }}>{c.persona}</strong>
                <span className="muted">{c.trigger_point}</span>
              </div>
              <p style={{ fontSize: 13 }}>&ldquo;{c.comment}&rdquo;</p>
            </div>
          ))}
        </div>

        <div className="sub-box">
          <h3>수정 대안 (Mitigations)</h3>
          {report.mitigations.map((m, idx) => (
            <div key={idx} className="comment-bubble">
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                <strong style={{ fontSize: 13 }}>{m.issue_ref}</strong>
                <span className="badge badge-neutral">{m.action_type}</span>
              </div>
              <p style={{ fontSize: 13, marginBottom: 6 }}>{m.guidance}</p>
              {m.before_example && (
                <p className="muted">수정 전: {m.before_example}</p>
              )}
              {m.after_example && (
                <p style={{ fontSize: 12, color: "var(--primary-soft)", fontWeight: 600 }}>수정 후: {m.after_example}</p>
              )}
            </div>
          ))}
        </div>
      </div>

      {report.pre_upload_checklist.length > 0 && (
        <div className="sub-box" style={{ marginTop: 14 }}>
          <h3>업로드 전 최종 체크리스트</h3>
          <ul>
            {report.pre_upload_checklist.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
