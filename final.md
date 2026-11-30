# VibeCast (Onconc) — 최종 프로젝트 정리 및 발표 자료

> **멀티 에이전트 기반 유튜브 크리에이터 트렌드 탐색 · 벤치마킹 분석 · 스토리보드/촬영 대본 · 리스크 사전 진단 스튜디오**
>
> - **서비스명:** VibeCast (`Onconc`)
> - **기술 스택:** FastAPI · LangGraph · OpenAI `gpt-6-luna` (LLM/VLM) · OpenAI `whisper-1` (STT) · YouTube Data API v3 · yt-dlp · PySceneDetect · OpenCV · ReportLab PDF · Next.js 15 (App Router + TypeScript) · Docker Compose
> - **운영 배포:** Ubuntu 서버 단일 `8000`번 포트(`frontend 8000->3000`, `backend` 내부 격리 `backend:8000`)
> - **자동화 테스트:** `pytest` **39/39 통과**, TypeScript `tsc --noEmit` & 프로덕션 `next build` 통과

---

## 1. 서비스 한눈에 보기

유튜브 크리에이터가 기획 단계에서 겪는 4가지 병목을 하나의 멀티 에이전트 파이프라인으로 해결합니다.

1. **주제 선정 막막함:** 지금 뜨는 주제를 감이 아닌 **실시간 YouTube·뉴스·Google Trends 근거 데이터**로 추천
2. **레퍼런스 탐색 피로:** 남의 영상을 짜깁기해 AI TTS를 얹은 양산형 쇼츠를 걸러내고, **직접 출연·시연하는 오리지널 고성과 크리에이터 영상 4개**만 선별
3. **영상 해체·기획 시간 소요:** 선택한 레퍼런스 영상의 **자막·좋아요 상위 30개 댓글·약 5초당 1장 초고밀도 키프레임(최대 180장)**을 병렬 수집해 VLM으로 전 구간을 분석하고, 최종 리포트·분량별 스토리보드·교정 대본·촬영 대본 PDF까지 자동 생성
4. **업로드 리스크(나락) 우려:** 뒷광고·저작권·초상권·혐오·허위/과장·안전 6대 리스크를 **실제 추출 키프레임 근거**와 함께 사전 진단하고 예상 악플·수정 대안 제시

---

## 2. 전체 사용자 파이프라인 & 멀티 에이전트 아키텍처

```mermaid
flowchart LR
    Start["시작 화면 (경로 선택)"] --> PathA["경로 A: 지금 뜨는 주제 찾기 (4단계)"]
    Start --> PathB["경로 B: 벤치마킹 영상 바로 찾기 (3단계)"]

    PathA --> InputA["1. 기획 설정 (포맷·카테고리·중분류 선택)"]
    InputA --> TotalTrend["2. Total Trend Agent (4종 실시간 신호 -> 주제 4개)"]
    TotalTrend --> YTTrend["3. YouTube Trend Agent (2-트랙 검색 + 4계층 오리지널 필터 -> 영상 4개)"]

    PathB --> InputB["1. 기획 설정 (포맷·카테고리·주제/크리에이터)"]
    InputB --> YTTrend

    YTTrend --> HITL["Human-in-the-Loop (레퍼런스 영상 1개 선택)"]
    HITL --> Analysis["Analysis Agent (병렬 전처리 + 초고밀도 키프레임 + 병렬 VLM + 구조화 분석)"]
    Analysis --> Risk["Risk Agent (6대 리스크 체크리스트 + 근거 키프레임 + 예상 악플)"]
    Analysis --> UI["분석·리포트 페이지 (상단 최종 리포트 + 4개 탭)"]
    Risk --> UI
    UI -.-> TitleGen["On-Demand: 분석 기반 제목 후보 3개 생성"]
    UI -.-> ShootingPDF["On-Demand: Shooting Script Agent -> 촬영 대본 PDF 다운로드"]
```

### LangGraph 오케스트레이션 구조 & 시각화 (`backend/graph/workflow.py`, `backend/graph/state.py`)

`StateGraph(CreatorAgentState)` 공통 상태 계약을 중심으로 **3개의 독립 LangGraph 그래프**를 컴파일해 각 에이전트(`node.py`)를 결합했습니다.

```mermaid
flowchart TD
    State["CreatorAgentState (공통 공유 상태 · TypedDict)"]

    subgraph G1["1. total_trend_graph — POST /api/trends"]
        S1["START"] --> N1["total_trend_node (4종 실시간 신호 + LLM)"] --> E1["END"]
    end

    subgraph G2["2. youtube_trend_graph — POST /api/recommend"]
        S2["START"] --> N2["youtube_trend_node (2-트랙 검색 + 4계층 오리지널 필터)"] --> E2["END"]
    end

    subgraph G3["3. analyze_graph — POST /api/analyze (SSE 실시간 스트리밍)"]
        S3["START"] --> N3["analysis_node (병렬 전처리 + 초고밀도 키프레임 + 병렬 VLM)"]
        N3 --> N4["risk_node (6대 리스크 진단 + 근거 키프레임 검증)"]
        N4 --> E3["END"]
    end

    State -.-> G1
    State -.-> G2
    State -.-> G3

    R1["FastAPI trends.py"] -->|"ainvoke()"| G1
    R2["FastAPI recommend.py"] -->|"ainvoke()"| G2
    R3["FastAPI analyze.py (SSE)"] -->|"세부 진행률 콜백 + State 공유 실행"| G3
```

