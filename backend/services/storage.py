"""video_id 추출, backend/media 절대경로 관리, 캐시 로드/저장, 임시 mp4/mp3 삭제."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import parse_qs, urlparse

# 필수 제약 조건: cwd와 무관하게 backend/media/ 고정 참조
MEDIA_ROOT: Path = Path(__file__).resolve().parents[1] / "media"

_VIDEO_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{6,64}$")


def ensure_media_root() -> Path:
    """MEDIA_ROOT 디렉토리가 존재하도록 보장합니다."""
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    return MEDIA_ROOT


def extract_video_id(url_or_id: str) -> str:
    """YouTube URL 또는 video_id 문자열에서 안전한 video_id를 추출합니다."""
    raw = (url_or_id or "").strip()
    if not raw:
        raise ValueError("video_url 또는 video_id가 비어 있습니다.")

    candidate = raw
    if "://" in raw or "youtu" in raw:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.netloc or "").lower()
        path_parts = [p for p in parsed.path.split("/") if p]

        if "youtu.be" in host and path_parts:
            candidate = path_parts[0]
        elif "youtube.com" in host or "youtube-nocookie.com" in host:
            qs = parse_qs(parsed.query)
            if "v" in qs and qs["v"]:
                candidate = qs["v"][0]
            elif len(path_parts) >= 2 and path_parts[0] in {"shorts", "embed", "live", "v"}:
                candidate = path_parts[1]

    candidate = candidate.split("?")[0].split("&")[0].strip()
    if not _VIDEO_ID_PATTERN.match(candidate):
        # 비정상 문자가 섞여 있으면 안전한 slug로 정제 (경로 이탈 방지)
        sanitized = re.sub(r"[^A-Za-z0-9_-]", "", candidate)[:64]
        if len(sanitized) < 4:
            raise ValueError(f"유효한 YouTube video_id를 추출할 수 없습니다: {url_or_id}")
        return sanitized
    return candidate


def get_video_dir(video_id: str) -> Path:
    """특정 영상의 미디어 루트 디렉토리 (backend/media/{video_id})를 반환합니다."""
    safe_id = extract_video_id(video_id)
    path = ensure_media_root() / safe_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_frames_dir(video_id: str) -> Path:
    """추출된 키프레임 저장 디렉토리 (backend/media/{video_id}/frames)를 반환합니다."""
    frames_dir = get_video_dir(video_id) / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    return frames_dir


def get_temp_dir(video_id: str) -> Path:
    """임시 다운로드(.mp4/.mp3)용 디렉토리를 반환합니다."""
    temp_dir = get_video_dir(video_id) / "_tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    return temp_dir


def frame_path_to_url(video_id: str, filename: str) -> str:
    """키프레임 파일명을 FastAPI /media 정적 URL로 변환합니다."""
    safe_id = extract_video_id(video_id)
    safe_name = Path(filename).name
    return f"/media/{safe_id}/frames/{safe_name}"


def frame_url_to_path(image_url: str) -> Optional[Path]:
    """/media/{video_id}/frames/{filename} URL을 로컬 절대경로로 안전하게 변환합니다."""
    if not image_url:
        return None
    normalized = image_url.strip()
    if normalized.startswith("/media/"):
        rel = normalized[len("/media/") :]
    elif normalized.startswith("media/"):
        rel = normalized[len("media/") :]
    else:
        return None

    resolved = (ensure_media_root() / rel).resolve()
    media_root_resolved = ensure_media_root().resolve()
    try:
        resolved.relative_to(media_root_resolved)
    except ValueError:
        return None
    return resolved if resolved.exists() and resolved.is_file() else None


def load_json_cache(video_id: str, filename: str) -> Optional[dict[str, Any]]:
    """backend/media/{video_id}/{filename} JSON 캐시를 로드합니다."""
    cache_path = get_video_dir(video_id) / Path(filename).name
    if not cache_path.exists():
        return None
    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def save_json_cache(video_id: str, filename: str, payload: dict[str, Any]) -> Path:
    """backend/media/{video_id}/{filename}에 JSON 캐시를 저장합니다."""
    cache_path = get_video_dir(video_id) / Path(filename).name
    cache_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cache_path


def cleanup_temp_media(paths: Iterable[Optional[Path]], temp_dir: Optional[Path] = None) -> None:
    """임시 .mp4/.mp3 파일과 빈 임시 디렉토리를 즉시 삭제합니다."""
    for path in paths:
        if path is None:
            continue
        try:
            if path.exists() and path.is_file():
                path.unlink()
        except OSError:
            pass

    if temp_dir is not None and temp_dir.exists() and temp_dir.is_dir():
        for leftover in temp_dir.glob("*"):
            if leftover.suffix.lower() in {".mp4", ".mp3", ".m4a", ".wav", ".webm", ".part", ".ytdl"}:
                try:
                    leftover.unlink()
                except OSError:
                    pass
        try:
            temp_dir.rmdir()
        except OSError:
            pass


def format_timestamp(seconds: float) -> str:
    """초 단위 시간을 MM:SS 또는 HH:MM:SS 문자열로 변환합니다."""
    total = max(0, int(round(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
