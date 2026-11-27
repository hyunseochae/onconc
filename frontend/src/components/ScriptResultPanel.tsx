"use client";

import { useMemo, useState } from "react";
import { fetchTitleIdeas } from "@/lib/api";
import type { AnalysisReport } from "@/types/api";

interface ScriptResultPanelProps {
  report: AnalysisReport;
  category: string;
  userTopic?: string | null;
  trendKeywords?: string[];
}

type Panel = "scenes" | "transcript" | "titles";

export function ScriptResultPanel({ report, category, userTopic, trendKeywords = [] }: ScriptResultPanelProps) {
  const [panel, setPanel] = useState<Panel>("scenes");
  const [generatedTitles, setGeneratedTitles] = useState<string[]>([]);
  const [generatingTitles, setGeneratingTitles] = useState(false);
  const [titleError, setTitleError] = useState("");
  const [titlesAreMock, setTitlesAreMock] = useState(false);
  const [selectedTitle, setSelectedTitle] = useState("");
  const [copied, setCopied] = useState(false);

  const transcript = report.transcript_text?.trim() || "";
  const topic = (userTopic || report.video_title || category).split("·").map((word) => word.trim()).filter(Boolean)[0] || category;
  const fullTranscript = useMemo(() => transcript, [transcript]);
  const transcriptLines = useMemo(() => {
    if (report.transcript_segments.length) return report.transcript_segments.map((segment) => segment.text.trim()).filter(Boolean);
    return transcript.split(/(?<=[.!?。！？])\s+|\n+/).map((line) => line.trim()).filter(Boolean);
  }, [report.transcript_segments, transcript]);

  const createTitleSuggestions = async () => {
    setGeneratingTitles(true);
    setTitleError("");
    try {
      const result = await fetchTitleIdeas({
        category,
        user_topic: userTopic || topic,
        trend_keywords: trendKeywords,
        hook_type: report.hook_analysis.hook_type,
        hook_summary: report.hook_analysis.summary,
        success_factors: report.success_factors,
        trend_relations: report.trend_relations,
      });
      setGeneratedTitles(result.title_ideas);
      setTitlesAreMock(result.is_mock);
      setSelectedTitle(result.title_ideas[0] || "");
    } catch (error) {
      setTitleError(error instanceof Error ? error.message : "제목 후보를 만들지 못했습니다.");
    } finally {
      setGeneratingTitles(false);
    }
  };

  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="card result-panel">
      <div className="card-title">
        <div>
          <h2>1. 대본 초안</h2>
          <p className="muted">새 대본을 생성하지 않고, 선택한 원본 영상의 장면 구성과 추출된 대사를 보여줍니다.</p>
        </div>
        <span className="badge badge-neutral">원본 분석 기준</span>
      </div>

      <div className="result-subtabs" role="tablist" aria-label="원본 영상 분석 결과">
        <button type="button" className={panel === "titles" ? "active" : ""} onClick={() => setPanel("titles")}>추천 제목</button>
        <button type="button" className={panel === "scenes" ? "active" : ""} onClick={() => setPanel("scenes")}>장면 구성요소</button>
        <button type="button" className={panel === "transcript" ? "active" : ""} onClick={() => setPanel("transcript")}>대본 전문</button>
      </div>

      {panel === "scenes" && <div className="original-scenes">
        <div className="result-subheading"><div><h3>장면 구성요소</h3><p>초 단위 타임라인과 원본 영상의 장면 구성을 빠르게 확인할 수 있어요.</p></div><button type="button" className="btn btn-secondary" onClick={() => copy(report.sections.map((section) => `${section.timecode} : ${section.visual_notes || section.narrative_summary}`).join("\n\n"))}>{copied ? "복사 완료" : "구성 복사"}</button></div>
        {report.sections.map((section, index) => <article className="script-scene-line" key={`${section.timecode}-${index}`}>
          <span className="script-scene-index">{String(index + 1).padStart(2, "0")}</span>
          <div className="script-scene-meta"><strong>{section.timecode}</strong><small>{section.section_title}</small></div>
          <p>{section.visual_notes || section.narrative_summary || "화면 구성 정보가 없습니다."}</p>
        </article>)}
        {!report.sections.length && <p className="report-empty">분석된 장면 구간이 없습니다.</p>}
      </div>}

      {panel === "transcript" && <div className="source-transcript-panel">
        <div className="result-subheading"><div><h3>촬영할 때 읽을 대본 전문</h3><p>촬영 지시와 자막은 제외하고, 입으로 읽을 원본 문장만 순서대로 모았습니다. · {report.transcript_source === "unavailable" ? "자막 출처 확인 불가" : report.transcript_source === "youtube_transcript" ? "YouTube 자막" : "음성 인식(STT)"}</p></div>{transcript && <button type="button" className="btn btn-secondary" onClick={() => copy(fullTranscript)}>{copied ? "복사 완료" : "대본 복사"}</button>}</div>
        {transcriptLines.length ? <div className="transcript-lines"><div className="transcript-lines-heading">원본 나레이션 · 대사</div>{transcriptLines.map((line, index) => <div className="transcript-line" key={`${index}-${line}`}><span>{String(index + 1).padStart(2, "0")}</span><p>{line}</p></div>)}</div> : <div className="transcript-unavailable"><strong>대본 원문을 가져오지 못했습니다.</strong><p>자막이 없거나 음성 인식에 실패한 경우 원문은 비워두고, 화면 분석 결과만 제공합니다.</p></div>}
      </div>}

      {panel === "titles" && <div className="title-suggestions-panel">
        <div className="result-subheading"><div><h3>분석 키워드 기반 추천 제목</h3><p>새 대본은 생성하지 않습니다. 카테고리·주제·훅·성공 요인을 바탕으로 제목 후보만 제안합니다.</p></div><button type="button" className="btn btn-primary" disabled={generatingTitles} onClick={createTitleSuggestions}>{generatingTitles ? "제목 분석 중..." : "✦ 분석 기반 제목 생성"}</button></div>
        <div className="analysis-keywords">{Array.from(new Set([category, ...trendKeywords, ...((userTopic || "").split(/[·,]/).map((value) => value.trim()).filter(Boolean))])).slice(0, 5).map((word) => <span key={word}>#{word}</span>)}</div>
        {titleError && <p className="title-error" role="alert">{titleError}</p>}
        {generatedTitles.length > 0 ? <div className="title-candidate-list">{generatedTitles.map((title, index) => <button type="button" className={`title-candidate ${selectedTitle === title ? "chosen" : ""}`} key={`${title}-${index}`} onClick={() => setSelectedTitle(title)}><span className="title-number">{selectedTitle === title ? "✓" : index + 1}</span><span>{title}</span><small>{selectedTitle === title ? "선택됨" : "선택"}</small></button>)}</div> : <div className="title-empty">버튼을 누르면 분석 내용에 맞춘 제목 후보 3개가 나옵니다.</div>}
        {generatedTitles.length > 0 && <p className="muted title-disclaimer">{titlesAreMock ? "API 키가 없어 기본 조합 방식으로 생성한 예시 후보입니다." : "영상 분석 결과를 바탕으로 생성한 후보입니다."} 조회수나 성과를 보장하지 않습니다.</p>}
        {selectedTitle && <div className="selected-title"><span>선택한 제목</span><strong>{selectedTitle}</strong><button type="button" className="btn btn-secondary" onClick={() => copy(selectedTitle)}>{copied ? "복사 완료" : "제목 복사"}</button></div>}
      </div>}
    </section>
  );
}