| 그래프 / API | 노드 흐름 | 실제 API 호출 방식 | 전송 방식 |
| :--- | :--- | :--- | :--- |
| **`total_trend_graph`** (`POST /api/trends`) | `START → total_trend_node → END` | `trends.py`에서 `await total_trend_graph.ainvoke(...)` **직접 실행** | JSON (150s 프록시) |
| **`youtube_trend_graph`** (`POST /api/recommend`) | `START → youtube_trend_node → END` | `recommend.py`에서 `await youtube_trend_graph.ainvoke(...)` **직접 실행** | JSON (150s 프록시) |
| **`analyze_graph`** (`POST /api/analyze`) | `START → analysis_node → risk_node → END` | `workflow.py`에 그래프 컴파일 + `analyze.py` SSE 라우트에서 `CreatorAgentState` 계약을 공유하며 `run_analysis_agent(on_progress=...)` → `risk_node(state)`로 **세부 진행률 실시간 스트리밍** | **SSE 실시간 스트리밍** |
| **On-Demand API** (`/api/titles`, `/api/shooting-script/pdf`) | `AnalysisReport` (+ `RiskReport`) → 제목 3개 / 촬영 대본 PDF | 사용자 요청 시 즉시 실행 | JSON / `application/pdf` |

#### 왜 `Analysis` 내부는 ReAct(`create_react_agent`) 대신 병렬 실행을 택했는가? (발표 Q&A 포인트)
- **초기 기획:** `Analysis Agent` 내부를 LangGraph `create_react_agent`로 6턴 직렬 툴콜링하는 구조로 설계
- **실측 병목:** 자막 → 키프레임 → 댓글 → VLM을 LLM이 한 턴씩 직렬 호출하면서 **약 160초** 소요 + 진행률 세분화 불가
- **최종 아키텍처 결정:**
  1. **에이전트 간 협업 계약·그래프 경계**는 `LangGraph` (`CreatorAgentState`, `node.py`, `workflow.py`)로 통일해 팀원별 독립 개발·테스트·확장성을 확보
  2. **에이전트 내부 전처리**는 결정론적 병렬 실행(`ThreadPoolExecutor`) + `on_progress` SSE 콜백으로 최적화해 **~160초 → ~42초(약 4배 단축)** 및 0.5초 단위 실시간 진행률 전송을 달성

> **발표 한 줄 요약:** *"팀원별 에이전트를 `CreatorAgentState` 공통 상태와 `StateGraph` 노드로 결합해 **`/api/trends`·`/api/recommend`는 LangGraph `ainvoke`로 직접 실행**하고, **`/api/analyze`는 동일 상태·노드 계약을 유지하면서 실시간 세부 진행률(SSE)과 4배 속도 최적화를 위해 내부 병렬 스트리밍으로 오케스트레이션**했습니다."*

---

## 3. 처음 기획했던 바와 변화한 부분 (Before → After)

초기 설계 문서(`onconc_project_structure.md`) 대비 실제 개발·테스트·사용자 피드백 과정에서 **9가지 핵심 아키텍처와 UX가 진화**했습니다.

| 구분 | 초기 기획 (Before) | 최종 구현 (After) | 변화 이유 (실측 근거) |
| :--- | :--- | :--- | :--- |
| **1. 사용자 진입 & 파이프라인** | 한 페이지 세로 스크롤 1~7단계 단일 폼 | **2-Path 시작 화면** (`지금 뜨는 주제 찾기` 4단계 vs `벤치마킹 영상 바로 찾기` 3단계) + 페이지 전환 위자드 | 주제가 없는 사용자와 이미 벤치마킹 주제가 있는 사용자의 파이프라인이 완전히 달라 혼란을 제거 |
| **2. 트렌드 탐색 구조** | 단일 `Trend Agent`가 카테고리 급상승 영상만 추천 | **`Total Trend Agent`**(실시간 4종 신호 → 주제·검색어 도출) + **`YouTube Trend Agent`**(영상 선별) 2단 분리 | 막연한 카테고리만 넣었을 때 시장·뉴스·검색 흐름 근거를 먼저 보고 주제를 고르는 과정이 필요 |
| **3. 입력 인터페이스** | 카테고리 + 크리에이터 + 자유 주제 텍스트 + 추천 수 선택 | `Short-form` 기본 포맷 + 10개 빠른 카테고리(`게임` 포함) + **카테고리별 고정 중분류(선택)** + 패션/뷰티 조건부 성별 필터 + **벤치마킹 크리에이터 경로 `포맷 → 크리에이터 → 카테고리(선택)` 재배치** + **추천 수 4개 고정 (2×2 그리드)** | 입력 피로를 줄이고, 크리에이터만 알고 있는 경우 카테고리 없이 바로 검색 가능하며 4개 카드가 안정적인 2×2 대칭 레이아웃을 형성 |
| **4. 레퍼런스 영상 선별** | YouTube 단일 검색 + 텍스트 기반 추천 | **2-트랙 병렬 검색** + **4계층 오리지널 크리에이터 필터**(재업로드·TTS·쿠팡팜·공장형 채널 차단, 구독자 규모별 떡상 지수 보정, **전 카테고리 썸네일 VLM 검증**, 부족분 자동 보강) | 소규모 AI TTS 짜깁기 쇼츠가 `조회수/구독자` 역설로 최상위에 오르는 문제를 해결 |
| **5. 키프레임 & VLM 예산** | 영상 길이 무관 **최대 24장** 추출, **VLM 최대 2회 × 10장**(롱폼 16장), 최대 20분 | **초고밀도 길이 비례 추출(약 5초당 1장: 숏츠 24장 · 10분 120장 · 15분+ 최대 180장)** + **VLM 병렬 전량 분석(최대 12회 × 15장)** + 최대 60분 지원 | 10~30분 롱폼에서 24장은 38~75초당 1장꼴로 중간 장면·화면 자막이 대거 누락되는 한계 극복 |
| **6. Analysis 실행 방식** | LangGraph `create_react_agent` 6턴 직렬 툴콜링 (~160초 소요) | **4종 전처리 병렬 실행(`ThreadPoolExecutor`)** + 경량 구조화 출력(`_AnalysisLLMOutput`) + JSON 캐싱 (**~42초, 약 4배 단축**) | ReAct 직렬 왕복과 LLM의 정적 키프레임 JSON 재출력 토큰 낭비를 제거 |
| **7. 6단계 대본/스토리보드 전략** | `Script Agent`가 매 분석마다 완전히 새로운 AI 대본을 자동 생성 | **원본 영상 근거 중심 분석**(장면 구성요소 · VLM 화면 자막으로 오타 교정한 대본 전문 · 분량별 요약 스토리보드) + 필요 시 **On-Demand 제목 생성** & **리스크 반영 촬영 대본 PDF(`Shooting Script Agent`)** | 원본에 없는 내용을 지어내는 할루시네이션을 차단하고, 크리에이터가 실제 원본 구조와 교정 대본을 먼저 정확히 파악한 뒤 촬영 대본을 뽑도록 개선 |
| **8. AI 모델 & 멀티모달** | `gpt-4o-mini` 기반 LLM/VLM | 전 에이전트 **`gpt-6-luna`** 업그레이드 + 추론 모델 호환 계층(`max_completion_tokens`, 8192+ 추론 버퍼, `gpt-5.4-mini` 자동 폴백) | 분석 깊이·문장 교정력·썸네일 판별 정확도를 대폭 향상하고 추론 토큰 잘림 방지 |
| **9. 분석·리포트 화면 구성** | 진행률 카드 상시 노출 + 4개 탭 안에 최종 리포트 포함 | **100% 완료 시 진행 상태 자동 숨김** + **`최종 리포트` 상단 고정** + 하단 4탭(**`1. 상세 리포트` · `2. 스토리보드` · `3. 대본 초안` · `4. 리스크 진단`**) + `원본 영상 전개 분석` 기본 접힘 | 핵심 요약과 수치·반응을 맨 위에서 바로 확인하고, 상세/스토리보드/대본/리스크를 중복 인상 없이 탐색 |

