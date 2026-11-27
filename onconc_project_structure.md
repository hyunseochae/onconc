# Onconc — 크리에이터 벤치마킹 & 리스크 감지 웹 서비스 설계 가이드

본 문서는 멀티 에이전트 기반 크리에이터 지원 웹 서비스(`onconc`)의 전체 디렉토리 구조와 구현 시 반드시 준수해야 할 아키텍처 제약 조건을 정의합니다.

---

## 1. 서비스 파이프라인 개요 (1~7단계)

1. **사용자 입력 (필수/선택):** 콘텐츠 카테고리(필수), 벤치마킹 크리에이터(선택), 내 콘텐츠 주제(선택)
2. **트렌드 탐색 및 추천 (`Trend Agent`):** 크리에이터 미입력 시 카테고리 급상승 영상 N개 추천, 입력 시 해당 크리에이터의 주요 영상 추천
3. **사용자 영상 선택 (Human-in-the-Loop):** 추천된 N개 영상 중 분석할 1개 영상 선택
4. **미디어 전처리 및 멀티모달 분석 (`Analysis Agent` - 5번):**
   - `youtube-transcript-api`로 자막 우선 추출 (자막이 없을 때만 `yt-dlp` 오디오 추출 후 STT)
   - `yt-dlp` 저해상도(480p 이하) 다운로드 → `PySceneDetect` / `OpenCV` 장면 전환 기반 키프레임 추출 및 리사이징
   - 에이전트 툴콜링(Pass-by-Reference)으로 핵심 구간만 선별해 VLM 분석 수행
5. **벤치마킹 대본 생성 (`Script Agent` - 6번):** 5번 분석 리포트를 바탕으로 새 대본(타임코드, 나레이션, 촬영/편집 가이드) 생성
6. **위험 요소 / 나락 감지 (`Risk Agent` - 7번):** 원본 영상과 생성된 대본을 교차 검증해 논란 리스크(뒷광고, 저작권, 초상권, 혐오/비하, 허위·과장 정보, 안전 등), 근거 키프레임, 예상 악플 및 수정 대안 제공

---

## 2. 전체 디렉토리 구조 (`onconc/`)

