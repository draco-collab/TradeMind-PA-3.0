import hashlib
import inspect
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from hindsight_client import Hindsight

import services.assistant_logic as assistant_logic
import services.data_service as data_service
import services.hindsight_service as hs


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestHindsightIntelligencePhase2Step1(unittest.TestCase):
    """Isolated mocked regression tests for Phase 2 Step 1 (no live Hindsight or CSV mutations)."""

    def test_sdk_parameter_compatibility(self) -> None:
        """Confirm hindsight-client 1.3.2 supports all parameters used by hindsight_service."""
        retain_params = inspect.signature(Hindsight.retain).parameters
        for required in ("bank_id", "content", "timestamp", "context", "document_id", "metadata", "tags", "update_mode"):
            self.assertIn(required, retain_params)

        recall_params = inspect.signature(Hindsight.recall).parameters
        for required in ("bank_id", "query", "types", "budget", "include_source_facts", "include_chunks", "tags", "tags_match"):
            self.assertIn(required, recall_params)

        reflect_params = inspect.signature(Hindsight.reflect).parameters
        for required in ("bank_id", "query", "budget", "context", "tags", "tags_match", "include_facts", "fact_types"):
            self.assertIn(required, reflect_params)

        bank_params = inspect.signature(Hindsight.update_bank_config).parameters
        for required in ("bank_id", "reflect_mission", "retain_mission", "observations_mission"):
            self.assertIn(required, bank_params)

    def test_structured_memory_complete_record(self) -> None:
        record = {
            "date": "2026-12-19 10:15:00",
            "trading_session": "London",
            "symbol": "eurusd",
            "direction": "BUY",
            "entry_price": 1.085,
            "exit_price": 1.095,
            "stop_loss": 1.08,
            "take_profit": 1.095,
            "quantity": 0.25,
            "profit_loss": 2.5,
            "risk_reward_ratio": 2.0,
            "strategy": "London Breakout",
            "reason": "Clean candle close above Asian range high",
            "mindsets": ["Calm", "Disciplined"],
            "risk_rule": "Risk max 1% with fixed stop loss",
            "risk_adherence": "followed",
            "mistakes": "None",
            "notes": "Waited for retest confirmation before entering",
        }
        payload = hs.build_structured_trade_memory(record, source_workflow="decision_review")

        self.assertIn("TradeMind decision review", payload["context"])
        self.assertTrue(payload["document_id"].startswith("trademind-decision_review-"))
        self.assertEqual(payload["timestamp"], "2026-12-19T10:15:00")

        for section in (
            "Simulated trading journal entry (completed_trade).",
            "Trading Strategy: London Breakout.",
            "Emotional Mindset: Calm, Disciplined.",
            "Risk-Rule Adherence: Rule: Risk max 1% with fixed stop loss. Adherence Status: followed.",
            "Mistakes & Lessons: Mistakes: None.",
            "Outcome: Profit or loss: 2.5. Outcome classification: win.",
        ):
            self.assertIn(section, payload["content"])

        meta = payload["metadata"]
        self.assertTrue(all(isinstance(k, str) and isinstance(v, str) for k, v in meta.items()))
        self.assertEqual(meta["symbol"], "EURUSD")
        self.assertEqual(meta["outcome"], "win")
        self.assertEqual(meta["risk_adherence"], "followed")
        self.assertEqual(meta["mindset"], "Calm, Disciplined")

        for expected_tag in (
            "workflow:decision_review",
            "record:completed_trade",
            "symbol:eurusd",
            "side:buy",
            "outcome:win",
            "risk:followed",
            "strategy:london-breakout",
            "mindset:calm",
            "mindset:disciplined",
        ):
            self.assertIn(expected_tag, payload["tags"])

    def test_structured_memory_does_not_fabricate_missing_fields(self) -> None:
        minimal = {
            "symbol": "TSLA",
            "direction": "SELL",
            "entry_price": 260.0,
            "review_mode": "Pre-Trade Review",
        }
        payload = hs.build_structured_trade_memory(minimal, source_workflow="decision_review")
        self.assertEqual(payload["metadata"]["record_type"], "pre_trade_decision")
        self.assertEqual(payload["metadata"]["outcome"], "pending")
        self.assertEqual(payload["metadata"]["risk_adherence"], "not_evaluated")
        self.assertEqual(payload["metadata"]["mindset"], "unspecified")
        self.assertEqual(payload["metadata"]["strategy"], "unspecified")
        self.assertIn("Emotional Mindset: Not recorded.", payload["content"])
        self.assertIn("Adherence Status: not_evaluated.", payload["content"])
        self.assertIsNone(payload["timestamp"])

    def test_retain_experience_passes_metadata_tags_timestamp_and_doc_id(self) -> None:
        captured_calls = []

        class FakeClient:
            def retain(self, **kwargs):
                captured_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "fake-key", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeClient()):
            res = hs.retain_experience(
                "Structured test entry",
                context="TradeMind simulated trading journal",
                document_id="trademind-journal-abc123",
                metadata={"symbol": "AAPL", "outcome": "win"},
                tags=["Symbol:AAPL", "Outcome:Win", "symbol:aapl"],
                timestamp="2026-12-19 11:00:00",
            )

        self.assertTrue(res["success"])
        self.assertEqual(len(captured_calls), 1)
        call = captured_calls[0]
        self.assertEqual(call["bank_id"], hs.BANK_ID)
        self.assertEqual(call["document_id"], "trademind-journal-abc123")
        self.assertEqual(call["update_mode"], "replace")
        self.assertEqual(call["metadata"], {"symbol": "AAPL", "outcome": "win"})
        self.assertEqual(call["tags"], ["symbol:aapl", "outcome:win"])
        self.assertEqual(call["timestamp"], "2026-12-19T11:00:00")

    def test_save_trade_and_remember_uses_structured_payload_and_temp_csv(self) -> None:
        real_csv = Path(data_service.DATA_FILE)
        before_hash = _file_sha256(real_csv)

        retain_calls = []

        class FakeClient:
            def retain(self, **kwargs):
                retain_calls.append(kwargs)
                return SimpleNamespace(success=True)

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_dir = Path(tmpdir)
            tmp_csv = tmp_dir / "temp_phase2.csv"
            with patch.object(data_service, "DATA_DIR", tmp_dir), patch.object(
                data_service, "DATA_FILE", tmp_csv
            ), patch.dict(
                os.environ, {"HINDSIGHT_API_KEY": "fake-key", "HINDSIGHT_BASE_URL": "https://example.invalid"}
            ), patch.object(
                hs, "Hindsight", return_value=FakeClient()
            ):
                res = assistant_logic.save_trade_and_remember(
                    {
                        "symbol": "AAPL",
                        "trade_type": "buy",
                        "entry_price": 100.0,
                        "exit_price": 110.0,
                        "quantity": 0.10,
                        "strategy": "Retest",
                        "risk_rule": "Max 1% risk",
                        "notes": "Patient entry",
                    }
                )
                self.assertTrue(res["success"])
                self.assertEqual(len(retain_calls), 1)
                self.assertEqual(retain_calls[0]["metadata"]["symbol"], "AAPL")
                self.assertEqual(retain_calls[0]["metadata"]["outcome"], "win")
                self.assertIn("symbol:aapl", retain_calls[0]["tags"])
                self.assertTrue(retain_calls[0]["document_id"].startswith("trademind-journal-"))
                self.assertEqual(len(data_service.load_trades()), 1)

                # Verify legacy 2-arg mock compatibility in assistant_logic
                legacy_calls = []

                def legacy_retain_mock(experience, context=""):
                    legacy_calls.append((experience, context))
                    return {"success": True}

                with patch.object(assistant_logic, "retain_experience", side_effect=legacy_retain_mock):
                    res_legacy = assistant_logic.save_trade_and_remember(
                        {
                            "symbol": "DEMO",
                            "trade_type": "sell",
                            "entry_price": 100.0,
                            "exit_price": 95.0,
                            "quantity": 2,
                        }
                    )
                    self.assertTrue(res_legacy["success"])
                    self.assertEqual(len(legacy_calls), 1)
                    self.assertIn("Quantity: 2.", legacy_calls[0][0])

        self.assertEqual(_file_sha256(real_csv), before_hash)

    def test_recall_experiences_provenance_linking_and_minimal_fallback(self) -> None:
        obs_result = SimpleNamespace(
            id="obs-1",
            text="User tends to chase breakouts when feeling FOMO.",
            type="observation",
            context="TradeMind simulated trading journal",
            document_id=None,
            chunk_id=None,
            tags=["mindset:fomo"],
            metadata={},
            occurred_start=None,
            mentioned_at="2026-12-19T09:00:00Z",
            source_fact_ids=["sf-1"],
        )
        direct_fact = SimpleNamespace(
            id="fact-2",
            text="User followed 1:2 R:R plan on AAPL.",
            type="world",
            context="TradeMind decision review",
            document_id="doc-aapl-2",
            chunk_id="chunk-2",
            tags=["symbol:aapl", "outcome:win"],
            metadata={"symbol": "AAPL", "outcome": "win"},
            occurred_start="2026-12-18T14:00:00",
            mentioned_at="2026-12-18T14:00:00Z",
            source_fact_ids=None,
        )
        minimal_fact = SimpleNamespace(text="Minimal compatibility fact", type="experience")

        source_fact_1 = SimpleNamespace(
            id="sf-1",
            text="Entered EURUSD late without waiting for candle close.",
            type="experience",
            context="TradeMind simulated trading journal",
            document_id="trademind-journal-001",
            chunk_id="chunk-1",
            tags=["mindset:fomo", "outcome:loss"],
            metadata={"symbol": "EURUSD", "outcome": "loss"},
            occurred_start="2026-12-17T10:00:00",
            mentioned_at="2026-12-17T10:00:00Z",
        )

        recall_response = SimpleNamespace(
            results=[obs_result, direct_fact, minimal_fact],
            source_facts={"sf-1": source_fact_1},
            chunks={
                "chunk-1": SimpleNamespace(text="Verbatim journal row #1: EURUSD loss with FOMO."),
                "chunk-2": SimpleNamespace(text="Verbatim review row #2: AAPL disciplined win."),
            },
        )

        captured_recall_kwargs = []

        class FakeClient:
            def recall(self, **kwargs):
                captured_recall_kwargs.append(kwargs)
                return recall_response

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "fake-key", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeClient()):
            recalled = hs.recall_experiences("fomo breakout", tags=["mindset:fomo"])

        self.assertTrue(captured_recall_kwargs[0]["include_source_facts"])
        self.assertTrue(captured_recall_kwargs[0]["include_chunks"])
        self.assertEqual(captured_recall_kwargs[0]["tags"], ["mindset:fomo"])

        self.assertEqual(len(recalled), 3)
        # Observation linked directly back to source fact and verbatim chunk
        self.assertEqual(recalled[0]["type"], "observation")
        self.assertEqual(recalled[0]["document_id"], "trademind-journal-001")
        self.assertEqual(recalled[0]["source_document_ids"], ["trademind-journal-001"])
        self.assertEqual(recalled[0]["source_experience_text"], "Verbatim journal row #1: EURUSD loss with FOMO.")
        self.assertEqual(len(recalled[0]["linked_facts"]), 1)
        self.assertEqual(recalled[0]["linked_facts"][0]["metadata"]["symbol"], "EURUSD")

        # Direct fact resolves its own chunk and document_id
        self.assertEqual(recalled[1]["document_id"], "doc-aapl-2")
        self.assertEqual(recalled[1]["source_experience_text"], "Verbatim review row #2: AAPL disciplined win.")

        # Minimal object never fabricates provenance
        self.assertEqual(recalled[2]["text"], "Minimal compatibility fact")
        self.assertIsNone(recalled[2]["document_id"])
        self.assertIsNone(recalled[2]["source_experience_text"])
        self.assertEqual(recalled[2]["linked_facts"], [])

    def test_reflect_with_evidence_and_backward_compatible_string_reflect(self) -> None:
        cited_mem = SimpleNamespace(
            id="m-10",
            text="Repeated FOMO entries on extended breakouts produced losses.",
            type="experience",
            context="TradeMind simulated trading journal",
            document_id="doc-10",
            chunk_id="c-10",
            tags=["mindset:fomo", "outcome:loss"],
            metadata={"symbol": "EURUSD", "outcome": "loss"},
            occurred_start="2026-12-18",
            mentioned_at="2026-12-18T12:00:00Z",
        )
        reflect_resp = SimpleNamespace(
            text="Two prior FOMO trades led to losses when stops were omitted.",
            based_on=SimpleNamespace(
                memories=[cited_mem],
                mental_models=[SimpleNamespace(id="mm-1", text="Trader discipline model", context=None)],
                directives=[SimpleNamespace(id="dir-1", name="No predictions", content="Never predict prices")],
            ),
        )

        reflect_calls = []

        class FakeClient:
            def reflect(self, **kwargs):
                reflect_calls.append(kwargs)
                return reflect_resp

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "fake-key", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeClient()):
            plain_str = hs.reflect_on_experiences("What mistakes appear?")
            rich_res = hs.reflect_with_evidence("What mistakes appear?", tags=["mindset:fomo"])

        self.assertIsInstance(plain_str, str)
        self.assertEqual(plain_str, reflect_resp.text)

        self.assertTrue(reflect_calls[1]["include_facts"])
        self.assertEqual(reflect_calls[1]["tags"], ["mindset:fomo"])
        self.assertEqual(rich_res["text"], reflect_resp.text)
        self.assertEqual(len(rich_res["facts"]), 1)
        self.assertEqual(rich_res["facts"][0]["document_id"], "doc-10")
        self.assertEqual(rich_res["facts"][0]["metadata"]["outcome"], "loss")
        self.assertEqual(rich_res["mental_models"][0]["id"], "mm-1")
        self.assertEqual(rich_res["directives"][0]["name"], "No predictions")

    def test_ask_trademind_reuses_provenance_memories_cleanly(self) -> None:
        mocked_memories = [
            {
                "id": "obs-1",
                "text": "Chasing breakouts with FOMO resulted in losses.",
                "type": "observation",
                "document_id": "doc-fomo-1",
                "source_experience_text": "EURUSD BUY 1.0900 lost -15.0 with FOMO.",
                "tags": ["mindset:fomo"],
                "metadata": {"outcome": "loss"},
            }
        ]
        seen_prompts = []

        def fake_gemini(question, memories=None, images=None):
            seen_prompts.append((question, memories))
            return "Grounded advice referencing past FOMO loss."

        with patch.object(assistant_logic, "recall_experiences", return_value=mocked_memories), patch.object(
            assistant_logic, "generate_response", side_effect=fake_gemini
        ):
            res = assistant_logic.ask_trademind("Should I chase this breakout?")

        self.assertTrue(res["success"])
        self.assertEqual(res["memories"][0]["document_id"], "doc-fomo-1")
        self.assertIn("EURUSD BUY 1.0900 lost -15.0 with FOMO.", seen_prompts[0][1][0])

    def test_bank_status_and_mocked_configure_bank_mission_and_redaction(self) -> None:
        calls = []

        class FakeModernClient:
            def get_bank_config(self, bank_id):
                return {"bank_id": bank_id, "config": {"reflect_mission": None, "enable_observations": True}, "overrides": {}}

            def update_bank_config(self, **kwargs):
                calls.append(("update_bank_config", kwargs))
                return {"success": True, "bank_id": kwargs["bank_id"]}

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "secret_hs_token_999", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeModernClient()):
            status = hs.get_bank_status()
            self.assertEqual(status["bank_id"], hs.BANK_ID)
            res = hs.configure_bank_mission()
            self.assertTrue(res["success"])
            self.assertEqual(calls[0][0], "update_bank_config")
            self.assertEqual(calls[0][1]["reflect_mission"], hs.TRADEMIND_REFLECT_MISSION)

        # Test deprecated set_mission fallback compatibility when update_bank_config is absent
        legacy_calls = []

        class FakeLegacyClient:
            def set_mission(self, bank_id, mission):
                legacy_calls.append((bank_id, mission))
                return {"success": True}

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "secret_hs_token_999", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeLegacyClient()):
            hs.configure_bank_mission()
            self.assertEqual(len(legacy_calls), 1)

        # Secret redaction check
        class FakeFailingClient:
            def recall(self, **kwargs):
                raise ConnectionError("Failed auth Bearer secret_hs_token_999")

            def close(self):
                pass

        with patch.dict(
            os.environ, {"HINDSIGHT_API_KEY": "secret_hs_token_999", "HINDSIGHT_BASE_URL": "https://example.invalid"}
        ), patch.object(hs, "Hindsight", return_value=FakeFailingClient()):
            with self.assertRaises(hs.HindsightConnectionError) as ctx:
                hs.recall_experiences("test")
            self.assertNotIn("secret_hs_token_999", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
