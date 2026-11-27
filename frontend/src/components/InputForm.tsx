"use client";

import { FormEvent, useEffect, useState } from "react";
import type { RecommendRequest, TotalTrendRequest } from "@/types/api";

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
  externalTopic?: string | null;
  selectedTrend?: string | null;
  onDiscoverTrends: (request: TotalTrendRequest) => void;
  onSubmit: (request: RecommendRequest) => void;
}

export function InputForm({
  loadingTrends,
  loadingRecommend,
  externalTopic,
  selectedTrend,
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
    onSubmit({
      category: category.trim(),
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: userTopic.trim() || null,
      selected_trend: selectedTrend || null,
      max_results: maxResults,
    });
  };

  const handleDiscoverTrends = () => {
    if (!category.trim()) return;
    onDiscoverTrends({
      category: category.trim(),
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: userTopic.trim() || null,
      max_trends: 4,
    });
  };

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>1단계. 콘텐츠 정보 입력 &amp; Total Trend 탐색</h2>
          <p className="muted">
            주제가 막막하다면 <strong>Total Trend Agent</strong>로 먼저 최신 트렌드를 찾고, 바로{" "}
            <strong>YouTube Trend Agent</strong>로 벤치마킹 영상을 추천받으세요.
          </p>
        </div>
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
