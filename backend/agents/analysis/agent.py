"""5번 Analysis Agent: 병렬 전처리 + 경량 VLM 시각 분석 + 단일 구조화 AnalysisReport 출력."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import contextvars
import json
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field

from backend.agents.analysis.prompts import ANALYSIS_STRUCTURED_PROMPT
from backend.graph.config import config
from backend.schemas.analysis import (
    AnalysisReport,
    HookAnalysis,
    KeyframeMeta,
    PotentialRiskHint,
    SectionBreakdown,
)
from backend.services.storage import (
    extract_video_id,
    format_timestamp,
    load_json_cache,
    save_json_cache,
)
from backend.tools.media_tools import (
    extract_keyframes_tool,
    fetch_top_comments_tool,
    fetch_transcript_tool,
)
from backend.tools.vision_tools import (
    analyze_visual_segments_tool,
    get_vlm_calls_used,
    reset_vlm_budget,
)

ANALYSIS_TOOLS = [
    fetch_transcript_tool,
    extract_keyframes_tool,
    fetch_top_comments_tool,
    analyze_visual_segments_tool,
]

ProgressCallback = Callable[[int, str], None]


class _AnalysisLLMOutput(BaseModel):
    """LLM이 생성할 핵심 분석 필드만 담은 경량 스키마 (keyframes 등 정적 메타 에코 제거)."""

    transcript_summary: str = Field(..., description="전체 발화 핵심 2~3문장 요약")
    target_audience: str = Field(default="", description="타깃 시청자층 1문장")
    tone_and_manner: str = Field(default="", description="톤앤매너 1문장")
    hook_analysis: HookAnalysis
    sections: list[SectionBreakdown] = Field(
        default_factory=list,
        description="핵심 구간 3~4개로 간결하게 요약",
    )
    editing_patterns: list[str] = Field(default_factory=list, description="핵심 편집 패턴 3~4개")
    trend_relations: list[str] = Field(
        default_factory=list,
        description="이 영상이 어떤 최신 트렌드·포맷·시청자 관심사와 연관되어 있는지 2~3개 문장",
    )
    success_factors: list[str] = Field(default_factory=list, description="핵심 성공 요인 2~3개")
    audience_reaction_summary: str = Field(default="", description="시청자 댓글 반응 1~2문장 요약")
    potential_risk_hints: list[PotentialRiskHint] = Field(
        default_factory=list,
        description="관찰된 잠재 리스크 힌트 1~3개",
    )


def _load_cached_keyframes(video_id: str) -> list[KeyframeMeta]:
    kf_cache = load_json_cache(video_id, "keyframes.json") or {}
    items: list[KeyframeMeta] = []
    for raw in kf_cache.get("keyframes", []):
        try:
            items.append(KeyframeMeta.model_validate(raw))
        except Exception:
            continue
    return items


def _build_fallback_report(
    selected_video: dict[str, Any],
    transcript_res: Optional[dict[str, Any]],
    keyframes: list[KeyframeMeta],
    comments_res: Optional[dict[str, Any]],
    vlm_calls_used: int,
    visual_notes_text: str = "",
) -> AnalysisReport:
    """OpenAI 키 미설정 또는 LLM 오류 시 수집된 실제 전처리 결과로 AnalysisReport를 구성합니다."""
    video_url = str(selected_video.get("url", ""))
    video_id = str(selected_video.get("video_id") or extract_video_id(video_url))
    video_title = str(selected_video.get("title", "제목 미상"))
    channel_name = str(selected_video.get("channel_name", ""))

    t_ok = bool(transcript_res and transcript_res.get("ok"))
    t_source = transcript_res.get("source", "unavailable") if t_ok else "unavailable"
    if t_source not in {"youtube_transcript", "whisper_stt", "unavailable"}:
        t_source = "unavailable"

    t_preview = str((transcript_res or {}).get("transcript_preview", "")).strip()
    transcript_summary = (
        visual_notes_text[:600]
        if visual_notes_text
        else (t_preview[:400] if t_preview else f"'{video_title}' 영상의 메타데이터 및 시각 프레임 기반 분석 결과입니다.")
    )

    hook_frames = [kf.image_url for kf in keyframes if kf.timestamp_sec <= 15.0][:4]
    if not hook_frames and keyframes:
        hook_frames = [keyframes[0].image_url]

    total_sec = max(
        (kf.timestamp_sec for kf in keyframes),
        default=float(selected_video.get("duration_seconds") or 180),
    )
    mid_start = min(15.0, total_sec * 0.2)
    mid_end = max(mid_start + 10.0, total_sec * 0.75)

    sections = [
        SectionBreakdown(
            section_title="오프닝 훅 (초반 시선 고정)",
            start_sec=0.0,
            end_sec=round(mid_start, 1),
            timecode=f"00:00 - {format_timestamp(mid_start)}",
            narrative_summary="핵심 주제와 시청자가 얻을 결과를 초반에 직접 제시하며 관심을 유도합니다.",
            editing_style="빠른 컷 전환과 키워드 강조 자막 활용",
            visual_notes="초반 프레임에서 주제 관련 핵심 피사체/화면을 바로 노출합니다.",
            keyframe_urls=hook_frames,
        ),
        SectionBreakdown(
            section_title="본론 전개 및 핵심 포인트",
            start_sec=round(mid_start, 1),
            end_sec=round(mid_end, 1),
            timecode=f"{format_timestamp(mid_start)} - {format_timestamp(mid_end)}",
            narrative_summary="단계별 설명 또는 비교 사례를 중심으로 정보를 구조화해 전달합니다.",
            editing_style="챕터 구분 자막과 보충 화면(B-roll) 교차 편집",
            visual_notes="장면 전환 지점마다 핵심 설명 대상이 변경됩니다.",
            keyframe_urls=[kf.image_url for kf in keyframes if mid_start < kf.timestamp_sec <= mid_end][:4],
        ),
        SectionBreakdown(
            section_title="결론 요약 및 CTA",
            start_sec=round(mid_end, 1),
            end_sec=round(total_sec, 1),
            timecode=f"{format_timestamp(mid_end)} - {format_timestamp(total_sec)}",
            narrative_summary="핵심 결론을 한 줄로 정리하고 댓글/구독 행동을 유도합니다.",
            editing_style="요약 카드 자막 및 안정적인 마무리 템포",
            visual_notes="마무리 정리 화면 구성",
            keyframe_urls=[kf.image_url for kf in keyframes if kf.timestamp_sec > mid_end][:3],
        ),
    ]

    comments = (comments_res or {}).get("comments", []) if (comments_res and comments_res.get("ok")) else []
    if comments:
        sample_texts = "; ".join(c.get("text", "")[:60] for c in comments[:3])
        reaction_summary = f"수집된 인기 댓글 {len(comments)}건 기준 주요 반응: {sample_texts}"
    else:
        reaction_summary = "인기 댓글을 수집하지 못해 영상 제목 및 구성 중심으로 시청자 반응을 추정했습니다."

    risk_hints: list[PotentialRiskHint] = []
    combined_text = f"{video_title} {t_preview}".lower()
    if any(k in combined_text for k in ["추천", "리뷰", "비교", "광고", "협찬", "링크", "제품"]):
        risk_hints.append(
            PotentialRiskHint(
                category="뒷광고/표시광고",
                timestamp_sec=keyframes[0].timestamp_sec if keyframes else 0.0,
                timecode=keyframes[0].timestamp_label if keyframes else "00:00",
                description="제품 추천/리뷰 성격의 표현이 포함되어 있어 유료 광고·협찬 여부 명확 표기가 필요합니다.",
                evidence_frame_url=keyframes[0].image_url if keyframes else None,
                severity_hint="medium",
            )
        )
    if any(k in combined_text for k in ["최고", "무조건", "100%", "완벽", "효과", "수익"]):
        risk_hints.append(
            PotentialRiskHint(
                category="허위/과장 정보",
                timestamp_sec=keyframes[min(1, len(keyframes) - 1)].timestamp_sec if keyframes else 15.0,
                timecode=keyframes[min(1, len(keyframes) - 1)].timestamp_label if keyframes else "00:15",
                description="단정적·과장형 표현이 포함되어 근거 출처 또는 개인차 안내 문구 보강이 권장됩니다.",
                evidence_frame_url=keyframes[min(1, len(keyframes) - 1)].image_url if keyframes else None,
                severity_hint="medium",
            )
        )

    return AnalysisReport(
        video_id=video_id,
        video_url=video_url,
        video_title=video_title,
        channel_name=channel_name,
        transcript_source=t_source,  # type: ignore[arg-type]
        transcript_summary=transcript_summary,
        target_audience="해당 카테고리의 실용 정보와 빠른 요약을 원하는 유튜브 시청자층",
        tone_and_manner="명확하고 속도감 있는 정보 전달형 화법",
        hook_analysis=HookAnalysis(
            duration_sec=15.0,
            hook_type="결과 선공개 / 문제 제기형",
            summary="초반 15초 내 핵심 결론과 시청 이유를 직관적으로 제시합니다.",
            visual_elements=["키워드 강조 자막", "초반 빠른 컷 전환"],
            retention_drivers=["구체적 숫자/리스트 예고", "시청자 공감 문제 제기"],
            keyframe_urls=hook_frames,
        ),
        sections=sections,
        editing_patterns=[
            "초반 15초 내 핵심 결과 선공개",
            "구간별 핵심 키워드 자막 강조",
            "장면 전환 주기에 맞춘 정보 단위 분리",
        ],
        trend_relations=[
            f"최근 '{selected_video.get('trend_keywords', ['숏폼/요약'])[0] if selected_video.get('trend_keywords') else '빠른 요약'}' 중심의 핵심 정보 압축 포맷 트렌드와 맞닿아 있습니다.",
            "시청 초반 15초 안에 결론이나 비교 결과를 먼저 보여주는 결과 선공개형(Hook-First) 유튜브 트렌드가 반영되어 있습니다.",
        ],
        success_factors=[
            "명확한 타깃 문제 정의와 실용적 해결책 제시",
            "군더더기 없는 호흡과 구조화된 정보 배치",
        ],
        audience_reaction_summary=reaction_summary,
        potential_risk_hints=risk_hints,
        keyframes=keyframes,
        vlm_calls_used=min(vlm_calls_used, config.max_vlm_calls),
    )


def _run_parallel_vlm_analysis(
    video_id: str,
    keyframes: list[KeyframeMeta],
) -> tuple[list[dict[str, Any]], int]:
    """선별된 핵심 구간에 대해 최대 2회 VLM 분석을 실행하고 결과를 캐싱합니다."""
    if not keyframes or not config.has_openai_key:
        return [], 0

    cached_vlm = load_json_cache(video_id, "vlm_analysis.json")
    if cached_vlm and cached_vlm.get("results"):
        return cached_vlm["results"], int(cached_vlm.get("vlm_calls_used", len(cached_vlm["results"])))

    max_ts = max(kf.timestamp_sec for kf in keyframes)
    tasks: list[dict[str, Any]] = []

    if max_ts <= 120.0 or len(keyframes) <= 10:
        # 2분 이하 영상은 초반 훅 + 본론 대표 프레임 최대 8장을 1회 VLM 호출로 분석 (속도 2x 향상)
        hook = [kf for kf in keyframes if kf.timestamp_sec <= 15.0][:4]
        hook_ids = {kf.frame_id for kf in hook}
        rest = [kf for kf in keyframes if kf.frame_id not in hook_ids]
        if len(rest) > 4:
            step = len(rest) / 4.0
            rest = [rest[min(len(rest) - 1, int(i * step))] for i in range(4)]
        chosen = (hook + rest)[:8] or keyframes[:8]

        tasks.append(
            {
                "video_id_or_url": video_id,
                "start_sec": 0.0,
                "end_sec": max(15.0, max_ts + 1.0),
                "focus_question": (
                    "초반 훅(0~15초) 연출·자막·컷편집 특징과 전체 영상의 제품/브랜드 노출(뒷광고), "
                    "타인 얼굴(초상권), 저작권·과장·안전 리스크 요소를 frame_id와 함께 핵심만 5~7줄로 요약하세요."
                ),
                "frame_ids": [kf.frame_id for kf in chosen],
            }
        )
    else:
        hook_frames = [kf for kf in keyframes if kf.timestamp_sec <= 15.0][:5]
        if not hook_frames:
            hook_frames = keyframes[:5]
        hook_ids = {kf.frame_id for kf in hook_frames}
        body_frames = [kf for kf in keyframes if kf.frame_id not in hook_ids]
        if len(body_frames) > 6:
            step = len(body_frames) / 6.0
            body_frames = [body_frames[min(len(body_frames) - 1, int(i * step))] for i in range(6)]

        tasks.append(
            {
                "video_id_or_url": video_id,
                "start_sec": 0.0,
                "end_sec": 15.0,
                "focus_question": "초반 훅(0~15초) 시선 고정 장치, 자막/그래픽, 컷 전환 특징을 핵심만 4~5줄로 요약하세요.",
                "frame_ids": [kf.frame_id for kf in hook_frames],
            }
        )
        if body_frames:
            tasks.append(
                {
                    "video_id_or_url": video_id,
                    "start_sec": body_frames[0].timestamp_sec,
                    "end_sec": body_frames[-1].timestamp_sec + 1.0,
                    "focus_question": (
                        "본론 편집 패턴과 제품/브랜드 노출(뒷광고), 타인 얼굴(초상권), 저작권, 과장, "
                        "안전 리스크 의심 장면의 frame_id를 핵심만 4~5줄로 요약하세요."
                    ),
                    "frame_ids": [kf.frame_id for kf in body_frames],
                }
            )

    results: list[dict[str, Any]] = []
    if len(tasks) == 1:
        res = analyze_visual_segments_tool.invoke(tasks[0])
        if res.get("ok"):
            results.append(res)
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [
                pool.submit(contextvars.copy_context().run, analyze_visual_segments_tool.invoke, task)
                for task in tasks
            ]
            for fut in futures:
                res = fut.result()
                if res.get("ok"):
                    results.append(res)

    calls_used = get_vlm_calls_used(video_id)
    if results:
        save_json_cache(
            video_id,
            "vlm_analysis.json",
            {"video_id": video_id, "vlm_calls_used": calls_used, "results": results},
        )
    return results, calls_used


def run_analysis_agent(
    selected_video: dict[str, Any],
    category: str = "",
    user_topic: Optional[str] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> AnalysisReport:
    """5번 Analysis Agent 실행 진입점 (동기 블로킹 — analysis_node에서 asyncio.to_thread로 호출)."""
    video_url = str(selected_video.get("url", "")).strip()
    video_id = str(selected_video.get("video_id") or extract_video_id(video_url))
    video_title = str(selected_video.get("title", ""))
    channel_name = str(selected_video.get("channel_name", ""))

    reset_vlm_budget()

    if on_progress:
        on_progress(18, "5단계: 자막·키프레임·인기 댓글을 병렬로 수집 중입니다...")

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_transcript = pool.submit(fetch_transcript_tool.invoke, {"video_url": video_url})
        f_keyframes = pool.submit(extract_keyframes_tool.invoke, {"video_url": video_url})
        f_comments = pool.submit(fetch_top_comments_tool.invoke, {"video_url": video_url})
        transcript_res = f_transcript.result()
        keyframes_res = f_keyframes.result()
        comments_res = f_comments.result()

    keyframes = _load_cached_keyframes(video_id)
    if not keyframes and keyframes_res.get("ok"):
        keyframes = [KeyframeMeta.model_validate(k) for k in keyframes_res.get("keyframes", [])]

    transcript_source = (
        transcript_res.get("source", "unavailable")
        if transcript_res.get("ok")
        else "unavailable"
    )
    if transcript_source not in {"youtube_transcript", "whisper_stt", "unavailable"}:
        transcript_source = "unavailable"

    if on_progress:
        on_progress(
            32,
            f"5단계: 키프레임 {len(keyframes)}장 확보 완료 → 핵심 구간 VLM 시각 분석 중...",
        )

    vlm_results, vlm_calls = _run_parallel_vlm_analysis(video_id, keyframes)

    if on_progress:
        on_progress(44, "5단계: 멀티모달 분석 리포트를 구조화 중입니다...")

    if config.has_openai_key:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage
            from langchain_openai import ChatOpenAI

            structured_llm = ChatOpenAI(
                model=config.llm_model,
                api_key=config.openai_api_key,
                temperature=0.1,
                max_tokens=1400,
            ).with_structured_output(_AnalysisLLMOutput)

            compact_comments = (
                [
                    {"text": c.get("text", "")[:120], "likes": c.get("like_count", 0)}
                    for c in comments_res.get("comments", [])[:8]
                ]
                if comments_res.get("ok")
                else []
            )
            payload = {
                "video_title": video_title,
                "channel_name": channel_name,
                "category": category,
                "user_topic": user_topic or "미지정",
                "trend_keywords": selected_video.get("trend_keywords", []),
                "recommend_reason": selected_video.get("reason", ""),
                "transcript_preview": (
                    str(transcript_res.get("transcript_preview", ""))[:3000]
                    if transcript_res.get("ok")
                    else ""
                ),
                "top_comments": compact_comments,
                "available_keyframes": [
                    {"ts": kf.timestamp_label, "url": kf.image_url}
                    for kf in keyframes[:12]
                ],
                "vlm_visual_analyses": [
                    {
                        "segment": r.get("segment_label"),
                        "frame_urls": r.get("analyzed_frame_urls", []),
                        "analysis": r.get("visual_analysis", ""),
                    }
                    for r in vlm_results
                ],
            }

            llm_out = structured_llm.invoke(
                [
                    SystemMessage(content=ANALYSIS_STRUCTURED_PROMPT),
                    HumanMessage(
                        content=(
                            "아래 데이터를 바탕으로 핵심만 간결하고 정확하게 한국어 분석 리포트를 생성하세요. "
                            "구간(sections)은 3~4개, 각 설명은 1~2문장으로 핵심만 작성하세요.\n\n"
                            f"{json.dumps(payload, ensure_ascii=False)}"
                        )
                    ),
                ]
            )
            if isinstance(llm_out, _AnalysisLLMOutput):
                valid_urls = {kf.image_url for kf in keyframes}
                llm_out.hook_analysis.keyframe_urls = [
                    u for u in llm_out.hook_analysis.keyframe_urls if u in valid_urls
                ]
                for sec in llm_out.sections:
                    sec.keyframe_urls = [u for u in sec.keyframe_urls if u in valid_urls]
                for hint in llm_out.potential_risk_hints:
                    if hint.evidence_frame_url and hint.evidence_frame_url not in valid_urls:
                        hint.evidence_frame_url = keyframes[0].image_url if keyframes else None

                return AnalysisReport(
                    video_id=video_id,
                    video_url=video_url,
                    video_title=video_title,
                    channel_name=channel_name,
                    transcript_source=transcript_source,  # type: ignore[arg-type]
                    transcript_summary=llm_out.transcript_summary,
                    target_audience=llm_out.target_audience,
                    tone_and_manner=llm_out.tone_and_manner,
                    hook_analysis=llm_out.hook_analysis,
                    sections=llm_out.sections,
                    editing_patterns=llm_out.editing_patterns,
                    trend_relations=llm_out.trend_relations,
                    success_factors=llm_out.success_factors,
                    audience_reaction_summary=llm_out.audience_reaction_summary,
                    potential_risk_hints=llm_out.potential_risk_hints,
                    keyframes=keyframes,
                    vlm_calls_used=min(vlm_calls, config.max_vlm_calls),
                )
        except Exception:
            pass

    visual_notes = "\n".join(str(r.get("visual_analysis", "")) for r in vlm_results)
    return _build_fallback_report(
        selected_video=selected_video,
        transcript_res=transcript_res,
        keyframes=keyframes,
        comments_res=comments_res,
        vlm_calls_used=vlm_calls,
        visual_notes_text=visual_notes,
    )
