"""6번 Script Agent: GeneratedScript 구조화 생성.

[팀원 커스터마이징 가이드]
- LLM 체인 구조(예: 아웃라인 생성 -> 대사 폴리싱 2단계, Few-shot 예시 주입 등)를 자유롭게 수정하세요.
- `run_script_agent(analysis_report, category, user_topic) -> GeneratedScript` 시그니처만 유지하면
  5번(Analysis) 및 7번(Risk)과 그대로 연동됩니다.
"""

from __future__ import annotations

import json
from typing import Optional

from backend.agents.script.prompts import (
    SCRIPT_SYSTEM_PROMPT,
    SCRIPT_USER_PROMPT_TEMPLATE,
)
from backend.graph.config import config
from backend.schemas.analysis import AnalysisReport
from backend.schemas.script import GeneratedScript, ScriptSection


def _attach_storyboard_frames(
    script: GeneratedScript,
    analysis_report: AnalysisReport,
) -> GeneratedScript:
    """각 대본 구간(ScriptSection)에 비쥬얼 스토리보드용 참고 키프레임 URL과 기본 자막 문구를 연결합니다."""
    keyframes = analysis_report.keyframes
    total_sections = len(script.sections)

    for idx, sec in enumerate(script.sections):
        if not sec.subtitle_text.strip():
            first_sentence = sec.narration.split(".")[0].strip()
            sec.subtitle_text = (first_sentence[:42] + "...") if len(first_sentence) > 42 else first_sentence

        if not sec.reference_frame_url and keyframes:
            if total_sections <= 1:
                kf_idx = 0
            else:
                kf_idx = min(
                    len(keyframes) - 1,
                    int(round(idx * (len(keyframes) - 1) / max(1, total_sections - 1))),
                )
            sec.reference_frame_url = keyframes[kf_idx].image_url

    return script


