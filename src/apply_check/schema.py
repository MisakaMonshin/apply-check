"""Strict schema loader and cross-file contract validator for apply-check."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROLE_TRACKS = {"ai_pm", "test_dev", "data_analysis"}
JOB_KINDS = {"campus", "intern"}
FACT_STATES = {"true", "false", "unknown"}
REQ_TYPES = {"hard_requirement", "preference_bonus", "batch_quota_rule"}
WITHDRAW_RESTORES_SLOT = {"yes", "no", "unknown"}
STATUSES = {"saved", "submitted", "withdrawn"}
POLICY_IDS = ("rule_only", "llm_only", "llm_plus_rule")
SOURCE_CHANNELS = {"search", "referral", "campus_portal"}
EVENT_TYPES = {"view", "check", "save", "submit", "advance"}

_UTC_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

_JD_KEYS = {
    "jd_id", "split", "company_group", "template_family", "title",
    "role_track", "job_kind", "tags", "raw_text", "batch_rule", "gold_requirements",
}
_BATCH_RULE_KEYS = {"batch_id", "max_slots", "intern_separate", "withdraw_restores_slot", "rule_quote"}
_REQ_KEYS = {"req_id", "req_type", "fact_key", "expected_value", "quote_text", "quote_start", "quote_end"}
_CAND_KEYS = {"candidate_id", "facts", "deprioritize_tags", "applications"}
_APP_KEYS = {"jd_id", "batch_id", "job_kind", "status"}
_PRED_ROOT_KEYS = {"policy_id", "data_origin", "items"}
_PRED_ITEM_KEYS = {"jd_id", "candidate_id", "extracted_requirements", "predicted_remaining_slots", "review_seconds_proxy"}
_SLOT_KEYS = {"min_remaining", "max_remaining"}
_FUNNEL_ROOT_KEYS = {"as_of_ts", "events"}
_EVENT_KEYS = {"event_id", "user_id", "job_id", "batch_id", "source_channel", "role_track", "event_type", "event_ts"}


def _no_dup_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key: {k!r}")
        out[k] = v
    return out


def _is_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and len(val) > 0


def _parse_utc_ts(val: Any) -> datetime | None:
    if not isinstance(val, str) or not _UTC_TS_RE.match(val):
        return None
    try:
        return datetime.strptime(val, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _err(errors: list[dict[str, str]], path: str, message: str) -> None:
    errors.append({"path": path, "message": message})


def load_bundle(data_dir: str | Path) -> dict[str, Any]:
    """Load all 6 JSON files from data_dir with duplicate-key protection."""
    base = Path(data_dir)
    file_map = {
        "jds": base / "jds.json",
        "candidates": base / "candidates.json",
        "rule_only": base / "predictions_rule_only.json",
        "llm_only": base / "predictions_llm_only.json",
        "llm_plus_rule": base / "predictions_llm_plus_rule.json",
        "funnel_events": base / "funnel_events.json",
    }
    loaded: dict[str, Any] = {}
    for key, path in file_map.items():
        text = path.read_text(encoding="utf-8")
        try:
            loaded[key] = json.loads(text, object_pairs_hook=_no_dup_pairs)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path.name}: {exc}") from exc
    return {
        "jds": loaded["jds"],
        "candidates": loaded["candidates"],
        "predictions": {
            "rule_only": loaded["rule_only"],
            "llm_only": loaded["llm_only"],
            "llm_plus_rule": loaded["llm_plus_rule"],
        },
        "funnel_events": loaded["funnel_events"],
    }


def _check_closed_keys(obj: Any, expected: set[str], errors: list[dict[str, str]], path: str) -> bool:
    if not isinstance(obj, dict):
        _err(errors, path, "must be a JSON object")
        return False
    actual = set(obj.keys())
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        _err(errors, path, f"closed key mismatch (missing={missing}, extra={extra})")
        return False
    return True


def validate_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    """Validate schema, closed keys, quote spans, split disjointness, and cross-file invariants."""
    errors: list[dict[str, str]] = []
    if not _check_closed_keys(bundle, {"jds", "candidates", "predictions", "funnel_events"}, errors, "/"):
        return {"valid": False, "errors": errors}

    # --- jds ---
    jds_root = bundle["jds"]
    all_jds: list[dict[str, Any]] = []
    eval_jds: list[dict[str, Any]] = []
    jd_by_id: dict[str, dict[str, Any]] = {}
    batch_rules_by_id: dict[str, dict[str, Any]] = {}
    all_fact_keys: set[str] = set()

    if _check_closed_keys(jds_root, {"hero_demo", "evaluation"}, errors, "/jds"):
        hero = jds_root["hero_demo"]
        evaluation = jds_root["evaluation"]
        if not isinstance(hero, list) or len(hero) != 2:
            _err(errors, "/jds/hero_demo", "must be a list of exactly 2 JDs")
        else:
            texts = [jd.get("raw_text", "") for jd in hero if isinstance(jd, dict)]
            if not any("有相关实习经历者优先" in t for t in texts):
                _err(errors, "/jds/hero_demo", "must contain '有相关实习经历者优先'")
            if not any("必须有相关实习经历" in t for t in texts):
                _err(errors, "/jds/hero_demo", "must contain '必须有相关实习经历'")
            for idx, jd in enumerate(hero):
                if isinstance(jd, dict) and jd.get("split") != "hero_demo":
                    _err(errors, f"/jds/hero_demo/{idx}/split", "must be 'hero_demo'")
                if isinstance(jd, dict):
                    non_batch = [
                        r.get("fact_key")
                        for r in jd.get("gold_requirements", [])
                        if isinstance(r, dict) and r.get("req_type") != "batch_quota_rule"
                    ]
                    if "related_internship" not in non_batch:
                        _err(errors, f"/jds/hero_demo/{idx}", "must include fact_key 'related_internship'")
            all_jds.extend(jd for jd in hero if isinstance(jd, dict))

        if not isinstance(evaluation, list) or len(evaluation) != 20:
            _err(errors, "/jds/evaluation", "must be a list of exactly 20 JDs")
        else:
            eval_jds = [jd for jd in evaluation if isinstance(jd, dict)]
            dev = [jd for jd in eval_jds if jd.get("split") == "dev"]
            holdout = [jd for jd in eval_jds if jd.get("split") == "holdout"]
            if len(dev) != 8:
                _err(errors, "/jds/evaluation", f"expected 8 dev JDs, got {len(dev)}")
            if len(holdout) != 12:
                _err(errors, "/jds/evaluation", f"expected 12 holdout JDs, got {len(holdout)}")
            dev_cg = {jd.get("company_group") for jd in dev}
            ho_cg = {jd.get("company_group") for jd in holdout}
            if dev_cg & ho_cg:
                _err(errors, "/jds/evaluation", f"company_group overlap: {sorted(dev_cg & ho_cg)}")
            dev_tf = {jd.get("template_family") for jd in dev}
            ho_tf = {jd.get("template_family") for jd in holdout}
            if dev_tf & ho_tf:
                _err(errors, "/jds/evaluation", f"template_family overlap: {sorted(dev_tf & ho_tf)}")
            all_jds.extend(eval_jds)

    for idx, jd in enumerate(all_jds):
        p = f"/jds/all/{idx}"
        if not _check_closed_keys(jd, _JD_KEYS, errors, p):
            continue
        jd_id = jd["jd_id"]
        if not _is_non_empty_str(jd_id):
            _err(errors, f"{p}/jd_id", "must be non-empty string")
        elif jd_id in jd_by_id:
            _err(errors, f"{p}/jd_id", f"duplicate jd_id: {jd_id}")
        else:
            jd_by_id[jd_id] = jd

        if jd["split"] not in {"hero_demo", "dev", "holdout"}:
            _err(errors, f"{p}/split", f"invalid split: {jd['split']}")
        if not _is_non_empty_str(jd["company_group"]):
            _err(errors, f"{p}/company_group", "must be non-empty string")
        if not _is_non_empty_str(jd["template_family"]):
            _err(errors, f"{p}/template_family", "must be non-empty string")
        if not _is_non_empty_str(jd["title"]):
            _err(errors, f"{p}/title", "must be non-empty string")
        if jd["role_track"] not in ROLE_TRACKS:
            _err(errors, f"{p}/role_track", f"invalid role_track: {jd['role_track']}")
        if jd["job_kind"] not in JOB_KINDS:
            _err(errors, f"{p}/job_kind", f"invalid job_kind: {jd['job_kind']}")
        if not isinstance(jd["tags"], list) or not all(isinstance(t, str) and t for t in jd["tags"]):
            _err(errors, f"{p}/tags", "must be a list of non-empty strings")
        if not _is_non_empty_str(jd["raw_text"]):
            _err(errors, f"{p}/raw_text", "must be non-empty string")

        br = jd["batch_rule"]
        if _check_closed_keys(br, _BATCH_RULE_KEYS, errors, f"{p}/batch_rule"):
            bid = br["batch_id"]
            if not _is_non_empty_str(bid):
                _err(errors, f"{p}/batch_rule/batch_id", "must be non-empty string")
            if not _is_int(br["max_slots"]) or br["max_slots"] <= 0:
                _err(errors, f"{p}/batch_rule/max_slots", "must be positive non-bool int")
            if not isinstance(br["intern_separate"], bool):
                _err(errors, f"{p}/batch_rule/intern_separate", "must be bool")
            if br["withdraw_restores_slot"] not in WITHDRAW_RESTORES_SLOT:
                _err(errors, f"{p}/batch_rule/withdraw_restores_slot", "invalid enum")
            if not _is_non_empty_str(br["rule_quote"]):
                _err(errors, f"{p}/batch_rule/rule_quote", "must be non-empty string")
            if bid in batch_rules_by_id:
                prev = batch_rules_by_id[bid]
                for field in ("max_slots", "intern_separate", "withdraw_restores_slot"):
                    if prev[field] != br[field]:
                        _err(errors, f"{p}/batch_rule/{field}", f"inconsistent rule for batch_id {bid}")
            else:
                batch_rules_by_id[bid] = br

        reqs = jd["gold_requirements"]
        if not isinstance(reqs, list) or not reqs:
            _err(errors, f"{p}/gold_requirements", "must be a non-empty list")
            continue
        seen_req_ids: set[str] = set()
        seen_fact_keys: set[str] = set()
        quota_count = 0
        raw_text = jd["raw_text"] if isinstance(jd["raw_text"], str) else ""
        for r_idx, req in enumerate(reqs):
            rp = f"{p}/gold_requirements/{r_idx}"
            if not _check_closed_keys(req, _REQ_KEYS, errors, rp):
                continue
            if not _is_non_empty_str(req["req_id"]) or req["req_id"] in seen_req_ids:
                _err(errors, f"{rp}/req_id", f"invalid or duplicate req_id: {req['req_id']}")
            seen_req_ids.add(req["req_id"])
            fk = req["fact_key"]
            if not _is_non_empty_str(fk) or fk in seen_fact_keys:
                _err(errors, f"{rp}/fact_key", f"invalid or duplicate fact_key: {fk}")
            seen_fact_keys.add(fk)
            rtype = req["req_type"]
            if rtype not in REQ_TYPES:
                _err(errors, f"{rp}/req_type", f"invalid req_type: {rtype}")
            elif rtype in {"hard_requirement", "preference_bonus"}:
                all_fact_keys.add(fk)
                if req["expected_value"] != "true":
                    _err(errors, f"{rp}/expected_value", "must be 'true' for hard/bonus reqs")
            else:
                quota_count += 1
                if fk != "batch_quota":
                    _err(errors, f"{rp}/fact_key", "must be 'batch_quota'")
                if isinstance(br, dict):
                    if req["expected_value"] != br.get("batch_id"):
                        _err(errors, f"{rp}/expected_value", "must match batch_rule.batch_id")
                    if req["quote_text"] != br.get("rule_quote"):
                        _err(errors, f"{rp}/quote_text", "must match batch_rule.rule_quote")
            qs, qe, qt = req["quote_start"], req["quote_end"], req["quote_text"]
            if not _is_non_empty_str(qt) or not _is_int(qs) or not _is_int(qe):
                _err(errors, rp, "gold requirement must have valid quote_text and non-bool int spans")
            elif not (0 <= qs < qe <= len(raw_text)) or raw_text[qs:qe] != qt:
                _err(errors, rp, f"gold quote mismatch for {req['req_id']}")
        if quota_count != 1:
            _err(errors, f"{p}/gold_requirements", f"expected exactly 1 batch_quota_rule, got {quota_count}")

    # --- candidates ---
    cand_root = bundle["candidates"]
    cand_by_id: dict[str, dict[str, Any]] = {}
    if _check_closed_keys(cand_root, {"candidates"}, errors, "/candidates"):
        cands = cand_root["candidates"]
        if not isinstance(cands, list) or len(cands) < 1:
            _err(errors, "/candidates/candidates", "must be a non-empty list")
        else:
            for c_idx, cand in enumerate(cands):
                cp = f"/candidates/candidates/{c_idx}"
                if not _check_closed_keys(cand, _CAND_KEYS, errors, cp):
                    continue
                cid = cand["candidate_id"]
                if not _is_non_empty_str(cid) or cid in cand_by_id:
                    _err(errors, f"{cp}/candidate_id", f"invalid or duplicate candidate_id: {cid}")
                else:
                    cand_by_id[cid] = cand
                facts = cand["facts"]
                if not isinstance(facts, dict) or set(facts.keys()) != all_fact_keys:
                    _err(errors, f"{cp}/facts", f"fact keys mismatch: expected {sorted(all_fact_keys)}")
                else:
                    for fk, fv in facts.items():
                        if fv not in FACT_STATES:
                            _err(errors, f"{cp}/facts/{fk}", f"invalid fact state: {fv}")
                dtags = cand["deprioritize_tags"]
                if not isinstance(dtags, list) or not all(isinstance(t, str) and t for t in dtags) or len(dtags) != len(set(dtags)):
                    _err(errors, f"{cp}/deprioritize_tags", "must be list of unique non-empty strings")
                apps = cand["applications"]
                if not isinstance(apps, list):
                    _err(errors, f"{cp}/applications", "must be list")
                else:
                    seen_app: set[tuple[str, str]] = set()
                    for a_idx, app in enumerate(apps):
                        ap = f"{cp}/applications/{a_idx}"
                        if not _check_closed_keys(app, _APP_KEYS, errors, ap):
                            continue
                        pair = (app["batch_id"], app["jd_id"])
                        if pair in seen_app:
                            _err(errors, ap, f"duplicate application pair: {pair}")
                        seen_app.add(pair)
                        if app["job_kind"] not in JOB_KINDS:
                            _err(errors, f"{ap}/job_kind", f"invalid job_kind: {app['job_kind']}")
                        if app["status"] not in STATUSES:
                            _err(errors, f"{ap}/status", f"invalid status: {app['status']}")
                        if app["jd_id"] in jd_by_id:
                            ref_jd = jd_by_id[app["jd_id"]]
                            if ref_jd["batch_rule"]["batch_id"] != app["batch_id"]:
                                _err(errors, f"{ap}/batch_id", "does not match referenced JD batch_id")
                            if ref_jd["job_kind"] != app["job_kind"]:
                                _err(errors, f"{ap}/job_kind", "does not match referenced JD job_kind")

    # --- predictions ---
    preds = bundle["predictions"]
    eval_jd_by_id = {jd["jd_id"]: jd for jd in eval_jds if "jd_id" in jd}
    expected_pairs = {(jid, cid) for jid in eval_jd_by_id for cid in cand_by_id}
    if _check_closed_keys(preds, set(POLICY_IDS), errors, "/predictions"):
        for pid in POLICY_IDS:
            pred = preds[pid]
            pp = f"/predictions/{pid}"
            if not _check_closed_keys(pred, _PRED_ROOT_KEYS, errors, pp):
                continue
            if pred["policy_id"] != pid:
                _err(errors, f"{pp}/policy_id", f"must equal {pid!r}")
            if pred["data_origin"] != "synthetic_fixture":
                _err(errors, f"{pp}/data_origin", "must equal 'synthetic_fixture'")
            items = pred["items"]
            if not isinstance(items, list):
                _err(errors, f"{pp}/items", "must be list")
                continue
            seen_pairs: set[tuple[str, str]] = set()
            for i_idx, item in enumerate(items):
                ip = f"{pp}/items/{i_idx}"
                if not _check_closed_keys(item, _PRED_ITEM_KEYS, errors, ip):
                    continue
                pair = (item["jd_id"], item["candidate_id"])
                if pair in seen_pairs:
                    _err(errors, ip, f"duplicate prediction pair: {pair}")
                seen_pairs.add(pair)
                if not _is_int(item["review_seconds_proxy"]) or item["review_seconds_proxy"] < 0:
                    _err(errors, f"{ip}/review_seconds_proxy", "must be non-negative non-bool int")
                slot = item["predicted_remaining_slots"]
                if _check_closed_keys(slot, _SLOT_KEYS, errors, f"{ip}/predicted_remaining_slots"):
                    mn, mx = slot["min_remaining"], slot["max_remaining"]
                    max_slots = eval_jd_by_id[item["jd_id"]]["batch_rule"]["max_slots"] if item["jd_id"] in eval_jd_by_id else None
                    if not (_is_int(mn) and _is_int(mx) and 0 <= mn <= mx):
                        _err(errors, f"{ip}/predicted_remaining_slots", "invalid slot bounds")
                    elif max_slots is not None and mx > max_slots:
                        _err(errors, f"{ip}/predicted_remaining_slots", f"max_remaining exceeds max_slots={max_slots}")
                ereqs = item["extracted_requirements"]
                if not isinstance(ereqs, list):
                    _err(errors, f"{ip}/extracted_requirements", "must be list")
                else:
                    for r_idx, req in enumerate(ereqs):
                        rp = f"{ip}/extracted_requirements/{r_idx}"
                        if not _check_closed_keys(req, _REQ_KEYS, errors, rp):
                            continue
                        if req["req_type"] not in REQ_TYPES:
                            _err(errors, f"{rp}/req_type", f"invalid req_type: {req['req_type']}")
                        qvals = (req["quote_text"], req["quote_start"], req["quote_end"])
                        all_none = all(v is None for v in qvals)
                        any_none = any(v is None for v in qvals)
                        if any_none and not all_none:
                            _err(errors, rp, "quote fields must be either all null or all non-null")
                        elif not all_none and (not _is_int(req["quote_start"]) or not _is_int(req["quote_end"])):
                            _err(errors, rp, "quote_start/quote_end must be non-bool int when non-null")
            if seen_pairs != expected_pairs:
                missing = sorted(expected_pairs - seen_pairs)
                extra = sorted(seen_pairs - expected_pairs)
                _err(errors, f"{pp}/items", f"coverage mismatch (missing={len(missing)}, extra={len(extra)})")

    # --- funnel_events ---
    funnel = bundle["funnel_events"]
    if _check_closed_keys(funnel, _FUNNEL_ROOT_KEYS, errors, "/funnel_events"):
        as_of = _parse_utc_ts(funnel["as_of_ts"])
        if as_of is None:
            _err(errors, "/funnel_events/as_of_ts", "invalid UTC ISO8601 second format")
        events = funnel["events"]
        if not isinstance(events, list):
            _err(errors, "/funnel_events/events", "must be list")
        else:
            seen_eids: set[str] = set()
            grain_dims: dict[tuple[str, str, str], tuple[str, str]] = {}
            for e_idx, evt in enumerate(events):
                ep = f"/funnel_events/events/{e_idx}"
                if not _check_closed_keys(evt, _EVENT_KEYS, errors, ep):
                    continue
                eid = evt["event_id"]
                if not _is_non_empty_str(eid) or eid in seen_eids:
                    _err(errors, f"{ep}/event_id", f"invalid or duplicate event_id: {eid}")
                seen_eids.add(eid)
                if evt["source_channel"] not in SOURCE_CHANNELS:
                    _err(errors, f"{ep}/source_channel", f"invalid source_channel: {evt['source_channel']}")
                if evt["role_track"] not in ROLE_TRACKS:
                    _err(errors, f"{ep}/role_track", f"invalid role_track: {evt['role_track']}")
                if evt["event_type"] not in EVENT_TYPES:
                    _err(errors, f"{ep}/event_type", f"invalid event_type: {evt['event_type']}")
                ets = _parse_utc_ts(evt["event_ts"])
                if ets is None:
                    _err(errors, f"{ep}/event_ts", "invalid UTC ISO8601 second format")
                elif as_of is not None and ets > as_of:
                    _err(errors, f"{ep}/event_ts", "event_ts must not be later than as_of_ts")
                grain = (evt["user_id"], evt["job_id"], evt["batch_id"])
                dims = (evt["source_channel"], evt["role_track"])
                if grain in grain_dims and grain_dims[grain] != dims:
                    _err(errors, ep, f"inconsistent channel/track for grain {grain}")
                else:
                    grain_dims[grain] = dims

    return {"valid": not errors, "errors": errors}
