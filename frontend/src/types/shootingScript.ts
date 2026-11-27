// backend/schemas/shooting_script.py 요청 스키마와 1:1 대응
import type { RiskReport } from "@/types/api";

export interface StoryboardSceneInput {
  scene_no: number;
  time_range: string;
  source_timecode: string;
  section_title: string;
  original_analysis: string;
  filming_reference: string;
  original_utterance: string;
  keyframe_url?: string | null;
  keyframe_label?: string | null;
}

export interface ShootingScriptRequest {
  category: string;
  user_topic?: string | null;
  video_title: string;
  channel_name?: string | null;
  video_url?: string | null;
  target_length_sec: number;
  hook_type: string;
  hook_summary: string;
  success_factors: string[];
  tone_and_manner?: string | null;
  target_audience?: string | null;
  scenes: StoryboardSceneInput[];
  risk_report?: RiskReport | null;
}
