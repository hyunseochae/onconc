# 논문 근거 RAG 대본 에이전트

최종 리포트 스토리보드 + 나락감지 결과로 촬영 대본을 만들 때, `rag_pipeline` 폴더의 논문(성공 전략 4편, 리스크 3편)을 근거로 쓰는 에이전트와 비교 평가 도구입니다.

## 1. 인덱스 준비 (최초 1회, 논문이 바뀌면 다시)

```bash
python -m backend.rag.ingest     # PDF → 청크(약 450토큰) → 임베딩 → backend/rag/index/
python -m backend.rag.digest     # B 비교군용 논문 요약본(발견 84개) → backend/rag/index/digest.json
```

- 논문 폴더: 기본값은 `~/Desktop/rag_pipeline`. 바꾸려면 `ONCONC_RAG_SOURCE_DIR`를 설정합니다.
- 새 논문을 추가할 때는 `papers.json`에 `type`(strategy/risk), 인용 표기 등 메타데이터도 함께 추가합니다.
- `index/`에는 논문 본문이 들어 있어서 git에서 제외됩니다(`index/.gitignore`).

## 2. 비교군 (같은 생성 모델·같은 프롬프트, 근거만 다름)

| variant | 방식 |
|---|---|
| `baseline` | 기존 shooting_script 에이전트 (논문 없음) |
| `longctx` | 논문 요약본 전체를 프롬프트에 넣음 ("논문을 읽힌 LLM") |
| `rag` | 한국어 요청 그대로 임베딩 검색, 상위 8개 청크 (Naive RAG) |
| `hybrid` | 영어 검색어 변환 → 전략/리스크 논문 라우팅 → BM25+임베딩 RRF → LLM 재정렬, 전략 4개 + 리스크 4개 (Hyper RAG) |

API: `POST /api/rag-script/pdf?variant=hybrid` (요청 본문은 `/api/shooting-script/pdf`와 동일). PDF 장면 카드에 "근거: 저자(연도), p.X"가 표시됩니다.

## 3. 평가

```bash
python -m backend.eval.build_dataset                         # 카테고리별 추천 영상 → 분석 → 리스크 → 요청 JSON
python -m backend.eval.build_dataset --video "요리=VIDEO_ID"  # 검색 한도(429)일 때 영상 직접 지정
python -m backend.eval.run_eval --run-id pilot01 --reps 3    # 결과: backend/eval/results/pilot01/summary.md
```

| 그룹 | 지표 | 방법 |
|---|---|---|
| 대본 품질 | usefulness / specificity / naturalness / hook (1~5), baseline 대비 승률 | 평가 LLM (블라인드, 인용 표시 제거, 순서 바꿔 2회) |
| 리스크 회피 | risk_safety, risk_coverage, 금지 표현 등장, 과장 표현 수 | 평가 LLM + 규칙 |
| 근거 충실도 | faithfulness, misapplied_rate(과잉일반화·오용), 지어낸 인용 수 | 평가 LLM이 근거 원문과 대조 |
| 검색 품질 | context_precision, 근거 활용률 | 평가 LLM |
| 비용 | 토큰, 지연 시간 | 실행 로그 |

- 생성 모델: `ONCONC_SHOOTING_SCRIPT_MODEL` (기본 gpt-6-luna) / 평가 모델: `ONCONC_EVAL_JUDGE_MODEL` (기본 gpt-5.4-mini, 생성 모델과 달라야 함)
- 통계: 반복 결과를 영상별로 평균한 뒤, 부트스트랩 95% CI와 짝지은 부호 뒤집기 검정으로 baseline과 비교합니다.
- **한계:** 영상 5개로 낼 수 있는 최소 p값은 0.0625라서, 파일럿 결과는 효과의 방향과 크기만 해석합니다. 유의성 판단에는 영상 6개 이상(권장 15개 이상)이 필요합니다. 평가 LLM 점수는 사람 채점 10개로 일치도를 검증하기 전까지는 참고용입니다.
