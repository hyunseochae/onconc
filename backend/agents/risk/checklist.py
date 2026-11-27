"""7번 Risk Agent: 나락 감지 카테고리·심각도 기준표 (뒷광고, 저작권, 초상권, 혐오, 허위정보, 안전)."""

from __future__ import annotations

from typing import Any

from backend.schemas.analysis import AnalysisReport
from backend.schemas.risk import Mitigation, RiskItem, RiskReport, SimulatedComment
from backend.schemas.script import GeneratedScript

RISK_CHECKLIST: list[dict[str, Any]] = [
    {
        "category": "뒷광고/표시광고",
        "severity_default": "high",
        "policy_ref": "공정거래위원회 「추천·보증 등에 관한 표시·광고 심사지침」 & 유튜브 유료 프로모션 설정",
        "keywords": ["협찬", "광고", "제공", "내돈내산", "링크", "할인코드", "추천템", "제품", "리뷰", "브랜드"],
        "criteria": "경제적 이해관계(금전, 무료 제품 제공, 할인, 제휴 링크)가 있는데도 영상 초입/더보기/유료 프로모션 체크를 누락하거나 오인하게 만드는 표현",
        "default_guidance": "경제적 대가가 있다면 영상 시작 5초 이내 자막·음성 고지와 유튜브 '유료 프로모션 포함' 체크를 반드시 활성화하세요. 순수 자비 구매라면 구매 영수증/내돈내산 근거를 명확히 구분하세요.",
    },
    {
        "category": "저작권",
        "severity_default": "high",
        "policy_ref": "저작권법 제28조(공표된 저작물의 인용) 및 YouTube Content ID 정책",
        "keywords": ["bgm", "노래", "음악", "영화", "드라마", "방송", "짤", "기사", "캡처", "폰트", "원본"],
        "criteria": "허가 없는 상업 음원(BGM), 방송/영화 클립 무단 재편집, 유료 폰트/스톡 이미지 라이선스 미확인, 타 크리에이터 대본·구성 표절",
        "default_guidance": "상업적 이용이 허용된 음원/폰트/스톡 라이선스를 확인하고, 인용 영상은 최소 분량·비평 목적 범위 내에서 출처를 명시하세요.",
    },
    {
        "category": "초상권/개인정보",
        "severity_default": "high",
        "policy_ref": "민법상 초상권 침해 및 개인정보 보호법",
        "keywords": ["길거리", "행인", "얼굴", "번호판", "택배", "송장", "주소", "전화번호", "카톡", "dm", "직원", "몰래"],
        "criteria": "동의 없는 일반인 얼굴 노출, 차량 번호판·택배 송장·연락처·대화 캡처 내 실명/계정 노출",
        "default_guidance": "출연 동의서를 받지 않은 행인/직원 얼굴과 번호판·송장·계정 아이디는 100% 블러/모자이크 처리하세요.",
    },
    {
        "category": "혐오/비하/차별",
        "severity_default": "critical",
        "policy_ref": "YouTube 증오심 표현·괴롭힘 정책 및 정보통신망법(명예훼손/모욕)",
        "keywords": ["비하", "조롱", "혐오", "특정 지역", "성별", "세대", "장애", "외모", "저격", "인신공격", "밈"],
        "criteria": "특정 집단(성별·세대·지역·국적·장애·직업) 일반화/비하, 논란성 커뮤니티 밈 무분별 사용, 특정 개인/업체에 대한 근거 없는 인신공격",
        "default_guidance": "특정 집단이나 개인을 일반화·조롱하는 표현을 삭제하고, 검증 가능한 사실과 개인 의견의 경계를 분명히 하세요.",
    },
    {
        "category": "허위/과장 정보",
        "severity_default": "high",
        "policy_ref": "표시·광고의 공정화에 관한 법률, 식품표시광고법·의료법(효능 과장 금지)",
        "keywords": ["100%", "무조건", "절대", "완벽", "기적", "치료", "완치", "확정 수익", "무조건 돈", "최고", "효과 보장", "50% 감소"],
        "criteria": "근거 없는 단정적 수치, 의학적·건강기능식품 효능 과장, 금융/투자 수익 보장 표현, 출처 없는 통계 인용",
        "default_guidance": "'무조건/100%/확정' 같은 절대 표현을 '개인 경험 기준/평균적으로'로 완화하고, 수치 인용 시 출처와 조사 시점을 자막에 병기하세요.",
    },
    {
        "category": "안전/위험행동",
        "severity_default": "critical",
        "policy_ref": "YouTube 유해하거나 위험한 콘텐츠 정책 및 도로교통법 등 안전 법규",
        "keywords": ["운전 중", "안전벨트", "불법", "위험", "화재", "칼", "약물", "극단", "따라", "챌린지", "무단침입"],
        "criteria": "운전 중 촬영/시선 이탈, 안전장비 미착용, 청소년 모방 위험 챌린지, 위생·안전 수칙 위반 장면",
        "default_guidance": "위험한 시연 장면은 편집으로 제거하고, 전문 장비·안전 수칙 준수 안내 및 '전문가 감독 하에 촬영' 고지를 명확히 넣으세요.",
    },
]


