"""yt-dlp, youtube-transcript-api, PySceneDetect, OpenCV 키프레임 추출."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Optional, Sequence

from backend.graph.config import config
from backend.services.storage import (
    cleanup_temp_media,
    extract_video_id,
    format_timestamp,
    frame_path_to_url,
    frame_url_to_path,
    get_frames_dir,
    get_temp_dir,
    load_json_cache,
    save_json_cache,
)
from backend.services.stt_service import transcribe_audio


class MediaPipelineError(RuntimeError):
    """미디어 전처리 파이프라인 오류."""


def _fetch_youtube_transcript_segments(
    video_id: str,
    languages: Sequence[str] = ("ko", "en"),
) -> Optional[list[dict[str, Any]]]:
    """youtube-transcript-api (v0.6.x 및 v1.x 호환)로 자막을 우선 추출합니다."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError as exc:
        raise MediaPipelineError("youtube-transcript-api 패키지가 설치되어 있지 않습니다.") from exc

    raw_items: Any = None
    try:
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            raw_items = YouTubeTranscriptApi.get_transcript(video_id, languages=list(languages))
        else:
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id, languages=list(languages))
            raw_items = list(fetched)
    except Exception:
        return None

    segments: list[dict[str, Any]] = []
    for item in raw_items or []:
        if isinstance(item, dict):
            start = float(item.get("start", 0.0))
            duration = float(item.get("duration", 0.0))
            text = str(item.get("text", "")).strip()
        else:
            start = float(getattr(item, "start", 0.0))
            duration = float(getattr(item, "duration", 0.0))
            text = str(getattr(item, "text", "")).strip()
        if text:
            segments.append(
                {
                    "start": round(start, 2),
                    "duration": round(duration, 2),
                    "text": text.replace("\n", " "),
                }
            )
    return segments or None


def _download_audio_temp(video_url: str, temp_dir: Path, video_id: str) -> Path:
    """자막 없는 영상에 한해 yt-dlp로 오디오만 임시 다운로드합니다."""
    try:
        import yt_dlp
    except ImportError as exc:
        raise MediaPipelineError("yt-dlp 패키지가 설치되어 있지 않습니다.") from exc

    outtmpl = str(temp_dir / f"{video_id}_audio.%(ext)s")
    ydl_opts: dict[str, Any] = {
        "format": "bestaudio[ext=m4a]/bestaudio[ext=mp3]/bestaudio/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    if shutil.which("ffmpeg"):
        ydl_opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "64",
            }
        ]

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=True)
        duration = info.get("duration") if isinstance(info, dict) else None
        if duration and duration > config.max_video_duration_sec:
            raise MediaPipelineError(
                f"영상 길이({duration}초)가 허용 상한({config.max_video_duration_sec}초)을 초과했습니다."
            )

    candidates = list(temp_dir.glob(f"{video_id}_audio.*"))
    if not candidates:
        raise MediaPipelineError("yt-dlp 오디오 다운로드 결과 파일을 찾을 수 없습니다.")
    return candidates[0]


def fetch_transcript(
    video_url: str,
    preferred_languages: Sequence[str] = ("ko", "en"),
    use_cache: bool = True,
) -> dict[str, Any]:
    """자막 우선 추출 -> 없을 때만 오디오 추출 후 Whisper STT 수행 (임시 오디오 즉시 삭제)."""
    video_id = extract_video_id(video_url)

    if use_cache:
        cached = load_json_cache(video_id, "transcript.json")
        if cached and cached.get("segments"):
            return {**cached, "cached": True}

    segments = _fetch_youtube_transcript_segments(video_id, languages=preferred_languages)
    source = "youtube_transcript"

    if not segments:
        temp_dir = get_temp_dir(video_id)
        audio_path: Optional[Path] = None
        try:
            audio_path = _download_audio_temp(video_url, temp_dir, video_id)
            segments = transcribe_audio(audio_path, language=preferred_languages[0] if preferred_languages else "ko")
            source = "whisper_stt"
        finally:
            # 필수 제약 조건: 임시 mp3/m4a 즉시 삭제
            cleanup_temp_media([audio_path], temp_dir=temp_dir)

    full_text = " ".join(seg["text"] for seg in segments)
    payload = {
        "video_id": video_id,
        "video_url": video_url,
        "source": source,
        "segment_count": len(segments),
        "segments": segments,
        "full_text": full_text,
        "cached": False,
    }
    save_json_cache(video_id, "transcript.json", payload)
    return payload


