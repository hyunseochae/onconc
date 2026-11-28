"""7번 Risk Agent: RiskReport 구조화 생성 (체크리스트 교차 검증 + 근거 키프레임 정합성 보정)."""

from __future__ import annotations

import json
from typing import Optional

from backend.agents.risk.checklist import evaluate_heuristic_risks, score_to_level
from backend.agents.risk.prompts import RISK_SYSTEM_PROMPT, RISK_USER_PROMPT_TEMPLATE
from backend.graph.config import config
from backend.schemas.analysis import AnalysisReport
from backend.schemas.risk import RiskReport
from backend.schemas.script import GeneratedScript


def run_risk_agent(
    analysis_report: AnalysisReport,
    generated_script: Optional[GeneratedScript] = None,
    category: str = "",
    user_topic: Optional[str] = None,
) -> RiskReport:
    """7번 Risk Agent 실행 진입점."""
    if not config.has_openai_key:
        return evaluate_heuristic_risks(analysis_report, generated_script)

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
        from backend.graph.config import build_chat_openai_kwargs

        llm = ChatOpenAI(
            **build_chat_openai_kwargs(
                config.pro_llm_model,
                api_key=config.openai_api_key,
                temperature=0.2,
                max_tokens=1500,
            )
        ).with_structured_output(RiskReport)

        compact_analysis = analysis_report.model_dump(
            exclude={"keyframes", "transcript_text", "transcript_segments"}
        )
        keyframes_list = [
            {
                "frame_id": kf.frame_id,
                "timestamp_label": kf.timestamp_label,
                "image_url": kf.image_url,
            }
            for kf in analysis_report.keyframes
        ]
        user_prompt = RISK_USER_PROMPT_TEMPLATE.format(
            category=category or "일반",
            user_topic=user_topic or "미지정",
            analysis_report_json=json.dumps(compact_analysis, ensure_ascii=False, indent=2),
            keyframes_json=json.dumps(keyframes_list, ensure_ascii=False, indent=2),
            generated_script_json=(
                json.dumps(generated_script.model_dump(), ensure_ascii=False, indent=2)
                if generated_script else "신규 대본은 생성하지 않음. 원본 영상만 점검할 것."
            ),
        )
        result = llm.invoke(
            [
                SystemMessage(content=RISK_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
        )
        if isinstance(result, RiskReport):
            # evidence_frame_url이 실제 추출된 키프레임인지 검증 (허구 URL 방지)
            valid_urls = {kf.image_url for kf in analysis_report.keyframes}
            for item in result.risk_items:
                if item.evidence_frame_url and item.evidence_frame_url not in valid_urls:
                    item.evidence_frame_url = (
                        analysis_report.keyframes[0].image_url
                        if analysis_report.keyframes and item.source in {"original_video", "both"}
                        else None
                    )
            result.risk_level = score_to_level(result.overall_risk_score)  # type: ignore[assignment]
            return result
    except Exception:
        pass

    return evaluate_heuristic_risks(analysis_report, generated_script)
