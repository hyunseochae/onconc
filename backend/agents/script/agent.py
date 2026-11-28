"""6번 Script Agent: 영상 길이에 비례한 동적 씬 수(GeneratedScript + 비쥬얼 스토리보드) 생성.

[팀원 커스터마이징 가이드]
- LLM 체인 구조(예: 아웃라인 생성 -> 대사 폴리싱 2단계, Few-shot 예시 주입 등)를 자유롭게 수정하세요.
- `run_script_agent(analysis_report, category, user_topic, duration_seconds) -> GeneratedScript`
  시그니처만 유지하면 5번(Analysis) 및 7번(Risk)과 그대로 연동됩니다.
"""

from __future__ import annotations

import json
import re
from typing import Optional

from backend.agents.script.prompts import (
    SCRIPT_SYSTEM_PROMPT,
    SCRIPT_USER_PROMPT_TEMPLATE,
)
from backend.graph.config import config
from backend.schemas.analysis import AnalysisReport
from backend.schemas.script import GeneratedScript, ScriptSection
from backend.services.storage import format_timestamp

_TIMECODE_START_RE = re.compile(r"(?:(\d{1,2}):)?(\d{1,2}):(\d{2})")


def infer_video_duration_seconds(
    analysis_report: AnalysisReport,
    duration_seconds: Optional[float] = None,
) -> float:
    """선택 영상 메타데이터, 키프레임, 분석 구간 중 가장 신뢰할 수 있는 전체 길이(초)를 계산합니다."""
    candidates: list[float] = []
    if duration_seconds and duration_seconds > 0:
        candidates.append(float(duration_seconds))
    if analysis_report.keyframes:
        candidates.append(max(kf.timestamp_sec for kf in analysis_report.keyframes) + 1.0)
    if analysis_report.sections:
        candidates.append(max(sec.end_sec for sec in analysis_report.sections))
    return max(candidates) if candidates else 180.0


def compute_storyboard_scene_plan(duration_sec: float) -> dict[str, object]:
    """영상 길이에 따라 스토리보드 씬 개수(min~max)와 목표 러닝타임 라벨을 동적으로 산정합니다."""
    sec = max(15.0, float(duration_sec))

    if sec <= 65:
        min_scenes, max_scenes, default_scenes = 4, 5, 4
        target_label = f"약 {int(round(sec))}초 (쇼츠)"
    elif sec <= 180:
        min_scenes, max_scenes, default_scenes = 6, 7, 6
        target_label = f"약 {max(1, int(round(sec / 60)))}~3분"
    elif sec <= 420:
        min_scenes, max_scenes, default_scenes = 8, 10, 8
        target_label = f"약 {int(round(sec / 60))}분"
    elif sec <= 720:
        min_scenes, max_scenes, default_scenes = 10, 12, 11
        target_label = f"약 {int(round(sec / 60))}분"
    else:
        # 12분~20분 이상(예: 15분 영상) -> 12~16개 씬
        min_scenes, max_scenes, default_scenes = 12, 16, min(15, max(12, int(round(sec / 65))))
        target_label = f"약 {int(round(sec / 60))}분"

    return {
        "duration_sec": int(round(sec)),
        "duration_label": format_timestamp(sec),
        "target_duration": target_label,
        "min_scenes": min_scenes,
        "max_scenes": max_scenes,
        "default_scenes": default_scenes,
    }


def _parse_timecode_start_sec(timecode: str) -> Optional[float]:
    match = _TIMECODE_START_RE.search(timecode or "")
    if not match:
        return None
    h_raw, m_raw, s_raw = match.groups()
    hours = int(h_raw) if h_raw else 0
    return float(hours * 3600 + int(m_raw) * 60 + int(s_raw))


def _attach_storyboard_frames(
    script: GeneratedScript,
    analysis_report: AnalysisReport,
) -> GeneratedScript:
    """각 씬의 타임코드에 가장 가까운 실제 추출 키프레임 URL과 기본 자막 문구를 정확히 매핑합니다."""
    keyframes = analysis_report.keyframes
    total_sections = len(script.sections)

    for idx, sec in enumerate(script.sections):
        if not sec.subtitle_text.strip():
            first_sentence = sec.narration.split(".")[0].strip()
            sec.subtitle_text = (first_sentence[:42] + "...") if len(first_sentence) > 42 else first_sentence

        if not sec.reference_frame_url and keyframes:
            start_sec = _parse_timecode_start_sec(sec.timecode)
            if start_sec is not None:
                nearest = min(keyframes, key=lambda kf: abs(kf.timestamp_sec - start_sec))
                sec.reference_frame_url = nearest.image_url
            else:
                kf_idx = (
                    0
                    if total_sections <= 1
                    else min(
                        len(keyframes) - 1,
                        int(round(idx * (len(keyframes) - 1) / max(1, total_sections - 1))),
                    )
                )
                sec.reference_frame_url = keyframes[kf_idx].image_url

    return script


