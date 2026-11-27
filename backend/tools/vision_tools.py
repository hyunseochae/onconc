"""analyze_visual_segments_tool (구간 지정 VLM 호출) 툴 래퍼.

필수 제약 조건:
- detail="low" 고정
- 영상당 최대 2회 호출 제한
- 1회 호출당 최대 10장 제한
"""

from __future__ import annotations

from contextvars import ContextVar
import threading
from typing import Any, Optional

from langchain_core.tools import tool

from backend.graph.config import config
from backend.services.storage import extract_video_id, load_json_cache
from backend.services.vlm_service import VLMServiceError, analyze_keyframes_with_vlm

# 분석 세션(영상 1건 실행 단위)별 스레드 안전 VLM 호출 횟수 추적기
_vlm_budget_lock = threading.Lock()
_vlm_call_counter: ContextVar[dict[str, int] | None] = ContextVar(
    "onconc_vlm_call_counter",
    default=None,
)


def reset_vlm_budget() -> dict[str, int]:
    """새 분석 작업 시작 시 영상별 VLM 호출 예산을 초기화합니다."""
    counter: dict[str, int] = {}
    _vlm_call_counter.set(counter)
    return counter


def get_vlm_calls_used(video_id: str) -> int:
    counter = _vlm_call_counter.get()
    if not counter:
        return 0
    with _vlm_budget_lock:
        return counter.get(video_id, 0)


def _reserve_vlm_slot(video_id: str) -> tuple[bool, int]:
    """병렬 호출 시에도 영상당 최대 VLM 호출 수(2회)를 원자적으로 예약합니다."""
    counter = _vlm_call_counter.get()
    if counter is None:
        counter = {}
        _vlm_call_counter.set(counter)
    with _vlm_budget_lock:
        used = counter.get(video_id, 0)
        if used >= config.max_vlm_calls:
            return False, used
        counter[video_id] = used + 1
        return True, counter[video_id]


def _release_vlm_slot(video_id: str) -> None:
    counter = _vlm_call_counter.get()
    if counter is None:
        return
    with _vlm_budget_lock:
        counter[video_id] = max(0, counter.get(video_id, 0) - 1)


@tool
def analyze_visual_segments_tool(
    video_id_or_url: str,
    start_sec: float,
    end_sec: float,
    focus_question: str,
    frame_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    """추출된 키프레임 중 지정된 시간 구간(또는 frame_ids)만 선별해 VLM으로 시각 분석합니다.

    주의: 영상당 최대 2회, 1회 호출당 최대 10장까지만 호출할 수 있습니다.
    """
    try:
        video_id = extract_video_id(video_id_or_url)
    except ValueError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "hint": "유효한 video_id 또는 YouTube URL을 전달하세요.",
        }

    allowed, reserved_count = _reserve_vlm_slot(video_id)
    if not allowed:
        return {
            "ok": False,
            "error": f"VLM 호출 예산 초과 (영상당 최대 {config.max_vlm_calls}회 제한, 현재 {reserved_count}회 사용).",
            "hint": "더 이상 VLM을 호출하지 말고 이미 수집한 자막·시각 분석 결과로 최종 AnalysisReport를 작성하세요.",
        }

    kf_cache = load_json_cache(video_id, "keyframes.json")
    if not kf_cache or not kf_cache.get("keyframes"):
        _release_vlm_slot(video_id)
        return {
            "ok": False,
            "error": "추출된 키프레임 캐시(keyframes.json)가 없습니다.",
            "hint": "먼저 extract_keyframes_tool을 호출해 키프레임을 추출하세요.",
        }

    all_frames: list[dict[str, Any]] = kf_cache["keyframes"]
    if frame_ids:
        id_set = set(frame_ids)
        selected = [kf for kf in all_frames if kf.get("frame_id") in id_set]
    else:
        selected = [
            kf
            for kf in all_frames
            if start_sec <= float(kf.get("timestamp_sec", -1.0)) <= end_sec
        ]

    if not selected:
        midpoint = (start_sec + end_sec) / 2.0
        selected = sorted(
            all_frames,
            key=lambda kf: abs(float(kf.get("timestamp_sec", 0.0)) - midpoint),
        )[:4]

    # 1회 호출당 최대 10장 균등 선별
    max_per_call = config.max_vlm_images_per_call
    if len(selected) > max_per_call:
        step = len(selected) / max_per_call
        selected = [selected[min(len(selected) - 1, int(i * step))] for i in range(max_per_call)]

    try:
        segment_label = f"{start_sec:.1f}s ~ {end_sec:.1f}s"
        result = analyze_keyframes_with_vlm(
            keyframes=selected,
            focus_question=focus_question,
            segment_label=segment_label,
        )
        return {
            "ok": True,
            "video_id": video_id,
            "vlm_calls_used": reserved_count,
            "vlm_calls_remaining": max(0, config.max_vlm_calls - reserved_count),
            **result,
        }
    except VLMServiceError as exc:
        _release_vlm_slot(video_id)
        return {
            "ok": False,
            "error": str(exc),
            "hint": "VLM 호출에 실패했습니다. 자막과 키프레임 메타데이터를 기반으로 분석을 마무리하세요.",
        }
    except Exception as exc:
        _release_vlm_slot(video_id)
        return {
            "ok": False,
            "error": f"시각 분석 중 예기치 않은 오류: {exc}",
            "hint": "추가 VLM 호출 없이 기존 데이터로 분석 리포트를 완성하세요.",
        }
