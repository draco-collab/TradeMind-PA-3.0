"""Isolated mocked tests for Milestone 2 controlled changes."""

from __future__ import annotations

import os
import re
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

import services.assistant_logic as assistant_logic
import services.gemini_service as gemini_service
import services.hindsight_service as hindsight_service
from services.ollama_service import PROVIDER_GEMINI, PROVIDER_OLLAMA
import components.assistant as assistant_component
import components.decision_review as decision_review


class _FakeError(Exception):
    def __init__(self, message: str, *, code: int | None = None, status: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class TestMilestone2GeminiConfig(unittest.TestCase):
    def test_default_model_and_env_override_and_placeholder_rejection(self):
        self.assertEqual(gemini_service.DEFAULT_GEMINI_MODEL, "gemini-3.5-flash-lite")

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GEMINI_MODEL", None)
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-3.5-flash-lite")

        with patch.dict(os.environ, {"GEMINI_MODEL": "   "}, clear=False):
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-3.5-flash-lite")

        with patch.dict(os.environ, {"GEMINI_MODEL": "gemini-custom-override"}, clear=False):
            self.assertEqual(gemini_service.get_gemini_model(), "gemini-custom-override")

        for placeholder in (
            "your_supported_gemini_model",
            "your_gemini_model",
            "placeholder",
            "<model>",
            "models/your_supported_gemini_model",
        ):
            with patch.dict(os.environ, {"GEMINI_MODEL": placeholder}, clear=False):
                with self.assertRaises(ValueError):
                    gemini_service.get_gemini_model()

    def test_env_example_uses_supported_default_model(self):
        with open(".env.example", "r", encoding="utf-8") as handle:
            content = handle.read()
        self.assertIn("GEMINI_MODEL=gemini-3.5-flash-lite", content)
        self.assertNotIn("your_supported_gemini_model", content)


class TestMilestone2QABankIsolation(unittest.TestCase):
    def _build_fake_hindsight_client(self):
        client = MagicMock()
        client.retain.return_value = SimpleNamespace(
            success=True,
            operation_id="op-qa-1",
        )
        client.recall.return_value = SimpleNamespace(
            results=[
                SimpleNamespace(
                    id="fact-1",
                    text="Simulated QA recall fact.",
                    type="experience",
                    context="qa_test",
                    document_id="qa-doc-1",
                    tags=["qa"],
                    metadata={"source": "qa"},
                    occurred_start="2026-01-01T10:00:00Z",
                    mentioned_at="2026-01-01T10:00:00Z",
                )
            ],
            chunks={},
            source_facts={},
        )
        client.reflect.return_value = SimpleNamespace(
            text="QA reflection grounded in 1 QA fact.",
            based_on=SimpleNamespace(memories=[], mental_models=[], directives=[]),
            structured_output=None,
            usage=None,
        )
        client.get_bank_config.return_value = {
            "bank_id": "trademind-pa-qa",
            "config": {"reflect_mission": "QA mission"},
        }
        client.update_bank_config.return_value = {
            "success": True,
            "bank_id": "trademind-pa-qa",
        }
        return client

    def test_qa_bank_requires_explicit_isolated_config(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HINDSIGHT_QA_BANK_ID", None)
            self.assertEqual(hindsight_service.get_primary_bank_id(), hindsight_service.BANK_ID)
            self.assertIsNone(hindsight_service.get_qa_bank_id(required=False))
            with self.assertRaises(hindsight_service.HindsightConfigError):
                hindsight_service.get_qa_bank_id(required=True)

        for placeholder in ("your_qa_bank_id", "placeholder", "<qa_bank_id>"):
            with patch.dict(os.environ, {"HINDSIGHT_QA_BANK_ID": placeholder}, clear=False):
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.get_qa_bank_id()

    def test_qa_bank_rejects_primary_bank_collision(self):
        primary_id = hindsight_service.get_primary_bank_id()
        for colliding in (primary_id, "trademind-pa", f"  {primary_id}  ", primary_id.upper()):
            with patch.dict(os.environ, {"HINDSIGHT_QA_BANK_ID": colliding}, clear=False):
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.get_qa_bank_id()

    def test_production_calls_not_redirected_when_qa_bank_configured(self):
        fake_client = self._build_fake_hindsight_client()
        with patch.dict(os.environ, {"HINDSIGHT_QA_BANK_ID": "trademind-pa-qa"}, clear=False):
            self.assertEqual(hindsight_service.resolve_bank_id(qa_mode=False), hindsight_service.get_primary_bank_id())
            self.assertEqual(hindsight_service.resolve_bank_id(qa_mode=True), "trademind-pa-qa")

            with patch.object(hindsight_service, "create_client", return_value=fake_client):
                hindsight_service.recall_experiences("recent trades")

            fake_client.recall.assert_called_once()
            self.assertEqual(
                fake_client.recall.call_args.kwargs["bank_id"],
                hindsight_service.get_primary_bank_id(),
            )

    def test_qa_mode_blocks_accidental_primary_bank_writes_before_client_creation(self):
        primary_id = hindsight_service.get_primary_bank_id()

        with patch.dict(os.environ, {"HINDSIGHT_QA_BANK_ID": "trademind-pa-qa"}, clear=False):
            with patch.object(hindsight_service, "create_client") as mock_create_client:
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.retain_experience(
                        "QA leak test",
                        bank_id=primary_id,
                        qa_mode=True,
                    )
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.retain_experience(
                        "QA leak test primary default",
                        bank_id="trademind-pa",
                        qa_mode=True,
                    )
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.configure_bank_mission(
                        bank_id=primary_id,
                        qa_mode=True,
                    )
                mock_create_client.assert_not_called()

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HINDSIGHT_QA_BANK_ID", None)
            with patch.object(hindsight_service, "create_client") as mock_create_client:
                with self.assertRaises(hindsight_service.HindsightConfigError):
                    hindsight_service.retain_experience("QA unset test", qa_mode=True)
                mock_create_client.assert_not_called()

    def test_explicit_qa_mode_routes_all_hindsight_operations_to_qa_bank(self):
        fake_client = self._build_fake_hindsight_client()
        with patch.dict(os.environ, {"HINDSIGHT_QA_BANK_ID": "trademind-pa-qa"}, clear=False):
            with patch.object(hindsight_service, "create_client", return_value=fake_client):
                retain_res = hindsight_service.retain_experience("QA trade entry", qa_mode=True)
                recall_res = hindsight_service.recall_experiences("QA recall", qa_mode=True)
                reflect_ev = hindsight_service.reflect_with_evidence("QA reflect", qa_mode=True)
                reflect_txt = hindsight_service.reflect_on_experiences("QA reflect", qa_mode=True)
                status_res = hindsight_service.get_bank_status(qa_mode=True)
                mission_res = hindsight_service.configure_bank_mission(qa_mode=True)

        self.assertTrue(retain_res["success"])
        self.assertEqual(retain_res["bank_id"], "trademind-pa-qa")
        self.assertEqual(fake_client.retain.call_args.kwargs["bank_id"], "trademind-pa-qa")
        self.assertEqual(len(recall_res), 1)
        self.assertEqual(fake_client.recall.call_args.kwargs["bank_id"], "trademind-pa-qa")
        self.assertEqual(reflect_ev["text"], "QA reflection grounded in 1 QA fact.")
        self.assertIn("QA reflection", reflect_txt)
        self.assertEqual(fake_client.reflect.call_args_list[0].kwargs["bank_id"], "trademind-pa-qa")
        self.assertEqual(fake_client.reflect.call_args_list[1].kwargs["bank_id"], "trademind-pa-qa")
        self.assertEqual(status_res["bank_id"], "trademind-pa-qa")
        self.assertEqual(fake_client.get_bank_config.call_args.kwargs["bank_id"], "trademind-pa-qa")
        self.assertEqual(mission_res["bank_id"], "trademind-pa-qa")
        self.assertEqual(fake_client.update_bank_config.call_args.kwargs["bank_id"], "trademind-pa-qa")


class TestMilestone2ErrorHandling(unittest.TestCase):
    def test_assistant_returns_structured_error_for_placeholder_model_and_preserves_ollama_fallback(self):
        with patch.dict(os.environ, {"GEMINI_MODEL": "your_supported_gemini_model"}, clear=False):
            with patch.object(assistant_logic, "recall_experiences") as mock_recall, \
                 patch.object(assistant_logic, "generate_response") as mock_gemini:
                res = assistant_logic.ask_trademind(
                    "What repeated mistakes appear in my journal?",
                    provider=PROVIDER_GEMINI,
                )
                mock_recall.assert_not_called()
                mock_gemini.assert_not_called()

            self.assertFalse(res["success"])
            self.assertEqual(res["stage"], "Gemini Model Configuration")
            self.assertEqual(res["error"], "ValueError")
            self.assertEqual(res["error_category"], "Invalid Configuration")
            self.assertFalse(res["is_quota_error"])
            self.assertIn("gemini-3.5-flash-lite", res["answer"])

            # Verify Ollama fallback still succeeds even when Gemini model config has a placeholder.
            with patch.object(assistant_logic, "load_trades", return_value=pd.DataFrame()), \
                 patch.object(assistant_logic, "recall_experiences", return_value=[{"text": "Bought AAPL with discipline.", "type": "experience", "document_id": "d1"}]), \
                 patch.object(assistant_logic, "generate_ollama_response", return_value="Local Ollama guidance grounded in 1 memory."):
                ollama_res = assistant_logic.ask_trademind(
                    "Did I trade AAPL with discipline?",
                    provider=PROVIDER_OLLAMA,
                )
            self.assertTrue(ollama_res["success"])
            self.assertEqual(ollama_res["provider"], PROVIDER_OLLAMA)

    def test_assistant_handles_stage2_invalid_model_client_error_without_exposing_secrets(self):
        fake_memories = [{"text": "Entered TSLA early due to FOMO.", "type": "experience", "document_id": "doc-tsla"}]
        fake_error = _FakeError(
            "models/nonexistent-gemini is not found for API version v1beta (AIzaSyFakeSecretToken1234567890)",
            code=404,
            status="NOT_FOUND",
        )
        with patch.dict(os.environ, {"GEMINI_MODEL": "nonexistent-gemini"}, clear=False):
            with patch.object(assistant_logic, "load_trades", return_value=pd.DataFrame()), \
                 patch.object(assistant_logic, "recall_experiences", return_value=fake_memories), \
                 patch.object(assistant_logic, "generate_response", side_effect=fake_error):
                res = assistant_logic.ask_trademind(
                    "Review my TSLA mistake",
                    provider=PROVIDER_GEMINI,
                )

        self.assertFalse(res["success"])
        self.assertEqual(res["error_category"], "Invalid Configuration")
        self.assertEqual(res["status_code"], 404)
        self.assertEqual(len(res["memories"]), 1)
        self.assertNotIn("AIzaSyFakeSecretToken", res["answer"])
        self.assertNotIn("AIzaSyFakeSecretToken", res.get("error_detail", ""))

    def test_decision_review_returns_structured_error_for_placeholder_model_and_allows_ollama(self):
        with patch.dict(os.environ, {"GEMINI_MODEL": "your_supported_gemini_model"}, clear=False):
            with patch.object(decision_review, "load_trades", return_value=pd.DataFrame()), \
                 patch.object(decision_review, "recall_experiences") as mock_recall, \
                 patch.object(decision_review, "generate_response") as mock_gemini:
                res = decision_review.run_decision_review(
                    symbol="AAPL",
                    direction="BUY",
                    entry_price=185.0,
                    stop_loss=182.0,
                    take_profit=191.0,
                    quantity=1.0,
                    strategy="Breakout",
                    reason="Volume breakout above consolidation",
                    risk_rule="Max 1% risk per simulated trade",
                    provider=PROVIDER_GEMINI,
                )
                mock_recall.assert_not_called()
                mock_gemini.assert_not_called()

            self.assertFalse(res["success"])
            self.assertEqual(res["stage"], "Gemini model configuration")
            self.assertEqual(res["error_category"], "Invalid Configuration")
            self.assertEqual(res["error_type"], "ValueError")
            self.assertIn("gemini-3.5-flash-lite", res["error"])
            self.assertIsNone(res["model"])

            # Ollama review path stays unaffected even with placeholder GEMINI_MODEL.
            sample_report = "\n".join(
                f"### {idx}. {title}\nStructured section text."
                for idx, title in enumerate(
                    [
                        "Overall Review",
                        "Before-Trade Chart Observations",
                        "After-Trade Chart Observations",
                        "Visual Comparison",
                        "Historical Memory Evidence",
                        "Behavioural Pattern Analysis",
                        "Risk Rule Consistency",
                        "Lessons and Reflection",
                    ],
                    start=1,
                )
            )
            with patch.object(decision_review, "load_trades", return_value=pd.DataFrame()), \
                 patch.object(decision_review, "recall_experiences", return_value=[]), \
                 patch.object(decision_review, "generate_ollama_response", return_value=sample_report):
                ollama_res = decision_review.run_decision_review(
                    symbol="AAPL",
                    direction="BUY",
                    entry_price=185.0,
                    stop_loss=182.0,
                    take_profit=191.0,
                    quantity=1.0,
                    strategy="Breakout",
                    reason="Volume breakout above consolidation",
                    risk_rule="Max 1% risk per simulated trade",
                    provider=PROVIDER_OLLAMA,
                )
            self.assertTrue(ollama_res["success"])
            self.assertEqual(ollama_res["provider"], PROVIDER_OLLAMA)

    def test_decision_review_stage2_invalid_model_preserves_memories_and_redacts_secrets(self):
        fake_memories = [{"text": "Stopped out on EURUSD when risk rule ignored.", "type": "experience", "document_id": "eur-1"}]
        fake_error = _FakeError(
            "models/bad-model is not found (Bearer super-secret-token-value)",
            code=404,
            status="NOT_FOUND",
        )
        with patch.dict(os.environ, {"GEMINI_MODEL": "bad-model"}, clear=False):
            with patch.object(decision_review, "load_trades", return_value=pd.DataFrame()), \
                 patch.object(decision_review, "recall_experiences", return_value=fake_memories), \
                 patch.object(decision_review, "generate_response", side_effect=fake_error):
                res = decision_review.run_decision_review(
                    symbol="EURUSD",
                    direction="SELL",
                    entry_price=1.085,
                    stop_loss=1.089,
                    take_profit=1.077,
                    quantity=0.25,
                    strategy="Pullback",
                    reason="Clean rejection at resistance",
                    risk_rule="Max 1% risk per simulated trade",
                    provider=PROVIDER_GEMINI,
                )

        self.assertFalse(res["success"])
        self.assertEqual(res["error_category"], "Invalid Configuration")
        self.assertEqual(res["status_code"], 404)
        self.assertEqual(len(res["memories"]), 1)
        self.assertFalse(re.search(r"super-secret-token-value", res["error"]))

    def test_safe_gemini_model_helper_handles_placeholder_without_exception(self):
        with patch.dict(os.environ, {"GEMINI_MODEL": "your_supported_gemini_model"}, clear=False):
            model, err = decision_review._safe_get_gemini_model()
        self.assertIsNone(model)
        self.assertIsNotNone(err)
        self.assertIn("Invalid GEMINI_MODEL", err)
        self.assertIn("placeholder value rejected", err)

    def test_decision_review_ui_placeholder_model_shows_structured_error_without_exception(self):
        from pathlib import Path
        from streamlit.testing.v1 import AppTest

        app_path = str(Path(__file__).resolve().parent.parent / "app.py")
        mocked_ollama = {
            "ready": False,
            "url": "http://localhost:11434",
            "model": "qwen2.5:3b",
            "detail": "Offline in isolated test",
        }
        with patch.dict(os.environ, {"GEMINI_MODEL": "your_supported_gemini_model"}, clear=False), \
             patch.object(decision_review, "check_ollama_status", return_value=mocked_ollama), \
             patch.object(decision_review, "load_trades", return_value=pd.DataFrame()):
            at = AppTest.from_file(app_path, default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            nav = at.sidebar.radio[0]
            nav.set_value("AI Decision Review").run()
            self.assertFalse(at.exception)

            at.button(key="decision_review_submit_btn").click().run()
            self.assertFalse(at.exception)
            errors = [e.value for e in at.error]
            captions = [c.value for c in at.caption]
            self.assertTrue(any("Gemini model configuration" in msg for msg in errors), f"Got errors: {errors}")
            self.assertTrue(any("Invalid Configuration" in cap for cap in captions), f"Got captions: {captions}")

    def test_assistant_safe_gemini_model_sanitizes_credentials(self):
        with patch.object(
            assistant_component,
            "get_gemini_model",
            side_effect=ValueError("Invalid config referencing AIzaSySecretToken1234567890"),
        ):
            model, err = assistant_component._safe_get_gemini_model()
        self.assertIsNone(model)
        self.assertIsNotNone(err)
        self.assertNotIn("AIzaSySecretToken", err)

    def test_assistant_ui_placeholder_model_shows_warning_and_preserves_ollama_fallback(self):
        from pathlib import Path
        from streamlit.testing.v1 import AppTest

        app_path = str(Path(__file__).resolve().parent.parent / "app.py")
        mocked_ollama_status = {
            "ready": True,
            "url": "http://localhost:11434",
            "model": "qwen2.5:3b",
            "detail": "Connected (mocked)",
        }
        mocked_ollama_reply = {
            "success": True,
            "answer": "Ollama local guidance using 1 retrieved memory.",
            "memories": [
                {
                    "id": "m1",
                    "text": "Followed risk stop on AAPL simulated trade.",
                    "type": "experience",
                    "document_id": "doc-aapl-1",
                }
            ],
            "provider": PROVIDER_OLLAMA,
            "model": "qwen2.5:3b",
            "question_scope": "personal",
            "used_personal_evidence": True,
            "used_llm": True,
            "from_cache": False,
            "evidence_summary": {
                "strength_label": "Limited",
                "recorded_facts_count": 1,
                "independent_docs_count": 1,
            },
            "recorded_facts_highlights": ["Followed risk stop on AAPL simulated trade."],
        }

        with patch.dict(os.environ, {"GEMINI_MODEL": "your_supported_gemini_model"}, clear=False), \
             patch.object(assistant_component, "check_ollama_status", return_value=mocked_ollama_status), \
             patch.object(assistant_component, "_safe_journal_row_count", return_value=0), \
             patch.object(assistant_component, "ask_trademind", return_value=mocked_ollama_reply) as mock_ask:
            at = AppTest.from_file(app_path, default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            nav = at.sidebar.radio[0]
            nav.set_value("AI Assistant").run()
            self.assertFalse(at.exception)

            # Submit while Gemini is selected with placeholder GEMINI_MODEL -> graceful sanitized warning, no exception.
            at.button(key="assistant_starter_0").click().run()
            self.assertFalse(at.exception)
            mock_ask.assert_not_called()
            warnings = [w.value for w in at.warning]
            captions = [c.value for c in at.caption]
            self.assertTrue(
                any("Gemini model configuration is invalid" in w for w in warnings),
                f"Got warnings: {warnings}",
            )
            self.assertTrue(
                any("Gemini Model Configuration" in cap for cap in captions),
                f"Got captions: {captions}",
            )

            # Explicit switch to Ollama (Local Fallback) must continue working even while GEMINI_MODEL is a placeholder.
            at.session_state["assistant_ai_provider"] = PROVIDER_OLLAMA
            at.chat_input[0].set_value("How did my breakout strategy perform?").run()
            self.assertFalse(at.exception)
            mock_ask.assert_called_once()
            self.assertEqual(mock_ask.call_args.kwargs["provider"], PROVIDER_OLLAMA)
            markdowns = [m.value for m in at.markdown]
            self.assertTrue(
                any("Ollama local guidance using 1 retrieved memory." in m for m in markdowns),
                f"Got markdowns: {markdowns}",
            )


if __name__ == "__main__":
    unittest.main()