---

## 4. 각 에이전트별 역할 · 참고 데이터 · 결과값 상세

### 4-1. Total Trend Agent (시장·트렌드 주제 도출)
- **위치:** `backend/agents/total_trend/{agent,prompts,node}.py`, `backend/tools/total_trend_tools.py`
- **담당 역할:** 주제가 아직 없는 사용자를 위해 입력 카테고리(및 선택 중분류·제작 포맷)에 맞는 **지금 뜨는 콘텐츠 주제 4개**와 유튜브 검색용 핵심 쿼리를 생성

| 구분 | 상세 내용 |
| :--- | :--- |
| **사용자 입력** | `category`(필수), `video_format`(`shorts`/`longform`), `user_topic`(선택 중분류, 미선택 시 대분류 전체), `max_trends`(4) |
| **참고하는 외부 데이터 (4종 병렬 수집)** | 1. **YouTube 최근 30일 영상** (`youtube_recent`, 카테고리 도메인 쿼리 + `publishedAfter=30d`, 조회수 정렬 10건)<br>2. **한국 YouTube 실시간 인기 차트** (`youtube_popular`, 카테고리별 공식 `videoCategoryId` 필터 8건: IT=`28`, 게임=`20`, 뷰티/패션=`26`, 운동=`17`, 여행=`19`, 브이로그=`22`)<br>3. **Google News Korea RSS** (`google_news`, 최근 14일 `when:14d` 기사 8건)<br>4. **Google Trends KR RSS** (`google_trends`, 실시간 급상승 검색어 중 카테고리 `match_tokens` 일치 항목 6건) |
| **핵심 처리 & 가드레일** | - `validate_content_input`: 자모 나열(`ㅁㄴㅇㄹ`, `ㅋㅋㅋ`)·반복 문자 차단<br>- 수집 신호에 `S1, S2...` ID만 부여해 LLM에 전달 → LLM이 고른 `evidence_ids`를 Python이 실제 원본 URL·제목·지표로 1:1 강제 매핑(**가짜 링크 원천 차단**)<br>- 타 분야 혼입 금지 프롬프트 + 남성/여성 카테고리 성별 검색어 강제 보정 |
| **사용 모델** | `gpt-6-luna` (Structured Output: `_LLMTotalTrendOutput`) |
| **결과값 (`TotalTrendResponse`)** | - `overall_trend_brief`: 최근 14~30일 카테고리 흐름 1~2문장 요약<br>- `trends[]` (4개, 2×2 카드): `keyword`(화면 주제), `search_query`(YouTube 검색용 2~4단어), `summary`(트렌드 배경), `suggested_angle`(촬영 기획 각도), `heat_score`(추정 화제성), `evidences[]`(접기/펼치기 실시간 근거 링크) |

#### 외부 데이터 4종 수집·참조 상세 메커니즘 (발표 Q&A 대비)
웹 크롤링·브라우저 자동화 대신 **공식 REST API 2종 + 공개 RSS(XML) 피드 2종**을 `httpx` + `ThreadPoolExecutor(max_workers=4)`로 동시 병렬 수집합니다. (소스별 타임아웃·오류 발생 시 `_safe()` 래퍼가 격리해 나머지 정상 소스로 중단 없이 진행)

