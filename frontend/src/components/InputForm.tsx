"use client";

import { FormEvent } from "react";
import { getSubcategoriesForCategory, PRESET_CATEGORIES } from "@/lib/categories";
import type { RecommendRequest, TotalTrendRequest, VideoFormat } from "@/types/api";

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
  selectedSubcategory: string;
  onSubcategoryChange: (value: string) => void;
  targetGender: TargetGender;
  onTargetGenderChange: (value: TargetGender) => void;
  benchmarkCreator: string;
  onBenchmarkCreatorChange: (value: string) => void;
  userTopic: string;
  onUserTopicChange: (value: string) => void;
  externalTopic?: string | null;
  selectedTrend?: string | null;
  selectedSearchQuery?: string | null;
  onDiscoverTrends: (request: TotalTrendRequest) => void;
  onSubmit: (request: RecommendRequest) => void;
}

const FIXED_MAX_RESULTS = 4;

export function InputForm({
  entryPath,
  onSwitchPath,
  loadingTrends,
  loadingRecommend,
  videoFormat,
  onFormatChange,
  category,
  onCategoryChange,
  selectedSubcategory,
  onSubcategoryChange,
  targetGender,
  onTargetGenderChange,
  benchmarkCreator,
  onBenchmarkCreatorChange,
  userTopic,
  onUserTopicChange,
  externalTopic,
  selectedTrend,
  selectedSearchQuery,
  onDiscoverTrends,
  onSubmit,
}: InputFormProps) {
  const isTrendPath = entryPath === "trend";
  const showGenderFilter = supportsGenderFilter(category);
  const subcategories = getSubcategoriesForCategory(category);
  const hasSubcategories = subcategories.length > 0;
  const activeSubcategory = subcategories.includes(selectedSubcategory) ? selectedSubcategory : "";

  const hasCategory = Boolean(category.trim());
  const hasFormat = Boolean(videoFormat);
  const hasCreator = Boolean(benchmarkCreator.trim());
  const hasTopic = Boolean(userTopic.trim());
  const hasTopicOrCreator = hasCreator || hasTopic;
  const isTrendReady = hasCategory && hasFormat;
  const isDirectReady = hasFormat && hasTopicOrCreator;

  const handleCategorySelect = (nextCategory: string) => {
    onCategoryChange(nextCategory);
    if (!supportsGenderFilter(nextCategory)) {
      onTargetGenderChange("all");
    }
    const nextSubs = getSubcategoriesForCategory(nextCategory);
    if (!nextSubs.includes(selectedSubcategory)) {
      onSubcategoryChange("");
    }
  };

  const triggerRecommend = () => {
    if (!isDirectReady || !videoFormat) return;
    const effectiveCategory = hasCategory ? applyGenderToCategory(category, targetGender) : undefined;
    const trimmedTopic = userTopic.trim() || null;
    const useTrendQuery =
      Boolean(selectedSearchQuery) && Boolean(trimmedTopic) && trimmedTopic === externalTopic;
    const payload: RecommendRequest = {
      video_format: videoFormat,
      benchmark_creator: benchmarkCreator.trim() || null,
      user_topic: trimmedTopic,
      selected_trend: selectedTrend || null,
      search_query: useTrendQuery ? selectedSearchQuery : null,
      max_results: FIXED_MAX_RESULTS,
    };
    if (effectiveCategory) {
      payload.category = effectiveCategory;
    }
    onSubmit(payload);
  };

  const handleDiscoverTrends = () => {
    if (!isTrendReady || !videoFormat) return;
    const effectiveCategory = applyGenderToCategory(category, targetGender);
    onDiscoverTrends({
      category: effectiveCategory,
      video_format: videoFormat,
      benchmark_creator: null,
      user_topic: activeSubcategory || null,
      max_trends: 4,
    });
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (isTrendPath) {
      if (!isTrendReady) return;
      handleDiscoverTrends();
    } else {
      if (!isDirectReady) return;
      triggerRecommend();
    }
  };

  const missingGuide = isTrendPath
    ? !hasFormat && !hasCategory
      ? "제작 포맷(Short-form / Long-form)과 콘텐츠 카테고리를 먼저 선택해 주세요."
      : !hasFormat
        ? "제작 포맷(Short-form 또는 Long-form)을 먼저 선택해 주세요."
        : !hasCategory
          ? "콘텐츠 카테고리를 선택하거나 입력해 주세요."
          : null
    : !hasFormat
      ? "제작 포맷(Short-form 또는 Long-form)을 먼저 선택해 주세요."
      : !hasTopicOrCreator
        ? "벤치마킹 크리에이터 채널명(또는 내 콘텐츠 주제)을 입력해 주세요."
        : null;

  const renderCategoryToolbar = (optionalMode: boolean) => (
    <div className="input-toolbar">
      <div className="category-bar">
        <div className="format-label-wrap">
          <span className="input-bar-label">빠른 카테고리</span>
          {optionalMode && <span className="field-tag">선택</span>}
        </div>
        <div className="chip-row">
          {PRESET_CATEGORIES.map((item) => (
            <button
              key={item}
              type="button"
              className={`chip ${category === item ? "active" : ""}`}
              onClick={() => handleCategorySelect(optionalMode && category === item ? "" : item)}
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

      {isTrendPath && (
        <div className="subfilter-bar">
          <div className="format-label-wrap">
            <span className="input-bar-label">중분류</span>
            <span className="field-tag">선택</span>
          </div>
          {!hasCategory ? (
            <span className="muted">카테고리를 선택하면 중분류 목록이 여기에 고정 표시됩니다. (미선택 시 대분류 전체 탐색)</span>
          ) : hasSubcategories ? (
            <div className="chip-row" role="group" aria-label="중분류 선택">
              <button
                type="button"
                className={`chip chip-sub ${!activeSubcategory ? "active" : ""}`}
                onClick={() => onSubcategoryChange("")}
              >
                전체
              </button>
              {subcategories.map((sub) => (
                <button
                  key={sub}
                  type="button"
                  className={`chip chip-sub ${activeSubcategory === sub ? "active" : ""}`}
                  onClick={() => onSubcategoryChange(activeSubcategory === sub ? "" : sub)}
                >
                  {sub}
                </button>
              ))}
            </div>
          ) : (
            <span className="muted">직접 입력한 카테고리입니다. 대분류 전체 기준으로 트렌드를 탐색합니다.</span>
          )}
        </div>
      )}
    </div>
  );

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>
            {isTrendPath
              ? "어떤 분야의 뜨는 주제를 추천받을까요?"
              : "어떤 크리에이터 · 주제의 레퍼런스 영상을 찾을까요?"}
          </h2>
          <p className="muted">
            {isTrendPath ? (
              <>
                <strong>Total Trend Agent</strong>가 최근 YouTube·뉴스·Google Trends 신호를 분석해 지금 뜨는 주제 4개를 추천해 드립니다.
              </>
            ) : (
              <>
                <strong>YouTube Trend Agent</strong>가 벤치마킹 크리에이터(또는 주제)에 맞는 고성과 오리지널 레퍼런스 영상을 바로 선별합니다.
              </>
            )}
          </p>
        </div>
        <span className="badge badge-safe">
          {isTrendPath ? "트렌드 추천 경로" : "바로 영상 찾기 경로"}
        </span>
      </div>

      {/* 1) 제작 포맷 선택 (필수) */}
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

      {isTrendPath && renderCategoryToolbar(false)}

      <form onSubmit={handleSubmit}>
        {isTrendPath ? (
          <div className="form-grid form-grid-single">
            <div className="field">
              <div className="field-label-row">
                <label htmlFor="category">콘텐츠 카테고리</label>
                <span className="field-tag required">필수</span>
              </div>
              <input
                id="category"
                type="text"
                value={category}
                onChange={(e) => handleCategorySelect(e.target.value)}
                placeholder="예: IT 리뷰, 게임, 요리, 뷰티"
                required
              />
            </div>
          </div>
        ) : (
          <>
            {/* 2) 벤치마킹 크리에이터 (우선 배치) + 내 콘텐츠 주제 */}
            <div className="form-grid">
              <div className="field">
                <div className="field-label-row">
                  <label htmlFor="creator">벤치마킹 크리에이터</label>
                  <span className={`field-tag ${hasTopic ? "" : "required"}`}>
                    {hasTopic ? "선택" : "필수"}
                  </span>
                </div>
                <input
                  id="creator"
                  type="text"
                  value={benchmarkCreator}
                  onChange={(e) => onBenchmarkCreatorChange(e.target.value)}
                  placeholder="예: 잇섭, 곽튜브, 침착맨 (유튜브 채널명 입력)"
                />
              </div>

              <div className="field">
                <div className="field-label-row">
                  <label htmlFor="topic">내 콘텐츠 주제</label>
                  <span className="field-tag">선택</span>
                </div>
                <input
                  id="topic"
                  type="text"
                  value={userTopic}
                  onChange={(e) => onUserTopicChange(e.target.value)}
                  placeholder="특정 주제가 있다면 입력 (비워두면 크리에이터 대표 영상 추천)"
                />
              </div>
            </div>

            {/* 3) 콘텐츠 카테고리 (선택) */}
            {renderCategoryToolbar(true)}

            <div className="form-grid form-grid-single">
              <div className="field">
                <div className="field-label-row">
                  <label htmlFor="category">콘텐츠 카테고리</label>
                  <span className="field-tag">선택 · 비워도 검색 가능</span>
                </div>
                <input
                  id="category"
                  type="text"
                  value={category}
                  onChange={(e) => handleCategorySelect(e.target.value)}
                  placeholder="선택 사항 (예: IT 리뷰, 게임, 요리, 뷰티)"
                />
              </div>
            </div>
          </>
        )}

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
                disabled={loadingTrends || !isTrendReady}
              >
                {loadingTrends ? "지금 뜨는 주제 탐색 중..." : "지금 뜨는 주제 추천받기 →"}
              </button>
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
