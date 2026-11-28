"use client";

import { FormEvent, useEffect, useState } from "react";
import type { RecommendRequest, TotalTrendRequest, VideoFormat } from "@/types/api";

const PRESET_CATEGORIES = [
  "IT 리뷰",
  "요리/먹방",
  "뷰티/패션",
  "재테크/경제",
  "브이로그",
  "운동/건강",
];

interface InputFormProps {
  loadingTrends: boolean;
  loadingRecommend: boolean;
  videoFormat: VideoFormat;
  onFormatChange: (format: VideoFormat) => void;
  externalTopic?: string | null;
  selectedTrend?: string | null;
  selectedSearchQuery?: string | null;
  onDiscoverTrends: (request: TotalTrendRequest) => void;
  onSubmit: (request: RecommendRequest) => void;
}

export function InputForm({
  loadingTrends,
  loadingRecommend,
  videoFormat,
  onFormatChange,
  externalTopic,
  selectedTrend,
  selectedSearchQuery,
  onDiscoverTrends,
  onSubmit,
}: InputFormProps) {
  const [category, setCategory] = useState("IT 리뷰");
  const [benchmarkCreator, setBenchmarkCreator] = useState("");
  const [userTopic, setUserTopic] = useState("");
  const [maxResults, setMaxResults] = useState(4);

  useEffect(() => {
    if (externalTopic !== undefined && externalTopic !== null) {
      setUserTopic(externalTopic);
    }
  }, [externalTopic]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!category.trim()) return;
    const trimmedTopic = userTopic.trim() || null;
    const useTrendQuery =
      Boolean(selectedSearchQuery) && Boolean(trimmedTopic) && trimmedTopic === externalTopic;
    onSubmit({
      category: category.trim(),
      video_format: videoFormat,
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: trimmedTopic,
      selected_trend: selectedTrend || null,
      search_query: useTrendQuery ? selectedSearchQuery : null,
      max_results: maxResults,
    });
  };

  const handleDiscoverTrends = () => {
    if (!category.trim()) return;
    onDiscoverTrends({
      category: category.trim(),
      video_format: videoFormat,
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: userTopic.trim() || null,
      max_trends: 4,
    });
  };

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>1단계. 포맷 · 콘텐츠 정보 입력 &amp; Total Trend 탐색</h2>
          <p className="muted">
            먼저 <strong>숏츠 / 롱폼</strong> 포맷을 고르면 추천 유튜브 영상과 최종 스토리보드 길이가 자동으로 맞춰집니다.
          </p>
        </div>
      </div>

      {/* 콘텐츠 포맷 선택 (숏츠 vs 롱폼) */}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 14, alignItems: "center" }}>
        <span style={{ fontSize: 13, fontWeight: 700, color: "#cbd5e1", marginRight: 4 }}>
          제작 포맷
        </span>
        <button
          type="button"
          className={`tab-btn ${videoFormat === "shorts" ? "active" : ""}`}
          onClick={() => onFormatChange("shorts")}
        >
          숏츠 (세로형 · 최대 3분)
        </button>
        <button
          type="button"
          className={`tab-btn ${videoFormat === "longform" ? "active" : ""}`}
          onClick={() => onFormatChange("longform")}
        >
          롱폼 (가로형 일반 영상)
        </button>
      </div>

      <div className="chip-row">
        {PRESET_CATEGORIES.map((item) => (
          <button
            key={item}
            type="button"
            className={`chip ${category === item ? "active" : ""}`}
            onClick={() => setCategory(item)}
          >
            {item}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <div className="field">
            <label htmlFor="category">콘텐츠 카테고리 (필수)</label>
            <input
              id="category"
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="예: IT 리뷰, 요리, 뷰티"
              required
            />
          </div>

          <div className="field">
            <label htmlFor="creator">벤치마킹 크리에이터 (선택)</label>
            <input
              id="creator"
              type="text"
              value={benchmarkCreator}
              onChange={(e) => setBenchmarkCreator(e.target.value)}
              placeholder="비워두면 카테고리 급상승 영상 추천"
            />
          </div>

          <div className="field">
            <label htmlFor="topic">내 콘텐츠 주제 (선택 · Total Trend 클릭 시 자동 입력)</label>
            <input
              id="topic"
              type="text"
              value={userTopic}
              onChange={(e) => setUserTopic(e.target.value)}
              placeholder="직접 입력하거나 Total Trend Agent로 추천받기"
            />
          </div>

          <div className="field">
            <label htmlFor="maxResults">추천 유튜브 영상 수</label>
            <select
              id="maxResults"
              value={maxResults}
              onChange={(e) => setMaxResults(Number(e.target.value))}
            >
              <option value={3}>3개</option>
              <option value={4}>4개</option>
              <option value={5}>5개</option>
            </select>
          </div>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={loadingTrends || !category.trim()}
            onClick={handleDiscoverTrends}
          >
            {loadingTrends ? "전체 트렌드 탐색 중..." : "Total Trend Agent로 트렌드 찾기"}
          </button>

          <button
            type="submit"
            className="btn btn-primary"
            disabled={loadingRecommend || !category.trim()}
          >
            {loadingRecommend
              ? "유튜브 벤치마킹 영상 탐색 중..."
              : "YouTube Trend Agent로 영상 추천받기"}
          </button>
        </div>
      </form>
    </section>
  );
}
