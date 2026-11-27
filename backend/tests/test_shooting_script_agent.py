"""Shooting Script Agent + PDF 렌더러 단독 검증 (API 키 없이 fallback 경로)."""

from __future__ import annotations

import pytest

from backend.agents.shooting_script import agent as shooting_agent_mod
from backend.agents.shooting_script.agent import run_shooting_script_agent
from backend.graph.config import GraphConfig
from backend.schemas.risk import Mitigation, RiskItem, RiskReport
from backend.schemas.shooting_script import ShootingScriptDraft, ShootingScene, ShootingScriptRequest, StoryboardSceneInput
from backend.services.pdf_renderer import render_shooting_script_pdf


def _request(**overrides) -> ShootingScriptRequest:
    scenes = [
        StoryboardSceneInput(
            scene_no=i + 1,
            time_range=f"{i * 5}초–{(i + 1) * 5}초",
            source_timecode=f"00:{i * 10:02d}–00:{i * 10 + 5:02d}",
            section_title=f"구간 {i + 1}",
            original_analysis="제품을 정면에서 소개",
            filming_reference="바스트샷으로 제품을 들고 촬영",
            original_utterance="이 제품 진짜 미쳤습니다 & <최고>",
            keyframe_url=None,
        )
        for i in range(3)
    ]
    data = dict(
        category="IT 리뷰",
        user_topic="무선 이어폰",
        video_title="테스트 영상",
        target_length_sec=15,
        hook_type="결과 선공개",
        scenes=scenes,
        risk_report=RiskReport(
            overall_risk_score=40,
            risk_level="caution",
            summary="과장 표현 주의",
            risk_items=[
                RiskItem(
                    risk_id="RISK-01",
                    category="허위/과장 정보",
                    severity="medium",
                    source="original_video",
                    title="과장 표현",
                    description="'미쳤다' 등 과장 표현",
                )
            ],
            mitigations=[
                Mitigation(
                    issue_ref="RISK-01",
                    action_type="rewrite_script",
                    before_example="진짜 미쳤습니다",
                    after_example="직접 써보니 만족스러웠습니다",
                    guidance="근거 있는 표현으로 순화",
                )
            ],
            pre_upload_checklist=["협찬 고지 확인"],
        ),
    )
    data.update(overrides)
    return ShootingScriptRequest(**data)


def test_fallback_script_keeps_scene_order_and_reflects_risk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shooting_agent_mod, "config", GraphConfig(openai_api_key=None))
    script = run_shooting_script_agent(_request())

    assert script.is_mock is True
    assert [s.scene_no for s in script.scenes] == [1, 2, 3]
    assert all(s.narration and s.caption for s in script.scenes)
    assert "진짜 미쳤습니다" in script.avoid_expressions
    assert "협찬 고지 확인" in script.pre_shoot_checklist
    assert script.risk_level == "caution"


def test_llm_result_is_merged_by_scene_no_and_missing_scenes_filled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shooting_agent_mod, "config", GraphConfig(openai_api_key="sk-test"))
    draft = ShootingScriptDraft(
        title="이어폰 대본",
        concept_summary="요약",
        scenes=[ShootingScene(scene_no=2, action_guide=["정면 응시"], narration="두 번째", caption="자막2")],
        avoid_expressions=["미쳤다"],
    )
    monkeypatch.setattr(shooting_agent_mod, "_invoke_llm", lambda model, req: draft)

    script = run_shooting_script_agent(_request(scenes=_request().scenes))

    assert script.is_mock is False
    assert script.model_used == shooting_agent_mod.get_shooting_script_model()
    assert script.scenes[1].narration == "두 번째"
    assert script.scenes[1].time_range == "5초–10초"  # 타임코드는 입력에서 유지
    assert script.scenes[0].narration  # 누락 장면은 fallback으로 채움


def test_model_fallback_to_default_llm_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shooting_agent_mod, "config", GraphConfig(openai_api_key="sk-test", llm_model="gpt-4o-mini"))
    monkeypatch.setenv("ONCONC_SHOOTING_SCRIPT_MODEL", "gpt-6-luna")
    called: list[str] = []

    def fake_invoke(model: str, req: ShootingScriptRequest) -> ShootingScriptDraft:
        called.append(model)
        if model == "gpt-6-luna":
            raise RuntimeError("model_not_found")
        return ShootingScriptDraft(
            title="t",
            concept_summary="c",
            scenes=[ShootingScene(scene_no=s.scene_no, narration="n", caption="c") for s in req.scenes],
        )

    monkeypatch.setattr(shooting_agent_mod, "_invoke_llm", fake_invoke)
    script = run_shooting_script_agent(_request())

    assert called == ["gpt-6-luna", "gpt-4o-mini"]
    assert script.model_used == "gpt-4o-mini"
    assert script.is_mock is False


def test_pdf_renders_korean_and_blocks_path_traversal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shooting_agent_mod, "config", GraphConfig(openai_api_key=None))
    req = _request()
    req.scenes[0].keyframe_url = "/media/../../.env"  # media 루트 밖 → 이미지 없이 렌더링
    pdf = render_shooting_script_pdf(run_shooting_script_agent(req))

    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 2000