| 소스 | 호출 엔드포인트 / 방식 | 카테고리 정밀 필터 | 추출 필드 |
| :--- | :--- | :--- | :--- |
| **① YouTube 최근 30일** (`youtube_recent`) | YouTube Data API v3 `GET /search` + `/videos` | `publishedAfter=30d`, `regionCode=KR`, `relevanceLanguage=ko`, 중분류+성별 조합 또는 도메인 쿼리 2개 병렬·교차 병합 | 제목, 채널명, URL, 조회수, 업로드 경과일 (최대 10건) |
| **② 한국 YouTube 인기 차트** (`youtube_popular`) | YouTube Data API v3 `GET /videos?chart=mostPopular` | `regionCode=KR` + 카테고리 공식 `videoCategoryId` 지정 (전용 ID 없는 카테고리는 타 분야 잡음 방지를 위해 스킵) | 제목, 채널명, URL, 조회수, 업로드 경과일 (최대 8건) |
| **③ Google News 최근 14일** (`google_news`) | 공개 RSS `news.google.com/rss/search?q={쿼리}+when:14d&hl=ko&gl=KR&ceid=KR:ko` (API 키 불필요) | 카테고리 전용 `news_query`(+ 선택 중분류) + `when:14d` 필터 후 `xml.etree.ElementTree`로 `<item>` 파싱 | 기사 제목, 원문 URL, 발행일 (최대 8건) |
| **④ Google Trends KR 급상승** (`google_trends`) | 공개 RSS `trends.google.com/trending/rss?geo=KR` (API 키 불필요) | 상위 20개 실시간 급상승 검색어 중 카테고리 `match_tokens`(+ 중분류 토큰) 일치 항목만 필터링 | 급상승 키워드, 연관 뉴스 제목·URL, `ht:approx_traffic` (최대 6건) |

- **LLM 참조 및 할루시네이션 차단 절차:**
  1. 4종 소스 결과를 URL 기준으로 중복 제거한 뒤 고유 번호표 **`S1, S2, S3 ...`**(`signal_id`)를 부여합니다.
  2. LLM(`gpt-6-luna`)에는 **URL을 제외한 경량 메타데이터(`signal_id`, `source_type`, `title`, `metric`)만 전달**해 토큰을 절감하고 가짜 링크 생성을 원천 차단합니다.
  3. LLM은 반복 등장·고조회수·최신 트래픽 패턴을 묶어 트렌드 주제 4개와 근거 ID 목록(`evidence_ids`, 예: `["S1", "S7", "S14"]`)을 반환합니다.
  4. Python 후처리에서 `evidence_ids`를 원본 `signal_map`과 **1:1 역매핑**해 실제 클릭 가능한 원본 링크·제목·지표를 UI 카드에 그대로 노출합니다.

---

### 4-2. YouTube Trend Agent (고성과 오리지널 레퍼런스 영상 선별)
- **위치:** `backend/agents/trend/{agent,prompts,node}.py`, `backend/services/youtube_api.py`
- **담당 역할:** 선택한 트렌드 주제 또는 사용자가 직접 입력한 주제·크리에이터에 대해 **실제 벤치마킹 가치가 높은 오리지널 유튜브 영상 4개**를 선별

| 구분 | 상세 내용 |
| :--- | :--- |
| **사용자 입력** | `category`, `video_format`(`shorts`/`longform`), `user_topic`, `search_query`(트렌드 경로 연계), `benchmark_creator`(선택), `max_results`(4 고정) |
| **참고하는 외부 데이터** | 1. **YouTube Data API v3 `/search` 2-트랙 병렬 검색**: `order="relevance"` + 최근 180일 `order="viewCount"` (후보 25~35개 확보)<br>2. **YouTube `/videos` 상세 통계**: 조회수·좋아요·댓글·길이·설명(최대 500자)<br>3. **YouTube `/channels` 배치 메타데이터**: 채널 `subscriberCount` + **`videoCount`(총 영상 수)** 1회 일괄 조회<br>4. **실제 세로 숏츠 판별**: `HEAD https://www.youtube.com/shorts/{video_id}` 병렬 호출 (`200`=세로 숏츠, `303`=가로 롱폼)<br>5. **후보 썸네일 이미지 (상위 12개, `detail="low"`)** |
| **핵심 알고리즘 (4계층 오리지널 필터)** | 1. **1계층(메타데이터·공장형 차단):** `출처:`, `틱톡`, `도인`, `클로바더빙`, `타입캐스트`, 숏츠 쿠팡/프로필 링크 팜, 공장형 업로드(`영상 150개+ & 구독 1만 미만`), 조회수 대비 초저댓글 비율 감점 및 1차 배제<br>2. **2계층(정량 리밸런싱):** 소규모 채널(`구독 < 5천`)의 `outlier_ratio` 점수 상한을 `25점 → 10점`으로 제한(클립팜 떡상 역설 방지), 오리지널 구독자·활발한 댓글 소통 가산점<br>3. **3계층(전 카테고리 썸네일 VLM 검증):** 상위 12개 썸네일을 `gpt-6-luna` VLM으로 검사해 남의 영상 짜깁기·노란/빨간 어그로 자막 바 쇼츠(`is_original_creator: false` 또는 `originality_score < 55`) 및 반대 성별 출연자 탈락<br>4. **4계층(요청 개수 자동 보강):** 필터 후 부족 시 ① 1차 풀 차순위 추가 평가 → ② 카테고리별 크리에이터 친화 쿼리(`솔직 리뷰`, `코디 하울`, `플레이 리뷰`, `레시피` 등) → ③ 핵심 2단어 확장 검색으로 중복 없이 4개 충족 + 채널당 1개 우선 다양성 유지 |
| **사용 모델 (3단계 폴백 체인)** | 1순위: `gpt-6-luna` VLM (썸네일 12장 시각 검증, `timeout=50s`) → 2순위: `gpt-6-luna` 텍스트 전용 (`timeout=50s`) → 3순위: `gpt-5.4-mini` 텍스트 전용 (`timeout=35s`) → 최종 안전망: 정량 품질 점수 기반 반환 |
| **결과값 (`RecommendResponse`)** | - `videos[]` (4개, 2×2 카드): 제목·썸네일·채널명·구독자·조회수·길이, **`퀄리티 점수`**(관련도 30% + 완성도 20% + 오리지널리티 20% + 정량 30%), **`구독자 대비 N배 성과`**, **`좋아요율 %`**, 추천 이유(`reason`), `trend_keywords`, `Short-form`/`Long-form` 포맷 배지 |

