"use client";

import { useRef, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { AnalysisSummaryCard } from "@/components/AnalysisSummaryCard";
import { InputForm } from "@/components/InputForm";
import { RiskReportPanel } from "@/components/RiskReportPanel";
import { ScriptResultPanel } from "@/components/ScriptResultPanel";
import { TotalTrendPanel } from "@/components/TotalTrendPanel";
import { VideoRecommendList } from "@/components/VideoRecommendList";
import { VisualStoryboardPanel } from "@/components/VisualStoryboardPanel";
import { fetchRecommendations, fetchTotalTrends, streamAnalysis } from "@/lib/api";
import type {
  AnalysisReport,
  AnalysisStatusEvent,
  GeneratedScript,
  RecommendRequest,
  RecommendResponse,
  RiskReport,
  TotalTrendRequest,
  TotalTrendResponse,
  TrendTopicItem,
  VideoCandidate,
} from "@/types/api";

type DeliverableTab = "all" | "script" | "storyboard" | "report";

export default function HomePage() {
  const [lastTrendRequest, setLastTrendRequest] = useState<TotalTrendRequest | null>(null);
  const [loadingTrends, setLoadingTrends] = useState(false);
  const [totalTrends, setTotalTrends] = useState<TotalTrendResponse | null>(null);
  const [selectedTrend, setSelectedTrend] = useState<string | null>(null);
  const [appliedTopic, setAppliedTopic] = useState<string | null>(null);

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

  const handleDiscoverTrends = async (request: TotalTrendRequest) => {
    setErrorMessage(null);
    setLoadingTrends(true);
    setLastTrendRequest(request);
    setSelectedTrend(null);

    try {
      const data = await fetchTotalTrends(request);
      setTotalTrends(data);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Total Trend 탐색 중 오류가 발생했습니다."
      );
    } finally {
      setLoadingTrends(false);
    }
  };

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
      setErrorMessage(
        err instanceof Error ? err.message : "YouTube 영상 추천 요청 중 오류가 발생했습니다."
      );
    } finally {
      setRecommending(false);
    }
  };

  const handleApplyTrend = (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setAppliedTopic(item.keyword);
  };

  const handleSearchYoutubeWithTrend = async (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setAppliedTopic(item.keyword);
    const category = totalTrends?.category || lastTrendRequest?.category || "IT 리뷰";
    await handleRecommend({
      category,
      benchmark_creator: lastTrendRequest?.benchmark_creator || null,
      user_topic: item.keyword,
      selected_trend: item.keyword,
      max_results: 4,
    });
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
          user_topic: lastRequest.user_topic || selectedTrend,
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
        <h1>떡상각</h1>
        <p>
          <strong>Total Trend Agent</strong>로 주제를 발굴하고,{" "}
          <strong>YouTube Trend Agent</strong>로 레퍼런스 영상을 선정해{" "}
          <strong>대본 초안(.txt) · 비쥬얼 스토리보드 · 분석 리포트</strong>를 생성합니다.
        </p>
      </header>

      {errorMessage && <div className="error-banner">{errorMessage}</div>}

      <InputForm
        loadingTrends={loadingTrends}
        loadingRecommend={recommending}
        externalTopic={appliedTopic}
        selectedTrend={selectedTrend}
        onDiscoverTrends={handleDiscoverTrends}
        onSubmit={handleRecommend}
      />

      {totalTrends && (
        <TotalTrendPanel
          data={totalTrends}
          selectedTrendKeyword={selectedTrend}
          recommending={recommending}
          onApplyTrend={handleApplyTrend}
          onSearchYoutubeWithTrend={handleSearchYoutubeWithTrend}
        />
      )}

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
