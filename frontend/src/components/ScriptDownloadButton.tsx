"use client";

import { useRef, useState } from "react";
import { downloadShootingScriptPdf } from "@/lib/shootingScriptApi";
import type { AnalysisReport, KeyframeMeta, RiskReport, SectionBreakdown, VideoCandidate } from "@/types/api";
import type { StoryboardSceneInput } from "@/types/shootingScript";

/** AnalysisSummaryCard가 계산한 스토리보드 장면 (구조적 타입으로 받아 기존 컴포넌트 변경 최소화) */
export interface StoryboardSceneLike {
  index: number;
  outputStart: number;
  outputEnd: number;
  sourceSec: number;
  sourceEndSec?: number;
  sceneTitle?: string;
  originalAnalysis?: string;
  filmingIdea?: string;
  narration?: string;
  caption?: string;
  section?: SectionBreakdown;
  keyframe?: KeyframeMeta;
  utterance: string;
}

interface ScriptDownloadButtonProps {
  report: AnalysisReport;
  riskReport?: RiskReport | null;
  selectedVideo: VideoCandidate | null;
  category: string;
  userTopic?: string | null;
  lengthSec: number;
  sourceDuration: number;
  scenes: StoryboardSceneLike[];
}

function clock(value: number): string {
  const s = Math.max(0, Math.floor(value));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
}

export function ScriptDownloadButton({ report, riskReport, selectedVideo, category, userTopic, lengthSec, sourceDuration, scenes }: ScriptDownloadButtonProps) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const handleClick = async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setError("");

    const sceneInputs: StoryboardSceneInput[] = scenes.map((scene) => {
      const sourceEnd =
        scene.sourceEndSec ?? Math.min(sourceDuration || Infinity, scene.sourceSec + (scene.outputEnd - scene.outputStart));
      return {
        scene_no: scene.index + 1,
        time_range:
          lengthSec >= 60
            ? `${clock(scene.outputStart)}–${clock(scene.outputEnd)}`
            : `${Math.round(scene.outputStart)}초–${Math.round(scene.outputEnd)}초`,
        source_timecode: `${clock(scene.sourceSec)}–${clock(sourceEnd)}`,
        section_title: scene.sceneTitle || scene.section?.section_title || "",
        original_analysis: scene.originalAnalysis || scene.section?.narrative_summary || "",
        filming_reference: scene.filmingIdea || scene.section?.visual_notes || "",
        original_utterance: scene.utterance || scene.narration || "",
        keyframe_url: scene.keyframe?.image_url || null,
        keyframe_label: scene.keyframe?.timestamp_label || null,
      };
    });

    try {
      await downloadShootingScriptPdf(
        {
          category,
          user_topic: userTopic || null,
          video_title: report.video_title,
          channel_name: report.channel_name || null,
          video_url: selectedVideo?.url || null,
          target_length_sec: lengthSec,
          hook_type: report.hook_analysis.hook_type,
          hook_summary: report.hook_analysis.summary,
          success_factors: report.success_factors,
          tone_and_manner: report.tone_and_manner || null,
          target_audience: report.target_audience || null,
          scenes: sceneInputs,
          risk_report: riskReport || null,
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") setError(err instanceof Error ? err.message : "대본 PDF를 만들지 못했습니다.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="script-download" style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 4, flexBasis: "100%" }}>
      <button type="button" className="btn btn-primary" disabled={loading || !scenes.length} onClick={handleClick} style={{ background: "#111827" }}>
        {loading ? "대본 생성 중..." : "대본 다운로드"}
      </button>
      <small style={{ color: "var(--text-muted)", fontSize: 12 }}>{loading ? "AI가 장면별 행동강령·멘트·자막을 쓰고 있어요 (최대 1분)" : riskReport ? `${lengthSec >= 60 ? `${Math.round(lengthSec / 60)}분` : `${lengthSec}초`} · 리스크 진단 결과 반영` : `${lengthSec >= 60 ? `${Math.round(lengthSec / 60)}분` : `${lengthSec}초`} · 리스크 진단 완료 전`}</small>
      {error && <p className="title-error" role="alert">{error}</p>}
    </div>
  );
}