def _download_lowres_video_temp(video_url: str, temp_dir: Path, video_id: str) -> tuple[Path, dict[str, Any]]:
    """yt-dlp로 480p 이하 저해상도 영상을 임시 다운로드합니다."""
    try:
        import yt_dlp
    except ImportError as exc:
        raise MediaPipelineError("yt-dlp 패키지가 설치되어 있지 않습니다.") from exc

    outtmpl = str(temp_dir / f"{video_id}.%(ext)s")
    # 키프레임 추출에는 오디오가 불필요하므로 360p/480p 단일 비디오 스트림을 우선 받아 빠르게 처리
    ydl_opts: dict[str, Any] = {
        "format": (
            "bestvideo[height<=360][ext=mp4]/best[height<=360][ext=mp4]/"
            "bestvideo[height<=480][ext=mp4]/best[height<=480][ext=mp4]/"
            "bestvideo[height<=480]/best[height<=480]/worst"
        ),
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(video_url, download=False)
        duration = info.get("duration") if isinstance(info, dict) else None
        if duration and duration > config.max_video_duration_sec:
            raise MediaPipelineError(
                f"영상 길이({duration}초)가 허용 상한({config.max_video_duration_sec}초)을 초과했습니다."
            )
        info = ydl.extract_info(video_url, download=True)

    candidates = [p for p in temp_dir.glob(f"{video_id}.*") if p.suffix.lower() in {".mp4", ".webm", ".mkv"}]
    if not candidates:
        raise MediaPipelineError("yt-dlp 저해상도 영상 다운로드 결과 파일을 찾을 수 없습니다.")
    meta = {
        "title": info.get("title", "") if isinstance(info, dict) else "",
        "duration": info.get("duration") if isinstance(info, dict) else None,
        "channel": info.get("channel") or info.get("uploader") if isinstance(info, dict) else "",
    }
    return candidates[0], meta


def _detect_scene_timestamps(video_path: Path) -> list[float]:
    """PySceneDetect(다운스케일+프레임 스킵)로 장면 전환 지점(초)을 빠르게 탐지합니다."""
    try:
        from scenedetect import ContentDetector, SceneManager, open_video

        video = open_video(str(video_path))
        scene_manager = SceneManager()
        scene_manager.add_detector(ContentDetector(threshold=27.0))
        scene_manager.auto_downscale = False
        scene_manager.downscale = 3
        scene_manager.detect_scenes(video=video, frame_skip=2)
        scenes = scene_manager.get_scene_list()

        timestamps: list[float] = []
        for start_time, end_time in scenes:
            start_s = start_time.get_seconds()
            end_s = end_time.get_seconds()
            sample_s = min(start_s + 0.4, (start_s + end_s) / 2.0)
            timestamps.append(round(sample_s, 2))
        return timestamps
    except Exception:
        return []


def _select_sample_timestamps(
    scene_timestamps: list[float],
    duration_sec: float,
    max_keyframes: int,
) -> list[float]:
    """초반 훅(0~15초)을 우선 확보하면서 전체 영상에서 고르게 타임스탬프를 선별합니다."""
    if duration_sec <= 0:
        return [0.0]

    hook_points = [t for t in [1.0, 4.0, 8.0, 13.0] if t < duration_sec]
    candidates = sorted(set([round(t, 2) for t in (hook_points + scene_timestamps) if 0.0 <= t < duration_sec]))

    if len(candidates) < min(6, max_keyframes):
        count = min(max_keyframes, max(4, int(duration_sec // 10) + 1))
        step = duration_sec / max(count, 1)
        uniform = [round(min(duration_sec - 0.5, i * step + 0.5), 2) for i in range(count)]
        candidates = sorted(set(candidates + [max(0.0, u) for u in uniform]))

    if len(candidates) <= max_keyframes:
        return candidates

    # 초반 훅 프레임 최대 4장은 유지하고 나머지는 균등 간격으로 다운샘플
    hook_selected = [t for t in candidates if t <= 15.0][:4]
    rest = [t for t in candidates if t > 15.0]
    remaining_slots = max(1, max_keyframes - len(hook_selected))
    if len(rest) <= remaining_slots:
        return sorted(hook_selected + rest)

    step = len(rest) / remaining_slots
    sampled_rest = [rest[min(len(rest) - 1, int(i * step))] for i in range(remaining_slots)]
    return sorted(set(hook_selected + sampled_rest))


def extract_keyframes(
    video_url: str,
    max_keyframes: Optional[int] = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """저해상도 다운로드 -> PySceneDetect/OpenCV 키프레임 추출·리사이징 -> 임시 mp4 즉시 삭제."""
    video_id = extract_video_id(video_url)
    target_max = max_keyframes or config.max_keyframes

    if use_cache:
        cached = load_json_cache(video_id, "keyframes.json")
        if cached and cached.get("keyframes"):
            all_exist = all(
                frame_url_to_path(kf.get("image_url", "")) is not None
                for kf in cached["keyframes"]
            )
            if all_exist:
                return {**cached, "cached": True}

    try:
        import cv2
    except ImportError as exc:
        raise MediaPipelineError("opencv-python-headless 패키지가 설치되어 있지 않습니다.") from exc

    temp_dir = get_temp_dir(video_id)
    frames_dir = get_frames_dir(video_id)
    video_path: Optional[Path] = None

    try:
        video_path, meta = _download_lowres_video_temp(video_url, temp_dir, video_id)
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise MediaPipelineError(f"OpenCV가 영상 파일을 열 수 없습니다: {video_path}")

        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
            duration_sec = (frame_count / fps) if (fps > 0 and frame_count > 0) else float(meta.get("duration") or 0.0)

            scene_timestamps = _detect_scene_timestamps(video_path)
            selected_timestamps = _select_sample_timestamps(scene_timestamps, duration_sec, target_max)

            keyframes: list[dict[str, Any]] = []
            for idx, ts in enumerate(selected_timestamps, start=1):
                cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue

                height, width = frame.shape[:2]
                if width > config.keyframe_max_width:
                    scale = config.keyframe_max_width / float(width)
                    new_w = config.keyframe_max_width
                    new_h = max(1, int(round(height * scale)))
                    frame = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
                    height, width = new_h, new_w

                frame_id = f"frame_{idx:03d}"
                filename = f"{frame_id}.jpg"
                out_path = frames_dir / filename
                cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82])

                keyframes.append(
                    {
                        "frame_id": frame_id,
                        "timestamp_sec": round(ts, 2),
                        "timestamp_label": format_timestamp(ts),
                        "scene_index": idx - 1,
                        "image_url": frame_path_to_url(video_id, filename),
                        "width": int(width),
                        "height": int(height),
                    }
                )
        finally:
            cap.release()
    finally:
        # 필수 제약 조건: 임시 mp4 즉시 삭제
        cleanup_temp_media([video_path], temp_dir=temp_dir)

    payload = {
        "video_id": video_id,
        "video_url": video_url,
        "video_title": meta.get("title", ""),
        "duration_sec": round(duration_sec, 2),
        "keyframe_count": len(keyframes),
        "keyframes": keyframes,
        "cached": False,
    }
    save_json_cache(video_id, "keyframes.json", payload)
    return payload
