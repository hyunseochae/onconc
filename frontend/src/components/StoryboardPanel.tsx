"use client";

import { useEffect, useMemo, useState } from "react";
import { resolveMediaUrl } from "@/lib/api";
import { buildStoryboardScenes } from "@/lib/storyboard";
import type { AnalysisReport, RiskReport, VideoCandidate, VideoFormat } from "@/types/api";
import { ScriptDownloadButton } from "@/components/ScriptDownloadButton";

interface StoryboardPanelProps {
  report: AnalysisReport;
  selectedVideo: VideoCandidate | null;
  category: string;
  userTopic?: string | null;
  videoFormat?: VideoFormat;
  riskReport?: RiskReport | null;
}

interface LengthOption {
  sec: number;
  label: string;
  scenes: number;
}

const SHORTS_OPTIONS: LengthOption[] = [
  { sec: 20, label: "20초", scenes: 4 },
  { sec: 30, label: "30초", scenes: 6 },
  { sec: 45, label: "45초", scenes: 8 },
  { sec: 60, label: "1분", scenes: 10 },
  { sec: 120, label: "2분", scenes: 12 },
  { sec: 180, label: "3분", scenes: 14 },
];

const LONGFORM_OPTIONS: LengthOption[] = [
  { sec: 180, label: "3분", scenes: 8 },
  { sec: 300, label: "5분", scenes: 10 },
  { sec: 600, label: "10분", scenes: 12 },
  { sec: 900, label: "15분", scenes: 15 },
];

function clock(value: number): string {
  const seconds = Math.max(0, Math.floor(value));
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function formatLength(seconds: number): string {
  return seconds >= 60 ? `${Math.round(seconds / 60)}분` : `${seconds}초`;
}

function levelTime(value: number, totalLength: number): string {
  return totalLength >= 60 ? clock(value) : `${Math.round(value)}초`;
}

export function StoryboardPanel({
  report,
  selectedVideo,
  category,
  userTopic,
  videoFormat = "all",
  riskReport,
}: StoryboardPanelProps) {
  const sourceDuration = selectedVideo?.duration_seconds || report.sections[report.sections.length - 1]?.end_sec || 0;
  const effectiveFormat: "shorts" | "longform" =
    videoFormat === "shorts"
      ? "shorts"
      : videoFormat === "longform"
        ? "longform"
        : sourceDuration > 0 && sourceDuration <= 95
          ? "shorts"
          : "longform";

  const lengthOptions = effectiveFormat === "shorts" ? SHORTS_OPTIONS : LONGFORM_OPTIONS;
  const defaultLen = effectiveFormat === "shorts" ? 30 : 300;

  const [length, setLength] = useState<number>(defaultLen);
  const [appliedLength, setAppliedLength] = useState<number>(defaultLen);

  useEffect(() => {
    setLength(defaultLen);
    setAppliedLength(defaultLen);
  }, [defaultLen]);

  const scenes = useMemo(() => {
    const matchedOpt = lengthOptions.find((o) => o.sec === appliedLength) || lengthOptions[1];
    return buildStoryboardScenes({
      report,
      sourceDuration,
      appliedLength,
      sceneCount: matchedOpt.scenes,
      effectiveFormat,
    });
  }, [appliedLength, effectiveFormat, lengthOptions, report, sourceDuration]);

  return (
    <section className="card result-panel">
      <div className="card-title">
        <div>
          <h2>2. 스토리보드</h2>
          <p className="muted">
            원본 장면과 대사를 근거로 분량별 요약 스토리보드를 구성하고, 새 영상 촬영안은 참고 아이디어로 구분해 보여줍니다.
          </p>
        </div>
        <span className="badge badge-safe">
          {effectiveFormat === "shorts" ? "Short-form" : "Long-form"}
        </span>
      </div>

      <div className="storyboard-toolbar" style={{ borderTop: 0, paddingTop: 0 }}>
        <div>
          <span className="report-kicker">
            {effectiveFormat === "shorts" ? "Short-form 기준 (최대 3분)" : "Long-form 기준"}
          </span>
          <h3>분량별 요약 스토리보드</h3>
        </div>
        <div className="storyboard-length-control">
          <label htmlFor="storyboard-length">스토리보드 길이</label>
          <select
            id="storyboard-length"
            value={length}
            onChange={(event) => setLength(Number(event.target.value))}
          >
            {lengthOptions.map((opt) => (
              <option key={opt.sec} value={opt.sec}>
                {opt.label} ({opt.scenes}장면)
              </option>
            ))}
          </select>
          <button
            className="btn btn-primary"
            type="button"
            onClick={() => setAppliedLength(length)}
          >
            스토리보드 다시 구성
          </button>
          <ScriptDownloadButton
            report={report}
            riskReport={riskReport}
            selectedVideo={selectedVideo}
            category={category}
            userTopic={userTopic}
            lengthSec={appliedLength}
            sourceDuration={sourceDuration}
            scenes={scenes}
          />
        </div>
      </div>

      <div className="storyboard-mode-note">
        {effectiveFormat === "shorts" ? "Short-form" : "Long-form"} {formatLength(appliedLength)} 요약 · {scenes.length}개 장면 · 원본 영상 전체 길이 {sourceDuration ? clock(sourceDuration) : "확인 불가"}에서 주요 구간을 고릅니다. 각 카드에 원본 타임코드를 함께 표시합니다.
      </div>

      <div className="source-storyboard">
        {scenes.map((scene) => {
          const sourceStart = scene.sourceSec;
          const sourceEnd = scene.sourceEndSec;
          const isVertical =
            scene.keyframe?.width && scene.keyframe?.height
              ? scene.keyframe.height > scene.keyframe.width
              : effectiveFormat === "shorts";
          return (
            <article
              className={`source-storyboard-row ${isVertical ? "is-shorts" : "is-longform"}`}
              key={`scene-${scene.index}-${appliedLength}`}
            >
              <div className="source-storyboard-image">
                {scene.keyframe ? (
                  <img
                    src={resolveMediaUrl(scene.keyframe.image_url) || ""}
                    alt={`원본 영상 ${scene.keyframe.timestamp_label} 장면`}
                  />
                ) : (
                  <div className="empty-frame">키프레임 없음</div>
                )}
                <span>원본 {scene.keyframe?.timestamp_label || clock(scene.sourceSec)}</span>
              </div>
              <div className="source-storyboard-copy">
                <div className="source-storyboard-title">
                  <strong>{String(scene.index + 1).padStart(2, "0")}</strong>
                  <h4>{scene.sceneTitle}</h4>
                  <span>
                    {levelTime(scene.outputStart, appliedLength)}–{levelTime(scene.outputEnd, appliedLength)}
                  </span>
                </div>
                <div className="source-storyboard-columns">
                  <div>
                    <b>원본 분석</b>
                    <p>{scene.originalAnalysis}</p>
                  </div>
                  <div>
                    <b>새 영상 촬영안 · 참고</b>
                    <p>{scene.filmingIdea}</p>
                  </div>
                  <div>
                    <b>나레이션</b>
                    <p>{scene.narration}</p>
                  </div>
                  <div>
                    <b>화면 자막</b>
                    <p>{scene.caption}</p>
                  </div>
                </div>
                <small className="source-time-range">
                  원본 근거 구간: {clock(sourceStart)}–{clock(sourceEnd)} · 장면 설명과 나레이션은 분석한 영상에서 가져왔고, 촬영안은 참고 제안입니다.
                </small>
              </div>
            </article>
          );
        })}
      </div>
    </section>
  );
}