def _build_mock_script(
    analysis_report: AnalysisReport,
    category: str,
    user_topic: Optional[str],
    duration_seconds: Optional[float] = None,
) -> GeneratedScript:
    """OpenAI API 키 미설정 시에도 영상 길이에 비례한 씬 개수로 스토리보드/대본을 생성합니다."""
    topic = (user_topic or f"{category or '콘텐츠'} 핵심 정리").strip()
    hook_type = analysis_report.hook_analysis.hook_type
    editing_patterns = analysis_report.editing_patterns[:3] or ["빠른 컷 전환", "핵심 키워드 자막 강조"]

    duration_sec = infer_video_duration_seconds(analysis_report, duration_seconds)
    plan = compute_storyboard_scene_plan(duration_sec)
    scene_count = int(plan["default_scenes"])
    total_sec = float(plan["duration_sec"])

    sections: list[ScriptSection] = []
    for i in range(scene_count):
        start_s = (total_sec * i) / scene_count
        end_s = (total_sec * (i + 1)) / scene_count
        tc = f"{format_timestamp(start_s)} - {format_timestamp(end_s)}"

        if i == 0:
            title = "오프닝 훅 (초반 시선 고정)"
            purpose = "훅"
            narration = (
                f"여러분, '{topic}' 아직도 감으로만 시작하고 계신가요? "
                f"오늘 {plan['target_duration']} 동안 시행착오를 확 줄여줄 핵심 포인트만 전부 정리해 드립니다."
            )
            subtitle = f"{topic}, 핵심만 콕 집어 정리!"
            shooting = "정면 바스트 샷, 밝은 표정과 손동작으로 핵심 결론 예고"
            editing = "2초 간격 줌인 컷, 상단 대형 강조 자막 + 팝 효과음"
            ref = analysis_report.hook_analysis.summary
        elif i == 1:
            title = "공감 문제 제기 & 기준 설정"
            purpose = "문제제기"
            narration = (
                f"처음 {topic}을 준비할 때 가장 많이 막히는 지점은 정보는 넘치는데 정작 내 상황에 맞는 기준이 없다는 점입니다."
            )
            subtitle = "정보는 넘치는데 내 기준이 없다?"
            shooting = "약간 측면 앵글(45도), 체크리스트 화면/소품을 가리키며 설명"
            editing = "화면 좌측 핵심 문제 3줄 리스트 순차 등장"
            ref = analysis_report.sections[0].section_title if analysis_report.sections else None
        elif i == scene_count - 1:
            title = "최종 요약 & CTA 마무리"
            purpose = "CTA"
            narration = (
                f"오늘 정리한 {topic} 핵심 기준만 챙겨도 실패 확률을 크게 낮출 수 있습니다. "
                "궁금한 점이나 다음 비교 주제는 댓글로 남겨주세요!"
            )
            subtitle = "핵심 요약 완료! 궁금한 점은 댓글로!"
            shooting = "정면 바스트 샷 복귀, 미소와 함께 마무리 제스처"
            editing = "우측 최종 요약 카드 + 구독/다음 영상 엔드스크린 연결"
            ref = analysis_report.tone_and_manner or None
        elif i == scene_count - 2 and scene_count >= 6:
            title = "장단점 종합 비교 & 주의사항"
            purpose = "요약/비교"
            narration = (
                f"지금까지 살펴본 {topic} 요소들의 장단점을 한눈에 비교해 드립니다. "
                "내돈내산/협찬 여부와 실제 사용 환경에 따른 차이도 꼭 함께 체크하세요."
            )
            subtitle = "한눈에 보는 장단점 비교표 & 주의 체크"
            shooting = "와이드 샷 + 핵심 비교 대상을 테이블에 나란히 배치"
            editing = "화면 절반 비교 표 그래픽 오버레이 + 강조 박스"
            ref = ", ".join(analysis_report.success_factors[:2]) or None
        else:
            step_num = i - 1
            is_retention_hook = scene_count >= 8 and i == scene_count // 2
            title = (
                f"중간 리텐션 훅: 예상 밖 반전 포인트"
                if is_retention_hook
                else f"핵심 포인트 {step_num} 상세 전개 및 시연"
            )
            purpose = "중간훅" if is_retention_hook else "전개"
            narration = (
                f"여기서 많은 분들이 놓치는 의외의 포인트가 하나 있습니다. {topic}에서 실제로 가장 큰 차이를 만드는 부분입니다."
                if is_retention_hook
                else f"포인트 {step_num}: {topic}을 실제로 적용할 때 바로 체감되는 핵심 기준과 실전 팁을 화면으로 직접 보여드립니다."
            )
            subtitle = (
                "여기서 반전! 의외로 가장 큰 차이를 만든 요소"
                if is_retention_hook
                else f"POINT {step_num} · 실전 시연 & 핵심 팁"
            )
            shooting = (
                "클로즈업 샷 전환, 핵심 비교 포인트를 화면 가까이 비추며 강조"
                if is_retention_hook
                else "탑뷰/클로즈업 인서트(B-roll) 교차 촬영으로 디테일 전달"
            )
            editing = (
                "긴장감 효과음 + 화면 분할 비포/애프터 비교 자막"
                if is_retention_hook
                else f"POINT {step_num} 챕터 배너 삽입 + 스우시 전환 효과"
            )
            ref = (
                analysis_report.sections[min(i, len(analysis_report.sections) - 1)].section_title
                if analysis_report.sections
                else None
            )

        sections.append(
            ScriptSection(
                section_title=title,
                timecode=tc,
                purpose=purpose,
                narration=narration,
                subtitle_text=subtitle,
                shooting_guide=shooting,
                editing_guide=editing,
                benchmark_reference=ref,
            )
        )

    script = GeneratedScript(
        title_ideas=[
            f"[{category or '트렌드'}] {topic}, 이 기준만 알면 끝납니다",
            f"직접 해보고 정리한 {topic} 현실 가이드 (실수 방지 체크리스트)",
            f"요즘 {topic} 이렇게 안 하면 손해? 핵심 완벽 정리",
        ],
        thumbnail_copy=f"'{topic}' 핵심 비교! (강한 대비 색상의 2줄 요약 텍스트 + 표정 클로즈업)",
        concept_summary=(
            f"레퍼런스 영상('{analysis_report.video_title}', {plan['duration_label']})의 '{hook_type}' 초반 훅과 "
            f"전개 리듬을 벤치마킹해 '{topic}' 주제로 {scene_count}개 씬으로 재구성한 대본입니다."
        ),
        target_duration=str(plan["target_duration"]),
        applied_benchmark_points=[
            f"초반 훅 '{hook_type}' 구조 차용",
            f"영상 길이({plan['duration_label']})에 맞춘 {scene_count}개 씬 구성",
            *editing_patterns,
        ],
        sections=sections,
        cta_closing="도움이 되셨다면 구독과 좋아요 부탁드리고, 궁금한 주제는 댓글로 남겨주세요!",
        is_mock=True,
    )
    return _attach_storyboard_frames(script, analysis_report)


