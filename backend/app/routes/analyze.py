"""POST /api/analyze (4~7번: 선택 영상 -> SSE 스트리밍으로 5,6,7번 결과 전송)."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from backend.agents.analysis.agent import run_analysis_agent
from backend.agents.risk.node import risk_node
from backend.agents.script.node import script_node
from backend.app.job_manager import job_manager
from backend.schemas.analysis import AnalyzeRequest

router = APIRouter(prefix="/api", tags=["analyze"])


def _format_sse(event: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


@router.post("/analyze")
async def analyze_selected_video(request: AnalyzeRequest) -> StreamingResponse:
    """선택된 1개 영상에 대해 5(Analysis) -> 6(Script) -> 7(Risk) 단계를 실시간 SSE로 스트리밍합니다."""
    job = job_manager.create_job(video_id=request.selected_video.video_id)

    async def event_stream() -> AsyncIterator[str]:
        yield _format_sse(
            "status",
            {
                "job_id": job.job_id,
                "step": "queued",
                "progress": 5,
                "message": "분석 작업 대기열에 등록되었습니다...",
            },
        )

        try:
            async with job_manager.acquire_slot(job.job_id):
                yield _format_sse(
                    "status",
                    {
                        "job_id": job.job_id,
                        "step": "analysis",
                        "progress": 12,
                        "message": "5단계: 분석 파이프라인을 시작합니다...",
                    },
                )

                # 5단계: analysis 진행 중 세부 단계(18% -> 32% -> 44%)를 실시간 SSE로 전송
                loop = asyncio.get_running_loop()
                progress_queue: asyncio.Queue[tuple[int, str] | None] = asyncio.Queue()

                def _emit_progress(pct: int, msg: str) -> None:
                    loop.call_soon_threadsafe(progress_queue.put_nowait, (pct, msg))

                selected_dict = request.selected_video.model_dump()
                analysis_task = asyncio.create_task(
                    asyncio.to_thread(
                        run_analysis_agent,
                        selected_video=selected_dict,
                        category=request.category.strip(),
                        user_topic=request.user_topic,
                        on_progress=_emit_progress,
                    )
                )
                analysis_task.add_done_callback(
                    lambda _: loop.call_soon_threadsafe(progress_queue.put_nowait, None)
                )

                while True:
                    item = await progress_queue.get()
                    if item is None:
                        break
                    pct, msg = item
                    yield _format_sse(
                        "status",
                        {
                            "job_id": job.job_id,
                            "step": "analysis",
                            "progress": pct,
                            "message": msg,
                        },
                    )

                analysis_report = await analysis_task
                analysis_data = analysis_report.model_dump()
                job_manager.update_job(job.job_id, current_step="script")
                yield _format_sse("analysis_result", analysis_data)

                # 6단계: Script Agent
                yield _format_sse(
                    "status",
                    {
                        "job_id": job.job_id,
                        "step": "script",
                        "progress": 60,
                        "message": "6단계: 분석 리포트를 바탕으로 벤치마킹 대본을 생성 중입니다...",
                    },
                )
                state: dict[str, Any] = {
                    "category": request.category.strip(),
                    "benchmark_creator": request.benchmark_creator,
                    "user_topic": request.user_topic,
                    "selected_video": selected_dict,
                    "analysis_report": analysis_data,
                }
                script_out = await script_node(state)  # type: ignore[arg-type]
                script_data = script_out.get("generated_script", {})
                state["generated_script"] = script_data
                job_manager.update_job(job.job_id, current_step="risk")
                yield _format_sse("script_result", script_data)

                # 7단계: Risk Agent
                yield _format_sse(
                    "status",
                    {
                        "job_id": job.job_id,
                        "step": "risk",
                        "progress": 82,
                        "message": "7단계: 원본 영상과 대본의 논란/나락 리스크를 교차 검수 중입니다...",
                    },
                )
                risk_out = await risk_node(state)  # type: ignore[arg-type]
                risk_data = risk_out.get("risk_report", {})
                yield _format_sse("risk_result", risk_data)

                job_manager.update_job(job.job_id, status="completed", current_step="done")
                yield _format_sse(
                    "status",
                    {
                        "job_id": job.job_id,
                        "step": "done",
                        "progress": 100,
                        "message": "모든 분석·대본 생성·리스크 검수가 완료되었습니다.",
                    },
                )
                yield _format_sse("complete", {"job_id": job.job_id, "ok": True})
        except Exception as exc:
            job_manager.update_job(job.job_id, status="failed", error=str(exc))
            yield _format_sse(
                "error",
                {
                    "job_id": job.job_id,
                    "message": f"분석 파이프라인 실행 중 오류가 발생했습니다: {exc}",
                },
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
