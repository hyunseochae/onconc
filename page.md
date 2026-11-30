# VibeCast (Onconc) — 페이지별 입력 · 버튼 · 호출 매핑 명세 (`page.md`)

> 프론트엔드 단일 위자드([frontend/src/app/page.tsx](frontend/src/app/page.tsx))의 모든 화면 단계별로 **사용자 입력 항목**, **노출 버튼**, **클릭 시 호출되는 API · 에이전트 · 상태 전환**을 1:1로 정리한 문서입니다.

---

## 전체 페이지 이동 구조

```mermaid
flowchart LR
    P0["0. 시작 화면 (start)"] -->|"지금 뜨는 주제 찾기"| P1A["1-A. 기획 설정 · 트렌드 경로 (input)"]
    P0 -->|"벤치마킹 유튜브 영상 바로 찾기"| P1B["1-B. 기획 설정 · 크리에이터 경로 (input)"]
    P1A -->|"POST /api/trends"| P2["2. 트렌드 추천 (trends)"]
    P2 -->|"POST /api/recommend"| P3["3. 레퍼런스 영상 (videos)"]
    P1B -->|"POST /api/recommend"| P3
    P3 -->|"POST /api/analyze (SSE)"| P4["4. 분석 · 리포트 (analysis)"]
    P4 -->|"새 기획 시작"| P0
```

- **상단 단계 네비게이션(`.wizard-stepper`):** 시작 화면(`start`)에서는 숨겨지고, 경로 선택 후에만 활성화됩니다.
  - **트렌드 경로(`trend`) 4단계:** `1. 기획 설정` → `2. 트렌드 추천` → `3. 레퍼런스 영상` → `4. 분석 · 리포트`
  - **크리에이터 경로(`direct`) 3단계:** `1. 기획 설정` → `2. 레퍼런스 영상` → `3. 분석 · 리포트`
  - 각 스텝 버튼은 해당 단계의 데이터가 존재하거나 진행 중일 때 활성화되며, 클릭 시 해당 페이지로 즉시 이동(`goToStep`)합니다.

---

## 페이지 0. 시작 화면 (`currentStep === "start"`)

- **컴포넌트:** `frontend/src/app/page.tsx`
- **입력 항목:** 없음 (경로 선택 전용 화면)
- **버튼 및 동작:**

| 버튼 | 동작 / 호출 대상 | 다음 화면 |
| :--- | :--- | :--- |
| **`지금 뜨는 주제 찾기`**<br>*(주제가 아직 없어요. 추천받을래요.)* | `handleChooseEntryPath("trend")` — `entryPath = "trend"` 설정 (API 호출 없음) | `1-A. 기획 설정 (트렌드 경로 · 4단계)` |
| **`벤치마킹 유튜브 영상 바로 찾기`**<br>*(저는 벤치마킹하고 싶은 주제가 있어요.)* | `handleChooseEntryPath("direct")` — `entryPath = "direct"` 설정 (API 호출 없음) | `1-B. 기획 설정 (크리에이터 경로 · 3단계)` |

---

## 페이지 1-A. 기획 설정 — 트렌드 추천 경로 (`currentStep === "input"`, `entryPath === "trend"`)

- **컴포넌트:** `frontend/src/components/InputForm.tsx` + `frontend/src/lib/categories.ts`
- **입력 항목:**

| 순서 | 입력 항목 | UI 형태 | 필수 여부 | 기본값 / 설명 |
| :---: | :--- | :--- | :---: | :--- |
| 1 | **제작 포맷** | `Short-form` / `Long-form` 토글 | **필수** | 기본값 `Short-form` (`"shorts"`) |
| 2 | **빠른 카테고리** | 10개 칩 (`IT 리뷰`, `게임`, `요리`, `먹방`, `뷰티`, `패션`, `재테크/경제`, `브이로그`, `운동/건강`, `여행`) | 선택(보조) | 클릭 시 콘텐츠 카테고리에 즉시 입력, 중분류 목록 고정 갱신 |
| 3 | **타겟 성별** *(조건부)* | `전체` / `남성` / `여성` 칩 | 선택 | `패션`/`뷰티` 계열 카테고리일 때만 노출 (기본값 `전체`) |
| 4 | **중분류** | `전체` + 카테고리별 고정 중분류 5개 칩 | 선택 | 기본값 `전체`(미선택 시 대분류 전체 탐색). 선택 시 `user_topic`으로 전달 |
| 5 | **콘텐츠 카테고리** | 텍스트 입력 (`<input id="category">`) | **필수** | 빠른 카테고리 칩과 양방향 연동 |

