# VibeCast (Onconc)

멀티 에이전트 기반 크리에이터 벤치마킹 & 리스크 사전 감지 웹 서비스입니다.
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

### 5. Docker Compose 프로덕션 배포 (단일 8000번 포트)

```bash
docker compose up -d --build
```

- 외부 **8000번 포트**(`frontend: 8000->3000`) 하나로 UI · `/api/*` · `/media/*` · SSE · PDF 다운로드가 모두 동작하며, `backend`는 Docker 내부 네트워크(`backend:8000`)로 격리되어 호스트 3000번 포트와 충돌하지 않습니다.

---

## 트러블슈팅 및 고도화 기록 (원인 · 해결 방안 · 해결)

### 1. 로컬 환경 `ffmpeg` 미설치 시 키프레임 추출 실패
- **원인:** `yt-dlp`가 `bestvideo+bestaudio` 병합 포맷을 요청하면서 로컬에 `ffmpeg`가 없을 때 에러로 중단되었고, 키프레임 추출에는 오디오가 불필요한데도 불필요한 병합을 수행하고 있었습니다.
- **해결 방안:** 키프레임 추출은 단일 저해상도 비디오 스트림만 다운로드하고, 자막 없는 영상의 STT 오디오 다운로드도 `ffmpeg`가 없을 때 Whisper가 바로 지원하는 `.m4a` 원본을 사용하도록 분기합니다.
- **해결:** `backend/services/media_pipeline.py`의 `yt-dlp` 포맷을 단일 비디오 스트림 우선으로 변경하고 `shutil.which("ffmpeg")` 조건 분기를 추가했습니다. 로컬 Mac(`ffmpeg` 미설치)에서도 정상 추출 및 임시 파일 즉시 삭제(0건 잔여)를 검증했습니다.

### 2. 파이프라인 과도한 지연(약 160초) 및 브라우저 진행률 5% 멈춤
- **원인:**
  1. `Analysis Agent`가 ReAct 6턴 직렬 툴콜링 + 중복 구조화 LLM 호출을 수행하고, LLM이 21개 `KeyframeMeta` JSON까지 토큰으로 재생성해 5단계만 ~110초가 걸렸습니다.
  2. Next.js `rewrites()` 개발 프록시가 SSE(`text/event-stream`)를 버퍼링·30초 타임아웃시키고, macOS에서 `localhost`가 IPv6(`::1`)로 먼저 해석되면서 브라우저 진행률이 `5%`에 고정되었습니다.
- **해결 방안:**
  1. 전처리 3종(자막·키프레임·댓글)을 `ThreadPoolExecutor`로 병렬화하고, `PySceneDetect`에 `downscale=3, frame_skip=2`를 적용합니다.
  2. `_AnalysisLLMOutput` 경량 스키마로 정적 메타데이터 에코를 제거하고, VLM 결과 캐싱(`vlm_analysis.json`) 및 5단계 세부 SSE 진행률(`12% → 18% → 32% → 44%`)을 실시간 전송합니다.
  3. Next.js App Router 전용 pass-through SSE 라우트(`frontend/src/app/api/analyze/route.ts`)를 두고 IPv4(`127.0.0.1:8000`)로 직접 스트리밍합니다.
- **해결:** `backend/agents/analysis/agent.py`, `backend/app/routes/analyze.py`, `backend/services/vlm_service.py`, `frontend/src/app/api/analyze/route.ts`를 수정해 `localhost:3000` 실측 기준 **0.5초 만에 실시간 진행률 전환**, 전체 처리 시간을 **~160초 → ~42초(약 4배 단축)**로 개선했습니다.

### 3. 영상 초반(0~8초)만 분석·노출되던 문제 및 20분 이상 장편 영상 키프레임 누락
- **원인:**
  1. 프론트엔드가 `keyframes.slice(0, 8)`만 표시하고 백엔드도 `keyframes[:12]`·`transcript[:3000]`만 LLM에 넘겨 후반부·결말이 잘렸습니다.
  2. `max_video_duration_sec`가 `1200초`(20분)로 제한되어 28분 이상 영상에서 키프레임 추출이 스킵되고 스토리보드에 썸네일만 표시되었습니다.
- **해결 방안:**
  1. 키프레임·자막·VLM 분석(전반부 0~50% + 후반부 50~100%)이 항상 `00:00 ~ 영상 종료` 전 구간을 균등 커버하도록 샘플링을 재설계합니다.
  2. 최대 허용 길이를 `3600초`(60분)로 확장하고, 15분 초과 장편은 OpenCV 직접 시크로 고속 추출해 전 구간 24장을 수 초 내 확보합니다.
- **해결:** `backend/graph/config.py`, `backend/services/media_pipeline.py`, `backend/tools/media_tools.py`, `backend/agents/analysis/agent.py`, `frontend/src/components/AnalysisSummaryCard.tsx`를 수정하고, 28분 39초 영상(`AEyY84onZqw`)에서 `00:00 ~ 28:38` 키프레임 24장이 17.9초 만에 정상 추출됨을 검증했습니다.

