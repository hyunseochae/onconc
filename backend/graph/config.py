"""LLM/VLM 모델명, recursion_limit, 최대 영상 길이, 최대 키프레임 수 설정."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class GraphConfig:
    """백엔드 에이전트 및 미디어 파이프라인 공통 설정."""

    openai_api_key: Optional[str] = None
    youtube_api_key: Optional[str] = None

    llm_model: str = "gpt-4o-mini"
    vlm_model: str = "gpt-4o-mini"
    stt_model: str = "whisper-1"

    recursion_limit: int = 25
    max_video_duration_sec: int = 3600  # 60분까지 지원
    max_keyframes: int = 24
    keyframe_max_width: int = 768

    # 아키텍처 필수 제약 조건: VLM 최대 2회, 1회당 최대 10장, detail="low"
    max_vlm_calls: int = 2
    max_vlm_images_per_call: int = 10
    vlm_image_detail: str = "low"

    max_concurrent_jobs: int = 2
    max_top_comments: int = 20

    @property
    def has_openai_key(self) -> bool:
        return bool(self.openai_api_key and not self.openai_api_key.startswith("your_"))

    @property
    def has_youtube_key(self) -> bool:
        return bool(self.youtube_api_key and not self.youtube_api_key.startswith("your_"))


def load_config() -> GraphConfig:
    """환경 변수에서 GraphConfig 인스턴스를 로드합니다."""
    return GraphConfig(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        youtube_api_key=os.getenv("YOUTUBE_API_KEY"),
        llm_model=os.getenv("ONCONC_LLM_MODEL", "gpt-4o-mini"),
        vlm_model=os.getenv("ONCONC_VLM_MODEL", "gpt-4o-mini"),
        stt_model=os.getenv("ONCONC_STT_MODEL", "whisper-1"),
        recursion_limit=int(os.getenv("ONCONC_RECURSION_LIMIT", "25")),
        max_video_duration_sec=int(os.getenv("ONCONC_MAX_VIDEO_DURATION_SEC", "3600")),
        max_keyframes=int(os.getenv("ONCONC_MAX_KEYFRAMES", "24")),
        keyframe_max_width=int(os.getenv("ONCONC_KEYFRAME_MAX_WIDTH", "768")),
        max_vlm_calls=min(int(os.getenv("ONCONC_MAX_VLM_CALLS", "2")), 2),
        max_vlm_images_per_call=min(int(os.getenv("ONCONC_MAX_VLM_IMAGES_PER_CALL", "10")), 10),
        max_concurrent_jobs=int(os.getenv("ONCONC_MAX_CONCURRENT_JOBS", "2")),
        max_top_comments=int(os.getenv("ONCONC_MAX_TOP_COMMENTS", "20")),
    )


config = load_config()