- **버튼 및 동작:**

| 버튼 | 활성 조건 | 호출 API / 에이전트 | 전달 Payload & 다음 화면 |
| :--- | :--- | :--- | :--- |
| **`← 시작 화면으로 (경로 변경)`** | 항상 활성 | 없음 (`goToStep("start")`) | `0. 시작 화면` 이동 |
| **`Short-form` / `Long-form`** | 항상 활성 | 없음 (`setVideoFormat`) | 포맷 상태 변경 |
| **빠른 카테고리 / 타겟 성별 / 중분류 칩** | 항상 활성 | 없음 (`handleCategorySelect` / `onTargetGenderChange` / `onSubcategoryChange`) | 카테고리 변경 시 호환되지 않는 성별·중분류 자동 초기화 |
| **`지금 뜨는 주제 추천받기 →`** *(Submit)* | 제작 포맷 + 카테고리 입력 시 | **`POST /api/trends`**<br>→ LangGraph `total_trend_graph.ainvoke()`<br>→ **`Total Trend Agent`** | `{ category, video_format, benchmark_creator: null, user_topic: selectedSubcategory \|\| null, max_trends: 4 }`<br>→ **`2. 트렌드 추천`** 이동 |
| **`이미 주제가 정해져 있나요? 벤치마킹 영상 바로 찾기로 전환 →`** | 항상 활성 | 없음 (`setEntryPath("direct")`) | 같은 화면에서 `1-B. 크리에이터 경로`로 즉시 전환 |

---

## 페이지 1-B. 기획 설정 — 벤치마킹 크리에이터 경로 (`currentStep === "input"`, `entryPath === "direct"`)

- **컴포넌트:** `frontend/src/components/InputForm.tsx`
- **입력 항목 (배치 순서: 제작 포맷 → 벤치마킹 크리에이터 → 콘텐츠 카테고리(선택)):**

| 순서 | 입력 항목 | UI 형태 | 필수 여부 | 기본값 / 설명 |
| :---: | :--- | :--- | :---: | :--- |
| 1 | **제작 포맷** | `Short-form` / `Long-form` 토글 | **필수** | 기본값 `Short-form` (`"shorts"`) |
| 2 | **벤치마킹 크리에이터** | 텍스트 입력 (`<input id="creator">`) | **필수** *(주제 입력 시 선택)* | 유튜브 채널명 (예: `잇섭`, `곽튜브`, `침착맨`) |
| 3 | **내 콘텐츠 주제** | 텍스트 입력 (`<input id="topic">`) | 선택 | 특정 주제 추가 필터 (비워두면 크리에이터 대표 영상 탐색) |
| 4 | **빠른 카테고리** *(선택)* | 10개 칩 (재클릭 시 선택 해제) | 선택 | 비워도 검색 가능 |
| 5 | **타겟 성별** *(조건부)* | `전체` / `남성` / `여성` 칩 | 선택 | `패션`/`뷰티` 선택 시에만 노출 |
| 6 | **콘텐츠 카테고리** *(선택)* | 텍스트 입력 (`<input id="category">`) | 선택 | 입력한 경우에만 요청 JSON에 `category` 포함 |

- **버튼 및 동작:**

