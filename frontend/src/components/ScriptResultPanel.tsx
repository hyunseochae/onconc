"use client";

import { useMemo, useState } from "react";
import type { GeneratedScript } from "@/types/api";

interface ScriptResultPanelProps {
  script: GeneratedScript;
}

export function buildScriptPlainText(script: GeneratedScript): string {
  const lines: string[] = [
    "========================================",
    "ONCONC 벤치마킹 대본 초안",
    "========================================",
    "",
    "[추천 제목 후보]",
    ...script.title_ideas.map((t, idx) => `${idx + 1}. ${t}`),
    "",
    `[목표 러닝타임] ${script.target_duration}`,
    `[썸네일 카피] ${script.thumbnail_copy}`,
    `[기획 컨셉] ${script.concept_summary}`,
    "",
    "----------------------------------------",
    "[타임코드별 대본]",
    "----------------------------------------",
  ];

  script.sections.forEach((sec, idx) => {
    lines.push("");
    lines.push(`# Scene ${idx + 1}. ${sec.section_title} (${sec.timecode})`);
    if (sec.subtitle_text) {
      lines.push(`[자막] ${sec.subtitle_text}`);
    }
    lines.push(`[나레이션] ${sec.narration}`);
    lines.push(`[촬영 가이드] ${sec.shooting_guide}`);
    lines.push(`[편집 가이드] ${sec.editing_guide}`);
  });

  if (script.cta_closing) {
    lines.push("");
    lines.push("----------------------------------------");
    lines.push(`[마무리 CTA] ${script.cta_closing}`);
  }

  return lines.join("\n");
}

export function ScriptResultPanel({ script }: ScriptResultPanelProps) {
  const [copied, setCopied] = useState(false);
  const [viewMode, setViewMode] = useState<"text" | "cards">("text");

  const plainText = useMemo(() => buildScriptPlainText(script), [script]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(plainText);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const handleDownloadTxt = () => {
    const blob = new Blob([plainText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "onconc_script_draft.txt";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>1. 대본 초안 (복사 · .txt 파일)</h2>
          <p className="muted">
            바로 복사하거나 텍스트 파일(.txt)로 저장해 촬영 대본으로 활용할 수 있습니다.
          </p>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          <span className="badge badge-neutral">목표: {script.target_duration}</span>
          {script.is_mock && <span className="badge badge-caution">Mock 대본</span>}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setViewMode(viewMode === "text" ? "cards" : "text")}
          >
            {viewMode === "text" ? "구간 카드 보기" : "텍스트 원문 보기"}
          </button>
          <button type="button" className="btn btn-secondary" onClick={handleCopy}>
            {copied ? "복사 완료!" : "텍스트 복사"}
          </button>
          <button type="button" className="btn btn-primary" onClick={handleDownloadTxt}>
            .txt 다운로드
          </button>
        </div>
      </div>

      {viewMode === "text" ? (
        <textarea
          className="draft-textarea"
          readOnly
          value={plainText}
          aria-label="복사 가능한 대본 초안 텍스트"
        />
      ) : (
        <div>
          <div className="sub-grid" style={{ marginBottom: 14 }}>
            <div className="sub-box">
              <h3>추천 제목 후보</h3>
              <ul>
                {script.title_ideas.map((title, idx) => (
                  <li key={idx}>{title}</li>
                ))}
              </ul>
            </div>
            <div className="sub-box">
              <h3>썸네일 &amp; 기획 컨셉</h3>
              <p style={{ fontSize: 13, marginBottom: 8 }}>{script.concept_summary}</p>
              {script.thumbnail_copy && (
                <p className="muted">썸네일 제안: {script.thumbnail_copy}</p>
              )}
            </div>
          </div>

          {script.sections.map((sec, idx) => (
            <article key={idx} className="script-section">
              <div className="script-meta">
                <strong>
                  Scene {idx + 1}. {sec.section_title}
                </strong>
                <span className="badge badge-neutral">{sec.timecode}</span>
              </div>
              {sec.subtitle_text && (
                <p style={{ fontSize: 13, color: "#fde047", marginBottom: 8 }}>
                  자막: {sec.subtitle_text}
                </p>
              )}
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
        </div>
      )}
    </section>
  );
}
