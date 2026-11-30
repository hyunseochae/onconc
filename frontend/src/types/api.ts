// backend/schemas/*.py와 1:1 대응하는 TypeScript 타입 정의

export type VideoFormat = "shorts" | "longform" | "all";

export interface TotalTrendRequest {
  category: string;
  video_format?: VideoFormat;
  benchmark_creator?: string | null;
  user_topic?: string | null;
  max_trends?: number;
}

export interface TrendEvidence {
  source_type: "youtube_recent" | "youtube_popular" | "google_news" | "google_trends";
  title: string;
  url?: string | null;
  metric?: string | null;
}

export interface TrendTopicItem {
  trend_id: string;
  keyword: string;
  search_query: string;
  category_fit: string;
  summary: string;
  suggested_angle: string;
  source_signals: string[];
  evidences?: TrendEvidence[];
  heat_score: number;
}

export interface TotalTrendResponse {
  category: string;
  user_topic?: string | null;
  overall_trend_brief: string;
  trends: TrendTopicItem[];
  is_mock: boolean;
  message?: string | null;
}

export interface RecommendRequest {
  category?: string | null;
  video_format?: VideoFormat;
  benchmark_creator?: string | null;
  user_topic?: string | null;
  selected_trend?: string | null;
  search_query?: string | null;
  max_results?: number;
}

export interface VideoCandidate {
  video_id: string;
  url: string;
  title: string;
  channel_name: string;
  thumbnail_url?: string | null;
  published_at?: string | null;
  view_count?: number | null;
  like_count?: number | null;
  comment_count?: number | null;
  channel_subscriber_count?: number | null;
  outlier_ratio?: number | null;
  like_rate?: number | null;
  quality_score?: number | null;
  duration_seconds?: number | null;
  reason: string;
  trend_keywords: string[];
}

export interface RecommendResponse {
  category: string;
  video_format?: VideoFormat;
  benchmark_creator?: string | null;
  user_topic?: string | null;
  mode: "trending" | "creator";
  is_mock: boolean;
  search_query_used?: string | null;
  message?: string | null;
  videos: VideoCandidate[];
}

export interface AnalyzeRequest {
  selected_video: VideoCandidate;
  category: string;
  benchmark_creator?: string | null;
  user_topic?: string | null;
}

export interface KeyframeMeta {
  frame_id: string;
  timestamp_sec: number;
  timestamp_label: string;
  scene_index: number;
  image_url: string;
  width?: number | null;
  height?: number | null;
}

export interface HookAnalysis {
  duration_sec: number;
  hook_type: string;
  summary: string;
  visual_elements: string[];
  retention_drivers: string[];
  keyframe_urls: string[];
}

export interface SectionBreakdown {
  section_title: string;
  start_sec: number;
  end_sec: number;
  timecode: string;
  narrative_summary: string;
  editing_style: string;
  visual_notes: string;
  keyframe_urls: string[];
}

export interface PotentialRiskHint {
  category: string;
  timestamp_sec?: number | null;
  timecode?: string | null;
  description: string;
  evidence_frame_url?: string | null;
  severity_hint: "low" | "medium" | "high";
}

export interface AnalysisReport {
  video_id: string;
  video_url: string;
  video_title: string;
  channel_name: string;
  view_count?: number | null;
  like_count?: number | null;
  comment_count?: number | null;
  analyzed_comment_count?: number;
  transcript_source: "youtube_transcript" | "whisper_stt" | "unavailable";
  transcript_summary: string;
  transcript_text: string;
  clean_script_lines?: string[];
  transcript_segments: TranscriptSegment[];
  target_audience: string;
  tone_and_manner: string;
  hook_analysis: HookAnalysis;
  sections: SectionBreakdown[];
  editing_patterns: string[];
  trend_relations: string[];
  success_factors: string[];
  audience_reaction_summary: string;
  potential_risk_hints: PotentialRiskHint[];
  keyframes: KeyframeMeta[];
  vlm_calls_used: number;
  vlm_calls_budget?: number;
}

export interface TranscriptSegment {
  start_sec: number;
  timecode: string;
  text: string;
}

export interface ScriptSection {
  section_title: string;
  timecode: string;
  purpose: string;
  narration: string;
  subtitle_text: string;
  reference_frame_url?: string | null;
  shooting_guide: string;
  editing_guide: string;
  benchmark_reference?: string | null;
}

export interface GeneratedScript {
  title_ideas: string[];
  thumbnail_copy: string;
  concept_summary: string;
  target_duration: string;
  applied_benchmark_points: string[];
  sections: ScriptSection[];
  cta_closing: string;
  is_mock: boolean;
}

export interface TitleIdeasRequest {
  category: string;
  user_topic: string;
  trend_keywords: string[];
  hook_type: string;
  hook_summary: string;
  success_factors: string[];
  trend_relations: string[];
}

export interface TitleIdeasResponse {
  title_ideas: string[];
  is_mock: boolean;
}

export type RiskCategory =
  | "뒷광고/표시광고"
  | "저작권"
  | "초상권/개인정보"
  | "혐오/비하/차별"
  | "허위/과장 정보"
  | "안전/위험행동"
  | "기타 논란";

export interface RiskItem {
  risk_id: string;
  category: RiskCategory;
  severity: "low" | "medium" | "high" | "critical";
  source: "original_video" | "generated_script" | "both";
  title: string;
  description: string;
  timecode?: string | null;
  script_excerpt?: string | null;
  evidence_frame_url?: string | null;
  policy_or_law_ref?: string | null;
}

export interface SimulatedComment {
  persona: string;
  comment: string;
  trigger_point: string;
  expected_sentiment: "critical" | "sarcastic" | "angry" | "skeptical";
}

export interface Mitigation {
  issue_ref: string;
  action_type:
    | "rewrite_script"
    | "add_disclaimer"
    | "blur_or_cut"
    | "fact_check"
    | "license_check"
    | "safety_warning";
  before_example?: string | null;
  after_example?: string | null;
  guidance: string;
}

export interface RiskReport {
  overall_risk_score: number;
  risk_level: "safe" | "caution" | "warning" | "danger";
  summary: string;
  risk_items: RiskItem[];
  simulated_comments: SimulatedComment[];
  mitigations: Mitigation[];
  pre_upload_checklist: string[];
}

export interface AnalysisStatusEvent {
  job_id: string;
  step: "queued" | "analysis" | "source_output" | "risk" | "done";
  progress: number;
  message: string;
}