### 4. 세로 쇼츠(9:16) 스토리보드 이미지 잘림 및 저화질(`144x256`) 추출
- **원인:** CSS에서 `aspect-ratio: 16 / 9; object-fit: cover;`를 강제해 세로 영상 상하 70%가 잘렸고, `yt-dlp`의 `height<=360` 필터가 세로 쇼츠에 적용되면서 `144x256` 저화질이 받아졌습니다.
- **해결 방안:** `object-fit: contain`과 자연 비율 레이아웃으로 변경해 잘림을 없애고, `yt-dlp` 필터를 `width<=480, height<=854` 기준으로 조정해 세로 쇼츠도 선명하게 추출합니다.
- **해결:** `frontend/src/app/globals.css`, `frontend/src/components/VisualStoryboardPanel.tsx`, `backend/services/media_pipeline.py`를 수정하고, 스토리보드를 **왼쪽 전체 사진 + 오른쪽 화면 앵글·대사·자막 추천 1행 가로 레이아웃**으로 개편했습니다.

### 5. 최종 리포트 좋아요 수·댓글 수 `확인 불가` 및 인기 댓글 30개 요약 미반영
- **원인:** `youtube_api.py`는 `like_count`·`comment_count`를 조회했지만 `trend/agent.py`에서 `VideoCandidate` 생성 시 누락되어 `null`이 전달되었고, 댓글 수집도 기본 20건 중 상위 8건(`[:8]`)만 정렬 없이 LLM에 전달되고 있었습니다.
- **해결 방안:** 추천 단계부터 `like_count`·`comment_count`를 전달하고 분석 단계에서도 누락 시 `fetch_video_statistics()`로 직접 보강합니다. 댓글은 최대 100건을 가져온 뒤 `like_count` 내림차순으로 **진짜 좋아요 상위 30개**를 선별해 전부 요약에 반영합니다.
- **해결:** `backend/services/youtube_api.py`, `backend/agents/trend/agent.py`, `backend/tools/media_tools.py`, `backend/schemas/analysis.py`, `backend/agents/analysis/agent.py`, `frontend/src/components/AnalysisSummaryCard.tsx`를 수정해 실제 조회수·좋아요·댓글 수와 `좋아요 상위 30개 댓글 요약` 표시를 라이브 검증했습니다.

### 6. 이상 입력 할루시네이션(가짜 제목 Mock) 및 트렌드 → 유튜브 검색 불일치
- **원인:**
  1. `ㅁㄴㅇㄹ` 같은 무의미 입력에 대한 가드레일이 없었고, YouTube 검색 결과가 0건일 때 개발용 `_build_mock_candidates()`가 호출되어 사용자 입력을 끼워 넣은 가짜 제목을 반환했습니다.
  2. `Total Trend Agent`의 긴 문장형 `keyword`에 카테고리까지 붙여 `order="viewCount"`로 검색해 엉뚱한 대형 영상이 반환되었습니다.
- **해결 방안:**
  1. 자모 나열·반복 문자열·기호 입력을 사전 차단하는 `validate_content_input` 가드레일을 추가하고, YouTube API 키가 있을 때는 검색 결과 0건이어도 절대 Mock으로 떨어지지 않고 정직한 안내 메시지를 반환합니다.
  2. `TrendTopicItem`에 화면용 `keyword`와 분리된 2~4단어 YouTube 전용 `search_query`를 추가하고, `order="relevance"` + LLM 관련도 필터(`relevance_score >= 55`) + 2단어 축약 자동 재검색을 도입합니다.
- **해결:** `backend/schemas/discovery.py`, `backend/services/youtube_api.py`, `backend/agents/total_trend/*`, `backend/agents/trend/*`, `frontend/src/components/{TotalTrendPanel,InputForm,VideoRecommendList}.tsx`를 수정해 이상 입력 차단과 트렌드→유튜브 정확 매칭을 라이브 검증했습니다.

### 7. `Total Trend Agent` 실시간 근거 투명성 부족 및 타 카테고리 잡음 혼입
- **원인:** YouTube 검색에 최근 기간 필터(`publishedAfter`)가 없었고, 전역 인기 차트·구글 트렌드 및 `"IT 리뷰"`의 `"리뷰"` 단어가 과자·화장품·게임 등 타 분야 신호를 끌어와 근거 출처도 화면에 보이지 않았습니다.
- **해결 방안:**
  1. **4종 실시간 소스**를 병렬 수집하되 카테고리별 도메인 쿼리, YouTube `videoCategoryId`(IT=`28`, 뷰티=`26`, 운동=`17`, 브이로그=`22`, 게임=`20`), 최근 30일(`publishedAfter`)·최근 14일 뉴스(`when:14d`), Google Trends 카테고리 토큰 필터를 적용합니다.
  2. 각 수집 신호에 `signal_id(S1..)`를 부여해 LLM은 ID만 선택하고 Python이 실제 제목·URL·조회수·업로드일을 매핑해 카드에 **실시간 수집 근거**로 노출합니다.
- **해결:** `backend/tools/total_trend_tools.py`, `backend/agents/total_trend/{prompts,agent}.py`, `frontend/src/components/TotalTrendPanel.tsx`를 수정해 `IT 리뷰` 테스트 시 4/4 모두 순수 IT 최신 트렌드와 실제 클릭 가능한 근거 링크가 노출됨을 검증했습니다.

