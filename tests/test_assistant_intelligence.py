import hashlib
import logging
import os
from pathlib import Path
import sys
import tempfile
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

from components import assistant as assistant_ui
import services.assistant_logic as assistant_logic
import services.data_service as data_service
import services.hindsight_service as hs
from services.hindsight_service import (
    HindsightConfigError,
    HindsightConnectionError,
    HindsightTimeoutError,
)
from services.ollama_service import (
    PROVIDER_GEMINI,
    PROVIDER_OLLAMA,
    OllamaUnavailableError,
)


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


class TestAssistantMemoryIntelligence(unittest.TestCase):
    def test_question_classification_distinguishes_personal_general_and_mixed(self):
        self.assertEqual(
            assistant_logic.classify_assistant_question(
                "What is a risk-to-reward ratio in simulated trading?"
            )["scope"],
            "general",
        )
        self.assertEqual(
            assistant_logic.classify_assistant_question(
                "Explain stop loss orders vs take profit targets"
            )["scope"],
            "general",
        )
        self.assertEqual(
            assistant_logic.classify_assistant_question(
                "What patterns appear in my recent winning trades?"
            )["scope"],
            "personal",
        )
        self.assertEqual(
            assistant_logic.classify_assistant_question(
                "What is my best strategy so far?"
            )["scope"],
            "personal",
        )
        self.assertEqual(
            assistant_logic.classify_assistant_question(
                "Explain FOMO in trading and did it affect my past trades?"
            )["scope"],
            "mixed",
        )

    def test_general_and_mixed_questions_with_zero_memories_are_not_blocked(self):
        captured_prompts = []

        def fake_gemini(question, memories=None, images=None):
            captured_prompts.append((question, memories))
            return "Risk-to-reward compares potential profit against stop-loss distance."

        with (
            patch.object(assistant_logic, "recall_experiences", return_value=[]) as mock_recall,
            patch.object(assistant_logic, "generate_response", side_effect=fake_gemini) as mock_gem,
        ):
            gen_res = assistant_logic.ask_trademind("What is a risk-to-reward ratio?")
            mix_res = assistant_logic.ask_trademind(
                "Explain risk-to-reward ratio and check if I followed it in my trades"
            )

        self.assertEqual(mock_recall.call_count, 2)
        self.assertEqual(mock_gem.call_count, 2)

        self.assertTrue(gen_res["success"])
        self.assertEqual(gen_res["question_scope"], "general")
        self.assertFalse(gen_res["used_personal_evidence"])
        self.assertTrue(gen_res["used_llm"])
        self.assertEqual(gen_res["memories"], [])
        self.assertEqual(captured_prompts[0][1], [])
        self.assertIn("NO personal Hindsight trading memories", captured_prompts[0][0])

        self.assertTrue(mix_res["success"])
        self.assertEqual(mix_res["question_scope"], "mixed")
        self.assertFalse(mix_res["used_personal_evidence"])
        self.assertIn("0 personal Hindsight records matched", captured_prompts[1][0])

    def test_personal_question_with_zero_memories_returns_honest_response_without_llm(self):
        with (
            patch.object(assistant_logic, "recall_experiences", return_value=[]) as mock_recall,
            patch.object(assistant_logic, "generate_response") as mock_gem,
            patch.object(assistant_logic, "generate_ollama_response") as mock_oll,
        ):
            res = assistant_logic.ask_trademind(
                "Which risk rules did I follow in my previous trades?"
            )

        self.assertTrue(res["success"])
        self.assertEqual(mock_recall.call_count, 1)
        self.assertEqual(mock_gem.call_count, 0)
        self.assertEqual(mock_oll.call_count, 0)
        self.assertEqual(res["question_scope"], "personal")
        self.assertFalse(res["used_personal_evidence"])
        self.assertFalse(res["used_llm"])
        self.assertEqual(res["evidence_summary"]["evidence_tier"], "none")
        self.assertIn("Recorded Hindsight Facts", res["answer"])
        self.assertIn("0 relevant Hindsight records", res["answer"])

    def test_single_memory_and_same_doc_facts_prevent_pattern_overclaiming(self):
        single_mem = [
            {
                "id": "m-1",
                "text": "Followed fixed 1% stop loss on EURUSD breakout.",
                "type": "experience",
                "document_id": "trademind-journal-001",
                "tags": ["symbol:eurusd", "risk:followed"],
                "metadata": {"symbol": "EURUSD", "outcome": "win", "risk_adherence": "followed"},
                "occurred_start": "2026-12-18T10:00:00",
                "source_experience_text": "EURUSD BUY 1.0850 exited 1.0950 following stop rule.",
            }
        ]
        captured = []

        def fake_gemini(question, memories=None, images=None):
            captured.append((question, memories))
            return "Single recorded experience noted with Doc ID trademind-journal-001."

        with (
            patch.object(assistant_logic, "recall_experiences", return_value=single_mem),
            patch.object(assistant_logic, "generate_response", side_effect=fake_gemini),
        ):
            res = assistant_logic.ask_trademind("What habits appear in my EURUSD trades?")

        self.assertTrue(res["success"])
        self.assertEqual(res["evidence_summary"]["evidence_tier"], "single_source")
        self.assertFalse(res["evidence_summary"]["pattern_analysis_supported"])
        self.assertEqual(res["evidence_summary"]["independent_document_count"], 1)
        self.assertIn("Doc ID: trademind-journal-001", captured[0][1][0])
        self.assertIn("EURUSD BUY 1.0850 exited 1.0950 following stop rule.", captured[0][1][0])
        self.assertIn("Do not treat an isolated experience as a recurring behavioural pattern", captured[0][0])

        # Two facts extracted from the SAME single document must still be single_source
        same_doc_two_facts = [
            {"id": "f1", "text": "Used 1% risk limit on EURUSD.", "type": "experience", "document_id": "doc-same"},
            {"id": "f2", "text": "Entered during London session calmly.", "type": "world", "document_id": "doc-same"},
        ]
        ev_same_doc = assistant_logic.assess_assistant_evidence(same_doc_two_facts, "Did I have a habit?")
        self.assertEqual(ev_same_doc["independent_document_count"], 1)
        self.assertEqual(ev_same_doc["evidence_tier"], "single_source")
        self.assertFalse(ev_same_doc["pattern_analysis_supported"])

    def test_two_vs_three_independent_memories_and_weak_relevance_check(self):
        two_docs = [
            {
                "text": "Followed risk rule with fixed stop loss on EURUSD.",
                "type": "experience",
                "document_id": "doc-a",
                "metadata": {"risk_adherence": "followed", "outcome": "win"},
            },
            {
                "text": "Respected predefined stop rule on GBPUSD setup.",
                "type": "experience",
                "document_id": "doc-b",
                "metadata": {"risk_adherence": "followed", "outcome": "win"},
            },
        ]
        ev_two = assistant_logic.assess_assistant_evidence(
            two_docs, "Do I consistently follow my risk rules?"
        )
        # Two memories alone must NOT be treated as automatic proof of a recurring pattern
        self.assertEqual(ev_two["independent_document_count"], 2)
        self.assertEqual(ev_two["evidence_tier"], "emerging_limited")
        self.assertFalse(ev_two["pattern_analysis_supported"])
        self.assertIn("not automatic proof", ev_two["caution_note"].lower())

        three_docs = two_docs + [
            {
                "text": "Kept stop loss rule intact on USDJPY trade.",
                "type": "experience",
                "document_id": "doc-c",
                "metadata": {"risk_adherence": "followed", "outcome": "win"},
            }
        ]
        ev_three = assistant_logic.assess_assistant_evidence(
            three_docs, "Do I consistently follow my risk rules?"
        )
        self.assertEqual(ev_three["independent_document_count"], 3)
        self.assertEqual(ev_three["evidence_tier"], "consistent_multi")
        self.assertTrue(ev_three["pattern_analysis_supported"])
        self.assertFalse(ev_three["has_contradictions"])

        # Query asks specifically about NVDA while returned docs discuss unrelated symbols
        ev_off_topic = assistant_logic.assess_assistant_evidence(
            three_docs, "How did my NVDA trades perform?"
        )
        self.assertEqual(ev_off_topic["evidence_tier"], "weak_relevance")
        self.assertFalse(ev_off_topic["pattern_analysis_supported"])

    def test_duplicate_memories_collapse_cleanly_while_distinct_docs_remain(self):
        raw_with_dups = [
            {"id": "1", "text": "Chased breakout late on EURUSD.", "type": "experience"},
            {
                "id": "2",
                "text": "  Chased   breakout late on EURUSD. ",
                "type": "experience",
                "document_id": "doc-eur-1",
                "tags": ["mindset:fomo"],
            },
            {
                "id": "3",
                "text": "Followed plan patiently on EURUSD.",
                "type": "experience",
                "document_id": "doc-eur-1",
            },
            {
                "id": "4",
                "text": "Followed plan patiently on EURUSD.",
                "type": "experience",
                "document_id": "doc-eur-2",
            },
        ]
        deduped = assistant_logic._deduplicate_assistant_memories(raw_with_dups)
        # Unattributed duplicate merges into doc-eur-1 attributed entry;
        # doc-eur-1 and doc-eur-2 remain distinct independent documents.
        self.assertEqual(len(deduped), 3)
        self.assertEqual(deduped[0]["document_id"], "doc-eur-1")
        self.assertEqual(deduped[0]["tags"], ["mindset:fomo"])

    def test_contradictory_memories_flagged_and_enforced_in_prompt(self):
        conflicting = [
            {
                "text": "Followed fixed stop-loss rule calmly on breakout.",
                "type": "experience",
                "document_id": "doc-1",
                "tags": ["risk:followed", "mindset:calm", "outcome:win"],
                "metadata": {"risk_adherence": "followed", "outcome": "win", "mindset": "Calm"},
            },
            {
                "text": "Violated risk rule by trading without stop loss during FOMO spike.",
                "type": "experience",
                "document_id": "doc-2",
                "tags": ["risk:violated", "mindset:fomo", "outcome:loss"],
                "metadata": {"risk_adherence": "violated", "outcome": "loss", "mindset": "FOMO"},
            },
            {
                "text": "Respected stop limit during New York open.",
                "type": "experience",
                "document_id": "doc-3",
                "metadata": {"risk_adherence": "followed", "outcome": "win"},
            },
        ]
        captured_prompts = []

        def fake_gemini(question, memories=None, images=None):
            captured_prompts.append(question)
            return "Conflicting adherence records observed across doc-1, doc-2, and doc-3."

        with (
            patch.object(assistant_logic, "recall_experiences", return_value=conflicting),
            patch.object(assistant_logic, "generate_response", side_effect=fake_gemini),
        ):
            res = assistant_logic.ask_trademind("Do I always follow my risk rules?")

        ev = res["evidence_summary"]
        self.assertTrue(ev["has_contradictions"])
        self.assertEqual(ev["evidence_tier"], "conflicting")
        self.assertFalse(ev["pattern_analysis_supported"])
        self.assertGreaterEqual(len(ev["contradiction_notes"]), 2)
        self.assertIn("conflicting behaviour or outcomes", captured_prompts[0].lower())

    def test_hindsight_connection_failures_handled_cleanly_and_redact_secrets(self):
        secret_tok = "hs_secret_key_should_not_appear"
        err_cases = [
            HindsightConnectionError(f"Unable to reach host Bearer {secret_tok}"),
            HindsightTimeoutError("Hindsight recall timed out after 60s."),
            HindsightConfigError("Hindsight credentials are missing from .env"),
        ]

        for err in err_cases:
            with (
                patch.object(assistant_logic, "recall_experiences", side_effect=err),
                patch.object(assistant_logic, "generate_response") as mock_gem,
            ):
                res = assistant_logic.ask_trademind("What mistakes did I repeat?")

            self.assertFalse(res["success"])
            self.assertEqual(mock_gem.call_count, 0)
            self.assertEqual(res["stage"], "Hindsight Memory Retrieval")
            self.assertEqual(res["memories"], [])
            self.assertNotIn(secret_tok, res["answer"])
            self.assertNotIn(secret_tok, res.get("error_detail", ""))

    def test_gemini_429_and_ollama_fallback_reusing_retrieved_memories(self):
        recalled = [
            {
                "id": "m-9",
                "text": "Followed max 1% risk rule on MSFT pullback.",
                "type": "experience",
                "document_id": "doc-msft-9",
                "tags": ["symbol:msft", "risk:followed"],
            }
        ]

        class Fake429Error(Exception):
            code = 429
            status = "RESOURCE_EXHAUSTED"
            message = "Quota exceeded, retry in 35s"

        with (
            patch.object(assistant_logic, "recall_experiences", return_value=recalled) as mock_recall,
            patch.object(assistant_logic, "generate_response", side_effect=Fake429Error("429 RESOURCE_EXHAUSTED retry in 35s")),
            patch.object(assistant_logic, "generate_ollama_response", return_value="Local analysis grounded in doc-msft-9.") as mock_oll,
        ):
            r_429 = assistant_logic.ask_trademind("What risk rules did I follow on MSFT?")
            self.assertFalse(r_429["success"])
            self.assertTrue(r_429["is_quota_error"])
            self.assertEqual(r_429["status_code"], 429)
            self.assertEqual(r_429["retry_after_seconds"], 35.0)
            self.assertEqual(r_429["memories"][0]["document_id"], "doc-msft-9")
            self.assertEqual(mock_oll.call_count, 0)

            r_oll = assistant_logic.ask_trademind(
                r_429["failed_question"],
                provider=PROVIDER_OLLAMA,
                pre_retrieved_memories=r_429["memories"],
            )
            self.assertTrue(r_oll["success"])
            self.assertEqual(r_oll["provider"], PROVIDER_OLLAMA)
            self.assertEqual(mock_recall.call_count, 1)  # Did NOT re-call Hindsight!
            self.assertEqual(mock_oll.call_count, 1)

        # Verify Ollama unavailability handled gracefully without crashing
        with (
            patch.object(assistant_logic, "recall_experiences", return_value=recalled),
            patch.object(
                assistant_logic,
                "generate_ollama_response",
                side_effect=OllamaUnavailableError("Local Ollama is offline."),
            ),
        ):
            r_oll_err = assistant_logic.ask_trademind("My MSFT history?", provider=PROVIDER_OLLAMA)
        self.assertFalse(r_oll_err["success"])
        self.assertIn("text-based analysis only", r_oll_err["answer"])

    def test_cache_reuse_and_invalidation_after_new_memory_saved(self):
        real_csv = Path(data_service.DATA_FILE)
        csv_hash_before = hashlib.sha256(real_csv.read_bytes()).hexdigest()

        mem_cache = {}
        resp_cache = {}
        recall_payload_1 = [{"text": "Initial EURUSD trade memory.", "type": "experience", "document_id": "doc-1"}]
        recall_payload_2 = recall_payload_1 + [
            {"text": "New AAPL decision retained from Decision Review.", "type": "experience", "document_id": "doc-2"}
        ]

        class FakeHindsightOk:
            def retain(self, **kwargs):
                return SimpleNamespace(success=True)

            def close(self):
                pass

        with (
            patch.object(
                assistant_logic,
                "recall_experiences",
                side_effect=[recall_payload_1, recall_payload_2],
            ) as mock_recall,
            patch.object(
                assistant_logic,
                "generate_response",
                side_effect=["Answer #1", "Answer #2 with newly retained AAPL"],
            ) as mock_gem,
        ):
            r1 = assistant_logic.ask_trademind(
                "What trades do I have?",
                memory_cache=mem_cache,
                response_cache=resp_cache,
            )
            self.assertFalse(r1["from_cache"])
            self.assertEqual(mock_recall.call_count, 1)
            self.assertEqual(mock_gem.call_count, 1)

            # Exact repeat question hits response cache (0 extra Hindsight or Gemini calls)
            r2 = assistant_logic.ask_trademind(
                "What trades do I have?",
                memory_cache=mem_cache,
                response_cache=resp_cache,
            )
            self.assertTrue(r2["from_cache"])
            self.assertEqual(mock_recall.call_count, 1)
            self.assertEqual(mock_gem.call_count, 1)

            # Simulate retaining a new Decision Review / Journal memory -> bumps memory cache version
            with (
                patch.dict(
                    os.environ,
                    {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
                ),
                patch.object(hs, "Hindsight", return_value=FakeHindsightOk()),
            ):
                ret_res = assistant_logic.remember_structured_experience(
                    {"symbol": "AAPL", "direction": "BUY", "entry_price": 200.0},
                    source_workflow="decision_review",
                    record_type="pre_trade_decision",
                )
            self.assertTrue(ret_res["success"])

            # Asking again invalidates stale cache and retrieves updated Hindsight memories
            r3 = assistant_logic.ask_trademind(
                "What trades do I have?",
                memory_cache=mem_cache,
                response_cache=resp_cache,
            )
            self.assertFalse(r3["from_cache"])
            self.assertEqual(len(r3["memories"]), 2)
            self.assertEqual(mock_recall.call_count, 2)
            self.assertEqual(mock_gem.call_count, 2)

            # Also verify Journal CSV save via temp CSV invalidates caches cleanly
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp_dir = Path(tmpdir)
                tmp_csv = tmp_dir / "temp_journal.csv"
                with (
                    patch.object(data_service, "DATA_DIR", tmp_dir),
                    patch.object(data_service, "DATA_FILE", tmp_csv),
                    patch.dict(
                        os.environ,
                        {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
                    ),
                    patch.object(hs, "Hindsight", return_value=FakeHindsightOk()),
                ):
                    j_res = assistant_logic.save_trade_and_remember(
                        {"symbol": "TSLA", "trade_type": "buy", "entry_price": 250.0, "exit_price": 260.0, "quantity": 0.5}
                    )
                    self.assertTrue(j_res["success"])

        # UI _sync_assistant_cache_version invalidates session caches when Decision Review save changes
        mock_state = AttrDict()
        with patch.object(assistant_ui.st, "session_state", mock_state):
            assistant_ui._init_assistant_state()
            assistant_ui._sync_assistant_cache_version()
            mock_state["assistant_recall_cache"]["k"] = [{"text": "old"}]
            mock_state["assistant_response_cache"]["k"] = {"answer": "old"}
            mock_state["assistant_last_quota_context"] = {"question": "old", "memories": []}
            mock_state["decision_hindsight_save_state"] = {
                "success": True,
                "memory_saved": True,
                "document_id": "trademind-decision_review-new999",
            }
            assistant_ui._sync_assistant_cache_version()
            self.assertEqual(mock_state["assistant_recall_cache"], {})
            self.assertEqual(mock_state["assistant_response_cache"], {})
            self.assertIsNone(mock_state["assistant_last_quota_context"])

        self.assertEqual(hashlib.sha256(real_csv.read_bytes()).hexdigest(), csv_hash_before)

    def test_html_escaping_provenance_and_assistant_ui_rendering(self):
        xss_memory = {
            "text": "Entered <script>alert(1)</script> late",
            "type": "experience",
            "document_id": "doc-<unsafe>",
            "occurred_start": "2026-12-19T12:00:00",
            "tags": ["mindset:fomo", "<img src=x>"],
            "metadata": {"outcome": "loss", "risk_adherence": "violated"},
            "source_experience_text": "Original <b>note</b> with <script>bad()</script>",
        }
        card_html = assistant_ui._build_memory_reference_card_html(1, xss_memory)
        self.assertNotIn("<script>", card_html)
        self.assertNotIn("<img ", card_html)
        self.assertIn("&lt;script&gt;", card_html)
        self.assertIn("Doc ID: doc-&lt;unsafe&gt;", card_html)
        self.assertIn("Outcome: loss", card_html)
        self.assertIn("Risk: violated", card_html)
        self.assertIn("#mindset:fomo", card_html)
        self.assertIn("Original Retained Experience", card_html)

        # Render full turn cleanly comparing facts vs AI interpretation
        message = {
            "role": "assistant",
            "content": "AI interpretation paragraph grounded in Record #1.",
            "memories": [xss_memory],
            "provider": PROVIDER_GEMINI,
            "model": "gemini-test",
            "question_scope": "personal",
            "evidence_summary": assistant_logic.assess_assistant_evidence([xss_memory], "My mistakes?"),
            "recorded_facts_highlights": ["Record #1 (Doc ID: doc-<unsafe>): Entered <script>alert(1)</script> late"],
            "from_cache": False,
        }
        md_calls = []
        with patch.object(assistant_ui.st, "markdown", side_effect=lambda body, **kw: md_calls.append(body)):
            assistant_ui._render_assistant_turn(message, expanded_evidence=True)

        joined = "\n".join(md_calls)
        self.assertNotIn("<script>", joined)
        self.assertIn("AI Analysis &amp; Interpretation", joined)
        self.assertIn("Referenced Hindsight Records (Facts)", joined)
        self.assertIn("Recorded Hindsight Evidence (Distinct from AI Interpretation Above)", joined)

        # Bare-mode full page render smoke check
        mock_state = AttrDict()
        with (
            patch.object(assistant_ui.st, "session_state", mock_state),
            patch.object(
                assistant_ui,
                "check_ollama_status",
                return_value={"ready": False, "connected": False, "status_label": "Offline", "detail": "Offline"},
            ),
        ):
            assistant_ui.render_assistant()


if __name__ == "__main__":
    unittest.main(verbosity=2)
