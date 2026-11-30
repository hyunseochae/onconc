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

function splitKoreanSentencesFallback(text: string): string[] {
  const cleaned = text.replace(/\s+/g, " ").trim();
  if (!cleaned) return [];
  const punctuationSplit = cleaned
    .split(/(?<=[.!?。！？])\s+|\n+/)
    .map((line) => line.trim())
    .filter(Boolean);
  const clauseRe =
    /(?<=(?:입니다|합니다|됩니다|있어요|없어요|거예요|예요|에요|해요|돼요|봐요|줘요|세요|군요|네요|거든요|잖아요|보이고|있고|되고|는데|는데요|니다|어요|아요|죠|까))\s+/;
  const result: string[] = [];
  for (const part of punctuationSplit) {
    if (part.length <= 48) {
      result.push(part);
      continue;
    }
    const sub = part.split(clauseRe).map((s) => s.trim()).filter(Boolean);
    let buf = "";
    for (const chunk of sub) {
      if (!buf) {
        buf = chunk;
      } else if (buf.length < 14 && buf.length + 1 + chunk.length <= 58) {
        buf = `${buf} ${chunk}`;
      } else {
        result.push(buf);
        buf = chunk;
      }
    }
    if (buf) result.push(buf);
  }
  return result;
}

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
  const transcriptLines = useMemo(() => {
    if (report.clean_script_lines && report.clean_script_lines.length > 0) {
      return report.clean_script_lines.map((line) => line.trim()).filter(Boolean);
    }
    if (transcript) {
      return splitKoreanSentencesFallback(transcript);
    }
    const joinedSegments = report.transcript_segments.map((segment) => segment.text.trim()).filter(Boolean).join(" ");
    return splitKoreanSentencesFallback(joinedSegments);
  }, [report.clean_script_lines, report.transcript_segments, transcript]);
  const fullTranscript = useMemo(() => transcriptLines.join("\n"), [transcriptLines]);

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
          <h2>3. 대본 초안</h2>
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
        <div className="result-subheading">
          <div>
            <h3>장면 구성요소</h3>
            <p>영상 전체 타임라인에 따라 각 구간의 전개 내용·화면 구도·편집 스타일을 단계별로 풀어서 정리했습니다.</p>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() =>
              copy(
                report.sections
                  .map(
                    (section, idx) =>
                      `${String(idx + 1).padStart(2, "0")}. [${section.timecode}] ${section.section_title}\n- 전개: ${section.narrative_summary || "-"}\n- 화면·연출: ${section.visual_notes || "-"}${section.editing_style ? `\n- 편집: ${section.editing_style}` : ""}`,
                  )
                  .join("\n\n"),
              )
            }
          >
            {copied ? "복사 완료" : "구성 복사"}
          </button>
        </div>
        {report.sections.map((section, index) => (
          <article className="script-scene-line" key={`${section.timecode}-${index}`}>
            <span className="script-scene-index">{String(index + 1).padStart(2, "0")}</span>
            <div className="script-scene-meta">
              <strong>{section.timecode}</strong>
              <small>{section.section_title}</small>
            </div>
            <div className="script-scene-details">
              <p className="script-scene-narrative">
                {section.narrative_summary || section.visual_notes || "구간 설명 정보가 없습니다."}
              </p>
              {(section.visual_notes || section.editing_style) && (
                <div className="script-scene-subnotes">
                  {section.visual_notes && section.visual_notes !== section.narrative_summary && (
                    <div>
                      <b>화면 · 연출</b>
                      <span>{section.visual_notes}</span>
                    </div>
                  )}
                  {section.editing_style && (
                    <div>
                      <b>편집 · 자막</b>
                      <span>{section.editing_style}</span>
                    </div>
                  )}
                </div>
              )}
            </div>
          </article>
        ))}
        {!report.sections.length && <p className="report-empty">분석된 장면 구간이 없습니다.</p>}
      </div>}

      {panel === "transcript" && <div className="source-transcript-panel">
        <div className="result-subheading"><div><h3>촬영할 때 읽을 대본 전문</h3><p>화자가 실제로 말한 원본 대사를 한 문장씩 읽기 쉽게 정리했습니다. · {report.transcript_source === "unavailable" ? "자막 출처 확인 불가" : report.transcript_source === "youtube_transcript" ? "YouTube 자막" : "음성 인식(STT)"}</p></div>{transcriptLines.length > 0 && <button type="button" className="btn btn-secondary" onClick={() => copy(fullTranscript)}>{copied ? "복사 완료" : "대본 복사"}</button>}</div>
        {transcriptLines.length ? <div className="transcript-lines"><div className="transcript-lines-heading">원본 나레이션 · 대사 (한 문장씩 정리 · 총 {transcriptLines.length}문장)</div>{transcriptLines.map((line, index) => <div className="transcript-line" key={`${index}-${line}`}><span>{String(index + 1).padStart(2, "0")}</span><p>{line}</p></div>)}</div> : <div className="transcript-unavailable"><strong>대본 원문을 가져오지 못했습니다.</strong><p>자막이 없거나 음성 인식에 실패한 경우 원문은 비워두고, 화면 분석 결과만 제공합니다.</p></div>}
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
