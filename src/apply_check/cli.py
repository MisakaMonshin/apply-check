"""CLI entrypoint for apply-check: validate, evaluate, funnel, build, all."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .evaluator import evaluate_all
from .funnel_sql import build_funnel_report
from .prototype_html import render_html, write_site
from .schema import load_bundle, validate_bundle


def _frozen_holdout_ok(holdout: dict[str, Any]) -> bool:
    ro = holdout["rule_only"]
    lo = holdout["llm_only"]
    lpr = holdout["llm_plus_rule"]

    ro_ok = (ro["gate_passed"] is False) and (ro["metrics"]["missed_hard_req_count"] > 0)
    lo_fe = lo["metrics"]["false_exclusion_rate"]["rate"]
    lo_qg = lo["metrics"]["quote_grounding_rate"]["rate"]
    lo_qa = lo["metrics"]["quota_accuracy_rate"]["rate"]
    lo_ok = (
        (lo["gate_passed"] is False)
        and (lo_fe is not None and lo_fe > 0)
        and (lo_qg is not None and lo_qg < 1.0)
        and (lo_qa is not None and lo_qa < 1.0)
    )
    lpr_ok = lpr["gate_passed"] is True
    return ro_ok and lo_ok and lpr_ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="apply-check")
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("--data-dir", default="data")

    p_eval = sub.add_parser("evaluate")
    p_eval.add_argument("--data-dir", default="data")
    p_eval.add_argument("--split", choices=["dev", "holdout", "all"], default="all")
    p_eval.add_argument(
        "--policy",
        choices=["rule_only", "llm_only", "llm_plus_rule", "all"],
        default="all",
    )

    p_fun = sub.add_parser("funnel")
    p_fun.add_argument("--data-dir", default="data")

    p_bld = sub.add_parser("build")
    p_bld.add_argument("--data-dir", default="data")
    p_bld.add_argument("--out", default="site/index.html")

    p_all = sub.add_parser("all")
    p_all.add_argument("--data-dir", default="data")
    p_all.add_argument("--out", default="site/index.html")

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2

    try:
        bundle = load_bundle(args.data_dir)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    validation = validate_bundle(bundle)
    if args.command == "validate":
        print(json.dumps(validation, ensure_ascii=False, indent=2))
        return 0 if validation["valid"] else 1

    if not validation["valid"]:
        print(json.dumps(validation, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1

    if args.command == "evaluate":
        eval_results = evaluate_all(bundle)
        filtered = {
            split: {
                pid: data
                for pid, data in policies.items()
                if args.policy == "all" or pid == args.policy
            }
            for split, policies in eval_results.items()
            if args.split == "all" or split == args.split
        }
        print(json.dumps(filtered, ensure_ascii=False, indent=2))
        if args.policy == "llm_plus_rule":
            target_split = args.split if args.split != "all" else "holdout"
            return 0 if eval_results[target_split]["llm_plus_rule"]["gate_passed"] else 1
        if args.policy in ("rule_only", "llm_only"):
            target_split = args.split if args.split != "all" else "holdout"
            return 0 if eval_results[target_split][args.policy]["gate_passed"] else 1
        return 0 if _frozen_holdout_ok(eval_results["holdout"]) else 1

    if args.command == "funnel":
        report = build_funnel_report(bundle["funnel_events"])
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "build":
        eval_results = evaluate_all(bundle)
        funnel_report = build_funnel_report(bundle["funnel_events"])
        html_text = render_html(bundle, eval_results, funnel_report)
        meta = write_site(html_text, args.out)
        print(json.dumps(meta, ensure_ascii=False, indent=2))
        return 0

    if args.command == "all":
        eval_results = evaluate_all(bundle)
        holdout_ok = _frozen_holdout_ok(eval_results["holdout"])
        funnel_report = build_funnel_report(bundle["funnel_events"])
        html_text = render_html(bundle, eval_results, funnel_report)
        meta = write_site(html_text, args.out)
        out = {
            "validate": validation,
            "holdout_expectation_ok": holdout_ok,
            "funnel_overall": funnel_report["overall"],
            "build": meta,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if holdout_ok else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