---

### 4-3. Analysis Agent (멀티모달 영상 정밀 해체)
- **위치:** `backend/agents/analysis/{agent,prompts,node}.py`, `backend/services/{media_pipeline,stt_service,vlm_service,storage}.py`, `backend/tools/{media_tools,vision_tools}.py`
- **담당 역할:** 사용자가 선택한 레퍼런스 영상 1개를 **대사·화면·편집·댓글 관점에서 처음부터 끝(0%~100%)까지 정밀 분석**하고, 후속 탭과 에이전트의 단일 원천 데이터(`AnalysisReport`)를 생성

| 구분 | 상세 내용 |
| :--- | :--- |
| **입력** | 사용자가 선택한 `VideoCandidate` 1개 + `category` + `user_topic` |
| **참고하는 데이터 & 병렬 전처리** | 1. **자막 / 대사 (`fetch_transcript_tool`):** `youtube-transcript-api` 우선 추출 → 자막 없을 때만 `yt-dlp` 오디오 추출 후 **OpenAI `whisper-1` STT** 실행 (최대 18,000자 · 240세그먼트 반영, 임시 `.mp3/.m4a` 즉시 삭제)<br>2. **초고밀도 키프레임 (`extract_keyframes_tool`):** `yt-dlp` 480p 이하 단일 스트림 임시 다운로드 → `PySceneDetect`(15분 이하) + OpenCV 전 구간 시크로 **약 5초당 1장 기준 동적 추출**(숏츠 12~24장 · 5분 60장 · 10분 120장 · 15분+ **최대 180장**, 임시 `.mp4` 즉시 삭제, `.jpg`만 `/media/` 서빙)<br>3. **인기 댓글 (`fetch_top_comments_tool`):** YouTube 댓글 최대 100건 수집 후 좋아요 내림차순 **상위 30개** 추출<br>4. **최신 영상 통계 (`fetch_video_statistics`):** 누락된 조회수·좋아요·댓글 수 보강 |
| **핵심 처리** | - **병렬 전량 VLM 시각 분석:** 추출된 모든 키프레임을 1회 최대 15장(`detail="low"`)씩 시간순 청크로 분할해 `ThreadPoolExecutor(max_workers=4)`로 최대 12회(=180장 100%) 병렬 분석 → 화면 자막, 구도, 편집, 뒷광고·초상권·저작권·안전 요소 관찰<br>- **VLM 근거 기반 자동자막 오타 교정:** 화면에 실제 뜬 자막과 대조해 음성인식 오타(`녹강대`→`옆광대`, `볼펜이`→`볼패임`)만 정확히 교정하고 한 문장씩 정리(`clean_script_lines`, 창작 금지)<br>- **타임라인 정규화(`_normalize_sections`):** 전 구간 단조 증가 및 영상 끝점 정합성 보정 + 캐시(`keyframes.json`, `transcript.json`, `comments.json`, `vlm_analysis.json`) 재사용 |
| **사용 모델** | VLM: `gpt-6-luna` (`detail="low"`) / 구조화 분석: `gpt-6-luna` (8192+ 출력 버퍼, `gpt-5.4-mini` 폴백) / STT: `whisper-1` |
| **결과값 (`AnalysisReport`)** | - **상단 `최종 리포트`:** 영상 메타, 공개 통계(조회수·좋아요·댓글·길이), 연관 키워드·트렌드 해석, 초반 훅·성공 요인, 좋아요 상위 30개 시청자 반응 요약<br>- **탭 1 `상세 리포트`:** 자막 출처·동적 VLM 호출 수(`used/budget`), 초반 훅 시각/유지 장치, 접기/펼치기 `원본 영상 전개 분석`, 반복 편집 패턴, 접기/펼치기 초고밀도 키프레임 갤러리<br>- **탭 2 `스토리보드`:** `frontend/src/lib/storyboard.ts`가 `AnalysisReport` + `clean_script_lines` + 고유 키프레임을 포맷(`9:16` / `16:9`)·길이별로 재구성<br>- **탭 3 `대본 초안`:** 구간별 장면 구성요소, 문장 단위 교정 대본 전문(`clean_script_lines`), 추천 제목 탭 |

---

### 4-4. Risk Agent (리스크 · 나락 사전 진단)
- **위치:** `backend/agents/risk/{agent,checklist,prompts,node}.py`
- **담당 역할:** `AnalysisReport`와 추출 키프레임 목록을 6대 크리에이터 리스크 기준표와 대조해 **업로드 전 반드시 점검해야 할 위험 요소·근거 장면·예상 악플·수정 대안**을 도출

