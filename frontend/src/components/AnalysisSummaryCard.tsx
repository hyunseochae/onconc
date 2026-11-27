"use client";

import { useMemo, useState } from "react";
import { resolveMediaUrl } from "@/lib/api";
import type { AnalysisReport, RiskReport, VideoCandidate } from "@/types/api";
import { ScriptDownloadButton } from "@/components/ScriptDownloadButton";

interface AnalysisSummaryCardProps {
  report: AnalysisReport;
  selectedVideo: VideoCandidate | null;
  category: string;
  userTopic?: string | null;
  riskReport?: RiskReport | null;
}

type StoryboardLength = 20 | 30 | 45;
const sceneCounts: Record<StoryboardLength, number> = { 20: 4, 30: 6, 45: 8 };

function count(value?: number | null): string {
  return value == null ? "확인 불가" : new Intl.NumberFormat("ko-KR").format(value);
}

function clock(value: number): string {
  const seconds = Math.max(0, Math.floor(value));
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}

function levelTime(value: number): string { return `${Math.round(value)}초`; }

export function AnalysisSummaryCard({ report, selectedVideo, category, userTopic, riskReport }: AnalysisSummaryCardProps) {
  const [length, setLength] = useState<StoryboardLength>(30);
  const [appliedLength, setAppliedLength] = useState<StoryboardLength>(30);
  const keywordList = Array.from(new Set([...(selectedVideo?.trend_keywords || []), category, ...(userTopic ? userTopic.split(/[·,]/).map((part) => part.trim()) : [])].filter(Boolean))).slice(0, 3);
  const sourceDuration = selectedVideo?.duration_seconds || report.sections[report.sections.length - 1]?.end_sec || 0;
  const scenes = useMemo(() => {
    const n = sceneCounts[appliedLength];
    if (!report.keyframes.length && !report.sections.length) return [];
    return Array.from({ length: n }, (_, index) => {
      const outputStart = (appliedLength * index) / n;
      const outputEnd = (appliedLength * (index + 1)) / n;
      const sourceSec = n === 1 ? 0 : (sourceDuration * index) / (n - 1);
      const section = report.sections.reduce<typeof report.sections[number] | undefined>((best, candidate) => {
        const midpoint = (candidate.start_sec + candidate.end_sec) / 2;
        if (!best) return candidate;
        const bestMidpoint = (best.start_sec + best.end_sec) / 2;
        return Math.abs(midpoint - sourceSec) < Math.abs(bestMidpoint - sourceSec) ? candidate : best;
      }, undefined);
      const keyframe = report.keyframes.reduce<typeof report.keyframes[number] | undefined>((best, candidate) => {
        if (!best) return candidate;
        return Math.abs(candidate.timestamp_sec - sourceSec) < Math.abs(best.timestamp_sec - sourceSec) ? candidate : best;
      }, undefined);
      const utterance = report.transcript_segments
        .filter((segment) => segment.start_sec >= Math.max(0, sourceSec - 2) && segment.start_sec <= sourceSec + Math.max(3, appliedLength / n))
        .slice(0, 3).map((segment) => segment.text).join(" ");
      return { index, outputStart, outputEnd, sourceSec, section, keyframe, utterance };
    });
  }, [appliedLength, report.keyframes, report.sections, report.transcript_segments, sourceDuration]);

  return (
    <section className="card result-panel">
      <div className="card-title"><div><h2>2. 최종 리포트</h2><p className="muted">수치와 분석 인사이트, 원본 영상의 장면 근거를 한 화면에서 확인합니다.</p></div><span className="badge badge-neutral">원본 영상 분석</span></div>

      <dl className="final-meta"><div><dt>카테고리 · 세부 주제</dt><dd>{category}{userTopic ? ` · ${userTopic}` : ""}</dd></div><div><dt>분석 영상</dt><dd>{report.video_title}</dd></div><div><dt>크리에이터</dt><dd>{report.channel_name || "확인 불가"}</dd></div></dl>

      <div className="report-metrics"><article><span>조회수</span><strong>{count(selectedVideo?.view_count)}</strong></article><article><span>좋아요</span><strong>{count(selectedVideo?.like_count)}</strong></article><article><span>댓글</span><strong>{count(selectedVideo?.comment_count)}</strong></article><article><span>영상 길이</span><strong>{selectedVideo?.duration_seconds ? `${Math.floor(selectedVideo.duration_seconds / 60)}분 ${selectedVideo.duration_seconds % 60}초` : "확인 불가"}</strong></article></div>
      <p className="metric-source-note">수치는 추천 영상 API에서 확인된 값만 표시합니다. 제공되지 않은 수치는 추정하지 않습니다.</p>

      <div className="final-insights">
        <article className="final-insight"><span>연관 키워드</span><div className="report-keywords">{keywordList.length ? keywordList.map((word) => <b key={word}>#{word}</b>) : <em>분석 키워드 없음</em>}</div>{report.trend_relations.slice(0, 2).map((item, i) => <p key={i}>{item}</p>)}</article>
        <article className="final-insight"><span>성공 요인</span><h3>{report.hook_analysis.hook_type}</h3><p>{report.hook_analysis.summary}</p><ul>{report.success_factors.slice(0, 3).map((factor, i) => <li key={i}>{factor}</li>)}</ul></article>
        <article className="final-insight"><span>시청자 반응</span><h3>댓글·참여 신호</h3><p>{report.audience_reaction_summary || "댓글 반응 데이터 확인 불가"}</p></article>
      </div>

      <div className="storyboard-toolbar"><div><span className="report-kicker">원본 영상 분석 기반</span><h3>분량별 요약 스토리보드</h3><p>원본 장면과 대사를 근거로 구성하고, 새 영상 촬영안은 참고 아이디어로 구분해 보여줍니다.</p></div><div className="storyboard-length-control"><label htmlFor="storyboard-length">스토리보드 길이</label><select id="storyboard-length" value={length} onChange={(event) => setLength(Number(event.target.value) as StoryboardLength)}><option value={20}>20초</option><option value={30}>30초</option><option value={45}>45초</option></select><button className="btn btn-primary" type="button" onClick={() => setAppliedLength(length)}>스토리보드 다시 구성</button><ScriptDownloadButton report={report} riskReport={riskReport} selectedVideo={selectedVideo} category={category} userTopic={userTopic} lengthSec={appliedLength} sourceDuration={sourceDuration} scenes={scenes} /></div></div>
      <div className="storyboard-mode-note">{appliedLength}초 요약 · {scenes.length}개 장면 · 원본 영상 전체 길이 {sourceDuration ? clock(sourceDuration) : "확인 불가"}에서 주요 구간을 고릅니다. 각 카드에 원본 타임코드를 함께 표시합니다.</div>

      <div className="source-storyboard">{scenes.map((scene) => {
        const sourceStart = scene.sourceSec;
        const sourceEnd = Math.min(sourceDuration, sourceStart + (scene.outputEnd - scene.outputStart));
        const originalText = scene.section?.narrative_summary || "원본 장면 설명이 없습니다.";
        const filmingIdea = scene.section?.visual_notes
          ? `${scene.section.visual_notes} 구도를 참고해 핵심 대상이 한눈에 보이도록 촬영합니다.`
          : "원본 장면에서 전달하는 핵심 대상과 행동이 잘 보이도록 정면 또는 클로즈업으로 촬영합니다.";
        const narration = scene.utterance || "원본 구간의 나레이션/대사를 확인할 수 없습니다.";
        const caption = scene.utterance ? `핵심 문장 자막: ${scene.utterance.slice(0, 90)}${scene.utterance.length > 90 ? "…" : ""}` : "원본 자막 근거를 확인할 수 없습니다.";
        return <article className="source-storyboard-row" key={`scene-${scene.index}-${appliedLength}`}>
          <div className="source-storyboard-image">{scene.keyframe ? <img src={resolveMediaUrl(scene.keyframe.image_url) || ""} alt={`원본 영상 ${scene.keyframe.timestamp_label} 장면`} /> : <div className="empty-frame">키프레임 없음</div>}<span>원본 {scene.keyframe?.timestamp_label || clock(scene.sourceSec)}</span></div>
          <div className="source-storyboard-copy"><div className="source-storyboard-title"><strong>{String(scene.index + 1).padStart(2, "0")}</strong><h4>{scene.section?.section_title || "원본 구간"}</h4><span>{levelTime(scene.outputStart)}–{levelTime(scene.outputEnd)}</span></div><div className="source-storyboard-columns"><div><b>원본 분석</b><p>{originalText}</p></div><div><b>새 영상 촬영안 · 참고</b><p>{filmingIdea}</p></div><div><b>나레이션</b><p>{narration}</p></div><div><b>화면 자막</b><p>{caption}</p></div></div><small className="source-time-range">원본 근거 구간: {clock(sourceStart)}–{clock(sourceEnd)} · 장면 설명과 나레이션은 분석한 영상에서 가져왔고, 촬영안은 참고 제안입니다.</small></div>
        </article>;
      })}</div>
    </section>
  );
}
