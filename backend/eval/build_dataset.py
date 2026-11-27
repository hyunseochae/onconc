"""평가용 데이터셋 생성: 카테고리별 추천 영상 → 5단계 분석 → 7단계 리스크 → ShootingScriptRequest.

최종 리포트 화면(AnalysisSummaryCard)과 같은 규칙으로 스토리보드 장면을 계산해, 실제 버튼 입력과 같은 요청을 만듭니다.

실행:
    python -m backend.eval.build_dataset                       # 기본 5개 카테고리 × 1개
    python -m backend.eval.build_dataset --length 30 --out backend/eval/data/pilot.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any, Optional

from backend.agents.analysis.agent import run_analysis_agent
from backend.agents.risk.node import risk_node
from backend.schemas.analysis import AnalysisReport
from backend.schemas.risk import RiskReport
from backend.schemas.shooting_script import ShootingScriptRequest, StoryboardSceneInput
from backend.tools.discovery_tools import search_trending_videos_tool

EVAL_DIR = Path(__file__).resolve().parent
DEFAULT_OUT = EVAL_DIR / "data" / "pilot.jsonl"
DEFAULT_CATEGORIES = ["IT 리뷰", "요리", "뷰티", "재테크", "운동"]
SCENE_COUNTS = {20: 4, 30: 6, 45: 8}


def _clock(sec: float) -> str:
    s = max(0, int(sec))
    return f"{s // 60:02d}:{s % 60:02d}"


def scenes_from_report(report: AnalysisReport, duration: Optional[float], length: int = 30) -> list[StoryboardSceneInput]:
    """frontend AnalysisSummaryCard의 스토리보드 장면 계산을 그대로 옮긴 함수."""
    n = SCENE_COUNTS.get(length, 6)
    if not report.sections and not report.keyframes:
        return []
    source_duration = duration or (report.sections[-1].end_sec if report.sections else 0)
    scenes = []
    for i in range(n):
        out_start, out_end = length * i / n, length * (i + 1) / n
        src = 0 if n == 1 else source_duration * i / (n - 1)
        section = min(report.sections, key=lambda c: abs((c.start_sec + c.end_sec) / 2 - src)) if report.sections else None
        frame = min(report.keyframes, key=lambda k: abs(k.timestamp_sec - src)) if report.keyframes else None
        utter = " ".join(
            s.text for s in report.transcript_segments if max(0, src - 2) <= s.start_sec <= src + max(3, length / n)
        )
        src_end = min(source_duration, src + (out_end - out_start))
        scenes.append(
            StoryboardSceneInput(
                scene_no=i + 1,
                time_range=f"{round(out_start)}초–{round(out_end)}초",
                source_timecode=f"{_clock(src)}–{_clock(src_end)}",
                section_title=section.section_title if section else "",
                original_analysis=section.narrative_summary if section else "",
                filming_reference=section.visual_notes if section else "",
                original_utterance=utter[:400],
                keyframe_url=frame.image_url if frame else None,
                keyframe_label=frame.timestamp_label if frame else None,
            )
        )
    return scenes


def build_request(
    report: AnalysisReport, risk: RiskReport, video: dict[str, Any], category: str, user_topic: Optional[str], length: int
) -> ShootingScriptRequest:
    return ShootingScriptRequest(
        category=category,
        user_topic=user_topic,
        video_title=report.video_title,
        channel_name=report.channel_name,
        video_url=video.get("url"),
        target_length_sec=length,
        hook_type=report.hook_analysis.hook_type,
        hook_summary=report.hook_analysis.summary,
        success_factors=report.success_factors,
        tone_and_manner=report.tone_and_manner,
        target_audience=report.target_audience,
        scenes=scenes_from_report(report, video.get("duration_seconds"), length),
        risk_report=risk,
    )


def _pick_video(category: str, min_sec: int, max_sec: int) -> Optional[dict[str, Any]]:
    res = search_trending_videos_tool.invoke({"category": category, "user_topic": None, "max_results": 10})
    for v in res.get("videos", []) if res.get("ok") else []:
        d = v.get("duration_seconds") or 0
        if min_sec <= d <= max_sec:
            return v
    return None


def _video_from_id(video_id: str) -> dict[str, Any]:
    """YouTube Data API 한도와 무관하게 yt-dlp 메타데이터로 영상 정보를 만듭니다."""
    import yt_dlp

    url = f"https://www.youtube.com/watch?v={video_id}"
    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "no_warnings": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return {
        "video_id": video_id,
        "url": url,
        "title": info.get("title", ""),
        "channel_name": info.get("uploader") or info.get("channel") or "",
        "thumbnail_url": info.get("thumbnail"),
        "duration_seconds": info.get("duration"),
        "view_count": info.get("view_count"),
    }


def build_sample(
    category: str, length: int, min_sec: int, max_sec: int, video_id: Optional[str] = None
) -> Optional[dict[str, Any]]:
    video = _video_from_id(video_id) if video_id else _pick_video(category, min_sec, max_sec)
    if video is None:
        print(f"[skip] {category}: {min_sec}~{max_sec}초 영상 없음")
        return None
    video.setdefault("reason", "eval")
    video.setdefault("trend_keywords", [category])
    print(f"[analyze] {category}: {video['video_id']} ({video.get('duration_seconds')}s) {video['title'][:40]}")
    report = run_analysis_agent(selected_video=video, category=category, user_topic=None)
    state = {"category": category, "user_topic": None, "selected_video": video, "analysis_report": report.model_dump()}
    risk = RiskReport.model_validate(asyncio.run(risk_node(state))["risk_report"])  # type: ignore[arg-type]
    request = build_request(report, risk, video, category, None, length)
    return {
        "sample_id": f"{category}-{video['video_id']}",
        "category": category,
        "video_id": video["video_id"],
        "analysis_is_mock": bool(getattr(report, "is_mock", False)),
        "request": json.loads(request.model_dump_json()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--categories", nargs="*", default=DEFAULT_CATEGORIES)
    parser.add_argument("--length", type=int, default=30, choices=[20, 30, 45])
    parser.add_argument("--min-sec", type=int, default=60)
    parser.add_argument("--max-sec", type=int, default=900)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--video", action="append", default=[], help="검색 대신 직접 지정: 카테고리=video_id (여러 번 가능)")
    args = parser.parse_args()
    explicit = dict(item.split("=", 1) for item in args.video)
    if explicit:
        args.categories = list(explicit)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.out.is_file():
        done = {json.loads(l)["category"] for l in args.out.read_text(encoding="utf-8").splitlines() if l.strip()}
    with args.out.open("a", encoding="utf-8") as f:
        for category in args.categories:
            if category in done:
                print(f"[have] {category}")
                continue
            sample = build_sample(category, args.length, args.min_sec, args.max_sec, explicit.get(category))
            if sample:
                f.write(json.dumps(sample, ensure_ascii=False) + "\n")
                f.flush()
    print(f"저장: {args.out}")


if __name__ == "__main__":
    main()