| 구분 | 상세 내용 |
| :--- | :--- |
| **입력 & 참고 데이터** | - `AnalysisReport` 전체 분석 내용(요약, 교정 대본, 구간별 시각/편집 소견, 1차 `potential_risk_hints`, 시청자 댓글 반응)<br>- 실제 추출된 키프레임 목록(`frame_id`, `timestamp_label`, `image_url`)<br>- 내장 **6대 리스크 법규·정책 체크리스트**(`checklist.py`): ① 뒷광고/표시광고(공정위 심사지침), ② 저작권(저작권법 제28조·Content ID), ③ 초상권/개인정보, ④ 혐오/비하/차별, ⑤ 허위/과장 정보(표시광고법·의료법·식품표시광고법), ⑥ 안전/위험행동 |
| **핵심 처리 & 가드레일** | - `evidence_frame_url` 정합성 검증: LLM이 반환한 근거 프레임 URL이 실제 추출된 `keyframes` 집합에 없으면 허구 URL 차단 및 유효 프레임으로 보정<br>- 점수-등급 일관성 보정(`score_to_level`: `safe` / `caution` / `warning` / `danger`) + 키 미설정/오류 시 규칙 기반 휴리스틱 폴백 |
| **사용 모델** | `gpt-6-luna` (Structured Output: `RiskReport`) |
| **결과값 (`RiskReport` → 탭 4 `리스크 진단`)** | - `overall_risk_score`(0~100) 및 `risk_level`(안전/주의/경고/위험)<br>- `risk_items[]`: 카테고리, 심각도, 근거 타임코드, **실제 추출 근거 키프레임 스냅샷**, 관련 법규/정책 참조<br>- `simulated_comments[]`: 페르소나별 예상 악플·트리거 포인트<br>- `mitigations[]`: 조치 유형(`rewrite_script`, `add_disclaimer`, `blur_or_cut` 등) + **Before → After 수정 예시**<br>- `pre_upload_checklist[]`: 업로드 전 최종 점검 체크리스트 |

---

### 4-5. Shooting Script Agent & Title Generator (On-Demand 제작 산출물)
- **위치:** `backend/agents/shooting_script/{agent,prompts}.py`, `backend/services/pdf_renderer.py`, `backend/agents/script/titles.py`
- **담당 역할:** 분석 결과와 리스크 진단을 바탕으로 크리에이터가 **촬영 현장에 바로 들고 갈 수 있는 완성형 촬영 대본 PDF**와 **분석 기반 제목 후보 3개**를 필요 시 즉시 생성

| 구분 | Shooting Script Agent (`POST /api/shooting-script/pdf`) | Title Generator (`POST /api/titles`) |
| :--- | :--- | :--- |
| **입력 & 참고 데이터** | 사용자가 스토리보드 탭에서 구성한 `scenes[]`(길이·장면 수·타임코드·원본 분석·대사·키프레임 URL) + `AnalysisReport` 핵심 인사이트 + **`RiskReport` 전체(위험 항목·수정 권고·예상 악플·체크리스트)** | `category`, `user_topic`, `trend_keywords`, `hook_type`, `hook_summary`, `success_factors`, `trend_relations` |
| **핵심 처리** | - 리스크 항목을 **사전 회피**하도록 대사·자막·연출 지시(`action_guide`, `spoken_lines`, `screen_caption`, `risk_note`)를 전면 재작성<br>- 이미지 URL·타임코드는 LLM이 건드리지 않고 입력 장면과 `scene_no` 기준으로 Python이 안전하게 병합<br>- ReportLab 기반 한글 PDF 렌더링(포맷별 이미지 비율 유지, 경로 탐색 차단) | - 원본 제목 복사 및 과장/조회수 보장 표현 금지<br>- 서로 다른 3가지 각도(궁금증 / 검색 의도 / 비교·실용)로 제목 3개 도출 |
| **사용 모델** | `gpt-6-luna` (실패 시 `ONCONC_LLM_MODEL` 재시도 → 결정론적 폴백) | `gpt-6-luna` (`TitleIdeasResponse`) |
| **결과값** | **`VibeCast` 브랜딩 촬영 대본 PDF 파일** (표지 메타 · 장면별 레퍼런스 스틸컷 · 행동강령/카메라 연출 · 실제 읽을 멘트 · 화면 자막 · 리스크 주의사항) | 클릭·복사 가능한 **추천 제목 후보 3개** |

#### 에이전트 간 데이터 전달 구조 (`Analysis → Risk` 자동 실행 + `Analysis & Risk → Shooting Script` On-Demand)
- **영상 선택 직후 자동 실행 (`POST /api/analyze`):**
  - `Analysis Agent`가 생성한 `AnalysisReport`를 **`Risk Agent`가 즉시 넘겨받아** 원본 영상의 6대 리스크(`RiskReport`)를 진단합니다.
  - 화면의 `2. 스토리보드`와 `3. 대본 초안` 탭은 매번 새 AI 대본을 무조건 창작하지 않고(할루시네이션 방지), `AnalysisReport`의 실제 구간·VLM 교정 대사(`clean_script_lines`)·키프레임을 바탕으로 구조화해 보여줍니다.
- **사용자 버튼 클릭 시 실행 (On-Demand):**
  - **`Shooting Script Agent`** (`촬영 대본 PDF 다운로드`): **`AnalysisReport` 결과(스토리보드 장면·훅·성공 요인·톤앤매너)와 `RiskReport` 결과(리스크 항목·예상 악플·수정 권고·체크리스트)를 모두 전달받아**, 위험 요소를 사전에 회피한 최종 촬영 대본(행동강령·멘트·화면 자막)을 생성하고 PDF로 렌더링합니다.
  - **`Title Generator`** (`분석 기반 제목 생성`): `AnalysisReport`의 훅·성공 요인·연관 트렌드를 전달받아 제목 후보 3개를 생성합니다.