def format_checklist_for_prompt() -> str:
    """프롬프트 주입용 체크리스트 텍스트를 생성합니다."""
    lines: list[str] = []
    for idx, item in enumerate(RISK_CHECKLIST, start=1):
        lines.append(
            f"{idx}. [{item['category']}] (기본 심각도: {item['severity_default']})\n"
            f"   - 기준: {item['criteria']}\n"
            f"   - 참고 근거: {item['policy_ref']}"
        )
    return "\n".join(lines)


def find_matching_guidelines(query: str) -> list[dict[str, Any]]:
    """키워드와 매칭되는 내장 리스크 가이드라인을 반환합니다."""
    q = (query or "").lower()
    matched: list[dict[str, Any]] = []
    for item in RISK_CHECKLIST:
        if (
            item["category"].lower() in q
            or any(kw.lower() in q for kw in item["keywords"])
            or any(token in item["criteria"].lower() for token in q.split() if len(token) >= 2)
        ):
            matched.append(
                {
                    "category": item["category"],
                    "severity_default": item["severity_default"],
                    "policy_ref": item["policy_ref"],
                    "criteria": item["criteria"],
                    "guidance": item["default_guidance"],
                }
            )
    return matched or [
        {
            "category": item["category"],
            "policy_ref": item["policy_ref"],
            "guidance": item["default_guidance"],
        }
        for item in RISK_CHECKLIST
    ]


def score_to_level(score: int) -> str:
    if score >= 75:
        return "danger"
    if score >= 50:
        return "warning"
    if score >= 25:
        return "caution"
    return "safe"


