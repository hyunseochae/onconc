"""5번 Analysis Agent 툴콜링(Pass-by-Reference, VLM 최대 2회 제한, 구조화 출력) 검증 테스트."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.agents.analysis.node import analysis_node
from backend.schemas.analysis import AnalysisReport
from backend.services import storage
from backend.tools import media_tools, vision_tools

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_vlm_budget_enforces_max_two_calls_and_ten_images(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(storage, "MEDIA_ROOT", tmp_path)
    video_id = "vlm_budget01"
    frames_dir = storage.get_frames_dir(video_id)

    keyframes = []
    for i in range(1, 16):
        fname = f"frame_{i:03d}.jpg"
        (frames_dir / fname).write_bytes(b"\xff\xd8\xff\xd9")
        keyframes.append(
            {
                "frame_id": f"frame_{i:03d}",
                "timestamp_sec": float(i * 2),
                "timestamp_label": storage.format_timestamp(i * 2),
                "scene_index": i - 1,
                "image_url": storage.frame_path_to_url(video_id, fname),
            }
        )
    storage.save_json_cache(video_id, "keyframes.json", {"video_id": video_id, "keyframes": keyframes})

    captured_counts: list[int] = []

    def _fake_vlm(keyframes, focus_question, segment_label=""):
        captured_counts.append(len(keyframes))
        return {
            "segment_label": segment_label,
            "analyzed_count": len(keyframes),
            "analyzed_frame_urls": [k["image_url"] for k in keyframes],
            "detail": "low",
            "visual_analysis": "테스트 시각 분석 결과",
        }

    monkeypatch.setattr(vision_tools, "analyze_keyframes_with_vlm", _fake_vlm)
    vision_tools.reset_vlm_budget()

    res1 = vision_tools.analyze_visual_segments_tool.invoke(
        {"video_id_or_url": video_id, "start_sec": 0, "end_sec": 30, "focus_question": "초반 훅 분석"}
    )
    res2 = vision_tools.analyze_visual_segments_tool.invoke(
        {"video_id_or_url": video_id, "start_sec": 10, "end_sec": 30, "focus_question": "중반 리스크 분석"}
    )
    res3 = vision_tools.analyze_visual_segments_tool.invoke(
        {"video_id_or_url": video_id, "start_sec": 20, "end_sec": 30, "focus_question": "3회차 차단 테스트"}
    )

    assert res1["ok"] is True
    assert res2["ok"] is True
    assert res3["ok"] is False
    assert "최대 2회" in res3["error"]
    assert all(c <= 10 for c in captured_counts)


def test_media_tool_returns_structured_error_instead_of_raising(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _boom(*args, **kwargs):
        raise RuntimeError("네트워크 차단 시뮬레이션")

    monkeypatch.setattr(media_tools, "fetch_transcript", _boom)
    res = media_tools.fetch_transcript_tool.invoke({"video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
    assert res["ok"] is False
    assert "error" in res and "hint" in res


def test_analysis_node_produces_valid_analysis_report_in_fallback_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(storage, "MEDIA_ROOT", tmp_path)
    selected_video = json.loads((FIXTURES_DIR / "mock_selected_video.json").read_text(encoding="utf-8"))
    video_id = selected_video["video_id"]

    frames_dir = storage.get_frames_dir(video_id)
    (frames_dir / "frame_001.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    storage.save_json_cache(
        video_id,
        "transcript.json",
        {
            "video_id": video_id,
            "video_url": selected_video["url"],
            "source": "youtube_transcript",
            "segment_count": 1,
            "segments": [{"start": 0.0, "duration": 5.0, "text": "오늘은 가성비 제품 추천 리뷰를 비교해보겠습니다."}],
            "full_text": "오늘은 가성비 제품 추천 리뷰를 비교해보겠습니다.",
        },
    )
    storage.save_json_cache(
        video_id,
        "keyframes.json",
        {
            "video_id": video_id,
            "video_url": selected_video["url"],
            "video_title": selected_video["title"],
            "duration_sec": 365.0,
            "keyframe_count": 1,
            "keyframes": [
                {
                    "frame_id": "frame_001",
                    "timestamp_sec": 2.0,
                    "timestamp_label": "00:02",
                    "scene_index": 0,
                    "image_url": storage.frame_path_to_url(video_id, "frame_001.jpg"),
                    "width": 768,
                    "height": 432,
                }
            ],
        },
    )

    # OpenAI 키 비활성화 상태로 fallback 경로 검증
    from backend.agents.analysis import agent as analysis_agent_mod
    from backend.graph.config import GraphConfig

    monkeypatch.setattr(analysis_agent_mod, "config", GraphConfig(openai_api_key=None, youtube_api_key=None))

    state_out = asyncio.run(
        analysis_node(
            {
                "category": "IT 리뷰",
                "user_topic": "가성비 무선 키보드 비교",
                "selected_video": selected_video,
            }
        )
    )
    report = AnalysisReport.model_validate(state_out["analysis_report"])
    assert report.video_id == video_id
    assert report.transcript_source == "youtube_transcript"
    assert len(report.keyframes) == 1
    assert report.keyframes[0].image_url == f"/media/{video_id}/frames/frame_001.jpg"