| 버튼 | 활성 조건 | 호출 API / 에이전트 | 전달 Payload & 다음 화면 |
| :--- | :--- | :--- | :--- |
| **`← 시작 화면으로 (경로 변경)`** | 항상 활성 | 없음 (`goToStep("start")`) | `0. 시작 화면` 이동 |
| **`벤치마킹 유튜브 영상 찾기 →`** *(Submit)* | 제작 포맷 + (크리에이터 **또는** 주제) 입력 시 *(카테고리 비워도 활성)* | **`POST /api/recommend`**<br>→ LangGraph `youtube_trend_graph.ainvoke()`<br>→ **`YouTube Trend Agent`** | `{ video_format, benchmark_creator, user_topic, max_results: 4, ...(category 선택 시 category 포함) }`<br>→ **`3. 레퍼런스 영상`** 이동 |
| **`아직 주제가 막막하신가요? 지금 뜨는 주제부터 추천받기 →`** | 항상 활성 | 없음 (`setEntryPath("trend")`) | 같은 화면에서 `1-A. 트렌드 경로`로 즉시 전환 |

---

## 페이지 2. 트렌드 추천 (`currentStep === "trends"`)

- **컴포넌트:** `frontend/src/components/TotalTrendPanel.tsx`
- **표시 내용:** `Total Trend Agent`가 실시간 4종 신호(YouTube 최근 30일·인기 차트·Google News 14일·Google Trends KR)로 도출한 **2×2 트렌드 카드 4개** (주제, 추정 화제성, YouTube 검색어, 요약, 추천 기획 각도)
- **입력 항목:** 없음 (카드 선택형)
- **버튼 및 동작:**

| 버튼 | 위치 | 호출 API / 에이전트 | 전달 Payload & 다음 화면 |
| :--- | :--- | :--- | :--- |
| **`← 기획 설정으로`** | 상단 네비게이션 | 없음 (`goToStep("input")`) | `1-A. 기획 설정` 복귀 |
| **`레퍼런스 영상 보기 →`** *(추천 결과 있을 때)* | 상단 네비게이션 | 없음 (`goToStep("videos")`) | 이미 조회한 `3. 레퍼런스 영상` 이동 |
| **`실시간 수집 근거 (N건) · 펼치기 ▾ / 접기 ▴`** | 각 트렌드 카드 | 없음 (`toggleEvidence`) | 카드 내부 아코디언 토글 — 실제 수집된 유튜브 영상·뉴스 기사·구글 트렌드 원문 링크 표시 (클릭 시 새 탭 이동) |
| **`유튜브 영상 찾기`** | 각 트렌드 카드 하단 | **`POST /api/recommend`**<br>→ LangGraph `youtube_trend_graph.ainvoke()`<br>→ **`YouTube Trend Agent`** | `{ category, video_format, benchmark_creator, user_topic: item.keyword, selected_trend: item.keyword, search_query: item.search_query, max_results: 4 }`<br>→ **`3. 레퍼런스 영상`** 이동 |

---

## 페이지 3. 레퍼런스 영상 선택 (`currentStep === "videos"`)

- **컴포넌트:** `frontend/src/components/VideoRecommendList.tsx`
- **표시 내용:** `YouTube Trend Agent`가 4계층 오리지널 크리에이터 필터로 선별한 **2×2 레퍼런스 영상 카드 4개** (우측 상단 `Short-form`/`Long-form` 배지, 썸네일, 채널·구독자·조회수·길이, `퀄리티 점수`, `구독자 대비 N배 성과`, `좋아요율`, 추천 이유, 트렌드 키워드)
- **입력 항목:** 없음 (영상 1개 선택 — Human-in-the-Loop)
- **버튼 및 동작:**

| 버튼 | 위치 | 호출 API / 에이전트 | 전달 Payload & 다음 화면 |
| :--- | :--- | :--- | :--- |
| **`← 트렌드 추천으로`** 또는 **`← 기획 설정으로`** | 상단 네비게이션 | 없음 (`goToStep`) | 이전 단계 복귀 |
| **`분석 리포트 보기 →`** *(분석 이력 있을 때)* | 상단 네비게이션 | 없음 (`goToStep("analysis")`) | `4. 분석 · 리포트` 이동 |
| **`이 영상 분석하기`** *(분석 완료 영상은 `이 영상 다시 분석`)* | 각 영상 카드 하단 | **`POST /api/analyze` (SSE 스트리밍)**<br>→ **`Analysis Agent`** (병렬 전처리 + 초고밀도 키프레임 + 병렬 VLM + 구조화 분석)<br>→ **`Risk Agent`** (6대 리스크 진단) | `{ selected_video, category (미지정 시 크리에이터명 폴백), benchmark_creator, user_topic }`<br>→ **`4. 분석 · 리포트`** 이동 후 실시간 SSE 이벤트(`status`, `analysis_result`, `risk_result`, `done`) 수신 |
| **`원본`** | 각 영상 카드 하단 | 외부 링크 (`<a target="_blank">`) | YouTube 원본 영상 새 탭에서 열기 |

