"""fetch_transcript_tool, extract_keyframes_tool, fetch_top_comments_tool 툴 래퍼.

Pass-by-Reference 원칙: 이미지 바이너리나 Base64를 절대 반환하지 않고 경량 JSON과 image_url만 반환합니다.
"""

from __future__ import annotations

from typing import Any, Optional

from langchain_core.tools import tool

from backend.graph.config import config
from backend.services.media_pipeline import (
    MediaPipelineError,
    extract_keyframes,
    fetch_transcript,
)
from backend.services.storage import (
    extract_video_id,
    format_timestamp,
    load_json_cache,
    save_json_cache,
)
from backend.services.stt_service import STTServiceError
from backend.services.youtube_api import YouTubeAPIError, fetch_top_comments


@tool
def fetch_transcript_tool(video_url: str) -> dict[str, Any]:
    """YouTube 영상의 자막을 우선 추출하고, 자막이 없을 때만 Whisper STT로 발화를 추출합니다."""
    try:
        result = fetch_transcript(video_url)
        segments = result.get("segments", [])
        # 긴 영상도 시작~중반~종료까지 전체 구간이 빠지지 않도록 균등 샘플링
        if len(segments) > 240:
            step = (len(segments) - 1) / 239.0
            sampled_segments = [segments[int(round(i * step))] for i in range(240)]
        else:
            sampled_segments = segments

        compact_segments = [
            {
                "time": format_timestamp(seg["start"]),
                "start": seg["start"],
                "text": seg["text"],
            }
            for seg in sampled_segments
        ]
        full_text = str(result.get("full_text", ""))
        if len(full_text) > 15000:
            # 초반 5500자 + 중반 4500자 + 후반/결말 5000자로 장편 전체 흐름 유지
            mid_pos = len(full_text) // 2
            transcript_preview = (
                full_text[:5500]
                + "\n...[중간 구간]...\n"
                + full_text[max(5500, mid_pos - 2250) : mid_pos + 2250]
                + "\n...[후반·결말 구간]...\n"
                + full_text[-5000:]
            )
        else:
            transcript_preview = full_text

        return {
            "ok": True,
            "video_id": result["video_id"],
            "source": result["source"],
            "cached": result.get("cached", False),
            "segment_count": len(segments),
            "segments": compact_segments,
            "transcript_preview": transcript_preview,
            "full_text": full_text,
            "truncated": len(full_text) > 15000,
        }
    except (ValueError, MediaPipelineError, STTServiceError) as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "자막 추출 및 STT에 실패했습니다. 키프레임 시각 분석과 제목/댓글 정보로 분석을 이어가세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"자막 추출 중 예기치 않은 오류: {exc}",
            "hint": "자막 없이 키프레임 및 댓글 기반으로 분석을 진행하세요.",
        }


@tool
def extract_keyframes_tool(video_url: str, max_keyframes: Optional[int] = None) -> dict[str, Any]:
    """영상을 저해상도로 처리해 영상 길이에 비례한 초고밀도 키프레임을 추출하고, 경량 메타데이터(image_url + 타임스탬프)만 반환합니다."""
    try:
        capped = max(4, min(max_keyframes, config.max_keyframes)) if max_keyframes is not None else None
        result = extract_keyframes(video_url, max_keyframes=capped)
        return {
            "ok": True,
            "video_id": result["video_id"],
            "video_title": result.get("video_title", ""),
            "duration_sec": result.get("duration_sec", 0.0),
            "cached": result.get("cached", False),
            "keyframe_count": result["keyframe_count"],
            "keyframes": result["keyframes"],
        }
    except (ValueError, MediaPipelineError) as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "키프레임 추출에 실패했습니다. 자막과 댓글 정보만으로 분석 리포트를 작성하세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"키프레임 추출 중 예기치 않은 오류: {exc}",
            "hint": "키프레임 없이 자막 중심으로 분석을 계속 진행하세요.",
        }


COMMENTS_CACHE_VERSION = 2


@tool
def fetch_top_comments_tool(video_url: str, max_results: int = 30) -> dict[str, Any]:
    """YouTube 영상의 좋아요 상위 댓글(기본 30개)을 수집해 시청자 반응·칭찬/비판 포인트를 파악합니다."""
    try:
        video_id = extract_video_id(video_url)
        target = max(1, min(max_results, max(config.max_top_comments, 30)))
        cached = load_json_cache(video_id, "comments.json")
        if (
            cached
            and cached.get("cache_version") == COMMENTS_CACHE_VERSION
            and "comments" in cached
            and len(cached["comments"]) >= min(target, cached.get("requested_count", target))
        ):
            sliced = cached["comments"][:target]
            return {
                "ok": True,
                "video_id": video_id,
                "cached": True,
                "count": len(sliced),
                "comments": sliced,
            }

        comments = fetch_top_comments(
            video_id=video_id,
            max_results=target,
        )
        save_json_cache(
            video_id,
            "comments.json",
            {
                "cache_version": COMMENTS_CACHE_VERSION,
                "video_id": video_id,
                "sorted_by": "like_count_desc",
                "requested_count": target,
                "comments": comments,
            },
        )
        return {
            "ok": True,
            "video_id": video_id,
            "cached": False,
            "count": len(comments),
            "comments": comments,
        }
    except (ValueError, YouTubeAPIError) as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "댓글 수집이 불가능합니다. 자막과 시각 분석 결과만으로 시청자 반응 항목을 추정하거나 비워두세요.",
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"댓글 수집 중 예기치 않은 오류: {exc}",
            "hint": "댓글 없이 분석을 계속 진행하세요.",
        }
