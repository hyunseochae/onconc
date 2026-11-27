"""4개 비교군 대본 생성 → 규칙 지표 + LLM 평가 → 요약 통계.

실행:
    python -m backend.eval.run_eval                         # pilot.jsonl, 3회 반복
    python -m backend.eval.run_eval --reps 1 --limit 2      # 빠른 점검
    python -m backend.eval.run_eval --run-id pilot01        # 같은 run-id면 이어서 실행(완료된 것은 건너뜀)

결과: backend/eval/results/<run_id>/ (raw/*.json, rows.csv, summary.json, summary.md)
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Optional

import numpy as np

from backend.agents.rag_script.agent import run_rag_script_agent
from backend.eval import judges
from backend.eval.build_dataset import DEFAULT_OUT
from backend.eval.metrics import rule_metrics
from backend.eval.stats import bootstrap_ci, min_achievable_p, paired_permutation_p
from backend.schemas.rag_script import VARIANTS, RagScriptResult
from backend.schemas.shooting_script import ShootingScriptRequest

logger = logging.getLogger(__name__)
RESULTS_DIR = Path(__file__).resolve().parent / "results"

# (지표, 높을수록 좋은가, 그룹)
SUMMARY_METRICS: list[tuple[str, bool, str]] = [
    ("quality_avg", True, "대본 품질"),
    ("usefulness", True, "대본 품질"),
    ("specificity", True, "대본 품질"),
    ("naturalness", True, "대본 품질"),
    ("hook_strength", True, "대본 품질"),
    ("win_rate_vs_baseline", True, "대본 품질"),
    ("risk_safety", True, "리스크 회피"),
    ("risk_coverage", True, "리스크 회피"),
    ("forbidden_hits", False, "리스크 회피"),
    ("overclaim_count", False, "리스크 회피"),
    ("faithfulness", True, "근거 충실도"),
    ("misapplied_rate", False, "근거 충실도"),
    ("invalid_citations", False, "근거 충실도"),
    ("context_precision", True, "검색 품질"),
    ("evidence_utilization", True, "검색 품질"),
    ("scenes_with_citation", True, "검색 품질"),
    ("caption_len_ok", True, "형식"),
    ("action_format_ok", True, "형식"),
    ("total_tokens", False, "비용"),
    ("latency_sec", False, "비용"),
]


def load_dataset(path: Path, limit: Optional[int]) -> list[dict[str, Any]]:
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return rows[:limit] if limit else rows


def _raw_path(run_dir: Path, sample_id: str, variant: str, rep: int) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in sample_id)
    return run_dir / "raw" / f"{safe}__{variant}__r{rep}.json"


def generate(run_dir: Path, sample: dict, variant: str, rep: int) -> RagScriptResult:
    path = _raw_path(run_dir, sample["sample_id"], variant, rep)
    if path.is_file():
        return RagScriptResult.model_validate_json(path.read_text(encoding="utf-8"))
    result = run_rag_script_agent(ShootingScriptRequest(**sample["request"]), variant)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.model_dump_json(indent=1), encoding="utf-8")
    return result


def evaluate_one(run_dir: Path, sample: dict, variant: str, rep: int, result: RagScriptResult, baseline: Optional[RagScriptResult]) -> dict:
    cache = _raw_path(run_dir, sample["sample_id"], variant, rep).with_suffix(".eval.json")
    if cache.is_file():
        return json.loads(cache.read_text(encoding="utf-8"))
    request = ShootingScriptRequest(**sample["request"])
    row: dict[str, Any] = {"sample_id": sample["sample_id"], "category": sample["category"], "variant": variant, "rep": rep}
    row.update(rule_metrics(request, result))

    rub = judges.rubric_judge(request, result.script)
    row.update(usefulness=rub.usefulness, specificity=rub.specificity, naturalness=rub.naturalness, hook_strength=rub.hook_strength, risk_safety=rub.risk_safety)
    row["quality_avg"] = round(np.mean([rub.usefulness, rub.specificity, rub.naturalness, rub.hook_strength]), 3)
    n_risk = len(request.risk_report.risk_items) if request.risk_report else 0
    row["risk_coverage"] = round(sum(c.addressed for c in rub.risk_coverage) / n_risk, 3) if n_risk else None
    row["judge_rationale"] = rub.rationale

    faith = judges.faithfulness_judge(result)
    if faith and faith.checks:
        n = len(faith.checks)
        sup = sum(c.verdict == "supported" for c in faith.checks) + 0.5 * sum(c.verdict == "partial" for c in faith.checks)
        row["faithfulness"] = round(sup / n, 3)
        row["misapplied_rate"] = round(sum(c.verdict == "misapplied" for c in faith.checks) / n, 3)
    else:
        row["faithfulness"] = row["misapplied_rate"] = None

    ctx = judges.context_judge(request, result)
    row["context_precision"] = round(np.mean([g.relevance / 2 for g in ctx.grades]), 3) if ctx and ctx.grades else None

    row["win_rate_vs_baseline"] = (
        judges.pairwise_judge(request, result.script, baseline.script) if baseline is not None and variant != "baseline" else None
    )
    cache.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    return row


def summarize(rows: list[dict], variants: list[str]) -> dict[str, Any]:
    """반복(rep)을 영상별로 먼저 평균 → 영상 단위로 CI·baseline 대비 짝 검정."""
    samples = sorted({r["sample_id"] for r in rows})
    per_sample: dict[str, dict[str, dict[str, float]]] = {v: {} for v in variants}
    for v in variants:
        for s in samples:
            rs = [r for r in rows if r["variant"] == v and r["sample_id"] == s]
            per_sample[v][s] = {
                m: float(np.mean(vals)) if (vals := [r[m] for r in rs if r.get(m) is not None]) else None
                for m, _, _ in SUMMARY_METRICS
            }
    summary: dict[str, Any] = {"n_samples": len(samples), "min_p": min_achievable_p(len(samples)), "metrics": {}}
    for metric, higher, group in SUMMARY_METRICS:
        entry: dict[str, Any] = {"group": group, "higher_is_better": higher, "variants": {}}
        for v in variants:
            vals = [per_sample[v][s][metric] for s in samples if per_sample[v][s][metric] is not None]
            mean, lo, hi = bootstrap_ci(vals)
            stat: dict[str, Any] = {"mean": mean, "ci_low": lo, "ci_high": hi, "n": len(vals)}
            if v != "baseline" and metric != "win_rate_vs_baseline":
                diffs = [
                    per_sample[v][s][metric] - per_sample["baseline"][s][metric]
                    for s in samples
                    if per_sample[v][s][metric] is not None and per_sample.get("baseline", {}).get(s, {}).get(metric) is not None
                ]
                stat["diff_vs_baseline"] = float(np.mean(diffs)) if diffs else None
                stat["p_vs_baseline"] = paired_permutation_p(diffs)
            entry["variants"][v] = stat
        summary["metrics"][metric] = entry
    return summary


def write_markdown(summary: dict, variants: list[str], path: Path, meta: dict) -> None:
    def fmt(x: Optional[float], digits: int = 2) -> str:
        return "–" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.{digits}f}"

    lines = [
        f"# 대본 에이전트 비교 평가 — {meta['run_id']}",
        "",
        f"- 생성 모델: {meta['generator']} · 평가 모델: {meta['judge']} · 영상 {summary['n_samples']}개 × 반복 {meta['reps']}회",
        f"- 값: 영상별 평균의 평균 [95% 부트스트랩 CI]. Δ = baseline 대비 차이, p = 짝지은 부호 뒤집기 검정(양측).",
        f"- ⚠ 영상 {summary['n_samples']}개로 가능한 최소 p = {summary['min_p']:.4f} → 파일럿은 효과의 방향·크기만 해석하세요.",
        "",
    ]
    group = None
    for metric, entry in summary["metrics"].items():
        if entry["group"] != group:
            group = entry["group"]
            lines += ["", f"## {group}", "", "| 지표 | " + " | ".join(variants) + " |", "|---|" + "---|" * len(variants)]
        arrow = "↑" if entry["higher_is_better"] else "↓"
        cells = []
        for v in variants:
            st = entry["variants"][v]
            cell = f"{fmt(st['mean'])} [{fmt(st['ci_low'])}, {fmt(st['ci_high'])}]" if st["n"] else "–"
            if st.get("diff_vs_baseline") is not None:
                cell += f"<br>Δ {st['diff_vs_baseline']:+.2f}, p={fmt(st.get('p_vs_baseline'), 3)}"
            cells.append(cell)
        lines.append(f"| {metric} {arrow} | " + " | ".join(cells) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--variants", nargs="*", default=list(VARIANTS))
    parser.add_argument("--reps", type=int, default=3)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--run-id", default=time.strftime("run_%Y%m%d_%H%M"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)

    if "baseline" not in args.variants:
        args.variants = ["baseline"] + args.variants
    samples = load_dataset(args.dataset, args.limit)
    run_dir = RESULTS_DIR / args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / ".gitignore").write_text("*\n", encoding="utf-8")  # 결과에는 논문 원문 근거가 포함됨
    print(f"run={args.run_id} samples={len(samples)} variants={args.variants} reps={args.reps}")

    jobs = [(s, v, r) for s in samples for r in range(args.reps) for v in args.variants]
    results: dict[tuple[str, str, int], RagScriptResult] = {}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(generate, run_dir, s, v, r): (s["sample_id"], v, r) for s, v, r in jobs}
        for i, fut in enumerate(as_completed(futures), 1):
            key = futures[fut]
            try:
                results[key] = fut.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[gen fail] {key}: {exc}")
            print(f"  생성 {i}/{len(jobs)} {key[1]} ({time.time() - t0:.0f}s)", flush=True)

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {}
        for (sid, v, r), res in results.items():
            sample = next(s for s in samples if s["sample_id"] == sid)
            futures[pool.submit(evaluate_one, run_dir, sample, v, r, res, results.get((sid, "baseline", r)))] = (sid, v, r)
        for i, fut in enumerate(as_completed(futures), 1):
            try:
                rows.append(fut.result())
            except Exception as exc:  # noqa: BLE001
                print(f"[eval fail] {futures[fut]}: {exc}")
            print(f"  평가 {i}/{len(futures)} ({time.time() - t0:.0f}s)", flush=True)

    rows.sort(key=lambda r: (r["sample_id"], r["variant"], r["rep"]))
    with (run_dir / "rows.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=sorted({k for r in rows for k in r}))
        writer.writeheader()
        writer.writerows(rows)

    from backend.agents.shooting_script.agent import get_shooting_script_model

    meta = {"run_id": args.run_id, "generator": get_shooting_script_model(), "judge": judges.judge_model(), "reps": args.reps}
    summary = summarize(rows, args.variants)
    summary["meta"] = meta
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    write_markdown(summary, args.variants, run_dir / "summary.md", meta)
    print(f"완료 ({time.time() - t0:.0f}s): {run_dir / 'summary.md'}")


if __name__ == "__main__":
    main()
