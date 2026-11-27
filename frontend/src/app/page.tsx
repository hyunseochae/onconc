"use client";

import { useRef, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { AnalysisSummaryCard } from "@/components/AnalysisSummaryCard";
import { InputForm } from "@/components/InputForm";
import { RiskReportPanel } from "@/components/RiskReportPanel";
import { ScriptResultPanel } from "@/components/ScriptResultPanel";
import { VideoRecommendList } from "@/components/VideoRecommendList";
import { VisualStoryboardPanel } from "@/components/VisualStoryboardPanel";
import { fetchRecommendations, streamAnalysis } from "@/lib/api";
import type {
  AnalysisReport,
  AnalysisStatusEvent,
  GeneratedScript,
  RecommendRequest,
  RecommendResponse,
  RiskReport,
  VideoCandidate,
} from "@/types/api";

type DeliverableTab = "all" | "script" | "storyboard" | "report";

export default function HomePage() {
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(null);
  const [recommending, setRecommending] = useState(false);
  const [recommendation, setRecommendation] = useState<RecommendResponse | null>(null);

  const [selectedVideo, setSelectedVideo] = useState<VideoCandidate | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [status, setStatus] = useState<AnalysisStatusEvent | null>(null);
  const [analysisReport, setAnalysisReport] = useState<AnalysisReport | null>(null);
  const [generatedScript, setGeneratedScript] = useState<GeneratedScript | null>(null);
  const [riskReport, setRiskReport] = useState<RiskReport | null>(null);
  const [activeTab, setActiveTab] = useState<DeliverableTab>("all");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const handleRecommend = async (request: RecommendRequest) => {
    setErrorMessage(null);
    setRecommending(true);
    setLastRequest(request);
    setSelectedVideo(null);
    setStatus(null);
    setAnalysisReport(null);
    setGeneratedScript(null);
    setRiskReport(null);
    setActiveTab("all");

    try {
      const data = await fetchRecommendations(request);
      setRecommendation(data);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "영상 추천 요청 중 오류가 발생했습니다.");
    } finally {
      setRecommending(false);
    }
  };

  const handleSelectVideo = async (video: VideoCandidate) => {
    if (!lastRequest) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setErrorMessage(null);
    setSelectedVideo(video);
    setAnalyzing(true);
    setAnalysisReport(null);
    setGeneratedScript(null);
    setRiskReport(null);
    setActiveTab("all");
    setStatus({
      job_id: "",
      step: "queued",
      progress: 5,
      message: "분석 서버에 연결하는 중입니다...",
    });

    try {
      await streamAnalysis(
        {
          selected_video: video,
          category: lastRequest.category,
          benchmark_creator: lastRequest.benchmark_creator,
          user_topic: lastRequest.user_topic,
        },
        {
          onStatus: (ev) => setStatus(ev),
          onAnalysis: (report) => setAnalysisReport(report),
          onScript: (script) => setGeneratedScript(script),
          onRisk: (risk) => setRiskReport(risk),
          onComplete: () => setAnalyzing(false),
          onError: (msg) => {
            setErrorMessage(msg);
            setAnalyzing(false);
          },
        },
        controller.signal
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        setErrorMessage(err instanceof Error ? err.message : "분석 스트리밍 중 오류가 발생했습니다.");
      }
    } finally {
      setAnalyzing(false);
    }
  };

  const hasAnyDeliverable = Boolean(analysisReport || generatedScript || riskReport);

  return (
    <main className="container">
      <header className="header">
        <span className="header-badge">ONCONC · Multi-Agent Creator Studio</span>
        <h1>크리에이터 벤치마킹 &amp; 리스크 사전 감지</h1>
        <p>
          레퍼런스 영상을 분석해 <strong>대본 초안(.txt)</strong> · <strong>비쥬얼 스토리보드</strong> ·{" "}
          <strong>분석 리포트(트렌드·성공요인·나락 사전 감지)</strong>를 한 번에 생성합니다.
        </p>
      </header>

      {errorMessage && <div className="error-banner">{errorMessage}</div>}

      <InputForm loading={recommending} onSubmit={handleRecommend} />

      {recommendation && (
        <VideoRecommendList
          recommendation={recommendation}
          selectedVideoId={selectedVideo?.video_id ?? null}
          analyzing={analyzing}
          onSelectVideo={handleSelectVideo}
        />
      )}

      {status && (
        <AnalysisProgress
          status={status}
          hasAnalysis={Boolean(analysisReport)}
          hasScript={Boolean(generatedScript)}
          hasRisk={Boolean(riskReport)}
        />
      )}

      {hasAnyDeliverable && (
        <nav className="result-tabs" aria-label="결과물 보기 전환">
          <button
            type="button"
            className={`tab-btn ${activeTab === "all" ? "active" : ""}`}
            onClick={() => setActiveTab("all")}
          >
            전체 결과물 보기
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === "script" ? "active" : ""}`}
            onClick={() => setActiveTab("script")}
          >
            1. 대본 초안 (.txt)
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === "storyboard" ? "active" : ""}`}
            onClick={() => setActiveTab("storyboard")}
          >
            2. 비쥬얼 스토리보드
          </button>
          <button
            type="button"
            className={`tab-btn ${activeTab === "report" ? "active" : ""}`}
            onClick={() => setActiveTab("report")}
          >
            3. 분석 리포트 (트렌드 · 성공요인 · 리스크)
          </button>
        </nav>
      )}

      {(activeTab === "all" || activeTab === "script") && generatedScript && (
        <ScriptResultPanel script={generatedScript} />
      )}

      {(activeTab === "all" || activeTab === "storyboard") && generatedScript && (
        <VisualStoryboardPanel
          script={generatedScript}
          analysis={analysisReport}
          fallbackThumbnailUrl={selectedVideo?.thumbnail_url}
        />
      )}

      {(activeTab === "all" || activeTab === "report") && analysisReport && (
        <AnalysisSummaryCard
          report={analysisReport}
          trendKeywords={selectedVideo?.trend_keywords}
        />
      )}

      {(activeTab === "all" || activeTab === "report") && riskReport && (
        <RiskReportPanel report={riskReport} />
      )}
    </main>
  );
}