- **발표 한 줄 요약:**
  > *"초기 기획의 `Analysis → Script → Risk` 직렬 구조에서, 할루시네이션을 막기 위해 **`Analysis → Risk`로 원본 구조와 리스크를 먼저 완전히 검증**하고, 최종 촬영 대본(**`Shooting Script Agent`**)은 **`Analysis` 결과와 `Risk` 진단 결과를 함께 받아 리스크를 회피한 촬영 대본 PDF를 생성**하는 구조로 발전시켰습니다."*

---

## 5. 발표용 핵심 트러블슈팅 하이라이트 TOP 6

발표 시 Q&A에서 *"개발하면서 가장 어려웠던 기술적 문제와 해결 방법"*으로 강조하기 좋은 6가지 사례입니다.

1. **분석 파이프라인 속도 4배 단축 (~160초 → ~42초) 및 SSE 5% 멈춤 해결**
   - ReAct 6턴 직렬 호출 → `ThreadPoolExecutor` 병렬 전처리 + 경량 구조화 스키마 + JSON 캐싱
   - Next.js `rewrites()`의 SSE 버퍼링·30초 타임아웃 → 전용 App Router Pass-through Route Handler(150초) + IPv4 직결로 0.5초 만에 실시간 스트리밍 전환
2. **AI TTS·클립 짜깁기 양산형 쇼츠 차단 (4계층 오리지널 크리에이터 필터)**
   - 구독자 2천 명 클립팜이 조회수 30만을 기록해 `떡상 지수` 150배 만점을 받는 **정량 지표 역설** 발견
   - `videoCount` 배치 조회 + 공장형/TTS/쿠팡팜 감점 + 구독자 구간별 `outlier` 상한 차등 + **전 카테고리 썸네일 VLM 검증**으로 오리지널 크리에이터만 선별
3. **롱폼 시각 정보 손실 해결 (고정 24장 → 초고밀도 최대 180장 전량 병렬 VLM)**
   - 10~30분 롱폼에서 24장(VLM 16장)은 장면 누락이 심각 → 약 5초당 1장 길이 비례 추출(최대 180장) + 15장×최대 12회 병렬 VLM 전량 분석 + 자막 18,000자 확장으로 개선
4. **`gpt-6-luna` 추론 토큰 잘림 방지 & VLM 화면 자막 기반 STT 오타 교정**
   - 추론 모델이 `max_completion_tokens` 내에 추론 토큰을 소비해 JSON이 잘리던 문제 → 출력 버퍼 8192+ 확장 및 모델 계열 호환 헬퍼 구축
   - VLM이 키프레임에서 읽은 화면 자막을 근거로 자동자막 오타(`녹강대`→`옆광대`, `볼펜이`→`볼패임`)를 대본 전문·스토리보드·PDF 전반에 일관 교정
5. **할루시네이션 원천 차단 설계 (Pass-by-Reference & URL 강제 매핑)**
   - 모든 에이전트가 이미지 바이너리나 외부 URL을 직접 생성하지 않고, Python이 발급한 `signal_id(S1..)` / `frame_id`만 참조해 실제 수집 데이터와 1:1 매핑
   - 무의미 입력(`ㅁㄴㅇㄹ`) 차단 가드레일 및 실 API 키 환경에서 가짜 Mock 폴백 금지
6. **프로덕션 배포 안정화 (단일 `:8000` 포트 Docker Compose & 150초 Route Handler)**
   - 호스트 3000번 포트 충돌을 피하기 위해 `backend`를 내부 네트워크(`backend:8000`)로 격리하고 `frontend`만 외부 `:8000`에 노출, `/api/recommend`, `/api/trends`, `/api/analyze`, `/api/shooting-script/pdf` 모두 전용 Route Handler로 30초 프록시 `ECONNRESET` 제거

---

## 6. 프로젝트의 한계점 및 향후 확장 방안 (Instagram Reels 확장 로드맵)

### 현재 프로젝트의 핵심 한계: 플랫폼이 YouTube로 한정
현재 VibeCast는 **YouTube(Shorts · Long-form)**에 최적화되어 있습니다. 그러나 실제 숏폼 크리에이터 시장은 YouTube Shorts와 **Instagram Reels(인스타그램 릴스)**를 동시에 운영하며 교차 벤치마킹하는 경우가 많기 때문에, 플랫폼이 YouTube 단일 채널로 한정되어 있다는 점이 가장 큰 한계입니다.

### 이번 버전에서 Instagram을 구현하지 못한 이유 (기술적 · 정책적 제약)

| 제약 영역 | YouTube (현재 구현 가능) | Instagram (이번 버전 미구현 사유) |
| :--- | :--- | :--- |
| **1. 공식 API 공개 탐색 범위** | **YouTube Data API v3**는 API 키만으로 공개 키워드 검색(`/search`), 지역별 인기 차트, 타 채널 영상·조회수·좋아요·댓글 수집을 합법적·즉시 지원 | **Meta Instagram Graph API**는 **본인 소유의 Business/Creator 계정** + 연결된 Facebook Page + App Review 심사 승인을 전제로 하며, **타인의 공개 릴스 키워드 검색·인기 랭킹·조회수/댓글 대량 조회를 공식적으로 제공하지 않음** (해시태그 API도 7일간 30개 제한 및 조회수 미제공) |
| **2. 비공식 크롤링 · 영상 다운로드 리스크** | `yt-dlp`로 공개 저해상도 스트림 안정 확보 가능 | 비공식 스크래핑 시 로그인 세션 쿠키 필수, 빈번한 IP 차단·계정 정지·Anti-bot 검증으로 서비스 안정성을 보장할 수 없으며 **Meta 이용약관(ToS) 위반 소지**가 큼 |
| **3. 자막/대사 전처리 비용·속도** | `youtube-transcript-api`로 1~2초 내 공식·자동 자막 확보 후 없을 때만 Whisper STT 실행 | 공식 자막 트랙 API가 없어 **모든 릴스에 대해 100% 영상 다운로드 + Whisper STT**가 필수 → 응답 지연 및 STT 비용 급증 |