### 8. 숏츠(세로형 · 최대 3분) vs 롱폼(가로형) 포맷 일관성 부족
- **원인:** 최종 리포트 스토리보드 길이 선택지가 20·30·45초(숏츠 기준)로만 고정되어 있었고, 추천 단계에서 세로형 숏츠(최대 3분)와 가로형 롱폼을 구분하지 않았습니다.
- **해결 방안:** 최상단 입력부에 **제작 포맷(`숏츠: 세로형 · 최대 3분` / `롱폼: 가로형 일반 영상`)** 선택을 두고, `HEAD https://www.youtube.com/shorts/{video_id}` 병렬 판별(`200`=세로 숏츠, `303`=가로 롱폼)로 추천 영상을 정확히 필터링하며, 최종 스토리보드 길이 및 촬영 대본 PDF 상한(최대 30분)까지 포맷에 연동합니다.
- **해결:** `backend/services/youtube_api.py`, `backend/agents/trend/agent.py`, `backend/schemas/shooting_script.py`, `frontend/src/components/{InputForm,VideoRecommendList,AnalysisSummaryCard,ScriptDownloadButton}.tsx`를 수정해 숏츠/롱폼 양쪽 모두 100% 정확한 포맷 필터링과 동적 스토리보드(`20초~3분` vs `3분~15분`)를 검증했습니다.

### 9. YouTube 추천 영상 퀄리티 저하 및 동일 채널 도배 문제
- **원인:** 관련도순 단일 검색에서 저조회수·무반응 양산형 영상이 함께 섞였고, 채널 구독자 대비 성과(떡상 지수)와 좋아요율·채널 다양성 제한이 없어 한 채널 영상이 여러 개 중복 노출되었습니다.
- **해결 방안:**
  1. **2-트랙 병렬 수집**(`order="relevance"` + 최근 180일 `order="viewCount"`)으로 후보 25~30개를 확보합니다.
  2. `channels?part=statistics` 일괄 조회로 **구독자 대비 떡상 지수(`outlier_ratio = views / subs`)**·**좋아요율(`like_rate`)**·일평균 조회수를 계산하고 단계적 최소 조회수/참여도 컷 + LLM 기획 완성도 평가를 합산해 랭킹합니다.
  3. `trending` 모드에서 LLM 평가 전·후 모두 **채널당 1개 우선(고유 채널 부족 시 최대 2개)** 다양성 제한을 적용합니다.
- **해결:** `backend/services/youtube_api.py`, `backend/agents/trend/{agent,prompts}.py`, `frontend/src/components/VideoRecommendList.tsx`를 수정해 추천 카드에 `퀄리티 점수`·`구독자 대비 N배 떡상`·`좋아요율 %` 배지를 노출하고, 다중 채널의 검증된 고반응 영상이 추천됨을 라이브 검증했습니다 (`pytest` **26/26 통과**).

### 10. 스토리보드 마지막 장면 중복 이미지·동일 텍스트·나레이션/자막 누락
- **원인:**
  1. 각 장면의 원본 기준 시점을 `sourceSec = (sourceDuration * index) / (n - 1)`로 계산해 마지막 장면이 항상 영상 끝점(`sourceDuration`, 예: `00:35–00:35`)에 매핑되었고, 이 시점 이후에 시작하는 자막 세그먼트가 없어 마지막 장면의 나레이션·화면 자막이 `"근거를 확인할 수 없습니다"`로 비어 있었습니다.
  2. 키프레임을 장면별 최근접 타임스탬프로 독립 선택하면서 중복 방지 로직이 없어 마지막 두 장면이 동일한 이미지를 선택했습니다.
  3. `report.sections` 수(2~5개)보다 스토리보드 장면 수(4~15개)가 많아 인접 장면이 같은 섹션을 공유할 때 `원본 분석`과 `새 영상 촬영안 · 참고`에 동일한 문장이 그대로 복사되었습니다.
- **해결 방안:**
  1. 원본 전체 길이를 `n`개의 연속 비겹침 구간 `[start, end]`으로 분할해 마지막 장면도 실제 결말 구간을 커버하도록 변경하고, 구간 매칭 + 경계 직전 발화 보강 + 미사용 세그먼트 우선 배정으로 모든 장면(특히 엔딩)의 나레이션·자막을 누락 없이 채웁니다.
  2. 키프레임 배정에 단조 증가 고유 할당과 인접 프레임 시간 간격 페널티를 적용해 모든 장면이 서로 다른 키프레임을 사용하도록 보장합니다.
  3. 같은 `SectionBreakdown`을 공유하는 장면들의 순번(`subIndex/subTotal`)과 구간 대사·편집 패턴·포맷(`9:16`/`16:9`)을 조합해 장면 제목·원본 분석·촬영안·자막을 비트별로 차별화하고, 촬영 대본 PDF 다운로드(`ScriptDownloadButton`)에도 동일하게 연동합니다.
- **해결:** `frontend/src/lib/storyboard.ts`를 신설하고 `frontend/src/components/{AnalysisSummaryCard,ScriptDownloadButton}.tsx`를 수정해 실제 분석 캐시 데이터 기준 전체 장면 키프레임 고유성, 마지막/직전 장면 텍스트 차별화 및 엔딩 나레이션·자막 정상 출력을 검증했습니다.