---

## 페이지 4. 분석 · 리포트 (`currentStep === "analysis"`)

- **상단 공통 바 & 고정 영역:**
  - **상단 네비게이션 버튼:**
    - **`← 다른 영상 선택`** → `3. 레퍼런스 영상` 이동 (`goToStep("videos")`)
    - **`새 기획 시작`** → 진행 중 요청 Abort + 전체 상태 초기화(제작 포맷 `"shorts"`, 나머지 빈 값) + `0. 시작 화면` 이동 (`handleStartNewPlan`)
  - **실시간 파이프라인 진행 상태 (`AnalysisProgress.tsx`):** `status.progress < 100` && `status.step !== "done"` 동안만 표시, **100% 완료 시 자동 숨김**
  - **상단 고정 `최종 리포트` (`AnalysisSummaryCard.tsx`):** `Analysis Agent` 결과(메타·조회수/좋아요/댓글/길이·연관 키워드·성공 요인·좋아요 상위 30개 댓글 요약) 상시 노출

- **하단 4개 결과 탭 바 (`ResultTab`):**
  - **`1. 상세 리포트`** *(기본 선택)* · **`2. 스토리보드`** · **`3. 대본 초안`** · **`4. 리스크 진단`** → 클릭 시 `setActiveTab(...)` 전환 (추가 API 호출 없음)

---

### 탭 4-1. `1. 상세 리포트` (`DetailedReportPanel.tsx`)
- **데이터 출처:** `Analysis Agent` (`AnalysisReport`)
- **입력 항목:** 없음
- **버튼 및 동작:**

| 버튼 | 동작 / 호출 대상 | 결과 |
| :--- | :--- | :--- |
| **`펼쳐보기 ▾` / `접기 ▴`** *(원본 영상 전개 분석)* | 로컬 상태 토글 (`showTimelineAnalysis`, 기본값 접힘) | 구간별 키프레임(9:16/16:9)·구간 요약·화면 관찰·편집 패턴 상세 목록 펼치기/접기 |
| **`전체 N장 모두 보기` / `24장만 간단히 보기`** *(추출 키프레임 24장 초과 시)* | 로컬 상태 토글 (`showAllKeyframes`, 기본값 24장 미리보기) | 초고밀도 추출 키프레임(최대 180장, `loading="lazy"`) 전체 갤러리 펼치기/접기 |

---

### 탭 4-2. `2. 스토리보드` (`StoryboardPanel.tsx` + `ScriptDownloadButton.tsx`)
- **데이터 출처:** `AnalysisReport` + `frontend/src/lib/storyboard.ts` (스토리보드 카드 구성) / PDF 다운로드 시 `Shooting Script Agent`
- **입력 항목:**

| 입력 항목 | UI 형태 | 설명 |
| :--- | :--- | :--- |
| **스토리보드 길이** | `<select id="storyboard-length">` | - `Short-form`: `20초(4장면)` · `30초(6장면, 기본)` · `45초(8장면)` · `1분(10장면)` · `2분(12장면)` · `3분(14장면)`<br>- `Long-form`: `3분(8장면)` · `5분(10장면, 기본)` · `10분(12장면)` · `15분(15장면)` |

- **버튼 및 동작:**

