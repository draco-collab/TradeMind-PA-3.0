import hashlib
import logging
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

for _logger_name in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state.session_state_proxy",
):
    logging.getLogger(_logger_name).setLevel(logging.ERROR)

from components import decision_review as dr
import services.data_service as data_service
import services.hindsight_service as hs
from services.ollama_service import PROVIDER_GEMINI, PROVIDER_OLLAMA


class AttrDict(dict):
    """Dictionary supporting attribute access like Streamlit's SessionStateProxy."""

    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __setattr__(self, key, value):
        self[key] = value

    def __delattr__(self, key):
        try:
            del self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc


class TestDecisionReviewHindsightClosedLoop(unittest.TestCase):
    def setUp(self):
        self.mock_state = AttrDict()
        self.state_patcher = patch.object(dr.st, "session_state", self.mock_state)
        self.state_patcher.start()
        dr._init_decision_review_state()

    def tearDown(self):
        self.state_patcher.stop()

    def test_save_pre_trade_decision_preserves_fields_and_pending_classification(self):
        real_csv = Path(data_service.DATA_FILE)
        csv_hash_before = hashlib.sha256(real_csv.read_bytes()).hexdigest()

        captured_retain_calls = []

        class FakeClient:
            def retain(self, **kwargs):
                captured_retain_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "eurusd",
            "direction": "buy",
            "trade_date": "2026-12-19",
            "trading_session": "London",
            "entry_price": 1.0850,
            "exit_price": None,
            "stop_loss": 1.0800,
            "take_profit": 1.0950,
            "quantity": 0.25,
            "strategy": "London Breakout",
            "mindsets": ["Calm", "Confident"],
            "reason": "Clean candle close above Asian range high",
            "notes": "Wait for 15m retest before entry",
            "risk_rule": "Max 1% risk with fixed Stop Loss",
        }
        mem_cache = {("old", 10): [{"text": "stale"}]}
        rev_cache = {"old_key": {"success": True}}

        with (
            patch.dict(
                os.environ,
                {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
            ),
            patch.object(hs, "Hindsight", return_value=FakeClient()),
        ):
            res = dr.save_decision_review_to_hindsight(
                plan=plan,
                calcs={"risk_reward_ratio": 2.0, "simulated_pnl": 999.0},  # ignored in pre-trade mode
                risk_adherence="followed",
                mistakes="Entered slightly early before spread normalized",
                lessons="Wait for 15m close + spread check",
                ai_provider=PROVIDER_GEMINI,
                ai_model="gemini-2.5-flash",
                memory_cache=mem_cache,
                review_cache=rev_cache,
            )

        self.assertTrue(res["success"])
        self.assertTrue(res["memory_saved"])
        self.assertEqual(res["record_type"], "pre_trade_decision")
        self.assertTrue(res["document_id"].startswith("trademind-decision_review-"))
        self.assertEqual(res["record"]["outcome"], "pending")
        self.assertIsNone(res["record"]["exit_price"])
        self.assertIsNone(res["record"]["profit_loss"])
        self.assertEqual(mem_cache, {})
        self.assertEqual(rev_cache, {})

        self.assertEqual(len(captured_retain_calls), 1)
        call = captured_retain_calls[0]
        self.assertEqual(call["bank_id"], hs.BANK_ID)
        self.assertEqual(call["document_id"], res["document_id"])
        self.assertEqual(call["update_mode"], "replace")
        self.assertEqual(call["metadata"]["record_type"], "pre_trade_decision")
        self.assertEqual(call["metadata"]["outcome"], "pending")
        self.assertEqual(call["metadata"]["profit_loss"], "n/a")
        self.assertEqual(call["metadata"]["symbol"], "EURUSD")
        self.assertEqual(call["metadata"]["direction"], "BUY")
        self.assertEqual(call["metadata"]["strategy"], "London Breakout")
        self.assertEqual(call["metadata"]["mindset"], "Calm, Confident")
        self.assertEqual(call["metadata"]["risk_adherence"], "followed")
        self.assertEqual(call["metadata"]["quantity"], "0.25")
        self.assertEqual(call["metadata"]["reviewed_by_provider"], PROVIDER_GEMINI)

        for expected_tag in (
            "workflow:decision_review",
            "record:pre_trade_decision",
            "outcome:pending",
            "symbol:eurusd",
            "side:buy",
            "strategy:london-breakout",
            "risk:followed",
            "mindset:calm",
            "mindset:confident",
        ):
            self.assertIn(expected_tag, call["tags"])

        content = call["content"]
        self.assertIn("Simulated trading journal entry (pre_trade_decision).", content)
        self.assertIn("Trading Strategy: London Breakout. Rationale: Clean candle close above Asian range high.", content)
        self.assertIn("Emotional Mindset: Calm, Confident.", content)
        self.assertIn("Adherence Status: followed.", content)
        self.assertIn(
            "Mistakes & Lessons: Mistakes: Entered slightly early before spread normalized. Notes: Wait for 15m close + spread check.",
            content,
        )
        self.assertIn("Outcome classification: pending.", content)

        # Ensure live CSV untouched
        self.assertEqual(hashlib.sha256(real_csv.read_bytes()).hexdigest(), csv_hash_before)

    def test_pre_trade_mode_overrides_stray_exit_price_so_not_completed_trade(self):
        stray_plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "AAPL",
            "direction": "BUY",
            "entry_price": 200.0,
            "exit_price": 210.0,
            "quantity": 1.0,
        }
        record = dr.build_decision_memory_record(stray_plan)
        self.assertEqual(record["record_type"], "pre_trade_decision")
        self.assertEqual(record["outcome"], "pending")
        self.assertIsNone(record["exit_price"])
        self.assertIsNone(record["profit_loss"])

    def test_completed_trade_preserves_simulated_outcome_and_distinct_doc_id(self):
        captured_calls = []

        class FakeClient:
            def retain(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        completed_win_plan = {
            "review_mode": "Completed-Trade Review",
            "symbol": "EURUSD",
            "direction": "BUY",
            "trade_date": "2026-12-19",
            "trading_session": "New York",
            "entry_price": 1.0850,
            "exit_price": 1.0950,
            "stop_loss": 1.0800,
            "take_profit": 1.0950,
            "quantity": 0.10,
            "strategy": "Pullback",
            "mindsets": ["Disciplined"],
            "reason": "Support bounce",
            "notes": "Held to take profit",
            "risk_rule": "Minimum 1:2 R:R",
        }
        completed_loss_plan = dict(completed_win_plan, exit_price=1.0800, notes="Stopped out cleanly")
        completed_no_qty_plan = dict(completed_win_plan, quantity=None)

        with (
            patch.dict(
                os.environ,
                {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
            ),
            patch.object(hs, "Hindsight", return_value=FakeClient()),
        ):
            win_res = dr.save_decision_review_to_hindsight(
                completed_win_plan, calcs=None, risk_adherence="followed"
            )
            loss_res = dr.save_decision_review_to_hindsight(
                completed_loss_plan, calcs=None, risk_adherence="followed"
            )
            unspec_res = dr.save_decision_review_to_hindsight(
                completed_no_qty_plan, calcs=None, risk_adherence="partial"
            )

        self.assertTrue(win_res["success"])
        self.assertEqual(win_res["record_type"], "completed_trade")
        self.assertEqual(captured_calls[0]["metadata"]["outcome"], "win")
        self.assertEqual(captured_calls[0]["metadata"]["profit_loss"], "0.001")
        self.assertIn("record:completed_trade", captured_calls[0]["tags"])
        self.assertIn("outcome:win", captured_calls[0]["tags"])

        self.assertEqual(captured_calls[1]["metadata"]["outcome"], "loss")
        self.assertEqual(captured_calls[1]["metadata"]["profit_loss"], "-0.0005")

        # Without quantity, outcome remains unspecified rather than fabricated
        self.assertEqual(captured_calls[2]["metadata"]["outcome"], "unspecified")
        self.assertEqual(captured_calls[2]["metadata"]["profit_loss"], "n/a")
        self.assertNotEqual(win_res["document_id"], loss_res["document_id"])

    def test_deterministic_document_id_prevents_duplicates_on_repeat_save(self):
        captured_calls = []

        class FakeClient:
            def retain(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "TSLA",
            "direction": "SELL",
            "trade_date": "2026-12-19",
            "trading_session": "New York",
            "entry_price": 260.0,
            "stop_loss": 265.0,
            "quantity": 0.50,
            "strategy": "Mean Reversion",
            "mindsets": ["Hesitant"],
            "reason": "Rejection at daily high",
            "notes": "Keep initial stop firm",
            "risk_rule": "Max 5.00 stop distance",
        }

        with (
            patch.dict(
                os.environ,
                {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
            ),
            patch.object(hs, "Hindsight", return_value=FakeClient()),
        ):
            res_1 = dr.save_decision_review_to_hindsight(plan, mistakes="Late sizing", lessons="Trust entry trigger")
            res_2 = dr.save_decision_review_to_hindsight(plan, mistakes="Late sizing", lessons="Trust entry trigger")

        self.assertEqual(res_1["document_id"], res_2["document_id"])
        self.assertEqual(len(captured_calls), 2)
        self.assertEqual(captured_calls[0]["document_id"], captured_calls[1]["document_id"])
        self.assertEqual(captured_calls[0]["update_mode"], "replace")
        self.assertEqual(captured_calls[1]["update_mode"], "replace")

    def test_failed_retention_preserves_record_doc_id_and_sanitizes_secrets(self):
        secret_key = "hs_secret_do_not_leak_999"
        mem_cache = {("q", 1): [{"text": "cached"}]}
        rev_cache = {"r1": {"success": True}}

        class FakeFailingClient:
            def retain(self, **kwargs):
                raise ConnectionError(f"Connection refused Bearer {secret_key}")

            def close(self):
                pass

        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "GBPUSD",
            "direction": "BUY",
            "trade_date": "2026-12-19",
            "trading_session": "London",
            "entry_price": 1.2600,
            "stop_loss": 1.2550,
            "quantity": 0.20,
            "strategy": "Breakout",
            "mindsets": ["FOMO"],
            "reason": "Strong push",
            "notes": "Avoid chasing",
            "risk_rule": "Max 1% risk",
        }

        with (
            patch.dict(
                os.environ,
                {"HINDSIGHT_API_KEY": secret_key, "HINDSIGHT_BASE_URL": "https://example.invalid"},
            ),
            patch.object(hs, "Hindsight", return_value=FakeFailingClient()),
        ):
            fail_res = dr.save_decision_review_to_hindsight(
                plan,
                risk_adherence="violated",
                mistakes="Entered without pullback confirmation",
                lessons="Wait for candle close",
                memory_cache=mem_cache,
                review_cache=rev_cache,
            )

        self.assertFalse(fail_res["success"])
        self.assertFalse(fail_res["memory_saved"])
        self.assertEqual(fail_res["stage"], "Hindsight Memory Retention")
        self.assertTrue(fail_res["document_id"].startswith("trademind-decision_review-"))
        self.assertEqual(fail_res["record"]["symbol"], "GBPUSD")
        self.assertEqual(fail_res["record"]["mistakes"], "Entered without pullback confirmation")
        self.assertNotIn(secret_key, fail_res["message"])
        self.assertNotIn(secret_key, fail_res["error_detail"])
        # Caches remain intact when save failed
        self.assertEqual(len(mem_cache), 1)
        self.assertEqual(len(rev_cache), 1)

    def test_retry_after_failure_uses_identical_doc_id_and_succeeds(self):
        captured_calls = []

        class FakeTimeoutClient:
            def retain(self, **kwargs):
                raise TimeoutError("Read timed out waiting for Hindsight retain")

            def close(self):
                pass

        class FakeOkClient:
            def retain(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        plan = {
            "review_mode": "Pre-Trade Review",
            "symbol": "MSFT",
            "direction": "BUY",
            "trade_date": "2026-12-19",
            "trading_session": "New York",
            "entry_price": 410.0,
            "stop_loss": 405.0,
            "quantity": 0.50,
            "strategy": "VWAP Bounce",
            "mindsets": ["Calm"],
            "reason": "Hold above VWAP",
            "notes": "Stay patient",
            "risk_rule": "Max 5.00 stop distance",
        }
        mem_cache = {("q", 2): [{"text": "stale"}]}
        rev_cache = {"rk": {"success": True}}

        with patch.dict(
            os.environ,
            {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
        ):
            with patch.object(hs, "Hindsight", return_value=FakeTimeoutClient()):
                fail_res = dr.save_decision_review_to_hindsight(
                    plan,
                    risk_adherence="followed",
                    mistakes="Slightly wider target than average",
                    lessons="Stick to key swing levels",
                    memory_cache=mem_cache,
                    review_cache=rev_cache,
                )

            self.assertFalse(fail_res["success"])
            preserved_doc_id = fail_res["document_id"]
            self.assertTrue(len(mem_cache) == 1 and len(rev_cache) == 1)

            with patch.object(hs, "Hindsight", return_value=FakeOkClient()):
                retry_res = dr.retry_decision_review_save(
                    fail_res["record"],
                    memory_cache=mem_cache,
                    review_cache=rev_cache,
                )

        self.assertTrue(retry_res["success"])
        self.assertTrue(retry_res["memory_saved"])
        self.assertTrue(retry_res["retried"])
        self.assertEqual(retry_res["document_id"], preserved_doc_id)
        self.assertEqual(retry_res["record_type"], "pre_trade_decision")
        self.assertIn("retry succeeded", retry_res["message"].lower())
        self.assertEqual(captured_calls[0]["document_id"], preserved_doc_id)
        self.assertEqual(captured_calls[0]["update_mode"], "replace")
        self.assertEqual(mem_cache, {})
        self.assertEqual(rev_cache, {})

        # Invalid empty retry payload handled gracefully
        bad_retry = dr.retry_decision_review_save({})
        self.assertFalse(bad_retry["success"])
        self.assertTrue(bad_retry["retried"])
        self.assertEqual(bad_retry["stage"], "Hindsight Memory Retention")

    def test_deduplicate_memories_and_evidence_blocks_preserve_provenance(self):
        raw = [
            {
                "id": "fact-1",
                "text": "Chased breakout late on EURUSD.",
                "type": "experience",
                "document_id": "trademind-decision_review-abc",
                "tags": ["mindset:fomo", "record:pre_trade_decision"],
                "occurred_start": "2026-12-18T10:00:00",
                "source_experience_text": "Original note: entered late during London spike.",
            },
            {
                "text": "  Chased   breakout late on EURUSD. ",
                "type": "experience",
                "document_id": "trademind-decision_review-abc",
            },
            {
                "text": "Minimal compatibility memory without provenance.",
                "type": "world",
            },
        ]
        deduped = dr.deduplicate_memories(raw)
        self.assertEqual(len(deduped), 2)
        self.assertEqual(deduped[0]["document_id"], "trademind-decision_review-abc")
        self.assertEqual(deduped[0]["tags"], ["mindset:fomo", "record:pre_trade_decision"])
        self.assertIsNone(deduped[1]["document_id"])
        self.assertIsNone(deduped[1]["source_experience_text"])

        rendered_html = []
        with patch.object(dr.st, "markdown", side_effect=lambda body, **kw: rendered_html.append(body)):
            dr._render_evidence_blocks(deduped, [], "No records")

        combined = "\n".join(rendered_html)
        self.assertIn("Doc ID: trademind-decision_review-abc", combined)
        self.assertIn("#mindset:fomo", combined)
        self.assertIn("Original Retained Experience", combined)
        self.assertIn("Original note: entered late during London spike.", combined)

    def test_retention_panel_status_rendering_and_provider_behaviour_unchanged(self):
        review_ok = {
            "success": True,
            "cache_key": "rev-cache-key-1",
            "provider": PROVIDER_GEMINI,
            "model": "gemini-2.5-flash",
            "plan": {
                "review_mode": "Pre-Trade Review",
                "symbol": "EURUSD",
                "direction": "BUY",
                "trade_date": "2026-12-19",
                "trading_session": "London",
                "entry_price": 1.085,
                "exit_price": None,
                "stop_loss": 1.08,
                "take_profit": 1.095,
                "quantity": 0.25,
                "strategy": "Breakout",
                "mindsets": ["Calm"],
                "reason": "Support bounce",
                "notes": "Initial step 3 note",
                "risk_rule": "Max 1%",
            },
            "calcs": {"risk_reward_ratio": 2.0, "simulated_pnl": None},
        }

        # Seed happens on first render without error and sets notes
        dr._seed_save_workspace_for_review(review_ok)
        self.assertEqual(self.mock_state["decision_save_lessons_input"], "Initial step 3 note")
        self.mock_state["decision_save_lessons_input"] = "Edited lesson after AI review"
        # Calling again for the same review preserves user's edited lesson
        dr._seed_save_workspace_for_review(review_ok)
        self.assertEqual(self.mock_state["decision_save_lessons_input"], "Edited lesson after AI review")

        # Verify Saved banner + document ID rendering
        self.mock_state["decision_hindsight_save_state"] = {
            "success": True,
            "memory_saved": True,
            "document_id": "trademind-decision_review-123456abcdef",
            "record_type": "pre_trade_decision",
            "tags": ["workflow:decision_review", "outcome:pending"],
            "record": {"record_type": "pre_trade_decision", "outcome": "pending", "risk_adherence": "followed"},
            "message": "Pre-trade decision and lessons retained in Hindsight (outcome marked pending).",
        }
        success_calls = []
        markdown_calls = []
        with (
            patch.object(dr.st, "success", side_effect=lambda msg: success_calls.append(msg)),
            patch.object(dr.st, "markdown", side_effect=lambda body, **kw: markdown_calls.append(body)),
        ):
            dr._render_hindsight_retention_panel(review_ok)

        self.assertEqual(len(success_calls), 1)
        self.assertIn("trademind-decision_review-123456abcdef", "\n".join(markdown_calls))
        self.assertIn("Pre-Trade Decision (Outcome Pending)", "\n".join(markdown_calls))

        # Verify Failed banner + Retry CTA rendering
        self.mock_state["decision_hindsight_save_state"] = {
            "success": False,
            "memory_saved": False,
            "document_id": "trademind-decision_review-999999aaaaaa",
            "record_type": "pre_trade_decision",
            "stage": "Hindsight Memory Retention",
            "error_category": "Hindsight Timeout",
            "error": "HindsightTimeoutError",
            "error_detail": "Request timed out.",
            "record": {"symbol": "EURUSD", "direction": "BUY", "record_type": "pre_trade_decision"},
            "message": "Unable to retain reviewed decision in Hindsight.",
        }
        error_calls = []
        button_labels = []
        with (
            patch.object(dr.st, "error", side_effect=lambda msg: error_calls.append(msg)),
            patch.object(dr.st, "button", side_effect=lambda label, **kw: button_labels.append(label) and False),
        ):
            dr._render_hindsight_retention_panel(review_ok)

        self.assertEqual(len(error_calls), 1)
        self.assertIn("Retry Hindsight Memory Save", button_labels)

        # Verify existing run_decision_review Gemini vs Ollama provider behaviour stays intact
        with (
            patch.object(dr, "recall_experiences", return_value=[{"text": "Rule kept.", "type": "world"}]),
            patch.object(
                dr,
                "generate_ollama_response",
                return_value='{"overall_review": "Local Ollama review preserved."}',
            ) as mock_oll,
        ):
            img = {
                "label": "Before-Trade Chart Evidence",
                "name": "before.png",
                "mime_type": "image/png",
                "data": b"PNG_DATA",
                "size_kb": 0.1,
            }
            rev = dr.run_decision_review(
                symbol="EURUSD",
                direction="BUY",
                entry_price=1.085,
                quantity=0.25,
                before_image=img,
                provider=PROVIDER_OLLAMA,
                memory_cache={},
                review_cache={},
            )
        self.assertTrue(rev["success"])
        self.assertTrue(rev["images_skipped_text_model"])
        self.assertEqual(mock_oll.call_count, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
