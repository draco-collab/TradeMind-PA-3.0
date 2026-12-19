import logging
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

for _logger_name in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state.session_state_proxy",
):
    logging.getLogger(_logger_name).setLevel(logging.ERROR)

from components import memory_centre
from services.hindsight_service import (
    HindsightConfigError,
    HindsightConnectionError,
    HindsightTimeoutError,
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


class TestMemoryCentreEvidenceIntegration(unittest.TestCase):
    def setUp(self):
        self.mock_state = AttrDict()
        self.state_patcher = patch.object(memory_centre.st, "session_state", self.mock_state)
        self.state_patcher.start()
        memory_centre._init_memory_centre_state()

    def tearDown(self):
        self.state_patcher.stop()
        # In Streamlit bare mode (no ScriptRunContext), `with st.form(...)` mutates
        # the singleton `st._main._form_data` without resetting on `__exit__`.
        # Clear only that bare-mode leak so subsequent in-process AppTest runs stay isolated.
        try:
            from streamlit.runtime.scriptrunner_utils.script_run_context import get_script_run_ctx
        except ImportError:
            try:
                from streamlit.runtime.scriptrunner import get_script_run_ctx
            except ImportError:
                get_script_run_ctx = lambda: None  # type: ignore[assignment]
        if get_script_run_ctx() is None:
            st_main = getattr(memory_centre.st, "_main", None)
            if st_main is not None and getattr(st_main, "_form_data", None) is not None:
                st_main._form_data = None

    def test_execute_behavioural_reflection_uses_single_reflect_with_evidence_call(self):
        sample_payload = {
            "text": "Repeated late entries occurred after impulsive candle chasing during London open.",
            "facts": [
                {
                    "id": "fact-101",
                    "text": "Entered EURUSD BUY late after chasing a breakout without waiting for confirmation.",
                    "type": "experience",
                    "context": "trade_journal_review",
                    "document_id": "doc-trade-20260401-01",
                    "chunk_id": "chunk-20260401-01",
                    "tags": ["strategy:breakout", "mindset:fomo"],
                    "metadata": {"pair": "EURUSD"},
                    "occurred_start": "2026-04-01T08:30:00Z",
                    "mentioned_at": "2026-04-01T09:00:00Z",
                }
            ],
            "mental_models": [
                {
                    "id": "mm-breakout",
                    "text": "Breakout Discipline Model: Wait for retest.",
                    "context": "trade_psychology",
                }
            ],
            "directives": [],
        }

        with (
            patch.object(memory_centre, "reflect_with_evidence", return_value=sample_payload) as mock_reflect,
            patch.object(memory_centre, "recall_experiences") as mock_recall,
        ):
            memory_centre._execute_behavioural_reflection("What mistakes appear repeatedly?")

        self.assertEqual(mock_reflect.call_count, 1)
        self.assertEqual(mock_recall.call_count, 0)
        self.assertIsNone(self.mock_state["memory_centre_reflect_error"])
        cards = self.mock_state["memory_centre_insight_cards"]
        self.assertEqual(len(cards), 1)

        card = cards[0]
        self.assertEqual(card["question"], "What mistakes appear repeatedly?")
        self.assertEqual(card["reflection"], sample_payload["text"])
        self.assertEqual(card["evidence_source"], "reflect_based_on")
        self.assertFalse(card["from_cache"])
        self.assertEqual(len(card["mental_models"]), 1)
        self.assertEqual(len(card["memories"]), 1)
        self.assertEqual(card["memories"][0]["document_id"], "doc-trade-20260401-01")
        self.assertEqual(card["memories"][0]["tags"], ["strategy:breakout", "mindset:fomo"])
        self.assertEqual(card["memories"][0]["type"], "experience")

    def test_reflection_session_cache_avoids_duplicate_calls_and_supports_force_refresh(self):
        payload_1 = {
            "text": "Initial reflection result.",
            "facts": [
                {
                    "id": "fact-1",
                    "text": "Memory one from Hindsight.",
                    "type": "experience",
                    "document_id": "doc-1",
                    "tags": ["rule:followed"],
                }
            ],
            "mental_models": [],
            "directives": [],
        }
        payload_2 = {
            "text": "Refreshed reflection result.",
            "facts": [
                {
                    "id": "fact-2",
                    "text": "Memory two from Hindsight refresh.",
                    "type": "experience",
                    "document_id": "doc-2",
                    "tags": ["rule:followed"],
                }
            ],
            "mental_models": [],
            "directives": [],
        }

        with patch.object(
            memory_centre, "reflect_with_evidence", side_effect=[payload_1, payload_2]
        ) as mock_reflect:
            memory_centre._execute_behavioural_reflection("What lessons have I learned?")
            self.assertEqual(mock_reflect.call_count, 1)
            self.assertFalse(self.mock_state["memory_centre_insight_cards"][0]["from_cache"])

            # Repeat exact question should hit session cache without calling API again
            memory_centre._execute_behavioural_reflection("What lessons have I learned?")
            self.assertEqual(mock_reflect.call_count, 1)
            self.assertTrue(self.mock_state["memory_centre_insight_cards"][0]["from_cache"])

            # Explicit refresh bypasses session cache
            memory_centre._execute_behavioural_reflection(
                "What lessons have I learned?", force_refresh=True
            )
            self.assertEqual(mock_reflect.call_count, 2)
            self.assertFalse(self.mock_state["memory_centre_insight_cards"][0]["from_cache"])
            self.assertEqual(
                self.mock_state["memory_centre_insight_cards"][0]["reflection"],
                "Refreshed reflection result.",
            )

    def test_search_populates_chunk_cache_and_enriches_reflection_without_extra_recall(self):
        recalled_items = [
            {
                "id": "mem-55",
                "text": "Avoided FOMO entry when spread widened on GBPUSD.",
                "type": "experience",
                "document_id": "doc-gbpusd-55",
                "chunk_id": "chunk-gbpusd-55",
                "tags": ["pair:gbpusd", "mindset:calm"],
                "source_experience_text": "Original trade note: Waited for pullback instead of chasing GBPUSD.",
                "occurred_start": "2026-04-02T14:15:00Z",
            }
        ]
        reflect_payload = {
            "text": "Waiting for pullbacks improved execution consistency.",
            "facts": [
                {
                    "id": "fact-55",
                    "text": "Avoided FOMO entry when spread widened on GBPUSD.",
                    "type": "experience",
                    "document_id": "doc-gbpusd-55",
                    "chunk_id": "chunk-gbpusd-55",
                    "tags": ["pair:gbpusd", "mindset:calm"],
                    "occurred_start": "2026-04-02T14:15:00Z",
                }
            ],
            "mental_models": [],
            "directives": [],
        }

        with patch.object(memory_centre, "recall_experiences", return_value=recalled_items) as mock_recall:
            memory_centre._execute_memory_search("GBPUSD pullback")
            # Second identical search uses search cache
            memory_centre._execute_memory_search("GBPUSD pullback")
            self.assertEqual(mock_recall.call_count, 1)

            # Force refresh calls recall once more
            memory_centre._execute_memory_search("GBPUSD pullback", force_refresh=True)
            self.assertEqual(mock_recall.call_count, 2)

            with patch.object(
                memory_centre, "reflect_with_evidence", return_value=reflect_payload
            ) as mock_reflect:
                memory_centre._execute_behavioural_reflection("Which strategies have been successful?")

        self.assertEqual(mock_reflect.call_count, 1)
        self.assertEqual(mock_recall.call_count, 2)
        enriched_mem = self.mock_state["memory_centre_insight_cards"][0]["memories"][0]
        self.assertEqual(
            enriched_mem.get("source_experience_text"),
            "Original trade note: Waited for pullback instead of chasing GBPUSD.",
        )

    def test_deduplicate_memories_preserves_provenance_without_fabrication(self):
        raw_memories = [
            {
                "id": "id-1",
                "text": "Kept stop loss strictly at structure low.",
                "type": "experience",
                "document_id": "doc-alpha",
                "chunk_id": "chunk-alpha",
                "context": "journal",
                "tags": ["discipline", "risk"],
                "metadata": {"session": "London"},
                "occurred_start": "2026-04-03T09:00:00Z",
                "mentioned_at": "2026-04-03T09:05:00Z",
                "source_experience_text": "Full note: respected stop loss.",
                "source_document_ids": ["doc-alpha"],
                "linked_facts": [{"text": "Stop loss held."}],
            },
            {
                "id": "id-1-dup",
                "text": "  Kept   stop loss strictly at structure low. ",
                "type": "experience",
                "document_id": "doc-alpha",
            },
            {
                "text": "  Kept   stop loss strictly at structure low. ",
                "type": "experience",
                "document_id": "doc-beta",
            },
            {
                "text": "Unattributed insight memory.",
                "type": "world",
            },
        ]

        deduped = memory_centre._deduplicate_memories(raw_memories)
        self.assertEqual(len(deduped), 3)

        first, second, third = deduped[0], deduped[1], deduped[2]
        self.assertEqual(first["document_id"], "doc-alpha")
        self.assertEqual(first["chunk_id"], "chunk-alpha")
        self.assertEqual(first["tags"], ["discipline", "risk"])
        self.assertEqual(first["source_experience_text"], "Full note: respected stop loss.")
        self.assertEqual(first["source_document_ids"], ["doc-alpha"])
        self.assertEqual(len(first["linked_facts"]), 1)

        # Distinct document provenance is preserved rather than collapsed
        self.assertEqual(second["document_id"], "doc-beta")

        # Must not fabricate document_id or source_experience_text when absent
        self.assertFalse(third.get("document_id"))
        self.assertFalse(third.get("source_experience_text"))
        self.assertEqual(third.get("tags", []), [])

    def test_render_memory_record_card_html_escapes_and_handles_missing_source_text(self):
        full_memory = {
            "text": "Extracted fact <img src=x onerror=alert(1)>",
            "type": "experience",
            "document_id": "doc-<unsafe>",
            "tags": ["mindset:fomo", "risk:ok"],
            "occurred_start": "2026-04-04T10:30:00Z",
            "source_experience_text": "Original journal entry <script>alert(1)</script>",
        }
        rendered_full = memory_centre._render_memory_record_card_html(
            1, full_memory, label_prefix="Cited Memory"
        )
        self.assertNotIn("<script>", rendered_full)
        self.assertNotIn("<img ", rendered_full)
        self.assertIn("&lt;script&gt;", rendered_full)
        self.assertIn("Doc ID: doc-&lt;unsafe&gt;", rendered_full)
        self.assertIn("#mindset:fomo", rendered_full)
        self.assertIn("Original Retained Experience", rendered_full)
        self.assertIn("Recorded: 2026-04-04T10:30:00", rendered_full)

        minimal_memory = {
            "text": "Standalone experience without chunk text.",
            "type": "experience",
            "document_id": None,
            "source_experience_text": None,
            "tags": [],
        }
        rendered_minimal = memory_centre._render_memory_record_card_html(2, minimal_memory)
        self.assertNotIn("Original Retained Experience", rendered_minimal)
        self.assertIn("Standalone experience without chunk text.", rendered_minimal)

    def test_render_single_insight_card_with_evidence_and_missing_evidence(self):
        card_with_evidence = {
            "title": "Repeated Mistakes Pattern",
            "question": "What mistakes appear repeatedly?",
            "reflection": "Late entries increased when trading during volatile opens.",
            "memories": [
                {
                    "text": "Chased candle on AAPL break.",
                    "type": "experience",
                    "document_id": "doc-aapl-1",
                    "tags": ["aapl"],
                    "source_experience_text": "Full entry: chased candle after missing initial setup.",
                }
            ],
            "mental_models": [
                {
                    "id": "mm-chasing",
                    "text": "Momentum Chasing: Pause 5 minutes before entering.",
                    "context": "behaviour",
                }
            ],
            "directives": [],
            "evidence_source": "reflect_based_on",
            "from_cache": True,
        }

        markdown_calls = []
        info_calls = []
        with (
            patch.object(memory_centre.st, "markdown", side_effect=lambda body, **kw: markdown_calls.append(body)),
            patch.object(memory_centre.st, "info", side_effect=lambda msg, **kw: info_calls.append(msg)),
        ):
            memory_centre._render_single_insight_card(1, card_with_evidence, card_with_evidence["memories"])

        joined_html = "\n".join(markdown_calls)
        self.assertIn("AI-Generated Reflection", joined_html)
        self.assertIn("Session Cache", joined_html)
        self.assertIn("Supporting Hindsight Evidence (1 retrieved fact • 1 source experience)", joined_html)
        self.assertIn("Actual memories cited by Hindsight reflect(include_facts=True)", joined_html)
        self.assertIn("Original Retained Experience", joined_html)
        self.assertIn("Doc ID: doc-aapl-1", joined_html)
        self.assertIn("Momentum Chasing", joined_html)
        self.assertEqual(info_calls, [])

        # Missing evidence & empty reflection case
        card_empty = {
            "title": "Experience Contradictions",
            "question": "Are there contradictions in my previous experiences?",
            "reflection": "",
            "memories": [],
            "mental_models": [],
            "directives": [],
            "evidence_source": "reflect_based_on",
            "from_cache": False,
        }
        markdown_calls_empty = []
        info_calls_empty = []
        with (
            patch.object(
                memory_centre.st, "markdown", side_effect=lambda body, **kw: markdown_calls_empty.append(body)
            ),
            patch.object(memory_centre.st, "info", side_effect=lambda msg, **kw: info_calls_empty.append(msg)),
        ):
            memory_centre._render_single_insight_card(2, card_empty, [])

        joined_empty = "\n".join(markdown_calls_empty)
        self.assertIn("Supporting Hindsight Evidence (0 records)", joined_empty)
        self.assertIn("No supporting memory retrieved or cited for this reflection.", joined_empty)
        self.assertEqual(len(info_calls_empty), 1)

    def test_api_errors_handled_gracefully_without_crashing_or_exposing_secrets(self):
        secret_token = "hs_secret_should_never_appear"
        err_cases = [
            (HindsightConnectionError("Unable to connect to Hindsight API endpoint."), "Hindsight Connection Error"),
            (HindsightTimeoutError("Hindsight API request timed out."), "Hindsight Timeout Error"),
            (HindsightConfigError("Hindsight client is not configured (missing API key)."), "Hindsight Configuration Error"),
        ]

        for err_obj, _ in err_cases:
            with patch.object(memory_centre, "reflect_with_evidence", side_effect=err_obj):
                memory_centre._execute_behavioural_reflection("What mistakes appear repeatedly?")

            reflect_err = self.mock_state["memory_centre_reflect_error"]
            last_err = self.mock_state["memory_centre_last_call_error"]
            self.assertIsNotNone(reflect_err)
            self.assertIsNotNone(last_err)
            self.assertNotIn(secret_token, str(reflect_err))
            self.assertNotIn(secret_token, str(last_err))
            self.assertEqual(self.mock_state["memory_centre_insight_cards"], [])

        with patch.object(
            memory_centre,
            "recall_experiences",
            side_effect=HindsightTimeoutError("Search timed out after 30s."),
        ):
            memory_centre._execute_memory_search("revenge trade")

        self.assertIn("timed out", self.mock_state["memory_centre_search_error"].lower())
        # On search failure, results are cleared to None so Overview renders "—" rather than 0
        self.assertIsNone(self.mock_state["memory_centre_search_results"])

        # Empty search returns [] without errors
        with patch.object(memory_centre, "recall_experiences", return_value=[]):
            memory_centre._execute_memory_search("nonexistent pattern", force_refresh=True)
        self.assertEqual(self.mock_state["memory_centre_search_results"], [])
        self.assertIsNone(self.mock_state["memory_centre_search_error"])
        self.assertIsNone(self.mock_state["memory_centre_last_call_error"])

        status = memory_centre._get_hindsight_connection_status()
        self.assertIsInstance(status, tuple)
        self.assertEqual(len(status), 3)

    def test_legacy_reflect_on_experiences_mock_compatibility(self):
        with (
            patch.object(
                memory_centre,
                "reflect_on_experiences",
                return_value="Legacy reflection string insight.",
            ) as mock_legacy_reflect,
            patch.object(memory_centre, "recall_experiences", return_value=[]),
        ):
            memory_centre._execute_behavioural_reflection("What lessons have I learned?")

        self.assertEqual(mock_legacy_reflect.call_count, 1)
        card = self.mock_state["memory_centre_insight_cards"][0]
        self.assertEqual(card["reflection"], "Legacy reflection string insight.")
        self.assertEqual(card["evidence_source"], "legacy_fallback")

    def test_render_memory_centre_bare_mode_smoke(self):
        with (
            patch.object(memory_centre, "recall_experiences", return_value=[]),
            patch.object(
                memory_centre,
                "reflect_with_evidence",
                return_value={"text": "", "facts": [], "mental_models": [], "directives": []},
            ),
        ):
            memory_centre.render_memory_centre()


if __name__ == "__main__":
    unittest.main(verbosity=2)
