"""Three-way offline evaluation engine for apply-check."""

from __future__ import annotations

import statistics
from typing import Any

from .rules import calculate_slots, evaluate_job, validate_quote

POLICY_IDS = ("rule_only", "llm_only", "llm_plus_rule")


def _make_rate(num: int, den: int) -> dict[str, Any]:
    return {"num": num, "den": den, "rate": None if den == 0 else num / den}


def evaluate_policy(
    jds: dict[str, Any],
    candidates: dict[str, Any],
    prediction: dict[str, Any],
    split: str,
) -> dict[str, Any]:
    """Evaluate a single policy snapshot against gold requirements on dev or holdout."""
    if split not in ("dev", "holdout"):
        raise ValueError(f"Invalid split value: {split}")

    jd_map = {jd["jd_id"]: jd for jd in jds["evaluation"] if jd["split"] == split}
    cand_map = {c["candidate_id"]: c for c in candidates["candidates"]}

    selected = [
        (item["jd_id"], item["candidate_id"], item)
        for item in prediction["items"]
        if item["jd_id"] in jd_map and item["candidate_id"] in cand_map
    ]
    selected.sort(key=lambda x: (x[0], x[1]))
    sample_count = len(selected)

    fe_num = fe_den = 0
    missed_hard_req_count = 0
    nv_num = 0
    qg_num = qg_den = 0
    qa_num = 0
    review_seconds_list: list[int] = []
    failures: list[dict[str, str]] = []

    for jd_id, cand_id, pred_item in selected:
        jd = jd_map[jd_id]
        cand = cand_map[cand_id]

        gold_eval = evaluate_job(jd, cand, jd["gold_requirements"])
        pred_eval = evaluate_job(jd, cand, pred_item["extracted_requirements"])
        gold_slots = calculate_slots(jd["batch_rule"], cand["applications"], jd["job_kind"])
        pred_slots = pred_item["predicted_remaining_slots"]

        if gold_eval["company_eligibility"] in ("eligible", "pending_info"):
            fe_den += 1
            if pred_eval["company_eligibility"] == "ineligible":
                fe_num += 1
                failures.append({
                    "jd_id": jd_id,
                    "candidate_id": cand_id,
                    "metric": "false_exclusion_rate",
                    "reason": (
                        f"gold={gold_eval['company_eligibility']} "
                        f"but predicted=ineligible"
                    ),
                })

        for g in jd["gold_requirements"]:
            if g["req_type"] != "hard_requirement":
                continue
            valid_hit = any(
                p.get("fact_key") == g["fact_key"]
                and p.get("req_type") == "hard_requirement"
                and p.get("expected_value") == g["expected_value"]
                and validate_quote(jd["raw_text"], p)["valid"]
                for p in pred_item["extracted_requirements"]
            )
            if not valid_hit:
                missed_hard_req_count += 1
                failures.append({
                    "jd_id": jd_id,
                    "candidate_id": cand_id,
                    "metric": "missed_hard_req_count",
                    "reason": f"hard requirement {g['fact_key']} missing, misclassified, or ungrounded",
                })

        if pred_eval["company_eligibility"] == "needs_verification":
            nv_num += 1

        for p in pred_item["extracted_requirements"]:
            qg_den += 1
            vq = validate_quote(jd["raw_text"], p)
            if vq["valid"]:
                qg_num += 1
            else:
                failures.append({
                    "jd_id": jd_id,
                    "candidate_id": cand_id,
                    "metric": "quote_grounding_rate",
                    "reason": f"{p.get('fact_key', 'unknown')}: {vq['reason']}",
                })

        if (
            pred_slots["min_remaining"] == gold_slots["min_remaining"]
            and pred_slots["max_remaining"] == gold_slots["max_remaining"]
        ):
            qa_num += 1
        else:
            failures.append({
                "jd_id": jd_id,
                "candidate_id": cand_id,
                "metric": "quota_accuracy_rate",
                "reason": (
                    f"predicted=[{pred_slots['min_remaining']},{pred_slots['max_remaining']}], "
                    f"gold=[{gold_slots['min_remaining']},{gold_slots['max_remaining']}]"
                ),
            })

        review_seconds_list.append(pred_item["review_seconds_proxy"])

    metrics = {
        "false_exclusion_rate": _make_rate(fe_num, fe_den),
        "missed_hard_req_count": missed_hard_req_count,
        "needs_verification_rate": _make_rate(nv_num, sample_count),
        "quote_grounding_rate": _make_rate(qg_num, qg_den),
        "quota_accuracy_rate": _make_rate(qa_num, sample_count),
        "median_review_seconds_proxy": (
            float(statistics.median(review_seconds_list)) if sample_count > 0 else None
        ),
    }

    gate_passed = False
    if sample_count > 0:
        all_rates_defined = all(
            metrics[k]["rate"] is not None
            for k in (
                "false_exclusion_rate",
                "needs_verification_rate",
                "quote_grounding_rate",
                "quota_accuracy_rate",
            )
        )
        gate_passed = (
            all_rates_defined
            and metrics["false_exclusion_rate"]["rate"] == 0
            and missed_hard_req_count == 0
            and metrics["needs_verification_rate"]["rate"] <= 0.25
            and metrics["quote_grounding_rate"]["rate"] == 1.0
            and metrics["quota_accuracy_rate"]["rate"] == 1.0
        )

    return {
        "policy_id": prediction["policy_id"],
        "split": split,
        "sample_count": sample_count,
        "metrics": metrics,
        "gate_passed": gate_passed,
        "failures": failures,
    }


def evaluate_all(bundle: dict[str, Any]) -> dict[str, Any]:
    """Evaluate all three policies across dev and holdout splits."""
    jds = bundle["jds"]
    candidates = bundle["candidates"]
    predictions = bundle["predictions"]
    return {
        "dev": {
            pid: evaluate_policy(jds, candidates, predictions[pid], "dev")
            for pid in POLICY_IDS
        },
        "holdout": {
            pid: evaluate_policy(jds, candidates, predictions[pid], "holdout")
            for pid in POLICY_IDS
        },
    }
