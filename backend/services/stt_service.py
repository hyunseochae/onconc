"""자막 없는 영상 전용 Whisper STT 래퍼."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from backend.graph.config import config


class STTServiceError(RuntimeError):
    """Whisper STT 처리 실패 예외."""


def transcribe_audio(audio_path: Path, language: Optional[str] = "ko") -> list[dict[str, Any]]:
    """오디오 파일(.mp3/.m4a)을 OpenAI Whisper로 텍스트 세그먼트 목록으로 변환합니다.

    반환 형식: [{"start": float, "duration": float, "text": str}, ...]
    """
    if not audio_path.exists():
        raise STTServiceError(f"오디오 파일을 찾을 수 없습니다: {audio_path}")
    if not config.has_openai_key:
        raise STTServiceError("OPENAI_API_KEY가 설정되어 있지 않아 Whisper STT를 실행할 수 없습니다.")

    # OpenAI Whisper 단일 업로드 제한(25MB) 사전 확인
    size_mb = audio_path.stat().st_size / (1024 * 1024)
    if size_mb > 24.5:
        raise STTServiceError(
            f"오디오 파일 크기({size_mb:.1f}MB)가 Whisper 제한(25MB)을 초과했습니다."
        )

    try:
        from openai import OpenAI

        client = OpenAI(api_key=config.openai_api_key)
        with audio_path.open("rb") as audio_file:
            kwargs: dict[str, Any] = {
                "model": config.stt_model,
                "file": audio_file,
                "response_format": "verbose_json",
            }
            if language:
                kwargs["language"] = language
            response = client.audio.transcriptions.create(**kwargs)

        raw_segments = getattr(response, "segments", None) or []
        segments: list[dict[str, Any]] = []
        for seg in raw_segments:
            if isinstance(seg, dict):
                start = float(seg.get("start", 0.0))
                end = float(seg.get("end", start))
                text = str(seg.get("text", "")).strip()
            else:
                start = float(getattr(seg, "start", 0.0))
                end = float(getattr(seg, "end", start))
                text = str(getattr(seg, "text", "")).strip()
            if text:
                segments.append(
                    {
                        "start": round(start, 2),
                        "duration": round(max(0.0, end - start), 2),
                        "text": text,
                    }
                )

        if not segments:
            full_text = str(getattr(response, "text", "") or "").strip()
            if full_text:
                segments.append({"start": 0.0, "duration": 0.0, "text": full_text})
        return segments
    except Exception as exc:
        raise STTServiceError(f"Whisper STT 변환 중 오류 발생: {exc}") from exc
