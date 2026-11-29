"use client";

import { useRef, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { AnalysisSummaryCard } from "@/components/AnalysisSummaryCard";
import { DetailedReportPanel } from "@/components/DetailedReportPanel";
import { InputForm, type TargetGender } from "@/components/InputForm";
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

type WizardStep = "input" | "trends" | "videos" | "analysis";
type ResultTab = "script" | "final" | "risk" | "detail";

const WIZARD_STEPS: Array<{ id: WizardStep; num: number; label: string }> = [
  { id: "input", num: 1, label: "기획 설정" },
  { id: "trends", num: 2, label: "트렌드 추천" },
  { id: "videos", num: 3, label: "레퍼런스 영상" },
  { id: "analysis", num: 4, label: "분석 · 리포트" },
];

export default function HomePage() {
  const [currentStep, setCurrentStep] = useState<WizardStep>("input");

  // 입력부 상태(초기 진입 및 새 기획 시작 모두 미선택 상태)
  const [videoFormat, setVideoFormat] = useState<VideoFormat | null>(null);
  const [categoryInput, setCategoryInput] = useState("");
  const [targetGender, setTargetGender] = useState<TargetGender>("all");
  const [benchmarkCreatorInput, setBenchmarkCreatorInput] = useState("");
  const [userTopicInput, setUserTopicInput] = useState("");
  const [maxResultsInput, setMaxResultsInput] = useState(4);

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

  const goToStep = (step: WizardStep) => {
    setCurrentStep(step);
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  const handleStartNewPlan = () => {
    abortRef.current?.abort();
    setVideoFormat(null);
    setCategoryInput("");
    setTargetGender("all");
    setBenchmarkCreatorInput("");
    setUserTopicInput("");
    setMaxResultsInput(4);
    setLastTrendRequest(null);
    setLoadingTrends(false);
    setTotalTrends(null);
    setSelectedTrend(null);
    setSelectedSearchQuery(null);
    setAppliedTopic(null);
    setLastRequest(null);
    setRecommending(false);
    setRecommendation(null);
    setSelectedVideo(null);
    setAnalyzing(false);
    setStatus(null);
    setAnalysisReport(null);
    setRiskReport(null);
    setActiveTab("script");
    setErrorMessage(null);
    goToStep("input");
  };

  const handleDiscoverTrends = async (request: TotalTrendRequest) => {
    setErrorMessage(null);
    setLoadingTrends(true);
    setLastTrendRequest(request);
    setSelectedTrend(null);
    goToStep("trends");
    try {
      setTotalTrends(await fetchTotalTrends(request));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "트렌드 탐색 중 오류가 발생했습니다.");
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
    setRiskReport(null);
    setActiveTab("script");
    goToStep("videos");
    try {
      setRecommendation(await fetchRecommendations(request));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "YouTube 영상 추천 요청 중 오류가 발생했습니다.");
    } finally {
      setRecommending(false);
    }
  };

  const handleApplyTrend = (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setSelectedSearchQuery(item.search_query || null);
    setAppliedTopic(item.keyword);
    setUserTopicInput(item.keyword);
    goToStep("input");
  };

  const handleSearchYoutubeWithTrend = async (item: TrendTopicItem) => {
    setSelectedTrend(item.keyword);
    setSelectedSearchQuery(item.search_query || null);
    setAppliedTopic(item.keyword);
    setUserTopicInput(item.keyword);
    const category = totalTrends?.category || lastTrendRequest?.category || categoryInput || "IT 리뷰";
    await handleRecommend({
      category,
      video_format: videoFormat || "all",
      benchmark_creator: lastTrendRequest?.benchmark_creator || benchmarkCreatorInput.trim() || null,
      user_topic: item.keyword,
      selected_trend: item.keyword,
      search_query: item.search_query || null,
      max_results: maxResultsInput,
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
    goToStep("analysis");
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
          onAnalysis: (report) => {
            setAnalysisReport(report);
            setActiveTab("script");
          },
          onRisk: setRiskReport,
          onComplete: () => setAnalyzing(false),
          onError: (message) => {
            setErrorMessage(message);
            setAnalyzing(false);
          },
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as Error)?.name !== "AbortError") {
        setErrorMessage(err instanceof Error ? err.message : "분석 중 오류가 발생했습니다.");
      }
    } finally {
      setAnalyzing(false);
    }
  };

  const hasDeliverable = Boolean(analysisReport || riskReport);
  const category = lastRequest?.category || totalTrends?.category || categoryInput || "미지정";
  const userTopic = lastRequest?.user_topic || selectedTrend || userTopicInput.trim() || null;

  const isStepAvailable = (step: WizardStep): boolean => {
    if (step === "input") return true;
    if (step === "trends") return Boolean(totalTrends || loadingTrends);
    if (step === "videos") return Boolean(recommendation || recommending);
    if (step === "analysis") return Boolean(status || analysisReport || riskReport || analyzing);
    return false;
  };

  const isStepCompleted = (step: WizardStep): boolean => {
    if (step === "input") return Boolean(totalTrends || recommendation || analysisReport);
    if (step === "trends") return Boolean(totalTrends && !loadingTrends);
    if (step === "videos") return Boolean(recommendation && !recommending);
    if (step === "analysis") return Boolean(analysisReport && riskReport && !analyzing);
    return false;
  };

  const formatLabel =
    videoFormat === "shorts" ? "Short-form" : videoFormat === "longform" ? "Long-form" : "전체 포맷";

  return (
    <main className="container">
      <header className="header">
        <span className="header-badge">ONCONC · Multi-Agent Creator Studio</span>
        <h1>VibeCast</h1>
        <p>트렌드 탐색부터 영상 분석, 대본과 리스크 진단까지—크리에이터를 위한 AI 기획 스튜디오.</p>
      </header>

      {/* 상단 단계 네비게이션 */}
      <nav className="wizard-stepper" aria-label="진행 단계 이동">
        {WIZARD_STEPS.map((step) => {
          const active = currentStep === step.id;
          const available = isStepAvailable(step.id);
          const completed = isStepCompleted(step.id);
          const skipped =
            step.id === "trends" &&
            !totalTrends &&
            !loadingTrends &&
            Boolean(recommendation || recommending || analysisReport || status);
          return (
            <button
              key={step.id}
              type="button"
              className={`wizard-step ${active ? "active" : ""} ${completed ? "completed" : ""} ${skipped ? "skipped" : ""}`}
              disabled={!available}
              onClick={() => available && goToStep(step.id)}
            >
              <span className="wizard-step-num">{completed && !active ? "✓" : skipped ? "–" : step.num}</span>
              <span className="wizard-step-label">{step.label}</span>
              {skipped && <span className="wizard-step-skip">건너뜀</span>}
            </button>
          );
        })}
      </nav>

      {errorMessage && (
        <div className="error-banner" role="alert">
          {errorMessage}
        </div>
      )}

      {/* 페이지 1: 기획 설정 */}
      {currentStep === "input" && (
        <InputForm
          loadingTrends={loadingTrends}
          loadingRecommend={recommending}
          videoFormat={videoFormat}
          onFormatChange={setVideoFormat}
          category={categoryInput}
          onCategoryChange={setCategoryInput}
          targetGender={targetGender}
          onTargetGenderChange={setTargetGender}
          benchmarkCreator={benchmarkCreatorInput}
          onBenchmarkCreatorChange={setBenchmarkCreatorInput}
          userTopic={userTopicInput}
          onUserTopicChange={setUserTopicInput}
          maxResults={maxResultsInput}
          onMaxResultsChange={setMaxResultsInput}
          externalTopic={appliedTopic}
          selectedTrend={selectedTrend}
          selectedSearchQuery={selectedSearchQuery}
          onDiscoverTrends={handleDiscoverTrends}
          onSubmit={handleRecommend}
        />
      )}

      {/* 페이지 2: Total Trend 추천 */}
      {currentStep === "trends" && (
        <>
          <div className="page-nav-bar">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => goToStep("input")}>
              ← 기획 설정으로
            </button>
            <span className="page-context-pill">
              {formatLabel} · {lastTrendRequest?.category || categoryInput}
            </span>
            {recommendation && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => goToStep("videos")}>
                레퍼런스 영상 보기 →
              </button>
            )}
          </div>

          {loadingTrends ? (
            <section className="card loading-page-card">
              <div className="loading-spinner" aria-hidden="true" />
              <h3>Total Trend Agent가 지금 뜨는 트렌드를 수집 중입니다...</h3>
              <p className="muted">
                최근 30일 YouTube · 인기 차트 · 최근 14일 뉴스 · Google Trends 신호를 분석하고 있습니다.
              </p>
            </section>
          ) : totalTrends ? (
            <TotalTrendPanel
              data={totalTrends}
              selectedTrendKeyword={selectedTrend}
              recommending={recommending}
              onApplyTrend={handleApplyTrend}
              onSearchYoutubeWithTrend={handleSearchYoutubeWithTrend}
            />
          ) : (
            <section className="card loading-page-card">
              <h3>트렌드 결과가 아직 없습니다.</h3>
              <p className="muted">기획 설정에서 카테고리를 선택해 트렌드를 탐색해 주세요.</p>
              <button type="button" className="btn btn-primary" onClick={() => goToStep("input")}>
                기획 설정으로 이동
              </button>
            </section>
          )}
        </>
      )}

      {/* 페이지 3: YouTube 레퍼런스 영상 선택 */}
      {currentStep === "videos" && (
        <>
          <div className="page-nav-bar">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => goToStep(totalTrends ? "trends" : "input")}
            >
              ← {totalTrends ? "트렌드 추천으로" : "기획 설정으로"}
            </button>
            <span className="page-context-pill">
              {formatLabel} · {lastRequest?.category || categoryInput}
              {lastRequest?.user_topic ? ` · ${lastRequest.user_topic}` : ""}
            </span>
            {(status || analysisReport) && (
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => goToStep("analysis")}>
                분석 리포트 보기 →
              </button>
            )}
          </div>

          {recommending ? (
            <section className="card loading-page-card">
              <div className="loading-spinner" aria-hidden="true" />
              <h3>YouTube Trend Agent가 고반응 레퍼런스 영상을 선별 중입니다...</h3>
              <p className="muted">
                {formatLabel} 포맷 판별 · 구독자 대비 성과 · 좋아요율 · 채널 다양성을 기준으로 랭킹하고 있습니다.
              </p>
            </section>
          ) : recommendation ? (
            <VideoRecommendList
              recommendation={recommendation}
              selectedVideoId={selectedVideo?.video_id ?? null}
              analyzing={analyzing}
              onSelectVideo={handleSelectVideo}
            />
          ) : (
            <section className="card loading-page-card">
              <h3>추천 영상 목록이 아직 없습니다.</h3>
              <p className="muted">기획 설정이나 트렌드 추천에서 유튜브 영상을 먼저 찾아주세요.</p>
              <button type="button" className="btn btn-primary" onClick={() => goToStep("input")}>
                기획 설정으로 이동
              </button>
            </section>
          )}
        </>
      )}

      {/* 페이지 4: 실시간 분석 및 결과 리포트 */}
      {currentStep === "analysis" && (
        <>
          <div className="page-nav-bar">
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => goToStep(recommendation ? "videos" : "input")}
            >
              ← 다른 영상 선택
            </button>
            <span className="page-context-pill">
              {formatLabel} · {category}
              {selectedVideo ? ` · ${selectedVideo.channel_name}` : ""}
            </span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleStartNewPlan}>
              새 기획 시작
            </button>
          </div>

          {status && (
            <AnalysisProgress
              status={status}
              hasAnalysis={Boolean(analysisReport)}
              hasOriginalTranscript={Boolean(analysisReport)}
              hasRisk={Boolean(riskReport)}
            />
          )}

          {hasDeliverable && (
            <>
              <nav className="result-tabs result-tabs-four" aria-label="분석 결과 화면 선택">
                {(
                  [
                    ["script", "1. 대본 초안"],
                    ["final", "2. 최종 리포트"],
                    ["risk", "3. 리스크 진단"],
                    ["detail", "4. 상세 리포트"],
                  ] as [ResultTab, string][]
                ).map(([id, label]) => (
                  <button
                    key={id}
                    type="button"
                    className={`tab-btn ${activeTab === id ? "active" : ""}`}
                    onClick={() => setActiveTab(id)}
                  >
                    {label}
                  </button>
                ))}
              </nav>
              {analysisReport && activeTab === "script" && (
                <ScriptResultPanel
                  report={analysisReport}
                  category={category}
                  userTopic={userTopic}
                  trendKeywords={selectedVideo?.trend_keywords}
                />
              )}
              {analysisReport && activeTab === "final" && (
                <AnalysisSummaryCard
                  report={analysisReport}
                  selectedVideo={selectedVideo}
                  category={category}
                  userTopic={userTopic}
                  videoFormat={lastRequest?.video_format || videoFormat || "all"}
                  riskReport={riskReport}
                />
              )}
              {activeTab === "risk" &&
                (riskReport ? (
                  <RiskReportPanel report={riskReport} />
                ) : (
                  <section className="card">
                    <h2>3. 리스크 진단</h2>
                    <p className="muted">
                      원본 영상 위험 요소를 점검 중입니다. 분석이 끝나면 근거와 수정 권고를 보여드려요.
                    </p>
                  </section>
                ))}
              {analysisReport && activeTab === "detail" && <DetailedReportPanel report={analysisReport} />}
            </>
          )}
        </>
      )}
    </main>
  );
}
