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
export type EntryPath = "trend" | "direct";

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
  entryPath: EntryPath;
  onSwitchPath: (path: EntryPath) => void;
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
  entryPath,
  onSwitchPath,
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
  const isTrendPath = entryPath === "trend";
  const showGenderFilter = supportsGenderFilter(category);
  const hasCategory = Boolean(category.trim());
  const hasFormat = Boolean(videoFormat);
  const hasTopicOrCreator = Boolean(userTopic.trim() || benchmarkCreator.trim());
  const isReady = hasCategory && hasFormat;
  const isDirectReady = isReady && hasTopicOrCreator;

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
    if (isTrendPath) {
      if (!isReady) return;
      handleDiscoverTrends();
    } else {
      if (!isDirectReady) return;
      triggerRecommend();
    }
  };

  const missingGuide = !hasFormat && !hasCategory
    ? "제작 포맷(Short-form / Long-form)과 콘텐츠 카테고리를 먼저 선택해 주세요."
    : !hasFormat
      ? "제작 포맷(Short-form 또는 Long-form)을 먼저 선택해 주세요."
      : !hasCategory
        ? "콘텐츠 카테고리를 선택하거나 입력해 주세요."
        : !isTrendPath && !hasTopicOrCreator
          ? "벤치마킹하고 싶은 주제 또는 크리에이터 채널명을 입력해 주세요."
          : null;

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>
            {isTrendPath
              ? "어떤 분야의 뜨는 주제를 추천받을까요?"
              : "어떤 주제의 레퍼런스 영상을 찾을까요?"}
          </h2>
          <p className="muted">
            {isTrendPath ? (
              <>
                <strong>Total Trend Agent</strong>가 최근 YouTube·뉴스·Google Trends 신호를 분석해 지금 뜨는 주제 4개를 추천해 드립니다.
              </>
            ) : (
              <>
                <strong>YouTube Trend Agent</strong>가 입력하신 주제·크리에이터에 맞는 고성과 오리지널 레퍼런스 영상을 바로 선별합니다.
              </>
            )}
          </p>
        </div>
        <span className="badge badge-safe">
          {isTrendPath ? "트렌드 추천 경로" : "바로 영상 찾기 경로"}
        </span>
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
              placeholder="예: IT 리뷰, 게임, 요리, 뷰티"
              required
            />
          </div>

          {!isTrendPath && (
            <div className="field">
              <div className="field-label-row">
                <label htmlFor="topic">내 콘텐츠 주제</label>
                <span className="field-tag required">필수 (또는 크리에이터)</span>
              </div>
              <input
                id="topic"
                type="text"
                value={userTopic}
                onChange={(e) => onUserTopicChange(e.target.value)}
                placeholder="예: 아이폰 배터리 꿀팁, 겨울 남자 코트 코디"
              />
            </div>
          )}

          {isTrendPath ? (
            <div className="field">
              <div className="field-label-row">
                <label htmlFor="topic">관심 키워드 · 방향</label>
                <span className="field-tag">선택 · 비워두면 분야 전체 탐색</span>
              </div>
              <input
                id="topic"
                type="text"
                value={userTopic}
                onChange={(e) => onUserTopicChange(e.target.value)}
                placeholder="비워두셔도 괜찮아요 (예: 가성비, 자취생)"
              />
            </div>
          ) : (
            <div className="field">
              <div className="field-label-row">
                <label htmlFor="creator">벤치마킹 크리에이터</label>
                <span className="field-tag">선택 · 특정 채널이 있다면 입력</span>
              </div>
              <input
                id="creator"
                type="text"
                value={benchmarkCreator}
                onChange={(e) => onBenchmarkCreatorChange(e.target.value)}
                placeholder="비워두면 주제 기반 고성과 오리지널 영상 추천"
              />
            </div>
          )}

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

        {missingGuide && (
          <p className="required-inline-hint" role="status">
            {missingGuide}
          </p>
        )}

        <div className="single-submit-row">
          {isTrendPath ? (
            <>
              <button
                type="submit"
                className="btn btn-primary btn-lg"
                disabled={loadingTrends || !isReady}
              >
                {loadingTrends ? "지금 뜨는 주제 탐색 중..." : "지금 뜨는 주제 추천받기 →"}
              </button>
              {selectedTrend && userTopic.trim() === selectedTrend && (
                <button
                  type="button"
                  className="btn btn-secondary btn-lg"
                  disabled={loadingRecommend || !isReady}
                  onClick={triggerRecommend}
                >
                  {loadingRecommend ? "유튜브 영상 찾는 중..." : "적용된 주제로 유튜브 영상 찾기"}
                </button>
              )}
              <button
                type="button"
                className="path-switch-link"
                onClick={() => onSwitchPath("direct")}
              >
                이미 주제가 정해져 있나요? 벤치마킹 영상 바로 찾기로 전환 →
              </button>
            </>
          ) : (
            <>
              <button
                type="submit"
                className="btn btn-primary btn-lg"
                disabled={loadingRecommend || !isDirectReady}
              >
                {loadingRecommend ? "벤치마킹 유튜브 영상 찾는 중..." : "벤치마킹 유튜브 영상 찾기 →"}
              </button>
              <button
                type="button"
                className="path-switch-link"
                onClick={() => onSwitchPath("trend")}
              >
                아직 주제가 막막하신가요? 지금 뜨는 주제부터 추천받기 →
              </button>
            </>
          )}
        </div>
      </form>
    </section>
  );
}