### 11. 프론트엔드 UI/UX 전면 개편 (에메랄드 화이트 테마 · 4단계 페이지 위자드 · 가독성 개선)
- **원인:**
  1. 모든 단계(기획 입력 → 트렌드 추천 → 영상 선택 → 분석 리포트)가 한 페이지에 세로로 누적되어 스크롤이 길어지고 집중도가 떨어졌습니다.
  2. 4열 입력 그리드에서 긴 라벨 줄바꿈으로 입력창 행 정렬이 틀어졌고, 트렌드 수집 근거가 기본 펼침 상태라 카드가 복잡했으며, 상세/최종 리포트 글꼴이 `9~10px`로 지나치게 작았습니다.
  3. UI 곳곳에 내부 번호(`1~7단계.`) 및 비격식 표현(`나락감지`, `N배 떡상`)이 혼재되어 있었고, `새 기획 시작` 시 이전 입력값이 초기화되지 않았습니다.
- **해결 방안:**
  1. 전체 디자인을 **프레시 에메랄드 화이트** 라이트 테마로 전환하고, 상단 4단계 스텝 바 + 이전/다음 네비게이션 기반 **페이지 전환형 위자드**(`기획 설정 → 트렌드 추천 → 레퍼런스 영상 → 분석 · 리포트`)와 `새 기획 시작` 전체 리셋을 구현합니다.
  2. 입력부를 `Short-form / Long-form` 분리 토글 + 2×2 기준선 고정 그리드로 재구성하고, 수집 근거를 기본 접힘 아코디언 토글로 변경하며, 리포트 본문·라벨 글꼴을 `12~15px`로 확대합니다.
  3. UI·SSE 문구를 `Script Agent`, `리스크 진단`, `구독자 대비 N배 성과` 등 전문 크리에이터 툴 톤으로 통일합니다.
- **해결:** `frontend/src/app/{page.tsx,layout.tsx,globals.css}`, `frontend/src/components/{InputForm,TotalTrendPanel,VideoRecommendList,AnalysisProgress,DetailedReportPanel,RiskReportPanel,ScriptDownloadButton,VisualStoryboardPanel}.tsx`, `backend/app/routes/analyze.py`, `backend/agents/analysis/agent.py`를 수정해 전체 흐름과 가독성을 개선했습니다.

### 12. 세부 카테고리 분리(`요리`/`먹방`, `뷰티`/`패션`, `여행`) 및 남성/여성 패션 썸네일 시각 검증
- **원인:**
  1. `요리/먹방`, `뷰티/패션`, `브이로그/여행`이 같은 프로필에 묶여 있었고, YouTube 트렌드 수집이 첫 번째 쿼리(`yt_queries[0]`)만 실행해 `먹방` 검색 시 요리 레시피만 나오거나 타 하위 장르가 섞였습니다.
  2. `남성 패션` 선택 시에도 트렌드 `search_query`(예: `"겨울 아우터 추천"`)에 성별이 빠져 여성 패션 영상이 다수 추천되었고, 제목에 성별 표기가 없는 영상은 텍스트만으로 출연자 성별을 판별하기 어려웠습니다.
- **해결 방안:**
  1. `요리`/`먹방`, `뷰티`/`패션`, `여행` 프로필을 완전 분리하고, 다중 도메인 쿼리를 병렬 실행 후 1:1 교차 병합하도록 개선합니다.
  2. `패션`/`뷰티` 선택 시에만 나타나는 **조건부 타겟 성별 필터(`전체 · 남성 · 여성`)**를 추가하고, 백엔드에 `남성/여성 패션·뷰티` 전용 프로필 + 검색어 성별 강제 유지(`"남자 ..."` / `"여자 ..."`) + 반대 성별 키워드 제외 + **썸네일 멀티모달 시각 성별 검증(`detail="low"`)**을 적용합니다.
- **해결:** `frontend/src/components/InputForm.tsx`, `frontend/src/app/page.tsx`, `backend/tools/total_trend_tools.py`, `backend/agents/{total_trend,trend}/{agent,prompts}.py`, `backend/tests/test_total_trend_agent.py`를 수정하고, `남성 패션 · 겨울 아우터 추천` 라이브 테스트에서 4/4 남성 아우터 영상만 선별됨을 검증했습니다 (`pytest` **28/28 통과**).

### 13. 서비스 리브랜딩(`VibeCast`), 초기 미선택 UX 정리 및 우분투 서버 Docker Compose(8000번 포트) 배포
- **원인:**
  1. 초기 진입 시 `Short-form`과 `IT 리뷰`가 미리 눌려 있어 사용자가 원하는 포맷·카테고리를 직접 고르는 흐름이 어색했고, `새 기획 시작` 시에도 동일한 빈 초기화가 필요했습니다.
  2. 기존 `docker-compose.yml`은 `frontend`를 `3000:3000`(개발 서버 `npm run dev`), `backend`를 `8000:8000`으로 각각 노출해 3000번 포트가 이미 사용 중인 우분투 서버와 충돌했고, Next.js `rewrites()`의 빌드 타임 `BACKEND_INTERNAL_URL` 주입이 누락되어 있었습니다.
