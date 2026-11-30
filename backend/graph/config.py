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

    llm_model: str = "gpt-6-luna"
    pro_llm_model: str = "gpt-6-luna"
    vlm_model: str = "gpt-6-luna"
    stt_model: str = "whisper-1"

    recursion_limit: int = 25
    max_video_duration_sec: int = 3600  # 60분까지 지원
    max_keyframes: int = 180
    keyframe_max_width: int = 768

    # 초고밀도 적응형 VLM 병렬 예산: 1회 최대 15장(detail="low"), 영상 길이에 따라 최대 12회(최대 180장 전량 분석)
    max_vlm_calls: int = 12
    max_vlm_images_per_call: int = 15
    vlm_image_detail: str = "low"

    max_concurrent_jobs: int = 2
    max_top_comments: int = 30

    @property
    def has_openai_key(self) -> bool:
        return bool(self.openai_api_key and not self.openai_api_key.startswith("your_"))

    @property
    def has_youtube_key(self) -> bool:
        return bool(self.youtube_api_key and not self.youtube_api_key.startswith("your_"))


def is_reasoning_family_model(model: str) -> bool:
    """custom temperature를 거부하거나 max_completion_tokens가 필요한 최신 모델 계열인지 판별합니다."""
    m = (model or "").strip().lower()
    return m.startswith(("gpt-6", "o1", "o3", "o4")) or m in {"gpt-5", "gpt-5-mini", "gpt-5-nano"}


def uses_max_completion_tokens(model: str) -> bool:
    """OpenAI Chat Completions API에서 max_tokens 대신 max_completion_tokens를 쓰는 모델인지 판별합니다."""
    m = (model or "").strip().lower()
    return m.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4"))


def build_chat_openai_kwargs(
    model: str,
    *,
    api_key: Optional[str],
    temperature: float = 0.2,
    max_tokens: int = 1400,
) -> dict[str, object]:
    """LangChain ChatOpenAI 초기화 인자를 모델 계열(gpt-4/5/6)에 맞춰 안전하게 구성합니다."""
    kwargs: dict[str, object] = {
        "model": model,
        "api_key": api_key,
    }
    if is_reasoning_family_model(model):
        # 추론 모델(gpt-6-luna 등)은 max_completion_tokens 안에 내부 추론 토큰까지 포함되므로
        # JSON 잘림(fallback 전환)을 막기 위해 충분한 출력 버퍼를 확보합니다.
        kwargs["max_tokens"] = max(max_tokens * 4, 8192)
    else:
        kwargs["temperature"] = temperature
        kwargs["max_tokens"] = max_tokens
    return kwargs


def load_config() -> GraphConfig:
    """환경 변수에서 GraphConfig 인스턴스를 로드합니다."""
    fast_llm = os.getenv("ONCONC_LLM_MODEL", "gpt-6-luna")
    return GraphConfig(
        openai_api_key=os.getenv("OPENAI_API_KEY"),
        youtube_api_key=os.getenv("YOUTUBE_API_KEY"),
        llm_model=fast_llm,
        pro_llm_model=os.getenv("ONCONC_PRO_LLM_MODEL", "gpt-6-luna"),
        vlm_model=os.getenv("ONCONC_VLM_MODEL", "gpt-6-luna"),
        stt_model=os.getenv("ONCONC_STT_MODEL", "whisper-1"),
        recursion_limit=int(os.getenv("ONCONC_RECURSION_LIMIT", "25")),
        max_video_duration_sec=int(os.getenv("ONCONC_MAX_VIDEO_DURATION_SEC", "3600")),
        max_keyframes=int(os.getenv("ONCONC_MAX_KEYFRAMES", "180")),
        keyframe_max_width=int(os.getenv("ONCONC_KEYFRAME_MAX_WIDTH", "768")),
        max_vlm_calls=min(int(os.getenv("ONCONC_MAX_VLM_CALLS", "12")), 12),
        max_vlm_images_per_call=min(int(os.getenv("ONCONC_MAX_VLM_IMAGES_PER_CALL", "15")), 20),
        max_concurrent_jobs=int(os.getenv("ONCONC_MAX_CONCURRENT_JOBS", "2")),
        max_top_comments=int(os.getenv("ONCONC_MAX_TOP_COMMENTS", "30")),
    )


config = load_config()
