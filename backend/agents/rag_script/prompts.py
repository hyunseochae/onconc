"""RAG Script Agent 프롬프트.

공정한 비교를 위해 본문은 shooting_script 프롬프트를 그대로 쓰고, '논문 근거 사용 규칙'과 근거 블록만 추가합니다.
"""

from backend.agents.shooting_script.prompts import SHOOTING_SCRIPT_SYSTEM_PROMPT

EVIDENCE_RULES = """

[논문 근거 사용 규칙 — 필수]
- 아래 [논문 근거] 블록의 내용만 연구 근거로 사용합니다. 블록에 없는 연구 결과를 지어내지 않습니다.
- 멘트·행동강령·주의(risk_note)가 특정 근거를 반영했다면 그 장면의 `evidence_ids`에 해당 id를 넣습니다.
  id는 블록에 있는 것만 사용하고, 반영하지 않은 근거는 인용하지 않습니다.
- 근거는 대본의 '방향'에 반영하고, 멘트 안에 "연구에 따르면" 같은 학술 표현을 넣지 않습니다(시청자용 말투 유지).
- 연구 맥락(특정 플랫폼·장르·국가)을 넘어서 '무조건 효과가 있다'고 일반화하지 않습니다.
- 리스크 관련 근거(분노 확산, 파이어스톰, 댓글 양극화)는 나락감지 결과와 함께 `risk_note`, `avoid_expressions`,
  `pre_shoot_checklist`에 반영해, 시청자의 반발을 부르는 표현을 피하는 쪽으로만 사용합니다.
  분노·갈등을 의도적으로 부추겨 반응을 얻으라는 방향으로 사용하지 않습니다.
- `evidence_applied`에 실제로 반영한 근거마다 어디에 어떻게 반영했는지 한 문장씩 적습니다.
"""

RAG_SCRIPT_SYSTEM_PROMPT = SHOOTING_SCRIPT_SYSTEM_PROMPT + EVIDENCE_RULES

EVIDENCE_BLOCK_TEMPLATE = """

[논문 근거]
{evidence}
"""
