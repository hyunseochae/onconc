"use client";

import { useState } from "react";
import type { GeneratedScript } from "@/types/api";

interface ScriptResultPanelProps {
  script: GeneratedScript;
}

export function ScriptResultPanel({ script }: ScriptResultPanelProps) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    const text = [
      `# 추천 제목 후보\n${script.title_ideas.map((t) => `- ${t}`).join("\n")}`,
      `\n# 썸네일 제안\n${script.thumbnail_copy}`,
      `\n# 기획 컨셉\n${script.concept_summary}`,
      "\n# 타임코드별 대본",
      ...script.sections.map(
        (s) =>
          `\n[${s.timecode}] ${s.section_title}\n대사: ${s.narration}\n촬영: ${s.shooting_guide}\n편집: ${s.editing_guide}`
      ),
      `\n# 마무리 CTA\n${script.cta_closing}`,
    ].join("\n");

    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="card">
      <div className="card-title">
        <h2>6단계. 벤치마킹 촬영 대본</h2>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="badge badge-neutral">목표 길이: {script.target_duration}</span>
          {script.is_mock && <span className="badge badge-caution">Mock 대본</span>}
          <button type="button" className="btn btn-secondary" onClick={handleCopy}>
            {copied ? "복사 완료!" : "전체 대본 복사"}
          </button>
        </div>
      </div>

      <p style={{ fontSize: 14, marginBottom: 14 }}>{script.concept_summary}</p>

      <div className="sub-grid" style={{ marginBottom: 16 }}>
        <div className="sub-box">
          <h3>추천 제목 후보</h3>
          <ul>
            {script.title_ideas.map((title, idx) => (
              <li key={idx}>{title}</li>
            ))}
          </ul>
        </div>
        <div className="sub-box">
          <h3>썸네일 & 적용 벤치마킹 포인트</h3>
          {script.thumbnail_copy && (
            <p style={{ fontSize: 13, marginBottom: 8 }}>{script.thumbnail_copy}</p>
          )}
          <ul>
            {script.applied_benchmark_points.map((pt, idx) => (
              <li key={idx}>{pt}</li>
            ))}
          </ul>
        </div>
      </div>

      {script.sections.map((sec, idx) => (
        <article key={idx} className="script-section">
          <div className="script-meta">
            <strong>
              {idx + 1}. {sec.section_title}
            </strong>
            <div style={{ display: "flex", gap: 6 }}>
              {sec.purpose && <span className="badge badge-neutral">{sec.purpose}</span>}
              <span className="badge badge-neutral">{sec.timecode}</span>
            </div>
          </div>

          <div className="narration-box">{sec.narration}</div>

          <div className="sub-grid">
            <div className="muted">
              <strong style={{ color: "#cbd5e1" }}>촬영 가이드:</strong> {sec.shooting_guide}
            </div>
            <div className="muted">
              <strong style={{ color: "#cbd5e1" }}>편집 가이드:</strong> {sec.editing_guide}
            </div>
          </div>
        </article>
      ))}

      {script.cta_closing && (
        <div className="sub-box">
          <h3>마무리 CTA 멘트</h3>
          <p style={{ fontSize: 13 }}>{script.cta_closing}</p>
        </div>
      )}
    </section>
  );
}
