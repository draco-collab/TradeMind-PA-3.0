"""Isolated tests for Task 2 (risk evidence accuracy) and Task 3 (memory source counts)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import components.decision_review as decision_review
import services.assistant_logic as assistant_logic
import services.gemini_service as gemini_service
from services.ollama_service import PROVIDER_GEMINI


class TestRiskEvidenceAccuracy(unittest.TestCase):
    def _base_plan(self, **overrides) -> dict:
        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "EURUSD",
            "direction": "BUY",
            "trade_date": "2026-12-19",
            "trading_session": "New York",
            "entry_price": 1.0865,
            "exit_price": None,
            "stop_loss": 1.0835,
            "take_profit": 1.0925,
            "quantity": 0.25,
            "strategy": "Simulated breakout",
            "mindsets": ["Calm", "Disciplined"],
            "reason": "Candle close above resistance",
            "notes": "QA check",
            "risk_rule": "Maximum 1% simulated risk per trade with pre-placed stop-loss.",
        }
        plan.update(overrides)
        return plan

    def test_missing_account_balance_and_monetary_risk_with_stop_loss_present(self):
        plan = self._base_plan()
        calcs, missing = decision_review.analyze_plan_completeness(plan)
        risk_status = decision_review.assess_risk_evidence_status(plan, calcs)

        self.assertTrue(risk_status["has_predefined_stop_loss"])
        self.assertFalse(risk_status["account_balance_provided"])
        self.assertFalse(risk_status["monetary_risk_verified"])
        self.assertFalse(risk_status["risk_percentage_verified"])
        self.assertIsNone(risk_status["risk_percentage_against_equity"])

        self.assertIn("Present", risk_status["stop_loss_status"])
        self.assertIn("Missing / uncalculated", risk_status["monetary_risk_status"])
        self.assertIn("Not verified", risk_status["risk_percentage_status"])
        self.assertIn("CANNOT be verified", risk_status["overall_verification_note"])

        missing_joined = "\n".join(missing)
        self.assertIn("Account equity / account balance", missing_joined)
        self.assertIn("Monetary risk in account currency", missing_joined)

    def test_prompt_and_deterministic_guard_block_unverified_one_percent_compliance_claim(self):
        plan = self._base_plan()
        calcs, missing = decision_review.analyze_plan_completeness(plan)
        memories = [
            {
                "id": "fact-1",
                "text": "TradeMind simulated EURUSD BUY with 1% risk rule.",
                "type": "experience",
                "document_id": "trademind-qa-test-001",
                "source_document_ids": ["trademind-qa-test-001"],
            }
        ]
        prompt = decision_review.build_decision_review_prompt(
            plan=plan,
            calcs=calcs,
            missing_items=missing,
            memories=memories,
            journal_records=[],
        )
        self.assertIn("1. Presence of Predefined Stop-Loss:", prompt)
        self.assertIn("2. Calculated Monetary Risk:", prompt)
        self.assertIn("3. Verified Risk Percentage vs Account Equity:", prompt)
        self.assertIn("NEVER claim that a percentage risk limit", prompt)

        overclaiming_llm_json = json.dumps(
            {
                "overall_review": "Setup aligns with 1 source experience.",
                "before_trade_chart_observations": "No chart uploaded.",
                "after_trade_chart_observations": "No chart uploaded.",
                "visual_comparison": "Skipped.",
                "historical_memory_evidence": "1 retrieved fact from 1 independent source experience.",
                "behavioural_pattern_analysis": "Disciplined mindset noted.",
                "risk_rule_consistency": (
                    "The trade specifies Stop Loss 1.0835, adhering to the predefined risk rule "
                    "of a maximum 1% simulated risk limit cleanly."
                ),
                "lessons_and_reflection": "Missing account equity noted.",
            }
        )

        with patch.dict(os.environ, {"GEMINI_MODEL": "gemini-3.5-flash-lite"}, clear=False), \
             patch.object(decision_review, "load_trades", return_value=pd.DataFrame()), \
             patch.object(decision_review, "recall_experiences", return_value=memories), \
             patch.object(decision_review, "generate_response", return_value=overclaiming_llm_json):
            res = decision_review.run_decision_review(
                symbol=plan["symbol"],
                direction=plan["direction"],
                trade_date=plan["trade_date"],
                trading_session=plan["trading_session"],
                entry_price=plan["entry_price"],
                stop_loss=plan["stop_loss"],
                take_profit=plan["take_profit"],
                quantity=plan["quantity"],
                strategy=plan["strategy"],
                mindsets=plan["mindsets"],
                reason=plan["reason"],
                notes=plan["notes"],
                risk_rule=plan["risk_rule"],
                provider=PROVIDER_GEMINI,
            )

        self.assertTrue(res["success"])
        self.assertFalse(res["risk_evidence_status"]["risk_percentage_verified"])
        risk_section = res["sections"]["risk_rule_consistency"]
        self.assertNotIn("adhering to the predefined risk rule of a maximum 1%", risk_section)
        self.assertIn("percentage risk limit compliance unverified", risk_section)
        self.assertIn("Predefined Stop-Loss Presence:", risk_section)
        self.assertIn("Calculated Monetary Risk:", risk_section)
        self.assertIn("Verified Risk % vs Account Equity:", risk_section)

    def test_verified_equity_and_monetary_risk_enables_percentage_calculation(self):
        plan = self._base_plan(account_balance=10000.0, monetary_risk=100.0)
        calcs = decision_review.compute_trade_calculations(
            direction=plan["direction"],
            entry_price=plan["entry_price"],
            stop_loss=plan["stop_loss"],
            take_profit=plan["take_profit"],
            quantity=plan["quantity"],
        )
        risk_status = decision_review.assess_risk_evidence_status(plan, calcs)
        self.assertTrue(risk_status["has_predefined_stop_loss"])
        self.assertTrue(risk_status["account_balance_provided"])
        self.assertTrue(risk_status["monetary_risk_verified"])
        self.assertTrue(risk_status["risk_percentage_verified"])
        self.assertEqual(risk_status["risk_percentage_against_equity"], 1.0)
        self.assertIn("1.00%", risk_status["risk_percentage_status"])

    def test_gemini_outer_prompt_and_assistant_prompt_include_risk_evidence_rules(self):
        with patch.object(gemini_service, "_generate_with_retry", return_value="ok") as mock_retry:
            gemini_service.generate_response("Check 1% risk", memories=[])
        sent_prompt = mock_retry.call_args.args[0]
        self.assertIn("presence of a predefined stop-loss, calculated monetary risk, and verified risk percentage", sent_prompt)

        asst_prompt = assistant_logic.build_assistant_grounded_prompt(
            "Did I meet my 1% risk limit?",
            "personal",
            [{"id": "f1", "text": "Followed 1% risk rule", "document_id": "doc-1", "type": "experience"}],
            assistant_logic.assess_assistant_evidence(
                [{"id": "f1", "text": "Followed 1% risk rule", "document_id": "doc-1", "type": "experience"}],
                "Did I meet my 1% risk limit?",
            ),
        )
        self.assertIn("RISK EVIDENCE ACCURACY", asst_prompt)
        self.assertIn("verified risk percentage against account equity", asst_prompt)


class TestMemorySourceCounts(unittest.TestCase):
    def test_zero_one_and_multiple_facts_from_single_document_use_singular_source_wording(self):
        empty = assistant_logic.summarize_memory_sources([])
        self.assertEqual(empty["fact_count"], 0)
        self.assertEqual(empty["independent_source_count"], 0)
        self.assertEqual(empty["description"], "0 retrieved facts from 0 independent source experiences.")

        one_fact_one_doc = assistant_logic.summarize_memory_sources(
            [{"id": "f1", "text": "Fact 1", "document_id": "doc-qa-1", "type": "experience"}]
        )
        self.assertEqual(one_fact_one_doc["fact_count"], 1)
        self.assertEqual(one_fact_one_doc["independent_source_count"], 1)
        self.assertEqual(
            one_fact_one_doc["description"],
            "1 retrieved fact originating from 1 independent source experience (doc-qa-1).",
        )
        self.assertEqual(one_fact_one_doc["short_label"], "1 retrieved fact • 1 source experience")

        six_facts_one_doc = [
            {
                "id": f"f{i}",
                "text": f"EURUSD breakout fact #{i}",
                "document_id": "trademind-qa-test-001",
                "source_document_ids": ["trademind-qa-test-001"],
                "type": "observation" if i % 2 == 0 else "experience",
            }
            for i in range(1, 7)
        ]
        summary_6 = assistant_logic.summarize_memory_sources(six_facts_one_doc)
        self.assertEqual(summary_6["fact_count"], 6)
        self.assertEqual(summary_6["independent_source_count"], 1)
        self.assertEqual(summary_6["independent_document_ids"], ["trademind-qa-test-001"])
        self.assertEqual(
            summary_6["description"],
            "6 retrieved facts originating from 1 independent source experience (trademind-qa-test-001).",
        )
        self.assertEqual(summary_6["short_label"], "6 retrieved facts • 1 source experience")
        self.assertNotIn("source experiences", summary_6["description"])

        ev = assistant_logic.assess_assistant_evidence(six_facts_one_doc, "EURUSD breakout")
        self.assertEqual(ev["record_count"], 6)
        self.assertEqual(ev["fact_count"], 6)
        self.assertEqual(ev["independent_document_count"], 1)
        self.assertEqual(ev["evidence_tier"], "single_source")
        self.assertFalse(ev["pattern_analysis_supported"])
        self.assertIn("1 independent source experience (trademind-qa-test-001)", ev["consistency_summary"])

    def test_multiple_independent_documents_use_plural_wording_and_preserve_tiers(self):
        two_docs = [
            {"id": "a1", "text": "EURUSD disciplined win", "document_id": "doc-1", "type": "experience"},
            {"id": "b1", "text": "EURUSD followed stop", "document_id": "doc-2", "type": "experience"},
        ]
        sum_two = assistant_logic.summarize_memory_sources(two_docs)
        self.assertEqual(sum_two["fact_count"], 2)
        self.assertEqual(sum_two["independent_source_count"], 2)
        self.assertEqual(
            sum_two["description"],
            "2 retrieved facts across 2 independent source experiences (doc-1, doc-2).",
        )
        ev_two = assistant_logic.assess_assistant_evidence(two_docs, "EURUSD")
        self.assertEqual(ev_two["evidence_tier"], "emerging_limited")
        self.assertFalse(ev_two["pattern_analysis_supported"])

        four_facts_three_docs = [
            {"id": "a1", "text": "EURUSD disciplined win", "document_id": "doc-1", "type": "experience"},
            {"id": "a2", "text": "EURUSD risk rule note", "document_id": "doc-1", "type": "world"},
            {"id": "b1", "text": "EURUSD waited for confirmation", "document_id": "doc-2", "type": "experience"},
            {"id": "c1", "text": "EURUSD patient breakout", "document_id": "doc-3", "type": "experience"},
        ]
        sum_multi = assistant_logic.summarize_memory_sources(four_facts_three_docs)
        self.assertEqual(sum_multi["fact_count"], 4)
        self.assertEqual(sum_multi["independent_source_count"], 3)
        self.assertEqual(
            sum_multi["description"],
            "4 retrieved facts across 3 independent source experiences (doc-1, doc-2, doc-3).",
        )
        ev_multi = assistant_logic.assess_assistant_evidence(four_facts_three_docs, "EURUSD")
        self.assertEqual(ev_multi["evidence_tier"], "consistent_multi")
        self.assertTrue(ev_multi["pattern_analysis_supported"])
        self.assertIn("3 independent source experiences", ev_multi["consistency_summary"])

    def test_prompts_and_decision_review_rendering_distinguish_facts_vs_sources(self):
        six_facts_one_doc = [
            {
                "id": f"f{i}",
                "text": f"EURUSD breakout fact #{i}",
                "document_id": "trademind-qa-test-001",
                "source_document_ids": ["trademind-qa-test-001"],
                "type": "experience",
            }
            for i in range(1, 7)
        ]
        ev = assistant_logic.assess_assistant_evidence(six_facts_one_doc, "EURUSD")
        asst_prompt = assistant_logic.build_assistant_grounded_prompt(
            "Summarize my EURUSD trades", "personal", six_facts_one_doc, ev
        )
        self.assertIn("6 retrieved facts originating from 1 independent source experience (trademind-qa-test-001)", asst_prompt)
        self.assertIn("Only 1 independent source experience exists: use singular wording", asst_prompt)

        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "EURUSD",
            "direction": "BUY",
            "trade_date": "2026-12-19",
            "trading_session": "New York",
            "entry_price": 1.0865,
            "stop_loss": 1.0835,
            "take_profit": 1.0925,
            "quantity": 0.25,
            "strategy": "Simulated breakout",
            "mindsets": ["Calm"],
            "reason": "Breakout close",
            "notes": "",
            "risk_rule": "Max 1% risk",
        }
        calcs, missing = decision_review.analyze_plan_completeness(plan)
        dr_prompt = decision_review.build_decision_review_prompt(
            plan=plan,
            calcs=calcs,
            missing_items=missing,
            memories=six_facts_one_doc,
            journal_records=[],
        )
        self.assertIn("Fact count: 6; independent source experiences by document_id: 1", dr_prompt)
        self.assertIn("Only 1 independent Hindsight source experience exists", dr_prompt)

        rendered_html = []
        with patch.object(decision_review.st, "markdown", side_effect=lambda txt, **kw: rendered_html.append(str(txt))):
            decision_review._render_evidence_blocks(six_facts_one_doc, [], "Empty")
        joined = "\n".join(rendered_html)
        self.assertIn("Recorded Hindsight Evidence (6 retrieved facts", joined)
        self.assertIn("1 source experience", joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
