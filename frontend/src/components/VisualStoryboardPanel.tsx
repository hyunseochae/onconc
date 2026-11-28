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
          <h2>2. 비쥬얼 스토리보드 (사진 · 화면 앵글 · 대사 · 자막 추천)</h2>
          <p className="muted">
            각 씬을 한 행으로 구성해 왼쪽 참고 화면과 오른쪽 화면 앵글·대사·자막 추천을 나란히 확인합니다.
          </p>
        </div>
        <span className="badge badge-neutral">총 {script.sections.length}개 씬</span>
      </div>

      <div className="storyboard-rows">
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
            <article key={idx} className="storyboard-row">
              {/* 왼쪽: 전체 화면이 잘리지 않는 참고 이미지 */}
              <div className="storyboard-left">
                <div className="storyboard-frame-wrap">
                  {imageSrc ? (
                    <img
                      src={imageSrc}
                      alt={`Scene ${idx + 1} - ${sec.section_title}`}
                    />
                  ) : (
                    <div className="storyboard-frame-empty">참고 이미지 없음</div>
                  )}
                </div>
                <div className="storyboard-scene-meta">
                  <strong>Scene {String(idx + 1).padStart(2, "0")}</strong>
                  <span className="badge badge-neutral">{sec.timecode}</span>
                </div>
              </div>

              {/* 오른쪽: 화면 앵글 / 대사 / 자막 추천 3열 가로 배치 */}
              <div className="storyboard-right">
                <div className="storyboard-row-header">
                  <strong style={{ fontSize: 15 }}>{sec.section_title}</strong>
                  {sec.purpose && <span className="badge badge-neutral">{sec.purpose}</span>}
                </div>

                <div className="storyboard-cols">
                  <div className="storyboard-field">
                    <div className="storyboard-label">화면 앵글 / 촬영 연출</div>
                    <p style={{ fontSize: 13, lineHeight: 1.6 }}>{sec.shooting_guide}</p>
                    {sec.editing_guide && (
                      <p className="muted" style={{ fontSize: 12, marginTop: "auto" }}>
                        편집 포인트: {sec.editing_guide}
                      </p>
                    )}
                  </div>

                  <div className="storyboard-field">
                    <div className="storyboard-label">대사 (나레이션)</div>
                    <p style={{ fontSize: 13, lineHeight: 1.6, whiteSpace: "pre-wrap" }}>
                      {sec.narration}
                    </p>
                  </div>

                  <div className="storyboard-field">
                    <div className="storyboard-label">자막 추천</div>
                    <p
                      style={{
                        fontSize: 14,
                        fontWeight: 700,
                        color: "var(--primary-soft)",
                        lineHeight: 1.55,
                      }}
                    >
                      {subtitle}
                    </p>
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