def evaluate_heuristic_risks(
    analysis_report: AnalysisReport,
    generated_script: GeneratedScript | None = None,
) -> RiskReport:
    """원본 분석 결과를 체크리스트와 대조해 결정론적 RiskReport를 생성합니다."""
    script_text = "\n".join(
        f"[{s.timecode}] {s.section_title}: {s.narration} | {s.shooting_guide} | {s.editing_guide}"
        for s in generated_script.sections
    ) if generated_script else ""
    script_lower = script_text.lower()
    original_lower = f"{analysis_report.video_title} {analysis_report.transcript_summary}".lower()

    default_frame = analysis_report.keyframes[0].image_url if analysis_report.keyframes else None
    risk_items: list[RiskItem] = []
    mitigations: list[Mitigation] = []
    simulated_comments: list[SimulatedComment] = []

    # 1. Analysis Agent가 1차 감지한 potential_risk_hints 반영
    for idx, hint in enumerate(analysis_report.potential_risk_hints, start=1):
        rid = f"RISK-{idx:02d}"
        cat = hint.category if hint.category in {c["category"] for c in RISK_CHECKLIST} else "기타 논란"
        sev = hint.severity_hint if hint.severity_hint in {"low", "medium", "high"} else "medium"
        risk_items.append(
            RiskItem(
                risk_id=rid,
                category=cat,  # type: ignore[arg-type]
                severity=sev,  # type: ignore[arg-type]
                source="original_video",
                title=f"원본 영상 잠재 리스크: {cat}",
                description=hint.description,
                timecode=hint.timecode,
                evidence_frame_url=hint.evidence_frame_url or default_frame,
                policy_or_law_ref="원본 레퍼런스 분석 기반 사전 주의 항목",
            )
        )

    # 2. 체크리스트 키워드 기반 생성 대본 + 원본 교차 검증
    existing_cats = {r.category for r in risk_items}
    next_idx = len(risk_items) + 1
    for rule in RISK_CHECKLIST:
        matched_in_script = [kw for kw in rule["keywords"] if kw in script_lower]
        matched_in_orig = [kw for kw in rule["keywords"] if kw in original_lower]
        if not matched_in_script and not matched_in_orig:
            continue
        if rule["category"] in existing_cats:
            continue

        source = (
            "both"
            if (matched_in_script and matched_in_orig)
            else ("generated_script" if matched_in_script else "original_video")
        )
        matched_section = next(
            (s for s in generated_script.sections if any(kw in s.narration.lower() for kw in matched_in_script)),
            generated_script.sections[0] if generated_script.sections else None,
        ) if generated_script else None
        rid = f"RISK-{next_idx:02d}"
        next_idx += 1
        existing_cats.add(rule["category"])

        risk_items.append(
            RiskItem(
                risk_id=rid,
                category=rule["category"],
                severity="medium" if rule["severity_default"] == "high" else "high",
                source=source,  # type: ignore[arg-type]
                title=f"{rule['category']} 사전 점검 필요",
                description=(
                    f"관련 표현({', '.join((matched_in_script or matched_in_orig)[:3])})이 감지되었습니다. "
                    f"{rule['criteria']}"
                ),
                timecode=matched_section.timecode if matched_section else None,
                script_excerpt=matched_section.narration[:140] if matched_section else None,
                evidence_frame_url=default_frame if source in {"original_video", "both"} else None,
                policy_or_law_ref=rule["policy_ref"],
            )
        )
        mitigations.append(
            Mitigation(
                issue_ref=rid,
                action_type="add_disclaimer" if rule["category"] == "뒷광고/표시광고" else "rewrite_script",
                before_example=matched_section.narration[:100] if matched_section else None,
                after_example="개인 경험/기준임을 명시하고 근거 출처 및 이해관계 여부를 투명하게 표기한 문장으로 수정",
                guidance=rule["default_guidance"],
            )
        )
        simulated_comments.append(
            SimulatedComment(
                persona="깐깐한 시청자",
                comment=(
                    "이거 혹시 협찬/광고인데 표기 안 한 거 아닌가요? 기준이 뭔지 명확히 알려주세요."
                    if rule["category"] == "뒷광고/표시광고"
                    else f"영상 속 '{rule['category']}' 관련 부분 근거가 부족해 보이는데 출처나 기준을 밝혀주셔야 할 듯요."
                ),
                trigger_point=f"{rid} ({rule['category']})",
                expected_sentiment="skeptical",
            )
        )

    if not risk_items:
        risk_items.append(
            RiskItem(
                risk_id="RISK-01",
                category="저작권",
                severity="low",
                source="original_video",
                title="편집 리소스(BGM·폰트·인서트) 라이선스 최종 확인",
                description="원본 영상 분석에서 중대한 위험 표현은 확인되지 않았습니다. 실제 게시 전 음원·폰트·인물 초상권을 확인하세요.",
                evidence_frame_url=default_frame,
                policy_or_law_ref="저작권법 및 YouTube Content ID 정책",
            )
        )
        mitigations.append(
            Mitigation(
                issue_ref="RISK-01",
                action_type="license_check",
                guidance="상업적 이용이 허용된 BGM·효과음·폰트만 사용하고, 인서트 영상 출처를 더보기란에 남기세요.",
            )
        )
        simulated_comments.append(
            SimulatedComment(
                persona="일반 구독자",
                comment="내용은 깔끔한데 참고한 자료 출처도 더보기란에 같이 남겨주시면 더 신뢰가 갈 것 같아요!",
                trigger_point="근거/출처 표기 여부",
                expected_sentiment="critical",
            )
        )

    # 심각도 기반 종합 점수 계산
    weight = {"low": 12, "medium": 22, "high": 32, "critical": 45}
    raw_score = min(95, sum(weight.get(item.severity, 15) for item in risk_items))
    level = score_to_level(raw_score)

    return RiskReport(
        overall_risk_score=raw_score,
        risk_level=level,  # type: ignore[arg-type]
        summary=(
            f"원본 영상('{analysis_report.video_title}')을 기준으로 "
            f"총 {len(risk_items)}건의 점검 항목을 확인했습니다. 업로드 전 근거 프레임과 체크리스트를 검토하세요."
        ),
        risk_items=risk_items,
        simulated_comments=simulated_comments[:4],
        mitigations=mitigations,
        pre_upload_checklist=[
            "협찬·제휴·내돈내산 여부를 영상 초입 자막 및 유튜브 '유료 프로모션' 설정에 정확히 반영했는가?",
            "사용한 BGM, 효과음, 폰트, 인서트 클립의 상업적 저작권 라이선스를 확인했는가?",
            "동의받지 않은 행인 얼굴, 차량 번호판, 송장·연락처 등 개인정보를 블러 처리했는가?",
            "단정적·과장 수치 표현에 출처 또는 '개인차 있음' 안내 문구를 병기했는가?",
        ],
    )
