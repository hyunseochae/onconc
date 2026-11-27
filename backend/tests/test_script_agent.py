"""6번 Script Agent 영상 길이별 스토리보드 씬 수 스케일링 및 키프레임 매핑 테스트."""

from __future__ import annotations

import json
from pathlib import Path

from backend.agents.script.agent import (
    _build_mock_script,
    compute_storyboard_scene_plan,
)
from backend.schemas.analysis import AnalysisReport

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_storyboard_scene_count_scales_with_video_duration() -> None:
    short_plan = compute_storyboard_scene_plan(45)
    mid_plan = compute_storyboard_scene_plan(300)
    long_plan = compute_storyboard_scene_plan(900)  # 15분 영상

    assert short_plan["min_scenes"] == 4
    assert mid_plan["min_scenes"] >= 8
    assert long_plan["min_scenes"] >= 12
    assert long_plan["max_scenes"] >= 15


def test_mock_script_generates_12_plus_scenes_for_15min_video() -> None:
    analysis = AnalysisReport.model_validate(
        json.loads((FIXTURES_DIR / "mock_analysis_report.json").read_text(encoding="utf-8"))
    )
    script_15m = _build_mock_script(
        analysis_report=analysis,
        category="IT 리뷰",
        user_topic="가성비 무선 키보드 15분 심층 비교",
        duration_seconds=900,
    )
    assert len(script_15m.sections) >= 12
    assert script_15m.sections[0].timecode.startswith("00:00")
    assert script_15m.sections[-1].timecode.endswith("15:00")
    assert all(sec.reference_frame_url and sec.subtitle_text for sec in script_15m.sections)