- **해결 방안:**
  1. 서비스명을 UI·메타데이터·촬영 대본 PDF 헤더까지 **`VibeCast`**로 일괄 리브랜딩하고, 초기 진입 및 `새 기획 시작` 모두 포맷(`null`)·카테고리(`""`) 미선택 상태로 통일합니다.
  2. `frontend/Dockerfile`을 프로덕션 빌드(`npm ci` + `BACKEND_INTERNAL_URL=http://backend:8000` + `npm run build` → `npm run start`)로 전환하고, `docker-compose.yml`에서 `backend`는 내부 `expose: 8000` + 헬스체크 전용으로 두고 `frontend`만 외부 **`8000:3000`**에 매핑합니다.
- **해결:** `docker-compose.yml`, `frontend/Dockerfile`, `.dockerignore`, `frontend/src/{app/page.tsx,app/layout.tsx,components/InputForm.tsx}`, `backend/services/pdf_renderer.py`를 수정해 우분투 서버(`onconc:~/onconc`)에 배포하고, `http://127.0.0.1:8000/` (`200 OK`) 및 `/api/health` (`{"status":"ok"}`) 정상 동작을 검증했습니다.

### 14. 전 에이전트 LLM · VLM 모델 `gpt-6-luna` 업그레이드 및 파라미터 호환성 보강
- **원인:**
  1. 기존 `config.py` 기본 모델이 `gpt-4o-mini`여서 분석 인사이트·리스크 진단·촬영 대본 문장력 및 VLM 시각 디테일에 한계가 있었습니다.
  2. 프로젝트에서 활성화된 상위 모델 **`gpt-6-luna`**는 기존 `gpt-4` 계열과 달리 `temperature` 커스텀 값을 거부(기본값 `1`만 허용)하고, OpenAI Chat Completions API에서 `max_tokens` 대신 `max_completion_tokens`를 요구해 그대로 모델명만 바꾸면 `400 Bad Request`가 발생했습니다.
- **해결 방안:**
  1. `backend/graph/config.py`에 `build_chat_openai_kwargs()`, `is_reasoning_family_model()`, `uses_max_completion_tokens()` 호환 헬퍼를 추가해 모델 계열(`gpt-4` / `gpt-5` / `gpt-6`)에 맞춰 `temperature`와 `max_completion_tokens`를 자동 분기합니다.
  2. `ONCONC_LLM_MODEL`, `ONCONC_PRO_LLM_MODEL`, `ONCONC_VLM_MODEL`, `ONCONC_SHOOTING_SCRIPT_MODEL`을 모두 **`gpt-6-luna`**로 통일하고, `vlm_service.py`와 모든 에이전트(`total_trend`, `trend`, `analysis`, `risk`, `script`, `titles`)에 호환 헬퍼를 적용합니다.
- **해결:** `backend/graph/config.py`, `backend/services/vlm_service.py`, `backend/agents/{total_trend,trend,analysis,risk,script}/{agent,titles}.py`, `.env.example`을 수정해 `gpt-6-luna` 텍스트(1.35s)·VLM(1.33s) 실측 및 `pytest` **28/28 통과**, 우분투 서버 `onconc-backend-1` 재빌드·헬스체크(`gpt-6-luna` 로드 확인)까지 완료했습니다.

### 15. 대본 초안 타임라인 역전(`00:12 - 00:08`), 본론 축약 및 자동자막 조각·오타 노출
- **원인:**
  1. 추론 모델(`gpt-6-luna`)은 `max_completion_tokens` 안에 내부 추론 토큰이 포함되어 기존 `2400` 상한이 부족했고, JSON 잘림 예외가 `except Exception: pass`로 삼켜지며 `_build_fallback_report`로 떨어졌습니다.
  2. `_build_fallback_report`의 `mid_end = max(mid_start + 10.0, ...)` 계산이 9초 쇼츠(`UsmbPsg_LkA`)에서 영상 길이를 초과해 `00:02 - 00:12`, `00:12 - 00:08` 역전 타임라인을 만들었습니다.
  3. `ScriptResultPanel.tsx`가 장면 구성요소에서 `visual_notes`만 노출해 `narrative_summary`(본론 전개 풀이)가 빠졌고, 대본 전문은 YouTube 자동자막의 1.6초 단위 중간 끊김 조각과 음성인식 오타(`볼펜이`, `녹강대`)를 그대로 출력했습니다.
- **해결 방안:**
  1. `build_chat_openai_kwargs()`에서 추론 모델 출력 버퍼를 `8192+`(VLM `2800`)로 확장하고, 실패 시 경고 로그 및 `gpt-5.4-mini` 자동 재시도를 추가합니다.
  2. `_normalize_sections()`로 모든 구간의 `start_sec / end_sec / timecode`를 `[0, total_duration_sec]` 범위 내 단조 증가로 보정하고, 본론을 항목·포인트별 **4~8개 구간**으로 풀어서 설명하도록 프롬프트를 강화합니다.
  3. `AnalysisReport`에 `clean_script_lines` 필드를 신설해 화자 대사를 **한 문장(자연스러운 호흡)씩** 정리하고, VLM이 키프레임 화면 자막에서 확인한 근거로 명백한 자동자막 오타(`볼펜이`→`볼패임`, `녹강대`→`옆광대`)를 교정(창작 금지)합니다.
