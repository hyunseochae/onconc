"use client";

import { useState } from "react";
import { resolveMediaUrl } from "@/lib/api";
import type { AnalysisReport } from "@/types/api";

const INITIAL_KEYFRAME_PREVIEW = 24;

export function DetailedReportPanel({ report }: { report: AnalysisReport }) {
  const [showTimelineAnalysis, setShowTimelineAnalysis] = useState(false);
  const [showAllKeyframes, setShowAllKeyframes] = useState(false);
  const vlmBudget = report.vlm_calls_budget ?? Math.max(1, report.vlm_calls_used || 2);
  const hasMoreKeyframes = report.keyframes.length > INITIAL_KEYFRAME_PREVIEW;
  const visibleKeyframes = showAllKeyframes
    ? report.keyframes
    : report.keyframes.slice(0, INITIAL_KEYFRAME_PREVIEW);

  return <section className="card result-panel detail-report">
    <div className="card-title"><div><h2>1. 상세 리포트</h2><p className="muted">Analysis Agent가 원본 영상에서 확인한 자막·장면·키프레임 근거를 자세히 봅니다.</p></div><span className="badge badge-neutral">분석 원자료</span></div>

    <div className="agent-output-steps"><article><span>1</span><div><b>Analysis Agent</b><p>원본 자막·댓글·키프레임을 수집해 훅, 구간별 전개와 편집 패턴을 분석</p></div></article><article><span>2</span><div><b>Script Agent</b><p>추출된 원본 대사와 분석 장면을 바탕으로 스토리보드와 촬영 대본을 구성</p></div></article><article><span>3</span><div><b>Risk Agent</b><p>원본 영상의 위험 신호와 근거 프레임을 점검</p></div></article></div>

    <div className="detail-metadata-grid"><article><span>영상 제목</span><strong>{report.video_title}</strong></article><article><span>채널</span><strong>{report.channel_name || "확인 불가"}</strong></article><article><span>자막 출처</span><strong>{report.transcript_source === "youtube_transcript" ? "YouTube 자막" : report.transcript_source === "whisper_stt" ? "음성 인식(STT)" : "확인 불가"}</strong></article><article><span>VLM 호출</span><strong>{report.vlm_calls_used}/{vlmBudget}회</strong></article><article><span>대상 시청자</span><strong>{report.target_audience || "확인 불가"}</strong></article><article><span>톤앤매너</span><strong>{report.tone_and_manner || "확인 불가"}</strong></article></div>

    <section className="detail-block hook-detail"><div><span className="report-kicker">초반 훅 분석 · {report.hook_analysis.duration_sec}초</span><h3>{report.hook_analysis.hook_type}</h3><p>{report.hook_analysis.summary}</p></div><div className="detail-bullets"><div><b>시각 요소</b>{report.hook_analysis.visual_elements.length ? <ul>{report.hook_analysis.visual_elements.map((item, i) => <li key={i}>{item}</li>)}</ul> : <p>확인 정보 없음</p>}</div><div><b>시청 유지 장치</b>{report.hook_analysis.retention_drivers.length ? <ul>{report.hook_analysis.retention_drivers.map((item, i) => <li key={i}>{item}</li>)}</ul> : <p>확인 정보 없음</p>}</div></div></section>

    <section className="detail-block">
      <div
        className="detail-block-heading"
        style={{ marginBottom: showTimelineAnalysis ? 14 : 0 }}
      >
        <div>
          <span className="report-kicker">구간별 장면 근거 · {report.sections.length}개 구간</span>
          <h3>원본 영상 전개 분석</h3>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="badge badge-neutral">키프레임 {report.keyframes.length}장</span>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            aria-expanded={showTimelineAnalysis}
            onClick={() => setShowTimelineAnalysis((prev) => !prev)}
          >
            {showTimelineAnalysis ? "접기 ▴" : "펼쳐보기 ▾"}
          </button>
        </div>
      </div>
      {showTimelineAnalysis && (
        <div className="detail-scenes">{report.sections.map((section, index) => {
          const frame = report.keyframes.find((item) => section.keyframe_urls.includes(item.image_url));
          const isVertical =
            frame?.width && frame?.height
              ? frame.height > frame.width
              : report.keyframes.some((k) => Boolean(k.width && k.height && k.height > k.width));
          return <article className={`detail-scene ${isVertical ? "is-shorts" : "is-longform"}`} key={`${section.timecode}-${index}`}><div className="detail-scene-frame">{frame ? <img src={resolveMediaUrl(frame.image_url) || ""} alt={`${frame.timestamp_label} 키프레임`} loading="lazy" /> : <div className="empty-frame">연결된 프레임 없음</div>}<span>{frame?.timestamp_label || section.timecode}</span></div><div className="detail-scene-content"><div className="source-storyboard-title"><span>{section.timecode}</span><h4>{section.section_title}</h4></div><p><b>구간 요약</b>{section.narrative_summary}</p><p><b>화면 관찰</b>{section.visual_notes || "화면 분석 정보 없음"}</p><p><b>편집 패턴</b>{section.editing_style || "편집 분석 정보 없음"}</p></div></article>;
        })}</div>
      )}
    </section>

    <div className="detail-insight-grid"><article className="detail-block"><span className="report-kicker">반복 편집 패턴</span><ul>{report.editing_patterns.map((item, i) => <li key={i}>{item}</li>)}</ul></article><article className="detail-block"><span className="report-kicker">연관 트렌드 해석</span><ul>{report.trend_relations.map((item, i) => <li key={i}>{item}</li>)}</ul></article><article className="detail-block"><span className="report-kicker">성공 요인</span><ul>{report.success_factors.map((item, i) => <li key={i}>{item}</li>)}</ul></article><article className="detail-block"><span className="report-kicker">시청자 반응</span><p>{report.audience_reaction_summary || "댓글 근거 확인 불가"}</p></article></div>

    <section className="detail-block keyframe-evidence"><div className="detail-block-heading"><div><span className="report-kicker">영상 전체 근거 · 총 {report.keyframes.length}장</span><h3>추출 키프레임</h3></div><div style={{ display: "flex", alignItems: "center", gap: 10 }}><span className="muted">약 5초당 1장 기준 전 구간 추출 · VLM 전량 분석</span>{hasMoreKeyframes && <button type="button" className="btn btn-secondary" onClick={() => setShowAllKeyframes((prev) => !prev)}>{showAllKeyframes ? `${INITIAL_KEYFRAME_PREVIEW}장만 간단히 보기` : `전체 ${report.keyframes.length}장 모두 보기`}</button>}</div></div><div className="keyframe-strip">{visibleKeyframes.map((frame) => <figure className="keyframe-item" key={frame.frame_id}><img src={resolveMediaUrl(frame.image_url) || ""} alt={`${frame.frame_id} ${frame.timestamp_label}`} loading="lazy" /><figcaption className="keyframe-caption">{frame.frame_id} · {frame.timestamp_label}</figcaption></figure>)}</div></section>
  </section>;
}