def run_script_agent(
    analysis_report: AnalysisReport,
    category: str = "",
    user_topic: Optional[str] = None,
    duration_seconds: Optional[float] = None,
) -> GeneratedScript:
    """6번 Script Agent 실행 진입점 (영상 길이에 비례해 스토리보드 씬 수 자동 스케일링)."""
    duration_sec = infer_video_duration_seconds(analysis_report, duration_seconds)
    plan = compute_storyboard_scene_plan(duration_sec)

    if not config.has_openai_key:
        return _build_mock_script(analysis_report, category, user_topic, duration_sec)

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
        from backend.graph.config import build_chat_openai_kwargs

        min_scenes = int(plan["min_scenes"])
        max_scenes = int(plan["max_scenes"])
        # 긴 영상(12~16씬)이 중간에 잘리지 않도록 씬 수에 비례해 max_tokens 동적 확장
        dynamic_max_tokens = min(4500, max(1800, max_scenes * 280))

        llm = ChatOpenAI(
            **build_chat_openai_kwargs(
                config.llm_model,
                api_key=config.openai_api_key,
                temperature=0.6,
                max_tokens=dynamic_max_tokens,
            )
        ).with_structured_output(GeneratedScript)

        compact_report = analysis_report.model_dump(exclude={"keyframes"})
        user_prompt = SCRIPT_USER_PROMPT_TEMPLATE.format(
            category=category or "일반",
            user_topic=user_topic or f"{analysis_report.video_title} 스타일 벤치마킹",
            duration_label=plan["duration_label"],
            duration_sec=plan["duration_sec"],
            target_duration=plan["target_duration"],
            min_scenes=min_scenes,
            max_scenes=max_scenes,
            analysis_report_json=json.dumps(compact_report, ensure_ascii=False, indent=2),
        )
        result = llm.invoke(
            [
                SystemMessage(content=SCRIPT_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        if isinstance(result, GeneratedScript) and result.sections:
            result.is_mock = False
            if not result.target_duration:
                result.target_duration = str(plan["target_duration"])
            return _attach_storyboard_frames(result, analysis_report)
    except Exception:
        pass

    return _build_mock_script(analysis_report, category, user_topic, duration_sec)