- **해결:** `backend/graph/config.py`, `backend/services/vlm_service.py`, `backend/schemas/analysis.py`, `backend/agents/analysis/agent.py`, `backend/tests/test_analysis_normalization.py`, `frontend/src/{types/api.ts,components/ScriptResultPanel.tsx,app/globals.css}`를 수정해 `UsmbPsg_LkA` 라이브 검증(6개 연속 구간 `00:00~00:09` + 교정 대본 5문장) 및 `pytest` **31/31 통과**를 확인했습니다.

### 16. 분량별 요약 스토리보드에 미교정 자동자막 오타(`녹강대`) 잔존
- **원인:** `대본 초안`은 교정된 `clean_script_lines`를 사용하도록 바꿨지만, `최종 리포트`의 스토리보드 빌더(`frontend/src/lib/storyboard.ts`)는 여전히 교정 전 `transcript_segments`를 참조하고 있었습니다.
- **해결 방안:** `assignCleanScriptLinesPerScene()`을 추가해 `clean_script_lines`가 존재할 때 이를 우선적으로 장면 수에 맞춰 비겹침 배정(문장 수가 장면 수보다 적으면 첫·끝 장면 포함 균등 1:1 배정 + 중간 전환 컷은 시각 시연 안내로 보완)합니다.
- **해결:** `frontend/src/lib/storyboard.ts`를 수정·검증해 스토리보드 나레이션·화면 자막 및 촬영 대본 PDF까지 교정된 문장(`옆광대`, `볼패임`)으로 통일했습니다.

### 17. 제작 포맷 필수화, 에이전트 경로 시각화 및 숏츠(9:16)·롱폼(16:9) 스토리보드 비율 분리
- **원인:**
  1. `제작 포맷`이 선택 사항으로 남아 있었고, `Total Trend Agent`와 `YouTube Trend Agent` 버튼이 나란히 놓여 있어 첫 사용자가 두 에이전트의 역할과 파이프라인 차이를 직관적으로 구분하기 어려웠습니다.
  2. 스토리보드 이미지 영역이 포맷과 무관하게 `object-fit: cover` 고정 비율로 렌더링되어 세로 숏츠의 인물·자막 상하가 잘리거나 롱폼 가로 비율이 부자연스러웠습니다.
- **해결 방안:**
  1. `제작 포맷(Short-form / Long-form)`을 필수 선택으로 강제하고, 주제·크리에이터 입력 여부에 따라 추천 버튼과 **미니 파이프라인 흐름도**(`2→3→4단계` vs `3→4단계 · 2단계 건너뜀`)가 동적으로 전환되는 스마트 액션 UI를 도입합니다.
  2. 키프레임 실제 해상도(`height > width`)와 선택 포맷에 따라 숏츠는 **`9:16` 세로 프레임**, 롱폼은 **`16:9` 가로 프레임** + `object-fit: contain`으로 잘림 없이 표시합니다.
- **해결:** `frontend/src/components/{InputForm,AnalysisSummaryCard,DetailedReportPanel}.tsx`, `frontend/src/app/{page.tsx,globals.css}`를 수정하고 우분투 서버에 배포·확인했습니다.

### 18. 트렌드 추천 → `유튜브 영상 찾기` 클릭 시 `Internal Server Error (socket hang up)`
- **원인:** `gpt-6-luna` + 썸네일 멀티모달 성별 검증을 수행하는 `POST /api/recommend`가 간헐적으로 30초를 넘길 때, Next.js `rewrites()` 프록시의 기본 **30초 타임아웃**이 소켓을 먼저 끊어 `ECONNRESET` (`Internal Server Error`)이 발생했습니다.
- **해결 방안:**
  1. `/api/recommend`와 `/api/trends`도 `/api/analyze`, `/api/shooting-script/pdf`와 동일하게 **150초 타임아웃 전용 Route Handler**로 전환하고, `next.config.ts`에 `experimental.proxyTimeout: 120_000`을 추가합니다.
  2. `YouTube Trend Agent`의 썸네일 시각 검증 후보 풀을 상위 8개로 최적화하고, 50초 LLM 타임아웃 + `gpt-5.4-mini` 1회 자동 폴백을 적용합니다.
- **해결:** `frontend/src/app/api/{recommend,trends}/route.ts`, `frontend/next.config.ts`, `backend/agents/trend/agent.py`를 수정·배포하고 실서버 8000번 포트 `POST /api/recommend` `200 OK` 정상 응답을 라이브 검증했습니다.

### 19. 레퍼런스 영상 추천 시 남의 영상 짜깁기·AI TTS 양산형 쇼츠 유입 문제
- **원인:**
  1. 소규모 클립팜 채널(구독자 500~4천명)이 해외 틱톡·도인 영상에 TTS 나레이션을 얹어 조회수 20만~50만회를 기록하면 `구독자 대비 떡상 지수(outlier_ratio)`가 50~200배로 치솟아 정량 점수 만점을 받는 **역설**이 발생했습니다.
  2. 채널 총 영상 수(`videoCount`)나 재업로드/TTS/어필리에이트 스팸 메타데이터 필터가 없었고, 썸네일 VLM 시각 검증도 성별 지정 카테고리에서만 동작했습니다.