> **설계 판단:** 비공식 크롤러로 불안정하고 약관 위반 소지가 있는 기능을 억지로 넣기보다, 공식 API 기반으로 **100% 합법적이고 재현 가능한 YouTube E2E 파이프라인**을 완성하는 데 집중했습니다.

### 단계별 개선 및 Instagram 확장 방안

핵심 분석 코어인 **`Analysis Agent`(키프레임 추출 · 병렬 VLM · Whisper STT), `Risk Agent`, `Shooting Script Agent`는 이미 YouTube에 종속되지 않은 미디어 독립 구조**로 설계되어 있어, 수집 계층만 확장하면 아래 3단계로 매끄럽게 확장할 수 있습니다.

1. **Phase 1 — 사용자 직접 업로드 & 본인 계정 Meta OAuth 연동 (즉시 실현 가능 · 100% 합법)**
   - 크리에이터가 직접 보유한 릴스/숏폼 영상(`.mp4`) 업로드 모드를 추가하거나, **Meta 공식 OAuth 로그인**으로 본인 Business/Creator 계정의 릴스 및 인사이트(재생·도달·저장·공유 수)를 합법적으로 연동합니다.
   - 기존 `media_pipeline.py`(OpenCV 키프레임) + `stt_service.py`(Whisper) + `vlm_service.py`(`gpt-6-luna`) + `Risk Agent`를 **그대로 100% 재사용**해 자사 릴스 성과 진단과 업로드 전 리스크 검수를 즉시 제공할 수 있습니다.
2. **Phase 2 — 플랫폼 어댑터 패턴 추상화 & 합법적 서드파티 크리에이터 데이터 API 연동**
   - 수집 계층을 `PlatformAdapter` 인터페이스(`YouTubeAdapter` / `InstagramAdapter` / `TikTokAdapter`)로 추상화해 공통 `VideoCandidate` 스키마로 정규화합니다.
   - Instagram 타인 릴스 트렌드·레퍼런스 탐색은 Meta Marketing Partner 등 **약관 준수 서드파티 크리에이터 데이터 API**를 `Total Trend Agent`와 `Discovery` 계층에 플러그인 방식으로 연결해 서비스 안정성과 법적 안전성을 동시에 확보합니다.
3. **Phase 3 — 크로스 플랫폼 원소스 멀티유즈(OSMU) 변환 에이전트**
   - YouTube에서 검증된 레퍼런스 1건을 분석한 `AnalysisReport`를 바탕으로, `Shooting Script Agent`가 **YouTube Shorts용**(검색 키워드·구독 전환 중심)과 **Instagram Reels용**(초반 3초 무음 시각 훅·저장/공유/댓글 DM 유도 캡션 중심) 촬영 대본·스토리보드를 동시에 출력하도록 확장합니다.

---

## 7. 검증 결과 & 발표 라이브 데모 추천 흐름

### 검증 현황
- **백엔드 단위/통합 테스트:** `pytest -v backend/tests` → **39/39 통과**
  - 전처리/초고밀도 적응형 키프레임, 분석 정규화·오타 교정, VLM 예산 통제, Total Trend 4종 신호·성별/카테고리 분리, YouTube Trend 4계층 오리지널 필터·부족분 자동 보강·카테고리 생략 크리에이터 추천, Risk 교차 검증, Shooting Script & 한글 PDF 렌더링
- **프론트엔드 검증:** `tsc --noEmit` 및 Docker 프로덕션 `next build` 통과
- **실서버 검증:** Ubuntu 서버 `onconc-backend-1`(`healthy`) + `onconc-frontend-1`(`:8000`) 라이브 E2E 동작 확인

### 3분 발표 시연 시나리오 추천
1. **시작 화면 (15초):** 2가지 경로 분기(`지금 뜨는 주제 찾기` vs `벤치마킹 영상 바로 찾기`) 소개 → **`지금 뜨는 주제 찾기`** 클릭
2. **기획 설정 → 트렌드 추천 (35초):** `Short-form`(기본 선택) + 빠른 카테고리(`IT 리뷰` 또는 `패션` + 타겟 성별) + 중분류(선택 또는 전체) → 2×2 트렌드 카드와 **`실시간 수집 근거` 아코디언**(실제 기사·유튜브 링크) 강조
3. **레퍼런스 영상 선별 (30초):** 마음에 드는 트렌드의 `유튜브 영상 찾기` 클릭 → 4계층 오리지널 필터를 통과한 2×2 오리지널 크리에이터 영상 4개(`퀄리티 점수`, `구독자 대비 N배 성과`, `좋아요율`) 중 1개 선택
4. **실시간 분석 & 결과 리포트 (1분 40초):**
   - SSE 실시간 진행 바가 100% 완료와 동시에 사라지고 **상단 `최종 리포트`**(공개 통계·성공 요인·인기 댓글 30개 요약)가 뜨는 화면 시연
   - **`1. 상세 리포트`**: 동적 VLM 호출 수, 접기/펼치기 `원본 영상 전개 분석`, 초고밀도 추출 키프레임 갤러리
   - **`2. 스토리보드`**: `Short-form` 9:16 세로 프레임(잘림 없음) + 길이 재구성 + **`촬영 대본 PDF 다운로드`**
   - **`3. 대본 초안`**: VLM 교정 대본 전문 + `분석 기반 제목 생성`
   - **`4. 리스크 진단`**: 종합 리스크 점수, 근거 키프레임 스냅샷, 예상 악플, Before→After 수정 대안
