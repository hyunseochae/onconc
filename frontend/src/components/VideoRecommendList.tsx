"use client";

import type { RecommendResponse, VideoCandidate } from "@/types/api";

interface VideoRecommendListProps {
  recommendation: RecommendResponse;
  selectedVideoId: string | null;
  analyzing: boolean;
  onSelectVideo: (video: VideoCandidate) => void;
}

function formatViews(views?: number | null): string {
  if (!views && views !== 0) return "";
  if (views >= 10000) return `${(views / 10000).toFixed(1)}만회`;
  return `${views.toLocaleString()}회`;
}

function formatDuration(sec?: number | null): string {
  if (!sec) return "";
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function VideoRecommendList({
  recommendation,
  selectedVideoId,
  analyzing,
  onSelectVideo,
}: VideoRecommendListProps) {
  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>YouTube Trend Agent — 벤치마킹 레퍼런스 영상 선택</h2>
          {recommendation.search_query_used && (
            <p className="muted">적용된 YouTube 검색어: &ldquo;{recommendation.search_query_used}&rdquo;</p>
          )}
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {recommendation.video_format && recommendation.video_format !== "all" && (
            <span className="badge badge-safe">
              {recommendation.video_format === "shorts" ? "세로형 숏츠 (최대 3분)" : "가로형 롱폼"}
            </span>
          )}
          <span className="badge badge-neutral">
            {recommendation.mode === "creator" ? "크리에이터 탐색" : "관련도 기반 추천"}
          </span>
          {recommendation.is_mock && (
            <span className="badge badge-caution">Mock 데이터 모드</span>
          )}
        </div>
      </div>

      {recommendation.videos.length === 0 ? (
        <div className="error-banner" style={{ marginBottom: 0 }}>
          {recommendation.message ||
            "입력하신 조건에 맞는 실제 유튜브 영상을 찾지 못했습니다. 주제를 2~3단어 핵심 키워드로 바꿔 다시 시도해 보세요."}
        </div>
      ) : (
      <div className="video-grid">
        {recommendation.videos.map((video) => {
          const isSelected = selectedVideoId === video.video_id;
          return (
            <article
              key={video.video_id}
              className={`video-card ${isSelected ? "selected" : ""}`}
            >
              {video.thumbnail_url && (
                <img
                  src={video.thumbnail_url}
                  alt={video.title}
                  className="video-thumb"
                />
              )}
              <div className="video-body">
                <div className="video-title">{video.title}</div>
                <div className="muted">
                  {video.channel_name}
                  {video.channel_subscriber_count ? ` (구독자 ${formatViews(video.channel_subscriber_count).replace("회", "")})` : ""}
                  {video.view_count ? ` · 조회수 ${formatViews(video.view_count)}` : ""}
                  {video.duration_seconds ? ` · ${formatDuration(video.duration_seconds)}` : ""}
                </div>
                {(video.quality_score != null || video.outlier_ratio != null || video.like_rate != null) && (
                  <div className="chip-row" style={{ marginBottom: 4 }}>
                    {video.quality_score != null && (
                      <span className="badge badge-safe">퀄리티 {video.quality_score}점</span>
                    )}
                    {video.outlier_ratio != null && video.outlier_ratio >= 1.2 && (
                      <span className="badge badge-caution">
                        구독자 대비 {video.outlier_ratio.toFixed(1)}배 성과
                      </span>
                    )}
                    {video.like_rate != null && (
                      <span className="badge badge-neutral">
                        좋아요율 {video.like_rate.toFixed(1)}%
                      </span>
                    )}
                  </div>
                )}
                <p style={{ fontSize: 13, color: "var(--text-secondary)", flex: 1 }}>
                  {video.reason}
                </p>

                {video.trend_keywords.length > 0 && (
                  <div className="chip-row" style={{ marginBottom: 6 }}>
                    {video.trend_keywords.map((kw) => (
                      <span key={kw} className="badge badge-neutral">
                        #{kw}
                      </span>
                    ))}
                  </div>
                )}

                <div style={{ display: "flex", gap: 8, marginTop: "auto" }}>
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ flex: 1 }}
                    disabled={analyzing}
                    onClick={() => onSelectVideo(video)}
                  >
                    {analyzing && isSelected
                      ? "분석 진행 중..."
                      : isSelected
                        ? "이 영상 다시 분석"
                        : "이 영상 분석하기"}
                  </button>
                  <a
                    href={video.url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-secondary"
                  >
                    원본
                  </a>
                </div>
              </div>
            </article>
          );
        })}
      </div>
      )}
    </section>
  );
}
