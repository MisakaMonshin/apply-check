"""Standard-library unittest suite for apply-check v0.1."""

from __future__ import annotations

import copy
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
DATA = ROOT / "data"
SITE_HTML = ROOT / "site" / "index.html"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from apply_check import cli, evaluator, funnel_sql, prototype_html, rules, schema


class TestSchemaContract(unittest.TestCase):
    def test_default_bundle_valid(self) -> None:
        bundle = schema.load_bundle(DATA)
        res = schema.validate_bundle(bundle)
        self.assertTrue(res["valid"], msg=res["errors"])
        self.assertEqual(res["errors"], [])

    def test_rejects_duplicate_json_key(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "jds.json"
            p.write_text('{"hero_demo": [], "hero_demo": []}', encoding="utf-8")
            for name in (
                "candidates.json",
                "predictions_rule_only.json",
                "predictions_llm_only.json",
                "predictions_llm_plus_rule.json",
                "funnel_events.json",
            ):
                (Path(tmp) / name).write_text("{}", encoding="utf-8")
            with self.assertRaises(ValueError):
                schema.load_bundle(tmp)

    def test_rejects_split_overlap(self) -> None:
        bundle = schema.load_bundle(DATA)
        bad = copy.deepcopy(bundle)
        ho = next(j for j in bad["jds"]["evaluation"] if j["split"] == "holdout")
        dev = next(j for j in bad["jds"]["evaluation"] if j["split"] == "dev")
        ho["company_group"] = dev["company_group"]
        res = schema.validate_bundle(bad)
        self.assertFalse(res["valid"])
        self.assertTrue(any("company_group overlap" in e["message"] for e in res["errors"]))

    def test_rejects_bool_as_max_slots_or_span(self) -> None:
        bundle = schema.load_bundle(DATA)
        bad = copy.deepcopy(bundle)
        bad["jds"]["hero_demo"][0]["batch_rule"]["max_slots"] = True
        bad["jds"]["hero_demo"][0]["gold_requirements"][0]["quote_start"] = False
        res = schema.validate_bundle(bad)
        self.assertFalse(res["valid"])
        self.assertGreaterEqual(len(res["errors"]), 2)

    def test_rejects_extra_key_and_future_event(self) -> None:
        bundle = schema.load_bundle(DATA)
        bad = copy.deepcopy(bundle)
        bad["extra"] = 1
        self.assertFalse(schema.validate_bundle(bad)["valid"])

        bad2 = copy.deepcopy(bundle)
        bad2["funnel_events"]["events"][0]["event_ts"] = "2027-01-01T00:00:00Z"
        res2 = schema.validate_bundle(bad2)
        self.assertFalse(res2["valid"])
        self.assertTrue(any("as_of_ts" in e["message"] for e in res2["errors"]))


class TestRulesAndIsolation(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = schema.load_bundle(DATA)
        self.hero_bonus = self.bundle["jds"]["hero_demo"][0]
        self.hero_hard = self.bundle["jds"]["hero_demo"][1]
        self.cand = self.bundle["candidates"]["candidates"][0]

    def test_bonus_never_excludes_and_hard_unknown_is_pending(self) -> None:
        for state in ("true", "false", "unknown"):
            c = copy.deepcopy(self.cand)
            c["facts"]["related_internship"] = state
            ev_bonus = rules.evaluate_job(self.hero_bonus, c, self.hero_bonus["gold_requirements"])
            self.assertEqual(ev_bonus["company_eligibility"], "eligible")
            ev_hard = rules.evaluate_job(self.hero_hard, c, self.hero_hard["gold_requirements"])
            expected = {"true": "eligible", "false": "ineligible", "unknown": "pending_info"}[state]
            self.assertEqual(ev_hard["company_eligibility"], expected)

    def test_invalid_quote_forces_needs_verification(self) -> None:
        bad_req = copy.deepcopy(self.hero_hard["gold_requirements"][0])
        bad_req["quote_text"] = None
        bad_req["quote_start"] = None
        bad_req["quote_end"] = None
        ev = rules.evaluate_requirement(self.hero_hard["raw_text"], bad_req, {"related_internship": "false"})
        self.assertEqual(ev["verdict"], "needs_verification")
        self.assertFalse(ev["quote_valid"])
        self.assertEqual(ev["reason"], "missing_quote")

        job_ev = rules.evaluate_job(self.hero_hard, self.cand, [bad_req])
        self.assertEqual(job_ev["company_eligibility"], "needs_verification")

        bad_span = copy.deepcopy(self.hero_hard["gold_requirements"][0])
        bad_span["quote_end"] = 999
        self.assertEqual(rules.validate_quote(self.hero_hard["raw_text"], bad_span)["reason"], "invalid_span")

        bad_txt = copy.deepcopy(self.hero_hard["gold_requirements"][0])
        bad_txt["quote_text"] = "与原文不一致"
        self.assertEqual(rules.validate_quote(self.hero_hard["raw_text"], bad_txt)["reason"], "text_mismatch")

    def test_personal_preference_isolation(self) -> None:
        c1 = copy.deepcopy(self.cand)
        c2 = copy.deepcopy(self.cand)
        c1["deprioritize_tags"] = []
        c2["deprioritize_tags"] = ["加班多", "双休"]
        r1 = rules.evaluate_job(self.hero_bonus, c1, self.hero_bonus["gold_requirements"])
        r2 = rules.evaluate_job(self.hero_bonus, c2, self.hero_bonus["gold_requirements"])
        self.assertEqual(r1["company_eligibility"], r2["company_eligibility"])
        self.assertEqual(r1["req_verdicts"], r2["req_verdicts"])
        self.assertEqual(r1["display_rank_score"], 100)
        self.assertEqual(r2["display_rank_score"], 80)
        self.assertIn("加班多", r2["personal_preference_note"])
        self.assertEqual(r1["personal_preference_note"], "")

    def test_calculate_slots_three_withdraw_rules_and_intern_pool(self) -> None:
        apps = [
            {"jd_id": "a", "batch_id": "b1", "job_kind": "campus", "status": "submitted"},
            {"jd_id": "b", "batch_id": "b1", "job_kind": "campus", "status": "withdrawn"},
            {"jd_id": "c", "batch_id": "b1", "job_kind": "campus", "status": "saved"},
            {"jd_id": "d", "batch_id": "b1", "job_kind": "intern", "status": "submitted"},
        ]
        r_yes = rules.calculate_slots({"batch_id": "b1", "max_slots": 2, "intern_separate": True, "withdraw_restores_slot": "yes"}, apps, "campus")
        self.assertEqual(r_yes, {"min_remaining": 1, "max_remaining": 1, "warning": ""})

        r_no = rules.calculate_slots({"batch_id": "b1", "max_slots": 2, "intern_separate": True, "withdraw_restores_slot": "no"}, apps, "campus")
        self.assertEqual(r_no, {"min_remaining": 0, "max_remaining": 0, "warning": ""})

        r_unk = rules.calculate_slots({"batch_id": "b1", "max_slots": 2, "intern_separate": True, "withdraw_restores_slot": "unknown"}, apps, "campus")
        self.assertEqual(r_unk["min_remaining"], 0)
        self.assertEqual(r_unk["max_remaining"], 1)
        self.assertEqual(r_unk["warning"], "撤回能否恢复名额原文未写清，请核实该批次规则")

        r_merged = rules.calculate_slots({"batch_id": "b1", "max_slots": 3, "intern_separate": False, "withdraw_restores_slot": "yes"}, apps, "campus")
        self.assertEqual(r_merged, {"min_remaining": 1, "max_remaining": 1, "warning": ""})


class TestEvaluationAndFunnel(unittest.TestCase):
    def setUp(self) -> None:
        self.bundle = schema.load_bundle(DATA)

    def test_frozen_holdout_three_way_expectations(self) -> None:
        ev = evaluator.evaluate_all(self.bundle)
        ho = ev["holdout"]
        self.assertFalse(ho["rule_only"]["gate_passed"])
        self.assertGreater(ho["rule_only"]["metrics"]["missed_hard_req_count"], 0)

        self.assertFalse(ho["llm_only"]["gate_passed"])
        self.assertGreater(ho["llm_only"]["metrics"]["false_exclusion_rate"]["rate"], 0)
        self.assertLess(ho["llm_only"]["metrics"]["quote_grounding_rate"]["rate"], 1.0)
        self.assertLess(ho["llm_only"]["metrics"]["quota_accuracy_rate"]["rate"], 1.0)

        self.assertTrue(ho["llm_plus_rule"]["gate_passed"])
        self.assertEqual(ho["llm_plus_rule"]["metrics"]["false_exclusion_rate"]["rate"], 0.0)
        self.assertEqual(ho["llm_plus_rule"]["metrics"]["missed_hard_req_count"], 0)
        self.assertEqual(ho["llm_plus_rule"]["metrics"]["quote_grounding_rate"]["rate"], 1.0)
        self.assertEqual(ho["llm_plus_rule"]["metrics"]["quota_accuracy_rate"]["rate"], 1.0)

    def test_funnel_dedup_optional_save_anomalies_and_maturity(self) -> None:
        rep = funnel_sql.build_funnel_report(self.bundle["funnel_events"])
        o = rep["overall"]
        self.assertEqual(o["view_count"], 36)
        self.assertEqual(o["check_count"], 31)
        self.assertEqual(o["save_count"], 16)
        self.assertEqual(o["submit_count"], 26)
        self.assertGreater(o["submit_count"], o["save_count"])
        self.assertEqual(o["mature_submit_count"], 20)
        self.assertEqual(o["immature_excluded_count"], 6)
        self.assertEqual(o["7d_advance_rate"], {"num": 9, "den": 20, "rate": 0.45})
        self.assertEqual(o["order_anomaly_count"], 3)
        self.assertEqual(len(rep["anomalies"]), 3)
        self.assertEqual(set(rep["by_source_channel"].keys()), {"search", "referral", "campus_portal"})
        self.assertEqual(set(rep["by_role_track"].keys()), {"ai_pm", "test_dev", "data_analysis"})


class TestCLIAndHTMLSafety(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def test_cli_all_and_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_html = Path(tmp) / "index.html"
            rc, stdout, _ = self._run_cli(["all", "--data-dir", str(DATA), "--out", str(out_html)])
            self.assertEqual(rc, 0)
            obj = json.loads(stdout)
            self.assertTrue(obj["validate"]["valid"])
            self.assertTrue(obj["holdout_expectation_ok"])
            html_txt = out_html.read_text(encoding="utf-8")
            css = out_html.with_name("tokens.css").read_bytes()
            self.assertEqual(css, SITE_HTML.with_name("tokens.css").read_bytes())
            self.assertFalse(css.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r", css)
            self.assertIn('<link rel="stylesheet" href="./tokens.css">', html_txt)
            self.assertNotIn(":root", html_txt)
            self.assertIn('<a class="skip-link" href="#main-content">跳至主内容</a>', html_txt)
            self.assertIn('<main id="main-content"', html_txt)
            self.assertIn('href="data:image/svg+xml,', html_txt)
            self.assertIn('<meta name="description" content="', html_txt)
            self.assertIn('<meta property="og:title" content="', html_txt)
            self.assertIn('<meta property="og:description" content="', html_txt)
            self.assertIn('<meta property="og:type" content="website">', html_txt)
            # The canonical URL is metadata only. Block other network references.
            og_url = '<meta property="og:url" content="https://misakamonshin.github.io/apply-check/">'
            self.assertEqual(html_txt.count(og_url), 1)
            offline = html_txt.replace(og_url, "") + css.decode("utf-8")
            self.assertNotRegex(offline, r"""(?i)https?://|['"(]\s*//""")
            self.assertIn("synthetic-banner", html_txt)
            self.assertIn("quote-viewer", html_txt)
            self.assertIn("override-log", html_txt)
            self.assertIn("quota-simulator", html_txt)
            self.assertIn("evaluation-table", html_txt)
            self.assertIn("funnel-report", html_txt)
            if SITE_HTML.exists():
                self.assertEqual(html_txt, SITE_HTML.read_text(encoding="utf-8"))

        rc_bad, _, _ = self._run_cli(["validate", "--data-dir", str(DATA / "missing")])
        self.assertEqual(rc_bad, 2)

        rc_lo, _, _ = self._run_cli(["evaluate", "--data-dir", str(DATA), "--split", "holdout", "--policy", "llm_only"])
        self.assertEqual(rc_lo, 1)

    def test_html_escapes_script_close_tag(self) -> None:
        bundle = schema.load_bundle(DATA)
        bundle["jds"]["hero_demo"][0]["title"] += "</script><script>alert(1)</script>"
        ev = evaluator.evaluate_all(bundle)
        fun = funnel_sql.build_funnel_report(bundle["funnel_events"])
        rendered = prototype_html.render_html(bundle, ev, fun)
        self.assertNotIn("</script><script>alert(1)</script>", rendered)
        self.assertIn("<\\/script>", rendered)


if __name__ == "__main__":
    unittest.main()
