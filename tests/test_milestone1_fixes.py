import hashlib
import logging
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

for _logger_name in (
    "streamlit.runtime.scriptrunner_utils.script_run_context",
    "streamlit.runtime.state.session_state_proxy",
):
    logging.getLogger(_logger_name).setLevel(logging.ERROR)

from components import dashboard as dashboard_ui
from components import decision_review as decision_review_ui
from components import memory_centre as memory_centre_ui
import services.analytics as analytics_svc
import services.assistant_logic as assistant_logic
import services.data_service as data_service
import services.hindsight_service as hs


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


class TestMilestone1Fixes(unittest.TestCase):
    def setUp(self):
        self.real_csv = Path(data_service.DATA_FILE)
        self.csv_hash_before = hashlib.sha256(self.real_csv.read_bytes()).hexdigest()

    def tearDown(self):
        self.assertEqual(
            hashlib.sha256(self.real_csv.read_bytes()).hexdigest(),
            self.csv_hash_before,
            "Production data/sample_data.csv must remain untouched.",
        )

    def test_1_to_3_blank_missing_strategy_whitespace_and_pnl_reconciliation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_dir = Path(tmpdir)
            tmp_csv = tmp_dir / "temp_hygiene.csv"

            with (
                patch.object(data_service, "DATA_DIR", tmp_dir),
                patch.object(data_service, "DATA_FILE", tmp_csv),
            ):
                # Save trades with whitespace-padded, blank, and None optional text fields
                s1 = data_service.save_trade(
                    {
                        "symbol": "eurusd",
                        "trade_type": "buy",
                        "entry_price": 1.08,
                        "exit_price": 1.18,
                        "quantity": 0.50,
                        "strategy": "  Breakout Alpha  ",
                        "risk_rule": "  Max 1% risk  ",
                        "notes": "  Waited for retest  ",
                    }
                )
                s2 = data_service.save_trade(
                    {
                        "symbol": "AAPL",
                        "trade_type": "buy",
                        "entry_price": 100.0,
                        "exit_price": 110.0,
                        "quantity": 1.0,
                        "strategy": "   ",
                        "risk_rule": None,
                        "notes": None,
                    }
                )
                s3 = data_service.save_trade(
                    {
                        "symbol": "TSLA",
                        "trade_type": "sell",
                        "entry_price": 200.0,
                        "exit_price": 205.0,
                        "quantity": 0.20,
                        "strategy": None,
                        "risk_rule": " Fixed stop ",
                        "notes": "",
                    }
                )
                # Another trade with same strategy after stripping
                s4 = data_service.save_trade(
                    {
                        "symbol": "MSFT",
                        "trade_type": "buy",
                        "entry_price": 400.0,
                        "exit_price": 410.0,
                        "quantity": 0.25,
                        "strategy": "Breakout Alpha",
                    }
                )

                self.assertEqual(s1["strategy"], "Breakout Alpha")
                self.assertEqual(s1["risk_rule"], "Max 1% risk")
                self.assertEqual(s1["notes"], "Waited for retest")
                self.assertEqual(s2["strategy"], "")
                self.assertEqual(s2["risk_rule"], "")
                self.assertEqual(s3["strategy"], "")
                self.assertEqual(s4["strategy"], "Breakout Alpha")

                # Append a legacy CSV row with trailing space and literal NaN/empty strategy
                df_raw = pd.read_csv(tmp_csv)
                extra = pd.DataFrame(
                    [
                        {
                            "date": "2026-12-19 10:00:00",
                            "symbol": "NVDA",
                            "trade_type": "buy",
                            "entry_price": 100.0,
                            "exit_price": 104.0,
                            "quantity": 0.5,
                            "profit_loss": 2.0,
                            "strategy": "Breakout Alpha ",
                            "risk_rule": "",
                            "notes": "",
                        }
                    ]
                )
                pd.concat([df_raw, extra], ignore_index=True).to_csv(tmp_csv, index=False)

                analytics = analytics_svc.get_analytics()
                strat_perf = analytics["strategy_performance"]

                self.assertEqual(analytics["total_trades"], 5)
                # Verify blank/None strategies consolidated into "Unspecified" (10.0 - 1.0 = 9.0)
                self.assertIn("Unspecified", strat_perf)
                self.assertEqual(strat_perf["Unspecified"], 9.0)
                # Verify trimmed Breakout Alpha rows consolidated (0.05 + 2.50 + 2.00 = 4.55)
                self.assertEqual(strat_perf["Breakout Alpha"], 4.55)
                # Strategy P/L sum MUST reconcile strictly to Total Simulated P/L
                self.assertEqual(
                    round(sum(strat_perf.values()), 2),
                    analytics["total_profit_loss"],
                )

    def test_4_memory_centre_cache_invalidates_after_new_journal_or_decision_memory(self):
        mock_state = AttrDict()

        class FakeHindsightOk:
            def retain(self, **kwargs):
                return SimpleNamespace(success=True)

            def close(self):
                pass

        with (
            patch.object(memory_centre_ui.st, "session_state", mock_state),
            patch.object(
                memory_centre_ui,
                "recall_experiences",
                side_effect=[
                    [{"text": "Initial risk memory.", "type": "experience", "document_id": "doc-1"}],
                    [
                        {"text": "Initial risk memory.", "type": "experience", "document_id": "doc-1"},
                        {"text": "Updated journal risk memory.", "type": "experience", "document_id": "doc-2"},
                    ],
                ],
            ) as mock_recall,
            patch.object(
                memory_centre_ui,
                "reflect_with_evidence",
                side_effect=[
                    {
                        "text": "Initial reflection.",
                        "facts": [{"text": "Initial fact.", "type": "experience", "document_id": "doc-1"}],
                        "mental_models": [],
                        "directives": [],
                    },
                    {
                        "text": "Updated reflection after new memory.",
                        "facts": [{"text": "New fact.", "type": "experience", "document_id": "doc-2"}],
                        "mental_models": [],
                        "directives": [],
                    },
                ],
            ) as mock_reflect,
        ):
            memory_centre_ui._init_memory_centre_state()

            # Populate search and reflect caches
            memory_centre_ui._execute_memory_search("risk")
            memory_centre_ui._execute_memory_search("risk")  # cache hit
            self.assertEqual(mock_recall.call_count, 1)

            memory_centre_ui._execute_behavioural_reflection("What mistakes appear repeatedly?")
            memory_centre_ui._execute_behavioural_reflection("What mistakes appear repeatedly?")  # cache hit
            self.assertEqual(mock_reflect.call_count, 1)
            self.assertTrue(mock_state["memory_centre_insight_cards"][0]["from_cache"])

            # Save a new Decision Review / Journal memory -> bumps shared cache version
            with (
                patch.dict(
                    os.environ,
                    {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
                ),
                patch.object(hs, "Hindsight", return_value=FakeHindsightOk()),
            ):
                ret = assistant_logic.remember_structured_experience(
                    {"symbol": "EURUSD", "direction": "BUY", "entry_price": 1.08},
                    source_workflow="decision_review",
                    record_type="pre_trade_decision",
                )
            self.assertTrue(ret["success"])

            # Same search and same reflection must now invalidate stale caches and refresh cleanly
            memory_centre_ui._execute_memory_search("risk")
            self.assertEqual(mock_recall.call_count, 2)
            self.assertEqual(len(mock_state["memory_centre_search_results"]), 2)

            memory_centre_ui._execute_behavioural_reflection("What mistakes appear repeatedly?")
            self.assertEqual(mock_reflect.call_count, 2)
            self.assertFalse(mock_state["memory_centre_insight_cards"][0]["from_cache"])
            self.assertEqual(
                mock_state["memory_centre_insight_cards"][0]["reflection"],
                "Updated reflection after new memory.",
            )
            # Updated card must replace old card cleanly (no duplicate cards for same prompt)
            self.assertEqual(len(mock_state["memory_centre_insight_cards"]), 1)

    def test_5_preset_reflection_buttons_respect_refresh_checkbox_and_cache(self):
        mock_state = AttrDict()
        preset_q = "What mistakes appear repeatedly?"

        def fake_button(label, **kwargs):
            # Trigger only the first preset button when rendering
            return label == preset_q

        with (
            patch.object(memory_centre_ui.st, "session_state", mock_state),
            patch.object(
                memory_centre_ui,
                "reflect_with_evidence",
                side_effect=[
                    {"text": "Preset cached reflection.", "facts": [], "mental_models": [], "directives": []},
                    {"text": "Preset refreshed reflection!", "facts": [], "mental_models": [], "directives": []},
                ],
            ) as mock_reflect,
        ):
            memory_centre_ui._init_memory_centre_state()

            # 1st preset click (refresh checkbox unchecked) -> calls reflect_with_evidence
            with (
                patch.object(memory_centre_ui.st, "checkbox", return_value=False),
                patch.object(memory_centre_ui.st, "button", side_effect=fake_button),
                patch.object(memory_centre_ui.st, "form_submit_button", return_value=False),
                patch.object(memory_centre_ui.st, "rerun"),
            ):
                memory_centre_ui._render_behavioural_insights_and_evidence()
            self.assertEqual(mock_reflect.call_count, 1)
            self.assertFalse(mock_state["memory_centre_insight_cards"][0]["from_cache"])

            # 2nd preset click (refresh checkbox still unchecked) -> uses cache (0 extra calls)
            with (
                patch.object(memory_centre_ui.st, "checkbox", return_value=False),
                patch.object(memory_centre_ui.st, "button", side_effect=fake_button),
                patch.object(memory_centre_ui.st, "form_submit_button", return_value=False),
                patch.object(memory_centre_ui.st, "rerun"),
            ):
                memory_centre_ui._render_behavioural_insights_and_evidence()
            self.assertEqual(mock_reflect.call_count, 1)
            self.assertTrue(mock_state["memory_centre_insight_cards"][0]["from_cache"])

            # 3rd preset click WITH refresh checkbox checked -> bypasses cache cleanly
            with (
                patch.object(memory_centre_ui.st, "checkbox", return_value=True),
                patch.object(memory_centre_ui.st, "button", side_effect=fake_button),
                patch.object(memory_centre_ui.st, "form_submit_button", return_value=False),
                patch.object(memory_centre_ui.st, "rerun"),
            ):
                memory_centre_ui._render_behavioural_insights_and_evidence()
            self.assertEqual(mock_reflect.call_count, 2)
            self.assertFalse(mock_state["memory_centre_insight_cards"][0]["from_cache"])
            self.assertEqual(
                mock_state["memory_centre_insight_cards"][0]["reflection"],
                "Preset refreshed reflection!",
            )

    def test_6_decision_review_invalidates_after_journal_hindsight_retry_same_csv_count(self):
        mem_cache = {}
        rev_cache = {}

        class FakeFailClient:
            def retain(self, **kwargs):
                raise ConnectionError("Hindsight temporarily unreachable")

            def close(self):
                pass

        class FakeOkClient:
            def retain(self, **kwargs):
                return SimpleNamespace(success=True)

            def close(self):
                pass

        plan_kw = {
            "symbol": "EURUSD",
            "direction": "BUY",
            "entry_price": 1.085,
            "stop_loss": 1.08,
            "take_profit": 1.095,
            "quantity": 0.25,
            "strategy": "Breakout",
            "mindsets": ["Calm"],
            "reason": "Support bounce",
            "notes": "Wait confirmation",
            "risk_rule": "Max 1% risk",
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_dir = Path(tmpdir)
            tmp_csv = tmp_dir / "temp_journal_retry.csv"

            with (
                patch.object(data_service, "DATA_DIR", tmp_dir),
                patch.object(data_service, "DATA_FILE", tmp_csv),
                patch.dict(
                    os.environ,
                    {"HINDSIGHT_API_KEY": "fake-hs-key", "HINDSIGHT_BASE_URL": "https://example.invalid"},
                ),
            ):
                # Step 1: Journal save succeeds to CSV (1 row) but Hindsight RETAIN fails
                with patch.object(hs, "Hindsight", return_value=FakeFailClient()):
                    save_res = assistant_logic.save_trade_and_remember(
                        {
                            "symbol": "EURUSD",
                            "trade_type": "buy",
                            "entry_price": 1.08,
                            "exit_price": 1.09,
                            "quantity": 0.25,
                            "strategy": "Breakout",
                        }
                    )
                self.assertFalse(save_res["success"])
                self.assertTrue(save_res["saved"])
                self.assertEqual(len(data_service.load_trades()), 1)

                # Step 2: Decision Review runs while Hindsight is still missing that trade (caches result for row_count=1)
                with (
                    patch.object(
                        decision_review_ui,
                        "recall_experiences",
                        side_effect=[
                            [],
                            [{"text": "Synced EURUSD Breakout trade won +0.0025", "type": "experience", "document_id": "trademind-journal-retried"}],
                        ],
                    ) as mock_dr_recall,
                    patch.object(
                        decision_review_ui,
                        "generate_response",
                        side_effect=[
                            '{"overall_review": "No memories yet."}',
                            '{"overall_review": "Updated review using retried EURUSD memory."}',
                        ],
                    ) as mock_dr_gem,
                ):
                    dr_1 = decision_review_ui.run_decision_review(
                        **plan_kw, memory_cache=mem_cache, review_cache=rev_cache
                    )
                    self.assertTrue(dr_1["success"])
                    self.assertEqual(len(dr_1["memories"]), 0)
                    self.assertEqual(mock_dr_recall.call_count, 1)
                    self.assertEqual(mock_dr_gem.call_count, 1)

                    # Repeated run without Hindsight change hits review cache
                    dr_1_cached = decision_review_ui.run_decision_review(
                        **plan_kw, memory_cache=mem_cache, review_cache=rev_cache
                    )
                    self.assertTrue(dr_1_cached["from_cache"])
                    self.assertEqual(mock_dr_gem.call_count, 1)

                    # Step 3: Journal retry succeeds -> CSV row count STILL 1, but memory version increments!
                    with patch.object(hs, "Hindsight", return_value=FakeOkClient()):
                        retry_res = assistant_logic.retry_remember_trade(save_res["trade"])
                    self.assertTrue(retry_res["success"])
                    self.assertEqual(len(data_service.load_trades()), 1)

                    # Step 4: Decision Review MUST invalidate stale cache & recall freshly synced memory
                    dr_2 = decision_review_ui.run_decision_review(
                        **plan_kw, memory_cache=mem_cache, review_cache=rev_cache
                    )
                    self.assertFalse(dr_2["from_cache"])
                    self.assertEqual(mock_dr_recall.call_count, 2)
                    self.assertEqual(mock_dr_gem.call_count, 2)
                    self.assertEqual(len(dr_2["memories"]), 1)
                    self.assertIn("retried", dr_2["memories"][0]["document_id"])

    def test_7_dashboard_csv_corruption_warning_and_normal_empty_behaviour(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_dir = Path(tmpdir)
            corrupt_csv = tmp_dir / "corrupt_dash.csv"
            corrupt_csv.write_bytes(b"\xff\xfe\x00corrupt_csv_bytes")
            empty_csv = tmp_dir / "empty_dash.csv"

            # Corrupt CSV -> warning banners shown; NEVER shows "Your journal is currently empty."
            warn_calls_corrupt = []
            info_calls_corrupt = []
            with (
                patch.object(data_service, "DATA_DIR", tmp_dir),
                patch.object(data_service, "DATA_FILE", corrupt_csv),
                patch.object(dashboard_ui.st, "warning", side_effect=lambda msg, **kw: warn_calls_corrupt.append(msg)),
                patch.object(dashboard_ui.st, "info", side_effect=lambda msg, **kw: info_calls_corrupt.append(msg)),
            ):
                dashboard_ui.render_dashboard()

            self.assertGreaterEqual(len(warn_calls_corrupt), 4)
            self.assertTrue(any("CSV Read Warning" in w for w in warn_calls_corrupt))
            self.assertFalse(any("journal is currently empty" in i.lower() for i in info_calls_corrupt))

            # Clean empty CSV -> preserves normal empty-data info messages with 0 warnings
            warn_calls_empty = []
            info_calls_empty = []
            with (
                patch.object(data_service, "DATA_DIR", tmp_dir),
                patch.object(data_service, "DATA_FILE", empty_csv),
                patch.object(dashboard_ui.st, "warning", side_effect=lambda msg, **kw: warn_calls_empty.append(msg)),
                patch.object(dashboard_ui.st, "info", side_effect=lambda msg, **kw: info_calls_empty.append(msg)),
            ):
                dashboard_ui.render_dashboard()

            self.assertEqual(warn_calls_empty, [])
            joined_infos = " | ".join(info_calls_empty)
            self.assertIn("No journal entries available yet.", joined_infos)
            self.assertIn("No strategy data available.", joined_infos)
            self.assertIn("Your journal is currently empty.", joined_infos)


if __name__ == "__main__":
    unittest.main(verbosity=2)
