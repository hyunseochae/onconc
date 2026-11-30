"use client";

import { FormEvent } from "react";
import type { RecommendRequest, TotalTrendRequest, VideoFormat } from "@/types/api";

const PRESET_CATEGORIES = [
  "IT 리뷰",
  "게임",
  "요리",
  "먹방",
  "뷰티",
  "패션",
  "재테크/경제",
  "브이로그",
  "운동/건강",
  "여행",
];

export type TargetGender = "all" | "male" | "female";

const GENDER_FILTER_REGEX = /패션|코디|룩북|뷰티|화장품|메이크업|스킨케어/;

function supportsGenderFilter(category: string): boolean {
  return GENDER_FILTER_REGEX.test(category.trim());
}

function applyGenderToCategory(category: string, gender: TargetGender): string {
  const base = category.trim().replace(/^(남성|남자|여성|여자)\s+/, "");
  if (!supportsGenderFilter(base) || gender === "all") return category.trim();
  return `${gender === "male" ? "남성" : "여성"} ${base}`;
}

interface InputFormProps {
  loadingTrends: boolean;
  loadingRecommend: boolean;
  videoFormat: VideoFormat | null;
  onFormatChange: (format: VideoFormat) => void;
  category: string;
  onCategoryChange: (value: string) => void;
  targetGender: TargetGender;
  onTargetGenderChange: (value: TargetGender) => void;
  benchmarkCreator: string;
  onBenchmarkCreatorChange: (value: string) => void;
  userTopic: string;
  onUserTopicChange: (value: string) => void;
  maxResults: number;
  onMaxResultsChange: (value: number) => void;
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
  category,
  onCategoryChange,
  targetGender,
  onTargetGenderChange,
  benchmarkCreator,
  onBenchmarkCreatorChange,
  userTopic,
  onUserTopicChange,
  maxResults,
  onMaxResultsChange,
  externalTopic,
  selectedTrend,
  selectedSearchQuery,
  onDiscoverTrends,
  onSubmit,
}: InputFormProps) {
  const showGenderFilter = supportsGenderFilter(category);
  const hasCategory = Boolean(category.trim());
  const hasFormat = Boolean(videoFormat);
  const isReady = hasCategory && hasFormat;
  const hasSpecificIntent = Boolean(userTopic.trim() || benchmarkCreator.trim());

  const triggerRecommend = () => {
    if (!isReady || !videoFormat) return;
    const effectiveCategory = applyGenderToCategory(category, targetGender);
    const trimmedTopic = userTopic.trim() || null;
    const useTrendQuery =
      Boolean(selectedSearchQuery) && Boolean(trimmedTopic) && trimmedTopic === externalTopic;
    onSubmit({
      category: effectiveCategory,
      video_format: videoFormat,
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: trimmedTopic,
      selected_trend: selectedTrend || null,
      search_query: useTrendQuery ? selectedSearchQuery : null,
      max_results: maxResults,
    });
  };

  const handleDiscoverTrends = () => {
    if (!isReady || !videoFormat) return;
    const effectiveCategory = applyGenderToCategory(category, targetGender);
    onDiscoverTrends({
      category: effectiveCategory,
      video_format: videoFormat,
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: userTopic.trim() || null,
      max_trends: 4,
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!isReady) return;
    if (hasSpecificIntent) {
      triggerRecommend();
    } else {
      handleDiscoverTrends();
    }
  };

  const missingGuide = !hasFormat && !hasCategory
    ? "제작 포맷(Short-form / Long-form)과 콘텐츠 카테고리를 먼저 선택해 주세요."
    : !hasFormat
      ? "제작 포맷(Short-form 또는 Long-form)을 먼저 선택해 주세요."
      : !hasCategory
        ? "콘텐츠 카테고리를 선택하거나 입력해 주세요."
        : null;

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>어떤 영상을 만들까요?</h2>
          <p className="muted">
            아직 주제가 없다면 카테고리만 선택해 <strong>Total Trend Agent</strong>로 트렌드 키워드를 먼저 탐색해 보세요.
          </p>
        </div>
      </div>

      {/* 콘텐츠 포맷 선택 (필수) */}
      <div className="format-bar">
        <div className="format-label-wrap">
          <span className="input-bar-label">제작 포맷</span>
          <span className="field-tag required">필수</span>
        </div>
        <div className="format-toggle" role="group" aria-label="제작 포맷 선택">
          <button
            type="button"
            className={`tab-btn ${videoFormat === "shorts" ? "active" : ""}`}
            onClick={() => onFormatChange("shorts")}
          >
            Short-form
          </button>
          <button
            type="button"
            className={`tab-btn ${videoFormat === "longform" ? "active" : ""}`}
            onClick={() => onFormatChange("longform")}
          >
            Long-form
          </button>
        </div>
      </div>

      <div className="input-toolbar">
        <div className="category-bar">
          <span className="input-bar-label">빠른 카테고리</span>
          <div className="chip-row">
            {PRESET_CATEGORIES.map((item) => (
              <button
                key={item}
                type="button"
                className={`chip ${category === item ? "active" : ""}`}
                onClick={() => {
                  onCategoryChange(item);
                  if (!supportsGenderFilter(item)) onTargetGenderChange("all");
                }}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        {showGenderFilter && (
          <div className="subfilter-bar">
            <span className="input-bar-label">타겟 성별</span>
            <div className="chip-row" role="group" aria-label="타겟 성별 선택">
              {(
                [
                  ["all", "전체"],
                  ["male", "남성"],
                  ["female", "여성"],
                ] as [TargetGender, string][]
              ).map(([id, label]) => (
                <button
                  key={id}
                  type="button"
                  className={`chip chip-sub ${targetGender === id ? "active" : ""}`}
                  onClick={() => onTargetGenderChange(id)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit}>
        <div className="form-grid">
          <div className="field">
            <div className="field-label-row">
              <label htmlFor="category">콘텐츠 카테고리</label>
              <span className="field-tag required">필수</span>
            </div>
            <input
              id="category"
              type="text"
              value={category}
              onChange={(e) => onCategoryChange(e.target.value)}
              placeholder="예: IT 리뷰, 요리, 뷰티"
              required
            />
          </div>

          <div className="field">
            <div className="field-label-row">
              <label htmlFor="creator">벤치마킹 크리에이터</label>
              <span className="field-tag">선택</span>
            </div>
            <input
              id="creator"
              type="text"
              value={benchmarkCreator}
              onChange={(e) => onBenchmarkCreatorChange(e.target.value)}
              placeholder="비워두면 카테고리 급상승 영상 추천"
            />
          </div>

          <div className="field">
            <div className="field-label-row">
              <label htmlFor="topic">내 콘텐츠 주제</label>
              <span className="field-hint">선택 · Total Trend 클릭 시 자동 입력</span>
            </div>
            <input
              id="topic"
              type="text"
              value={userTopic}
              onChange={(e) => onUserTopicChange(e.target.value)}
              placeholder="직접 입력하거나 Total Trend Agent로 추천받기"
            />
          </div>

          <div className="field">
            <div className="field-label-row">
              <label htmlFor="maxResults">추천 유튜브 영상 수</label>
              <span className="field-hint">최대 5개</span>
            </div>
            <select
              id="maxResults"
              value={maxResults}
              onChange={(e) => onMaxResultsChange(Number(e.target.value))}
            >
              <option value={3}>3개</option>
              <option value={4}>4개</option>
              <option value={5}>5개</option>
            </select>
          </div>
        </div>

        {/* 입력 상태 연동 미니 파이프라인 흐름도 */}
        <div className="pipeline-guide" aria-live="polite">
          <div className="pipeline-guide-header">
            <span className="badge badge-safe">
              {hasSpecificIntent ? "추천 경로 · 바로 영상 탐색" : "추천 경로 · 트렌드 주제부터 탐색"}
            </span>
            <p className="pipeline-guide-desc">
              {hasSpecificIntent ? (
                <>
                  주제·크리에이터가 입력되어 <strong>YouTube Trend Agent</strong>로 바로 레퍼런스 영상을 찾을 수 있어요.
                </>
              ) : (
                <>
                  주제가 비어 있어 <strong>Total Trend Agent</strong>로 지금 뜨는 주제부터 추천받는 흐름을 추천해요.
                </>
              )}
            </p>
          </div>
          <div className="pipeline-flow" aria-label="추천 실행 흐름">
            <span className="pipeline-node done">1. 기획 설정</span>
            <span className="pipeline-arrow">→</span>
            <span className={`pipeline-node ${hasSpecificIntent ? "skipped" : "highlight"}`}>
              2. Total Trend {hasSpecificIntent ? "(건너뛰기)" : "(주제 탐색)"}
            </span>
            <span className="pipeline-arrow">→</span>
            <span className={`pipeline-node ${hasSpecificIntent ? "highlight" : ""}`}>
              3. YouTube Trend (영상 선별)
            </span>
            <span className="pipeline-arrow">→</span>
            <span className="pipeline-node">4. 분석 · 리포트</span>
          </div>
        </div>

        {missingGuide && (
          <p className="required-inline-hint" role="status">
            {missingGuide}
          </p>
        )}

        <div className="smart-actions">
          <button
            type="button"
            className={`smart-action-btn ${!hasSpecificIntent ? "recommended" : ""}`}
            disabled={loadingTrends || !isReady}
            onClick={handleDiscoverTrends}
          >
            <div className="smart-action-top">
              <strong>
                {loadingTrends ? "전체 트렌드 탐색 중..." : "지금 뜨는 주제부터 찾기"}
              </strong>
              {!hasSpecificIntent && <span className="smart-action-badge">추천</span>}
            </div>
            <span className="smart-action-sub">
              Total Trend Agent · 뉴스·트렌드 기반 주제 4개 제안 (2→3→4단계)
            </span>
          </button>

          <button
            type="button"
            className={`smart-action-btn ${hasSpecificIntent ? "recommended" : ""}`}
            disabled={loadingRecommend || !isReady}
            onClick={triggerRecommend}
          >
            <div className="smart-action-top">
              <strong>
                {loadingRecommend
                  ? "유튜브 벤치마킹 영상 탐색 중..."
                  : "벤치마킹 유튜브 영상 바로 찾기"}
              </strong>
              {hasSpecificIntent && <span className="smart-action-badge">추천</span>}
            </div>
            <span className="smart-action-sub">
              YouTube Trend Agent · 고성과 레퍼런스 영상 바로 선별 (3→4단계)
            </span>
          </button>
        </div>
      </form>
    </section>
  );
}