```text
onconc/
├── .gitignore                              # .env, __pycache__, node_modules, backend/media/*, *.mp4, *.mp3
├── .env.example                            # OPENAI_API_KEY, YOUTUBE_API_KEY, NEXT_PUBLIC_API_BASE_URL 템플릿
├── docker-compose.yml                      # backend(FastAPI) + frontend(Next.js) 통합 실행 설정
├── README.md                               # 프로젝트 실행 방법 및 파트별 역할 정리
│
├── backend/                                # FastAPI + LangGraph 멀티 에이전트 서버
│   ├── __init__.py
│   ├── Dockerfile                          # python:3.11-slim + apt install ffmpeg + requirements.txt
│   ├── requirements.txt                    # fastapi, uvicorn, langgraph, langchain-openai, yt-dlp, scenedetect, opencv-python-headless 등
│   │
│   ├── media/                              # [런타임 저장소] 영상별 키프레임(.jpg) 및 JSON 캐시 (정적 서빙 대상)
│   │   └── .gitkeep
│   │
│   ├── app/                                # 웹 API 진입점
│   │   ├── __init__.py
│   │   ├── main.py                         # FastAPI 앱 생성, CORS 설정, /media StaticFiles 마운트, 라우터 등록
│   │   ├── job_manager.py                  # asyncio.Semaphore 기반 동시 영상 분석 수 제한 및 작업 상태 관리
│   │   └── routes/
│   │       ├── __init__.py
│   │       ├── recommend.py                # POST /api/recommend (1~3번: 카테고리/크리에이터 -> 추천 영상 N개)
│   │       └── analyze.py                  # POST /api/analyze (4~7번: 선택 영상 -> SSE 스트리밍으로 5,6,7번 결과 전송)
│   │
│   ├── graph/                              # [팀 공통] LangGraph 오케스트레이션
│   │   ├── __init__.py
│   │   ├── config.py                       # LLM/VLM 모델명, recursion_limit, 최대 영상 길이, 최대 키프레임 수 설정
│   │   ├── state.py                        # CreatorAgentState (1~7단계 전체 공유 TypedDict)
│   │   └── workflow.py                     # discovery_graph(1~3번) / analyze_graph(5 -> 6 -> 7번) 컴파일
│   │
│   ├── schemas/                            # [팀 공통] 프론트엔드 및 파트 간 Pydantic 입출력 계약
│   │   ├── __init__.py
│   │   ├── discovery.py                    # RecommendRequest, VideoCandidate, RecommendResponse
│   │   ├── analysis.py                     # [우선 구현] KeyframeMeta, HookAnalysis, SectionBreakdown, PotentialRiskHint, AnalysisReport
│   │   ├── script.py                       # ScriptSection, GeneratedScript
│   │   └── risk.py                         # [우선 구현] RiskItem(evidence_frame_url 포함), SimulatedComment, Mitigation, RiskReport
│   │
│   ├── agents/                             # 4개 역할별 에이전트 (폴더 완전 분리)
│   │   ├── __init__.py
│   │   ├── trend/                          # 1~3번 Trend Agent (팀원 파트 / 초기 Mock 구현)
│   │   │   ├── __init__.py
│   │   │   ├── prompts.py                  # 트렌드 탐색 및 추천 이유 생성 프롬프트
│   │   │   ├── agent.py                    # 검색 툴 바인딩 에이전트
│   │   │   └── node.py                     # LangGraph trend_node
│   │   ├── analysis/                       # 5번 Analysis Agent [우선 구현]
│   │   │   ├── __init__.py
│   │   │   ├── prompts.py                  # 툴 호출 순서, VLM 최대 2회 제한, 구조화 분석 프롬프트
│   │   │   ├── agent.py                    # create_react_agent + AnalysisReport 구조화 출력
│   │   │   └── node.py                     # asyncio.to_thread 래핑된 LangGraph analysis_node
│   │   ├── script/                         # 6번 Script Agent (팀원 파트 / 초기 Mock 구현)
│   │   │   ├── __init__.py
│   │   │   ├── prompts.py                  # 분석 리포트 기반 벤치마킹 대본 생성 프롬프트
│   │   │   ├── agent.py                    # GeneratedScript 구조화 생성
│   │   │   └── node.py                     # LangGraph script_node
│   │   └── risk/                           # 7번 Risk Agent [우선 구현]
│   │       ├── __init__.py
│   │       ├── checklist.py                # 나락 감지 카테고리·심각도 기준표 (뒷광고, 저작권, 초상권, 혐오, 허위정보, 안전)
│   │       ├── prompts.py                  # 원본 영상 + 생성 대본 교차 검수 & 가상 악플 생성 프롬프트
│   │       ├── agent.py                    # RiskReport 구조화 생성 (필요 시 웹 검색 툴 바인딩)
│   │       └── node.py                     # LangGraph risk_node
│   │
│   ├── tools/                              # 에이전트 바인딩용 Tool 래퍼 (경량 JSON + 경로/URL만 반환)
│   │   ├── __init__.py
│   │   ├── discovery_tools.py              # search_trending_videos, get_creator_videos (팀원 파트)
│   │   ├── media_tools.py                  # [우선 구현] fetch_transcript_tool, extract_keyframes_tool, fetch_top_comments_tool
│   │   ├── vision_tools.py                 # [우선 구현] analyze_visual_segments_tool (구간 지정 VLM 호출)
│   │   └── risk_tools.py                   # [우선 구현] search_controversy_tool (밈·사건·법규 확인용 웹 검색, 선택)
│   │
│   ├── services/                           # LLM 비의존 순수 로직 & 외부 API 클라이언트
│   │   ├── __init__.py
│   │   ├── storage.py                      # [우선 구현] video_id 추출, backend/media 절대경로 관리, 캐시 로드/저장, 임시 mp4/mp3 삭제
│   │   ├── youtube_api.py                  # YouTube Data API v3 래퍼 (영상 검색, 채널 조회, 인기 댓글 수집)
│   │   ├── media_pipeline.py               # [우선 구현] yt-dlp, youtube-transcript-api, PySceneDetect, OpenCV 키프레임 추출
│   │   ├── stt_service.py                  # [우선 구현] 자막 없는 영상 전용 Whisper STT 래퍼
│   │   └── vlm_service.py                  # [우선 구현] 선별 키프레임 base64 인코딩 + detail="low" 멀티모달 호출
│   │
│   └── tests/                              # 파트별 독립 테스트 및 목업 데이터
│       ├── __init__.py
│       ├── fixtures/
│       │   ├── mock_selected_video.json    # 4번 출력 대용 (5번 단독 테스트용)
│       │   ├── mock_analysis_report.json   # 5번 출력 샘플 (6번 팀원 전달 & 7번 단독 테스트용)
│       │   └── mock_generated_script.json  # 6번 출력 대용 (7번 단독 테스트용)
│       ├── test_media_pipeline.py          # [우선 구현] 전처리 단독 검증
│       ├── test_analysis_agent.py          # [우선 구현] 5번 툴콜링 전체 검증
│       └── test_risk_agent.py              # [우선 구현] 7번 리스크 감지 검증
│
└── frontend/                               # Next.js (App Router + TypeScript) 웹 UI
    ├── Dockerfile
    ├── package.json
    ├── next.config.ts                      # /api, /media 요청을 백엔드(FastAPI)로 프록시 설정
    ├── tsconfig.json
    ├── .env.local.example                  # NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
    └── src/
        ├── app/
        │   ├── layout.tsx                  # 공통 레이아웃 및 메타데이터
        │   ├── globals.css                 # 전역 스타일
        │   └── page.tsx                    # 1~7단계 메인 워크플로우 페이지
        ├── components/
        │   ├── InputForm.tsx               # 1~2번: 카테고리(필수), 벤치마킹 크리에이터(선택), 내 주제(선택) 입력
        │   ├── VideoRecommendList.tsx      # 3~4번: 추천 영상 카드 목록(추천 이유 포함) 및 1개 선택 UI
        │   ├── AnalysisProgress.tsx        # 5~7번: SSE 이벤트 기반 실시간 단계별 진행률 표시
        │   ├── AnalysisSummaryCard.tsx     # 5번: 초반 훅·구간별 분석 요약 및 추출 키프레임 미리보기
        │   ├── ScriptResultPanel.tsx       # 6번: 벤치마킹 대본(타임코드/대사/촬영가이드) 뷰어 및 복사
        │   └── RiskReportPanel.tsx         # 7번: 위험도 점수, 위험 장면 스냅샷(/media/...), 예상 악플, 수정 대안
        ├── lib/
        │   └── api.ts                      # POST /api/recommend 및 POST /api/analyze(SSE 스트림) 호출 유틸
        └── types/
            └── api.ts                      # backend/schemas/*.py와 1:1 대응하는 TypeScript 타입 정의
```

