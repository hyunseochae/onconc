"""선별 키프레임 base64 인코딩 + detail="low" 멀티모달 호출."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from backend.graph.config import config
from backend.services.storage import frame_url_to_path


class VLMServiceError(RuntimeError):
    """VLM 시각 분석 실패 예외."""


def _encode_image_base64(image_path: Path) -> str:
    raw = image_path.read_bytes()
    return base64.b64encode(raw).decode("ascii")


def analyze_keyframes_with_vlm(
    keyframes: list[dict[str, Any]],
    focus_question: str,
    segment_label: str = "",
) -> dict[str, Any]:
    """선별된 키프레임(최대 10장)만 base64로 인코딩해 detail='low'로 VLM 분석합니다."""
    if not keyframes:
        raise VLMServiceError("분석할 키프레임이 비어 있습니다.")

    # 필수 제약 조건: 1회 호출당 최대 10장 제한
    capped_frames = keyframes[: config.max_vlm_images_per_call]

    resolved_frames: list[tuple[dict[str, Any], Path]] = []
    for kf in capped_frames:
        img_path = frame_url_to_path(str(kf.get("image_url", "")))
        if img_path is not None:
            resolved_frames.append((kf, img_path))

    if not resolved_frames:
        raise VLMServiceError("유효한 로컬 키프레임 이미지 파일을 찾을 수 없습니다.")

    if not config.has_openai_key:
        raise VLMServiceError("OPENAI_API_KEY가 설정되어 있지 않아 VLM 분석을 실행할 수 없습니다.")

    content_blocks: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                f"당신은 유튜브 콘텐츠 연출 및 리스크 분석 전문가입니다.\n"
                f"대상 구간: {segment_label or '선별 구간'}\n"
                f"분석 요청: {focus_question}\n\n"
                "각 키프레임의 자막/텍스트 오버레이, 편집 스타일(컷 전환·구도), "
                "제품/브랜드 노출(뒷광고 의심), 타인 얼굴·상표·저작권 요소, 위험 행동 여부를 "
                "핵심만 5~7줄의 간결한 한국어 불릿으로 정리하세요. 불필요한 서론은 생략하세요."
            ),
        }
    ]

    analyzed_urls: list[str] = []
    for kf, img_path in resolved_frames:
        b64 = _encode_image_base64(img_path)
        ts_label = kf.get("timestamp_label") or f"{kf.get('timestamp_sec', 0)}s"
        analyzed_urls.append(str(kf.get("image_url")))
        content_blocks.append(
            {
                "type": "text",
                "text": f"[{kf.get('frame_id', 'frame')} | {ts_label} | {kf.get('image_url')}]",
            }
        )
        content_blocks.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{b64}",
                    "detail": config.vlm_image_detail,  # 항상 "low"
                },
            }
        )

    try:
        from openai import OpenAI
        from backend.graph.config import is_reasoning_family_model, uses_max_completion_tokens

        client = OpenAI(api_key=config.openai_api_key, timeout=45.0)
        candidate_models = [config.vlm_model]
        if config.llm_model != config.vlm_model:
            candidate_models.append(config.llm_model)

        last_exc: Optional[Exception] = None
        analysis_text = ""
        for model_name in candidate_models:
            try:
                req_kwargs: dict[str, Any] = {
                    "model": model_name,
                    "messages": [{"role": "user", "content": content_blocks}],
                }
                if uses_max_completion_tokens(model_name):
                    req_kwargs["max_completion_tokens"] = 2800 if is_reasoning_family_model(model_name) else 600
                else:
                    req_kwargs["max_tokens"] = 450
                if not is_reasoning_family_model(model_name):
                    req_kwargs["temperature"] = 0.2
                response = client.chat.completions.create(**req_kwargs)
                analysis_text = (response.choices[0].message.content or "").strip()
                if analysis_text:
                    break
            except Exception as model_exc:  # noqa: BLE001
                last_exc = model_exc
                continue

        if not analysis_text and last_exc is not None:
            raise last_exc

        return {
            "segment_label": segment_label,
            "analyzed_count": len(resolved_frames),
            "analyzed_frame_urls": analyzed_urls,
            "detail": config.vlm_image_detail,
            "visual_analysis": analysis_text,
        }
    except Exception as exc:
        raise VLMServiceError(f"VLM 호출 실패: {exc}") from exc
