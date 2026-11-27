"""asyncio.Semaphore 기반 동시 영상 분석 수 제한 및 작업 상태 관리."""

from __future__ import annotations

import asyncio
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import AsyncIterator, Literal, Optional

from backend.graph.config import config

JobStatus = Literal["queued", "running", "completed", "failed"]


@dataclass
class AnalysisJob:
    job_id: str
    video_id: str
    status: JobStatus = "queued"
    current_step: str = "queued"
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    error: Optional[str] = None


class JobManager:
    """동시 실행되는 무거운 미디어/에이전트 분석 수를 asyncio.Semaphore로 제어합니다."""

    def __init__(self, max_concurrent: int = 2) -> None:
        self._max_concurrent = max(1, max_concurrent)
        self._semaphore = asyncio.Semaphore(self._max_concurrent)
        self._jobs: dict[str, AnalysisJob] = {}
        self._active_count = 0

    def create_job(self, video_id: str) -> AnalysisJob:
        job_id = uuid.uuid4().hex[:12]
        job = AnalysisJob(job_id=job_id, video_id=video_id)
        self._jobs[job_id] = job
        # 메모리 누적 방지: 최근 100개 작업만 유지
        if len(self._jobs) > 100:
            oldest_key = next(iter(self._jobs))
            self._jobs.pop(oldest_key, None)
        return job

    def update_job(
        self,
        job_id: str,
        *,
        status: Optional[JobStatus] = None,
        current_step: Optional[str] = None,
        error: Optional[str] = None,
    ) -> None:
        job = self._jobs.get(job_id)
        if not job:
            return
        if status is not None:
            job.status = status
        if current_step is not None:
            job.current_step = current_step
        if error is not None:
            job.error = error
        job.updated_at = datetime.now(timezone.utc).isoformat()

    def get_job(self, job_id: str) -> Optional[AnalysisJob]:
        return self._jobs.get(job_id)

    def stats(self) -> dict[str, int]:
        return {
            "max_concurrent": self._max_concurrent,
            "active_jobs": self._active_count,
            "tracked_jobs": len(self._jobs),
        }

    @asynccontextmanager
    async def acquire_slot(self, job_id: str) -> AsyncIterator[None]:
        self.update_job(job_id, status="queued", current_step="queued")
        async with self._semaphore:
            self._active_count += 1
            self.update_job(job_id, status="running", current_step="analysis")
            try:
                yield
            except Exception as exc:
                self.update_job(job_id, status="failed", error=str(exc))
                raise
            finally:
                self._active_count = max(0, self._active_count - 1)


job_manager = JobManager(max_concurrent=config.max_concurrent_jobs)
