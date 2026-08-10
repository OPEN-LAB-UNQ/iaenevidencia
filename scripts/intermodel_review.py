from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from verificador.config import load_settings
from verificador.intermodel_review import (
    DEFAULT_REVIEW_PAIRS,
    build_review_prompt,
    evidence_for_model,
    normalize_pair,
    parse_review_json,
    score_review_against_evidence,
)
from verificador.llm.registry import build_llm_provider


def latest_report_id(reports_dir: Path) -> str:
    reports = sorted(reports_dir.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    if not reports:
        raise SystemExit("No reports found")
    return reports[0].stem


async def run_pair(report: dict, pair, settings) -> dict:
    prompt = build_review_prompt(report, pair.reviewer, pair.reviewed)
    provider = build_llm_provider(pair.reviewer, settings)
    result = await provider.query(prompt)
    review = parse_review_json(result.text)
    evidence = evidence_for_model(report, pair.reviewed)
    score = score_review_against_evidence(review, evidence)
    return {
        "reviewer": pair.reviewer,
        "reviewed": pair.reviewed,
        "provider": result.provider,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "error": result.error,
        "review": review,
        "score": score,
    }


async def main_async(args) -> int:
    root = Path(args.root)
    reports_dir = root / "data" / "reports"
    report_id = args.report_id or latest_report_id(reports_dir)
    report_path = reports_dir / f"{report_id}.json"
    if not report_path.exists():
        raise SystemExit(f"Report not found: {report_id}")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    pairs = [normalize_pair(value) for value in args.pair] if args.pair else [normalize_pair(f"{a}->{b}") for a, b in DEFAULT_REVIEW_PAIRS]
    if args.dry_run:
        for pair in pairs:
            prompt = build_review_prompt(report, pair.reviewer, pair.reviewed)
            print(f"{pair.reviewer}->{pair.reviewed}: prompt_chars={len(prompt)}")
        return 0

    settings = load_settings(validate=True)
    results = []
    for pair in pairs:
        results.append(await run_pair(report, pair, settings))
    payload = {
        "id": f"{report_id}_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
        "created_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "report_id": report_id,
        "topic": report.get("topic"),
        "method": "intermodel_cross_review_v1",
        "notation": "reviewer->reviewed",
        "pairs": results,
    }
    out_dir = root / "data" / "intermodel_reviews"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{payload['id']}.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(out_path)
    for item in results:
        summary = item["score"]["summary"]
        print(f"{item['reviewer']}->{item['reviewed']}: items={summary['items']} matched={summary['matched']} prudencia={summary['prudencia']} falsas_confirmaciones={summary['falsa_confirmacion']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run intermodel cross-review over a saved report.")
    parser.add_argument("--root", default="/home/verificador")
    parser.add_argument("--report-id", default="")
    parser.add_argument("--pair", action="append", default=[], help="Pair in reviewer->reviewed notation. Can be repeated.")
    parser.add_argument("--dry-run", action="store_true", help="Build prompts and validate pairs without calling model APIs.")
    args = parser.parse_args()
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
