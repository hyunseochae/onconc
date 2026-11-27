# Onconc

멀티 에이전트 기반 크리에이터 벤치마킹 & 리스크 감지 웹 서비스입니다.
자세한 아키텍처 및 제약 조건은 [onconc_project_structure.md](./onconc_project_structure.md)를 참고하세요.

## 프로젝트 구조

- `backend/` — FastAPI + LangGraph 멀티 에이전트 서버 (`backend.*` 루트 기준 임포트)
- `frontend/` — Next.js (App Router + TypeScript) 웹 UI

## 팀원 협업 가이드 (Trend / Script 담당자)

전체 E2E 파이프라인(백엔드 API, SSE 스트리밍, 프론트엔드 UI, Mock fallback)이 이미 동작하도록 연결되어 있습니다.
팀원은 **본인 담당 폴더의 `prompts.py`, `agent.py`, `node.py`만 수정·고도화**하면 전체 서비스에 그대로 반영됩니다.

### 1) Total Trend Agent 담당자 (사용자 입력부 — 전체 트렌드 탐색)
- **수정 대상 파일**
  - `backend/agents/total_trend/prompts.py` — 전반 트렌드 분석/주제 추천 프롬프트
  - `backend/agents/total_trend/agent.py` — 외부 트렌드 신호 수집 및 주제 생성 (`run_total_trend_agent`)
  - `backend/agents/total_trend/node.py` — LangGraph 노드 (`total_trend_node`)
  - (필요 시) `backend/tools/total_trend_tools.py` — 뉴스/검색/SNS 트렌드 신호 수집 툴
- **유지해야 할 계약**
  - API: `POST /api/trends` → `TotalTrendResponse` (`backend/schemas/discovery.py`)

### 2) YouTube Trend Agent 담당자 (1~3단계 — 기존 `backend/agents/trend/` 유지)
- **수정 대상 파일**
  - `backend/agents/trend/prompts.py` — 유튜브 트렌드 탐색/추천 이유 프롬프트
  - `backend/agents/trend/agent.py` — 유튜브 검색/랭킹 에이전트 로직 (`run_youtube_trend_agent` / `run_trend_agent`)
  - `backend/agents/trend/node.py` — LangGraph 노드 (`youtube_trend_node` / `trend_node`)
  - (필요 시) `backend/tools/discovery_tools.py` — 유튜브 검색 툴 확장
- **유지해야 할 계약**
  - `trend_node(state: CreatorAgentState) -> dict`의 반환 키: `recommend_mode`, `recommended_videos` (`list[VideoCandidate.model_dump()]`), `trend_is_mock`, `current_step`
  - 스키마: `backend/schemas/discovery.py`

### 3) Script Agent 담당자 (6단계)
- **수정 대상 파일**
  - `backend/agents/script/prompts.py` — 벤치마킹 대본 생성 프롬프트
  - `backend/agents/script/agent.py` — 대본 생성 체인/에이전트 (`run_script_agent`)
  - `backend/agents/script/node.py` — LangGraph 노드 (`script_node`)
- **유지해야 할 계약**
  - 입력: `state["analysis_report"]` (`AnalysisReport`), `state["category"]`, `state["user_topic"]`
  - 출력: `{"generated_script": GeneratedScript.model_dump(), "current_step": "script_completed"}`
  - 단독 테스트 시 샘플 입력: `backend/tests/fixtures/mock_analysis_report.json`
  - 스키마: `backend/schemas/script.py`

### 공통 주의사항
- `backend/schemas/*.py`, `backend/graph/state.py`, `backend/graph/workflow.py`는 팀 공통 계약이므로 변경 시 먼저 합의해 주세요.
- 동기 블로킹 함수(외부 API, LLM 동기 호출 등)는 `node.py`에서 `asyncio.to_thread()`로 감싸서 호출하세요.

---

## 실행 방법

### 1. 환경 변수 설정

```bash
cp .env.example .env
cp frontend/.env.local.example frontend/.env.local
```

> API 키(`.env`)를 아직 넣지 않아도 Mock/Fallback 모드로 전체 웹 E2E 흐름을 바로 테스트할 수 있습니다.

### 2. 백엔드 실행 (프로젝트 루트 `onconc/` 기준)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. 백엔드 테스트 실행

```bash
pytest -v backend/tests
```

### 4. 프론트엔드 실행

```bash
cd frontend
npm install
npm run dev
```

### 5. Docker Compose 실행

```bash
docker compose up --build
```
