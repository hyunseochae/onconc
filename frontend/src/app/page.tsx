"use client";

import { useRef, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { AnalysisSummaryCard } from "@/components/AnalysisSummaryCard";
import { DetailedReportPanel } from "@/components/DetailedReportPanel";
import { InputForm } from "@/components/InputForm";
import { RiskReportPanel } from "@/components/RiskReportPanel";
import { ScriptResultPanel } from "@/components/ScriptResultPanel";
import { TotalTrendPanel } from "@/components/TotalTrendPanel";
import { VideoRecommendList } from "@/components/VideoRecommendList";
import { fetchRecommendations, fetchTotalTrends, streamAnalysis } from "@/lib/api";
import type {
  AnalysisReport,
  AnalysisStatusEvent,
  RecommendRequest,
  RecommendResponse,
  RiskReport,
  TotalTrendRequest,
  TotalTrendResponse,
  TrendTopicItem,
  VideoCandidate,
  VideoFormat,
} from "@/types/api";

type ResultTab = "script" | "final" | "risk" | "detail";

export default function HomePage() {
  const [videoFormat, setVideoFormat] = useState<VideoFormat>("shorts");
  const [lastTrendRequest, setLastTrendRequest] = useState<TotalTrendRequest | null>(null);
  const [loadingTrends, setLoadingTrends] = useState(false);
  const [totalTrends, setTotalTrends] = useState<TotalTrendResponse | null>(null);
  const [selectedTrend, setSelectedTrend] = useState<string | null>(null);
  const [selectedSearchQuery, setSelectedSearchQuery] = useState<string | null>(null);
  const [appliedTopic, setAppliedTopic] = useState<string | null>(null);
  const [lastRequest, setLastRequest] = useState<RecommendRequest | null>(null);
  const [recommending, setRecommending] = useState(false);
  const [recommendation, setRecommendation] = useState<RecommendResponse | null>(null);
  const [selectedVideo, setSelectedVideo] = useState<VideoCandidate | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [status, setStatus] = useState<AnalysisStatusEvent | null>(null);
  const [analysisReport, setAnalysisReport] = useState<AnalysisReport | null>(null);
  const [riskReport, setRiskReport] = useState<RiskReport | null>(null);
  const [activeTab, setActiveTab] = useState<ResultTab>("script");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const handleDiscoverTrends = async (request: TotalTrendRequest) => {
    setErrorMessage(null);
    setLoadingTrends(true);
    setLastTrendRequest(request);
    setSelectedTrend(null);
    try { setTotalTrends(await fetchTotalTrends(request)); }
    catch (err) { setErrorMessage(err instanceof Error ? err.message : "트렌드 탐색 중 오류가 발생했습니다."); }
    finally { setLoadingTrends(false); }
  };

  const handleRecommend = async (request: RecommendRequest) => {
    setErrorMessage(null);
    setRecommending(true);
    setLastRequest(request);
    setSelectedVideo(null);
    setStatus(null);
    setAnalysisReport(null);
    setRiskReport(null);
    setActiveTab("script");
    try { setRecommendation(await fetchRecommendations(request)); }
    catch (err) { setErrorMessage(err instanceof Error ? err.message : "YouTube 영상 추천 요청 중 오류가 발생했습니다."); }
    finally { setRecommending(false); }
  };

  const handleApplyTrend = (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setSelectedSearchQuery(item.search_query || null);
    setAppliedTopic(item.keyword);
  };

  const handleSearchYoutubeWithTrend = async (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setSelectedSearchQuery(item.search_query || null);
    setAppliedTopic(item.keyword);
    const category = totalTrends?.category || lastTrendRequest?.category || "IT 리뷰";
    await handleRecommend({
      category,
      video_format: videoFormat,
      benchmark_creator: lastTrendRequest?.benchmark_creator || null,
      user_topic: item.keyword,
      selected_trend: item.keyword,
      search_query: item.search_query || null,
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
    setRiskReport(null);
    setActiveTab("script");
    setStatus({ job_id: "", step: "queued", progress: 5, message: "분석 서버에 연결하는 중입니다..." });
    try {
      await streamAnalysis(
        {
          selected_video: video,
          category: lastRequest.category,
          benchmark_creator: lastRequest.benchmark_creator,
          user_topic: lastRequest.user_topic || selectedTrend,
        },
        {
          onStatus: setStatus,
          onAnalysis: (report) => { setAnalysisReport(report); setActiveTab("script"); },
          onRisk: setRiskReport,
          onComplete: () => setAnalyzing(false),
          onError: (message) => { setErrorMessage(message); setAnalyzing(false); },
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") setErrorMessage(err instanceof Error ? err.message : "분석 중 오류가 발생했습니다.");
    } finally { setAnalyzing(false); }
  };

  const hasDeliverable = Boolean(analysisReport || riskReport);
  const category = lastRequest?.category || "미지정";
  const userTopic = lastRequest?.user_topic || selectedTrend;

  return <main className="container">
    <header className="header">
      <span className="header-badge">ONCONC · Multi-Agent Creator Studio</span>
      <h1>떡상각</h1>
      <p><strong>Total Trend Agent</strong>로 주제를 찾고, <strong>YouTube Trend Agent</strong>로 레퍼런스를 골라 <strong>원본 영상의 장면 구성·대사·분석·리스크</strong>를 확인합니다.</p>
    </header>

    {errorMessage && <div className="error-banner" role="alert">{errorMessage}</div>}
    <InputForm loadingTrends={loadingTrends} loadingRecommend={recommending} videoFormat={videoFormat} onFormatChange={setVideoFormat} externalTopic={appliedTopic} selectedTrend={selectedTrend} selectedSearchQuery={selectedSearchQuery} onDiscoverTrends={handleDiscoverTrends} onSubmit={handleRecommend} />
    {totalTrends && <TotalTrendPanel data={totalTrends} selectedTrendKeyword={selectedTrend} recommending={recommending} onApplyTrend={handleApplyTrend} onSearchYoutubeWithTrend={handleSearchYoutubeWithTrend} />}
    {recommendation && <VideoRecommendList recommendation={recommendation} selectedVideoId={selectedVideo?.video_id ?? null} analyzing={analyzing} onSelectVideo={handleSelectVideo} />}

    {status && <AnalysisProgress status={status} hasAnalysis={Boolean(analysisReport)} hasOriginalTranscript={Boolean(analysisReport)} hasRisk={Boolean(riskReport)} />}

    {hasDeliverable && <>
      <nav className="result-tabs result-tabs-four" aria-label="분석 결과 화면 선택">
        {([["script", "1. 대본 초안"], ["final", "2. 최종 리포트"], ["risk", "3. 나락감지"], ["detail", "4. 상세 리포트"]] as [ResultTab, string][]).map(([id, label]) => <button key={id} type="button" className={`tab-btn ${activeTab === id ? "active" : ""}`} onClick={() => setActiveTab(id)}>{label}</button>)}
      </nav>
      {analysisReport && activeTab === "script" && <ScriptResultPanel report={analysisReport} category={category} userTopic={userTopic} trendKeywords={selectedVideo?.trend_keywords} />}
      {analysisReport && activeTab === "final" && <AnalysisSummaryCard report={analysisReport} selectedVideo={selectedVideo} category={category} userTopic={userTopic} videoFormat={lastRequest?.video_format || videoFormat} riskReport={riskReport} />}
      {activeTab === "risk" && (riskReport ? <RiskReportPanel report={riskReport} /> : <section className="card"><h2>3. 나락감지</h2><p className="muted">원본 영상 위험 요소를 점검 중입니다. 분석이 끝나면 근거와 수정 권고를 보여드려요.</p></section>)}
      {analysisReport && activeTab === "detail" && <DetailedReportPanel report={analysisReport} />}
    </>}
  </main>;
}
