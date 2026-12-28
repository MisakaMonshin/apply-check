"""Deterministic rule evaluation, quote validation, preference isolation, and slot calculation."""

from __future__ import annotations

UNKNOWN_WITHDRAW_WARNING = "撤回能否恢复名额原文未写清，请核实该批次规则"


def validate_quote(raw_text: str, requirement: dict) -> dict:
    """Validate that a requirement's quote span strictly matches raw_text."""
    quote_text = requirement.get("quote_text")
    quote_start = requirement.get("quote_start")
    quote_end = requirement.get("quote_end")
    if quote_text is None or quote_text == "" or quote_start is None or quote_end is None:
        return {"valid": False, "reason": "missing_quote"}
    if (
        isinstance(quote_start, bool)
        or isinstance(quote_end, bool)
        or not isinstance(quote_start, int)
        or not isinstance(quote_end, int)
    ):
        return {"valid": False, "reason": "invalid_span"}
    if not (0 <= quote_start < quote_end <= len(raw_text)):
        return {"valid": False, "reason": "invalid_span"}
    if raw_text[quote_start:quote_end] != quote_text:
        return {"valid": False, "reason": "text_mismatch"}
    return {"valid": True, "reason": "valid"}


def evaluate_requirement(raw_text: str, requirement: dict, facts: dict) -> dict:
    """Evaluate a single requirement against candidate facts with quote-first gating."""
    q = validate_quote(raw_text, requirement)
    req_id = requirement["req_id"]
    req_type = requirement["req_type"]
    if not q["valid"]:
        return {
            "req_id": req_id,
            "requirement_type": req_type,
            "verdict": "needs_verification",
            "quote_valid": False,
            "reason": q["reason"],
        }
    if req_type == "batch_quota_rule":
        verdict = "quota_recorded"
    elif req_type == "preference_bonus":
        val = facts.get(requirement["fact_key"], "unknown")
        if val == "true":
            verdict = "bonus_met"
        elif val == "false":
            verdict = "bonus_unfilled"
        else:
            verdict = "bonus_missing"
    elif req_type == "hard_requirement":
        val = facts.get(requirement["fact_key"], "unknown")
        if val == "true":
            verdict = "met"
        elif val == "false":
            verdict = "failed_hard"
        else:
            verdict = "needs_info"
    else:
        return {
            "req_id": req_id,
            "requirement_type": req_type,
            "verdict": "needs_verification",
            "quote_valid": True,
            "reason": "unknown_req_type",
        }
    return {
        "req_id": req_id,
        "requirement_type": req_type,
        "verdict": verdict,
        "quote_valid": True,
        "reason": "valid",
    }


def evaluate_job(jd: dict, candidate: dict, requirements: list[dict]) -> dict:
    """Aggregate requirement verdicts into company eligibility while isolating personal preferences."""
    req_verdicts = [
        evaluate_requirement(jd["raw_text"], req, candidate["facts"])
        for req in requirements
    ]
    company_eligibility = "eligible"
    if any(not v["quote_valid"] or v["verdict"] == "needs_verification" for v in req_verdicts):
        company_eligibility = "needs_verification"
    elif any(v["verdict"] == "failed_hard" for v in req_verdicts):
        company_eligibility = "ineligible"
    elif any(v["verdict"] == "needs_info" for v in req_verdicts):
        company_eligibility = "pending_info"

    hit_tags = sorted(set(jd["tags"]) & set(candidate["deprioritize_tags"]))
    display_rank_score = max(0, 100 - 10 * len(hit_tags))
    personal_preference_note = (
        f"已按个人偏好降权：{', '.join(hit_tags)}" if hit_tags else ""
    )
    return {
        "jd_id": jd["jd_id"],
        "company_eligibility": company_eligibility,
        "req_verdicts": req_verdicts,
        "display_rank_score": display_rank_score,
        "personal_preference_note": personal_preference_note,
    }


def calculate_slots(batch_rule: dict, applications: list[dict], target_kind: str) -> dict:
    """Compute conservative remaining slot bounds for a batch and target job kind."""
    batch_id = batch_rule["batch_id"]
    intern_separate = batch_rule["intern_separate"]
    filtered = [
        app
        for app in applications
        if app["batch_id"] == batch_id
        and (not intern_separate or app["job_kind"] == target_kind)
    ]
    max_slots = batch_rule["max_slots"]
    submitted = sum(1 for app in filtered if app["status"] == "submitted")
    withdrawn = sum(1 for app in filtered if app["status"] == "withdrawn")
    withdraw_rule = batch_rule["withdraw_restores_slot"]
    if withdraw_rule == "yes":
        rem = max(0, max_slots - submitted)
        return {"min_remaining": rem, "max_remaining": rem, "warning": ""}
    if withdraw_rule == "no":
        rem = max(0, max_slots - submitted - withdrawn)
        return {"min_remaining": rem, "max_remaining": rem, "warning": ""}
    if withdraw_rule == "unknown":
        return {
            "min_remaining": max(0, max_slots - submitted - withdrawn),
            "max_remaining": max(0, max_slots - submitted),
            "warning": UNKNOWN_WITHDRAW_WARNING,
        }
    raise ValueError(f"invalid withdraw_restores_slot value: {withdraw_rule}")