- **해결 방안 (4계층 오리지널 크리에이터 필터):**
  1. **메타데이터·공장형 채널 사전 차단:** `channels?part=statistics` 1회 배치 조회에서 `videoCount`까지 함께 수집(`fetch_channel_metadata`)하고, 재업로드·TTS(`출처:`, `틱톡`, `도인`, `클로바더빙`, `타입캐스트`), 숏츠 쿠팡/프로필 링크 팜, 공장형 대량 업로드(`영상 150개+ & 구독 1만 미만`), 조회수 대비 초저댓글 비율을 감점·1차 배제합니다.
  2. **정량 점수 리밸런싱:** 구독자 5천 미만 채널의 `outlier_score` 상한을 `25점 → 10점`으로 제한하고, 안정적 구독자·활발한 댓글 소통 오리지널 크리에이터에게 가산점을 부여합니다.
  3. **전 카테고리 썸네일 멀티모달 오리지널리티 검증:** `trending` 모드 전 카테고리에서 상위 8개 후보 썸네일(`detail="low"`)을 `gpt-6-luna` VLM으로 검증해 `is_original_creator: false` 또는 `originality_score < 55`인 짜깁기·노란/빨간 어그로 자막 바 쇼츠를 탈락시킵니다.
  4. **크리에이터 친화 자동 보강 재검색:** 오리지널 필터링 후 후보가 3개 미만이면 카테고리별 크리에이터 검색어(`솔직 리뷰`, `코디 하울`, `추천템 리뷰`, `레시피`, `브이로그`)로 1회 자동 재검색해 병합합니다.
- **해결:** `backend/services/youtube_api.py`, `backend/agents/trend/{agent,prompts}.py`, `backend/tests/test_trend_originality.py`를 구현해 전체 테스트(36/36) 통과 및 실서버 배포·검증을 완료했습니다.

### 20. 레퍼런스 영상 추천 개수가 요청 수(`max_results`)보다 적게 반환되던 문제
- **원인:** 썸네일 VLM 평가 풀(`eval_pool`)이 상위 8개로 제한되어 필터 탈락 후 2~3개만 남는 경우가 잦았고, 크리에이터 친화 보강 재검색 기준도 `min(max_results, 3)`으로 고정되어 5개를 요청해도 3개만 나오면 추가 보강을 수행하지 않았습니다.
- **해결 방안:**
  1. VLM 평가 풀을 **8개 → 12개**로 확대하고 `max_tokens` 버퍼를 `2000`으로 늘립니다.
  2. 보강 기준을 `max_results` 전체로 변경해, 부족 시 ① 같은 1차 검색 풀의 미평가 차순위 후보 추가 평가(API 추가 호출 없음) → ② 크리에이터 친화 보강 검색 → ③ 핵심 2단어 확장 검색 순으로 중복 없이 부족분을 채웁니다.
- **해결:** `backend/agents/trend/agent.py`, `backend/tests/test_trend_originality.py`를 수정해 `pytest` **37/37 통과** 및 실서버 라이브 테스트(`max_results: 5` → 5/5 오리지널 크리에이터 반환, 14.5초)를 검증했습니다.

### 21. 롱폼 영상 분석 시 키프레임 24장·VLM 16장·자막 6,000자 고정으로 인한 장면 누락
- **원인:** 영상 길이와 무관하게 `max_keyframes=24`, `max_vlm_calls=2`(1회 10장, 롱폼 실제 16장), `transcript_full_text[:6000]`가 하드코딩되어 10~30분 롱폼 영상에서 38~75초당 1장만 분석되고 후반부 대사가 잘릴 수 있었습니다.
- **해결 방안 (초고밀도 적응형 파이프라인):**
  1. `compute_adaptive_keyframe_count()`로 영상 길이에 비례해 **약 5초당 1장 기준**(숏츠 12~24장 · 5분 60장 · 10분 120장 · 15분+ **최대 180장**)으로 동적 추출합니다(`KEYFRAME_CACHE_VERSION = 3`).
  2. VLM 예산을 **1회 최대 15장 × 최대 12회(최대 180장 전량 분석)**로 확대해 `ThreadPoolExecutor(max_workers=4)`로 시간순 청크를 병렬 처리하고(`VLM_CACHE_VERSION = 3`), 대본 원문 전달 한도도 `18,000자`(세그먼트 240개)로 확장합니다.
  3. 상세 리포트의 `VLM 호출` 표기를 동적 예산(`{used}/{budget}회`)으로 연동하고, 추출 키프레임 갤러리에 `loading="lazy"` + 기본 24장 미리보기/`전체 N장 모두 보기` 토글을 추가합니다.
- **해결:** `backend/graph/config.py`, `backend/services/{media_pipeline,vlm_service}.py`, `backend/tools/media_tools.py`, `backend/schemas/analysis.py`, `backend/agents/analysis/agent.py`, `frontend/src/{types/api.ts,components/DetailedReportPanel.tsx}`를 수정해 `pytest` **38/38 통과** 및 실서버 배포를 완료했습니다.

