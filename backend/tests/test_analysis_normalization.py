"""Analysis Agent 장면 타임라인 정규화 및 대본 문장 분리 단위 테스트."""

from __future__ import annotations

from backend.agents.analysis.agent import (
    _build_fallback_report,
    _normalize_sections,
    _split_natural_sentences,
)
from backend.schemas.analysis import KeyframeMeta, SectionBreakdown


def test_normalize_sections_fixes_backwards_and_overflow_timelines() -> None:
    broken = [
        SectionBreakdown(section_title="훅", start_sec=0.0, end_sec=2.0, timecode="00:00 - 00:02", narrative_summary="a"),
        SectionBreakdown(section_title="본론", start_sec=2.0, end_sec=12.0, timecode="00:02 - 00:12", narrative_summary="b"),
        SectionBreakdown(section_title="마무리", start_sec=12.0, end_sec=8.0, timecode="00:12 - 00:08", narrative_summary="c"),
    ]
    fixed = _normalize_sections(broken, total_duration_sec=9.0)
    assert len(fixed) == 3
    for idx, sec in enumerate(fixed):
        assert 0.0 <= sec.start_sec <= sec.end_sec <= 9.0
        if idx > 0:
            assert sec.start_sec >= fixed[idx - 1].end_sec
    assert fixed[-1].end_sec == 9.0


def test_fallback_report_short_video_has_valid_monotonic_timeline() -> None:
    kfs = [
        KeyframeMeta(frame_id="frame_001", timestamp_sec=0.4, timestamp_label="00:00", scene_index=0, image_url="/media/v/frames/frame_001.jpg"),
        KeyframeMeta(frame_id="frame_012", timestamp_sec=8.7, timestamp_label="00:09", scene_index=11, image_url="/media/v/frames/frame_012.jpg"),
    ]
    report = _build_fallback_report(
        selected_video={"video_id": "v", "url": "https://youtu.be/v", "title": "블러셔 팁", "duration_seconds": 9},
        transcript_res={
            "ok": True,
            "source": "youtube_transcript",
            "full_text": "블러셔를 여기에 바르면 중안부가 짧아 보이고 블러셔를 여기에 바르면 리프팅 효과가 있고 이거 왜 안 해요?",
            "segments": [],
        },
        keyframes=kfs,
        comments_res={"ok": False, "comments": []},
        vlm_calls_used=1,
    )
    for sec in report.sections:
        assert 0.0 <= sec.start_sec <= sec.end_sec <= 9.0
    assert report.clean_script_lines
    assert len(report.clean_script_lines) >= 2


def test_split_natural_sentences_splits_korean_clauses_cleanly() -> None:
    raw = "블러셔를 여기에 바르면 중안부가 짧아 보이고 블러셔를 여기에 바르면 얼굴 리프팅 효과가 있고 블러셔를 여기에 바르면 볼패임이 해결되고 이거 왜 안 해요?"
    lines = _split_natural_sentences(raw)
    assert len(lines) >= 3
    assert all(not line.endswith("블러셔를") for line in lines)
