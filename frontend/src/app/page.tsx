"use client";

import { useRef, useState } from "react";
import { AnalysisProgress } from "@/components/AnalysisProgress";
import { AnalysisSummaryCard } from "@/components/AnalysisSummaryCard";
import { InputForm } from "@/components/InputForm";
import { RiskReportPanel } from "@/components/RiskReportPanel";
import { ScriptResultPanel } from "@/components/ScriptResultPanel";
import { VideoRecommendList } from "@/components/VideoRecommendList";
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

  return (
    <main className="container">
      <header className="header">
        <span className="header-badge">ONCONC · Multi-Agent Creator Studio</span>
        <h1>크리에이터 벤치마킹 &amp; 리스크 사전 감지</h1>
        <p>
          트렌드 탐색(1~3) → 멀티모달 영상 분석(5) → 벤치마킹 대본 생성(6) → 논란·나락 교차 검수(7)를 한 번에 실행합니다.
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

      {analysisReport && <AnalysisSummaryCard report={analysisReport} />}
      {generatedScript && <ScriptResultPanel script={generatedScript} />}
      {riskReport && <RiskReportPanel report={riskReport} />}
    </main>
  );
}
