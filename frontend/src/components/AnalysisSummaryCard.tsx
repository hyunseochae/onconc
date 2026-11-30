"use client";

import type { AnalysisReport, VideoCandidate } from "@/types/api";

interface AnalysisSummaryCardProps {
  report: AnalysisReport;
  selectedVideo: VideoCandidate | null;
  category: string;
  userTopic?: string | null;
}

function count(value?: number | null): string {
  return value == null ? "확인 불가" : new Intl.NumberFormat("ko-KR").format(value);
}

export function AnalysisSummaryCard({
  report,
  selectedVideo,
  category,
  userTopic,
}: AnalysisSummaryCardProps) {
  const keywordList = Array.from(
    new Set(
      [
        ...(selectedVideo?.trend_keywords || []),
        category,
        ...(userTopic ? userTopic.split(/[·,]/).map((part) => part.trim()) : []),
      ].filter(Boolean),
    ),
  ).slice(0, 3);

  return (
    <section className="card">
      <div className="card-title">
        <div>
          <h2>최종 리포트</h2>
          <p className="muted">핵심 수치와 분석 인사이트, 시청자 반응을 상단에서 한눈에 확인합니다.</p>
        </div>
        <span className="badge badge-neutral">원본 영상 분석</span>
      </div>

      <dl className="final-meta">
        <div>
          <dt>카테고리 · 세부 주제</dt>
          <dd>
            {category}
            {userTopic ? ` · ${userTopic}` : ""}
          </dd>
        </div>
        <div>
          <dt>분석 영상</dt>
          <dd>{report.video_title}</dd>
        </div>
        <div>
          <dt>크리에이터</dt>
          <dd>{report.channel_name || "확인 불가"}</dd>
        </div>
      </dl>

      <div className="report-metrics">
        <article>
          <span>조회수</span>
          <strong>{count(report.view_count ?? selectedVideo?.view_count)}</strong>
        </article>
        <article>
          <span>좋아요</span>
          <strong>{count(report.like_count ?? selectedVideo?.like_count)}</strong>
        </article>
        <article>
          <span>댓글</span>
          <strong>{count(report.comment_count ?? selectedVideo?.comment_count)}</strong>
        </article>
        <article>
          <span>영상 길이</span>
          <strong>
            {selectedVideo?.duration_seconds
              ? `${Math.floor(selectedVideo.duration_seconds / 60)}분 ${selectedVideo.duration_seconds % 60}초`
              : "확인 불가"}
          </strong>
        </article>
      </div>
      <p className="metric-source-note">
        수치는 YouTube Data API v3에서 확인된 공개 통계만 표시합니다. (작성자가 비공개 설정한 경우 확인 불가)
      </p>

      <div className="final-insights" style={{ marginBottom: 0 }}>
        <article className="final-insight">
          <span>연관 키워드</span>
          <div className="report-keywords">
            {keywordList.length ? (
              keywordList.map((word) => <b key={word}>#{word}</b>)
            ) : (
              <em>분석 키워드 없음</em>
            )}
          </div>
          {report.trend_relations.slice(0, 2).map((item, i) => (
            <p key={i}>{item}</p>
          ))}
        </article>
        <article className="final-insight">
          <span>성공 요인</span>
          <h3>{report.hook_analysis.hook_type}</h3>
          <p>{report.hook_analysis.summary}</p>
          <ul>
            {report.success_factors.slice(0, 3).map((factor, i) => (
              <li key={i}>{factor}</li>
            ))}
          </ul>
        </article>
        <article className="final-insight">
          <span>시청자 반응</span>
          <h3>
            {report.analyzed_comment_count
              ? `좋아요 상위 ${report.analyzed_comment_count}개 댓글 요약`
              : "댓글·참여 신호"}
          </h3>
          <p>{report.audience_reaction_summary || "댓글 반응 데이터 확인 불가"}</p>
        </article>
      </div>
    </section>
  );
}