---

## 3. 구현 제약 조건 (필수 준수 사항)

1. **실행 기준 경로 및 경로 고정**
   - 모든 백엔드 임포트는 `onconc/` 루트 기준 `backend.*`로 통일합니다.
   - `backend/services/storage.py`의 `MEDIA_ROOT`는 `Path(__file__).resolve().parents[1] / "media"`로 고정해 실행 위치(`cwd`)와 무관하게 `backend/media/`를 참조하도록 구현합니다.

2. **임시 미디어 파일 즉시 삭제 및 정적 웹 서빙**
   - `yt-dlp`로 다운로드한 `.mp4` 및 `.mp3` 임시 파일은 키프레임 추출·STT 완료 직후 `finally` 블록에서 즉시 삭제합니다.
   - 추출된 키프레임 `.jpg`만 `backend/media/{video_id}/frames/`에 유지하고, FastAPI `StaticFiles`로 `/media` 경로에 마운트해 프론트엔드에서 바로 렌더링할 수 있게 합니다.
   - 동일 `video_id`에 대해 `transcript.json` / `keyframes.json` 캐시가 존재하면 다운로드를 건너뛰고 재사용합니다.

3. **토큰 절감형 툴콜링(Pass-by-Reference) 아키텍처 유지**
   - `media_tools.py`의 툴들은 이미지 바이너리나 Base64 문자열을 반환하지 않고, `image_url`과 타임스탬프 인덱스 등 경량 JSON만 반환합니다.
   - 멀티모달(VLM) 호출은 `vision_tools.py`의 `analyze_visual_segments_tool` 내부에서만 수행하며, `detail="low"`, **영상당 최대 2회 호출**, **1회 호출당 최대 10장 이내**로 제한합니다.
   - 툴 내부 에러는 예외를 그대로 던져 그래프를 중단시키지 않고 `{"ok": False, "error": "...", "hint": "..."}` 형태로 반환합니다.

4. **서버 호환 의존성 및 비동기 블로킹 방어**
   - 리눅스 컨테이너 배포를 고려해 `opencv-python` 대신 `opencv-python-headless`를 사용합니다.
   - `Dockerfile`에 `ffmpeg` 시스템 패키지를 포함합니다.
   - `yt-dlp`, `PySceneDetect`, `OpenCV` 같은 동기 블로킹 함수는 LangGraph 비동기 노드에서 반드시 `asyncio.to_thread()`로 감싸 FastAPI 이벤트 루프 블로킹을 방지합니다.
   - `POST /api/analyze`는 `StreamingResponse(media_type="text/event-stream")` SSE 방식으로 구현하고 `asyncio.Semaphore`로 동시 분석 수를 제한합니다.

5. **우선 구현 범위 및 통합 전략**
   - **우선 완성 대상:** 5번(`agents/analysis`, `services/media_pipeline`, `services/stt_service`, `services/vlm_service`, `services/storage`, `tools/media_tools`, `tools/vision_tools`, `schemas/analysis`)과 7번(`agents/risk`, `schemas/risk`)을 우선 완성합니다.
   - **초기 목업 연결:** 팀원이 담당하는 1~3번(`trend`)과 6번(`script`)은 합류 전까지 공통 `schemas/` 규격을 따르는 Mock 노드로 먼저 연결해 웹 E2E 흐름을 즉시 테스트할 수 있게 구성합니다.