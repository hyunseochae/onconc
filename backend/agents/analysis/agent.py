"""5번 Analysis Agent: 병렬 전처리 + 경량 VLM 시각 분석 + 단일 구조화 AnalysisReport 출력."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import contextvars
import json
import logging
import math
import re
from typing import Any, Callable, Optional

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from backend.agents.analysis.prompts import ANALYSIS_STRUCTURED_PROMPT
from backend.graph.config import config
from backend.schemas.analysis import (
    AnalysisReport,
    HookAnalysis,
    KeyframeMeta,
    PotentialRiskHint,
    SectionBreakdown,
    TranscriptSegment,
)
from backend.services.storage import (
    extract_video_id,
    format_timestamp,
    load_json_cache,
    save_json_cache,
)
from backend.services.youtube_api import YouTubeAPIError, fetch_video_statistics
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
    clean_script_lines: list[str] = Field(
        default_factory=list,
        description=(
            "원본 영상 화자가 실제로 말한 대사를 한 문장(자연스러운 호흡)씩 끊어 정리한 목록. "
            "자동자막의 중간 끊김을 이어주고 화면 자막으로 확인된 명백한 오타만 교정하며, 영상에 없는 대사는 창작 금지."
        ),
    )
    target_audience: str = Field(default="", description="타깃 시청자층 1문장")
    tone_and_manner: str = Field(default="", description="톤앤매너 1문장")
    hook_analysis: HookAnalysis
    sections: list[SectionBreakdown] = Field(
        default_factory=list,
        description="00:00부터 종료 시점까지 실제 전개 흐름·항목별로 세분화한 장면 구간 목록 (본론을 뭉뚱그리지 말고 구체적으로 풀어서 설명)",
    )
    editing_patterns: list[str] = Field(default_factory=list, description="핵심 편집 패턴 3~4개")
    trend_relations: list[str] = Field(
        default_factory=list,
        description="이 영상이 어떤 최신 트렌드·포맷·시청자 관심사와 연관되어 있는지 2~3개 문장",
    )
    success_factors: list[str] = Field(default_factory=list, description="핵심 성공 요인 2~3개")
    audience_reaction_summary: str = Field(
        default="",
        description="좋아요 상위 30개 댓글을 종합한 시청자 반응 3~4문장 요약 (핵심 공감/칭찬, 유머/인상 포인트, 질문/아쉬움 포함)",
    )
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


def _split_natural_sentences(text: str) -> list[str]:
    """YouTube 자동자막처럼 문장부호가 없거나 뚝뚝 끊긴 원문을 자연스러운 한국어 한 문장/한 호흡 단위로 분리합니다."""
    cleaned = re.sub(r"\s+", " ", (text or "")).strip()
    if not cleaned:
        return []

    # 1차: 명시적 문장부호 기준 분리
    parts = [p.strip() for p in re.split(r"(?<=[.!?。！？])\s+", cleaned) if p.strip()]
    # 문장부호가 거의 없는 긴 덩어리는 한국어 종결/연결 어미 기준으로 자연스럽게 추가 분할
    lines: list[str] = []
    clause_re = re.compile(
        r"(입니다|합니다|됩니다|있어요|없어요|거예요|예요|에요|해요|돼요|봐요|줘요|세요|군요|네요|거든요|잖아요|고요|보이고|있고|되고|는데|는데요|니다|어요|아요|죠|까|다)\s+"
    )
    for part in parts:
        if len(part) <= 48:
            lines.append(part)
            continue
        sub = [s.strip() for s in clause_re.sub(r"\1\n", part).splitlines() if s.strip()]
        buf = ""
        for chunk in sub:
            if not buf:
                buf = chunk
            elif len(buf) < 14 and len(buf) + 1 + len(chunk) <= 58:
                buf = f"{buf} {chunk}"
            else:
                lines.append(buf)
                buf = chunk
        if buf:
            lines.append(buf)

    return [line for line in lines if line]


def _normalize_sections(
    sections: list[SectionBreakdown],
    total_duration_sec: float,
) -> list[SectionBreakdown]:
    """구간별 start_sec/end_sec/timecode가 영상 길이를 벗어나거나 역전되지 않도록 정합성을 보정합니다."""
    if not sections:
        return []

    dur = max(1.0, float(total_duration_sec or 0.0))
    ordered = sorted(sections, key=lambda s: (float(s.start_sec), float(s.end_sec)))
    count = len(ordered)
    normalized: list[SectionBreakdown] = []

    for idx, sec in enumerate(ordered):
        raw_start = max(0.0, min(dur, float(sec.start_sec)))
        raw_end = max(0.0, min(dur, float(sec.end_sec)))

        # 직전 구간 종료보다 앞서는 경우 자연스럽게 이어붙임
        if idx == 0:
            start = 0.0 if raw_start <= min(2.0, dur * 0.15) else raw_start
        else:
            prev_end = normalized[-1].end_sec
            start = max(prev_end, raw_start) if raw_start < dur else prev_end

        if idx == count - 1:
            end = dur
        else:
            if raw_end <= start:
                # 역전되었거나 0초 폭인 경우 남은 길이를 균등 배분
                remaining_slots = count - idx
                step = max(1.0, (dur - start) / remaining_slots)
                end = min(dur, round(start + step, 1))
            else:
                end = min(dur, raw_end)

        start = round(min(start, dur), 1)
        end = round(max(start, min(end, dur)), 1)
        normalized.append(
            sec.model_copy(
                update={
                    "start_sec": start,
                    "end_sec": end,
                    "timecode": f"{format_timestamp(start)} - {format_timestamp(end)}",
                }
            )
        )

    return normalized


def _build_fallback_report(
    selected_video: dict[str, Any],
    transcript_res: Optional[dict[str, Any]],
    keyframes: list[KeyframeMeta],
    comments_res: Optional[dict[str, Any]],
    vlm_calls_used: int,
    vlm_calls_budget: int = 2,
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
        default=float(selected_video.get("duration_seconds") or 60.0),
    )
    total_sec = max(total_sec, float(selected_video.get("duration_seconds") or 0.0), 3.0)
    mid_start = round(min(15.0, total_sec * 0.22), 1)
    mid_end = round(max(mid_start + max(1.0, total_sec * 0.45), total_sec * 0.78), 1)
    mid_end = round(min(mid_end, max(mid_start + 1.0, total_sec - max(1.0, total_sec * 0.15))), 1)
    if mid_end >= total_sec:
        mid_start = round(total_sec * 0.25, 1)
        mid_end = round(total_sec * 0.75, 1)

    sections = _normalize_sections(
        [
            SectionBreakdown(
                section_title="오프닝 훅 (초반 시선 고정)",
                start_sec=0.0,
                end_sec=mid_start,
                timecode=f"00:00 - {format_timestamp(mid_start)}",
                narrative_summary="핵심 주제와 시청자가 얻을 결과를 초반에 직접 제시하며 관심을 유도합니다.",
                editing_style="빠른 컷 전환과 키워드 강조 자막 활용",
                visual_notes="초반 프레임에서 주제 관련 핵심 피사체/화면을 바로 노출합니다.",
                keyframe_urls=hook_frames,
            ),
            SectionBreakdown(
                section_title="본론 전개 및 핵심 포인트",
                start_sec=mid_start,
                end_sec=mid_end,
                timecode=f"{format_timestamp(mid_start)} - {format_timestamp(mid_end)}",
                narrative_summary="단계별 설명 또는 비교 사례를 중심으로 정보를 구조화해 전달합니다.",
                editing_style="챕터 구분 자막과 보충 화면(B-roll) 교차 편집",
                visual_notes="장면 전환 지점마다 핵심 설명 대상이 변경됩니다.",
                keyframe_urls=[kf.image_url for kf in keyframes if mid_start < kf.timestamp_sec <= mid_end][:4],
            ),
            SectionBreakdown(
                section_title="결론 요약 및 CTA",
                start_sec=mid_end,
                end_sec=round(total_sec, 1),
                timecode=f"{format_timestamp(mid_end)} - {format_timestamp(total_sec)}",
                narrative_summary="핵심 결론을 한 줄로 정리하고 댓글/구독 행동을 유도합니다.",
                editing_style="요약 카드 자막 및 안정적인 마무리 템포",
                visual_notes="마무리 정리 화면 구성",
                keyframe_urls=[kf.image_url for kf in keyframes if kf.timestamp_sec > mid_end][:3],
            ),
        ],
        total_duration_sec=total_sec,
    )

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
        view_count=selected_video.get("view_count"),
        like_count=selected_video.get("like_count"),
        comment_count=selected_video.get("comment_count"),
        analyzed_comment_count=len(comments),
        transcript_source=t_source,  # type: ignore[arg-type]
        transcript_summary=transcript_summary,
        transcript_text=str((transcript_res or {}).get("full_text", "")),
        clean_script_lines=_split_natural_sentences(str((transcript_res or {}).get("full_text", ""))),
        transcript_segments=[
            TranscriptSegment(
                start_sec=float(item.get("start", 0.0)),
                timecode=str(item.get("time", format_timestamp(float(item.get("start", 0.0))))),
                text=str(item.get("text", "")),
            )
            for item in (transcript_res or {}).get("segments", [])
            if str(item.get("text", "")).strip()
        ],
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
        vlm_calls_budget=max(1, min(vlm_calls_budget, config.max_vlm_calls)),
    )


VLM_CACHE_VERSION = 3


def _sample_evenly(items: list[KeyframeMeta], max_count: int) -> list[KeyframeMeta]:
    """첫 프레임(0%)부터 마지막 프레임(100%)까지 반드시 포함해 균등 선별합니다."""
    if len(items) <= max_count:
        return items
    if max_count <= 1:
        return [items[0]]
    step = (len(items) - 1) / float(max_count - 1)
    return [items[int(round(i * step))] for i in range(max_count)]


def _run_parallel_vlm_analysis(
    video_id: str,
    keyframes: list[KeyframeMeta],
) -> tuple[list[dict[str, Any]], int, int]:
    """추출된 전체 키프레임을 1회 최대 15장씩 시간순 청크로 분할해 병렬 VLM 전량 분석합니다 (최대 12회=180장)."""
    if not keyframes or not config.has_openai_key:
        return [], 0, 1

    batch_size = max(1, config.max_vlm_images_per_call)
    max_calls = max(1, config.max_vlm_calls)
    num_chunks = max(1, min(max_calls, math.ceil(len(keyframes) / float(batch_size))))

    cached_vlm = load_json_cache(video_id, "vlm_analysis.json")
    if (
        cached_vlm
        and cached_vlm.get("cache_version") == VLM_CACHE_VERSION
        and cached_vlm.get("results")
    ):
        cached_used = int(cached_vlm.get("vlm_calls_used", len(cached_vlm["results"])))
        cached_budget = int(cached_vlm.get("vlm_calls_budget", max(num_chunks, cached_used)))
        return cached_vlm["results"], cached_used, cached_budget

    max_ts = max(kf.timestamp_sec for kf in keyframes)
    tasks: list[dict[str, Any]] = []

    if num_chunks == 1:
        chosen = _sample_evenly(keyframes, batch_size)
        tasks.append(
            {
                "video_id_or_url": video_id,
                "start_sec": chosen[0].timestamp_sec,
                "end_sec": chosen[-1].timestamp_sec + 0.5,
                "focus_question": (
                    f"0초부터 끝({max_ts:.1f}초)까지 전체 영상의 초반 훅, 중반 전개, 결말/마무리 연출과 "
                    "화면 자막, 제품/브랜드 노출(뒷광고), 타인 얼굴(초상권), 저작권·과장·안전 리스크를 "
                    "타임스탬프와 frame_id 기준으로 전 구간 빠짐없이 요약하세요."
                ),
                "frame_ids": [kf.frame_id for kf in chosen],
            }
        )
    else:
        # 전체 키프레임을 num_chunks개 시간순 구간으로 균등 분할해 100% 커버
        total_kfs = len(keyframes)
        for chunk_idx in range(num_chunks):
            start_i = int(round(chunk_idx * total_kfs / float(num_chunks)))
            end_i = int(round((chunk_idx + 1) * total_kfs / float(num_chunks)))
            slice_kfs = keyframes[start_i:end_i]
            if not slice_kfs:
                continue
            chosen = _sample_evenly(slice_kfs, batch_size)
            seg_start = format_timestamp(chosen[0].timestamp_sec)
            seg_end = format_timestamp(chosen[-1].timestamp_sec)
            if chunk_idx == 0:
                role_hint = "영상 초반부(훅~초기 전개)의 시선 고정 장치, 화면 자막, 편집 스타일"
            elif chunk_idx == num_chunks - 1:
                role_hint = "영상 후반~결말부의 핵심 정리, CTA/마무리 연출, 화면 자막"
            else:
                role_hint = f"영상 중반 {chunk_idx + 1}/{num_chunks} 구간의 핵심 장면 전환, 소개 제품/포인트, 화면 자막"

            tasks.append(
                {
                    "video_id_or_url": video_id,
                    "start_sec": chosen[0].timestamp_sec,
                    "end_sec": chosen[-1].timestamp_sec + 0.5,
                    "focus_question": (
                        f"[{seg_start}~{seg_end}] {role_hint} 및 제품/브랜드 노출(뒷광고), "
                        "타인 얼굴(초상권), 저작권·과장·안전 리스크를 타임스탬프와 함께 간결하게 요약하세요."
                    ),
                    "frame_ids": [kf.frame_id for kf in chosen],
                }
            )

    planned_budget = max(1, len(tasks))
    results: list[dict[str, Any]] = []
    if len(tasks) == 1:
        res = analyze_visual_segments_tool.invoke(tasks[0])
        if res.get("ok"):
            results.append(res)
    else:
        with ThreadPoolExecutor(max_workers=min(4, len(tasks))) as pool:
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
            {
                "cache_version": VLM_CACHE_VERSION,
                "video_id": video_id,
                "vlm_calls_used": calls_used,
                "vlm_calls_budget": planned_budget,
                "results": results,
            },
        )
    return results, calls_used, planned_budget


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

    def _resolve_video_stats() -> dict[str, Optional[int]]:
        stats = {
            "view_count": selected_video.get("view_count"),
            "like_count": selected_video.get("like_count"),
            "comment_count": selected_video.get("comment_count"),
        }
        if (
            stats["like_count"] is None
            or stats["comment_count"] is None
            or stats["view_count"] is None
        ) and config.has_youtube_key:
            try:
                live_stats = fetch_video_statistics(video_id)
                for key in ("view_count", "like_count", "comment_count"):
                    if stats[key] is None and live_stats.get(key) is not None:
                        stats[key] = live_stats[key]
            except YouTubeAPIError:
                pass
        return stats

    if on_progress:
        on_progress(18, "Analysis Agent: 자막·키프레임·좋아요 상위 30개 댓글을 병렬로 수집 중입니다...")

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_transcript = pool.submit(fetch_transcript_tool.invoke, {"video_url": video_url})
        f_keyframes = pool.submit(extract_keyframes_tool.invoke, {"video_url": video_url})
        f_comments = pool.submit(
            fetch_top_comments_tool.invoke,
            {"video_url": video_url, "max_results": config.max_top_comments},
        )
        f_stats = pool.submit(_resolve_video_stats)
        transcript_res = f_transcript.result()
        keyframes_res = f_keyframes.result()
        comments_res = f_comments.result()
        resolved_stats = f_stats.result()

    selected_video = {**selected_video, **resolved_stats}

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
            f"Analysis Agent: 초고밀도 키프레임 {len(keyframes)}장 확보 완료 → 전 구간 병렬 VLM 시각 분석 중...",
        )

    vlm_results, vlm_calls, vlm_budget = _run_parallel_vlm_analysis(video_id, keyframes)

    if on_progress:
        on_progress(44, "Analysis Agent: 멀티모달 분석 리포트를 구조화 중입니다...")

    if config.has_openai_key:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
        from backend.graph.config import build_chat_openai_kwargs

        raw_comments = comments_res.get("comments", []) if comments_res.get("ok") else []
        top_30_comments = sorted(
            raw_comments,
            key=lambda c: int(c.get("like_count", 0)),
            reverse=True,
        )[:30]
        compact_comments = [
            {"likes": int(c.get("like_count", 0)), "text": str(c.get("text", ""))[:160]}
            for c in top_30_comments
        ]
        full_duration_sec = max(
            max((kf.timestamp_sec for kf in keyframes), default=0.0),
            float(selected_video.get("duration_seconds") or 0.0),
        )
        raw_full_text = str((transcript_res or {}).get("full_text", "")).strip()
        payload = {
            "video_title": video_title,
            "channel_name": channel_name,
            "category": category,
            "user_topic": user_topic or "미지정",
            "total_duration_sec": round(full_duration_sec, 1),
            "total_duration_label": format_timestamp(full_duration_sec),
            "trend_keywords": selected_video.get("trend_keywords", []),
            "recommend_reason": selected_video.get("reason", ""),
            "transcript_segments_full_timeline": (
                transcript_res.get("segments", []) if transcript_res.get("ok") else []
            ),
            "transcript_full_text": raw_full_text[:18000],
            "top_comments": compact_comments,
            # 처음(0%)부터 끝(100%)까지 추출된 전체 키프레임을 모두 전달
            "available_keyframes": [
                {"ts": kf.timestamp_label, "sec": kf.timestamp_sec, "url": kf.image_url}
                for kf in keyframes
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

        section_guide = (
            "8~12개"
            if full_duration_sec >= 900
            else ("7~10개" if full_duration_sec >= 480 else ("5~7개" if full_duration_sec >= 120 else "4~6개"))
        )
        human_prompt = (
            f"영상 전체 길이(00:00 ~ {format_timestamp(full_duration_sec)}, 총 {round(full_duration_sec, 1)}초)를 끝까지 반영해 "
            "정확하고 구체적인 한국어 분석 리포트를 생성하세요.\n\n"
            "[1. 장면 구성요소(sections) 작성 필수 규칙]\n"
            f"- 00:00부터 종료 시점({format_timestamp(full_duration_sec)})까지 영상 전체를 빠짐없이 커버하도록 {section_guide}로 세분화하세요.\n"
            "- 모든 구간의 `start_sec`와 `end_sec`는 반드시 0 이상, 전체 길이 이하이며 시간순으로 연속되어야 합니다(역전·초과 절대 금지).\n"
            "- '본론 전개'를 추상적으로 한 덩어리로 뭉뚱그리지 말고, 영상에서 소개하는 각 제품·포인트·시연 단계마다 별도 구간으로 나눠 풀어서 설명하세요.\n"
            "- 각 구간의 `narrative_summary`는 이 구간에서 화자가 구체적으로 무엇을 어떻게 설명·시연하는지 2~3문장으로 자세히 풀어서 작성하세요.\n"
            "- 각 구간의 `visual_notes`에는 카메라 구도, 화면 속 행동, 강조 자막/그래픽을 구체적으로 적으세요.\n\n"
            "[2. 대본 전문(clean_script_lines) 작성 필수 규칙]\n"
            "- 제공된 원본 자막(`transcript_full_text`, `transcript_segments_full_timeline`)을 바탕으로, "
            "**화자가 실제로 입으로 말한 대사를 한 문장(자연스러운 호흡)씩 끊어 리스트로 정리**하세요.\n"
            "- YouTube 자동자막이 단어 중간에서 끊어놓은 조각은 문장 단위로 자연스럽게 이어 붙이세요.\n"
            "- VLM 화면 분석(`vlm_visual_analyses`)에 나오는 실제 화면 자막을 참고해 명백한 음성인식 오타(예: '볼패임'→'볼펜이', '옆광대'→'녹강대', '중안부'→'중앙부', '리프팅 효과'→'리프팅 녹화')는 올바른 표기로 교정하세요.\n"
            "- 단, 원본 영상에 없는 새로운 대사를 지어내거나 요약하지 말고 화자의 실제 말 흐름을 그대로 살리세요. 자막 원문이 비어 있으면 빈 리스트 `[]`를 반환하세요.\n\n"
            "[3. 시청자 반응(audience_reaction_summary)]\n"
            f"- 제공된 좋아요 상위 {len(compact_comments)}개 댓글(`top_comments`)을 종합해 주요 긍정/공감 반응, 인상 깊은 포인트, 질문·아쉬움을 3~4문장으로 요약하세요.\n\n"
            f"{json.dumps(payload, ensure_ascii=False)}"
        )

        candidate_models = [config.pro_llm_model]
        for fallback_m in (config.llm_model, "gpt-5.4-mini"):
            if fallback_m and fallback_m not in candidate_models:
                candidate_models.append(fallback_m)

        llm_out: Any = None
        for model_name in candidate_models:
            try:
                structured_llm = ChatOpenAI(
                    **build_chat_openai_kwargs(
                        model_name,
                        api_key=config.openai_api_key,
                        temperature=0.1,
                        max_tokens=2400,
                    )
                ).with_structured_output(_AnalysisLLMOutput)
                result = structured_llm.invoke(
                    [
                        SystemMessage(content=ANALYSIS_STRUCTURED_PROMPT),
                        HumanMessage(content=human_prompt),
                    ]
                )
                if isinstance(result, _AnalysisLLMOutput) and result.sections:
                    llm_out = result
                    break
            except Exception as exc:  # noqa: BLE001
                logger.warning("Analysis structured LLM 실패 (model=%s): %s", model_name, exc)

        if isinstance(llm_out, _AnalysisLLMOutput):
            valid_urls = {kf.image_url for kf in keyframes}
            llm_out.hook_analysis.keyframe_urls = [
                u for u in llm_out.hook_analysis.keyframe_urls if u in valid_urls
            ]
            for sec in llm_out.sections:
                sec.keyframe_urls = [u for u in sec.keyframe_urls if u in valid_urls]
            normalized_sections = _normalize_sections(llm_out.sections, full_duration_sec)
            for hint in llm_out.potential_risk_hints:
                if hint.evidence_frame_url and hint.evidence_frame_url not in valid_urls:
                    hint.evidence_frame_url = keyframes[0].image_url if keyframes else None

            clean_lines = [line.strip() for line in (llm_out.clean_script_lines or []) if line and line.strip()]
            if not clean_lines and raw_full_text:
                clean_lines = _split_natural_sentences(raw_full_text)

            return AnalysisReport(
                video_id=video_id,
                video_url=video_url,
                video_title=video_title,
                channel_name=channel_name,
                view_count=resolved_stats.get("view_count"),
                like_count=resolved_stats.get("like_count"),
                comment_count=resolved_stats.get("comment_count"),
                analyzed_comment_count=len(compact_comments),
                transcript_source=transcript_source,  # type: ignore[arg-type]
                transcript_summary=llm_out.transcript_summary,
                transcript_text=raw_full_text,
                clean_script_lines=clean_lines,
                transcript_segments=[
                    TranscriptSegment(
                        start_sec=float(item.get("start", 0.0)),
                        timecode=str(item.get("time", format_timestamp(float(item.get("start", 0.0))))),
                        text=str(item.get("text", "")),
                    )
                    for item in (transcript_res or {}).get("segments", [])
                    if str(item.get("text", "")).strip()
                ],
                target_audience=llm_out.target_audience,
                tone_and_manner=llm_out.tone_and_manner,
                hook_analysis=llm_out.hook_analysis,
                sections=normalized_sections,
                editing_patterns=llm_out.editing_patterns,
                trend_relations=llm_out.trend_relations,
                success_factors=llm_out.success_factors,
                audience_reaction_summary=llm_out.audience_reaction_summary,
                potential_risk_hints=llm_out.potential_risk_hints,
                keyframes=keyframes,
                vlm_calls_used=min(vlm_calls, config.max_vlm_calls),
                vlm_calls_budget=max(1, min(vlm_budget, config.max_vlm_calls)),
            )

    visual_notes = "\n".join(str(r.get("visual_analysis", "")) for r in vlm_results)
    return _build_fallback_report(
        selected_video=selected_video,
        transcript_res=transcript_res,
        keyframes=keyframes,
        comments_res=comments_res,
        vlm_calls_used=vlm_calls,
        vlm_calls_budget=vlm_budget,
        visual_notes_text=visual_notes,
    )
