"""Shooting Script Agent: 스토리보드 장면 + 나락감지 결과 → 촬영 대본(행동강령·멘트·화면 자막).

- 모델: ONCONC_SHOOTING_SCRIPT_MODEL (기본 gpt-6-luna). 실패 시 ONCONC_LLM_MODEL로 1회 재시도.
- 키 미설정 / LLM 실패 시 장면 데이터 기반 결정론적 대본으로 fallback (is_mock=True).
- 이미지·타임코드는 LLM이 만들지 않고 입력 장면에서 scene_no 기준으로 다시 병합합니다.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from backend.agents.shooting_script.prompts import (
    SHOOTING_SCRIPT_SYSTEM_PROMPT,
    SHOOTING_SCRIPT_USER_PROMPT_TEMPLATE,
)
from backend.graph.config import config
from backend.schemas.shooting_script import (
    ShootingScene,
    ShootingScript,
    ShootingScriptDraft,
    ShootingScriptRequest,
    ShootingScriptScene,
    StoryboardSceneInput,
)

logger = logging.getLogger(__name__)

DEFAULT_SHOOTING_SCRIPT_MODEL = "gpt-6-luna"


def get_shooting_script_model() -> str:
    """config.py를 건드리지 않고 이 에이전트 전용 모델명을 환경 변수에서 읽습니다."""
    return os.getenv("ONCONC_SHOOTING_SCRIPT_MODEL", DEFAULT_SHOOTING_SCRIPT_MODEL).strip() or DEFAULT_SHOOTING_SCRIPT_MODEL


def _compact_risk(request: ShootingScriptRequest) -> dict[str, Any] | str:
    risk = request.risk_report
    if risk is None:
        return "나락감지 결과 없음 (일반적인 표현 주의만 적용)"
    return {
        "risk_level": risk.risk_level,
        "overall_risk_score": risk.overall_risk_score,
        "summary": risk.summary,
        "risk_items": [
            {
                "category": item.category,
                "severity": item.severity,
                "title": item.title,
                "description": item.description,
                "timecode": item.timecode,
                "excerpt": item.script_excerpt,
            }
            for item in risk.risk_items
        ],
        "mitigations": [
            {
                "issue_ref": m.issue_ref,
                "guidance": m.guidance,
                "before": m.before_example,
                "after": m.after_example,
            }
            for m in risk.mitigations
        ],
        "expected_bad_comments": [
            {"comment": c.comment, "trigger": c.trigger_point} for c in risk.simulated_comments[:5]
        ],
        "pre_upload_checklist": risk.pre_upload_checklist,
    }


def _build_user_prompt(request: ShootingScriptRequest) -> str:
    scenes = [
        {
            "scene_no": s.scene_no,
            "time_range": s.time_range,
            "source_timecode": s.source_timecode,
            "section_title": s.section_title,
            "original_analysis": s.original_analysis,
            "filming_reference": s.filming_reference,
            "original_utterance": s.original_utterance[:400],
        }
        for s in request.scenes
    ]
    return SHOOTING_SCRIPT_USER_PROMPT_TEMPLATE.format(
        category=request.category,
        user_topic=request.user_topic or "미지정",
        target_length_sec=request.target_length_sec,
        scene_count=len(request.scenes),
        video_title=request.video_title or "확인 불가",
        hook_type=request.hook_type or "확인 불가",
        hook_summary=request.hook_summary or "확인 불가",
        success_factors=", ".join(request.success_factors[:5]) or "확인 불가",
        tone_and_manner=request.tone_and_manner or "확인 불가",
        target_audience=request.target_audience or "확인 불가",
        scenes_json=json.dumps(scenes, ensure_ascii=False, indent=2),
        risk_json=json.dumps(_compact_risk(request), ensure_ascii=False, indent=2),
    )


def _invoke_llm(model: str, request: ShootingScriptRequest) -> ShootingScriptDraft:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        model=model,
        api_key=config.openai_api_key,
        timeout=90,
        max_retries=1,
    ).with_structured_output(ShootingScriptDraft)
    result = llm.invoke(
        [
            SystemMessage(content=SHOOTING_SCRIPT_SYSTEM_PROMPT),
            HumanMessage(content=_build_user_prompt(request)),
        ]
    )
    if not isinstance(result, ShootingScriptDraft) or not result.scenes:
        raise ValueError("LLM이 유효한 ShootingScriptDraft를 반환하지 않았습니다.")
    return result


def _fallback_scene(scene: StoryboardSceneInput, category: str) -> ShootingScene:
    reference = scene.filming_reference or "핵심 대상이 잘 보이도록 정면 또는 클로즈업으로 촬영"
    utterance = scene.original_utterance.strip()
    narration = (
        f"{scene.section_title or category} 구간입니다. 원본처럼 핵심을 먼저 짧게 말하고 이유를 덧붙이세요."
        if not utterance
        else f"(원본 화법 참고) {utterance[:80]}{'…' if len(utterance) > 80 else ''} → 내 주제에 맞게 바꿔 말하기"
    )
    return ShootingScene(
        scene_no=scene.scene_no,
        action_guide=[reference[:60]],
        narration=narration,
        caption=(scene.section_title or category)[:20],
        risk_note=None,
    )


def _fallback_draft(request: ShootingScriptRequest) -> ShootingScriptDraft:
    risk = request.risk_report
    avoid = [m.before_example for m in (risk.mitigations if risk else []) if m.before_example][:5]
    checklist = list(risk.pre_upload_checklist[:5]) if risk else []
    if not checklist:
        checklist = ["음원·폰트 라이선스 확인", "타인 얼굴·상표 노출 여부 확인", "협찬 시 '유료 광고 포함' 고지"]
    topic = request.user_topic or request.category
    return ShootingScriptDraft(
        title=f"{topic} 촬영 대본"[:30],
        concept_summary=f"원본 영상의 '{request.hook_type or '핵심 훅'}' 구성을 참고해 {topic}을(를) {request.target_length_sec}초로 재구성합니다.",
        scenes=[_fallback_scene(s, request.category) for s in request.scenes],
        avoid_expressions=avoid or ["근거 없는 '최고/무조건' 단정 표현", "타 브랜드·인물 비하 표현"],
        pre_shoot_checklist=checklist,
    )


def _merge(request: ShootingScriptRequest, draft: ShootingScriptDraft, model_used: Optional[str], is_mock: bool) -> ShootingScript:
    generated = {s.scene_no: s for s in draft.scenes}
    merged: list[ShootingScriptScene] = []
    for scene in request.scenes:
        gen = generated.get(scene.scene_no) or _fallback_scene(scene, request.category)
        merged.append(
            ShootingScriptScene(
                scene_no=scene.scene_no,
                time_range=scene.time_range,
                source_timecode=scene.source_timecode,
                section_title=scene.section_title,
                keyframe_url=scene.keyframe_url,
                keyframe_label=scene.keyframe_label,
                action_guide=[a for a in gen.action_guide if a.strip()][:3],
                narration=gen.narration,
                caption=gen.caption,
                risk_note=gen.risk_note or None,
            )
        )
    return ShootingScript(
        title=draft.title,
        concept_summary=draft.concept_summary,
        category=request.category,
        user_topic=request.user_topic,
        video_title=request.video_title,
        channel_name=request.channel_name,
        target_length_sec=request.target_length_sec,
        risk_level=request.risk_report.risk_level if request.risk_report else None,
        scenes=merged,
        avoid_expressions=draft.avoid_expressions,
        pre_shoot_checklist=draft.pre_shoot_checklist,
        model_used=model_used,
        is_mock=is_mock,
    )


def run_shooting_script_agent(request: ShootingScriptRequest) -> ShootingScript:
    """촬영 대본 생성 진입점 (동기 함수 — 라우트에서 asyncio.to_thread로 호출)."""
    if config.has_openai_key:
        primary = get_shooting_script_model()
        candidates = [primary] + ([config.llm_model] if config.llm_model != primary else [])
        for model in candidates:
            try:
                draft = _invoke_llm(model, request)
                return _merge(request, draft, model_used=model, is_mock=False)
            except Exception as exc:  # noqa: BLE001 - 원인을 로그로 남기고 다음 후보로 진행
                logger.warning("Shooting Script LLM 실패 (model=%s): %s", model, exc)
    else:
        logger.info("OPENAI_API_KEY 미설정: Shooting Script fallback 대본을 생성합니다.")

    return _merge(request, _fallback_draft(request), model_used=None, is_mock=True)