### 22. 시작 파이프라인 2-Path 분기, 카테고리별 고정 중분류(선택) 및 2×2 카드 그리드
- **원인:** `Total Trend Agent` 경로(주제 없음)와 `YouTube Trend Agent` 경로(벤치마킹 주제 있음)가 한 폼에 섞여 있어 첫 사용자가 흐름을 직관적으로 이해하기 어려웠고, 추천 수 선택과 자유 주제 입력란이 불필요한 입력 부담을 주었습니다.
- **해결 방안:**
  1. 기획 설정 진입 전 **시작 선택 화면**을 도입해 **`지금 뜨는 주제 찾기`**(4단계: 기획 설정→트렌드 추천→레퍼런스 영상→분석·리포트)와 **`벤치마킹 유튜브 영상 바로 찾기`**(3단계: 기획 설정→레퍼런스 영상→분석·리포트)로 파이프라인과 상단 스텝 바를 완전 분리합니다.
  2. 두 분기 모두 제작 포맷 기본값을 **`Short-form`**으로 두고, `게임` 빠른 카테고리를 추가하며, 추천 영상 수 선택 UI를 제거하고 **4개 고정** + **2×2 그리드**로 정렬합니다.
  3. 트렌드 탐색 경로의 자유 주제 입력란을 **카테고리별 고정 중분류 선택 UI(선택 사항, 미선택 시 대분류 전체 탐색)**로 교체해 선택값을 `POST /api/trends`에 전달하고, 백엔드 `total_trend_tools.py`가 중분류 검색 시 카테고리·성별 맥락을 유지하도록 보강합니다.
- **해결:** `frontend/src/lib/categories.ts`를 신설하고 `frontend/src/{app/page.tsx,app/globals.css,components/InputForm.tsx,components/TotalTrendPanel.tsx,components/VideoRecommendList.tsx}`, `backend/tools/total_trend_tools.py`를 수정·배포했습니다.

### 23. 분석·리포트 페이지 정보 계층 재설계 및 UI 세부 정리
- **원인:** 분석 완료(100%) 후에도 상단에 진행률 카드가 계속 공간을 차지했고, `최종 리포트`가 탭 안에 숨어 있었으며, `상세 리포트`의 `원본 영상 전개 분석`이 `스토리보드`와 유사하게 펼쳐져 있어 중복 인상을 주었습니다.
- **해결 방안:**
  1. 실시간 진행률이 `100%`(`done`)에 도달하면 진행 상태 카드를 자동으로 숨깁니다.
  2. **`최종 리포트`**(통계·연관 키워드·성공 요인·시청자 반응)를 페이지 상단에 고정하고, 하단을 **`1. 상세 리포트` · `2. 스토리보드` · `3. 대본 초안` · `4. 리스크 진단`** 4개 탭으로 재구성합니다.
  3. `1. 상세 리포트` 내 `원본 영상 전개 분석`을 기본 접힘 상태(`펼쳐보기 ▾` / `접기 ▴`)로 두고, 레퍼런스 포맷 배지를 `Short-form` / `Long-form`으로 통일하며, 트렌드 카드의 불필요한 `내 주제에 적용` 버튼을 제거했습니다.
- **해결:** `frontend/src/components/StoryboardPanel.tsx`를 신설하고 `frontend/src/{app/page.tsx,components/AnalysisSummaryCard.tsx,components/DetailedReportPanel.tsx,components/ScriptResultPanel.tsx,components/RiskReportPanel.tsx,components/TotalTrendPanel.tsx,components/VideoRecommendList.tsx}`를 수정해 실서버 배포를 완료했습니다.

### 24. 벤치마킹 크리에이터 경로 입력 순서 재배치 및 콘텐츠 카테고리 선택 사항화
- **원인:** 벤치마킹할 크리에이터 채널명이 이미 명확한 경로에서도 `콘텐츠 카테고리`가 필수 입력으로 묶여 있었고, 백엔드 `RecommendRequest`·`validate_content_input`·`AnalyzeRequest` 모두 `category` 필수(`min_length=1`)를 강제해 카테고리 없이 크리에이터만 검색하면 `422` 오류가 발생했습니다.
- **해결 방안:**
  1. 벤치마킹 크리에이터 경로(`direct`)의 기획 설정 입력 순서를 **`제작 포맷` → `벤치마킹 크리에이터` → `콘텐츠 카테고리(선택)`**로 재배치하고, 카테고리를 비워도 `제작 포맷 + 크리에이터` 입력이 유효하면 즉시 검색 버튼이 활성화되도록 프론트 검증을 수정합니다.
  2. 프론트엔드는 카테고리를 고른 경우에만 `category` 필드를 요청에 포함하고, 백엔드 `RecommendRequest`·`validate_content_input`·`run_trend_agent`·`AnalyzeRequest`가 `category` 생략 요청을 정상 처리하도록 확장합니다.
- **해결:** `backend/schemas/{discovery,analysis}.py`, `backend/app/routes/recommend.py`, `backend/agents/{total_trend,trend}/agent.py`, `backend/tests/test_trend_originality.py`, `frontend/src/{types/api.ts,components/InputForm.tsx,app/page.tsx}`를 수정해 `pytest` **39/39 통과** 및 실서버 카테고리 생략 크리에이터 추천(`POST /api/recommend` `200 OK`, `ITSub잇섭` 4/4 반환) 라이브 검증까지 완료했습니다.

> 발표 및 프로젝트 전체 아키텍처·에이전트별 상세·한계점 및 확장 방안은 [final.md](./final.md)를 참고하세요.



