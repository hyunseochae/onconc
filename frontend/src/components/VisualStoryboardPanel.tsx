"use client";

import { resolveMediaUrl } from "@/lib/api";
import type { AnalysisReport, GeneratedScript } from "@/types/api";

interface VisualStoryboardPanelProps {
  script: GeneratedScript;
  analysis?: AnalysisReport | null;
  fallbackThumbnailUrl?: string | null;
}

export function VisualStoryboardPanel({
  script,
  analysis,
  fallbackThumbnailUrl,
}: VisualStoryboardPanelProps) {
  const keyframes = analysis?.keyframes ?? [];

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>2. 비쥬얼 스토리보드 (이미지 · 나레이션 · 자막)</h2>
          <p className="muted">
            장면별 참고 이미지, 실제 나레이션 문구, 화면 자막 문구를 한눈에 확인합니다.
          </p>
        </div>
        <span className="badge badge-neutral">총 {script.sections.length}개 씬</span>
      </div>

      <div className="storyboard-grid">
        {script.sections.map((sec, idx) => {
          const fallbackKf =
            keyframes.length > 0
              ? keyframes[
                  Math.min(
                    keyframes.length - 1,
                    Math.round((idx * (keyframes.length - 1)) / Math.max(1, script.sections.length - 1))
                  )
                ]?.image_url
              : null;

          const imageSrc =
            resolveMediaUrl(sec.reference_frame_url || fallbackKf) ||
            fallbackThumbnailUrl ||
            null;

          const subtitle =
            sec.subtitle_text?.trim() ||
            sec.narration.split(".")[0]?.trim() ||
            sec.section_title;

          return (
            <article key={idx} className="storyboard-card">
              <div className="storyboard-frame-wrap">
                {imageSrc ? (
                  <img
                    src={imageSrc}
                    alt={`Scene ${idx + 1} - ${sec.section_title}`}
                  />
                ) : (
                  <div className="storyboard-frame-empty">참고 이미지 없음</div>
                )}
                <span className="storyboard-timecode">
                  Scene {idx + 1} · {sec.timecode}
                </span>
                <div className="storyboard-caption-overlay">{subtitle}</div>
              </div>

              <div className="storyboard-body">
                <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <strong style={{ fontSize: 14 }}>{sec.section_title}</strong>
                  {sec.purpose && <span className="badge badge-neutral">{sec.purpose}</span>}
                </div>

                <div className="storyboard-field">
                  <div className="storyboard-label">나레이션 문구</div>
                  <p style={{ fontSize: 13, lineHeight: 1.55 }}>{sec.narration}</p>
                </div>

                <div className="storyboard-field">
                  <div className="storyboard-label">자막 문구</div>
                  <p style={{ fontSize: 13, fontWeight: 700, color: "#fde047" }}>
                    {subtitle}
                  </p>
                </div>

                <div className="muted" style={{ fontSize: 12 }}>
                  <div>
                    <strong style={{ color: "#cbd5e1" }}>촬영:</strong> {sec.shooting_guide}
                  </div>
                  <div>
                    <strong style={{ color: "#cbd5e1" }}>편집:</strong> {sec.editing_guide}
                  </div>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
