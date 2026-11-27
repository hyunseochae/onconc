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
        <h2>2~3단계. YouTube Trend Agent — 벤치마킹 레퍼런스 영상 선택</h2>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="badge badge-neutral">
            {recommendation.mode === "creator" ? "크리에이터 탐색" : "카테고리 급상승"}
          </span>
          {recommendation.is_mock && (
            <span className="badge badge-caution">Mock 데이터 모드</span>
          )}
        </div>
      </div>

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
                  {video.view_count ? ` · 조회수 ${formatViews(video.view_count)}` : ""}
                  {video.duration_seconds ? ` · ${formatDuration(video.duration_seconds)}` : ""}
                </div>
                <p style={{ fontSize: 13, color: "#dbe4ff", flex: 1 }}>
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
    </section>
  );
}