| 버튼 | 호출 API / 에이전트 | 전달 Payload & 결과 |
| :--- | :--- | :--- |
| **`스토리보드 다시 구성`** | 없음 (프론트 `buildStoryboardScenes` 즉시 재계산) | 선택한 길이·장면 수에 맞춰 고유 키프레임 + VLM 교정 대사(`clean_script_lines`) 기반 9:16/16:9 스토리보드 재생성 |
| **`대본 다운로드`** (`ScriptDownloadButton.tsx`) | **`POST /api/shooting-script/pdf`**<br>→ **`Shooting Script Agent`** (`gpt-6-luna`)<br>→ **ReportLab PDF Renderer** | `{ category, user_topic, video_title, target_length_sec, hook_type, hook_summary, success_factors, tone_and_manner, target_audience, scenes[], risk_report }`<br>→ **`Analysis` + `Risk` 결과를 모두 반영한 촬영 대본 PDF 파일 자동 다운로드** |

---

### 탭 4-3. `3. 대본 초안` (`ScriptResultPanel.tsx`)
- **데이터 출처:** `Analysis Agent` (`AnalysisReport`) / 추천 제목 생성 시 `Title Generator`
- **서브탭 버튼 (`panel` 전환, 기본값 `장면 구성요소`):** `추천 제목` · `장면 구성요소` · `대본 전문`
- **서브탭별 버튼 및 동작:**

| 서브탭 | 버튼 | 호출 API / 에이전트 | 결과 |
| :--- | :--- | :--- | :--- |
| **장면 구성요소** | **`구성 복사`** | 없음 (`navigator.clipboard.writeText`) | 전체 구간 타임코드·전개·화면·편집 텍스트 클립보드 복사 |
| **대본 전문** | **`대본 복사`** | 없음 (`navigator.clipboard.writeText`) | VLM 교정된 문장 단위 대본 전문(`clean_script_lines`) 클립보드 복사 |
| **추천 제목** | **`✦ 분석 기반 제목 생성`** | **`POST /api/titles`**<br>→ **`Title Generator`** (`backend/agents/script/titles.py`, `gpt-6-luna`) | `{ category, user_topic, trend_keywords, hook_type, hook_summary, success_factors, trend_relations }`<br>→ 서로 다른 각도의 제목 후보 3개 반환 |
| **추천 제목** | **제목 후보 1~3 클릭** | 없음 (`setSelectedTitle`) | 선택한 제목 하이라이트 및 하단 복사 바에 반영 |
| **추천 제목** | **`제목 복사`** | 없음 (`navigator.clipboard.writeText`) | 선택한 제목 클립보드 복사 |

---

### 탭 4-4. `4. 리스크 진단` (`RiskReportPanel.tsx`)
- **데이터 출처:** `Risk Agent` (`RiskReport`, `/api/analyze` SSE의 `risk_result` 이벤트로 수신)
- **입력 항목 / 버튼:** 없음 (조회 전용 리포트 — 종합 리스크 점수·등급, 감지된 리스크 항목 + 근거 키프레임 스냅샷, 예상 비판/악플 시뮬레이션, Before→After 수정 대안, 업로드 전 최종 체크리스트 표시)

---

## API 엔드포인트 · 에이전트 호출 요약표

| 엔드포인트 | 호출 페이지 & 버튼 | 실행 백엔드 / 에이전트 | 타임아웃 |
| :--- | :--- | :--- | :---: |
| `POST /api/trends` | `1-A. 기획 설정` → `지금 뜨는 주제 추천받기 →` | `total_trend_graph` → **`Total Trend Agent`** | 150초 (전용 Route Handler) |
| `POST /api/recommend` | `1-B. 기획 설정` → `벤치마킹 유튜브 영상 찾기 →`<br>`2. 트렌드 추천` → `유튜브 영상 찾기` | `youtube_trend_graph` → **`YouTube Trend Agent`** | 150초 (전용 Route Handler) |
| `POST /api/analyze` | `3. 레퍼런스 영상` → `이 영상 분석하기` | **`Analysis Agent`** → **`Risk Agent`** (SSE) | 스트리밍 (전용 Route Handler) |
| `POST /api/titles` | `4-3. 대본 초안` → `✦ 분석 기반 제목 생성` | **`Title Generator`** (`script/titles.py`) | 120초 |
| `POST /api/shooting-script/pdf` | `4-2. 스토리보드` → `대본 다운로드` | **`Shooting Script Agent`** + ReportLab PDF | 150초 (전용 Route Handler) |
