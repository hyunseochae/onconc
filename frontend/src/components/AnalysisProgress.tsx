"use client";

import type { AnalysisStatusEvent } from "@/types/api";

interface AnalysisProgressProps {
  status: AnalysisStatusEvent;
  hasAnalysis: boolean;
  hasOriginalTranscript: boolean;
  hasRisk: boolean;
}

export function AnalysisProgress({
  status,
  hasAnalysis,
  hasOriginalTranscript,
  hasRisk,
}: AnalysisProgressProps) {
  const stepClass = (done: boolean, active: boolean) =>
    `step-pill ${done ? "done" : active ? "active" : ""}`;

  return (
    <section className="card">
      <div className="card-title">
        <h2>실시간 에이전트 파이프라인 진행 상태</h2>
        <span className="badge badge-neutral">{status.progress}%</span>
      </div>

      <p style={{ fontSize: 14 }}>{status.message}</p>

      <div className="progress-track">
        <div className="progress-fill" style={{ width: `${status.progress}%` }} />
      </div>

      <div className="steps-row">
        <div className={stepClass(hasAnalysis, status.step === "analysis")}>
          <strong>Analysis Agent</strong>
          <div className="muted">
            {hasAnalysis ? "완료" : status.step === "analysis" ? "전처리 및 VLM 분석 중" : "대기"}
          </div>
        </div>

        <div className={stepClass(hasOriginalTranscript, status.step === "source_output")}>
          <strong>Script Agent</strong>
          <div className="muted">
            {hasOriginalTranscript ? "완료" : status.step === "source_output" ? "대본·스토리보드 구성 중" : "대기"}
          </div>
        </div>

        <div className={stepClass(hasRisk, status.step === "risk")}>
          <strong>Risk Agent</strong>
          <div className="muted">
            {hasRisk ? "완료" : status.step === "risk" ? "리스크 교차 검수 중" : "대기"}
          </div>
        </div>
      </div>
    </section>
  );
}