def _build_mock_script(
    analysis_report: AnalysisReport,
    category: str,
    user_topic: Optional[str],
) -> GeneratedScript:
    """OpenAI API 키 미설정 시에도 E2E 및 7번 Risk Agent 검증이 가능하도록 구조화된 대본을 생성합니다."""
    topic = (user_topic or f"{category or '콘텐츠'} 핵심 정리").strip()
    hook_type = analysis_report.hook_analysis.hook_type
    editing_patterns = analysis_report.editing_patterns[:3] or ["빠른 컷 전환", "핵심 키워드 자막 강조"]

    script = GeneratedScript(
        title_ideas=[
            f"[{category or '트렌드'}] {topic}, 이 3가지만 알면 끝납니다",
            f"직접 해보고 정리한 {topic} 현실 가이드 (실수 방지 체크리스트)",
            f"요즘 {topic} 이렇게 안 하면 손해? 핵심만 3분 요약",
        ],
        thumbnail_copy=f"'{topic}' 핵심 3단계! (강한 대비 색상의 2줄 요약 텍스트 + 놀란 표정 클로즈업)",
        concept_summary=(
            f"레퍼런스 영상('{analysis_report.video_title}')의 '{hook_type}' 초반 훅과 "
            f"구조화된 구간 전개를 벤치마킹해 '{topic}' 주제로 재구성한 실용형 대본입니다."
        ),
        target_duration="3분 30초",
        applied_benchmark_points=[
            f"초반 15초 '{hook_type}' 구조 차용",
            *editing_patterns,
        ],
        sections=[
            ScriptSection(
                section_title="오프닝 훅 (시선 고정)",
                timecode="00:00 - 00:15",
                purpose="훅",
                narration=(
                    f"여러분, '{topic}' 아직도 감으로만 시작하고 계신가요? "
                    "오늘 영상 딱 3분만 보시면 시행착오를 절반 이상 줄일 수 있는 핵심 기준 3가지를 바로 정리해 드립니다."
                ),
                subtitle_text=f"{topic}, 3분 만에 시행착오 절반 줄이는 기준 3가지!",
                shooting_guide="바스트 샷 정면 응시, 첫 문장에서 손가락으로 숫자 3을 강조하며 에너지 있게 시작",
                editing_guide="2~3초 간격 빠른 줌인 컷, '시행착오 50% 감소' 대형 강조 자막 + 팝 효과음",
                benchmark_reference=analysis_report.hook_analysis.summary,
            ),
            ScriptSection(
                section_title="공감 문제 제기 & 기준 설정",
                timecode="00:15 - 00:55",
                purpose="문제제기",
                narration=(
                    f"처음 {topic}을 준비할 때 가장 많이 막히는 지점은 정보는 넘치는데 정작 내 상황에 맞는 기준이 없다는 점입니다. "
                    "그래서 오늘은 실제 사례와 체크포인트를 기준으로 꼭 확인해야 할 요소만 추렸습니다."
                ),
                subtitle_text="정보는 넘치는데 내 기준은 없다? 핵심 체크포인트 공개",
                shooting_guide="약간 측면 앵글 전환, 노트/화면 자료를 가리키며 차분하게 설명",
                editing_guide="핵심 문제 3개를 화면 좌측 체크리스트 그래픽으로 순차 등장",
                benchmark_reference=analysis_report.sections[0].section_title if analysis_report.sections else None,
            ),
            ScriptSection(
                section_title="핵심 솔루션 3단계 전개",
                timecode="00:55 - 02:45",
                purpose="전개",
                narration=(
                    "첫째, 초반 목표와 타깃을 한 문장으로 고정하세요. "
                    "둘째, 비교·추천 요소가 있다면 내돈내산인지 협찬인지 근거와 기준을 투명하게 밝히세요. "
                    "셋째, 시청자가 바로 따라 할 수 있는 실행 단계를 화면으로 직접 보여주세요."
                ),
                subtitle_text="STEP 1 목표 고정 → STEP 2 투명한 기준 → STEP 3 직접 시연",
                shooting_guide="단계별 실제 시연 인서트(B-roll) 및 손 클로즈업 샷 확보",
                editing_guide="STEP 1/2/3 챕터 배너 삽입, B-roll 전환 시 경쾌한 스우시 효과음 적용",
                benchmark_reference=", ".join(analysis_report.success_factors[:2]) or None,
            ),
            ScriptSection(
                section_title="핵심 요약 & CTA 마무리",
                timecode="02:45 - 03:30",
                purpose="CTA",
                narration=(
                    f"오늘 정리한 {topic} 3단계만 체크해도 훨씬 완성도 높은 결과를 만들 수 있습니다. "
                    "혹시 진행하면서 가장 어려웠던 단계가 있다면 댓글로 남겨주세요. 다음 영상에서 바로 다뤄보겠습니다!"
                ),
                subtitle_text="오늘의 3단계 요약! 가장 어려운 단계는 댓글로 남겨주세요",
                shooting_guide="정면 바스트 샷 복귀, 밝은 미소로 마무리 제스처",
                editing_guide="화면 우측 3줄 요약 카드 띄우기 + 구독/다음 추천 영상 엔드스크린 연결",
                benchmark_reference=analysis_report.tone_and_manner or None,
            ),
        ],
        cta_closing="도움이 되셨다면 구독과 좋아요 부탁드리고, 궁금한 주제는 댓글로 남겨주세요!",
        is_mock=True,
    )
    return _attach_storyboard_frames(script, analysis_report)


def run_script_agent(
    analysis_report: AnalysisReport,
    category: str = "",
    user_topic: Optional[str] = None,
) -> GeneratedScript:
    """6번 Script Agent 실행 진입점."""
    if not config.has_openai_key:
        return _build_mock_script(analysis_report, category, user_topic)

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            model=config.llm_model,
            api_key=config.openai_api_key,
            temperature=0.6,
            max_tokens=1500,
        ).with_structured_output(GeneratedScript)

        # 토큰 절감을 위해 keyframes 전체 목록 대신 핵심 분석 필드만 전달
        compact_report = analysis_report.model_dump(exclude={"keyframes"})
        user_prompt = SCRIPT_USER_PROMPT_TEMPLATE.format(
            category=category or "일반",
            user_topic=user_topic or f"{analysis_report.video_title} 스타일 벤치마킹",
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
            return _attach_storyboard_frames(result, analysis_report)
    except Exception:
        pass

    return _build_mock_script(analysis_report, category, user_topic)
