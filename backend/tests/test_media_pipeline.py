"""전처리 파이프라인 단독 검증 테스트 (경로 고정, 임시 파일 즉시 삭제, 캐시 재사용)."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.services import media_pipeline, storage


def test_media_root_is_fixed_to_backend_media() -> None:
    expected = Path(__file__).resolve().parents[1] / "media"
    assert storage.MEDIA_ROOT == expected


def test_extract_video_id_variants() -> None:
    assert storage.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=10s") == "dQw4w9WgXcQ"
    assert storage.extract_video_id("https://youtu.be/jNQXAC9IVRw?si=abc") == "jNQXAC9IVRw"
    assert storage.extract_video_id("https://www.youtube.com/shorts/aqz-KE-bpKQ") == "aqz-KE-bpKQ"
    assert storage.extract_video_id("M7lc1UVf-VE") == "M7lc1UVf-VE"


def test_frame_url_to_path_blocks_path_traversal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage, "MEDIA_ROOT", tmp_path)
    frames_dir = storage.get_frames_dir("vid123456")
    frame_file = frames_dir / "frame_001.jpg"
    frame_file.write_bytes(b"fake-jpg")

    url = storage.frame_path_to_url("vid123456", "frame_001.jpg")
    assert url == "/media/vid123456/frames/frame_001.jpg"
    assert storage.frame_url_to_path(url) == frame_file.resolve()
    assert storage.frame_url_to_path("/media/../../etc/passwd") is None


def test_cleanup_temp_media_deletes_mp4_and_mp3(tmp_path: Path) -> None:
    temp_dir = tmp_path / "_tmp"
    temp_dir.mkdir()
    mp4 = temp_dir / "test.mp4"
    mp3 = temp_dir / "test.mp3"
    mp4.write_bytes(b"00")
    mp3.write_bytes(b"11")

    storage.cleanup_temp_media([mp4, mp3], temp_dir=temp_dir)
    assert not mp4.exists()
    assert not mp3.exists()
    assert not temp_dir.exists()


def test_fetch_transcript_reuses_cache_without_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage, "MEDIA_ROOT", tmp_path)
    cached_payload = {
        "video_id": "cache_vid01",
        "video_url": "https://www.youtube.com/watch?v=cache_vid01",
        "source": "youtube_transcript",
        "segment_count": 1,
        "segments": [{"start": 0.0, "duration": 3.0, "text": "캐시된 자막입니다."}],
        "full_text": "캐시된 자막입니다.",
    }
    storage.save_json_cache("cache_vid01", "transcript.json", cached_payload)

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("캐시가 존재할 때는 외부 다운로드를 호출하면 안 됩니다.")

    monkeypatch.setattr(media_pipeline, "_fetch_youtube_transcript_segments", _fail_if_called)
    result = media_pipeline.fetch_transcript("https://www.youtube.com/watch?v=cache_vid01")
    assert result["cached"] is True
    assert result["full_text"] == "캐시된 자막입니다."


def test_select_sample_timestamps_preserves_hook_and_respects_max() -> None:
    scenes = [float(i * 5) for i in range(1, 50)]
    selected = media_pipeline._select_sample_timestamps(scenes, duration_sec=300.0, max_keyframes=12)
    assert len(selected) <= 12
    assert any(t <= 15.0 for t in selected)


def test_compute_adaptive_keyframe_count_scales_with_duration() -> None:
    assert media_pipeline.compute_adaptive_keyframe_count(30.0) == 12
    assert media_pipeline.compute_adaptive_keyframe_count(60.0) == 24
    assert media_pipeline.compute_adaptive_keyframe_count(300.0) == 60
    assert media_pipeline.compute_adaptive_keyframe_count(600.0) == 120
    assert media_pipeline.compute_adaptive_keyframe_count(1200.0) == 180
    assert media_pipeline.compute_adaptive_keyframe_count(2400.0) == 180

    # 10분 영상에서 장면전환이 적어도 120장 균등 추출 보장
    selected_10m = media_pipeline._select_sample_timestamps([10.0, 200.0], duration_sec=600.0, max_keyframes=120)
    assert len(selected_10m) == 120
    assert selected_10m[-1] >= 599.0
